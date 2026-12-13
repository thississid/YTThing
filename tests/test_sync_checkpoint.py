import subprocess
import sys
from pathlib import Path

SYNC_CHECK = """
from unittest.mock import patch

from server import sync, youtube
from server.store import db, engine, migrate, rows

migrate()
sync.register("test", "Test")

def item(index):
    return {"id": f"sub-{index}", "snippet": {
        "resourceId": {"channelId": f"channel-{index}"}, "title": f"Channel {index}",
    }}

def interrupted_listing(*args, **kwargs):
    yield from map(item, range(50))
    raise youtube.GoogleError("Connection lost")

sync.DEMO = False
with sync.account_lock("test"):
    try:
        sync.sync("test", False)
    except youtube.GoogleError as error:
        assert error.status == 409
    else:
        raise AssertionError("Duplicate sync should return immediately")
with patch.object(youtube, "pages", return_value=iter([item(99)])), \\
     patch.object(youtube, "request", return_value={"items": []}):
    sync.sync("test", False)

with patch.object(youtube, "pages", interrupted_listing):
    try:
        sync.sync("test", False)
    except youtube.GoogleError:
        pass
    else:
        raise AssertionError("Expected listing to fail")

engine.dispose()
with db() as session:
    saved = rows(session, "SELECT id FROM subscriptions")
assert len(saved) == 51
assert {"id": "sub-99"} in saved

with patch.object(youtube, "pages", return_value=iter([item(0), item(1)])), \\
     patch.object(youtube, "request", return_value={"items": []}):
    sync.sync("test", False)
with db() as session:
    saved = rows(session, "SELECT id, checked FROM subscriptions")
assert len(saved) == 2
assert all(row["checked"] for row in saved)
"""


def test_partial_sync_is_durable_and_reconciles_on_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DEMO_MODE", "true")
    result = subprocess.run(
        [sys.executable, "-c", SYNC_CHECK],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True, text=True, check=False, timeout=12,
    )
    assert result.returncode == 0, result.stderr
