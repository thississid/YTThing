"""Read the minimum watch-event data needed from a local Takeout archive."""

import json
import re
from datetime import UTC, datetime
from pathlib import PurePosixPath
from urllib.parse import parse_qs, urlsplit
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException
from sqlalchemy import text

from .store import db, run

ZIP_LIMIT = 512 * 1024 * 1024
JSON_LIMIT = 32 * 1024 * 1024
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
VIDEO_ID = re.compile(r"[a-zA-Z0-9_-]{11}")
CHANNEL_PATH = re.compile(r"/channel/(UC[a-zA-Z0-9_-]{22})/?")
TIMESTAMP = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})")


def url_parts(value):
    if isinstance(value, str):
        try:
            url = urlsplit(value)
            if url.scheme == "https" and url.netloc.lower() in YOUTUBE_HOSTS | {"youtu.be"}:
                return url
        except ValueError:
            pass
    return None


def video_id(value):
    url = url_parts(value)
    if not url:
        return None
    if url.netloc.lower() == "youtu.be":
        candidate = url.path.removeprefix("/")
    elif url.path == "/watch":
        candidates = parse_qs(url.query).get("v", [])
        candidate = candidates[0] if len(candidates) == 1 else ""
    else:
        candidate = url.path.removeprefix("/shorts/") if url.path.startswith("/shorts/") else ""
    return candidate if VIDEO_ID.fullmatch(candidate) else None


def watch_time(value):
    match = TIMESTAMP.fullmatch(value) if isinstance(value, str) else None
    if not match:
        return None
    seconds, fraction, zone = match.groups()
    try:
        utc = datetime.fromisoformat(seconds + zone).astimezone(UTC).isoformat(timespec="seconds")
    except (ValueError, OverflowError):
        return None
    return f"{utc.removesuffix('+00:00')}.{(fraction or '').ljust(9, '0')}Z"


def channel_evidence(subtitles):
    channels = set()
    if isinstance(subtitles, list):
        for subtitle in subtitles:
            url = url_parts(subtitle.get("url")) if isinstance(subtitle, dict) else None
            match = CHANNEL_PATH.fullmatch(url.path) if url and url.netloc.lower() in YOUTUBE_HOSTS else None
            if match:
                channels.add(match[1])
    # NULL means missing evidence. An empty string records conflicting evidence.
    if not channels:
        return None
    return next(iter(channels)) if len(channels) == 1 else ""


def read_events(source):
    try:
        with ZipFile(source) as archive:
            members = [item for item in archive.infolist() if not item.is_dir()
                       and PurePosixPath(item.filename).name.casefold() == "watch-history.json"]
            if not members:
                raise HTTPException(422, "No watch-history.json found. Export YouTube history in JSON format.")
            if sum(item.file_size for item in members) > JSON_LIMIT:
                raise HTTPException(413, "Watch history JSON exceeds the 32 MiB limit.")
            for member in members:
                with archive.open(member) as entry:
                    history = json.load(entry)
                if not isinstance(history, list):
                    raise HTTPException(422, "Watch history JSON must contain a list of entries.")
                yield from history
    except (BadZipFile, UnicodeError, ValueError, RecursionError, RuntimeError, NotImplementedError):
        raise HTTPException(422, "Could not read the watch history. Choose a valid, unencrypted Takeout ZIP.") from None


def import_history(source, account):
    events = {}
    duplicate = skipped = 0
    for entry in read_events(source):
        video = video_id(entry.get("titleUrl")) if isinstance(entry, dict) else None
        watched = watch_time(entry.get("time")) if video else None
        if not video or not watched:
            skipped += 1
            continue
        channel = channel_evidence(entry.get("subtitles"))
        key = video, watched
        if key in events:
            duplicate += 1
            previous = events[key]
            if previous is not None and channel is not None and previous != channel:
                channel = ""
            elif channel is None:
                channel = previous
        events[key] = channel

    if not events:
        return {"new": 0, "duplicate": 0, "unmatched": 0, "skipped": skipped}

    records = [{"account": account, "video": video, "watched": watched, "channel": channel}
               for (video, watched), channel in events.items()]
    with db() as session:
        new = session.execute(text("""INSERT INTO watch_events(account,video,watched,channel)
            VALUES (:account,:video,:watched,:channel) ON CONFLICT DO NOTHING"""), records).rowcount
        evidence = [record for record in records if record["channel"] is not None]
        if evidence:
            session.execute(text("""UPDATE watch_events
                SET channel=CASE WHEN channel IS NULL THEN :channel ELSE '' END
                WHERE account=:account AND video=:video AND watched=:watched AND channel IS NOT :channel"""),
                evidence)
        unmatched = run(session, """SELECT count(*) FROM json_each(:events) AS imported
            JOIN watch_events AS event ON event.account=:account
                AND event.video=json_extract(imported.value, '$[0]')
                AND event.watched=json_extract(imported.value, '$[1]')
            WHERE NOT EXISTS (SELECT 1 FROM subscriptions AS sub
                WHERE sub.account=event.account AND sub.channel=event.channel)""",
                        account=account, events=json.dumps(list(events))).scalar_one()
    return {"new": new, "duplicate": duplicate + len(records) - new,
            "unmatched": unmatched, "skipped": skipped}
