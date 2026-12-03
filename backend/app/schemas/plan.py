"""The edit plan: a validated, declarative description of every edit the render engine performs.

The AI never produces shell commands. It produces *operations* (see `ops.py`) that modify this
schema; the render engine turns the schema into FFmpeg filter graphs that we build ourselves.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

OutputPreset = Literal["instagram_reel", "youtube_shorts", "tiktok", "youtube_landscape", "square"]
FitMode = Literal["crop", "blur_pad", "fit"]
Effect = Literal["none", "zoom_in", "zoom_out", "punch_in", "pan_left", "pan_right", "shake"]
Transition = Literal["none", "fade", "dissolve", "whip", "zoom", "slide", "light_leak", "wipe", "circle", "blur"]
CaptionAnimation = Literal["pop", "karaoke", "word", "fade", "none"]
CaptionPosition = Literal["top", "middle", "bottom"]
CaptionFont = Literal["Montserrat", "Inter", "Bebas Neue", "League Spartan", "Roboto", "Open Sans", "Lato", "DejaVu Serif"]
ColorGrade = Literal["none", "cinematic", "vibrant", "warm", "cool", "bw", "vintage", "moody"]
MusicTrack = Literal["cinematic", "upbeat", "lofi", "ambient", "energetic", "custom"]
SfxSound = Literal["whoosh", "swoosh", "pop", "impact", "riser", "click"]
LogoPosition = Literal["top_left", "top_right", "bottom_left", "bottom_right", "center_top"]
IntroStyle = Literal["glow", "minimal", "kinetic", "step"]
Voice = Literal["female_us", "male_us", "female_uk", "male_uk", "female_in", "male_in"]

PRESETS: dict[str, dict] = {
    "instagram_reel": {"label": "Instagram Reel", "width": 1080, "height": 1920},
    "youtube_shorts": {"label": "YouTube Shorts", "width": 1080, "height": 1920},
    "tiktok": {"label": "TikTok", "width": 1080, "height": 1920},
    "youtube_landscape": {"label": "YouTube (16:9)", "width": 1920, "height": 1080},
    "square": {"label": "Square (1:1)", "width": 1080, "height": 1080},
}


def _hex(v: str) -> str:
    if not HEX.match(v):
        raise ValueError("colour must be #RRGGBB")
    return v.upper()


class CaptionStyle(BaseModel):
    enabled: bool = True
    font: CaptionFont = "Montserrat"
    size: int = Field(78, ge=30, le=180)  # px at 1080 width
    primary_color: str = "#FFFFFF"
    highlight_color: str = "#FFE14D"
    outline_color: str = "#000000"
    outline_width: float = Field(5, ge=0, le=14)
    shadow: float = Field(2, ge=0, le=10)
    position: CaptionPosition = "bottom"
    animation: CaptionAnimation = "pop"
    uppercase: bool = True
    max_words: int = Field(3, ge=1, le=10)
    background_box: bool = False

    _c = field_validator("primary_color", "highlight_color", "outline_color")(lambda cls, v: _hex(v))


class Segment(BaseModel):
    id: str
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    keep: bool = True
    description: str = ""
    effect: Effect = "none"
    transition_in: Transition = "none"
    transition_duration: float = Field(0.5, ge=0.15, le=1.5)
    caption_text: str | None = Field(None, max_length=200)
    speed: float = Field(1.0, ge=0.5, le=2.0)
    sfx: SfxSound | None = None
    audio_suggestion: str = ""
    highlight: bool = False
    thumbnail_asset_id: str | None = None

    @model_validator(mode="after")
    def _order(self):
        if self.end <= self.start:
            raise ValueError("segment end must be after start")
        return self


class MusicSettings(BaseModel):
    enabled: bool = False
    track: MusicTrack = "cinematic"
    asset_id: str | None = None  # used when track == "custom"
    volume: float = Field(0.22, ge=0.0, le=1.0)
    ducking: bool = True


class SfxSettings(BaseModel):
    enabled: bool = False
    transition_sound: SfxSound = "whoosh"
    volume: float = Field(0.5, ge=0.0, le=1.0)


class VoiceoverSettings(BaseModel):
    enabled: bool = False
    text: str = Field("", max_length=2000)
    voice: Voice = "female_us"
    volume: float = Field(1.0, ge=0.0, le=2.0)
    start: float = Field(0.0, ge=0.0)
    duck_original: bool = True


class LogoSettings(BaseModel):
    enabled: bool = False
    asset_id: str | None = None
    position: LogoPosition = "top_right"
    scale: float = Field(0.16, ge=0.05, le=0.5)  # fraction of output width
    opacity: float = Field(0.9, ge=0.1, le=1.0)


class CardSettings(BaseModel):
    enabled: bool = False
    title: str = Field("", max_length=80)
    subtitle: str = Field("", max_length=120)
    duration: float = Field(2.5, ge=1.0, le=6.0)
    style: IntroStyle = "glow"


class EditPlan(BaseModel):
    schema_version: int = 1
    output_preset: OutputPreset = "instagram_reel"
    fit_mode: FitMode = "crop"
    trim_start: float = Field(0.0, ge=0.0)
    trim_end: float | None = None
    cut_ranges: list[tuple[float, float]] = Field(default_factory=list)
    target_duration: float | None = Field(None, ge=3, le=600)
    remove_silence: bool = False
    silence_threshold_db: float = Field(-35, ge=-60, le=-15)
    min_silence: float = Field(0.6, ge=0.25, le=3.0)
    speed: float = Field(1.0, ge=0.5, le=2.0)
    segments: list[Segment] = Field(default_factory=list)
    captions: CaptionStyle = Field(default_factory=CaptionStyle)
    music: MusicSettings = Field(default_factory=MusicSettings)
    sfx: SfxSettings = Field(default_factory=SfxSettings)
    voiceover: VoiceoverSettings = Field(default_factory=VoiceoverSettings)
    logo: LogoSettings = Field(default_factory=LogoSettings)
    intro: CardSettings = Field(default_factory=CardSettings)
    outro: CardSettings = Field(default_factory=lambda: CardSettings(title="Follow for more", duration=2.5, style="minimal"))
    color_grade: ColorGrade = "none"
    progress_bar: bool = False
    accent_color: str = "#FF2D6F"
    normalize_audio: bool = True
    brand_style_id: str | None = None

    _a = field_validator("accent_color")(lambda cls, v: _hex(v))

    @field_validator("cut_ranges")
    @classmethod
    def _cuts(cls, v):
        out = []
        for a, b in v[:50]:
            if b > a >= 0:
                out.append((round(a, 3), round(b, 3)))
        return out

    @model_validator(mode="after")
    def _trim(self):
        if self.trim_end is not None and self.trim_end <= self.trim_start:
            raise ValueError("trim_end must be after trim_start")
        return self


class BrandStyleConfig(BaseModel):
    """Saved, reusable style preset. Applied to a plan via ops.apply_brand_style."""

    colors: list[str] = Field(default_factory=lambda: ["#FF2D6F", "#0B0D17", "#7C5CFF"], max_length=8)
    caption_font: CaptionFont = "Montserrat"
    caption_animation: CaptionAnimation = "pop"
    caption_position: CaptionPosition = "bottom"
    caption_color: str = "#FFFFFF"
    caption_highlight: str = "#FFE14D"
    caption_size: int = Field(78, ge=30, le=180)
    caption_uppercase: bool = True
    caption_box: bool = False
    transition: Transition = "dissolve"
    transition_duration: float = Field(0.45, ge=0.15, le=1.5)
    effects: Literal["none", "subtle", "dynamic"] = "subtle"
    color_grade: ColorGrade = "vibrant"
    logo_asset_id: str | None = None
    logo_position: LogoPosition = "top_right"
    intro_enabled: bool = False
    intro_style: IntroStyle = "glow"
    intro_title: str = Field("", max_length=80)
    outro_enabled: bool = True
    outro_title: str = Field("Follow for more", max_length=80)
    outro_subtitle: str = Field("", max_length=120)
    music_track: MusicTrack = "upbeat"
    music_asset_id: str | None = None
    music_volume: float = Field(0.2, ge=0, le=1)
    sfx_enabled: bool = True
    sfx_sound: SfxSound = "whoosh"
    pace: Literal["relaxed", "normal", "fast"] = "fast"
    progress_bar: bool = False
    reference_asset_ids: list[str] = Field(default_factory=list, max_length=10)
    notes: str = Field("", max_length=1000)

    @field_validator("colors")
    @classmethod
    def _colors(cls, v):
        return [_hex(c) for c in v]

    _c = field_validator("caption_color", "caption_highlight")(lambda cls, v: _hex(v))
