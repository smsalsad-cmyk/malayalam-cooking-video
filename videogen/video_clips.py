"""Find a real stock video for a scene on Pexels (free)."""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path

import requests

from . import config

ASPECT_SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}

PEXELS_ORIENTATION = {"9:16": "portrait", "16:9": "landscape", "1:1": "square"}
_used_lock = threading.Lock()


def stock_clip(search_terms: str, seconds: int, aspect_ratio: str, out_path: Path,
               used_ids: set[int]) -> Path:
    """Find a real stock video on Pexels, then cut or loop it to the right length."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if config.mock_mode():
        return _mock_clip(max(1, int(seconds)), aspect_ratio, out_path)

    words = search_terms.split()
    # Try the full words first, then shorter versions, so something is always found.
    queries = [q for q in dict.fromkeys([search_terms, " ".join(words[:2]), words[-1] if words else "",
                                         words[0] if words else "", "nature"]) if q.strip()]
    video = None
    for query in queries:
        video = _pexels_pick(query, seconds, aspect_ratio, used_ids)
        if video:
            break
    if not video:
        raise RuntimeError(f"No stock video found for '{search_terms}'. Please change this scene's words.")

    raw = out_path.with_name(out_path.stem + "_raw.mp4")
    with requests.get(video["link"], stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(raw, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    # Loop if the stock clip is shorter than the narration; drop its own sound.
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(raw),
         "-t", f"{seconds:.2f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", str(out_path)],
        check=True,
    )
    raw.unlink(missing_ok=True)
    return out_path


def _pexels_pick(query: str, seconds: float, aspect_ratio: str, used_ids: set[int]) -> dict | None:
    r = requests.get(
        config.PEXELS_SEARCH_URL,
        headers={"Authorization": os.environ["PEXELS_API_KEY"]},
        params={"query": query, "orientation": PEXELS_ORIENTATION[aspect_ratio],
                "size": "medium", "per_page": 20},
        timeout=60,
    )
    if r.status_code == 429:
        raise RuntimeError("Pexels free limit reached (200 searches per hour). Please wait and try again.")
    r.raise_for_status()
    target_w = ASPECT_SIZES[aspect_ratio][0]
    videos = r.json().get("videos", [])
    # Prefer clips long enough for the narration, then any clip.
    videos.sort(key=lambda v: v.get("duration", 0) < seconds)  # stable: keeps Pexels' relevance order
    with _used_lock:
        for v in videos:
            if v["id"] in used_ids:
                continue
            files = [f for f in v.get("video_files", [])
                     if f.get("file_type") == "video/mp4" and f.get("width") and f.get("link")]
            if not files:
                continue
            # The smallest file that is at least as wide as our output, else the widest.
            big = [f for f in files if f["width"] >= min(target_w, 1080)]
            best = min(big, key=lambda f: f["width"]) if big else max(files, key=lambda f: f["width"])
            used_ids.add(v["id"])
            return {"id": v["id"], "link": best["link"], "url": v.get("url"),
                    "author": (v.get("user") or {}).get("name")}
    return None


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
