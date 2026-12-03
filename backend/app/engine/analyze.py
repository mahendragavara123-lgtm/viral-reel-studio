"""Video analysis: probe, browser preview proxy, pauses, scene changes, speech, important moments, storyboard."""
from __future__ import annotations

import re
import subprocess
import wave
from pathlib import Path
from typing import Callable

import numpy as np

from .ff import FFmpegError, probe, run_ffmpeg
from .transcribe import transcribe

SILENCE_LEVELS = (-30, -35, -40, -45)


def detect_silences(wav: Path) -> dict[str, list[list[float]]]:
    """Run silencedetect once per threshold (cheap on a 16 kHz mono wav)."""
    out: dict[str, list[list[float]]] = {}
    for db in SILENCE_LEVELS:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(wav), "-af", f"silencedetect=noise={db}dB:d=0.25", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=900)
        spans, start = [], None
        for line in r.stderr.splitlines():
            if m := re.search(r"silence_start: (-?[\d.]+)", line):
                start = max(0.0, float(m.group(1)))
            elif (m := re.search(r"silence_end: ([\d.]+)", line)) and start is not None:
                spans.append([round(start, 3), round(float(m.group(1)), 3)])
                start = None
        out[str(db)] = spans
    return out


def detect_scenes(proxy: Path, threshold: float = 0.3) -> list[float]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(proxy), "-an", "-vf",
                        f"scale=240:-2,select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=1800)
    cuts = [round(float(m.group(1)), 3) for m in re.finditer(r"pts_time:([\d.]+)", r.stderr)]
    return sorted(set(cuts))


def audio_rms(wav: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(wav)) as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
    hop = sr // 10  # 100 ms windows
    n = len(data) // hop
    if n == 0:
        return np.zeros(1), 10
    frames = data[: n * hop].reshape(n, hop)
    return np.sqrt((frames ** 2).mean(axis=1) + 1e-12), 10


def _split_long(start: float, end: float, anchors: list[float], target: float = 4.5, max_len: float = 7.5) -> list[float]:
    """Return internal split points for a long span, preferring natural anchors (sentence ends, pauses)."""
    points, cur = [], start
    while end - cur > max_len:
        ideal = cur + target
        cands = [a for a in anchors if cur + 2.0 <= a <= min(end - 1.5, cur + max_len)]
        p = min(cands, key=lambda a: abs(a - ideal)) if cands else ideal
        points.append(round(p, 3))
        cur = p
    return points


