"""Tests for Gemini script, Pexels clip choice and a full offline run."""

import os

os.environ["MOCK_MODE"] = "1"

from videogen import config, script_writer, video_clips  # noqa: E402


class _Resp:
    def __init__(self, data, status=200):
        self._data, self.status_code = data, status

    def json(self):
        return self._data

    def raise_for_status(self):
        pass


def _video(vid, duration, width=1080):
    return {"id": vid, "duration": duration, "url": f"https://pexels.com/v/{vid}", "user": {"name": "A"},
            "video_files": [
                {"file_type": "video/mp4", "width": 640, "link": f"https://x/{vid}-sd.mp4"},
                {"file_type": "video/mp4", "width": width, "link": f"https://x/{vid}-hd.mp4"},
                {"file_type": "video/mp4", "width": 3840, "link": f"https://x/{vid}-4k.mp4"},
            ]}


def test_pexels_pick_prefers_long_unused_hd(monkeypatch):
    seen = {}

    def fake_get(url, headers, params, timeout):
        seen.update(params)
        return _Resp({"videos": [_video(1, 3), _video(2, 12), _video(3, 20)]})

    monkeypatch.setenv("PEXELS_API_KEY", "k")
    monkeypatch.setattr(video_clips.requests, "get", fake_get)
    used = {2}
    pick = video_clips._pexels_pick("frying onions", 8, "9:16", used)
    assert seen["orientation"] == "portrait"
    assert pick["id"] == 3                      # 2 is used, 1 is too short
    assert pick["link"].endswith("3-hd.mp4")    # not the 4K file, not the small one
    assert 3 in used


def test_gemini_script_is_parsed(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "0")
    expected = script_writer.VideoScript(
        title="മീൻ കറി", title_en="Fish curry",
        scenes=[script_writer.Scene(visual_prompt="fish in pan", narration="മീൻ ചേർക്കുക", search_terms="fish curry")])

    class FakeModels:
        def generate_content(self, model, contents, config):
            assert model == "gemini-3.5-flash-lite"
            assert config.response_schema is script_writer.VideoScript
            return type("R", (), {"parsed": expected, "text": expected.model_dump_json()})()

    class FakeClient:
        models = FakeModels()

    import google.genai
    monkeypatch.setattr(google.genai, "Client", lambda: FakeClient())
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    got = script_writer.write_script("fish curry", "ml", 30)
    assert got == expected


def test_pollinations_picture_falls_back_to_no_key_address(monkeypatch, tmp_path):
    from videogen import images
    calls = []

    class R:
        def __init__(self, ok):
            self.status_code = 200 if ok else 401
            self.headers = {"content-type": "image/jpeg" if ok else "application/json"}
            self.content, self.text = b"\xff\xd8jpeg", "no"

    def fake_get(url, params, headers, timeout):
        calls.append((url, dict(headers)))
        assert params["width"] == 720 and params["height"] == 1280 and params["model"] == "flux"
        return R(ok="image.pollinations.ai" in url)

    monkeypatch.setenv("MOCK_MODE", "0")
    monkeypatch.setenv("POLLINATIONS_KEY", "sk_test")
    monkeypatch.setattr(images.requests, "get", fake_get)
    out = images.generate_image("a boat on a lake", "9:16", tmp_path / "a.jpg", seed=5)
    assert out.read_bytes() == b"\xff\xd8jpeg"
    assert calls[0][0].startswith("https://gen.pollinations.ai/image/") and calls[0][1]["Authorization"] == "Bearer sk_test"
    assert calls[1][0].startswith("https://image.pollinations.ai/prompt/")
