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
    p = client.post("/api/projects", headers=H, json={"prompt": "ചിക്കൻ കറി", "lang": "ml", "aspect": "16:9", "seconds": 20}).json()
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


def test_length_is_1_to_20_seconds():
    for bad in (0, 21, 60):
        r = client.post("/api/projects", headers=H, json={"prompt": "tea", "seconds": bad})
        assert r.status_code == 422
    p = client.post("/api/projects", headers=H, json={"prompt": "tea", "seconds": 1}).json()
    assert p["seconds"] == 1 and len(p["scenes"]) == 1


def test_reference_picture_flow():
    png = _png()
    ref = client.post("/api/references", headers=H, files={"file": ("cat.png", png, "image/png")}).json()
    assert ref["id"] and ref["description"]
    p = client.post("/api/projects", headers=H, json={
        "prompt": "my cat", "seconds": 12, "source": "image",
        "reference_id": ref["id"], "reference_desc": ref["description"]}).json()
    assert p["reference"] and p["reference_desc"] == ref["description"]
    pid = p["id"]
    r = client.get(f"/api/projects/{pid}/files/{p['reference']}", params={"key": "test-pass"})
    assert r.status_code == 200 and r.content == png

    # an AI picture, then a new reference: the AI picture is made again later
    assert wait(client.post(f"/api/projects/{pid}/scenes/0/image", headers=H).json())["status"] == "done"
    p = client.post(f"/api/projects/{pid}/reference", headers=H, files={"file": ("dog.png", png, "image/png")}).json()
    assert p["reference"] and p["scenes"][0]["image"] is None
    p = client.delete(f"/api/projects/{pid}/reference", headers=H).json()
    assert p["reference"] is None and p["reference_desc"] == ""

    # a used or unknown reference id is refused clearly
    r = client.post("/api/projects", headers=H, json={"prompt": "xy", "reference_id": ref["id"]})
    assert r.status_code == 400
    assert client.post("/api/references", headers=H, files={"file": ("a.txt", b"hi", "text/plain")}).status_code == 400


def _png() -> bytes:
    import subprocess, tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=64x64",
                    "-frames:v", "1", str(d / "r.png")], check=True)
    return (d / "r.png").read_bytes()


def test_picture_maker_make_edit_reference_delete():
    job = wait(client.post("/api/pictures", headers=H, json={
        "prompt": "മഴയത്ത് ഒരു വീട്", "aspect": "9:16", "style": "watercolor", "reference_desc": "a red house"}).json())
    assert job["status"] == "done", job["message"]
    first = job["result"]
    pics = client.get("/api/pictures", headers=H).json()
    assert pics[0]["id"] == first and pics[0]["aspect"] == "9:16"

    job = wait(client.post(f"/api/pictures/{first}/edit", headers=H, json={"instruction": "make it night"}).json())
    assert job["status"] == "done", job["message"]
    pics = client.get("/api/pictures", headers=H).json()
    new = pics[0]
    assert new["id"] == job["result"] and new["parent"] == first and new["edits"] == ["make it night"]
    assert "make it night" in new["image_prompt"] and new["seed"] == pics[1]["seed"]   # same look
    assert any(x["id"] == first for x in pics)                                         # old one kept

    assert client.get(f"/api/pictures/files/{new['file']}", params={"key": "bad"}).status_code == 401
    r = client.get(f"/api/pictures/files/{new['file']}", params={"key": "test-pass", "download": True})
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/") and "attachment" in r.headers["content-disposition"]
    assert client.get("/api/pictures/files/..%2Fpictures.json", params={"key": "test-pass"}).status_code == 404

    ref = client.post(f"/api/pictures/{new['id']}/reference", headers=H).json()
    p = client.post("/api/projects", headers=H, json={"prompt": "house", "seconds": 5,
                    "reference_id": ref["id"], "reference_desc": ref["description"]}).json()
    assert p["reference"]

    assert client.delete(f"/api/pictures/{first}", headers=H).json()["ok"]
    assert all(x["id"] != first for x in client.get("/api/pictures", headers=H).json())


def test_version_matches_page_and_errors_are_readable():
    import re
    page = client.get("/").text
    assert re.search(r'const APP_VERSION = "(\w+)"', page).group(1) == client.get("/api/info").json()["version"]
    r = client.post("/api/projects", headers=H, json={"prompt": "tea", "seconds": 60})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str) and "seconds" in r.json()["detail"]


def test_long_prompts_are_accepted():
    long = "Kerala tea stall at dawn. " * 380   # about 9900 letters
    assert client.post("/api/projects", headers=H, json={"prompt": long, "seconds": 5}).status_code == 200
    r = client.post("/api/projects", headers=H, json={"prompt": "x" * 10001, "seconds": 5})
    assert r.status_code == 422 and "10000" in r.json()["detail"]


def test_voices_list_preview_and_change():
    data = client.get("/api/voices", params={"lang": "en"}, headers=H).json()
    names = [v["name"] for v in data["voices"]]
    assert "en-US-AriaNeural" in names and "en-GB-RyanNeural" in names and not any(n.startswith("ml-") for n in names)
    assert data["voices"][0]["locale"] == "en-IN"          # the language's home voices come first
    assert "UK" in next(v["label"] for v in data["voices"] if v["name"] == "en-GB-RyanNeural")
    r = client.get("/api/voices/preview", params={"name": "en-GB-RyanNeural", "lang": "en", "key": "test-pass"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
    assert client.get("/api/voices/preview", params={"name": "../x", "lang": "en", "key": "test-pass"}).status_code == 400
    assert client.get("/api/voices/preview", params={"name": "en-GB-RyanNeural", "lang": "en", "key": "no"}).status_code == 401

    p = client.post("/api/projects", headers=H, json={"prompt": "tea", "lang": "en", "seconds": 5,
                                                     "voice": "en-GB-RyanNeural"}).json()
    assert p["voice"] == "en-GB-RyanNeural"
    assert wait(client.post(f"/api/projects/{p['id']}/scenes/0/render", headers=H).json())["status"] == "done"
    p = client.put(f"/api/projects/{p['id']}/voice", headers=H, json={"voice": "en-US-AriaNeural"}).json()
    assert p["voice"] == "en-US-AriaNeural" and p["scenes"][0]["part"] is None   # will be made again
