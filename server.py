"""UltraVideo server: a JSON API plus the phone app (web/), used by the Android app too.

Run locally:   uvicorn server:app --host 0.0.0.0 --port 8000
API keys stay on this server. The app asks for APP_PASSWORD before it does anything.
"""

from __future__ import annotations

import hmac
import os
import threading
import uuid
from pathlib import Path
from typing import Callable, Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from videogen import config, llm, pictures, project, voice
from videogen.project import Project

WEB_DIR = Path(__file__).resolve().parent / "web"
# Must match APP_VERSION in web/index.html. The page is read from disk on every visit but the
# server code only on start, so after unzipping an update the server must be restarted.
APP_VERSION = "9"
MAX_PHOTO_BYTES = 12 * 1024 * 1024

app = FastAPI(title="UltraVideo", docs_url=None, redoc_url=None)


@app.exception_handler(RequestValidationError)
async def readable_validation_error(request, exc: RequestValidationError):
    """Explain a bad request in plain words (the app shows this text)."""
    parts = []
    for err in exc.errors():
        field = str(err.get("loc", ["", "?"])[-1])
        parts.append(f"{field}: {err.get('msg', 'not valid')}")
    hint = " The app and the server may be different versions: update both, then close and open the app."
    print(f"[!!] Bad request to {request.url.path}: {'; '.join(parts)}", flush=True)
    return JSONResponse(status_code=422, content={"detail": "Bad request (" + "; ".join(parts) + ")." + hint})


# ---- password ---------------------------------------------------------------

def _password_ok(given: str | None) -> bool:
    expected = os.getenv("APP_PASSWORD", "")
    if not expected:
        return False  # refuse everything until a password is set
    return hmac.compare_digest((given or "").encode(), expected.encode())


def require_password(x_app_password: str | None = Header(default=None)) -> None:
    if not _password_ok(x_app_password):
        raise HTTPException(status_code=401, detail="Wrong password")


Auth = [Depends(require_password)]


# ---- background jobs (one at a time is enough for one owner) ------------------

class Job(BaseModel):
    id: str
    project_id: str
    kind: str
    status: Literal["running", "done", "failed"] = "running"
    progress: float = 0.0
    message: str = "Starting"
    result: str = ""              # e.g. the id of a new picture


JOBS: dict[str, Job] = {}
JOB_LOCK = threading.Lock()


def _start_job(project_id: str, kind: str, work: Callable[[Callable[[str, float], None]], object]) -> Job:
    with JOB_LOCK:
        if any(j.status == "running" for j in JOBS.values()):
            raise HTTPException(409, "Something is already being made. Please wait for it to finish.")
        job = Job(id=uuid.uuid4().hex, project_id=project_id, kind=kind)
        JOBS[job.id] = job

    def progress(msg: str, frac: float) -> None:
        job.message, job.progress = msg, frac

    def run() -> None:
        try:
            with project.lock():
                result = work(progress)
            job.result = result if isinstance(result, str) else ""
            job.status, job.message, job.progress = "done", "Done", 1.0
        except Exception as e:  # report any API or ffmpeg error to the phone
            job.status, job.message = "failed", str(e)[:500]

    threading.Thread(target=run, daemon=True).start()
    return job


def _project(pid: str) -> Project:
    try:
        return project.load(pid)
    except KeyError:
        raise HTTPException(404, "Video project not found.") from None


def _scene_index(p: Project, i: int) -> int:
    if not 0 <= i < len(p.scenes):
        raise HTTPException(404, "Scene not found.")
    return i


def _check_keys() -> None:
    if missing := config.missing_keys():
        raise HTTPException(500, f"Server is missing API keys: {', '.join(missing)}")


# ---- API --------------------------------------------------------------------

class NewProject(BaseModel):
    prompt: str = Field(min_length=2, max_length=10000)
    lang: Literal["ml", "en"] = "ml"
    aspect: Literal["9:16", "16:9", "1:1"] = "9:16"
    seconds: int = Field(default=10, ge=1, le=20)
    subtitles: bool = True
    source: Literal["stock", "image", "video"] = "stock"
    style: str = Field(default="", max_length=300)
    reference_id: str = Field(default="", max_length=32)
    reference_desc: str = Field(default="", max_length=600)
    voice: str = Field(default="", max_length=80)


class VoiceRequest(BaseModel):
    voice: str = Field(default="", max_length=80)


class SceneUpdate(BaseModel):
    narration: str | None = Field(default=None, max_length=1000)
    visual_prompt: str | None = Field(default=None, max_length=1500)
    search_terms: str | None = Field(default=None, max_length=100)
    source: Literal["stock", "image", "photo", "video"] | None = None


class EditRequest(BaseModel):
    instruction: str = Field(min_length=2, max_length=10000)


