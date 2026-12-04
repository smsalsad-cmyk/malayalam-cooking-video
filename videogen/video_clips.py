"""Find a real stock video for a scene on Pixabay or Pexels (both free with a key)."""

from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path

import requests

from . import config

ASPECT_SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}

PEXELS_ORIENTATION = {"9:16": "portrait", "16:9": "landscape", "1:1": "square"}
_used_lock = threading.Lock()
# Pixabay asks apps to cache searches for 24 hours.
_CACHE: dict[tuple, tuple[float, list]] = {}
CACHE_SECONDS = 24 * 3600


def stock_clip(search_terms: str, seconds: int, aspect_ratio: str, out_path: Path,
               used_ids: set) -> Path:
    """Find a real stock video (Pixabay, then Pexels), then cut or loop it to the right length."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if config.mock_mode():
        return _mock_clip(max(1, int(seconds)), aspect_ratio, out_path)

    words = search_terms.split()
    # Try the full words first, then shorter versions, so something is always found.
    queries = [q for q in dict.fromkeys([search_terms, " ".join(words[:2]), words[-1] if words else "",
                                         words[0] if words else "", "nature"]) if q.strip()]
    sources = config.stock_sources()
    if not sources:
        raise RuntimeError("Stock videos need a free PIXABAY_API_KEY (pixabay.com/api/docs) in the .env file. "
                           "Or choose AI picture for this scene.")
    pickers = {"pixabay": _pixabay_pick, "pexels": _pexels_pick}
    video = None
    for query in queries:
        for source in sources:
            video = pickers[source](query, seconds, aspect_ratio, used_ids)
            if video:
                break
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


def _cached(key: tuple, fetch) -> list:
    now = time.time()
    hit = _CACHE.get(key)
    if hit and now - hit[0] < CACHE_SECONDS:
        return hit[1]
    items = fetch()
    _CACHE[key] = (now, items)
    return items


def _pixabay_search(query: str) -> list:
    r = requests.get(config.PIXABAY_VIDEOS_URL,
                     params={"key": os.environ["PIXABAY_API_KEY"], "q": query[:100], "video_type": "film",
                             "safesearch": "true", "per_page": 30},
                     timeout=60)
    if r.status_code == 429:
        raise RuntimeError("Pixabay free limit reached (100 searches per minute). Please wait a minute.")
    if r.status_code in (400, 401, 403):
        raise RuntimeError(f"Pixabay refused the key or search ({r.status_code}). Check PIXABAY_API_KEY in .env.")
    r.raise_for_status()
    return r.json().get("hits", [])


def _pixabay_pick(query: str, seconds: float, aspect_ratio: str, used_ids: set) -> dict | None:
    hits = _cached(("pixabay", query), lambda: _pixabay_search(query))
    w_out, h_out = ASPECT_SIZES[aspect_ratio]
    need = min(min(w_out, h_out), 1080)   # short side we need, so cropping stays sharp

    def shape(h: dict) -> int:            # 0 = same shape as the video we make, 1 = other shape
        m = (h.get("videos") or {}).get("medium") or {}
        w, hh = m.get("width") or 0, m.get("height") or 0
        portrait = hh > w
        if aspect_ratio == "9:16":
            return 0 if portrait else 1
        if aspect_ratio == "16:9":
            return 0 if w > hh else 1
        return 0
    # Same shape first, then clips long enough for the narration; otherwise keep Pixabay's order.
    ordered = sorted(hits, key=lambda h: (shape(h), (h.get("duration") or 0) < seconds))
    with _used_lock:
        for h in ordered:
            uid = f"pixabay:{h.get('id')}"
            if uid in used_ids:
                continue
            files = [f for f in (h.get("videos") or {}).values()
                     if isinstance(f, dict) and f.get("url") and f.get("width") and f.get("height")]
            if not files:
                continue
            big = [f for f in files if min(f["width"], f["height"]) >= need]
            best = (min(big, key=lambda f: f["width"] * f["height"]) if big
                    else max(files, key=lambda f: f["width"] * f["height"]))
            used_ids.add(uid)
            return {"id": uid, "link": best["url"], "url": h.get("pageURL"), "author": h.get("user")}
    return None


def _pexels_pick(query: str, seconds: float, aspect_ratio: str, used_ids: set) -> dict | None:
    def fetch() -> list:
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
        return r.json().get("videos", [])
    target_w = ASPECT_SIZES[aspect_ratio][0]
    videos = list(_cached(("pexels", query, aspect_ratio), fetch))
    # Prefer clips long enough for the narration, then any clip.
    videos.sort(key=lambda v: v.get("duration", 0) < seconds)  # stable: keeps Pexels' relevance order
    with _used_lock:
        for v in videos:
            uid = f"pexels:{v['id']}"
            if uid in used_ids or v["id"] in used_ids:
                continue
            files = [f for f in v.get("video_files", [])
                     if f.get("file_type") == "video/mp4" and f.get("width") and f.get("link")]
            if not files:
                continue
            # The smallest file that is at least as wide as our output, else the widest.
            big = [f for f in files if f["width"] >= min(target_w, 1080)]
            best = min(big, key=lambda f: f["width"]) if big else max(files, key=lambda f: f["width"])
            used_ids.add(uid)
            return {"id": uid, "link": best["link"], "url": v.get("url"),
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
