"""Typed edit operations. The only way the AI can change a plan.

Each operation is a pydantic model; arguments coming from an LLM are validated here and anything
invalid is rejected with a readable reason. `apply_operations` returns a *new* validated EditPlan.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from ..schemas.plan import (
    BrandStyleConfig,
    CaptionAnimation,
    CaptionFont,
    CaptionPosition,
    ColorGrade,
    Effect,
    EditPlan,
    FitMode,
    IntroStyle,
    LogoPosition,
    MusicTrack,
    OutputPreset,
    SfxSound,
    Transition,
    Voice,
)

SegmentSelector = Literal["all", "alternate", "highlights", "first", "last"]


class SetOutput(BaseModel):
    preset: OutputPreset | None = None
    fit_mode: FitMode | None = None


class SetTrim(BaseModel):
    start: float | None = Field(None, ge=0)
    end: float | None = Field(None, ge=0)
    remove_first_seconds: float | None = Field(None, gt=0)
    remove_last_seconds: float | None = Field(None, gt=0)


class RemoveRange(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)


class ClearCuts(BaseModel):
    pass


class SetTargetDuration(BaseModel):
    seconds: float | None = Field(None, ge=3, le=600)


class SetSilenceRemoval(BaseModel):
    enabled: bool = True
    threshold_db: float | None = Field(None, ge=-60, le=-15)
    min_silence: float | None = Field(None, ge=0.25, le=3)


class SetCaptions(BaseModel):
    enabled: bool | None = None
    font: CaptionFont | None = None
    size: int | None = Field(None, ge=30, le=180)
    size_scale: float | None = Field(None, ge=0.4, le=2.5)
    primary_color: str | None = None
    highlight_color: str | None = None
    outline_color: str | None = None
    outline_width: float | None = Field(None, ge=0, le=14)
    position: CaptionPosition | None = None
    animation: CaptionAnimation | None = None
    uppercase: bool | None = None
    max_words: int | None = Field(None, ge=1, le=10)
    background_box: bool | None = None


class SetSegment(BaseModel):
    segment_id: str | None = None
    index: int | None = Field(None, ge=0)  # 0-based position in storyboard
    keep: bool | None = None
    effect: Effect | None = None
    transition_in: Transition | None = None
    transition_duration: float | None = Field(None, ge=0.15, le=1.5)
    caption_text: str | None = Field(None, max_length=200)
    speed: float | None = Field(None, ge=0.5, le=2.0)
    sfx: SfxSound | Literal["none"] | None = None
    description: str | None = Field(None, max_length=300)


class SetSegmentsBulk(BaseModel):
    selector: SegmentSelector = "all"
    effect: Effect | None = None
    effects_cycle: list[Effect] | None = Field(None, max_length=6)
    transition_in: Transition | None = None
    transitions_cycle: list[Transition] | None = Field(None, max_length=6)
    transition_duration: float | None = Field(None, ge=0.15, le=1.5)
    sfx: SfxSound | Literal["none"] | None = None


class SetMusic(BaseModel):
    enabled: bool = True
    track: MusicTrack | None = None
    asset_id: str | None = None
    volume: float | None = Field(None, ge=0, le=1)
    volume_scale: float | None = Field(None, ge=0.1, le=4)
    ducking: bool | None = None


class SetSfx(BaseModel):
    enabled: bool = True
    sound: SfxSound | None = None
    volume: float | None = Field(None, ge=0, le=1)


class SetVoiceover(BaseModel):
    enabled: bool = True
    text: str | None = Field(None, max_length=2000)
    voice: Voice | None = None
    volume: float | None = Field(None, ge=0, le=2)
    start: float | None = Field(None, ge=0)


class SetLogo(BaseModel):
    enabled: bool = True
    asset_id: str | None = None
    position: LogoPosition | None = None
    scale: float | None = Field(None, ge=0.05, le=0.5)
    opacity: float | None = Field(None, ge=0.1, le=1)


class SetCard(BaseModel):
    enabled: bool = True
    title: str | None = Field(None, max_length=80)
    subtitle: str | None = Field(None, max_length=120)
    duration: float | None = Field(None, ge=1, le=6)
    style: IntroStyle | None = None


class SetColorGrade(BaseModel):
    grade: ColorGrade


class SetProgressBar(BaseModel):
    enabled: bool = True


class SetSpeed(BaseModel):
    speed: float = Field(ge=0.5, le=2.0)


class SetAccent(BaseModel):
    color: str


class ApplyBrandStyle(BaseModel):
    brand_style_id: str | None = None
    name: str | None = None


OP_MODELS: dict[str, type[BaseModel]] = {
    "set_output": SetOutput,
    "set_trim": SetTrim,
    "remove_range": RemoveRange,
    "clear_cuts": ClearCuts,
    "set_target_duration": SetTargetDuration,
    "set_silence_removal": SetSilenceRemoval,
    "set_captions": SetCaptions,
    "set_segment": SetSegment,
    "set_segments_bulk": SetSegmentsBulk,
    "set_music": SetMusic,
    "set_sfx": SetSfx,
    "set_voiceover": SetVoiceover,
    "set_logo": SetLogo,
    "set_intro": SetCard,
    "set_outro": SetCard,
    "set_color_grade": SetColorGrade,
    "set_progress_bar": SetProgressBar,
    "set_speed": SetSpeed,
    "set_accent_color": SetAccent,
    "apply_brand_style": ApplyBrandStyle,
}

OP_DOCS = """Available operations (op name -> args):
- set_output {preset: instagram_reel|youtube_shorts|tiktok|youtube_landscape|square, fit_mode: crop|blur_pad|fit}
- set_trim {start?: sec, end?: sec, remove_first_seconds?: sec, remove_last_seconds?: sec}   (source-video seconds)
- remove_range {start: sec, end: sec}   cut a section of the source video
- clear_cuts {}   undo all remove_range cuts
- set_target_duration {seconds: number|null}   final reel length; null removes the limit
- set_silence_removal {enabled: bool, threshold_db?: -60..-15, min_silence?: 0.25..3}
- set_captions {enabled?, font?: Montserrat|Inter|Bebas Neue|League Spartan|Roboto|Open Sans|Lato|DejaVu Serif, size?: 30..180, size_scale?: multiplier, primary_color?: #RRGGBB, highlight_color?: #RRGGBB, outline_color?, outline_width?, position?: top|middle|bottom, animation?: pop|karaoke|word|fade|none, uppercase?: bool, max_words?: 1..10, background_box?: bool}
- set_segment {segment_id? or index? (0-based), keep?: bool, effect?: none|zoom_in|zoom_out|punch_in|pan_left|pan_right|shake, transition_in?: none|fade|dissolve|whip|zoom|slide|light_leak|wipe|circle|blur, transition_duration?: 0.15..1.5, caption_text?: string, speed?: 0.5..2, sfx?: whoosh|swoosh|pop|impact|riser|click|none, description?}
- set_segments_bulk {selector: all|alternate|highlights|first|last, effect?, effects_cycle?: [effects], transition_in?, transitions_cycle?: [transitions], transition_duration?, sfx?}
- set_music {enabled: bool, track?: cinematic|upbeat|lofi|ambient|energetic|custom, asset_id?, volume?: 0..1, volume_scale?: multiplier, ducking?: bool}
- set_sfx {enabled: bool, sound?: whoosh|swoosh|pop|impact|riser|click, volume?: 0..1}
- set_voiceover {enabled: bool, text?: string, voice?: female_us|male_us|female_uk|male_uk|female_in|male_in, volume?, start?: sec}
- set_logo {enabled: bool, asset_id?, position?: top_left|top_right|bottom_left|bottom_right|center_top, scale?: 0.05..0.5, opacity?: 0.1..1}
- set_intro {enabled: bool, title?, subtitle?, duration?: 1..6, style?: glow|minimal|kinetic|step}
- set_outro {enabled: bool, title?, subtitle?, duration?: 1..6, style?: glow|minimal|kinetic|step}
- set_color_grade {grade: none|cinematic|vibrant|warm|cool|bw|vintage|moody}
- set_progress_bar {enabled: bool}
- set_speed {speed: 0.5..2}
- set_accent_color {color: #RRGGBB}
- apply_brand_style {brand_style_id? or name?}
"""


class OperationError(ValueError):
    pass


def parse_operation(op: str, args: dict[str, Any] | None) -> tuple[str, BaseModel]:
    model = OP_MODELS.get(op)
    if model is None:
        raise OperationError(f"unknown operation '{op}'")
    try:
        return op, model.model_validate(args or {})
    except ValidationError as e:
        first = e.errors()[0]
        raise OperationError(f"{op}: {'.'.join(str(x) for x in first['loc'])} {first['msg']}") from e


def _pick_segments(plan: EditPlan, selector: str) -> list[int]:
    kept = [i for i, s in enumerate(plan.segments) if s.keep]
    if selector == "all":
        return kept
    if selector == "alternate":
        return kept[::2]
    if selector == "highlights":
        hl = [i for i in kept if plan.segments[i].highlight]
        return hl or kept[::2]
    if selector == "first":
        return kept[:1]
    if selector == "last":
        return kept[-1:]
    return kept


def brand_to_ops(cfg: BrandStyleConfig, brand_id: str | None = None) -> list[tuple[str, BaseModel]]:
    eff_cycle = {"none": ["none"], "subtle": ["zoom_in", "none"], "dynamic": ["punch_in", "zoom_in", "pan_left", "zoom_out"]}[cfg.effects]
    ops: list[tuple[str, BaseModel]] = [
        ("set_captions", SetCaptions(enabled=True, font=cfg.caption_font, animation=cfg.caption_animation, position=cfg.caption_position,
                                     primary_color=cfg.caption_color, highlight_color=cfg.caption_highlight, size=cfg.caption_size,
                                     uppercase=cfg.caption_uppercase, background_box=cfg.caption_box)),
        ("set_segments_bulk", SetSegmentsBulk(selector="all", effects_cycle=eff_cycle, transition_in=cfg.transition,
                                              transition_duration=cfg.transition_duration)),
        ("set_color_grade", SetColorGrade(grade=cfg.color_grade)),
        ("set_intro", SetCard(enabled=cfg.intro_enabled, style=cfg.intro_style, title=cfg.intro_title or None)),
        ("set_outro", SetCard(enabled=cfg.outro_enabled, title=cfg.outro_title, subtitle=cfg.outro_subtitle)),
        ("set_music", SetMusic(enabled=True, track="custom" if cfg.music_asset_id else cfg.music_track,
                               asset_id=cfg.music_asset_id, volume=cfg.music_volume)),
        ("set_sfx", SetSfx(enabled=cfg.sfx_enabled, sound=cfg.sfx_sound)),
        ("set_progress_bar", SetProgressBar(enabled=cfg.progress_bar)),
        ("set_silence_removal", SetSilenceRemoval(enabled=cfg.pace != "relaxed", min_silence={"relaxed": 1.2, "normal": 0.7, "fast": 0.4}[cfg.pace])),
    ]
    if cfg.colors:
        ops.append(("set_accent_color", SetAccent(color=cfg.colors[0])))
    if cfg.logo_asset_id:
        ops.append(("set_logo", SetLogo(enabled=True, asset_id=cfg.logo_asset_id, position=cfg.logo_position)))
    return ops


def apply_operations(
    plan: EditPlan,
    ops: list[tuple[str, BaseModel]],
    *,
    source_duration: float,
    brand_lookup=None,  # callable(id|None, name|None) -> (id, BrandStyleConfig) | None
    default_logo_id: str | None = None,
) -> tuple[EditPlan, list[str]]:
    """Apply operations to a copy of the plan. Returns (new_plan, human-readable change notes)."""
    data = plan.model_dump()
    notes: list[str] = []

    def seg_index(o: SetSegment) -> int:
        if o.segment_id:
            for i, s in enumerate(data["segments"]):
                if s["id"] == o.segment_id:
                    return i
            raise OperationError(f"no segment with id {o.segment_id}")
        if o.index is not None and o.index < len(data["segments"]):
            return o.index
        raise OperationError("set_segment needs a valid segment_id or index")

    for name, o in ops:
        if name == "set_output":
            if o.preset:
                data["output_preset"] = o.preset
            if o.fit_mode:
                data["fit_mode"] = o.fit_mode
            notes.append(f"Output → {data['output_preset']} ({data['fit_mode']})")
        elif name == "set_trim":
            if o.start is not None:
                data["trim_start"] = min(o.start, max(source_duration - 1, 0))
            if o.end is not None:
                data["trim_end"] = min(o.end, source_duration)
            if o.remove_first_seconds:
                data["trim_start"] = min(data["trim_start"] + o.remove_first_seconds, max(source_duration - 1, 0))
            if o.remove_last_seconds:
                end = data["trim_end"] if data["trim_end"] is not None else source_duration
                data["trim_end"] = max(end - o.remove_last_seconds, data["trim_start"] + 1)
            notes.append(f"Trim → {data['trim_start']:.1f}s – {(data['trim_end'] or source_duration):.1f}s")
        elif name == "remove_range":
            if o.end <= o.start:
                raise OperationError("remove_range end must be after start")
            data["cut_ranges"] = list(data["cut_ranges"]) + [(o.start, min(o.end, source_duration))]
            notes.append(f"Cut {o.start:.1f}s – {o.end:.1f}s")
        elif name == "clear_cuts":
            data["cut_ranges"] = []
            notes.append("Restored all cut sections")
        elif name == "set_target_duration":
            data["target_duration"] = o.seconds
            notes.append(f"Target length → {o.seconds:.0f}s" if o.seconds else "Removed length limit")
        elif name == "set_silence_removal":
            data["remove_silence"] = o.enabled
            if o.threshold_db is not None:
                data["silence_threshold_db"] = o.threshold_db
            if o.min_silence is not None:
                data["min_silence"] = o.min_silence
            notes.append("Remove pauses: " + ("on" if o.enabled else "off") + (f" (>{data['min_silence']}s)" if o.enabled else ""))
        elif name == "set_captions":
            c = data["captions"]
            upd = o.model_dump(exclude_none=True, exclude={"size_scale"})
            c.update(upd)
            if o.size_scale:
                c["size"] = int(max(30, min(180, round(c["size"] * o.size_scale))))
            notes.append("Captions: " + ", ".join(f"{k}={v}" for k, v in (upd | ({"size": c["size"]} if o.size_scale else {})).items()))
        elif name == "set_segment":
            i = seg_index(o)
            upd = o.model_dump(exclude_none=True, exclude={"segment_id", "index"})
            if upd.get("sfx") == "none":
                upd["sfx"] = None
                data["segments"][i]["sfx"] = None
            data["segments"][i].update(upd)
            notes.append(f"Scene {i + 1}: " + ", ".join(f"{k}={v}" for k, v in upd.items()))
        elif name == "set_segments_bulk":
            idxs = _pick_segments(EditPlan.model_validate(data), o.selector)
            for n, i in enumerate(idxs):
                s = data["segments"][i]
                if o.effects_cycle:
                    s["effect"] = o.effects_cycle[n % len(o.effects_cycle)]
                elif o.effect:
                    s["effect"] = o.effect
                if o.transitions_cycle:
                    s["transition_in"] = o.transitions_cycle[n % len(o.transitions_cycle)]
                elif o.transition_in:
                    s["transition_in"] = o.transition_in
                if o.transition_duration:
                    s["transition_duration"] = o.transition_duration
                if o.sfx:
                    s["sfx"] = None if o.sfx == "none" else o.sfx
            what = o.model_dump(exclude_none=True, exclude={"selector"})
            notes.append(f"{len(idxs)} scenes ({o.selector}): " + ", ".join(f"{k}={v}" for k, v in what.items()))
        elif name == "set_music":
            m = data["music"]
            m["enabled"] = o.enabled
            for k in ("track", "asset_id", "volume", "ducking"):
                v = getattr(o, k)
                if v is not None:
                    m[k] = v
            if o.volume_scale:
                m["volume"] = max(0.0, min(1.0, m["volume"] * o.volume_scale))
            if m["track"] == "custom" and not m.get("asset_id"):
                m["track"] = "cinematic"
            notes.append(f"Music: {m['track']} @ {m['volume']:.2f}" if o.enabled else "Music off")
        elif name == "set_sfx":
            s = data["sfx"]
            s["enabled"] = o.enabled
            if o.sound:
                s["transition_sound"] = o.sound
            if o.volume is not None:
                s["volume"] = o.volume
            notes.append(f"Sound effects: {s['transition_sound']}" if o.enabled else "Sound effects off")
        elif name == "set_voiceover":
            v = data["voiceover"]
            v["enabled"] = o.enabled
            for k in ("text", "voice", "volume", "start"):
                val = getattr(o, k)
                if val is not None:
                    v[k] = val
            if v["enabled"] and not v["text"].strip():
                raise OperationError("voiceover needs text")
            notes.append(f"Voiceover ({v['voice']}): \"{v['text'][:60]}\"" if o.enabled else "Voiceover off")
        elif name == "set_logo":
            lg = data["logo"]
            lg["enabled"] = o.enabled
            for k in ("asset_id", "position", "scale", "opacity"):
                val = getattr(o, k)
                if val is not None:
                    lg[k] = val
            if lg["enabled"] and not lg.get("asset_id"):
                if default_logo_id:
                    lg["asset_id"] = default_logo_id
                else:
                    lg["enabled"] = False
                    raise OperationError("no logo uploaded yet — upload one in Media Library or Brand Style")
            notes.append(f"Logo: {lg['position']}" if lg["enabled"] else "Logo off")
        elif name in ("set_intro", "set_outro"):
            key = "intro" if name == "set_intro" else "outro"
            card = data[key]
            card["enabled"] = o.enabled
            for k in ("title", "subtitle", "duration", "style"):
                val = getattr(o, k)
                if val is not None:
                    card[k] = val
            notes.append(f"{key.title()}: \"{card['title']}\" ({card['style']})" if o.enabled else f"{key.title()} off")
        elif name == "set_color_grade":
            data["color_grade"] = o.grade
            notes.append(f"Colour grade → {o.grade}")
        elif name == "set_progress_bar":
            data["progress_bar"] = o.enabled
            notes.append("Progress bar " + ("on" if o.enabled else "off"))
        elif name == "set_speed":
            data["speed"] = o.speed
            notes.append(f"Playback speed → {o.speed}x")
        elif name == "set_accent_color":
            data["accent_color"] = o.color
            notes.append(f"Accent colour → {o.color}")
        elif name == "apply_brand_style":
            if brand_lookup is None:
                raise OperationError("brand styles unavailable")
            found = brand_lookup(o.brand_style_id, o.name)
            if not found:
                raise OperationError("brand style not found — create one under Brand Style first")
            bid, cfg = found
            interim = EditPlan.model_validate(data)
            interim, sub = apply_operations(interim, brand_to_ops(cfg, bid), source_duration=source_duration,
                                            default_logo_id=default_logo_id)
            data = interim.model_dump()
            data["brand_style_id"] = bid
            notes.append("Applied brand style")
        try:
            EditPlan.model_validate(data)
        except ValidationError as e:
            first = e.errors()[0]
            raise OperationError(f"{name}: {'.'.join(str(x) for x in first['loc'])} {first['msg']}") from e
    return EditPlan.model_validate(data), notes
