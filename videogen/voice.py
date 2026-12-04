"""Step 2: Malayalam or English voiceover with free Microsoft Edge neural voices."""

from __future__ import annotations

import subprocess
from pathlib import Path

from . import config


def speak(text: str, narration_lang: str, out_path: Path) -> Path:
    """Write the narration for one scene to an MP3 file and return its path."""
    out_path = out_path.with_suffix(".mp3")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if config.mock_mode():
        return _mock_voice(text, out_path)

    import edge_tts

    try:
        edge_tts.Communicate(text, config.EDGE_VOICES[narration_lang]).save_sync(str(out_path))
    except Exception as e:
        raise RuntimeError(f"Voice failed (check the internet connection): {e}") from e
    if not out_path.exists() or out_path.stat().st_size == 0:
        raise RuntimeError("The voice service returned no audio. Please try again.")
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
