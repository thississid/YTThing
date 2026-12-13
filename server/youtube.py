import base64
import hashlib
import json
import os
import secrets
import time
from datetime import datetime
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
import keyring

from .store import DEMO, ORIGIN, db, rows, run

SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
REDIRECT = f"{ORIGIN}/api/oauth/callback"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SERVICE = "YTThing YouTube OAuth"
LIMIT = int(os.getenv("YOUTUBE_DAILY_UNITS", "10000"))
WRITE_COST = 50


class GoogleError(Exception):
    def __init__(self, message, status=502, transient=False, quota=False):
        super().__init__(message)
        self.status = status
        self.transient = transient
        self.quota = quota


def client_fields():
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    secret = os.getenv("GOOGLE_CLIENT_SECRET")
    if not client_id or not secret:
        raise GoogleError("Configure the Google OAuth client in .env first.", 503)
    return {"client_id": client_id, "client_secret": secret}


def authorize(state, verifier):
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    query = urlencode({
        "client_id": client_fields()["client_id"], "state": state, "redirect_uri": REDIRECT,
        "scope": SCOPE, "response_type": "code", "access_type": "offline",
        "prompt": "select_account consent", "code_challenge": challenge, "code_challenge_method": "S256",
    })
    return f"https://accounts.google.com/o/oauth2/v2/auth?{query}"


def token_request(**params):
    try:
        response = httpx.post(TOKEN_URL, data={**client_fields(), **params}, timeout=15)
    except httpx.RequestError:
        raise GoogleError("Google authentication is temporarily unreachable.", 503, transient=True) from None
    if response.status_code >= 500 or response.status_code == 429:
        raise GoogleError("Google authentication is temporarily unavailable.", 503, transient=True)
    if not response.is_success:
        raise GoogleError("Google authorization expired or was declined. Connect the account again.", 401)
    return response.json()


def exchange(code, verifier):
    return token_request(code=code, code_verifier=verifier, redirect_uri=REDIRECT, grant_type="authorization_code")


def credential(account):
    try:
        raw = keyring.get_password(SERVICE, account)
        return json.loads(raw) if raw else {}
    except keyring.errors.KeyringError:
        raise GoogleError("Unlock the system Keychain and try again.", 503) from None


def save(account, tokens):
    try:
        keyring.set_password(SERVICE, account, json.dumps(tokens))
    except keyring.errors.KeyringError:
        raise GoogleError("The system Keychain could not save the credential.", 503) from None


def revoke(account):
    tokens = credential(account)
    if not tokens:
        return
    try:
        response = httpx.post("https://oauth2.googleapis.com/revoke",
                              data={"token": tokens.get("refresh_token") or tokens["access_token"]}, timeout=15)
        if not response.is_success and response.status_code != 400:
            raise GoogleError("Google could not revoke access. Try again.", 502)
        keyring.delete_password(SERVICE, account)
    except (httpx.RequestError, keyring.errors.KeyringError):
        raise GoogleError("Could not finish revoking the credential. Try again.", 502) from None


def access(account, force=False):
    tokens = credential(account)
    if not tokens:
        raise GoogleError("Connect your Google account again.", 401)
    if force or tokens["expires"] <= time.time() + 60:
        fresh = token_request(refresh_token=tokens["refresh_token"], grant_type="refresh_token")
        tokens.update(fresh, expires=time.time() + fresh["expires_in"])
        save(account, tokens)
    return tokens["access_token"]


def pacific_day():
    return datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()


def quota():
    if DEMO:
        return {"limit": LIMIT, "spent": 0, "remaining": LIMIT}
    with db() as session:
        spent = run(session, "SELECT spent FROM quota WHERE day=:day", day=pacific_day()).scalar() or 0
    return {"limit": LIMIT, "spent": spent, "remaining": max(0, LIMIT - spent)}


def charge(cost):
    with db() as session:
        changed = run(session, """INSERT INTO quota(day,spent)
            SELECT :day,:cost WHERE :cost<=:limit
            ON CONFLICT(day) DO UPDATE SET spent=spent+:cost WHERE spent+:cost<=:limit""",
                      day=pacific_day(), cost=cost, limit=LIMIT).rowcount
    if not changed:
        raise GoogleError("Local quota budget exhausted. It resets at midnight Pacific time.", 429, quota=True)