@app.get("/api/info")
def info() -> dict:
    return {
        "name": "UltraVideo",
        "version": APP_VERSION,
        "mock": config.mock_mode(),
        "password_set": bool(os.getenv("APP_PASSWORD")),
        "missing_keys": config.missing_keys(),
        "stock_sources": config.stock_sources(),
        "text_models": [] if config.mock_mode() else [llm._label(k, m) for k, m in llm.providers()],
    }


@app.post("/api/login", dependencies=Auth)
def login() -> dict:
    return {"ok": True}


@app.get("/api/projects", dependencies=Auth)
def projects() -> list[dict]:
    return [{"id": p.id, "title": p.title, "created": p.created, "aspect": p.aspect,
             "scenes": len(p.scenes), "final": p.final} for p in project.list_projects()]


@app.post("/api/projects", dependencies=Auth)
def new_project(req: NewProject) -> Project:
    _check_keys()
    try:
        return project.create(req.prompt, req.lang, req.aspect, req.seconds, req.subtitles,
                              req.source, req.style, req.reference_id, req.reference_desc, req.voice)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(502, str(e)[:500]) from e


async def _read_photo(file: UploadFile) -> bytes:
    data = await file.read()
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Photo is too big (max 12 MB).")
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(400, "Please choose a photo.")
    return data


@app.post("/api/references", dependencies=Auth)
async def new_reference(file: UploadFile = File(...)) -> dict:
    """A reference picture for a new video: kept on the server and described once by Gemini."""
    _check_keys()
    data = await _read_photo(file)
    try:
        return project.save_reference(data, file.filename or "reference.jpg")
    except Exception as e:
        raise HTTPException(502, str(e)[:500]) from e


@app.post("/api/projects/{pid}/reference", dependencies=Auth)
async def change_reference(pid: str, file: UploadFile = File(...)) -> Project:
    _check_keys()
    data = await _read_photo(file)
    with project.lock():
        p = _project(pid)
        try:
            return project.set_reference(p, data, file.filename or "reference.jpg")
        except Exception as e:
            raise HTTPException(502, str(e)[:500]) from e


@app.delete("/api/projects/{pid}/reference", dependencies=Auth)
def remove_reference(pid: str) -> Project:
    with project.lock():
        return project.set_reference(_project(pid), None)


@app.get("/api/voices", dependencies=Auth)
def voices(lang: Literal["ml", "en"] = "ml") -> dict:
    try:
        return {"default": voice.default_voice(lang), "voices": voice.list_voices(lang)}
    except Exception as e:
        raise HTTPException(502, str(e)[:300]) from e


@app.get("/api/voices/preview")
def voice_preview(name: str, lang: Literal["ml", "en"], key: str = Query(...)):
    # <audio> tags cannot send headers, so the password comes as ?key=
    if not _password_ok(key):
        raise HTTPException(401, "Wrong password")
    try:
        return FileResponse(voice.preview(name, lang), media_type="audio/mpeg")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(502, str(e)[:300]) from e


@app.put("/api/projects/{pid}/voice", dependencies=Auth)
def change_voice(pid: str, req: VoiceRequest) -> Project:
    with project.lock():
        try:
            return project.set_voice(_project(pid), req.voice)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e


@app.get("/api/projects/{pid}", dependencies=Auth)
def get_project(pid: str) -> Project:
    return _project(pid)


@app.patch("/api/projects/{pid}/scenes/{i}", dependencies=Auth)
def change_scene(pid: str, i: int, req: SceneUpdate) -> Project:
    with project.lock():
        p = _project(pid)
        try:
            return project.update_scene(p, _scene_index(p, i), **req.model_dump())
        except ValueError as e:
            raise HTTPException(400, str(e)) from e


@app.delete("/api/projects/{pid}/scenes/{i}", dependencies=Auth)
def remove_scene(pid: str, i: int) -> Project:
    with project.lock():
        p = _project(pid)
        try:
            return project.delete_scene(p, _scene_index(p, i))
        except ValueError as e:
            raise HTTPException(400, str(e)) from e


@app.post("/api/projects/{pid}/scenes/{i}/photo", dependencies=Auth)
async def upload_photo(pid: str, i: int, file: UploadFile = File(...)) -> Project:
    data = await _read_photo(file)
    with project.lock():
        p = _project(pid)
        return project.set_photo(p, _scene_index(p, i), data, file.filename or "photo.jpg")


@app.post("/api/projects/{pid}/scenes/{i}/image", dependencies=Auth)
def scene_image(pid: str, i: int) -> Job:
    p = _project(pid)
    i = _scene_index(p, i)

    def work(progress):
        progress(f"Making picture for scene {i + 1}", 0.3)
        project.make_image(project.load(pid), i)

    return _start_job(pid, "image", work)


