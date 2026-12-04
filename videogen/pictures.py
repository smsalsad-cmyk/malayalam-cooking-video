"""Picture maker: AI pictures on their own, not part of a video (free, Pollinations Flux)."""

from __future__ import annotations

import json
import random
import time
import uuid
from pathlib import Path

from . import config
from .images import generate_image
from . import script_writer
from .script_writer import picture_prompt

MAX_KEEP = 200


def pictures_dir() -> Path:
    return config.OUTPUT_DIR / "pictures"


def _index_path() -> Path:
    return pictures_dir() / "pictures.json"


def list_pictures() -> list[dict]:
    try:
        items = json.loads(_index_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in items if (pictures_dir() / x["file"]).exists()]


def _save_index(items: list[dict]) -> None:
    pictures_dir().mkdir(parents=True, exist_ok=True)
    tmp = _index_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(items[:MAX_KEEP], ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(_index_path())


def _make(item: dict) -> dict:
    out = generate_image(item["image_prompt"], item["aspect"], pictures_dir() / f"pic_{item['id']}.jpg",
                         item["seed"], ", ".join(x for x in [item["style"], item["reference_desc"] and
                                                 f"main subject as in the reference: {item['reference_desc']}"] if x))
    item["file"] = out.name
    _save_index([item] + list_pictures())
    return item


def make_picture(prompt: str, aspect: str = "1:1", style: str = "", reference_desc: str = "") -> dict:
    """Make one picture from a Malayalam or English idea and keep it in the list (newest first)."""
    image_prompt = picture_prompt(prompt, reference_desc)
    item = {"id": uuid.uuid4().hex[:16], "prompt": prompt, "image_prompt": image_prompt,
            "writer": script_writer.last_model,
            "style": style.strip(), "aspect": aspect, "seed": random.randint(1, 999_999),
            "reference_desc": reference_desc.strip()[:600], "edits": [], "parent": None, "created": time.time()}
    return _make(item)


def edit_picture(pic_id: str, instruction: str) -> dict:
    """Change a picture with a new prompt. The old picture stays in the list; the same seed keeps the look."""
    old = next((x for x in list_pictures() if x["id"] == pic_id), None)
    if old is None:
        raise KeyError(pic_id)
    item = dict(old, id=uuid.uuid4().hex[:16], parent=old["id"], created=time.time(),
                edits=old.get("edits", []) + [instruction],
                image_prompt=picture_prompt(instruction, old.get("reference_desc", ""), old["image_prompt"]))
    item["writer"] = script_writer.last_model
    return _make(item)


def picture_file(name: str) -> Path | None:
    if "/" in name or "\\" in name or name.startswith(".") or not name.startswith("pic_"):
        return None
    path = pictures_dir() / name
    return path if path.is_file() else None


def delete_picture(pid: str) -> None:
    items = list_pictures()
    keep = [x for x in items if x["id"] != pid]
    for x in items:
        if x["id"] == pid:
            (pictures_dir() / x["file"]).unlink(missing_ok=True)
    _save_index(keep)