def build_segments(duration: float, scene_cuts: list[float], words: list[dict], tsegs: list[dict], silences: list[list[float]],
                   rms: np.ndarray, rate: int) -> list[dict]:
    cuts = [c for c in scene_cuts if 0.8 < c < duration - 0.8]
    merged: list[float] = []
    for c in cuts:
        if not merged or c - merged[-1] >= 1.2:
            merged.append(c)
    anchors = [s["end"] for s in tsegs] + [(a + b) / 2 for a, b in silences]
    bounds = [0.0] + merged + [duration]
    final = [0.0]
    for a, b in zip(bounds, bounds[1:]):
        final += _split_long(a, b, anchors) + [b]
    final = sorted(set(round(x, 3) for x in final))
    segs = []
    for i, (a, b) in enumerate(zip(final, final[1:])):
        if b - a < 0.2:
            continue
        ws = [w for w in words if a <= (w["s"] + w["e"]) / 2 < b]
        text = " ".join(w["w"] for w in ws).strip()
        r = rms[int(a * rate): max(int(b * rate), int(a * rate) + 1)]
        segs.append({"id": f"s{len(segs) + 1}", "start": round(a, 3), "end": round(b, 3), "text": text, "words": len(ws),
                     "energy": round(float(r.mean()) if r.size else 0.0, 5), "scene_change": round(a, 3) in [round(c, 3) for c in merged]})
    if segs:
        # importance: speech density + loudness + emphatic punctuation
        e = np.array([s["energy"] for s in segs])
        e = (e - e.min()) / (e.max() - e.min() + 1e-9)
        for s, en in zip(segs, e):
            dens = s["words"] / max(0.5, s["end"] - s["start"])
            s["score"] = round(float(en * 0.6 + min(dens / 3.5, 1) * 0.4 + (0.25 if re.search(r"[!?]", s["text"]) else 0)), 3)
        k = max(1, len(segs) // 4)
        for s in sorted(segs, key=lambda s: -s["score"])[:k]:
            s["highlight"] = True
    return segs


def analyze_video(src: Path, workdir: Path, *, on_progress: Callable[[float, str], None], should_cancel: Callable[[], bool]) -> dict:
    info = probe(src)
    if not info.get("has_video"):
        raise FFmpegError("No video stream found in this file.")
    duration = info["duration"]
    if duration <= 0.3:
        raise FFmpegError("The video is too short or its duration could not be determined.")
    on_progress(0.03, "Creating preview")

    proxy = workdir / "preview.mp4"
    vf = "scale='if(gt(iw,ih),min(960,iw),-2)':'if(gt(iw,ih),-2,min(960,ih))',fps=30,format=yuv420p"
    args = ["-i", str(src), "-map", "0:v:0", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "27"]
    args += (["-map", "0:a:0", "-c:a", "aac", "-b:a", "96k", "-ac", "2"] if info.get("has_audio") else [])
    args += ["-movflags", "+faststart", str(proxy)]
    run_ffmpeg(args, duration=duration, on_progress=lambda p: on_progress(0.03 + 0.27 * p, "Creating preview"), should_cancel=should_cancel)

    poster = workdir / "poster.jpg"
    run_ffmpeg(["-ss", str(min(1.0, duration / 3)), "-i", str(proxy), "-frames:v", "1", "-vf", "scale=480:-2", str(poster)])

    wav = workdir / "audio16k.wav"
    if info.get("has_audio"):
        on_progress(0.31, "Analysing audio")
        run_ffmpeg(["-i", str(src), "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)], should_cancel=should_cancel)
        silences_by_level = detect_silences(wav)
        rms, rate = audio_rms(wav)
    else:
        silences_by_level = {str(db): [] for db in SILENCE_LEVELS}
        rms, rate = np.zeros(max(1, int(duration * 10))), 10
    on_progress(0.36, "Detecting scene changes")
    scene_cuts = detect_scenes(proxy)
    if should_cancel():
        from .ff import CancelledError

        raise CancelledError()

    on_progress(0.42, "Transcribing speech (Whisper)")
    if info.get("has_audio"):
        tr = transcribe(wav, duration, on_progress=lambda p: on_progress(0.42 + 0.45 * p, "Transcribing speech (Whisper)"),
                        should_cancel=should_cancel)
    else:
        tr = {"status": "no_audio", "segments": [], "words": [], "language": None}

    on_progress(0.9, "Building storyboard")
    segs = build_segments(duration, scene_cuts, tr["words"], tr["segments"], silences_by_level["-35"], rms, rate)
    thumbs = []
    for s in segs:
        t = workdir / f"thumb_{s['id']}.jpg"
        mid = s["start"] + (s["end"] - s["start"]) * 0.4
        try:
            run_ffmpeg(["-ss", f"{mid:.3f}", "-i", str(proxy), "-frames:v", "1", "-vf", "scale=270:-2", "-q:v", "4", str(t)])
            thumbs.append((s["id"], t))
        except FFmpegError:
            pass
    hook = next((x["text"] for x in tr["segments"] if len(x["text"].split()) >= 3), "")
    hook = re.split(r"(?<=[.!?])\s", hook)[0][:80] if hook else ""
    speech_secs = sum(w["e"] - w["s"] for w in tr["words"])
    return {
        "analysis": {
            "duration": round(duration, 3), "width": info.get("width"), "height": info.get("height"), "fps": info.get("fps"),
            "has_audio": info.get("has_audio"), "has_speech": len(tr["words"]) >= 3, "language": tr.get("language"),
            "transcription_status": tr["status"], "transcription_error": tr.get("error"),
            "speech_seconds": round(speech_secs, 2), "scene_cuts": scene_cuts,
            "silences": silences_by_level["-35"], "silences_by_level": silences_by_level,
            "transcript": {"segments": tr["segments"], "words": tr["words"]},
            "segments": segs, "hook": hook,
            "moments": [{"segment_id": s["id"], "start": s["start"], "end": s["end"], "text": s["text"][:120]} for s in segs if s.get("highlight")],
        },
        "files": {"preview": proxy, "poster": poster, "thumbs": thumbs, "wav": wav if wav.exists() else None},
        "probe": info,
    }
