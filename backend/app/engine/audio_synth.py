"""Royalty-free procedural background music and sound effects (numpy/scipy synthesis).

Every track is generated from scratch (chord progressions, drums, bass, pads), so renders never
depend on copyrighted audio. Users can also upload their own music in the Media Library.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

SR = 44100
A4 = 440.0
NOTE = {"C": -9, "C#": -8, "D": -7, "D#": -6, "E": -5, "F": -4, "F#": -3, "G": -2, "G#": -1, "A": 0, "A#": 1, "B": 2}


def hz(name: str, octave: int) -> float:
    return A4 * 2 ** ((NOTE[name] + (octave - 4) * 12) / 12)


def chord(root: str, octave: int, kind: str) -> list[float]:
    ivs = {"maj": [0, 4, 7], "min": [0, 3, 7], "maj7": [0, 4, 7, 11], "min7": [0, 3, 7, 10], "dom7": [0, 4, 7, 10], "sus2": [0, 2, 7]}[kind]
    base = hz(root, octave)
    return [base * 2 ** (i / 12) for i in ivs]


def _lp(x, cutoff, order=2):
    return sosfilt(butter(order, min(cutoff, SR / 2 - 100) / (SR / 2), "low", output="sos"), x)


def _hp(x, cutoff, order=2):
    return sosfilt(butter(order, cutoff / (SR / 2), "high", output="sos"), x)


def _bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo / (SR / 2), min(hi, SR / 2 - 100) / (SR / 2)], "band", output="sos"), x)


def _env(n, a=0.01, r=0.3, sustain=1.0):
    t = np.arange(n) / SR
    att = np.clip(t / max(a, 1e-4), 0, 1)
    rel = np.clip((n / SR - t) / max(r, 1e-4), 0, 1)
    return att * rel * sustain


def _saw(f, n, detune=0.0):
    t = np.arange(n) / SR
    out = np.zeros(n)
    for d in (-detune, 0, detune) if detune else (0,):
        ph = (t * f * (1 + d)) % 1.0
        out += 2 * ph - 1
    return out / (3 if detune else 1)


def _sine(f, n, phase=0.0):
    return np.sin(2 * np.pi * f * np.arange(n) / SR + phase)


def kick(n=int(SR * 0.45), punch=1.0):
    t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t * 28)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t * 7) * punch


def snare(n=int(SR * 0.25)):
    t = np.arange(n) / SR
    noise = _bp(np.random.default_rng(1).standard_normal(n), 1200, 9000) * np.exp(-t * 18)
    tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25)
    return noise * 0.7 + tone * 0.4


def clap(n=int(SR * 0.3)):
    t = np.arange(n) / SR
    noise = _bp(np.random.default_rng(2).standard_normal(n), 900, 5000)
    env = np.exp(-t * 22) + 0.6 * np.exp(-np.maximum(t - 0.012, 0) * 30) * (t > 0.012) + 0.5 * np.exp(-np.maximum(t - 0.024, 0) * 26) * (t > 0.024)
    return noise * env * 0.6


def hat(n=int(SR * 0.06), open_=False):
    if open_:
        n = int(SR * 0.3)
    t = np.arange(n) / SR
    return _hp(np.random.default_rng(3).standard_normal(n), 7000) * np.exp(-t * (12 if open_ else 60)) * 0.35


def _place(buf, sample, at):
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(sample))
    buf[i:j] += sample[: j - i]


def _reverb(x, mix=0.25):
    out = x.copy()
    for d, g in ((0.031, 0.5), (0.047, 0.42), (0.071, 0.35), (0.113, 0.28), (0.173, 0.2)):
        k = int(d * SR)
        out[k:] += x[:-k] * g * mix * 2
    return out


STYLES = {
    # bpm, progression [(root, octave, kind)], features
    "cinematic": {"bpm": 72, "prog": [("A", 3, "min"), ("F", 3, "maj"), ("C", 3, "maj"), ("G", 3, "maj")]},
    "upbeat": {"bpm": 116, "prog": [("C", 4, "maj"), ("G", 3, "maj"), ("A", 3, "min"), ("F", 3, "maj")]},
    "lofi": {"bpm": 82, "prog": [("D", 3, "min7"), ("G", 3, "dom7"), ("C", 3, "maj7"), ("A", 3, "min7")]},
    "ambient": {"bpm": 60, "prog": [("E", 3, "sus2"), ("C", 3, "maj7"), ("G", 3, "maj"), ("D", 3, "sus2")]},
    "energetic": {"bpm": 128, "prog": [("F", 3, "min"), ("D#", 3, "maj"), ("C#", 3, "maj"), ("D#", 3, "maj")]},
}


def generate_music(style: str, bars: int = 16) -> tuple[np.ndarray, int]:
    cfg = STYLES[style]
    beat = 60 / cfg["bpm"]
    bar = beat * 4
    n = int(bars * bar * SR) + SR
    L = np.zeros(n)
    rng = np.random.default_rng(7)
    prog = cfg["prog"]
    for b in range(bars):
        root, octv, kind = prog[b % len(prog)]
        notes = chord(root, octv, kind)
        t0 = b * bar
        bn = int(bar * SR)
        if style in ("cinematic", "ambient"):
            pad = sum(_saw(f, bn + SR // 2, detune=0.004) for f in notes) / len(notes)
            pad = _lp(pad, 900 if style == "cinematic" else 600) * _env(bn + SR // 2, a=bar * 0.4, r=bar * 0.5)
            _place(L, pad * 0.5, t0)
            bass = _sine(hz(root, 2), bn) * _env(bn, a=0.3, r=0.6) * 0.45
            _place(L, bass, t0)
            if style == "cinematic":
                for k in (0, 2.5):
                    _place(L, kick(int(SR * 0.9)) * 0.9, t0 + k * beat)
                _place(L, _lp(rng.standard_normal(int(SR * 0.6)), 400) * np.exp(-np.arange(int(SR * 0.6)) / SR * 6) * 0.3, t0 + 2 * beat)
                arp = [notes[i % len(notes)] * 2 for i in range(8)]
                for i, f in enumerate(arp):
                    m = int(beat / 2 * SR)
                    _place(L, _sine(f, m) * _env(m, 0.005, beat / 2) * 0.12, t0 + i * beat / 2)
            else:
                for i in range(4):
                    m = int(beat * SR)
                    f = notes[(i * 2) % len(notes)] * 4
                    _place(L, _sine(f, m * 2) * _env(m * 2, 0.4, 1.2) * 0.06, t0 + i * beat)
        elif style == "lofi":
            for f in notes:
                m = int(bar * SR)
                tone = (_sine(f, m) + 0.3 * _sine(f * 2, m) + 0.1 * _sine(f * 3, m)) * (1 + 0.15 * _sine(5, m))
                _place(L, tone * _env(m, 0.02, bar * 0.6) * 0.16, t0)
            _place(L, _sine(hz(root, 2), int(bar * SR)) * _env(int(bar * SR), 0.02, 0.4) * 0.4, t0)
            for i in range(4):
                _place(L, kick(punch=0.7) * 0.8, t0 + i * beat) if i in (0, 2) else _place(L, snare() * 0.5, t0 + i * beat)
            for i in range(8):
                swing = 0.06 * beat if i % 2 else 0
                _place(L, hat() * 0.5, t0 + i * beat / 2 + swing)
        else:  # upbeat / energetic
            for i in range(4):
                _place(L, kick() * 0.95, t0 + i * beat)
                _place(L, hat(open_=style == "energetic") * 0.5, t0 + i * beat + beat / 2)
            for i in (1, 3):
                _place(L, clap() * 0.8, t0 + i * beat)
            for i in range(16):
                _place(L, hat() * 0.25, t0 + i * beat / 4)
            # plucked chords on offbeats
            for i in range(4):
                m = int(beat * 0.45 * SR)
                pl = sum(_saw(f * (2 if style == "upbeat" else 1), m, 0.003) for f in notes) / len(notes)
                _place(L, _lp(pl, 3200) * np.exp(-np.arange(m) / SR * 9) * 0.32, t0 + i * beat + beat / 2)
            # bass eighths, sidechain-style pumping for energetic
            for i in range(8):
                m = int(beat / 2 * SR)
                bs = _lp(_saw(hz(root, 1 if style == "energetic" else 2), m), 500) * _env(m, 0.005, 0.08)
                _place(L, bs * (0.5 if style == "energetic" else 0.38), t0 + i * beat / 2)
            if style == "energetic":
                arp = [notes[i % 3] * (4 if i % 2 else 2) for i in range(16)]
                for i, f in enumerate(arp):
                    m = int(beat / 4 * SR)
                    _place(L, _lp(_saw(f, m), 4500) * _env(m, 0.002, 0.06) * 0.12, t0 + i * beat / 4)
    L = _reverb(L, 0.35 if style in ("cinematic", "ambient", "lofi") else 0.15)
    if style == "lofi":
        L = _lp(L, 3800) + rng.standard_normal(n) * 0.004 + (rng.random(n) > 0.9997) * rng.standard_normal(n) * 0.15
    # stereo widening via short delay
    R = np.roll(L, int(0.012 * SR)) * 0.9 + L * 0.1
    st = np.stack([L, R], axis=1)
    st /= max(1e-6, np.abs(st).max()) / 0.85
    return st, SR


def generate_sfx(kind: str) -> tuple[np.ndarray, int]:
    rng = np.random.default_rng({"whoosh": 11, "swoosh": 12, "pop": 13, "impact": 14, "riser": 15, "click": 16}[kind])
    if kind in ("whoosh", "swoosh"):
        d = 0.7 if kind == "whoosh" else 0.4
        n = int(d * SR)
        t = np.arange(n) / SR
        noise = rng.standard_normal(n)
        # sweep a band-pass by mixing progressively brighter filtered copies
        bands = [_bp(noise, f, f * 2.2) for f in (300, 700, 1500, 3200, 6000)]
        pos = (t / d) * (len(bands) - 1)
        out = np.zeros(n)
        for i, b in enumerate(bands):
            out += b * np.clip(1 - np.abs(pos - i), 0, 1)
        env = np.sin(np.pi * np.clip(t / d, 0, 1)) ** (1.6 if kind == "whoosh" else 2.5)
        x = out * env
    elif kind == "pop":
        n = int(0.15 * SR)
        t = np.arange(n) / SR
        f = 900 * np.exp(-t * 30) + 180
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 35)
    elif kind == "impact":
        n = int(1.2 * SR)
        t = np.arange(n) / SR
        boom = np.sin(2 * np.pi * np.cumsum(38 + 90 * np.exp(-t * 12)) / SR) * np.exp(-t * 3.5)
        crack = _hp(rng.standard_normal(n), 2000) * np.exp(-t * 40) * 0.5
        x = _reverb(boom + crack, 0.4)
    elif kind == "riser":
        n = int(1.6 * SR)
        t = np.arange(n) / SR
        f = 200 * (2 ** (t / 1.6 * 3))
        tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.4
        noise = _hp(rng.standard_normal(n), 1500) * 0.6
        x = (tone + noise) * (t / 1.6) ** 2
    else:  # click
        n = int(0.05 * SR)
        t = np.arange(n) / SR
        x = (np.sin(2 * np.pi * 2400 * t) + 0.5 * _hp(rng.standard_normal(n), 3000)) * np.exp(-t * 160)
    x = x / max(1e-6, np.abs(x).max()) * 0.9
    return np.stack([x, x], axis=1), SR


def write_wav(path: Path, data: np.ndarray, sr: int) -> Path:
    pcm = (np.clip(data, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(pcm.shape[1] if pcm.ndim == 2 else 1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


def cached_music(cache_dir: Path, style: str) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    p = cache_dir / f"music_{style}_v1.wav"
    if not p.exists():
        tmp = p.with_suffix(".tmp.wav")
        write_wav(tmp, *generate_music(style))
        tmp.replace(p)
    return p


def cached_sfx(cache_dir: Path, kind: str) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    p = cache_dir / f"sfx_{kind}_v1.wav"
    if not p.exists():
        tmp = p.with_suffix(".tmp.wav")
        write_wav(tmp, *generate_sfx(kind))
        tmp.replace(p)
    return p
