"""Tests for Gemini script, Pixabay/Pexels clip choice and a full offline run."""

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
    video_clips._CACHE.clear()
    used = {2}
    pick = video_clips._pexels_pick("frying onions", 8, "9:16", used)
    assert seen["orientation"] == "portrait"
    assert pick["id"] == "pexels:3"             # 2 is used, 1 is too short
    assert pick["link"].endswith("3-hd.mp4")    # not the 4K file, not the small one
    assert "pexels:3" in used


def _hit(vid, duration, w, h):
    return {"id": vid, "duration": duration, "pageURL": f"https://pixabay.com/v/{vid}", "user": "B",
            "videos": {
                "large": {"url": "", "width": 0, "height": 0, "size": 0},
                "medium": {"url": f"https://p/{vid}-m.mp4", "width": w * 2, "height": h * 2},
                "small": {"url": f"https://p/{vid}-s.mp4", "width": w, "height": h},
                "tiny": {"url": f"https://p/{vid}-t.mp4", "width": w // 2, "height": h // 2},
            }}


def test_pixabay_pick_prefers_same_shape_and_caches(monkeypatch):
    calls = []

    def fake_get(url, params, timeout):
        calls.append(params)
        assert url == config.PIXABAY_VIDEOS_URL
        return _Resp({"hits": [_hit(1, 20, 1280, 720), _hit(2, 3, 720, 1280), _hit(3, 15, 720, 1280)]})

    monkeypatch.setenv("PIXABAY_API_KEY", "k")
    monkeypatch.setattr(video_clips.requests, "get", fake_get)
    video_clips._CACHE.clear()
    used = set()
    pick = video_clips._pixabay_pick("tea " * 40, 8, "9:16", used)
    assert len(calls[0]["q"]) <= 100 and calls[0]["key"] == "k"
    assert pick["id"] == "pixabay:3"            # portrait and long enough
    assert pick["link"].endswith("3-m.mp4")     # 720 is too small for 1080 wide; smallest big-enough file
    again = video_clips._pixabay_pick("tea " * 40, 8, "9:16", used)
    assert again["id"] == "pixabay:2"           # 3 is used now; still portrait
    assert len(calls) == 1                      # second search came from the 24 h cache


def test_stock_without_key_says_what_to_do(monkeypatch, tmp_path):
    monkeypatch.setenv("MOCK_MODE", "0")
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    assert config.stock_sources() == []
    assert "PEXELS_API_KEY" not in config.missing_keys()
    import pytest
    with pytest.raises(RuntimeError, match="PIXABAY_API_KEY"):
        video_clips.stock_clip("tea", 5, "9:16", tmp_path / "c.mp4", set())


def _expected():
    return script_writer.VideoScript(
        title="മീൻ കറി", title_en="Fish curry",
        scenes=[script_writer.Scene(visual_prompt="fish in pan", narration="മീൻ ചേർക്കുക", search_terms="fish curry")])


def test_gemini_falls_back_to_the_next_free_model(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_MODELS", "gone-model,busy-model,good-model")
    expected, tried = _expected(), []

    class FakeModels:
        def generate_content(self, model, contents, config):
            tried.append(model)
            if model == "gone-model":
                raise RuntimeError("404 NOT_FOUND: model is not found")
            if model == "busy-model":
                raise RuntimeError("429 RESOURCE_EXHAUSTED")
            assert config.response_schema is script_writer.VideoScript
            return type("R", (), {"parsed": expected, "text": expected.model_dump_json()})()

    import google.genai
    monkeypatch.setattr(google.genai, "Client", lambda: type("C", (), {"models": FakeModels()})())
    got = script_writer.write_script("fish curry", "ml", 12)
    assert got == expected and tried == ["gone-model", "busy-model", "good-model"]
    assert script_writer.last_model == "good-model"


def test_without_gemini_the_free_pollinations_text_ai_is_used(monkeypatch):
    from videogen import llm
    monkeypatch.setenv("MOCK_MODE", "0")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("POLLINATIONS_KEY", raising=False)
    seen = {}

    class R:
        status_code, headers, text = 200, {}, ""
        def json(self):
            body = "```json\n" + _expected().model_dump_json() + "\n```"   # models often add fences
            return {"choices": [{"message": {"content": body}}]}

    def fake_post(url, json, headers, timeout):
        seen.update(url=url, body=json)
        return R()

    monkeypatch.setattr(llm.requests, "post", fake_post)
    got = script_writer.write_script("fish curry", "en", 6)
    assert got == _expected() and seen["url"] == llm.POLLINATIONS_FREE_URL
    assert "JSON schema" in seen["body"]["messages"][0]["content"]
    assert script_writer.last_model == "Pollinations (no key)"


def test_every_model_failing_gives_one_clear_message(monkeypatch):
    from videogen import llm
    monkeypatch.setenv("MOCK_MODE", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_MODELS", "m1")
    monkeypatch.setenv("POLLINATIONS_FREE_TEXT", "0")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("POLLINATIONS_KEY", raising=False)

    class FakeModels:
        def generate_content(self, **kw):
            raise RuntimeError("429 RESOURCE_EXHAUSTED")

    import google.genai, pytest
    monkeypatch.setattr(google.genai, "Client", lambda: type("C", (), {"models": FakeModels()})())
    with pytest.raises(llm.AllFailed, match="m1: free limit reached"):
        script_writer.write_script("tea", "en", 6)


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


def test_voice_retries_then_uses_google_voice(monkeypatch, tmp_path):
    from videogen import voice
    import edge_tts, gtts
    monkeypatch.setenv("MOCK_MODE", "0")
    monkeypatch.setattr(voice.time, "sleep", lambda s: None)
    tries = []

    class BadEdge:
        def __init__(self, text, v):
            tries.append(v)
        def save_sync(self, path):
            raise RuntimeError("403 Invalid response status")

    class FakeG:
        def __init__(self, text, lang):
            self.lang = lang
        def save(self, path):
            open(path, "wb").write(b"mp3")

    monkeypatch.setattr(edge_tts, "Communicate", BadEdge)
    monkeypatch.setattr(gtts, "gTTS", FakeG)
    out = voice.speak("hello", "en", tmp_path / "v.mp3", "en-GB-RyanNeural")
    assert out.read_bytes() == b"mp3" and tries == ["en-GB-RyanNeural"] * 3
