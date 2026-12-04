"""API tests for the app server, in MOCK_MODE (no keys, no cost)."""

import os
import time

os.environ["MOCK_MODE"] = "1"
os.environ["APP_PASSWORD"] = "test-pass"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from server import app  # noqa: E402
from videogen import config  # noqa: E402

client = TestClient(app)
H = {"X-App-Password": "test-pass"}


@pytest.fixture(autouse=True)
def out_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)


def wait(job):
    for _ in range(180):
        job = client.get(f"/api/jobs/{job['id']}", headers=H).json()
        if job["status"] != "running":
            return job
        time.sleep(0.5)
    raise AssertionError("job did not finish")


def test_wrong_password_is_refused():
    assert client.post("/api/login", headers={"X-App-Password": "nope"}).status_code == 401
    assert client.post("/api/projects", json={"prompt": "curry"}).status_code == 401


def test_app_page_and_manifest_are_served():
    page = client.get("/")
    assert "UltraVideo" in page.text
    assert page.headers["cache-control"] == "no-cache"
    assert client.get("/manifest.json").json()["short_name"] == "UltraVideo"


def test_scene_by_scene_edit_and_files():
    p = client.post("/api/projects", headers=H, json={"prompt": "ചിക്കൻ കറി", "lang": "ml", "aspect": "16:9"}).json()
    pid = p["id"]
    assert p["aspect"] == "16:9" and p["scenes"]

    # make one scene, then an AI picture for another, then the whole video
    assert wait(client.post(f"/api/projects/{pid}/scenes/0/render", headers=H).json())["status"] == "done"
    assert wait(client.post(f"/api/projects/{pid}/scenes/1/image", headers=H).json())["status"] == "done"
    p = client.get(f"/api/projects/{pid}", headers=H).json()
    assert p["scenes"][0]["part"] and p["scenes"][1]["source"] == "image"
    job = wait(client.post(f"/api/projects/{pid}/render", headers=H).json())
    assert job["status"] == "done", job["message"]
    p = client.get(f"/api/projects/{pid}", headers=H).json()
    assert p["final"]

    # files need the password
    assert client.get(f"/api/projects/{pid}/files/{p['final']}", params={"key": "bad"}).status_code == 401
    r = client.get(f"/api/projects/{pid}/files/{p['final']}", params={"key": "test-pass", "download": True})
    assert r.status_code == 200 and r.headers["content-type"] == "video/mp4"
    assert "attachment" in r.headers["content-disposition"]
    assert client.get(f"/api/projects/{pid}/files/..%2Fproject.json", params={"key": "test-pass"}).status_code in (400, 404)

    # change the finished video with a prompt
    job = wait(client.post(f"/api/projects/{pid}/edit", headers=H, json={"instruction": "happier ending"}).json())
    assert job["status"] == "done", job["message"]
    p2 = client.get(f"/api/projects/{pid}", headers=H).json()
    assert p2["final"] and p2["final"] != p["final"] and p2["edits"] == ["happier ending"]

    # upload my own photo for a scene
    png = client.get(f"/api/projects/{pid}/files/{p2['scenes'][1]['image']}", params={"key": "test-pass"}).content
    r = client.post(f"/api/projects/{pid}/scenes/2/photo", headers=H,
                    files={"file": ("me.png", png, "image/png")})
    assert r.status_code == 200 and r.json()["scenes"][2]["source"] == "photo"

    assert any(x["id"] == pid for x in client.get("/api/projects", headers=H).json())


def test_info_reports_no_missing_keys_in_mock_mode():
    assert client.get("/api/info").json()["missing_keys"] == []
