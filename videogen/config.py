"""Settings, read from environment variables (or a .env file)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = ROOT / "fonts"
SUBTITLE_FONT = "Noto Sans Malayalam"

MAX_PARALLEL_CLIPS = int(os.getenv("MAX_PARALLEL_CLIPS", "4"))

# Everything below is free.
# Pictures: Pollinations (Flux). Optional free key from https://enter.pollinations.ai -> POLLINATIONS_KEY
# Script: Google Gemini free tier (key from https://aistudio.google.com, no card needed)
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")   # tried first; others follow (llm.py)
# Voice: Microsoft Edge neural voices (free, no key)
EDGE_VOICES = {
    "ml": os.getenv("EDGE_VOICE_ML", "ml-IN-SobhanaNeural"),  # or ml-IN-MidhunNeural (male)
    "en": os.getenv("EDGE_VOICE_EN", "en-IN-NeerjaNeural"),   # or en-IN-PrabhatNeural (male)
}
# Clips: real stock videos. Either free key works; with both, Pixabay is tried first.
#   Pixabay: free key from https://pixabay.com/api/docs/ (log in, the key is shown there)
#   Pexels:  free key from https://www.pexels.com/api (new keys may be paused)
PIXABAY_VIDEOS_URL = "https://pixabay.com/api/videos/"
PEXELS_SEARCH_URL = "https://api.pexels.com/v1/videos/search"

OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", str(ROOT / "output")))


def mock_mode() -> bool:
    """MOCK_MODE=1 runs the whole pipeline offline with test clips and tones (no API cost)."""
    return os.getenv("MOCK_MODE", "0") == "1"


# No key is strictly needed: without GEMINI_API_KEY the free Pollinations text AI is used
# (slower). GEMINI_API_KEY is still recommended, and reference pictures need it.
REQUIRED_KEYS: list[str] = []
STOCK_KEYS = ["PIXABAY_API_KEY", "PEXELS_API_KEY"]


def missing_keys() -> list[str]:
    """Free API keys still needed for a real run (stock video keys are optional)."""
    if mock_mode():
        return []
    return [k for k in REQUIRED_KEYS if not os.getenv(k)]


def stock_sources() -> list[str]:
    """Stock video sites that can be used: 'pixabay' and/or 'pexels' (needs their free key)."""
    if mock_mode():
        return ["pixabay"]
    return [name for name, key in (("pixabay", "PIXABAY_API_KEY"), ("pexels", "PEXELS_API_KEY"))
            if os.getenv(key)]
