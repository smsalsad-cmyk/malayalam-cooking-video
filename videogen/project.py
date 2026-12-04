"""A video project: the script plus every scene's files, saved on disk.

The app works scene by scene: each scene gets its own voice, picture or stock clip and a
finished preview, so one scene can be changed and made again without redoing the others.
The full video is then joined from the finished scenes.
"""

from __future__ import annotations

import hashlib
import json
import random
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Literal

from pydantic import BaseModel

from . import config
from .compose import join_scenes, render_scene, scene_length
from .images import generate_image, image_clip
from .script_writer import Scene, VideoScript, edit_script, write_script
from .video_clips import stock_clip
from .voice import speak

Source = Literal["stock", "image", "photo"]
Progress = Callable[[str, float], None]

_LOCK = threading.RLock()


class SceneState(Scene):
    source: Source = "stock"
    image: str | None = None      # file name of the AI picture or uploaded photo
    voice: str | None = None
    voice_key: str | None = None
    clip: str | None = None
    clip_key: str | None = None
    part: str | None = None       # finished scene preview (MP4)
    speech: float = 0.0
    length: float = 0.0
    error: str | None = None


class Project(BaseModel):
    id: str
    created: float
    prompt: str
    title: str
    title_en: str = ""
    lang: Literal["ml", "en"] = "ml"
    aspect: Literal["9:16", "16:9", "1:1"] = "9:16"
    subtitles: bool = True
    style: str = ""               # extra words added to every AI picture, keeps the look the same
    seed: int = 42
    default_source: Source = "stock"
    scenes: list[SceneState] = []
    final: str | None = None
    edits: list[str] = []
    version: int = 0

    # ---- files ----
    @property
    def dir(self) -> Path:
        return projects_dir() / self.id

    def file(self, name: str | None) -> Path | None:
        return self.dir / name if name else None

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / "project.json.tmp"
        tmp.write_text(self.model_dump_json(indent=1), encoding="utf-8")
        tmp.replace(self.dir / "project.json")

    def script(self) -> VideoScript:
        return VideoScript(title=self.title, title_en=self.title_en,
                           scenes=[Scene(**s.model_dump(include={"visual_prompt", "narration", "search_terms"}))
                                   for s in self.scenes])

    def all_scenes_ready(self) -> bool:
        return bool(self.scenes) and all(s.part and self.file(s.part).exists() for s in self.scenes)


def projects_dir() -> Path:
    return config.OUTPUT_DIR / "projects"


def load(project_id: str) -> Project:
    if not project_id.isalnum():
        raise KeyError(project_id)
    path = projects_dir() / project_id / "project.json"
    if not path.exists():
        raise KeyError(project_id)
    return Project.model_validate_json(path.read_text(encoding="utf-8"))


def list_projects(limit: int = 30) -> list[Project]:
    root = projects_dir()
    if not root.exists():
        return []
    items = []
    for d in root.iterdir():
        try:
            items.append(load(d.name))
        except Exception:
            continue
    return sorted(items, key=lambda p: p.created, reverse=True)[:limit]


def _key(*parts) -> str:
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:12]


def _stamp() -> str:
    return f"{int(time.time() * 1000) % 10_000_000:07d}"


# ---- create and change ---------------------------------------------------------

def create(prompt: str, lang: str = "ml", aspect: str = "9:16", seconds: int = 60,
           subtitles: bool = True, source: Source = "stock", style: str = "") -> Project:
    script = write_script(prompt, lang, seconds)
    p = Project(id=uuid.uuid4().hex[:16], created=time.time(), prompt=prompt, title=script.title,
                title_en=script.title_en, lang=lang, aspect=aspect, subtitles=subtitles, style=style,
                seed=random.randint(1, 999_999), default_source=source,
                scenes=[SceneState(**s.model_dump(), source=source) for s in script.scenes])
    p.save()
    return p


def update_scene(p: Project, i: int, *, narration: str | None = None, visual_prompt: str | None = None,
                 search_terms: str | None = None, source: Source | None = None) -> Project:
    s = p.scenes[i]
    if narration is not None and narration.strip() != s.narration:
        s.narration = narration.strip()
        s.voice = s.clip = s.part = None      # new voice length, so the clip is redone too
    if visual_prompt is not None and visual_prompt.strip() != s.visual_prompt:
        s.visual_prompt = visual_prompt.strip()
        if s.source == "image":
            s.image = None
        if s.source != "photo":
            s.clip = s.part = None
    if search_terms is not None and search_terms.strip() != s.search_terms:
        s.search_terms = search_terms.strip()
        if s.source == "stock":
            s.clip = s.part = None
    if source is not None and source != s.source:
        if source == "photo" and not s.image:
            raise ValueError("Upload a photo for this scene first.")
        s.source = source
        s.clip = s.part = None
    s.error = None
    p.final = None
    p.version += 1
    p.save()
    return p


def delete_scene(p: Project, i: int) -> Project:
    if len(p.scenes) <= 1:
        raise ValueError("A video needs at least one scene.")
    p.scenes.pop(i)
    p.final = None
    p.version += 1
    p.save()
    return p


