from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from itertools import batched
from threading import Lock

from . import youtube
from .rules import RULES, suggest
from .store import DEMO, db, now, rows, run

DEMO_ACCOUNT = "demo"
ACCOUNT_LOCKS = {}
LOCK = Lock()


def account_lock(account):
    with LOCK:
        return ACCOUNT_LOCKS.setdefault(account, Lock())


@contextmanager
def sync_lock(account):
    lock = account_lock(account)
    if not lock.acquire(blocking=False):
        raise youtube.GoogleError("A sync or cleanup step is already running for this account.", 409)
    try:
        yield
    finally:
        lock.release()


def register(account, name):
    with db() as session:
        run(session, """INSERT INTO accounts(id,name) VALUES (:id,:name)
            ON CONFLICT(id) DO UPDATE SET name=excluded.name""", id=account, name=name)


def ago(days):
    return (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")


SAMPLE = [
    ("Fireship", "Fast-paced software and coding tutorials", 3590000, 4),
    ("Marques Brownlee", "Smartphones, tech and gadgets", 20400000, 3),
    ("Two Minute Papers", "Artificial intelligence and machine learning research", 1680000, 9),
    ("Kurzgesagt", "Science and education from a different perspective", 24300000, 20),
    ("The Financial Diet", "Money, personal finance and investing", 1090000, 18),
    ("Yoga With Adriene", "Fitness, yoga and workouts for every level", 13100000, 7),
    ("Every Frame a Painting", "Video essays on movies and film", 2110000, 500),
    ("Noclip", "Gaming and video game documentaries", 820000, 21),
    ("NPR Music", "Music, jazz and songs", 12200000, 2),
    ("The Daily Brief", "News, politics and journalism", 860000, 540),
    ("Syntax", "A podcast about programming and software", 92000, 6),
    ("Lost LeBlanc", "Travel and backpacking", 2210000, 75),
    ("Architectural Digest", "Home design, fashion and lifestyle", 7440000, 6),
    ("Dropout", "Comedy and sketches", 15600000, 3),
    ("Open Signals", "An independent video archive", 4500, None),
    ("Shelf Life", "A collection of small observations", 2300, 920),
    ("StatQuest", "Machine learning and statistics education", 1410000, 16),
    ("Computerphile", "Programming, technology and computer science", 2500000, 12),
    ("Great Art Explained", "Art and cultural stories", 1700000, 31),
    ("The Film Workshop", "Cinema, movies and film craft", 87000, 840),
    ("The Film Workshop", "Film craft and cinema interviews", 21000, 41),
    ("Pixel Sessions", "Gaming and speedrun commentary", 13500, 63),
    ("Morning Dispatch", "News and politics from around the world", 9000, None),
    ("Practical Engineering", "Education about construction and technology", 4380000, 28),
]


def demo_row(channel, name, subscribed=None):
    return {"id": f"sub-{channel}" if subscribed else f"restored-{youtube.nonce()[:16]}", "channel": channel,
            "name": name, "description": "", "image": None, "subscribers": None, "videos": None,
            "subscribed": subscribed or now(), "uploaded": None, "available": 1, "checked": now(),
            "suggestion": None}


def init_demo():
    with db() as session:
        if run(session, "SELECT id FROM accounts WHERE id=:account", account=DEMO_ACCOUNT).scalar():
            return
        run(session, "INSERT INTO accounts(id,name,synced) VALUES (:id,:name,:synced)",
            id=DEMO_ACCOUNT, name="Demo account", synced=now())
        for index, (name, description, subscribers, days) in enumerate(SAMPLE):
            row = demo_row(f"demo-{index + 1:02}", name, ago(60 + index * 81))
            row.update(description=description, subscribers=subscribers, videos=96 + index * 29,
                       uploaded=ago(days) if days is not None else None, available=int(index != 14),
                       suggestion=suggest(name, description))
            upsert(session, DEMO_ACCOUNT, row)


def from_subscription(item):
    snippet = item["snippet"]
    name = snippet.get("title", "Untitled channel")
    description = snippet.get("description", "")
    return {"id": item["id"], "channel": snippet["resourceId"]["channelId"], "name": name,
            "description": description, "image": youtube.thumb(snippet), "subscribers": None, "videos": None,
            "subscribed": snippet.get("publishedAt"), "uploaded": None, "available": 1,
            "checked": None, "suggestion": suggest(name, description)}


def upsert(session, account, row):
    fields = tuple(row)
    names = ",".join(fields)
    values = ",".join(f":{field}" for field in fields)
    updates = ",".join(f"{field}=excluded.{field}" for field in fields if field != "id")
    run(session, f"""INSERT INTO subscriptions(account,{names}) VALUES (:account,{values})
        ON CONFLICT(account,id) DO UPDATE SET {updates}""", account=account, **row)


def sync(account, full):
    with sync_lock(account):
        if DEMO:
            with db() as session:
                run(session, "UPDATE accounts SET synced=:now WHERE id=:account", now=now(), account=account)
            return
        with db() as session:
            cached = {row["id"]: row for row in rows(session, "SELECT * FROM subscriptions WHERE account=:account",
                                                     account=account)}
        cutoff = ago(7)
        seen = set()
        stale = []
        subscriptions = youtube.pages("subscriptions", account=account, part="snippet", mine="true", maxResults=50)
        for batch in batched(map(from_subscription, subscriptions), 50):
            with db() as session:
                for row in batch:
                    key = row["id"]
                    if key in seen:
                        continue
                    seen.add(key)
                    previous = cached.get(key)
                    if previous is None:
                        upsert(session, account, row)
                    if full or previous is None or (previous["checked"] or "") < cutoff:
                        stale.append(row)

        # A complete listing is required before removing entries missing from YouTube.
        with db() as session:
            for key in cached.keys() - seen:
                run(session, "DELETE FROM subscriptions WHERE account=:account AND id=:id", account=account, id=key)

        for batch in batched(stale, 50):
            channels = youtube.request("GET", "channels", account=account,
                                       params={"part": "snippet,statistics,contentDetails",
                                               "id": ",".join(row["channel"] for row in batch)}).get("items", [])
            by_id = {channel["id"]: channel for channel in channels}
            for row in batch:
                enrich(account, row, by_id.get(row["channel"]))
                with db() as session:
                    upsert(session, account, row)

        with db() as session:
            run(session, "UPDATE accounts SET synced=:now WHERE id=:account", now=now(), account=account)


def enrich(account, row, channel):
    row.update(checked=now(), available=int(channel is not None))
    if channel is None:
        return
    snippet = channel.get("snippet", {})
    stats = channel.get("statistics", {})
    row.update(name=snippet.get("title", row["name"]), description=snippet.get("description", row["description"]),
               image=youtube.thumb(snippet) or row["image"], videos=int(stats["videoCount"]) if "videoCount" in stats else None)
    if not stats.get("hiddenSubscriberCount") and "subscriberCount" in stats:
        row["subscribers"] = int(stats["subscriberCount"])
    row["suggestion"] = suggest(row["name"], row["description"])
    playlist = channel.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    if playlist and row["videos"] != 0:
        try:
            uploads = youtube.request("GET", "playlistItems", account=account,
                                      params={"playlistId": playlist, "part": "contentDetails", "maxResults": 1})
        except youtube.GoogleError as error:
            if error.status not in {403, 404} or error.quota or error.transient:
                raise
        else:
            items = uploads.get("items", [])
            if items:
                row["uploaded"] = items[0]["contentDetails"].get("videoPublishedAt")


def categories(session, account):
    return list(RULES) + [row["name"] for row in rows(
        session, "SELECT name FROM categories WHERE account=:account ORDER BY name", account=account)]
