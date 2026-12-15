import os
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

PROJECT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT / ".env")
os.umask(0o077)
ROOT = PROJECT / Path(os.getenv("DATA_DIR", "data"))
ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
DEMO = os.getenv("DEMO_MODE", "true").lower() == "true"
ORIGIN = os.getenv("APP_ORIGIN", "http://127.0.0.1:8000").rstrip("/")
engine = create_engine(f"sqlite:///{ROOT / ('demo.sqlite' if DEMO else 'live.sqlite')}")


@event.listens_for(engine, "connect")
def configure(connection, _):
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")


MIGRATIONS = [
    [
        "CREATE TABLE accounts (id TEXT PRIMARY KEY, name TEXT NOT NULL, synced TEXT, prefs TEXT DEFAULT '{}')",
        """CREATE TABLE subscriptions (
        account TEXT NOT NULL REFERENCES accounts ON DELETE CASCADE, id TEXT NOT NULL,
        channel TEXT NOT NULL, name TEXT NOT NULL, image TEXT, description TEXT, subscribers INTEGER,
        videos INTEGER, subscribed TEXT, uploaded TEXT, available INTEGER NOT NULL DEFAULT 1,
        checked TEXT, suggestion TEXT, override TEXT, PRIMARY KEY(account,id))""",
        """CREATE TABLE categories (account TEXT NOT NULL REFERENCES accounts ON DELETE CASCADE,
        name TEXT NOT NULL COLLATE NOCASE, PRIMARY KEY(account,name))""",
        """CREATE TABLE jobs (id TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES accounts ON DELETE CASCADE,
        nonce TEXT NOT NULL, created TEXT NOT NULL, status TEXT NOT NULL, kind TEXT NOT NULL,
        UNIQUE(account,nonce))""",
        """CREATE TABLE items (job TEXT NOT NULL REFERENCES jobs ON DELETE CASCADE, id TEXT NOT NULL,
        channel TEXT NOT NULL, name TEXT NOT NULL, subscribed TEXT, removed TEXT, status TEXT NOT NULL,
        error TEXT, PRIMARY KEY(job,id))""",
        "CREATE TABLE quota (day TEXT PRIMARY KEY, spent INTEGER NOT NULL)",
        "CREATE TABLE sessions (id TEXT PRIMARY KEY, account TEXT, expires INTEGER NOT NULL)",
    ],
    ["CREATE INDEX subscription_channel ON subscriptions (account,channel)",
     "CREATE INDEX job_account ON jobs (account,created)"],
    [
        """CREATE TABLE watch_events (
        account TEXT NOT NULL REFERENCES accounts ON DELETE CASCADE,
        video TEXT NOT NULL, watched TEXT NOT NULL, channel TEXT,
        PRIMARY KEY(account,video,watched))""",
        "CREATE INDEX watch_events_channel ON watch_events (account,channel,watched)",
    ],
]


def migrate():
    with engine.begin() as connection:
        version = connection.exec_driver_sql("PRAGMA user_version").scalar_one()
        for index, statements in enumerate(MIGRATIONS[version:], version + 1):
            for statement in statements:
                connection.exec_driver_sql(statement)
            connection.exec_driver_sql(f"PRAGMA user_version={index}")


@contextmanager
def db():
    with Session(engine) as session, session.begin():
        yield session


def run(session, query, **params):
    return session.execute(text(query), params)


def rows(session, query, **params):
    return [dict(row) for row in run(session, query, **params).mappings()]


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def channel_url(channel):
    return f"https://www.youtube.com/channel/{channel}"
