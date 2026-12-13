import json
import os
import subprocess
import sys
from pathlib import Path

DEMO_CHECK = """
import time

from fastapi.testclient import TestClient

from server.main import app, ORIGIN

with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
    assert client.get("/api/session").json()["demo"]
    before = client.get("/api/dashboard").json()["subscriptions"]
    assert len(before) == 24
    item = before[0]
    ids = [item["id"]]
    response = client.post("/api/cleanup/preview", json={"ids": ids})
    assert response.status_code == 200
    assert response.json()["estimated_units"] == 50
    assert client.post("/api/cleanup", json={"ids": ids, "nonce": "test-dry-run"}).status_code == 422
    assert len(client.get("/api/dashboard").json()["subscriptions"]) == len(before)
    payload = {"ids": ids, "nonce": "test-duplicate", "confirmation": "UNSUBSCRIBE"}
    removal = client.post("/api/cleanup", json=payload)
    assert removal.status_code == 202, removal.text
    job = removal.json()["id"]
    assert client.post("/api/cleanup", json=payload).json()["id"] == job

    def wait(job_id):
        for _ in range(100):
            result = client.get(f"/api/jobs/{job_id}").json()
            if result["status"] not in {"running", "cancelling"}:
                return result
            time.sleep(0.02)
        raise AssertionError("Operation did not finish")

    assert wait(job)["items"][0]["status"] == "removed"
    assert len(client.get("/api/dashboard").json()["subscriptions"]) == len(before) - 1
    backup = client.get(f"/api/jobs/{job}/export").json()["items"][0]
    assert backup["subscribed"] == item["subscribed"]
    assert backup["removed"]
    assert item["channel"] in client.get(f"/api/jobs/{job}/export?format=csv").text
    restored = client.post(f"/api/jobs/{job}/recover", json={
        "ids": ids, "nonce": "test-recover", "confirmation": "RESUBSCRIBE",
    })
    assert restored.status_code == 202, restored.text
    assert wait(restored.json()["id"])["items"][0]["status"] == "restored"
    assert len(client.get("/api/dashboard").json()["subscriptions"]) == len(before)
    print('{"passed": true}')
"""


def test_demo_cleanup_and_recovery(tmp_path):
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-c", DEMO_CHECK],
        cwd=root, env={**os.environ, "DEMO_MODE": "true", "DATA_DIR": str(tmp_path),
                       "APP_ORIGIN": "http://127.0.0.1:8000"},
        capture_output=True, text=True, check=False, timeout=12,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["passed"]
