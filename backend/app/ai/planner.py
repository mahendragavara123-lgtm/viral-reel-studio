"""AI editing planner: analysis + instruction → validated EditPlan changes."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from pydantic import BaseModel

from ..schemas.plan import BrandStyleConfig, EditPlan, Segment
from . import ops as O
from .providers import BaseProvider, PlannerOutput, ProviderError, get_provider
from .rules import parse_instruction
from .templates import BY_ID as TEMPLATES

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the AI editor inside Viral Reel Studio, a video editing app. A user uploaded a video; you see an
automatic analysis of it (transcript with timestamps, scenes, pauses, important moments) and the current edit plan.
Your job: turn the user's natural-language request into a list of edit operations, and reply briefly.

How you work:
- You cannot run code or commands. You can ONLY emit operations from the documented list below. The app validates
  them and renders the video with FFmpeg after you respond.
- Each operation is {"op": name, "args_json": "<JSON object of args>"}. Use exact enum values.
- Times are in seconds of the ORIGINAL source video (see scene start/end).
- Only reference segment ids, asset ids and brand style names that appear in the context. Never invent asset ids.
- For a first request like "make this a viral reel", build a complete plan: output preset, captions style,
  per-scene effects and transitions (vary them; keep hard cuts within continuous speech), pacing (remove pauses),
  music, sound effects, colour grade, outro. Mark the strongest moment with an effect.
- For follow-ups, change only what the user asked for; keep everything else.
- If the request is impossible (e.g. adding a logo when none is uploaded), say so in the reply and skip that part.
- scene_notes: on the first request (or when asked to redo the storyboard), give each scene a short description
  (what happens / why it matters) and optionally a punchy caption_text override for scenes without speech.
- reply: 1-4 short sentences in plain language describing what will change. Do not claim the video is already
  rendered — the app renders it after your reply.

""" + O.OP_DOCS


@dataclass
class PlanContext:
    source_duration: float
    analysis: dict
    project_name: str = ""
    brand_styles: list[tuple[str, str, BrandStyleConfig]] = field(default_factory=list)  # (id, name, cfg)
    logo_assets: list[tuple[str, str]] = field(default_factory=list)  # (id, filename)
    music_assets: list[tuple[str, str]] = field(default_factory=list)
    default_brand_id: str | None = None

    def brand_lookup(self, bid: str | None, name: str | None):
        for i, n, cfg in self.brand_styles:
            if (bid and i == bid) or (name and n.lower() == name.lower()):
                return i, cfg
        if not bid and not name and self.brand_styles:
            pick = next((b for b in self.brand_styles if b[0] == self.default_brand_id), self.brand_styles[0])
            return pick[0], pick[2]
        return None

    @property
    def default_logo(self) -> str | None:
        return self.logo_assets[0][0] if self.logo_assets else None


@dataclass
class PlanResult:
    plan: EditPlan
    reply: str
    notes: list[str]
    rejected: list[str]
    provider: str
    operations: list[dict]


def _label(i: int, n: int, seg: dict) -> str:
    text = (seg.get("text") or "").strip()
    if i == 0:
        kind = "Opening hook"
    elif i == n - 1:
        kind = "Closing moment"
    elif seg.get("highlight"):
        kind = "Key moment"
    elif text:
        kind = "Talking point"
    else:
        kind = "Visual scene"
    if text:
        excerpt = text if len(text) <= 70 else text[:67].rsplit(" ", 1)[0] + "…"
        return f"{kind}: “{excerpt}”"
    motion = seg.get("motion")
    return f"{kind} ({'high motion' if motion and motion > 0.5 else 'no speech'})"


def base_plan(analysis: dict, preset: str = "instagram_reel") -> EditPlan:
    segs = analysis.get("segments") or []
    n = len(segs)
    segments = []
    for i, s in enumerate(segs):
        has_speech = bool((s.get("text") or "").strip())
        segments.append(Segment(
            id=s["id"], start=s["start"], end=s["end"], description=_label(i, n, s), highlight=bool(s.get("highlight")),
            thumbnail_asset_id=s.get("thumbnail_asset_id"),
            audio_suggestion="Dialogue — keep voice clear, duck music" if has_speech else "No speech — let music carry this scene",
        ))
    plan = EditPlan(output_preset=preset, segments=segments)
    plan.captions.enabled = bool(analysis.get("has_speech"))
    plan.intro.title = (analysis.get("hook") or "")[:60]
    return plan


def _context_message(plan: EditPlan, ctx: PlanContext, instruction: str, first: bool) -> str:
    a = ctx.analysis
    scenes = []
    for i, s in enumerate(plan.segments):
        scenes.append({"index": i, "id": s.id, "start": round(s.start, 2), "end": round(s.end, 2), "keep": s.keep,
                       "speech": (next((x.get("text", "") for x in a.get("segments", []) if x["id"] == s.id), "") or "")[:220],
                       "highlight": s.highlight, "effect": s.effect, "transition_in": s.transition_in})
    plan_view = plan.model_dump(exclude={"segments"})
    ctx_obj = {
        "video": {"duration": round(ctx.source_duration, 2), "width": a.get("width"), "height": a.get("height"),
                  "has_speech": a.get("has_speech"), "language": a.get("language"),
                  "pauses": [[round(x, 2), round(y, 2)] for x, y in (a.get("silences") or [])[:40]],
                  "scene_cuts": [round(x, 2) for x in (a.get("scene_cuts") or [])[:60]],
                  "transcription": a.get("transcription_status")},
        "scenes": scenes,
        "current_plan": plan_view,
        "brand_styles": [n for _, n, _ in ctx.brand_styles],
        "logo_assets": [{"id": i, "name": n} for i, n in ctx.logo_assets],
        "music_assets": [{"id": i, "name": n} for i, n in ctx.music_assets],
        "is_first_request": first,
    }
    return "CONTEXT:\n" + json.dumps(ctx_obj, ensure_ascii=False) + "\n\nUSER REQUEST:\n" + instruction


