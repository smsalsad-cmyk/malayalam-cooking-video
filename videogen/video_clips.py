"""Step 3: make one AI video clip per scene with Fal.ai (Kling 3.0 by default)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import requests

from . import config

ASPECT_SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}

NEGATIVE_PROMPT = "text, letters, watermark, logo, faces, blur, distortion, low quality"


def make_clip(visual_prompt: str, seconds: int, aspect_ratio: str, out_path: Path) -> Path:
    """Generate one clip and save it as MP4."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    seconds = max(config.CLIP_MIN_SECONDS, min(config.CLIP_MAX_SECONDS, int(seconds)))
    if config.mock_mode():
        return _mock_clip(seconds, aspect_ratio, out_path)

    import fal_client  # reads FAL_KEY from the environment

    result = fal_client.subscribe(
        config.FAL_VIDEO_MODEL,
        arguments={
            "prompt": visual_prompt,
            "duration": str(seconds),
            "aspect_ratio": aspect_ratio,
            "negative_prompt": NEGATIVE_PROMPT,
            "generate_audio": False,  # we add our own voiceover
        },
    )
    url = (result or {}).get("video", {}).get("url")
    if not url:
        raise RuntimeError(f"Video model returned no video: {result}")
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return out_path


def _mock_clip(seconds: int, aspect_ratio: str, out_path: Path) -> Path:
    """A test pattern clip with the right size and length, for offline tests."""
    w, h = ASPECT_SIZES[aspect_ratio]
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", f"testsrc2=size={w // 2}x{h // 2}:rate=24:duration={seconds}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_path),
        ],
        check=True,
    )
    return out_path