def make_image(p: Project, i: int) -> Project:
    """Make (or make again) the AI picture for one scene."""
    s = p.scenes[i]
    seed = p.seed + i * 7 + random.randint(0, 9999) if s.image else p.seed + i * 7
    out = generate_image(s.visual_prompt, p.aspect, p.dir / f"img_{i:02}_{_stamp()}.jpg", seed, p.style)
    s.image, s.source = out.name, "image"
    s.clip = s.part = s.error = None
    p.final = None
    p.version += 1
    p.save()
    return p


def set_photo(p: Project, i: int, data: bytes, filename: str) -> Project:
    """Use the user's own photo as this scene's picture."""
    ext = Path(filename).suffix.lower() if Path(filename).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} else ".jpg"
    path = p.dir / f"photo_{i:02}_{_stamp()}{ext}"
    p.dir.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    s = p.scenes[i]
    s.image, s.source = path.name, "photo"
    s.clip = s.part = s.error = None
    p.final = None
    p.version += 1
    p.save()
    return p


def apply_edit(p: Project, instruction: str) -> Project:
    """Change the video with a new prompt. Scenes that stay the same keep their finished files."""
    new = edit_script(p.script(), instruction, p.lang)
    old = list(p.scenes)
    used: set[int] = set()
    scenes: list[SceneState] = []
    for j, ns in enumerate(new.scenes):
        # 1. The same scene anywhere in the old video: keep everything.
        match = next((k for k, o in enumerate(old) if k not in used and o.narration == ns.narration
                      and o.visual_prompt == ns.visual_prompt and o.search_terms == ns.search_terms), None)
        if match is not None:
            used.add(match)
            scenes.append(old[match])
            continue
        # 2. Otherwise keep what still fits from the scene at the same place.
        base = old[j] if j < len(old) and j not in used else None
        st = SceneState(**ns.model_dump(), source=base.source if base else p.default_source)
        if base:
            used.add(j)
            if base.source == "photo":
                st.image = base.image
            same_voice = base.narration == ns.narration
            if same_voice:
                st.voice, st.voice_key = base.voice, base.voice_key
            same_picture = base.visual_prompt == ns.visual_prompt
            if base.source == "image" and same_picture:
                st.image = base.image
        scenes.append(st)
    p.scenes = scenes
    p.title, p.title_en = new.title or p.title, new.title_en or p.title_en
    p.edits.append(instruction)
    p.final = None
    p.version += 1
    p.save()
    return p


# ---- making scenes and the full video --------------------------------------------

def render_one(p: Project, i: int, used_stock: set[int] | None = None) -> Project:
    """Make one scene: voice, picture or stock clip, then the finished scene with subtitles."""
    s = p.scenes[i]
    try:
        vkey = _key(s.narration, p.lang, config.EDGE_VOICES[p.lang])
        if not (s.voice and s.voice_key == vkey and p.file(s.voice).exists()):
            audio = speak(s.narration, p.lang, p.dir / f"voice_{i:02}_{_stamp()}.mp3")
            s.voice, s.voice_key = audio.name, vkey
            s.clip = None
        length = scene_length(p.file(s.voice))

        ckey = _key(s.source, s.search_terms, s.visual_prompt, s.image, round(length, 2), p.aspect, i)
        if not (s.clip and s.clip_key == ckey and p.file(s.clip).exists()):
            clip_path = p.dir / f"clip_{i:02}_{_stamp()}.mp4"
            if s.source == "stock":
                if used_stock is None:
                    used_stock = set()
                terms = s.search_terms or " ".join(s.visual_prompt.split()[:4])
                stock_clip(terms, length, p.aspect, clip_path, used_stock)
            else:
                if not (s.image and p.file(s.image).exists()):
                    if s.source == "photo":
                        raise RuntimeError("This scene's photo is missing. Please upload it again.")
                    make_image(p, i)
                    s = p.scenes[i]
                image_clip(p.file(s.image), length, p.aspect, clip_path, motion=i)
            s.clip, s.clip_key = clip_path.name, ckey

        part = p.dir / f"scene_{i:02}_{_stamp()}.mp4"
        _, s.speech, s.length = render_scene(p.file(s.clip), p.file(s.voice), s.narration,
                                             p.aspect, part, p.subtitles)
        s.part, s.error = part.name, None
    except Exception as e:
        s.error = str(e)[:400]
        p.save()
        raise
    p.final = None
    p.version += 1
    p.save()
    return p


def render_all(p: Project, progress: Progress | None = None) -> Project:
    """Make every scene that is not finished yet, then join them into the full video."""
    progress = progress or (lambda msg, frac: None)
    todo = [i for i, s in enumerate(p.scenes) if not (s.part and p.file(s.part).exists())]
    used_stock: set[int] = set()
    for n, i in enumerate(todo):
        progress(f"Making scene {i + 1} of {len(p.scenes)}", 0.05 + 0.85 * n / max(1, len(todo)))
        render_one(p, i, used_stock)
    progress("Joining the scenes", 0.92)
    out = p.dir / f"video_{_stamp()}.mp4"
    join_scenes([p.file(s.part) for s in p.scenes], [s.narration for s in p.scenes],
                [s.speech for s in p.scenes], [s.length for s in p.scenes], out)
    p.final = out.name
    p.version += 1
    p.save()
    progress("Done", 1.0)
    return p


def lock() -> threading.RLock:
    return _LOCK
