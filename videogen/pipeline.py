"""One call from an idea to a finished video (used by tests and scripts)."""

from __future__ import annotations

from pathlib import Path

from . import config, project


def generate(user_prompt: str, narration_lang: str = "ml", target_seconds: int = 60,
             aspect_ratio: str = "9:16", subtitles: bool = True, progress=None,
             out_dir: Path | None = None, source: str = "stock") -> Path:
    if out_dir is not None:
        config.OUTPUT_DIR = out_dir
    p = project.create(user_prompt, narration_lang, aspect_ratio, target_seconds, subtitles, source)
    p = project.render_all(p, progress)
    return p.file(p.final)
