"""Animated caption generation as ASS subtitles (rendered by libass inside FFmpeg).

Animations:
  pop      – line pops in; the spoken word is highlighted and slightly enlarged
  karaoke  – full line visible; the spoken word changes to the highlight colour
  word     – one word at a time, popping in
  fade     – line fades in/out
  none     – static line
"""
from __future__ import annotations

from pathlib import Path

from ..schemas.plan import CaptionStyle


def _ass_color(hex_rgb: str, alpha: int = 0) -> str:
    r, g, b = hex_rgb[1:3], hex_rgb[3:5], hex_rgb[5:7]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _ts(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _clean(w: str, upper: bool) -> str:
    w = w.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")
    return w.upper() if upper else w


def write_ass(path: Path, events: list[dict], style: CaptionStyle, width: int, height: int) -> int:
    scale = width / 1080 if width <= height else height / 1080
    size = int(style.size * scale)
    outline = style.outline_width * scale
    shadow = style.shadow * scale
    if style.position == "bottom":
        align, margin_v = 2, int(height * (0.2 if height > width else 0.1))
    elif style.position == "top":
        align, margin_v = 8, int(height * (0.14 if height > width else 0.08))
    else:
        align, margin_v = 5, 0
    border_style = 3 if style.background_box else 1
    back = _ass_color("#000000", 0x60) if style.background_box else _ass_color("#000000", 0x80)
    primary = _ass_color(style.primary_color)
    hl = _ass_color(style.highlight_color)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{style.font},{size},{primary},{hl},{_ass_color(style.outline_color)},{back},-1,0,0,0,100,100,{1 if style.font != 'Bebas Neue' else 2},0,{border_style},{outline:.1f},{shadow:.1f},{align},{int(width * 0.08)},{int(width * 0.08)},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    up = style.uppercase
    anim = style.animation
    for ev in events:
        ws = ev["words"]
        if not ws:
            continue
        if anim in ("fade", "none"):
            text = " ".join(_clean(w["w"], up) for w in ws)
            fx = r"{\fad(160,120)}" if anim == "fade" else ""
            lines.append(f"Dialogue: 0,{_ts(ev['start'])},{_ts(ev['end'])},Cap,,0,0,0,,{fx}{text}")
            continue
        if anim == "word":
            for j, w in enumerate(ws):
                end = ws[j + 1]["s"] if j + 1 < len(ws) else ev["end"]
                fx = r"{\fscx70\fscy70\t(0,90,\fscx112\fscy112)\t(90,160,\fscx100\fscy100)\c" + hl + "}"
                lines.append(f"Dialogue: 0,{_ts(w['s'])},{_ts(max(end, w['s'] + 0.1))},Cap,,0,0,0,,{fx}{_clean(w['w'], up)}")
            continue
        # pop / karaoke: one event per spoken word, line visible with current word highlighted
        for j, w in enumerate(ws):
            start = ev["start"] if j == 0 else w["s"]
            end = ws[j + 1]["s"] if j + 1 < len(ws) else ev["end"]
            if end <= start:
                continue
            parts = []
            for k, x in enumerate(ws):
                t = _clean(x["w"], up)
                if k == j:
                    if anim == "pop":
                        parts.append(r"{\c" + hl + r"\fscx112\fscy112}" + t + r"{\c" + primary + r"\fscx100\fscy100}")
                    else:
                        parts.append(r"{\c" + hl + "}" + t + r"{\c" + primary + "}")
                else:
                    parts.append(t)
            prefix = r"{\fscx80\fscy80\t(0,110,\fscx100\fscy100)}" if (anim == "pop" and j == 0) else ""
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{prefix}{' '.join(parts)}")
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)
