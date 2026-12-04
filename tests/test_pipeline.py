"""Offline tests (MOCK_MODE): subtitles, scene-by-scene projects, edits and pictures."""

import os

os.environ["MOCK_MODE"] = "1"

import pytest  # noqa: E402

from videogen import config, project  # noqa: E402
from videogen.compose import _split_text, build_srt, media_duration  # noqa: E402
from videogen.pipeline import generate  # noqa: E402


@pytest.fixture(autouse=True)
def out_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    return tmp_path


def test_split_text_keeps_lines_short():
    lines = _split_text("ആദ്യം ഉള്ളി ചെറുതായി അരിഞ്ഞ് എണ്ണയിൽ വഴറ്റുക. ഇനി ചിക്കനും മസാലയും ചേർക്കുക.")
    assert len(lines) >= 2
    assert all(len(l) <= 40 for l in lines)


def test_srt_timing_follows_scenes():
    srt = build_srt(["Hello there.", "Second scene."], [2.0, 3.0], [2.5, 3.5])
    assert "00:00:00,000 --> 00:00:02,000" in srt
    assert "00:00:02,500 --> 00:00:05,500" in srt


def test_full_video_stock_malayalam():
    out = generate("ചിക്കൻ കറി", narration_lang="ml", aspect_ratio="9:16")
    assert out.exists() and media_duration(out) > 8
    assert out.with_suffix(".srt").exists()


def test_full_video_ai_pictures_landscape():
    out = generate("trip to Munnar", narration_lang="en", aspect_ratio="16:9", source="image")
    assert out.exists() and media_duration(out) > 8


def test_scene_by_scene_then_join():
    p = project.create("x", "ml", "1:1", 30, True, "stock")
    p = project.render_one(p, 1)
    assert p.scenes[1].part and not p.scenes[0].part and p.final is None
    first_part = p.scenes[1].part
    p = project.render_all(p)
    assert p.final and p.scenes[1].part == first_part   # already-made scene was kept


def test_changing_a_scene_only_remakes_that_scene():
    p = project.render_all(project.create("x", "en", "9:16", 30, True, "stock"))
    parts = [s.part for s in p.scenes]
    p = project.update_scene(p, 2, narration="A brand new line for scene three.")
    assert p.final is None and p.scenes[2].part is None
    assert [s.part for i, s in enumerate(p.scenes) if i != 2] == [x for i, x in enumerate(parts) if i != 2]


def test_edit_by_prompt_keeps_unchanged_scenes():
    p = project.render_all(project.create("x", "ml", "9:16", 30, True, "stock"))
    before = [s.part for s in p.scenes]
    p = project.apply_edit(p, "make the ending happier")
    assert [s.part for s in p.scenes[:-1]] == before[:-1]
    assert p.scenes[-1].part is None and p.edits == ["make the ending happier"]


def test_ai_picture_and_photo_sources(tmp_path):
    p = project.create("x", "en", "9:16", 30, True, "stock")
    p = project.make_image(p, 0)
    assert p.scenes[0].source == "image" and p.file(p.scenes[0].image).exists()
    img = p.file(p.scenes[0].image).read_bytes()
    p = project.set_photo(p, 1, img, "me.png")
    assert p.scenes[1].source == "photo"
    p = project.render_all(p)
    assert p.final


def test_photo_source_needs_a_photo():
    p = project.create("x", "en", "9:16", 30, True, "stock")
    with pytest.raises(ValueError):
        project.update_scene(p, 0, source="photo")


def test_scene_plan_for_short_videos():
    from videogen.script_writer import scene_plan
    assert scene_plan(1) == (1, 1)
    assert scene_plan(5) == (1, 5)
    assert scene_plan(10) == (2, 5)
    assert scene_plan(20) == (3, 7)


def test_reference_description_goes_into_every_ai_picture(monkeypatch):
    seen = []
    monkeypatch.setattr(project, "generate_image",
                        lambda prompt, aspect, out, seed, style: seen.append(style) or out)
    ref = project.save_reference(b"fake-image", "me.jpg")
    p = project.create("x", "en", "9:16", 12, True, "image", "cartoon", ref["id"], ref["description"])
    assert p.reference and (p.dir / p.reference).exists()
    project.make_image(p, 0)
    assert "cartoon" in seen[0] and ref["description"] in seen[0]


def test_ai_video_scenes_and_fallback_to_moving_picture(monkeypatch):
    p = project.render_all(project.create("x", "en", "9:16", 12, True, "video"))
    assert p.final and all(s.source == "video" and not s.note for s in p.scenes)

    def no_video(*a, **k):
        raise RuntimeError("AI video was not available (grok-video: HTTP 402 (no free credit left))")
    monkeypatch.setattr(project, "generate_video", no_video)
    p = project.update_scene(p, 0, visual_prompt="a new scene")
    p = project.render_one(p, 0)
    s = p.scenes[0]
    assert s.part and s.source == "video" and s.image and "moving AI picture" in s.note
