"""Intro/outro motion-graphics cards rendered with HyperFrames (HTML + GSAP → MP4 via headless Chrome).

Falls back to an FFmpeg drawtext animation if HyperFrames/Chrome is unavailable.
"""
from __future__ import annotations

import html
import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from ..config import BASE_DIR, get_settings
from ..schemas.plan import CardSettings
from .ff import run_ffmpeg

log = logging.getLogger(__name__)
GSAP = BASE_DIR / "motion" / "node_modules" / "gsap" / "dist" / "gsap.min.js"


def _chrome() -> str | None:
    s = get_settings()
    for p in (s.chrome_path, os.environ.get("PUPPETEER_EXECUTABLE_PATH", ""), "/opt/pw-browsers/chromium", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome"):
        if p and Path(p).exists():
            return p
    return None


def hyperframes_available() -> bool:
    return Path(get_settings().hyperframes_bin).exists() and GSAP.exists() and _chrome() is not None


def _composition(card: CardSettings, w: int, h: int, accent: str, logo_name: str | None, kicker: str) -> str:
    title = html.escape(card.title or "")
    sub = html.escape(card.subtitle or "")
    d = card.duration
    big = int(min(w, h) * (0.105 if card.style != "kinetic" else 0.12))
    small = int(min(w, h) * 0.034)
    logo = f'<img id="logo" class="clip" data-start="0" data-duration="{d}" data-track-index="5" src="{logo_name}"/>' if logo_name else ""
    styles = {
        "glow": f"#bg{{background:radial-gradient(circle at 50% 50%,{accent}66 0%,{accent}22 30%,#05060a 65%)}}",
        "minimal": "#bg{background:#07080c}",
        "kinetic": f"#bg{{background:linear-gradient(160deg,#05060a 0%,{accent}33 50%,#05060a 100%)}}",
        "step": f"#bg{{background:radial-gradient(ellipse at 50% 40%,{accent}40 0%,#05060a 60%)}}",
    }[card.style]
    timeline = {
        "glow": f"""tl.fromTo('#bg',{{opacity:0,scale:1.25}},{{opacity:1,scale:1,duration:1.1,ease:'power2.out'}},0)
.fromTo('#kicker',{{opacity:0,y:30,letterSpacing:'0.8em'}},{{opacity:1,y:0,letterSpacing:'0.4em',duration:.7}},0.15)
.fromTo('#title',{{opacity:0,y:70,filter:'blur(14px)'}},{{opacity:1,y:0,filter:'blur(0px)',duration:.8,ease:'power4.out'}},0.3)
.fromTo('#sub',{{opacity:0,y:30}},{{opacity:1,y:0,duration:.6}},0.7)""",
        "minimal": """tl.fromTo('#title',{opacity:0,y:40},{opacity:1,y:0,duration:.7,ease:'power3.out'},0.1)
.fromTo('#bar',{scaleX:0},{scaleX:1,duration:.7,ease:'power3.inOut'},0.35)
.fromTo('#sub',{opacity:0},{opacity:1,duration:.5},0.6)""",
        "kinetic": """tl.fromTo('#title',{opacity:0,scale:2.6,rotation:-6},{opacity:1,scale:1,rotation:0,duration:.55,ease:'back.out(1.8)'},0.05)
.to('#title',{scale:1.06,duration:.12,yoyo:true,repeat:1},0.62)
.fromTo('#sub',{opacity:0,x:-120},{opacity:1,x:0,duration:.45,ease:'power3.out'},0.5)
.fromTo('#bar',{scaleX:0},{scaleX:1,duration:.5},0.3)""",
        "step": """tl.fromTo('#num',{opacity:0,scale:.6},{opacity:.18,scale:1,duration:.9,ease:'power2.out'},0)
.fromTo('#kicker',{opacity:0,y:20},{opacity:1,y:0,duration:.5},0.2)
.fromTo('#title',{opacity:0,y:50},{opacity:1,y:0,duration:.7,ease:'power4.out'},0.35)
.fromTo('#sub',{opacity:0},{opacity:1,duration:.5},0.7)""",
    }[card.style]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="UTF-8"/><meta name="viewport" content="width={w}, height={h}"/>
<script src="gsap.min.js"></script>
<style>*{{margin:0;padding:0;box-sizing:border-box}}html,body{{width:{w}px;height:{h}px;overflow:hidden;background:#05060a}}
#root{{position:relative;width:{w}px;height:{h}px;font-family:'Montserrat','Inter',sans-serif}}
#bg{{position:absolute;inset:0}}{styles}
.c{{position:absolute;left:0;width:100%;text-align:center;padding:0 {int(w * 0.08)}px}}
#kicker{{top:{int(h * 0.36)}px;color:{accent};font-size:{small}px;font-weight:800;letter-spacing:.4em}}
#num{{top:{int(h * 0.28)}px;color:#fff;font-size:{int(big * 3.2)}px;font-weight:900;line-height:1}}
#title{{top:{int(h * 0.42)}px;color:#fff;font-size:{big}px;font-weight:800;line-height:1.08;letter-spacing:-0.02em;text-shadow:0 0 40px {accent}55}}
#sub{{top:{int(h * 0.62)}px;color:#d7dbea;font-size:{int(small * 1.25)}px;font-weight:600}}
#bar{{position:absolute;left:{int(w * 0.35)}px;width:{int(w * 0.3)}px;top:{int(h * 0.585)}px;height:{max(4, int(h * 0.004))}px;background:{accent};transform-origin:left center}}
#logo{{position:absolute;left:50%;top:{int(h * 0.2)}px;width:{int(w * 0.18)}px;transform:translateX(-50%)}}</style></head>
<body><div id="root" data-composition-id="main" data-start="0" data-duration="{d}" data-width="{w}" data-height="{h}">
<div id="bg" class="clip" data-start="0" data-duration="{d}" data-track-index="0"></div>
{'<div id="num" class="c clip" data-start="0" data-duration="' + str(d) + '" data-track-index="1">' + html.escape(kicker[-2:]) + '</div>' if card.style == 'step' else ''}
<div id="kicker" class="c clip" data-start="0" data-duration="{d}" data-track-index="2">{html.escape(kicker) if card.style in ('glow', 'step') else ''}</div>
<div id="title" class="c clip" data-start="0" data-duration="{d}" data-track-index="3">{title}</div>
<div id="bar" class="clip" data-start="0" data-duration="{d}" data-track-index="4" style="{'' if card.style in ('minimal', 'kinetic') else 'display:none'}"></div>
<div id="sub" class="c clip" data-start="0" data-duration="{d}" data-track-index="6">{sub}</div>
{logo}
</div>
<script>const tl=gsap.timeline({{paused:true}});
{timeline};
tl.to('#root',{{opacity:0,duration:.35}},{max(0.5, d - 0.35)});
window.__timelines["main"]=tl;tl.seek(0);</script></body></html>"""


def render_card(card: CardSettings, out: Path, w: int, h: int, accent: str, workdir: Path, *, logo: Path | None = None,
                kicker: str = "", should_cancel=None) -> str:
    """Render a card to `out` (silent H.264 MP4, 30 fps). Returns the engine used."""
    if hyperframes_available():
        proj = workdir / f"hf_{out.stem}"
        shutil.rmtree(proj, ignore_errors=True)
        proj.mkdir(parents=True)
        shutil.copy(GSAP, proj / "gsap.min.js")
        logo_name = None
        if logo and logo.exists():
            logo_name = "logo" + logo.suffix.lower()
            shutil.copy(logo, proj / logo_name)
        (proj / "index.html").write_text(_composition(card, w, h, accent, logo_name, kicker), encoding="utf-8")
        (proj / "hyperframes.json").write_text(json.dumps({"paths": {"assets": "assets"}}))
        env = {**os.environ, "PUPPETEER_EXECUTABLE_PATH": _chrome() or "", "HYPERFRAMES_SKIP_SKILLS": "1", "DO_NOT_TRACK": "1",
               "HYPERFRAMES_NO_TELEMETRY": "1", "HYPERFRAMES_TELEMETRY_DISABLED": "1"}
        raw = proj / "card.mp4"
        try:
            r = subprocess.run([get_settings().hyperframes_bin, "render", "-o", str(raw), "--quiet"], cwd=proj, env=env,
                               capture_output=True, text=True, timeout=300)
            if r.returncode == 0 and raw.exists() and raw.stat().st_size > 1000:
                run_ffmpeg(["-i", str(raw), "-vf", f"scale={w}:{h},fps=30,format=yuv420p,setsar=1", "-an", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "18", "-t", str(card.duration), str(out)], should_cancel=should_cancel)
                return "hyperframes"
            log.warning("HyperFrames render failed (%s): %s", r.returncode, (r.stderr or r.stdout)[-500:])
        except subprocess.TimeoutExpired:
            log.warning("HyperFrames render timed out")
    _ffmpeg_card(card, out, w, h, accent, logo, should_cancel)
    return "ffmpeg"


def _ffmpeg_card(card: CardSettings, out: Path, w: int, h: int, accent: str, logo: Path | None, should_cancel) -> None:
    font = "/usr/share/fonts/truetype/montserrat/Montserrat-ExtraBold.ttf"
    if not Path(font).exists():
        font = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    tf = out.with_suffix(".title.txt")
    sf = out.with_suffix(".sub.txt")
    tf.write_text(card.title or " ")
    sf.write_text(card.subtitle or " ")
    d = card.duration
    big = int(min(w, h) * 0.09)
    small = int(min(w, h) * 0.04)
    a = accent.lstrip("#")
    vf = (f"drawbox=x=0:y=0:w={w}:h={h}:color=0x{a}@0.10:t=fill,"
          f"drawtext=fontfile={font}:textfile={tf}:fontsize={big}:fontcolor=white:x=(w-text_w)/2:"
          f"y=h*0.44-text_h/2+40*max(0\\,1-t/0.6):alpha='min(1\\,t/0.5)*min(1\\,({d}-t)/0.35)',"
          f"drawtext=fontfile={font}:textfile={sf}:fontsize={small}:fontcolor=0x{a}:x=(w-text_w)/2:y=h*0.56:"
          f"alpha='min(1\\,max(0\\,t-0.4)/0.5)*min(1\\,({d}-t)/0.35)',format=yuv420p")
    run_ffmpeg(["-f", "lavfi", "-i", f"color=c=0x05060A:s={w}x{h}:r=30:d={d}", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "18", "-t", str(d), str(out)], should_cancel=should_cancel)
