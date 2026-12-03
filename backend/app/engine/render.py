"""The render engine: EditPlan + analysis + source → finished MP4.

Pipeline (each step is a separate FFmpeg process so progress, cancellation and errors are precise):
  1. per-clip render: trim, speed, fit to preset (crop / blurred background / letterbox), motion effect, colour grade
  2. body: hard-cut runs concatenated, transitions via xfade/acrossfade, animated captions (libass), logo, progress bar
  3. intro/outro motion cards (HyperFrames, FFmpeg fallback) and voiceover (Edge TTS, espeak-ng fallback)
  4. final: cards joined with crossfades; music (ducked under speech), sound effects, voiceover; loudness-normalised
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..config import get_settings
from ..schemas.plan import PRESETS, EditPlan
from . import audio_synth, captions, motion, tts
from .ff import CancelledError, ass_escape_path, probe, run_ffmpeg
from .timeline import build_timeline, caption_events

log = logging.getLogger(__name__)
FPS = 30
XFADE = {"fade": "fade", "dissolve": "dissolve", "whip": "smoothleft", "zoom": "zoomin", "slide": "slideup",
         "light_leak": "fadewhite", "wipe": "wipeleft", "circle": "circleopen", "blur": "hblur"}
MUSIC_GAIN_DB = {"cinematic": -3.0, "upbeat": 0.0, "lofi": -3.0, "ambient": -5.5, "energetic": -1.0, "custom": 0.0}
SFX_LEAD = {"whoosh": 0.3, "swoosh": 0.18, "riser": 1.45, "impact": 0.0, "pop": 0.0, "click": 0.0}
GRADES = {
    "none": "",
    "cinematic": "eq=contrast=1.08:saturation=0.92:gamma=0.97,colorbalance=rs=-0.04:gs=-0.01:bs=0.06:rh=0.07:gh=0.01:bh=-0.06,vignette=angle=PI/5",
    "vibrant": "eq=saturation=1.32:contrast=1.06,unsharp=5:5:0.4",
    "warm": "colorbalance=rs=0.07:gs=0.02:bs=-0.07:rm=0.05:bm=-0.05,eq=saturation=1.1",
    "cool": "colorbalance=rs=-0.06:bs=0.09:bm=0.05,eq=saturation=1.02",
    "bw": "hue=s=0,eq=contrast=1.15",
    "vintage": "curves=preset=vintage,eq=saturation=0.85,vignette=angle=PI/4",
    "moody": "eq=brightness=-0.03:contrast=1.15:saturation=0.78,colorbalance=bs=0.05:bm=0.03,vignette=angle=PI/4",
}


@dataclass
class RenderInputs:
    source: Path
    analysis: dict
    plan: EditPlan
    workdir: Path
    on_progress: Callable[[float, str], None]
    should_cancel: Callable[[], bool]
    logo_path: Path | None = None
    music_path: Path | None = None
    project_name: str = ""


@dataclass
class RenderResult:
    path: Path
    duration: float
    width: int
    height: int
    notes: list[str] = field(default_factory=list)
    engines: dict = field(default_factory=dict)
    poster: Path | None = None


def _even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


def _fit_filter(mode: str, W: int, H: int, inp: str, out: str) -> str:
    if mode == "crop":
        return f"[{inp}]scale={W}:{H}:force_original_aspect_ratio=increase:flags=bicubic,crop={W}:{H}[{out}]"
    if mode == "fit":
        return (f"[{inp}]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=bicubic,"
                f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black[{out}]")
    return (f"[{inp}]split=2[fa][fb];"
            f"[fa]scale={W // 4}:{H // 4}:force_original_aspect_ratio=increase,crop={W // 4}:{H // 4},boxblur=12:2,"
            f"eq=brightness=-0.08:saturation=1.1,scale={W}:{H}[bg];"
            f"[fb]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=bicubic[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[{out}]")


def _effect_filter(effect: str, W: int, H: int, d: float) -> str:
    z = 0.14
    if effect == "zoom_in":
        return (f"scale=w='2*trunc({W}*(1+{z}*t/{d:.3f})/2)':h='2*trunc({H}*(1+{z}*t/{d:.3f})/2)':eval=frame:flags=bicubic,"
                f"crop={W}:{H}")
    if effect == "zoom_out":
        return (f"scale=w='2*trunc({W}*(1+{z}*(1-t/{d:.3f}))/2)':h='2*trunc({H}*(1+{z}*(1-t/{d:.3f}))/2)':eval=frame:flags=bicubic,"
                f"crop={W}:{H}")
    if effect == "punch_in":
        return f"scale={_even(W * 1.18)}:{_even(H * 1.18)}:flags=bicubic,crop={W}:{H}"
    if effect in ("pan_left", "pan_right"):
        x = f"(iw-{W})*(1-t/{d:.3f})" if effect == "pan_left" else f"(iw-{W})*t/{d:.3f}"
        return f"scale={_even(W * 1.15)}:{_even(H * 1.15)}:flags=bicubic,crop={W}:{H}:x='{x}':y='(ih-{H})/2'"
    if effect == "shake":
        return (f"scale={_even(W * 1.08)}:{_even(H * 1.08)}:flags=bicubic,"
                f"crop={W}:{H}:x='(iw-{W})/2*(1+0.6*sin(t*31))':y='(ih-{H})/2*(1+0.6*cos(t*23))'")
    return ""


def _atempo(speed: float) -> str:
    return f"atempo={speed:.4f}," if abs(speed - 1) > 1e-3 else ""


def render(inp: RenderInputs) -> RenderResult:
    s = get_settings()
    plan, a = inp.plan, inp.analysis
    W, H = PRESETS[plan.output_preset]["width"], PRESETS[plan.output_preset]["height"]
    wd = inp.workdir
    notes: list[str] = []
    engines: dict = {}
    cancel = inp.should_cancel

    def prog(p: float, stage: str):
        inp.on_progress(max(0.0, min(0.999, p)), stage)

    def check():
        if cancel():
            raise CancelledError()

    prog(0.01, "Building timeline")
    tl = build_timeline(plan, a)
    has_audio = bool(a.get("has_audio"))
    total_out = sum(c.out_len for c in tl.clips)

    # ---------- 1. clips ----------
    clip_files: list[Path] = []
    done = 0.0
    for i, c in enumerate(tl.clips):
        check()
        d = c.out_len
        out = wd / f"clip_{i:03d}.mkv"
        eff = _effect_filter(c.effect, W, H, d)
        grade = GRADES.get(plan.color_grade, "")
        chain = [f"[0:v]setpts=(PTS-STARTPTS)/{c.speed:.4f}[sv]", _fit_filter(plan.fit_mode, W, H, "sv", "fit")]
        tail = ",".join(x for x in (eff, grade, f"fps={FPS}", "format=yuv420p", "setsar=1") if x)
        chain.append(f"[fit]{tail}[v]")
        args = ["-ss", f"{c.src_start:.3f}", "-t", f"{c.src_len:.3f}", "-i", str(inp.source)]
        if has_audio:
            chain.append(f"[0:a]asetpts=PTS-STARTPTS,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                         f"{_atempo(c.speed)}afade=t=in:d=0.02,apad,atrim=0:{d:.3f},afade=t=out:st={max(0, d - 0.03):.3f}:d=0.03[a]")
            amap = "[a]"
        else:
            args += ["-f", "lavfi", "-t", f"{d:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
            amap = "1:a"
        args += ["-filter_complex", ";".join(chain), "-map", "[v]", "-map", amap, "-t", f"{d:.3f}",
                 "-c:v", "libx264", "-preset", s.ffmpeg_preset, "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", str(out)]
        base = done
        run_ffmpeg(args, duration=d, should_cancel=cancel,
                   on_progress=lambda p, base=base, d=d: prog(0.03 + 0.5 * (base + p * d) / total_out, f"Rendering scene clips ({i + 1}/{len(tl.clips)})"))
        done += d
        clip_files.append(out)

    # ---------- 2. body: transitions + captions + logo + progress bar ----------
    check()
    prog(0.54, "Joining clips with transitions")
    groups: list[list[int]] = []
    for i, c in enumerate(tl.clips):
        if i == 0 or c.transition_in != "none":
            groups.append([i])
        else:
            groups[-1].append(i)
    args: list[str] = []
    for f in clip_files:
        args += ["-i", str(f)]
    fc: list[str] = []
    glen: list[float] = []
    for g, members in enumerate(groups):
        ins = "".join(f"[{m}:v][{m}:a]" for m in members)
        fc.append(f"{ins}concat=n={len(members)}:v=1:a=1[gc{g}][ga{g}]")
        fc.append(f"[gc{g}]settb=AVTB,fps={FPS},format=yuv420p[gv{g}]")
        glen.append(sum(tl.clips[m].out_len for m in members))
    vacc, aacc, acc = "gv0", "ga0", glen[0]
    for g in range(1, len(groups)):
        c = tl.clips[groups[g][0]]
        td = c.transition_duration
        fc.append(f"[{vacc}][gv{g}]xfade=transition={XFADE.get(c.transition_in, 'fade')}:duration={td:.3f}:offset={acc - td:.3f}[xv{g}]")
        fc.append(f"[{aacc}][ga{g}]acrossfade=d={td:.3f}:c1=tri:c2=tri[xa{g}]")
        vacc, aacc = f"xv{g}", f"xa{g}"
        acc += glen[g] - td
    body_d = acc
    vcur = vacc
    n_inputs = len(clip_files)

    if plan.captions.enabled:
        events = caption_events(plan, a, tl)
        if events:
            ass = wd / "captions.ass"
            n = captions.write_ass(ass, events, plan.captions, W, H)
            fc.append(f"[{vcur}]ass='{ass_escape_path(ass)}'[vcap]")
            vcur = "vcap"
            engines["captions"] = f"{n} animated caption events ({plan.captions.animation})"
        else:
            notes.append("Captions are on, but no speech was detected" +
                         (" (transcription unavailable)" if a.get("transcription_status") == "unavailable" else "") +
                         " — add caption text to storyboard scenes to show on-screen text.")
    if plan.logo.enabled and inp.logo_path and inp.logo_path.exists():
        lw = _even(W * plan.logo.scale)
        m = int(W * 0.045)
        pos = {"top_left": (f"{m}", f"{int(H * 0.06)}"), "top_right": (f"W-w-{m}", f"{int(H * 0.06)}"),
               "bottom_left": (f"{m}", f"H-h-{int(H * 0.06)}"), "bottom_right": (f"W-w-{m}", f"H-h-{int(H * 0.06)}"),
               "center_top": ("(W-w)/2", f"{int(H * 0.06)}")}[plan.logo.position]
        args += ["-loop", "1", "-framerate", str(FPS), "-i", str(inp.logo_path)]
        li = n_inputs
        n_inputs += 1
        fc.append(f"[{li}:v]scale={lw}:-2,format=rgba,colorchannelmixer=aa={plan.logo.opacity:.2f}[lg]")
        fc.append(f"[{vcur}][lg]overlay=x={pos[0]}:y={pos[1]}:shortest=1[vlogo]")
        vcur = "vlogo"
    elif plan.logo.enabled:
        notes.append("Logo is enabled but the logo file is missing — skipped.")
    if plan.progress_bar:
        bh = max(6, int(H * 0.006))
        args += ["-f", "lavfi", "-i", f"color=c=0x{plan.accent_color.lstrip('#')}:s={W}x{bh}:r={FPS}"]
        pi = n_inputs
        n_inputs += 1
        fc.append(f"[{vcur}][{pi}:v]overlay=x='-w+w*t/{body_d:.3f}':y={H - bh}:shortest=1[vbar]")
        vcur = "vbar"
    fc.append(f"[{vcur}]format=yuv420p[vout]")
    body = wd / "body.mkv"
    run_ffmpeg(args + ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", f"[{aacc}]", "-t", f"{body_d:.3f}",
                       "-c:v", "libx264", "-preset", s.ffmpeg_preset, "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", str(body)],
               duration=body_d, should_cancel=cancel, on_progress=lambda p: prog(0.54 + 0.2 * p, "Adding transitions, captions and overlays"))

    # ---------- 3. cards + voiceover ----------
    X = 0.4  # card crossfade
    intro = outro = None
    if plan.intro.enabled and plan.intro.title.strip():
        check()
        prog(0.75, "Rendering intro motion graphics")
        intro = wd / "intro.mp4"
        kicker = "STEP 01" if plan.intro.style == "step" else ("NEW REEL" if not plan.intro.subtitle else "")
        engines["intro"] = motion.render_card(plan.intro, intro, W, H, plan.accent_color, wd, logo=inp.logo_path if plan.logo.enabled else None,
                                              kicker=kicker, should_cancel=cancel)
    elif plan.intro.enabled:
        notes.append("Intro skipped: it needs a title.")
    if plan.outro.enabled and plan.outro.title.strip():
        check()
        prog(0.79, "Rendering outro motion graphics")
        outro = wd / "outro.mp4"
        engines["outro"] = motion.render_card(plan.outro, outro, W, H, plan.accent_color, wd, logo=inp.logo_path if plan.logo.enabled else None,
                                              kicker="", should_cancel=cancel)
    vo = None
    if plan.voiceover.enabled and plan.voiceover.text.strip():
        check()
        prog(0.82, "Generating voiceover")
        vo = wd / "voiceover.wav"
        engines["voiceover"] = tts.synthesize(plan.voiceover.text, plan.voiceover.voice, vo)
        if engines["voiceover"] != "edge-tts":
            notes.append("Voiceover used the offline espeak-ng voice because Edge TTS was unreachable.")

    intro_d = plan.intro.duration if intro else 0.0
    outro_d = plan.outro.duration if outro else 0.0
    body_off = intro_d - X if intro else 0.0
    T = body_off + body_d + (outro_d - X if outro else 0.0)

    # ---------- 4. final mix ----------
    check()
    prog(0.84, "Mixing music, sound effects and voice")
    args = ["-i", str(body)]
    fc = []
    idx = 1
    if intro or outro:
        vc = "[0:v]settb=AVTB,fps=30,format=yuv420p[bv]"
        fc.append(vc)
        cur = "bv"
        if intro:
            args += ["-i", str(intro)]
            fc.append(f"[{idx}:v]settb=AVTB,fps=30,format=yuv420p,setsar=1[iv]")
            fc.append(f"[iv][{cur}]xfade=transition=fade:duration={X}:offset={intro_d - X:.3f}[v_i]")
            cur = "v_i"
            idx += 1
        if outro:
            args += ["-i", str(outro)]
            fc.append(f"[{idx}:v]settb=AVTB,fps=30,format=yuv420p,setsar=1[ov]")
            fc.append(f"[{cur}][ov]xfade=transition=fade:duration={X}:offset={body_off + body_d - X:.3f}[v_o]")
            cur = "v_o"
            idx += 1
        fc.append(f"[{cur}]format=yuv420p[vfinal]")
        vmap, vcodec = "[vfinal]", ["-c:v", "libx264", "-preset", s.ffmpeg_preset, "-crf", "19", "-pix_fmt", "yuv420p"]
    else:
        vmap, vcodec = "0:v", ["-c:v", "copy"]

    duck = ""
    if vo is not None and plan.voiceover.duck_original:
        vo_len = probe(vo)["duration"]
        bs, be = plan.voiceover.start - body_off, plan.voiceover.start - body_off + vo_len
        duck = f",volume='if(between(t,{bs:.2f},{be:.2f}),0.3,1)':eval=frame"
    fc.append(f"[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo{duck},adelay={int(body_off * 1000)}:all=1,apad,atrim=0:{T:.3f}[voice0]")
    speech_parts = ["voice0"]
    if vo is not None:
        args += ["-i", str(vo)]
        fc.append(f"[{idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={plan.voiceover.volume:.2f},"
                  f"adelay={int(plan.voiceover.start * 1000)}:all=1,apad,atrim=0:{T:.3f}[vo]")
        speech_parts.append("vo")
        idx += 1
    if len(speech_parts) > 1:
        fc.append("[voice0][vo]amix=inputs=2:normalize=0:duration=first[speech]")
    else:
        fc.append("[voice0]anull[speech]")
    mix_inputs = []

    music_src = None
    if plan.music.enabled:
        if plan.music.track == "custom" and inp.music_path and inp.music_path.exists():
            music_src = inp.music_path
        else:
            music_src = audio_synth.cached_music(s.work_dir / "_cache", plan.music.track if plan.music.track != "custom" else "cinematic")
            if plan.music.track == "custom":
                notes.append("Custom music file missing — used the cinematic track instead.")
        engines["music"] = "uploaded track" if music_src == inp.music_path else f"generated {plan.music.track} score"
    if music_src is not None:
        args += ["-stream_loop", "-1", "-i", str(music_src)]
        gain = 10 ** (MUSIC_GAIN_DB.get(plan.music.track, 0) / 20) * plan.music.volume * 1.6
        fc.append(f"[{idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=0:{T:.3f},asetpts=PTS-STARTPTS,"
                  f"volume={gain:.3f},afade=t=in:d=0.8,afade=t=out:st={max(0, T - 1.8):.3f}:d=1.8[mus]")
        idx += 1
        if plan.music.ducking and (a.get("has_speech") or vo is not None):
            fc.append("[speech]asplit=2[speech][key]")
            fc.append("[mus][key]sidechaincompress=threshold=0.015:ratio=7:attack=25:release=450:makeup=1[musd]")
            mix_inputs.append("musd")
        else:
            mix_inputs.append("mus")
    mix_inputs.insert(0, "speech")

    placements: list[tuple[float, str]] = []
    for c in tl.clips:
        t = body_off + c.out_start
        if c.sfx:
            placements.append((t, c.sfx))
        elif plan.sfx.enabled and c.transition_in != "none":
            placements.append((t, plan.sfx.transition_sound))
    if plan.sfx.enabled:
        if intro:
            placements.append((intro_d - X / 2, plan.sfx.transition_sound))
        if outro:
            placements.append((body_off + body_d - X / 2, plan.sfx.transition_sound))
        if not any(c.transition_in != "none" for c in tl.clips[1:]) and len(tl.clips) > 1:
            # no transitions: accent the first few scene changes so "sound effects" is audible
            seg_starts = [body_off + c.out_start for c in tl.clips if c.first_of_segment][1:6]
            placements += [(t, plan.sfx.transition_sound) for t in seg_starts]
    placements = sorted(placements)[:40]
    if placements:
        kinds = sorted({k for _, k in placements})
        for k in kinds:
            args += ["-i", str(audio_synth.cached_sfx(s.work_dir / "_cache", k))]
            uses = [t for t, kk in placements if kk == k]
            fc.append(f"[{idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={plan.sfx.volume * 0.9:.2f},asplit={len(uses)}" +
                      "".join(f"[sx{k}{j}]" for j in range(len(uses))))
            for j, t in enumerate(uses):
                start = max(0.0, t - SFX_LEAD.get(k, 0))
                fc.append(f"[sx{k}{j}]adelay={int(start * 1000)}:all=1[sfx{k}{j}]")
                mix_inputs.append(f"sfx{k}{j}")
            idx += 1
        engines["sfx"] = f"{len(placements)} sound effects ({', '.join(kinds)})"
    mix = "".join(f"[{m}]" for m in mix_inputs)
    post = "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000" if plan.normalize_audio else "alimiter=limit=0.95"
    fc.append(f"{mix}amix=inputs={len(mix_inputs)}:normalize=0:duration=first,{post},atrim=0:{T:.3f}[aout]")

    final = wd / "final.mp4"
    run_ffmpeg(args + ["-filter_complex", ";".join(fc), "-map", vmap, "-map", "[aout]", *vcodec, "-c:a", "aac", "-b:a", "192k",
                       "-t", f"{T:.3f}", "-movflags", "+faststart", str(final)],
               duration=T, should_cancel=cancel, on_progress=lambda p: prog(0.85 + 0.13 * p, "Mixing audio and encoding final MP4"))
    info = probe(final)
    poster = wd / "final_poster.jpg"
    try:
        run_ffmpeg(["-ss", f"{min(T / 3, body_off + 1.0):.2f}", "-i", str(final), "-frames:v", "1", "-vf", "scale=480:-2", str(poster)])
    except Exception:
        poster = None
    prog(0.995, "Finalising")
    return RenderResult(path=final, duration=info["duration"], width=info.get("width", W), height=info.get("height", H),
                        notes=notes, engines=engines, poster=poster)
