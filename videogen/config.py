"""Settings, read from environment variables (or a .env file)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = ROOT / "fonts"
SUBTITLE_FONT = "Noto Sans Malayalam"

# Script writer (Claude)
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")

# Video clips (Fal.ai). Kling 3.0 Standard by default.
FAL_VIDEO_MODEL = os.getenv("FAL_VIDEO_MODEL", "fal-ai/kling-video/v3/standard/text-to-video")
VIDEO_PRICE_PER_SECOND = float(os.getenv("VIDEO_PRICE_PER_SECOND", "0.084"))
MAX_PARALLEL_CLIPS = int(os.getenv("MAX_PARALLEL_CLIPS", "4"))
CLIP_MIN_SECONDS = 3
CLIP_MAX_SECONDS = 15

# Voiceover (Sarvam)
SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
SARVAM_MODEL = os.getenv("SARVAM_MODEL", "bulbul:v3")
SARVAM_SPEAKER = os.getenv("SARVAM_SPEAKER", "shubh")
SARVAM_PACE = float(os.getenv("SARVAM_PACE", "1.0"))

OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", str(ROOT / "output")))


def mock_mode() -> bool:
    """MOCK_MODE=1 runs the whole pipeline offline with test clips and tones (no API cost)."""
    return os.getenv("MOCK_MODE", "0") == "1"


def missing_keys() -> list[str]:
    """API keys still needed for a real run."""
    if mock_mode():
        return []
    needed = ["ANTHROPIC_API_KEY", "FAL_KEY", "SARVAM_API_KEY"]
    return [k for k in needed if not os.getenv(k)]