def _first_sentence(analysis: dict) -> str:
    return (analysis.get("hook") or "").strip()


def _resolve_ops(out: PlannerOutput) -> tuple[list[tuple[str, BaseModel]], list[str]]:
    parsed, rejected = [], []
    for call in out.operations[:60]:
        try:
            args = json.loads(call.args_json or "{}")
            if not isinstance(args, dict):
                raise O.OperationError(f"{call.op}: args must be an object")
            parsed.append(O.parse_operation(call.op, args))
        except (json.JSONDecodeError, O.OperationError) as e:
            rejected.append(str(e) if isinstance(e, O.OperationError) else f"{call.op}: invalid JSON args")
    return parsed, rejected


def _apply_each(plan: EditPlan, ops_list, ctx: PlanContext) -> tuple[EditPlan, list[str], list[str], list[dict]]:
    """Apply operations one by one so a single bad op doesn't discard the rest."""
    notes, rejected, applied = [], [], []
    for name, model in ops_list:
        try:
            plan, n = O.apply_operations(plan, [(name, model)], source_duration=ctx.source_duration,
                                         brand_lookup=ctx.brand_lookup, default_logo_id=ctx.default_logo)
            notes += n
            applied.append({"op": name, "args": model.model_dump(exclude_none=True)})
        except O.OperationError as e:
            rejected.append(str(e))
    return plan, notes, rejected, applied


def estimate_length(plan: EditPlan, analysis: dict) -> float:
    from ..engine.timeline import build_timeline  # local import to avoid cycles

    try:
        tl = build_timeline(plan, analysis)
        return tl.duration
    except Exception:
        return float(analysis.get("duration") or 30)


def run_instruction(plan: EditPlan, instruction: str, ctx: PlanContext, *, first: bool = False,
                    template_id: str | None = None, provider: BaseProvider | None = None) -> PlanResult:
    provider = provider if provider is not None else get_provider()
    rejected: list[str] = []
    notes: list[str] = []
    applied: list[dict] = []
    scene_notes = []
    reply = ""
    used = "rules"

    if template_id and template_id in TEMPLATES:
        plan, n, r, a = _apply_each(plan, TEMPLATES[template_id]["ops"], ctx)
        notes += n
        rejected += r
        applied += a

    if first and ctx.default_brand_id:
        plan, n, r, a = _apply_each(plan, [("apply_brand_style", O.ApplyBrandStyle(brand_style_id=ctx.default_brand_id))], ctx)
        notes += n
        rejected += r
        applied += a

    llm_error = None
    if provider is not None and instruction.strip():
        try:
            out = provider.plan(SYSTEM_PROMPT, _context_message(plan, ctx, instruction, first))
            ops_list, rej = _resolve_ops(out)
            rejected += rej
            plan, n, r, a = _apply_each(plan, ops_list, ctx)
            notes += n
            rejected += r
            applied += a
            reply = out.reply.strip()
            scene_notes = out.scene_notes
            used = provider.name
        except ProviderError as e:
            llm_error = str(e)
            log.warning("LLM provider failed: %s — falling back to rule engine", e)

    if used == "rules" and instruction.strip():
        ops_list, unknown = parse_instruction(
            instruction, has_logo=bool(ctx.default_logo), brand_names=[n for _, n, _ in ctx.brand_styles],
            project_name=ctx.project_name, first_sentence=_first_sentence(ctx.analysis),
            current_length=estimate_length(plan, ctx.analysis))
        plan, n, r, a = _apply_each(plan, ops_list, ctx)
        notes += n
        rejected += r + unknown
        applied += a
        if not ops_list and not applied:
            rejected.append("I couldn't map that request to an edit. Try e.g. “make captions bigger and yellow”, “add zoom-in effects”, "
                            "“remove the first 5 seconds”, “add cinematic background music”, “make it 30 seconds”.")
        if llm_error:
            rejected.insert(0, f"AI provider unavailable ({llm_error}); used the built-in parser instead.")

    for sn in scene_notes:
        if 0 <= sn.index < len(plan.segments):
            seg = plan.segments[sn.index]
            seg.description = sn.description[:300]
            if sn.caption_text and not (next((x.get("text") for x in ctx.analysis.get("segments", []) if x["id"] == seg.id), "") or "").strip():
                seg.caption_text = sn.caption_text[:200]
    plan = EditPlan.model_validate(plan.model_dump())

    if not reply:
        if notes:
            reply = ("Here's my editing plan:" if first else "Done — I updated the plan:") + "\n• " + "\n• ".join(dict.fromkeys(notes))
        else:
            reply = "I didn't change anything."
    if rejected:
        reply += "\n\nNote: " + " ".join(dict.fromkeys(rejected))
    return PlanResult(plan=plan, reply=reply, notes=notes, rejected=rejected, provider=used, operations=applied)
