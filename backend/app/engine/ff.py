"""FFmpeg/ffprobe helpers with progress reporting and cooperative cancellation."""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from typing import Callable

from ..config import get_settings


class CancelledError(Exception):
    pass


class FFmpegError(RuntimeError):
    def __init__(self, msg: str, stderr: str = ""):
        super().__init__(msg)
        self.stderr = stderr


def probe(path: Path) -> dict:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, timeout=120,
    )
    if r.returncode != 0:
        raise FFmpegError("This file could not be read as media (ffprobe failed).", r.stderr[-2000:])
    data = json.loads(r.stdout or "{}")
    fmt = data.get("format", {})
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1), None)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    info: dict = {"format": fmt.get("format_name"), "duration": float(fmt.get("duration") or 0), "size": int(fmt.get("size") or 0),
                  "has_video": v is not None, "has_audio": a is not None}
    if v:
        w, h = int(v.get("width") or 0), int(v.get("height") or 0)
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rot = int(sd["rotation"])
        rot = int(v.get("tags", {}).get("rotate", rot) or rot)
        if abs(rot) % 180 == 90:
            w, h = h, w
        num, _, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").partition("/")
        try:
            fps = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            fps = 30.0
        if not 1 <= fps <= 240:
            fps = 30.0
        info.update({"width": w, "height": h, "fps": round(fps, 3), "vcodec": v.get("codec_name"), "rotation": rot})
        if not info["duration"]:
            info["duration"] = float(v.get("duration") or 0)
    if a:
        info.update({"acodec": a.get("codec_name"), "sample_rate": int(a.get("sample_rate") or 0), "channels": a.get("channels")})
    return info


_TIME_RE = re.compile(r"out_time_us=(\d+)")


def run_ffmpeg(args: list[str], *, duration: float | None = None, on_progress: Callable[[float], None] | None = None,
               should_cancel: Callable[[], bool] | None = None, timeout: float | None = None, cwd: Path | None = None) -> None:
    """Run ffmpeg; report progress in [0,1]; kill the process if cancellation is requested."""
    s = get_settings()
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1", "-nostats"]
    if s.ffmpeg_threads:
        cmd += ["-threads", str(s.ffmpeg_threads)]
    cmd += args
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd)
    err_tail: deque[str] = deque(maxlen=40)

    def _drain_err():
        for line in proc.stderr:  # type: ignore[union-attr]
            err_tail.append(line.rstrip())

    t = threading.Thread(target=_drain_err, daemon=True)
    t.start()
    start = time.monotonic()
    last_check = 0.0
    try:
        for line in proc.stdout:  # type: ignore[union-attr]
            m = _TIME_RE.match(line.strip())
            if m and duration and on_progress:
                on_progress(max(0.0, min(1.0, int(m.group(1)) / 1e6 / duration)))
            now = time.monotonic()
            if should_cancel and now - last_check > 0.7:
                last_check = now
                if should_cancel():
                    proc.kill()
                    raise CancelledError()
            if timeout and now - start > timeout:
                proc.kill()
                raise FFmpegError("ffmpeg timed out")
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    t.join(timeout=2)
    if proc.returncode != 0:
        tail = "\n".join(err_tail)
        raise FFmpegError(f"ffmpeg failed (exit {proc.returncode}): {tail[-600:]}", tail)
    if on_progress:
        on_progress(1.0)


def run_simple(args: list[str], timeout: float = 600) -> str:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *args], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise FFmpegError(f"ffmpeg failed: {r.stderr[-600:]}", r.stderr)
    return r.stderr


def ass_escape_path(p: Path) -> str:
    """Escape a path for use inside an ffmpeg filter argument."""
    return str(p).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,").replace("[", "\\[").replace("]", "\\]")
