"""API test for the phone app server, in MOCK_MODE (no keys, no cost)."""

import os
import time

os.environ["MOCK_MODE"] = "1"
os.environ["APP_PASSWORD"] = "test-pass"

from fastapi.testclient import TestClient  # noqa: E402

from server import app  # noqa: E402

client = TestClient(app)
H = {"X-App-Password": "test-pass"}


def test_wrong_password_is_refused():
    assert client.post("/api/login", headers={"X-App-Password": "nope"}).status_code == 401
    assert client.post("/api/script", json={"prompt": "curry"}).status_code == 401


def test_app_page_and_manifest_are_served():
    assert "Cooking Video Maker" in client.get("/").text
    assert client.get("/manifest.json").json()["short_name"] == "Cook Video"


def test_script_then_video(tmp_path, monkeypatch):
    monkeypatch.setattr("videogen.config.OUTPUT_DIR", tmp_path)
    script = client.post("/api/script", headers=H, json={"prompt": "ചിക്കൻ കറി", "lang": "ml"}).json()
    assert script["scenes"]
    job = client.post("/api/videos", headers=H, json={"script": script, "lang": "ml"}).json()
    for _ in range(120):
        job = client.get(f"/api/videos/{job['id']}", headers=H).json()
        if job["status"] != "running":
            break
        time.sleep(1)
    assert job["status"] == "done", job["message"]
    assert client.get(f"/api/videos/{job['id']}/file", params={"key": "bad"}).status_code == 401
    r = client.get(f"/api/videos/{job['id']}/file", params={"key": "test-pass"})
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"
    assert client.get(f"/api/videos/{job['id']}/file", params={"key": "test-pass", "kind": "srt"}).status_code == 200


def test_info_lists_modes():
    info = client.get("/api/info").json()
    assert set(info["modes"]) == {"free", "paid"}  # mock mode needs no keys
    assert client.get("/api/estimate", params={"seconds": 60, "mode": "free"}).json()["usd"] == 0
