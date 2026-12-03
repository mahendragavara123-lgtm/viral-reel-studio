"""Voiceover generation: Microsoft Edge TTS (neural voices) with an offline espeak-ng fallback."""
from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
from pathlib import Path

from ..config import get_settings

log = logging.getLogger(__name__)

EDGE_VOICES = {
    "female_us": "en-US-AriaNeural", "male_us": "en-US-GuyNeural", "female_uk": "en-GB-SoniaNeural",
    "male_uk": "en-GB-RyanNeural", "female_in": "en-IN-NeerjaNeural", "male_in": "en-IN-PrabhatNeural",
}
ESPEAK_VOICES = {
    "female_us": "en-us+f3", "male_us": "en-us+m3", "female_uk": "en-gb+f3", "male_uk": "en-gb+m3",
    "female_in": "en-gb-x-rp+f2", "male_in": "en-gb-x-rp+m2",
}


async def _edge(text: str, voice: str, out: Path) -> None:
    import edge_tts

    await edge_tts.Communicate(text, voice).save(str(out))


def synthesize(text: str, voice: str, out_wav: Path) -> str:
    """Write a 48 kHz stereo wav. Returns the engine used ("edge-tts" or "espeak-ng")."""
    text = " ".join(text.split())[:2000]
    if get_settings().edge_tts_enabled:
        mp3 = out_wav.with_suffix(".mp3")
        try:
            asyncio.run(asyncio.wait_for(_edge(text, EDGE_VOICES.get(voice, "en-US-AriaNeural"), mp3), timeout=45))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-ar", "48000", "-ac", "2", str(out_wav)], check=True, timeout=120)
            return "edge-tts"
        except Exception as e:
            log.warning("Edge TTS failed (%s); falling back to espeak-ng", type(e).__name__)
    if not shutil.which("espeak-ng"):
        raise RuntimeError("No TTS engine available: Edge TTS unreachable and espeak-ng not installed")
    raw = out_wav.with_suffix(".raw.wav")
    subprocess.run(["espeak-ng", "-v", ESPEAK_VOICES.get(voice, "en-us+f3"), "-s", "155", "-w", str(raw), text], check=True, timeout=120)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af", "highpass=f=90,acompressor=threshold=-18dB:ratio=3", "-ar", "48000", "-ac", "2", str(out_wav)],
                   check=True, timeout=120)
    return "espeak-ng"


def tts_status() -> dict:
    return {"edge_tts": get_settings().edge_tts_enabled, "espeak_ng": bool(shutil.which("espeak-ng"))}
