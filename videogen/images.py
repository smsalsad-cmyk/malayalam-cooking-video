"""Free AI pictures for scenes (Pollinations, Flux model), plus motion so a picture becomes a clip.

Pollinations' Flux images are free. A free key from https://enter.pollinations.ai (POLLINATIONS_KEY)
gives more reliable access; without one, the older no-key address is tried.
"""

from __future__ import annotations

import os
import subprocess
import time
import urllib.parse
from pathlib import Path

import requests

from . import config

ASPECT_SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
# Image sizes asked from the generator (smaller = faster; video is scaled up).
GEN_SIZES = {"9:16": (720, 1280), "16:9": (1280, 720), "1:1": (1024, 1024)}

STYLE_SUFFIX = ", high quality photo, natural light, sharp focus, no text, no watermark"


def generate_image(prompt: str, aspect_ratio: str, out_path: Path, seed: int = 42, style: str = "") -> Path:
    """Make one picture for a scene and save it as an image file."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    full_prompt = prompt.strip() + (f", {style.strip()}" if style.strip() else "") + STYLE_SUFFIX
    if config.mock_mode():
        return _mock_image(full_prompt, aspect_ratio, out_path, seed)

    w, h = GEN_SIZES[aspect_ratio]
    q = urllib.parse.quote(full_prompt[:900], safe="")
    small = {"width": w * 3 // 4 // 8 * 8, "height": h * 3 // 4 // 8 * 8}
    key = os.getenv("POLLINATIONS_KEY", "")
    base = {"seed": seed, "nologo": "true"}
    # Several tries: with the key, without the key, then smaller and with the default model.
    attempts = []
    if key:
        attempts.append((f"https://gen.pollinations.ai/image/{q}", {"Authorization": f"Bearer {key}"},
                         {**base, "width": w, "height": h, "model": "flux"}))
    attempts.append((f"https://image.pollinations.ai/prompt/{q}", {}, {**base, "width": w, "height": h, "model": "flux"}))
    if key:
        attempts.append((f"https://gen.pollinations.ai/image/{q}", {"Authorization": f"Bearer {key}"}, {**base, **small}))
    attempts.append((f"https://image.pollinations.ai/prompt/{q}", {}, {**base, **small}))

    errors = []
    for n, (url, headers, params) in enumerate(attempts):
        try:
            r = requests.get(url, params=params, headers=headers, timeout=120)
        except requests.RequestException as e:
            errors.append(f"{e.__class__.__name__}")
            time.sleep(3)
            continue
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/") and r.content:
            out_path.write_bytes(r.content)
            return out_path
        errors.append(f"HTTP {r.status_code}")
        if r.status_code in (429, 500, 502, 503, 504) and n < len(attempts) - 1:
            time.sleep(min(15, int(r.headers.get("Retry-After", "5") or 5)))   # busy: wait a little
    hint = "" if key else " Tip: add a free POLLINATIONS_KEY in .env (from enter.pollinations.ai)."
    raise RuntimeError(f"Picture could not be made after {len(attempts)} tries ({', '.join(errors)}). "
                       f"Pollinations may be busy: try again in a minute, or use a stock video or your photo.{hint}")


def generate_video(prompt: str, aspect_ratio: str, seconds: float, out_path: Path, style: str = "",
                   seed: int = 42) -> Path:
    """Real AI video for one scene from Pollinations (needs the free POLLINATIONS_KEY).

    Tries the video models in POLLINATIONS_VIDEO_MODELS one after another. Raises an error when
    none works, so the caller can use a moving picture instead."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    full_prompt = prompt.strip() + (f", {style.strip()}" if style.strip() else "") + ", cinematic, smooth motion"
    if config.mock_mode():
        w, h = ASPECT_SIZES[aspect_ratio]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"testsrc2=size={w // 2}x{h // 2}:rate=24:duration={max(1, min(10, round(seconds)))}",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_path)], check=True)
        return out_path
    key = os.getenv("POLLINATIONS_KEY", "")
    if not key:
        raise RuntimeError("AI video needs a free POLLINATIONS_KEY in .env (from enter.pollinations.ai)")
    q = urllib.parse.quote(full_prompt[:900], safe="")
    params = {"duration": max(2, min(10, round(seconds))), "seed": seed,
              "aspectRatio": "9:16" if aspect_ratio == "9:16" else "16:9"}   # 1:1 is cut from 16:9
    errors = []
    for model in [m.strip() for m in os.getenv("POLLINATIONS_VIDEO_MODELS", "grok-video").split(",") if m.strip()]:
        try:
            r = requests.get(f"https://gen.pollinations.ai/image/{q}", params={**params, "model": model},
                             headers={"Authorization": f"Bearer {key}"}, timeout=600)
        except requests.RequestException as e:
            errors.append(f"{model}: {e.__class__.__name__}")
            continue
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("video/") and r.content:
            out_path.write_bytes(r.content)
            return out_path
        errors.append(f"{model}: HTTP {r.status_code}" + (" (no free credit left)" if r.status_code == 402 else ""))
    raise RuntimeError("AI video was not available (" + ", ".join(errors) + ")")


def image_clip(image: Path, seconds: float, aspect_ratio: str, out_path: Path, motion: int = 0) -> Path:
    """Turn a still picture into a clip with a slow zoom and pan ("Ken Burns" motion)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    w, h = ASPECT_SIZES[aspect_ratio]
    fps = 30
    frames = max(1, int(round(seconds * fps)))
    big_w, big_h = int(w * 1.25) // 2 * 2, int(h * 1.25) // 2 * 2
    step = 0.15 / frames  # zoom from 1.0 to about 1.15 over the clip
    # Alternate the motion between scenes so the video does not feel repetitive.
    moves = [
        ("min(zoom+{s},1.15)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),           # zoom in, centre
        ("if(eq(on,0),1.15,max(zoom-{s},1.0))", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),  # zoom out
        ("1.12", "(iw-iw/zoom)*on/{f}", "ih/2-(ih/zoom/2)"),                        # pan right
        ("1.12", "(iw-iw/zoom)*(1-on/{f})", "ih/2-(ih/zoom/2)"),                    # pan left
    ]
    z, x, y = (part.format(s=f"{step:.6f}", f=frames) for part in moves[motion % len(moves)])
    vf = (
        f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase,crop={big_w}:{big_h},"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},format=yuv420p"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(image), "-vf", vf,
         "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out_path)],
        check=True,
    )
    return out_path


def _mock_image(prompt: str, aspect_ratio: str, out_path: Path, seed: int) -> Path:
    """A coloured test picture for offline tests."""
    w, h = GEN_SIZES[aspect_ratio]
    colours = ["0xb4432b", "0x2f7d4f", "0x2b5fb4", "0x8a4fb4", "0xc28a1e"]
    colour = colours[(abs(hash(prompt)) + seed) % len(colours)]
    out_path = out_path.with_suffix(".png")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
         f"color=c={colour}:s={w}x{h},drawgrid=width=80:height=80:thickness=2:color=white@0.4",
         "-frames:v", "1", str(out_path)],
        check=True,
    )
    return out_path
