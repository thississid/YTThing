import time
from concurrent.futures import ThreadPoolExecutor

from fastapi import HTTPException

from . import youtube
from .store import DEMO, channel_url, db, now, rows, run
from .sync import account_lock, from_subscription, upsert

WORKERS = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cleanup")


def recover():
    with db() as session:
        run(session, """UPDATE items SET status='interrupted',error='The app closed during this operation.'
            WHERE status IN ('pending','running')""")
        run(session, "UPDATE jobs SET status='interrupted' WHERE status IN ('running','cancelling')")


def selection(session, account, ids):
    available = {row["id"]: row for row in rows(
        session, "SELECT * FROM subscriptions WHERE account=:account", account=account)}
    if any(key not in available for key in ids):
        raise HTTPException(409, "Selection changed. Refresh and review it again.")
    return [available[key] for key in ids]


def get(account, job):
    with db() as session:
        result = rows(session, "SELECT id,created,status,kind FROM jobs WHERE id=:id AND account=:account",
                      id=job, account=account)
        if not result:
            raise HTTPException(404, "Operation not found.")
        entries = rows(session, """SELECT id,channel,name,subscribed,removed,status,error FROM items
            WHERE job=:id ORDER BY rowid""", id=job)
    for item in entries:
        item["url"] = channel_url(item["channel"])
    return {**result[0], "items": entries}


def start(account, ids, nonce, kind="remove", source=None, retry=False):
    with account_lock(account), db() as session:
        existing = run(session, "SELECT id FROM jobs WHERE account=:account AND nonce=:nonce",
                       account=account, nonce=nonce).scalar()
        if existing:
            return existing
        active = run(session, """SELECT id FROM jobs WHERE account=:account
            AND status IN ('running','cancelling')""", account=account).scalar()
        if active:
            raise HTTPException(409, "An operation is already running for this account.")
        if source:
            source_job = get(account, source)
            if source_job["status"] in {"running", "cancelling"}:
                raise HTTPException(409, "Wait for the original operation to finish.")
            if retry:
                kind = source_job["kind"]
                eligible = {"failed", "interrupted", "cancelled", "quota"}
            else:
                if source_job["kind"] != "remove":
                    raise HTTPException(409, "Choose a removal backup to restore.")
                eligible = {"removed", "already_absent", "interrupted"}
            selected = {item["id"]: item for item in source_job["items"] if item["status"] in eligible}
            if any(key not in selected for key in ids):
                raise HTTPException(409, "Some items are no longer eligible.")
            affected = [selected[key] for key in ids]
        else:
            affected = selection(session, account, ids)
        if not DEMO and youtube.quota()["remaining"] < youtube.WRITE_COST:
            raise HTTPException(429, "There is insufficient quota to start. Try again after midnight Pacific.")
        operation = youtube.nonce()
        run(session, "INSERT INTO jobs VALUES (:id,:account,:nonce,:created,'running',:kind)",
            id=operation, account=account, nonce=nonce, created=now(), kind=kind)
        for item in affected:
            run(session, """INSERT INTO items(job,id,channel,name,subscribed,status)
                VALUES (:job,:id,:channel,:name,:subscribed,'pending')""", job=operation,
                **{field: item[field] for field in ("id", "channel", "name", "subscribed")})
    WORKERS.submit(execute, account, operation)
    return operation


def cancel(account, job):
    with db() as session:
        run(session, """UPDATE jobs SET status='cancelling'
            WHERE id=:id AND account=:account AND status='running'""", id=job, account=account)
    return get(account, job)


def status_of(job):
    with db() as session:
        return run(session, "SELECT status FROM jobs WHERE id=:job", job=job).scalar()


def stop(job, status, pending, message=None):
    with db() as session:
        run(session, """UPDATE items SET status=:pending,error=:message
            WHERE job=:job AND status IN ('pending','running')""", job=job, pending=pending, message=message)
        run(session, "UPDATE jobs SET status=:status WHERE id=:job", status=status, job=job)


def execute(account, job):
    try:
        operation = get(account, job)
        for item in operation["items"]:
            if status_of(job) == "cancelling":
                stop(job, "cancelled", "cancelled")
                return
            with db() as session:
                run(session, "UPDATE items SET status='running' WHERE job=:job AND id=:id", job=job, id=item["id"])
            for attempt in range(3):
                if status_of(job) == "cancelling":
                    stop(job, "cancelled", "cancelled")
                    return
                try:
                    with account_lock(account):
                        apply(account, job, operation["kind"], item)
                    break
                except youtube.GoogleError as error:
                    if error.quota:
                        stop(job, "quota", "quota", str(error))
                        return
                    if error.status == 401:
                        stop(job, "partial", "interrupted", str(error))
                        return
                    if error.transient and attempt < 2:
                        time.sleep(2 ** attempt)
                        continue
                    with db() as session:
                        run(session, "UPDATE items SET status='failed',error=:error WHERE job=:job AND id=:id",
                            error=str(error), job=job, id=item["id"])
            time.sleep(0.07 if DEMO else 0.25)
        with db() as session:
            failed = run(session, "SELECT count(*) FROM items WHERE job=:job AND status='failed'", job=job).scalar()
            run(session, "UPDATE jobs SET status=:status WHERE id=:job",
                status="partial" if failed else "finished", job=job)
    except Exception:  # noqa: BLE001 - Persist unexpected worker failures for recovery.
        stop(job, "interrupted", "interrupted", "Operation interrupted. Review the backup before retrying.")


def apply(account, job, kind, item):
    updated = None
    removed = None
    if kind == "remove":
        status = "removed"
        try:
            youtube.remove(account, item)
        except youtube.GoogleError as error:
            if error.status != 404:
                raise
            status = "already_absent"
        if status == "removed":
            removed = now()
    else:
        with db() as session:
            exists = run(session, "SELECT 1 FROM subscriptions WHERE account=:account AND channel=:channel",
                         account=account, channel=item["channel"]).scalar()
        status = "already_present" if exists else "restored"
        if not exists:
            result = youtube.restore(account, item)
            updated = result if DEMO else from_subscription(result)
    with db() as session:
        if kind == "remove":
            run(session, "DELETE FROM subscriptions WHERE account=:account AND id=:id",
                account=account, id=item["id"])
        elif updated:
            upsert(session, account, updated)
        run(session, "UPDATE items SET status=:status,removed=:removed,error=NULL WHERE job=:job AND id=:id",
            status=status, removed=removed, job=job, id=item["id"])