@app.post("/api/projects/{pid}/scenes/{i}/render", dependencies=Auth)
def scene_render(pid: str, i: int) -> Job:
    _check_keys()
    p = _project(pid)
    i = _scene_index(p, i)

    def work(progress):
        progress(f"Making scene {i + 1}", 0.3)
        project.render_one(project.load(pid), i)

    return _start_job(pid, "scene", work)


@app.post("/api/projects/{pid}/render", dependencies=Auth)
def full_render(pid: str) -> Job:
    _check_keys()
    _project(pid)
    return _start_job(pid, "video", lambda progress: project.render_all(project.load(pid), progress))


@app.post("/api/projects/{pid}/edit", dependencies=Auth)
def edit_video(pid: str, req: EditRequest) -> Job:
    """Change a video with a new prompt: rewrite the script, then remake only what changed."""
    _check_keys()
    _project(pid)

    def work(progress):
        progress("Changing the script", 0.05)
        p = project.apply_edit(project.load(pid), req.instruction)
        project.render_all(p, lambda m, f: progress(m, 0.15 + 0.85 * f))

    return _start_job(pid, "edit", work)


@app.get("/api/jobs/{job_id}", dependencies=Auth)
def job_status(job_id: str) -> Job:
    if job_id not in JOBS:
        raise HTTPException(404, "Job not found (the server may have restarted).")
    return JOBS[job_id]


@app.get("/api/projects/{pid}/files/{name}")
def project_file(pid: str, name: str, key: str = Query(...), download: bool = False):
    # <video> and <img> tags cannot send headers, so the password comes as ?key=
    if not _password_ok(key):
        raise HTTPException(401, "Wrong password")
    p = _project(pid)
    if "/" in name or "\\" in name or name.startswith("."):
        raise HTTPException(400, "Bad file name")
    path = p.dir / name
    if not path.is_file():
        raise HTTPException(404, "File not found")
    media = {".mp4": "video/mp4", ".srt": "application/x-subrip", ".png": "image/png",
             ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
             ".mp3": "audio/mpeg"}.get(path.suffix.lower(), "application/octet-stream")
    filename = f"ultravideo-{p.id[:6]}{path.suffix}" if download else None
    return FileResponse(path, media_type=media, filename=filename,
                        content_disposition_type="attachment" if download else "inline")


# ---- picture maker (on its own, not part of a video) ------------------------------

class PictureRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=10000)
    aspect: Literal["9:16", "16:9", "1:1"] = "1:1"
    style: str = Field(default="", max_length=300)
    reference_desc: str = Field(default="", max_length=600)


@app.get("/api/pictures", dependencies=Auth)
def picture_list() -> list[dict]:
    return pictures.list_pictures()


@app.post("/api/pictures", dependencies=Auth)
def new_picture(req: PictureRequest) -> Job:
    _check_keys()

    def work(progress):
        progress("Making the picture", 0.3)
        return pictures.make_picture(req.prompt, req.aspect, req.style, req.reference_desc)["id"]

    return _start_job("pictures", "picture", work)


@app.post("/api/pictures/{pic_id}/edit", dependencies=Auth)
def edit_picture(pic_id: str, req: EditRequest) -> Job:
    _check_keys()
    if not any(x["id"] == pic_id for x in pictures.list_pictures()):
        raise HTTPException(404, "Picture not found.")

    def work(progress):
        progress("Changing the picture", 0.3)
        return pictures.edit_picture(pic_id, req.instruction)["id"]

    return _start_job("pictures", "picture", work)


@app.delete("/api/pictures/{pic_id}", dependencies=Auth)
def picture_delete(pic_id: str) -> dict:
    if not pic_id.isalnum():
        raise HTTPException(400, "Bad picture")
    pictures.delete_picture(pic_id)
    return {"ok": True}


@app.post("/api/pictures/{pic_id}/reference", dependencies=Auth)
def picture_as_reference(pic_id: str) -> dict:
    """Use a made picture as the reference picture for a new video."""
    _check_keys()
    item = next((x for x in pictures.list_pictures() if x["id"] == pic_id), None)
    if not item:
        raise HTTPException(404, "Picture not found.")
    try:
        return project.save_reference((pictures.pictures_dir() / item["file"]).read_bytes(), item["file"])
    except Exception as e:
        raise HTTPException(502, str(e)[:500]) from e


@app.get("/api/pictures/files/{name}")
def picture_file(name: str, key: str = Query(...), download: bool = False):
    if not _password_ok(key):
        raise HTTPException(401, "Wrong password")
    path = pictures.picture_file(name)
    if not path:
        raise HTTPException(404, "File not found")
    media = {".png": "image/png", ".jpg": "image/jpeg"}.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media, filename=f"ultravideo-picture{path.suffix}" if download else None,
                        content_disposition_type="attachment" if download else "inline")


# ---- the phone app itself ---------------------------------------------------

@app.middleware("http")
async def no_stale_app(request, call_next):
    """Phones must always get the newest app page after a server update."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
