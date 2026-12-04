"""Runs all steps: script, voice, clips, final video."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from . import config
from .compose import SceneMedia, compose, scene_length
from .script_writer import CookingScript, write_script
from .video_clips import stock_clip
from .voice import speak

Progress = Callable[[str, float], None]


def make_video(
    script: CookingScript,
    narration_lang: str,
    aspect_ratio: str = "9:16",
    subtitles: bool = True,
    progress: Progress | None = None,
    out_dir: Path | None = None,
) -> Path:
    progress = progress or (lambda msg, frac: None)
    run_dir = (out_dir or config.OUTPUT_DIR) / time.strftime("%Y%m%d-%H%M%S")
    n = len(script.scenes)

    # Voice first: its length decides how long each clip must be.
    audios = []
    for i, scene in enumerate(script.scenes):
        progress(f"Voiceover {i + 1} of {n}", 0.05 + 0.2 * i / n)
        audios.append(speak(scene.narration, narration_lang, run_dir / f"voice_{i:02}.mp3"))
    lengths = [scene_length(a) for a in audios]

    progress("Finding video clips", 0.3)
    done = 0
    used_ids: set[int] = set()

    def one_clip(i: int) -> Path:
        scene = script.scenes[i]
        out = run_dir / f"clip_{i:02}.mp4"
        terms = scene.search_terms or " ".join(scene.visual_prompt.split()[:4])
        return stock_clip(terms, lengths[i], aspect_ratio, out, used_ids)

    clips: list[Path] = [Path()] * n
    with ThreadPoolExecutor(max_workers=config.MAX_PARALLEL_CLIPS) as pool:
        futures = {pool.submit(one_clip, i): i for i in range(n)}
        for fut in futures:
            i = futures[fut]
            clips[i] = fut.result()
            done += 1
            progress(f"Video clip {done} of {n} ready", 0.3 + 0.55 * done / n)

    progress("Joining clips, voice and subtitles", 0.9)
    media = [SceneMedia(clip=c, audio=a, narration=s.narration)
             for c, a, s in zip(clips, audios, script.scenes)]
    final = compose(media, aspect_ratio, run_dir / "final.mp4", run_dir / "work", subtitles)
    progress("Done", 1.0)
    return final


def generate(user_prompt: str, narration_lang: str = "ml", target_seconds: int = 60,
             aspect_ratio: str = "9:16", subtitles: bool = True,
             progress: Progress | None = None, out_dir: Path | None = None) -> Path:
    """One call from prompt to finished video."""
    script = write_script(user_prompt, narration_lang, target_seconds)
    return make_video(script, narration_lang, aspect_ratio, subtitles, progress, out_dir)