def request(method, resource, *, account=None, token=None, params=None, body=None):
    if DEMO:
        raise RuntimeError("Demo mode cannot call YouTube")
    bearer = token or access(account)
    cost = 1 if method == "GET" else WRITE_COST
    url = f"https://youtube.googleapis.com/youtube/v3/{resource}"
    for attempt in range(2):
        charge(cost)
        try:
            response = httpx.request(method, url, headers={"Authorization": f"Bearer {bearer}"},
                                     params=params, json=body, timeout=15)
        except httpx.RequestError:
            raise GoogleError("YouTube did not respond.", 502, transient=True) from None
        if response.status_code == 401 and account and not attempt:
            bearer = access(account, force=True)
        else:
            break
    if response.is_success:
        return response.json() if response.content else {}
    try:
        reason = response.json()["error"]["errors"][0]["reason"]
    except (ValueError, KeyError, IndexError):
        reason = ""
    if reason in {"quotaExceeded", "dailyLimitExceeded", "dailyLimitExceededUnreg", "dailyLimitExceeded402"}:
        with db() as session:
            run(session, """INSERT INTO quota VALUES (:day,:limit)
                ON CONFLICT(day) DO UPDATE SET spent=max(spent,:limit)""", day=pacific_day(), limit=LIMIT)
        raise GoogleError("YouTube quota exhausted. Check Google Cloud or retry after midnight Pacific.", 429, quota=True)
    status = response.status_code
    if status in {401, 404}:
        message = "Google access expired. Connect your account again." if status == 401 else "YouTube could not find this resource."
    else:
        message = f"YouTube request failed ({status}{f', {reason}' if reason else ''})."
    raise GoogleError(message, status if 400 <= status <= 499 else 502,
                      transient=status >= 500 or status == 429 or reason in {"rateLimitExceeded", "userRateLimitExceeded"})


def pages(resource, *, account, **params):
    cursor = None
    seen = set()
    while True:
        page = request("GET", resource, account=account,
                       params={**params, **({"pageToken": cursor} if cursor else {})})
        yield from page.get("items", [])
        cursor = page.get("nextPageToken")
        if not cursor:
            return
        if cursor in seen:
            raise GoogleError("YouTube returned a repeated page token.")
        seen.add(cursor)


def thumb(snippet):
    images = snippet.get("thumbnails", {})
    for size in ("medium", "high", "default"):
        url = images.get(size, {}).get("url", "")
        if url.startswith("https://"):
            return url
    return None


def connect(code, verifier):
    tokens = exchange(code, verifier)
    if SCOPE not in tokens.get("scope", "").split():
        raise GoogleError("The YouTube permission was not granted.", 403)
    result = request("GET", "channels", token=tokens["access_token"], params={"part": "snippet", "mine": "true"})
    channels = result.get("items", [])
    if len(channels) != 1:
        raise GoogleError("Choose an account with exactly one YouTube channel in the Google account chooser.", 400)
    channel = channels[0]
    account = channel["id"]
    old = credential(account)
    refresh_token = tokens.get("refresh_token") or old.get("refresh_token")
    if not refresh_token:
        raise GoogleError("Google did not provide offline access. Revoke the previous grant and connect again.", 403)
    save(account, {"access_token": tokens["access_token"], "refresh_token": refresh_token,
                   "expires": time.time() + tokens["expires_in"]})
    return account, channel["snippet"]["title"]


def nonce():
    return secrets.token_urlsafe(32)


def remove(account, item):
    if DEMO:
        return
    request("DELETE", "subscriptions", account=account, params={"id": item["id"]})


def restore(account, item):
    if DEMO:
        from .sync import demo_row
        return demo_row(item["channel"], item["name"], subscribed=None)
    existing = request("GET", "subscriptions", account=account,
                       params={"part": "snippet", "mine": "true", "forChannelId": item["channel"]}).get("items", [])
    if existing:
        return existing[0]
    return request("POST", "subscriptions", account=account, params={"part": "snippet"},
                   body={"snippet": {"resourceId": {"kind": "youtube#channel", "channelId": item["channel"]}}})


def purge(account):
    with db() as session:
        run(session, "UPDATE sessions SET account=NULL WHERE account=:account", account=account)
        run(session, "DELETE FROM accounts WHERE id=:account", account=account)


def connected_accounts():
    with db() as session:
        return rows(session, "SELECT id,name,synced FROM accounts ORDER BY name")
