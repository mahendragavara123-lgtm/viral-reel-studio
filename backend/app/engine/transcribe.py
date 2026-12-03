"""Speech transcription with faster-whisper (Whisper, CTranslate2) and word-level timestamps."""
from __future__ import annotations

import logging
import subprocess
import threading
from pathlib import Path
from typing import Callable

import numpy as np

from ..config import get_settings

log = logging.getLogger(__name__)
_model = None
_model_err: str | None = None
_lock = threading.Lock()


def get_model():
    global _model, _model_err
    with _lock:
        if _model is None and _model_err is None:
            s = get_settings()
            try:
                from faster_whisper import WhisperModel

                _model = WhisperModel(s.whisper_model, device=s.whisper_device, compute_type=s.whisper_compute_type,
                                      cpu_threads=s.whisper_threads)
            except Exception as e:  # model download blocked, missing files, unsupported CPU...
                _model_err = f"{type(e).__name__}: {str(e)[:200]}"
                log.error("Whisper model unavailable: %s", _model_err)
        return _model, _model_err


def whisper_status() -> dict:
    s = get_settings()
    local = Path(s.whisper_model)
    return {"model": s.whisper_model if not local.exists() else local.name, "loaded": _model is not None, "error": _model_err}


def load_audio(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True, timeout=1800).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


def transcribe(wav: Path, duration: float, on_progress: Callable[[float], None] | None = None,
               should_cancel: Callable[[], bool] | None = None) -> dict:
    model, err = get_model()
    if model is None:
        return {"status": "unavailable", "error": err, "segments": [], "words": [], "language": None}
    audio = load_audio(wav)
    if audio.size < 16000 * 0.3 or float(np.abs(audio).max(initial=0)) < 0.003:
        return {"status": "no_speech", "segments": [], "words": [], "language": None}
    segments_iter, info = model.transcribe(audio, word_timestamps=True, vad_filter=True, beam_size=5,
                                           condition_on_previous_text=False)
    segs, words = [], []
    for seg in segments_iter:
        if should_cancel and should_cancel():
            from .ff import CancelledError

            raise CancelledError()
        ws = []
        for w in seg.words or []:
            if w.end <= w.start:
                continue
            item = {"w": w.word.strip(), "s": round(float(w.start), 3), "e": round(float(w.end), 3), "p": round(float(w.probability), 3)}
            if item["w"]:
                ws.append(item)
        words += ws
        segs.append({"start": round(float(seg.start), 3), "end": round(float(seg.end), 3), "text": seg.text.strip()})
        if on_progress and duration:
            on_progress(min(1.0, seg.end / duration))
    return {"status": "ok", "language": info.language, "segments": segs, "words": words}
