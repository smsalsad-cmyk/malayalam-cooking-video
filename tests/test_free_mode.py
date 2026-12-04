"""Free mode tests: Gemini script, Pexels clip choice, full offline run."""

import os

os.environ["MOCK_MODE"] = "1"

from videogen import config, script_writer, video_clips  # noqa: E402
from videogen.compose import media_duration  # noqa: E402
from videogen.pipeline import estimate_cost, generate  # noqa: E402


def test_free_mode_costs_nothing():
    assert estimate_cost(60, "free") == 0.0
    assert estimate_cost(60, "paid") > 0


def test_full_pipeline_free_mode(tmp_path):
    out = generate("ചിക്കൻ കറി", narration_lang="ml", aspect_ratio="9:16", out_dir=tmp_path, mode="free")
    assert out.exists() and media_duration(out) > 8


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
    expected = script_writer.CookingScript(
        title="മീൻ കറി", title_en="Fish curry",
        scenes=[script_writer.Scene(visual_prompt="fish in pan", narration="മീൻ ചേർക്കുക", search_terms="fish curry")])

    class FakeModels:
        def generate_content(self, model, contents, config):
            assert model == "gemini-3.5-flash-lite"
            assert config.response_schema is script_writer.CookingScript
            return type("R", (), {"parsed": expected, "text": expected.model_dump_json()})()

    class FakeClient:
        models = FakeModels()

    import google.genai
    monkeypatch.setattr(google.genai, "Client", lambda: FakeClient())
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    got = script_writer.write_script("fish curry", "ml", 30, mode="free")
    assert got == expected
