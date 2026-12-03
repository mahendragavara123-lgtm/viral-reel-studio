"""Turns an EditPlan + analysis into a concrete timeline of clips (source ranges → output times)."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..schemas.plan import EditPlan

MIN_CLIP = 0.35
FPS = 30
PAD = 0.12  # keep a little audio around words when removing pauses


@dataclass
class Clip:
    src_start: float
    src_end: float
    seg_index: int
    seg_id: str
    speed: float
    effect: str
    transition_in: str
    transition_duration: float
    sfx: str | None
    first_of_segment: bool
    out_start: float = 0.0

    @property
    def src_len(self) -> float:
        return self.src_end - self.src_start

    @property
    def out_len(self) -> float:
        return self.src_len / self.speed


@dataclass
class Timeline:
    clips: list[Clip] = field(default_factory=list)
    duration: float = 0.0

    def src_to_out(self, t: float) -> float | None:
        for c in self.clips:
            if c.src_start <= t < c.src_end:
                return c.out_start + (t - c.src_start) / c.speed
        return None


def _subtract(ranges: list[tuple[float, float]], holes: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out = []
    for a, b in ranges:
        pieces = [(a, b)]
        for h0, h1 in holes:
            nxt = []
            for p0, p1 in pieces:
                if h1 <= p0 or h0 >= p1:
                    nxt.append((p0, p1))
                    continue
                if h0 > p0:
                    nxt.append((p0, h0))
                if h1 < p1:
                    nxt.append((h1, p1))
            pieces = nxt
        out += pieces
    return out


def _silences(plan: EditPlan, analysis: dict) -> list[tuple[float, float]]:
    levels = analysis.get("silences_by_level") or {"-35": analysis.get("silences") or []}
    key = min(levels.keys(), key=lambda k: abs(float(k) - plan.silence_threshold_db))
    spans = []
    for a, b in levels.get(key, []):
        if b - a >= plan.min_silence:
            spans.append((a + PAD, b - PAD))
    return [(a, b) for a, b in spans if b - a > 0.1]


def build_timeline(plan: EditPlan, analysis: dict) -> Timeline:
    duration = float(analysis.get("duration") or 0)
    words = (analysis.get("transcript") or {}).get("words") or []
    lo, hi = plan.trim_start, min(plan.trim_end or duration, duration)
    holes = [tuple(c) for c in plan.cut_ranges]
    if plan.remove_silence:
        holes += _silences(plan, analysis)
    holes.sort()

    clips: list[Clip] = []
    for i, seg in enumerate(plan.segments):
        if not seg.keep:
            continue
        a, b = max(seg.start, lo), min(seg.end, hi)
        if b - a < MIN_CLIP:
            continue
        pieces = [(p0, p1) for p0, p1 in _subtract([(a, b)], holes) if p1 - p0 >= MIN_CLIP]
        for k, (p0, p1) in enumerate(pieces):
            effect = seg.effect
            if effect == "punch_in" and k % 2 == 1:
                effect = "none"  # classic jump-cut punch: alternate in/out
            clips.append(Clip(src_start=round(p0, 3), src_end=round(p1, 3), seg_index=i, seg_id=seg.id,
                              speed=round(seg.speed * plan.speed, 4), effect=effect,
                              transition_in=seg.transition_in if k == 0 else "none",
                              transition_duration=seg.transition_duration, sfx=seg.sfx if k == 0 else None,
                              first_of_segment=k == 0))
    if not clips:
        raise ValueError("Nothing left to render — every part of the video was trimmed or cut. Undo a trim or cut and try again.")
    clips[0].transition_in = "none"

    if plan.target_duration:
        _fit_to_target(clips, plan.target_duration, words)

    # quantise to whole frames so output timing is exact across many cuts
    for c in clips:
        frames = max(round(MIN_CLIP * FPS), round(c.out_len * FPS))
        c.src_end = round(c.src_start + frames / FPS * c.speed, 4)
        c.transition_duration = round(c.transition_duration * FPS) / FPS

    # clamp transitions so both neighbours can hold them, then lay out output times
    t = 0.0
    for idx, c in enumerate(clips):
        if idx > 0 and c.transition_in != "none":
            prev = clips[idx - 1]
            c.transition_duration = round(max(0.15, min(c.transition_duration, prev.out_len * 0.45, c.out_len * 0.45)) * FPS) / FPS
            if min(prev.out_len, c.out_len) < 0.5:
                c.transition_in = "none"
        if idx > 0 and c.transition_in != "none":
            t -= c.transition_duration
        c.out_start = round(t, 4)
        t += c.out_len
    return Timeline(clips=clips, duration=round(t, 3))


def _fit_to_target(clips: list[Clip], target: float, words: list[dict]) -> None:
    def total() -> float:
        return sum(c.out_len for c in clips) - sum(c.transition_duration for c in clips[1:] if c.transition_in != "none")

    for _ in range(3):
        cur = total()
        if cur <= target + 0.05:
            return
        # drop the weakest short clips first if we're far over, else shrink proportionally
        k = target / cur
        for c in clips:
            new_len = max(MIN_CLIP, c.src_len * k)
            new_end = c.src_start + new_len
            # snap to the end of the last word that finishes before new_end (avoid cutting mid-word)
            ends = [w["e"] for w in words if c.src_start < w["e"] <= new_end + 0.01]
            if ends and ends[-1] - c.src_start >= new_len * 0.6:
                new_end = ends[-1] + 0.05
            c.src_end = round(min(c.src_end, max(c.src_start + MIN_CLIP, new_end)), 3)
    # final hard trim from the end if still over (e.g. many tiny clips)
    while total() > target + 0.05 and len(clips) > 1:
        over = total() - target
        last = clips[-1]
        if last.out_len - over >= MIN_CLIP:
            last.src_end = round(last.src_end - over * last.speed, 3)
        else:
            clips.pop()


def caption_events(plan: EditPlan, analysis: dict, tl: Timeline) -> list[dict]:
    """Group transcript words (mapped to output time) into caption lines. Respects per-scene caption overrides."""
    cs = plan.captions
    words = (analysis.get("transcript") or {}).get("words") or []
    overrides = {s.id: s.caption_text for s in plan.segments if s.caption_text}
    events: list[dict] = []
    for c in tl.clips:
        if c.seg_id in overrides:
            if c.first_of_segment:
                span_end = max((x.out_start + x.out_len for x in tl.clips if x.seg_id == c.seg_id), default=c.out_start + c.out_len)
                text = overrides[c.seg_id]
                toks = text.split()
                dur = span_end - c.out_start
                step = dur / max(1, len(toks))
                events.append({"start": c.out_start, "end": span_end, "words": [
                    {"w": w, "s": c.out_start + j * step, "e": c.out_start + (j + 1) * step} for j, w in enumerate(toks)]})
            continue
        line: list[dict] = []
        for w in words:
            mid = (w["s"] + w["e"]) / 2
            if not (c.src_start <= mid < c.src_end):
                continue
            s = c.out_start + max(0.0, w["s"] - c.src_start) / c.speed
            e = c.out_start + min(c.src_len, w["e"] - c.src_start) / c.speed
            item = {"w": w["w"], "s": round(s, 3), "e": round(max(e, s + 0.08), 3)}
            if line and (len(line) >= cs.max_words or item["s"] - line[-1]["e"] > 0.6 or line[-1]["w"][-1:] in ".?!,"):
                events.append({"start": line[0]["s"], "end": line[-1]["e"], "words": line})
                line = []
            line.append(item)
        if line:
            events.append({"start": line[0]["s"], "end": line[-1]["e"], "words": line})
    # extend each line until the next starts (max +0.5s) so captions don't flicker
    for a, b in zip(events, events[1:]):
        a["end"] = round(min(b["start"], a["end"] + 0.5), 3)
    if events:
        events[-1]["end"] = round(min(tl.duration, events[-1]["end"] + 0.5), 3)
    return events
