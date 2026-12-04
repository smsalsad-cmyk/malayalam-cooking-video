"""Step 4: join clips, voiceover and Malayalam/English subtitles into one MP4 with ffmpeg."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import config
from .video_clips import ASPECT_SIZES

FPS = 30
TAIL_SECONDS = 0.5  # short pause after each scene's narration


@dataclass
class SceneMedia:
    clip: Path
    audio: Path
    narration: str


def media_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(out.stdout.strip())


def scene_length(audio: Path) -> float:
    return max(2.0, media_duration(audio) + TAIL_SECONDS)


def _run(cmd: list[str], cwd: Path | None = None) -> None:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{result.stderr[-1500:]}")


def _render_scene(media: SceneMedia, length: float, size: tuple[int, int], out: Path) -> None:
    """Fit the clip to the frame, hold the last frame if the voice is longer, add the voice."""
    w, h = size
    vf = (
        f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={FPS},"
        f"tpad=stop_mode=clone:stop_duration={length:.2f},trim=duration={length:.2f},"
        f"setpts=PTS-STARTPTS,format=yuv420p[v];"
        f"[1:a]aresample=44100,apad,atrim=duration={length:.2f},asetpts=PTS-STARTPTS[a]"
    )
    _run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(media.clip), "-i", str(media.audio),
        "-filter_complex", vf, "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k", "-ac", "2", str(out),
    ])


def _split_text(text: str, max_chars: int = 40) -> list[str]:
    """Split narration into short subtitle lines, at sentence ends first, then at spaces."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?।,])\s+", text.strip()) if p.strip()]
    lines: list[str] = []
    for part in parts:
        current = ""
        for word in part.split():
            if current and len(current) + 1 + len(word) > max_chars:
                lines.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        if current:
            lines.append(current)
    return lines or [text]


def _ts(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def build_srt(narrations: list[str], speech_lengths: list[float], scene_lengths: list[float]) -> str:
    """Subtitles timed to each scene; within a scene, time is shared by line length."""
    entries, start, n = [], 0.0, 1
    for text, speech, scene in zip(narrations, speech_lengths, scene_lengths):
        lines = _split_text(text)
        total_chars = sum(len(l) for l in lines) or 1
        t = start
        for line in lines:
            dur = speech * len(line) / total_chars
            entries.append(f"{n}\n{_ts(t)} --> {_ts(t + dur)}\n{line}\n")
            t += dur
            n += 1
        start += scene
    return "\n".join(entries)


def _ass_ts(srt_ts: str) -> str:
    h, m, rest = srt_ts.split(":")
    sec, ms = rest.split(",")
    return f"{int(h)}:{m}:{sec}.{ms[:2]}"


def srt_to_ass(srt: str, size: tuple[int, int]) -> str:
    """Convert our SRT into an ASS file with a bold, outlined bottom subtitle style."""
    w, h = size
    font_size = round(min(w, h) * 0.065)
    margin = round(h * 0.08)
    header = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{config.SUBTITLE_FONT},{font_size},&H00FFFFFF,&H00FFFFFF,&H00000000,"
        f"&H80000000,-1,0,0,0,100,100,0,0,1,{max(2, font_size // 12)},0,2,40,40,{margin},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events = []
    for block in srt.strip().split("\n\n"):
        lines = block.strip().split("\n")
        if len(lines) < 3:
            continue
        start, end = (t.strip() for t in lines[1].split("-->"))
        text = "\\N".join(lines[2:])
        events.append(f"Dialogue: 0,{_ass_ts(start)},{_ass_ts(end)},Default,,0,0,0,,{text}")
    return header + "\n".join(events) + "\n"


def compose(scenes: list[SceneMedia], aspect_ratio: str, out_path: Path, work_dir: Path,
            subtitles: bool = True) -> Path:
    """Build the final video and return its path."""
    size = ASPECT_SIZES[aspect_ratio]
    work_dir.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    speech_lengths = [media_duration(s.audio) for s in scenes]
    scene_lengths = [max(2.0, d + TAIL_SECONDS) for d in speech_lengths]

    parts = []
    for i, (scene, length) in enumerate(zip(scenes, scene_lengths)):
        part = work_dir / f"part_{i:02}.mp4"
        _render_scene(scene, length, size, part)
        parts.append(part)

    (work_dir / "parts.txt").write_text("".join(f"file '{p.name}'\n" for p in parts))
    joined = work_dir / "joined.mp4"
    _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
          "-i", "parts.txt", "-c", "copy", joined.name], cwd=work_dir)

    if not subtitles:
        shutil.copy(joined, out_path)
        return out_path

    srt = build_srt([s.narration for s in scenes], speech_lengths, scene_lengths)
    (work_dir / "subs.srt").write_text(srt, encoding="utf-8")
    fonts = work_dir / "fonts"
    fonts.mkdir(exist_ok=True)
    for f in config.FONTS_DIR.glob("*.ttf"):
        shutil.copy(f, fonts / f.name)

    (work_dir / "subs.ass").write_text(srt_to_ass(srt, size), encoding="utf-8")
    shutil.copy(work_dir / "subs.srt", out_path.with_suffix(".srt"))  # for YouTube upload
    # The "ass" filter with complex shaping draws Malayalam letters correctly.
    # Run inside work_dir so file names need no path escaping in the filter.
    _run(["ffmpeg", "-y", "-loglevel", "error", "-i", joined.name,
          "-vf", "ass=subs.ass:fontsdir=fonts:shaping=complex",
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy",
          "final.mp4"], cwd=work_dir)
    shutil.copy(work_dir / "final.mp4", out_path)
    return out_path
