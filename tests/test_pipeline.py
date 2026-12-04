"""Offline end-to-end test: runs the whole pipeline in MOCK_MODE (no API keys, no cost)."""

import os

os.environ["MOCK_MODE"] = "1"

from videogen.compose import _split_text, build_srt, media_duration  # noqa: E402
from videogen.pipeline import generate  # noqa: E402


def test_split_text_keeps_lines_short():
    lines = _split_text("ആദ്യം ഉള്ളി ചെറുതായി അരിഞ്ഞ് എണ്ണയിൽ വഴറ്റുക. ഇനി ചിക്കനും മസാലയും ചേർക്കുക.")
    assert len(lines) >= 2
    assert all(len(l) <= 40 for l in lines)


def test_srt_timing_follows_scenes():
    srt = build_srt(["Hello there.", "Second scene."], [2.0, 3.0], [2.5, 3.5])
    assert "00:00:00,000 --> 00:00:02,000" in srt
    assert "00:00:02,500 --> 00:00:05,500" in srt


def test_full_pipeline_malayalam(tmp_path):
    out = generate("ചിക്കൻ കറി", narration_lang="ml", aspect_ratio="9:16", out_dir=tmp_path)
    assert out.exists()
    assert media_duration(out) > 8


def test_full_pipeline_english_landscape(tmp_path):
    out = generate("chicken curry", narration_lang="en", aspect_ratio="16:9", out_dir=tmp_path)
    assert out.exists()
