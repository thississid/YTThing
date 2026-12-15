import subprocess
import sys
from pathlib import Path

TAKEOUT_CHECK = """
from fastapi.testclient import TestClient

from server.main import ORIGIN, app
from server.store import db, rows, run
from takeout_fixtures import MATCHED_CHANNEL, synthetic_exports, takeout_zip, watch

first, overlap, missing = synthetic_exports()
with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
    def upload(content):
        return client.post("/api/watch-history/import", content=content,
                           headers={"Content-Type": "application/zip"})

    assert upload(first).status_code == 401
    client.get("/api/session").raise_for_status()
    assert client.post("/api/watch-history/import", content=first,
                       headers={"Origin": "https://example.com"}).status_code == 403
    with db() as session:
        run(session, "UPDATE subscriptions SET channel=:id WHERE name='Fireship'", id=MATCHED_CHANNEL)

    assert upload(first).json() == {"new": 2, "duplicate": 0, "unmatched": 1, "skipped": 0}
    assert upload(overlap).json() == {"new": 2, "duplicate": 1, "unmatched": 1, "skipped": 0}
    failed = upload(missing)
    assert failed.status_code == 422 and "No watch-history.json" in failed.json()["detail"]

    channels = {row["name"]: row for row in client.get("/api/dashboard").json()["subscriptions"]}
    assert channels["Fireship"]["watched"] == "2025-03-01T12:00:00.000000000Z"
    assert channels["Fireship"]["uploaded"]
    assert channels["Lost LeBlanc"]["watched"] is None
    with db() as session:
        assert len(rows(session, "SELECT video FROM watch_events")) == 4
        repeats = rows(session, "SELECT watched FROM watch_events WHERE video='video000001'")
        assert len(repeats) == 2

    # Contradictory IDs across archives invalidate the earlier channel match.
    conflict = takeout_zip([watch("video000001", "2025-03-01T12:00:00Z", "UC" + "C" * 22)])
    assert upload(conflict).json() == {"new": 0, "duplicate": 1, "unmatched": 1, "skipped": 0}
    channels = {row["name"]: row for row in client.get("/api/dashboard").json()["subscriptions"]}
    assert channels["Fireship"]["watched"] == "2025-02-01T12:00:00.000000000Z"
"""


def test_takeout_import(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("APP_ORIGIN", "http://127.0.0.1:8000")
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parent))
    result = subprocess.run(
        [sys.executable, "-c", TAKEOUT_CHECK], cwd=Path(__file__).resolve().parents[1],
        capture_output=True, text=True, check=False, timeout=12,
    )
    assert result.returncode == 0, result.stderr
