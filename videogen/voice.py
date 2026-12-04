"""Step 2: Malayalam or English voiceover with Sarvam text-to-speech."""

from __future__ import annotations

import base64
import os
import subprocess
from pathlib import Path

import requests

from . import config

LANGUAGE_CODES = {"ml": "ml-IN", "en": "en-IN"}


def speak(text: str, narration_lang: str, out_path: Path) -> Path:
    """Write the narration for one scene to a WAV file."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if config.mock_mode():
        return _mock_voice(text, out_path)

    response = requests.post(
        config.SARVAM_TTS_URL,
        headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]},
        json={
            "text": text[:2500],
            "language_code": LANGUAGE_CODES[narration_lang],
            "model": config.SARVAM_MODEL,
            "speaker": config.SARVAM_SPEAKER,
            "pace": config.SARVAM_PACE,
            "speech_sample_rate": 24000,
            "output_audio_codec": "wav",
        },
        timeout=120,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Sarvam voice failed ({response.status_code}): {response.text[:300]}")
    audios = response.json().get("audios") or []
    if not audios:
        raise RuntimeError("Sarvam returned no audio.")
    out_path.write_bytes(base64.b64decode(audios[0]))
    return out_path


def _mock_voice(text: str, out_path: Path) -> Path:
    """A soft tone whose length follows the text length, for offline tests."""
    seconds = max(2.0, min(12.0, len(text) / 12))
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds:.2f}",
            "-af", "volume=0.2", "-ar", "24000", "-ac", "1", str(out_path),
        ],
        check=True,
    )
    return out_path
