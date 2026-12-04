"""Phone app server: a JSON API plus the mobile web app (PWA) in web/.

Run locally:   uvicorn server:app --host 0.0.0.0 --port 8000
The phone opens the server's address in Chrome/Safari and adds it to the home screen.
API keys stay on this server. The app asks for APP_PASSWORD before it can spend money.
"""

from __future__ import annotations

import hmac
import os
import threading
import uuid
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from videogen import config
from videogen.pipeline import estimate_cost, make_video
from videogen.script_writer import CookingScript, write_script

WEB_DIR = Path(__file__).resolve().parent / "web"

app = FastAPI(title="Cooking Video Maker", docs_url=None, redoc_url=None)


# ---- password ---------------------------------------------------------------

def _password_ok(given: str | None) -> bool:
    expected = os.getenv("APP_PASSWORD", "")
    if not expected:
        return False  # refuse everything until a password is set
    return hmac.compare_digest((given or "").encode(), expected.encode())


def require_password(x_app_password: str | None = Header(default=None)) -> None:
    if not _password_ok(x_app_password):
        raise HTTPException(status_code=401, detail="Wrong password")


# ---- jobs (one video at a time is enough for one owner) ----------------------

class Job(BaseModel):
    id: str
    status: Literal["running", "done", "failed"] = "running"
    progress: float = 0.0
    message: str = "Starting"
    video_path: str | None = None


JOBS: dict[str, Job] = {}
JOB_LOCK = threading.Lock()


def _run_job(job: Job, script: CookingScript, lang: str, aspect: str, subtitles: bool, mode: str) -> None:
    def progress(msg: str, frac: float) -> None:
        job.message, job.progress = msg, frac

    try:
        path = make_video(script, lang, aspect, subtitles, progress=progress, mode=mode)
        job.video_path, job.status, job.message, job.progress = str(path), "done", "Done", 1.0
    except Exception as e:  # report any API or ffmpeg error to the phone
        job.status, job.message = "failed", str(e)[:500]


# ---- API --------------------------------------------------------------------

class ScriptRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=2000)
    lang: Literal["ml", "en"] = "ml"
    seconds: int = Field(default=60, ge=20, le=120)
    mode: Literal["free", "paid"] = "free"


class VideoRequest(BaseModel):
    script: CookingScript
    lang: Literal["ml", "en"] = "ml"
    aspect: Literal["9:16", "16:9", "1:1"] = "9:16"
    subtitles: bool = True
    mode: Literal["free", "paid"] = "free"


@app.get("/api/info")
def info() -> dict:
    return {
        "mock": config.mock_mode(),
        "price_per_second": config.VIDEO_PRICE_PER_SECOND,
        "password_set": bool(os.getenv("APP_PASSWORD")),
        "modes": config.available_modes(),
        "default_mode": config.DEFAULT_MODE,
        "missing_keys": {m: config.missing_keys(m) for m in config.MODES},
    }


@app.post("/api/login", dependencies=[Depends(require_password)])
def login() -> dict:
    return {"ok": True}


@app.get("/api/estimate")
def estimate(seconds: int = Query(60, ge=1, le=600), mode: Literal["free", "paid"] = "free") -> dict:
    return {"usd": estimate_cost(seconds, mode)}


@app.post("/api/script", dependencies=[Depends(require_password)])
def make_script(req: ScriptRequest) -> CookingScript:
    if missing := config.missing_keys(req.mode):
        raise HTTPException(500, f"Server is missing API keys for this mode: {', '.join(missing)}")
    try:
        return write_script(req.prompt, req.lang, req.seconds, mode=req.mode)
    except Exception as e:
        raise HTTPException(502, str(e)[:500]) from e


@app.post("/api/videos", dependencies=[Depends(require_password)])
def start_video(req: VideoRequest) -> Job:
    if missing := config.missing_keys(req.mode):
        raise HTTPException(500, f"Server is missing API keys for this mode: {', '.join(missing)}")
    if not req.script.scenes:
        raise HTTPException(400, "The script has no scenes.")
    with JOB_LOCK:
        if any(j.status == "running" for j in JOBS.values()):
            raise HTTPException(409, "A video is already being made. Please wait for it to finish.")
        job = Job(id=uuid.uuid4().hex)
        JOBS[job.id] = job
    threading.Thread(target=_run_job, args=(job, req.script, req.lang, req.aspect, req.subtitles, req.mode),
                     daemon=True).start()
    return job


@app.get("/api/videos/{job_id}", dependencies=[Depends(require_password)])
def video_status(job_id: str) -> Job:
    if job_id not in JOBS:
        raise HTTPException(404, "Video not found (the server may have restarted).")
    return JOBS[job_id]


@app.get("/api/videos/{job_id}/file")
def video_file(job_id: str, key: str = Query(...), kind: Literal["mp4", "srt"] = "mp4"):
    # <video> tags cannot send headers, so the password comes as ?key=
    if not _password_ok(key):
        raise HTTPException(401, "Wrong password")
    job = JOBS.get(job_id)
    if not job or not job.video_path:
        raise HTTPException(404, "Video not ready")
    path = Path(job.video_path)
    if kind == "srt":
        path = path.with_suffix(".srt")
    media = "video/mp4" if kind == "mp4" else "application/x-subrip"
    return FileResponse(path, media_type=media, filename=f"cooking-video.{kind}")


# ---- the phone app itself ---------------------------------------------------

app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
