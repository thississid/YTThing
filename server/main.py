import csv
import io
import json
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryFile
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints, field_validator
from starlette.concurrency import run_in_threadpool

from . import jobs, sync, takeout, youtube
from .rules import RULES, decorate
from .store import DEMO, ORIGIN, channel_url, db, migrate, rows, run

COOKIE = "ytthing_session"
OAUTH_COOKIE = "ytthing_oauth"
SESSION_SECONDS = 7 * 24 * 3600
OAUTH = {}


@asynccontextmanager
async def lifespan(_):
    migrate()
    jobs.recover()
    if DEMO:
        sync.init_demo()
    yield


app = FastAPI(title="YTThing local API", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
app.add_middleware(CORSMiddleware, allow_origins=[ORIGIN], allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"], allow_headers=["Content-Type"])


@app.middleware("http")
async def protect(request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get("origin") != ORIGIN:
        return JSONResponse({"detail": "Request must originate from the local app."}, status_code=403)
    response = await call_next(request)
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(youtube.GoogleError)
async def google_error(_, error):
    return JSONResponse({"detail": str(error)}, status_code=error.status)


def set_cookie(response, name, value, max_age, samesite="lax"):
    response.set_cookie(name, value, httponly=True, samesite=samesite, max_age=max_age,
                        secure=urlsplit(ORIGIN).scheme == "https")


def session_account(request: Request):
    session_id = request.cookies.get(COOKIE, "")
    with db() as session:
        account = run(session, "SELECT account FROM sessions WHERE id=:id AND expires>:now",
                      id=session_id, now=int(time.time())).scalar()
    return account


def required(request: Request):
    account = session_account(request)
    if not account:
        raise HTTPException(401, "Connect an account first.")
    return account


Account = Annotated[str, Depends(required)]
Key = Annotated[str, StringConstraints(min_length=1, max_length=200, pattern=r"^[a-zA-Z0-9_-]+$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


def new_session(response, request, account):
    new_id = youtube.nonce()
    with db() as session:
        run(session, "DELETE FROM sessions WHERE id=:id OR expires<:now",
            id=request.cookies.get(COOKIE, ""), now=int(time.time()))
        run(session, "INSERT INTO sessions VALUES (:id,:account,:expires)", id=new_id, account=account,
            expires=int(time.time()) + SESSION_SECONDS)
    set_cookie(response, COOKIE, new_id, SESSION_SECONDS)


@app.get("/api/session")
def session_info(request: Request):
    account = session_account(request)
    response = JSONResponse({"account": account, "accounts": youtube.connected_accounts() if account else [],
                             "demo": DEMO})
    if DEMO and not account and request.cookies.get(COOKIE) != "logged-out":
        new_session(response, request, sync.DEMO_ACCOUNT)
        response.body = json.dumps({"account": sync.DEMO_ACCOUNT, "accounts": youtube.connected_accounts(),
                                    "demo": DEMO}).encode()
        response.headers["Content-Length"] = str(len(response.body))
    return response


@app.get("/api/oauth/start")
def login(request: Request):
    if DEMO:
        response = RedirectResponse(ORIGIN, status_code=303)
        new_session(response, request, sync.DEMO_ACCOUNT)
        return response
    state, verifier = youtube.nonce(), youtube.nonce()
    redirect = youtube.authorize(state, verifier)
    current_time = time.monotonic()
    for key, value in list(OAUTH.items()):
        if value[1] < current_time:
            OAUTH.pop(key, None)
    OAUTH[state] = verifier, current_time + 600
    response = RedirectResponse(redirect)
    set_cookie(response, OAUTH_COOKIE, state, 600)
    return response


@app.get("/api/oauth/callback")
def callback(request: Request, state: str = "", code: str = "", error: str = ""):
    cookie = request.cookies.get(OAUTH_COOKIE, "")
    if DEMO or not state or not secrets.compare_digest(state, cookie):
        raise HTTPException(400, "Invalid OAuth state. Start sign-in again.")
    entry = OAUTH.pop(state, None)
    if not entry or entry[1] < time.monotonic():
        raise HTTPException(400, "OAuth sign-in expired. Start again.")
    if error or not code:
        response = RedirectResponse(f"{ORIGIN}/?oauth=declined", status_code=303)
    else:
        account, name = youtube.connect(code, entry[0])
        sync.register(account, name)
        response = RedirectResponse(ORIGIN, status_code=303)
        new_session(response, request, account)
    response.delete_cookie(OAUTH_COOKIE)
    return response


class Switch(BaseModel):
    account: Key


@app.post("/api/session/switch")
def switch(body: Switch, request: Request, account: Account):
    if body.account not in {row["id"] for row in youtube.connected_accounts()}:
        raise HTTPException(404, "Account not found.")
    response = JSONResponse({"account": body.account})
    new_session(response, request, body.account)
    return response


@app.post("/api/session/logout")
def logout(request: Request, account: Account):
    with db() as session:
        run(session, "DELETE FROM sessions WHERE id=:id", id=request.cookies[COOKIE])
    response = JSONResponse({"ok": True})
    set_cookie(response, COOKIE, "logged-out", SESSION_SECONDS)
    return response


class Confirm(BaseModel):
    confirmation: Literal["REVOKE"]


@app.post("/api/session/revoke")
def revoke(body: Confirm, request: Request, account: Account):
    if DEMO:
        raise HTTPException(400, "Demo has no Google grant.")
    with sync.account_lock(account):
        with db() as session:
            if run(session, """SELECT 1 FROM jobs WHERE account=:account
                AND status IN ('running','cancelling')""", account=account).scalar():
                raise HTTPException(409, "Finish or cancel the running operation first.")
        youtube.revoke(account)
        youtube.purge(account)
    return logout(request, account)


@app.get("/api/dashboard")
def dashboard(account: Account):
    with db() as session:
        subscriptions = rows(session, """SELECT subscriptions.*, (
            SELECT max(watched) FROM watch_events
            WHERE watch_events.account=subscriptions.account AND watch_events.channel=subscriptions.channel
            ) AS watched FROM subscriptions WHERE account=:account""", account=account)
        prefs = json.loads(run(session, "SELECT prefs FROM accounts WHERE id=:account", account=account).scalar_one())
        history = rows(session, """SELECT jobs.id, jobs.status,jobs.kind,jobs.created,
            count(items.id) AS total, sum(CASE WHEN items.status='removed' THEN 1 ELSE 0 END) AS removed
            FROM jobs JOIN items ON items.job=jobs.id WHERE jobs.account=:account
            GROUP BY jobs.id ORDER BY jobs.created DESC, jobs.rowid DESC""", account=account)
        categories = sync.categories(session, account)
    for row in subscriptions:
        row["url"] = channel_url(row["channel"])
        del row["account"]
    return {"subscriptions": decorate(subscriptions, prefs), "categories": categories,
            "preferences": {"months": 12, "keep": [], "review": [], **prefs},
            "quota": youtube.quota(), "history": history}


@app.post("/api/watch-history/import")
async def import_watch_history(request: Request, account: Account):
    if request.headers.get("content-type") != "application/zip":
        raise HTTPException(415, "Choose a Takeout ZIP file.")
    size = 0
    with TemporaryFile() as archive:
        async for chunk in request.stream():
            size += len(chunk)
            if size > takeout.ZIP_LIMIT:
                raise HTTPException(413, "Takeout ZIP exceeds the 512 MiB limit.")
            if chunk:
                await run_in_threadpool(archive.write, chunk)
        await run_in_threadpool(archive.seek, 0)
        return await run_in_threadpool(takeout.import_history, archive, account)


@app.post("/api/sync")
def synchronize(account: Account, full: bool = False):
    sync.sync(account, full)
    return {"ok": True}


class CategoryBody(BaseModel):
    name: Name


class CategoryOverride(BaseModel):
    category: Name | None


@app.post("/api/categories", status_code=201)
@app.put("/api/categories/{previous}")
def save_category(body: CategoryBody, account: Account, previous: Name | None = None):
    with db() as session:
        names = sync.categories(session, account)
        if previous is not None and (previous in RULES or previous not in names):
            raise HTTPException(404, "Custom category not found.")
        if any(name.casefold() == body.name.casefold() and name != previous for name in names):
            raise HTTPException(409, "That category already exists.")
        if previous is not None:
            run(session, "DELETE FROM categories WHERE account=:account AND name=:name", account=account, name=previous)
            update_category_usage(session, account, previous, body.name)
        run(session, "INSERT INTO categories VALUES (:account,:name)", account=account, name=body.name)
    return {"name": body.name}


def update_category_usage(session, account, previous, name):
    run(session, "UPDATE subscriptions SET override=:name WHERE account=:account AND override=:previous",
        name=name, account=account, previous=previous)
    prefs = json.loads(run(session, "SELECT prefs FROM accounts WHERE id=:account", account=account).scalar_one())
    for key in ("keep", "review"):
        prefs[key] = [name if category == previous else category for category in prefs.get(key, [])
                      if category != previous or name]
    run(session, "UPDATE accounts SET prefs=:prefs WHERE id=:account", prefs=json.dumps(prefs), account=account)


@app.delete("/api/categories/{name}")
def delete_category(name: Name, account: Account):
    with db() as session:
        if not run(session, "DELETE FROM categories WHERE account=:account AND name=:name",
                   account=account, name=name).rowcount:
            raise HTTPException(404, "Custom category not found.")
        update_category_usage(session, account, name, None)
    return {"ok": True}


@app.patch("/api/subscriptions/{item}")
def override(item: Key, body: CategoryOverride, account: Account):
    with db() as session:
        if body.category is not None and body.category not in sync.categories(session, account):
            raise HTTPException(422, "Choose an existing category.")
        changed = run(session, "UPDATE subscriptions SET override=:name WHERE account=:account AND id=:id",
                      account=account, name=body.category, id=item).rowcount
        if not changed:
            raise HTTPException(404, "Subscription not found.")
    return {"ok": True}


class Preferences(BaseModel):
    months: Literal[3, 6, 12, 24]
    keep: list[Name] = Field(max_length=100)
    review: list[Name] = Field(max_length=100)


@app.put("/api/preferences")
def preferences(body: Preferences, account: Account):
    with db() as session:
        names = set(sync.categories(session, account))
        if not set(body.keep + body.review) <= names or set(body.keep) & set(body.review):
            raise HTTPException(422, "Use existing categories and choose at most one preference per category.")
        run(session, "UPDATE accounts SET prefs=:prefs WHERE id=:account", prefs=body.model_dump_json(), account=account)
    return {"ok": True}


class Selection(BaseModel):
    ids: list[Key] = Field(min_length=1, max_length=20000)

    @field_validator("ids")
    @classmethod
    def unique(cls, ids):
        return list(dict.fromkeys(ids))


class Operation(Selection):
    nonce: Key
    confirmation: Literal["UNSUBSCRIBE", "RESUBSCRIBE", "RETRY"]


@app.post("/api/cleanup/preview")
def preview(body: Selection, account: Account):
    with db() as session:
        items = jobs.selection(session, account, body.ids)
    return {"items": [{"id": row["id"], "name": row["name"], "image": row["image"],
                       "url": channel_url(row["channel"])} for row in items],
            "estimated_units": len(items) * youtube.WRITE_COST, "quota": youtube.quota(), "demo": DEMO}


@app.post("/api/cleanup", status_code=202)
def cleanup(body: Operation, account: Account):
    if body.confirmation != "UNSUBSCRIBE":
        raise HTTPException(422, "Explicit unsubscribe confirmation required.")
    return jobs.get(account, jobs.start(account, body.ids, body.nonce))


@app.get("/api/jobs/{job}")
def get_job(job: Key, account: Account):
    return jobs.get(account, job)


@app.post("/api/jobs/{job}/cancel")
def cancel(job: Key, account: Account):
    return jobs.cancel(account, job)


@app.post("/api/jobs/{job}/recover", status_code=202)
def recover_job(job: Key, body: Operation, account: Account):
    if body.confirmation not in {"RESUBSCRIBE", "RETRY"}:
        raise HTTPException(422, "Explicit recovery confirmation required.")
    operation = jobs.start(account, body.ids, body.nonce, kind="restore", source=job,
                           retry=body.confirmation == "RETRY")
    return jobs.get(account, operation)


@app.get("/api/jobs/{job}/export")
def export(job: Key, account: Account, format: Literal["csv", "json"] = "json"):
    backup = jobs.get(account, job)
    headers = {"Content-Disposition": f'attachment; filename="ytthing-{job[:12]}.{format}"'}
    if format == "json":
        return JSONResponse(backup, headers=headers)
    output = io.StringIO()
    fields = ["id", "channel", "name", "url", "subscribed", "removed", "status", "error"]
    writer = csv.DictWriter(output, fieldnames=[*fields, "operation", "operation_status"])
    writer.writeheader()
    for item in backup["items"]:
        safe = {key: f"'{value}" if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
                else value for key, value in item.items()}
        writer.writerow({**safe, "operation": backup["kind"], "operation_status": backup["status"]})
    return Response(output.getvalue(), media_type="text/csv", headers=headers)


DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="dashboard")
