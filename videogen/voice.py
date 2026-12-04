"""Step 2: the voiceover, with free Microsoft Edge neural voices.

If the Edge voice service fails, it is tried again, and then the free Google Translate voice
(gTTS) is used as a backup, so a video is not stopped by one voice error.
"""

from __future__ import annotations

import asyncio
import subprocess
import time
from pathlib import Path

from . import config

# Which Edge voice locales belong to each narration language.
LANG_LOCALES = {"ml": ("ml-",), "en": ("en-",)}
SAMPLE = {"ml": "നമസ്കാരം! ഇതാണ് എന്റെ ശബ്ദം.", "en": "Hello! This is how my voice sounds in your video."}

_VOICES_CACHE: tuple[float, list[dict]] | None = None


def default_voice(narration_lang: str) -> str:
    return config.EDGE_VOICES[narration_lang]


def speak(text: str, narration_lang: str, out_path: Path, voice: str | None = None) -> Path:
    """Write the narration for one scene to an MP3 file and return its path."""
    out_path = out_path.with_suffix(".mp3")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if config.mock_mode():
        return _mock_voice(text, out_path)
    voice = voice or default_voice(narration_lang)

    errors = []
    for attempt in range(3):                       # Edge voices: up to 3 tries
        try:
            import edge_tts

            edge_tts.Communicate(text, voice).save_sync(str(out_path))
            if out_path.exists() and out_path.stat().st_size > 0:
                return out_path
            errors.append("Edge voice: no audio")
        except Exception as e:
            errors.append(f"Edge voice: {str(e).splitlines()[0][:120] if str(e) else e.__class__.__name__}")
        time.sleep(2 * (attempt + 1))
    try:                                           # backup: Google Translate voice (free, no key)
        from gtts import gTTS

        gTTS(text, lang=narration_lang).save(str(out_path))
        if out_path.exists() and out_path.stat().st_size > 0:
            return out_path
        errors.append("Google voice: no audio")
    except Exception as e:
        errors.append(f"Google voice: {str(e).splitlines()[0][:120] if str(e) else e.__class__.__name__}")
    raise RuntimeError("The voice could not be made (check the PC's internet connection). " + " | ".join(errors[-2:]))


def list_voices(narration_lang: str) -> list[dict]:
    """All free Edge voices that can read this language, e.g. every English accent (US, UK, AU, IN...)."""
    if config.mock_mode():
        voices = [
            {"ShortName": "ml-IN-SobhanaNeural", "Gender": "Female", "Locale": "ml-IN"},
            {"ShortName": "ml-IN-MidhunNeural", "Gender": "Male", "Locale": "ml-IN"},
            {"ShortName": "en-US-AriaNeural", "Gender": "Female", "Locale": "en-US"},
            {"ShortName": "en-GB-RyanNeural", "Gender": "Male", "Locale": "en-GB"},
            {"ShortName": "en-IN-NeerjaNeural", "Gender": "Female", "Locale": "en-IN"},
        ]
    else:
        voices = _all_voices()
    prefixes = LANG_LOCALES[narration_lang]
    out = []
    for v in voices:
        name, locale = v.get("ShortName", ""), v.get("Locale", "")
        if not name or not locale.startswith(prefixes):
            continue
        person = name.split("-", 2)[-1].replace("Neural", "").replace("Multilingual", " (multilingual)")
        out.append({"name": name, "locale": locale, "gender": v.get("Gender", ""),
                    "label": f"{person} · {v.get('Gender', '')} · {_region(locale)}"})
    out.sort(key=lambda x: (x["locale"] != _home_locale(narration_lang), x["locale"], x["gender"], x["name"]))
    return out


def _all_voices() -> list[dict]:
    global _VOICES_CACHE
    if _VOICES_CACHE and time.time() - _VOICES_CACHE[0] < 24 * 3600:
        return _VOICES_CACHE[1]
    import edge_tts

    try:
        voices = asyncio.run(edge_tts.list_voices())
    except Exception as e:
        raise RuntimeError(f"Could not load the voice list (check the PC's internet connection): {e}") from e
    _VOICES_CACHE = (time.time(), voices)
    return voices


def _home_locale(narration_lang: str) -> str:
    return default_voice(narration_lang).rsplit("-", 1)[0]


REGIONS = {"US": "USA", "GB": "UK", "AU": "Australia", "CA": "Canada", "IN": "India", "IE": "Ireland",
           "NZ": "New Zealand", "ZA": "South Africa", "SG": "Singapore", "PH": "Philippines",
           "KE": "Kenya", "NG": "Nigeria", "TZ": "Tanzania", "HK": "Hong Kong"}


def _region(locale: str) -> str:
    code = locale.split("-")[-1]
    return REGIONS.get(code, code)


def preview(voice: str, narration_lang: str) -> Path:
    """A short sample of a voice (made once, then kept)."""
    if not voice.replace("-", "").isalnum():
        raise ValueError("Bad voice name")
    folder = config.OUTPUT_DIR / "voice_previews"
    path = folder / f"{voice}.mp3"
    if not path.exists() or path.stat().st_size == 0:
        speak(SAMPLE[narration_lang], narration_lang, path, voice)
    return path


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
