"""Deterministic natural-language → operations parser.

Used when no LLM provider is configured (or the provider fails). It covers the common editing
requests (captions, colours, zooms, trims, length, transitions, music, sfx, logo, intro/outro,
voiceover, presets, grades, pacing, brand styles). Output is the same validated operation list
an LLM would produce, so the rest of the pipeline is identical.
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from . import ops as O

COLORS = {
    "yellow": "#FFE14D", "gold": "#FFC531", "red": "#FF3B3B", "white": "#FFFFFF", "black": "#000000",
    "green": "#3DFF8A", "lime": "#B6FF3D", "blue": "#3D8BFF", "cyan": "#3DE7FF", "pink": "#FF4FA3",
    "magenta": "#FF2D6F", "purple": "#9B5CFF", "violet": "#9B5CFF", "orange": "#FF8A3D", "neon": "#3DFFE7",
}
WORDNUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
           "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty-five": 45, "fifty": 50, "sixty": 60, "ninety": 90}
FONTS = {"montserrat": "Montserrat", "inter": "Inter", "bebas": "Bebas Neue", "league spartan": "League Spartan",
         "roboto": "Roboto", "open sans": "Open Sans", "lato": "Lato", "serif": "DejaVu Serif"}


def _num(s: str) -> float | None:
    s = s.strip().lower()
    if s in WORDNUM:
        return float(WORDNUM[s])
    try:
        return float(s)
    except ValueError:
        return None


def _time(s: str) -> float | None:
    """Parse '1:05', '65', '65s', '1m5s', '1.5 min'."""
    s = s.strip().lower()
    m = re.fullmatch(r"(\d+):(\d{1,2}(?:\.\d+)?)", s)
    if m:
        return int(m.group(1)) * 60 + float(m.group(2))
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(m|min|mins|minutes?)", s)
    if m:
        return float(m.group(1)) * 60
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(s|sec|secs|seconds?)?", s)
    if m:
        return float(m.group(1))
    return _num(s)


NUM = r"(\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|fifty|sixty|ninety)"
TIME = r"(\d+:\d{1,2}(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:s|sec|secs|seconds?|m|min|mins|minutes?)?)"


def parse_instruction(text: str, *, has_logo: bool, brand_names: list[str], project_name: str = "",
                      first_sentence: str = "", current_length: float = 60.0) -> tuple[list[tuple[str, BaseModel]], list[str]]:
    """Returns (operations, notes-for-user about things not understood)."""
    t = " " + text.lower().replace("’", "'") + " "
    ops: list[tuple[str, BaseModel]] = []
    unknown: list[str] = []

    def add(name: str, model: BaseModel):
        ops.append((name, model))

    def has(*words: str) -> bool:
        return any(re.search(r"\b(?:" + w + r")\b", t) for w in words)

    neg_caption = re.search(r"\b(no|remove|without|disable|turn off|hide)\b[^.]{0,20}\b(captions?|subtitles?|text)\b", t)

    # ---------- whole-reel "make it viral / professional" bundles ----------
    full_reel = has("viral", "professional", "engaging", "instagram reel", "reels?", "tiktok", "shorts", "make (this|it) (a|into)")
    wants_all = full_reel and not has("only", "just")

    # ---------- output preset ----------
    if has("landscape", "16:9", "horizontal", "youtube video"):
        add("set_output", O.SetOutput(preset="youtube_landscape"))
    elif has("square", "1:1"):
        add("set_output", O.SetOutput(preset="square"))
    elif has("tiktok"):
        add("set_output", O.SetOutput(preset="tiktok"))
    elif has("shorts", "youtube short"):
        add("set_output", O.SetOutput(preset="youtube_shorts"))
    elif has("reel", "reels", "instagram", "vertical", "9:16"):
        add("set_output", O.SetOutput(preset="instagram_reel"))
    if has("blur(red)? (the )?background", "blurred background", "don't crop", "do not crop", "no crop", "without cropping"):
        add("set_output", O.SetOutput(fit_mode="blur_pad"))
    elif has("letterbox", "black bars", "fit the (whole )?frame"):
        add("set_output", O.SetOutput(fit_mode="fit"))
    elif has("crop to fill", "fill the screen", "full screen"):
        add("set_output", O.SetOutput(fit_mode="crop"))

    # ---------- trimming ----------
    for m in re.finditer(r"(?:remove|cut|trim|delete|skip|drop)\s+(?:off\s+)?(?:the\s+)?first\s+" + NUM + r"\s*(?:s|sec|secs|seconds?)?", t):
        v = _num(m.group(1))
        if v:
            add("set_trim", O.SetTrim(remove_first_seconds=v))
    for m in re.finditer(r"(?:remove|cut|trim|delete|drop)\s+(?:off\s+)?(?:the\s+)?last\s+" + NUM + r"\s*(?:s|sec|secs|seconds?)?", t):
        v = _num(m.group(1))
        if v:
            add("set_trim", O.SetTrim(remove_last_seconds=v))
    m = re.search(r"start (?:at|from)\s+" + TIME, t)
    if m and (v := _time(m.group(1))) is not None:
        add("set_trim", O.SetTrim(start=v))
    m = re.search(r"end (?:at|by)\s+" + TIME, t)
    if m and (v := _time(m.group(1))) is not None:
        add("set_trim", O.SetTrim(end=v))
    for m in re.finditer(r"(?:remove|cut|delete|drop|skip)\s+(?:the\s+part\s+)?(?:from\s+)?" + TIME + r"\s*(?:to|-|–|until|till)\s*" + TIME, t):
        a, b = _time(m.group(1)), _time(m.group(2))
        if a is not None and b is not None and b > a:
            add("remove_range", O.RemoveRange(start=a, end=b))
    if has("restore (all )?(the )?cuts", "undo (the )?cuts", "put back"):
        add("clear_cuts", O.ClearCuts())

    # ---------- length ----------
    m = re.search(r"(?:make it|make the video|make this|keep it|cut it (?:down )?to|trim it to|limit (?:it )?to|under|max(?:imum)?|exactly|only|just|around|about)\s+(?:a\s+)?" + NUM + r"[\s-]*(s|sec|secs|seconds?|m|min|mins|minutes?)\b", t)
    if not m:
        m = re.search(NUM + r"[\s-]*(s|sec|second|seconds|min|minute|minutes)\s+(?:long\s+)?(?:reel|video|version|clip|cut)", t)
    if m:
        v = _num(m.group(1))
        if v:
            if m.group(2).startswith("m"):
                v *= 60
            add("set_target_duration", O.SetTargetDuration(seconds=max(3, min(600, v))))
    elif has("shorter", "more concise"):
        add("set_target_duration", O.SetTargetDuration(seconds=max(5.0, round(current_length * 0.7))))
    if has("full length", "no time limit", "remove (the )?(time|length) limit", "longer"):
        add("set_target_duration", O.SetTargetDuration(seconds=None))

    # ---------- pacing / silence ----------
    if has("remove (unnecessary |awkward |long |the )?(pauses?|silences?|dead air|gaps)", "cut (the )?(pauses?|silences?|dead air)",
           "jump ?cuts?", "tighten", "improve pacing", "better pacing", "fast[- ]paced", "faster pacing", "snappier") or wants_all:
        add("set_silence_removal", O.SetSilenceRemoval(enabled=True, min_silence=0.4 if has("fast", "snappier", "aggressive") else 0.55))
    if has("keep (the )?(pauses|silences)", "don't remove (the )?pauses", "no jump ?cuts"):
        add("set_silence_removal", O.SetSilenceRemoval(enabled=False))
    m = re.search(r"(?:speed (?:it )?up|play)\s+(?:to\s+|at\s+)?(\d(?:\.\d+)?)\s*x", t) or re.search(r"(\d(?:\.\d+)?)\s*x\s+speed", t)
    if m:
        add("set_speed", O.SetSpeed(speed=max(0.5, min(2.0, float(m.group(1))))))
    elif has("speed (it )?up", "faster playback"):
        add("set_speed", O.SetSpeed(speed=1.15))
    elif has("slow (it )?down", "slow motion", "slower"):
        add("set_speed", O.SetSpeed(speed=0.85))

    # ---------- captions ----------
    cap_ctx = has("captions?", "subtitles?", "text", "words?", "font")
    if neg_caption:
        add("set_captions", O.SetCaptions(enabled=False))
    else:
        cap = {}
        if has("captions?", "subtitles?"):
            cap["enabled"] = True
        if cap_ctx and has("bigger", "larger", "bolder", "huge", "increase"):
            cap["size_scale"] = 1.35 if has("much", "huge", "way") else 1.2
        if cap_ctx and has("smaller", "tiny", "decrease", "reduce"):
            cap["size_scale"] = 0.8
        if cap_ctx:
            for name, hexv in COLORS.items():
                if re.search(r"\b" + name + r"\b", t):
                    if re.search(r"(highlight|active|current|keyword)[^.]{0,25}\b" + name + r"\b|\b" + name + r"\b[^.]{0,15}highlight", t):
                        cap["highlight_color"] = hexv
                    elif re.search(r"\b" + name + r"\b[^.]{0,12}(outline|stroke|border)|(outline|stroke|border)[^.]{0,15}\b" + name, t):
                        cap["outline_color"] = hexv
                    else:
                        cap["primary_color"] = hexv
                    break
            for k, v in FONTS.items():
                if k in t:
                    cap["font"] = v
            if has("top"):
                cap["position"] = "top"
            elif has("middle", "center", "centre"):
                cap["position"] = "middle"
            elif has("bottom", "lower"):
                cap["position"] = "bottom"
            if has("karaoke", "highlight (each|the current|current) word", "highlighted words?"):
                cap["animation"] = "karaoke"
            elif has("word by word", "one word at a time", "single words?"):
                cap["animation"] = "word"
                cap["max_words"] = 1
            elif has("pop", "bounce", "punchy", "animated"):
                cap["animation"] = "pop"
            elif has("fade"):
                cap["animation"] = "fade"
            elif has("static", "no animation", "plain"):
                cap["animation"] = "none"
            if has("lowercase", "lower case", "sentence case", "not (all )?caps"):
                cap["uppercase"] = False
            elif has("uppercase", "upper case", "all caps", "capital"):
                cap["uppercase"] = True
            if has("background box", "with a box", "boxed", "box behind"):
                cap["background_box"] = True
            if has("no box", "remove (the )?box"):
                cap["background_box"] = False
            m = re.search(NUM + r"\s+words?\s+(?:per|at a|each)", t)
            if m and (v := _num(m.group(1))):
                cap["max_words"] = int(max(1, min(10, v)))
        if has("attractive", "eye[- ]catching", "stylish", "better captions", "fancier", "more engaging captions") and cap_ctx:
            cap.update({"animation": "pop", "highlight_color": cap.get("highlight_color", "#FFE14D"), "uppercase": True,
                        "size_scale": cap.get("size_scale", 1.15), "outline_width": 6, "font": cap.get("font", "Montserrat")})
        if wants_all and "enabled" not in cap:
            cap.update({"enabled": True, "animation": cap.get("animation", "pop")})
        if cap:
            add("set_captions", O.SetCaptions(**cap))

    # ---------- effects ----------
    if has("no zoom", "remove (the |all )?(zoom|effects)", "without zoom", "no effects"):
        add("set_segments_bulk", O.SetSegmentsBulk(selector="all", effect="none"))
    elif has("zoom[- ]?ins?", "zoom effects?", "zooms", "push[- ]?ins?", "punch[- ]?ins?", "ken burns", "motion effects?", "camera movement", "dynamic") or wants_all:
        if has("zoom[- ]?out"):
            cyc = ["zoom_out"]
        elif has("punch"):
            cyc = ["punch_in", "none"]
        elif has("ken burns", "pan"):
            cyc = ["pan_left", "zoom_in", "pan_right"]
        elif has("every", "all", "each"):
            cyc = ["zoom_in", "punch_in"]
        else:
            cyc = ["zoom_in", "punch_in", "zoom_out", "none"]
        add("set_segments_bulk", O.SetSegmentsBulk(selector="all", effects_cycle=cyc))
    elif has("zoom[- ]?out"):
        add("set_segments_bulk", O.SetSegmentsBulk(selector="alternate", effect="zoom_out"))
    if has("shake", "camera shake"):
        add("set_segments_bulk", O.SetSegmentsBulk(selector="highlights", effect="shake"))

    # ---------- transitions ----------
    m = re.search(r"remove (?:the )?transition (?:at|before|on|of) (?:scene |segment |clip )?#?(\d+)", t)
    if m:
        add("set_segment", O.SetSegment(index=int(m.group(1)) - 1, transition_in="none"))
    elif has("no transitions?", "remove (all |the |that |those )?transitions?", "hard cuts?", "without transitions?"):
        add("set_segments_bulk", O.SetSegmentsBulk(selector="all", transition_in="none"))
    elif has("transitions?") or wants_all:
        kind = None
        for word, tr in (("whip", "whip"), ("swipe", "slide"), ("slide", "slide"), ("light leak", "light_leak"), ("flash", "light_leak"),
                         ("zoom transition", "zoom"), ("wipe", "wipe"), ("circle", "circle"), ("blur", "blur"),
                         ("dissolve", "dissolve"), ("crossfade", "dissolve"), ("cross fade", "dissolve"), ("fade", "fade")):
            if word in t:
                kind = tr
                break
        dur = 0.8 if has("smooth(er)?", "slow(er)? transitions?", "gentle") else (0.3 if has("quick", "snappy", "fast transitions?") else None)
        if kind:
            add("set_segments_bulk", O.SetSegmentsBulk(selector="all", transition_in=kind, transition_duration=dur or 0.5))
        elif has("smooth(er)?"):
            add("set_segments_bulk", O.SetSegmentsBulk(selector="all", transition_in="dissolve", transition_duration=dur or 0.8))
        elif has("cinematic"):
            add("set_segments_bulk", O.SetSegmentsBulk(selector="all", transitions_cycle=["dissolve", "light_leak", "zoom", "fade"], transition_duration=dur or 0.6))
        else:
            add("set_segments_bulk", O.SetSegmentsBulk(selector="all", transitions_cycle=["whip", "zoom", "slide", "dissolve"], transition_duration=dur or 0.4))

    # ---------- music ----------
    if has("no (background )?music", "remove (the )?(background )?music", "without music", "mute (the )?music"):
        add("set_music", O.SetMusic(enabled=False))
    else:
        track = None
        for w, tr in (("cinematic", "cinematic"), ("epic", "cinematic"), ("dramatic", "cinematic"), ("lofi", "lofi"), ("lo-fi", "lofi"),
                      ("chill", "lofi"), ("ambient", "ambient"), ("calm", "ambient"), ("upbeat", "upbeat"), ("happy", "upbeat"),
                      ("energetic", "energetic"), ("hype", "energetic"), ("edm", "energetic"), ("trap", "energetic")):
            if re.search(r"\b" + re.escape(w) + r"\b[^.]{0,30}\b(music|track|song|beat|soundtrack)", t):
                track = tr
                break
        if track or has("(background )?music", "soundtrack", "a beat") or wants_all:
            mus = O.SetMusic(enabled=True, track=track)
            if has("music (louder|up)", "louder music", "increase (the )?music"):
                mus.volume_scale = 1.6
            if has("music (quieter|softer|down|lower)", "quieter music", "softer music", "lower (the )?music", "reduce (the )?music"):
                mus.volume_scale = 0.6
            if wants_all and not track:
                mus.track = "upbeat" if has("viral", "engaging", "energetic") else "cinematic"
            add("set_music", mus)

    # ---------- sound effects ----------
    if has("no sound effects", "remove (the )?(sound effects|sfx|whoosh)", "without sound effects"):
        add("set_sfx", O.SetSfx(enabled=False))
    elif has("sound effects?", "sfx", "whoosh", "swoosh", "transition sounds?") or wants_all:
        snd = "swoosh" if has("swoosh") else ("pop" if has("pop sounds?") else ("click" if has("click") else ("impact" if has("impact", "boom") else "whoosh")))
        add("set_sfx", O.SetSfx(enabled=True, sound=snd))

    # ---------- logo ----------
    if has("remove (the |my )?logo", "no logo", "without (the |my )?logo"):
        add("set_logo", O.SetLogo(enabled=False))
    elif has("logo", "watermark"):
        pos = None
        for w, p in (("top left", "top_left"), ("top right", "top_right"), ("bottom left", "bottom_left"), ("bottom right", "bottom_right"), ("top center", "center_top"), ("top centre", "center_top")):
            if w in t:
                pos = p
        if has_logo:
            add("set_logo", O.SetLogo(enabled=True, position=pos))
        else:
            unknown.append("I couldn't add your logo because none is uploaded yet — add one in Media Library (type: Logo) or in a Brand Style.")

    # ---------- intro / outro ----------
    if has("remove (the )?intro", "no intro", "without (an |the )?intro"):
        add("set_intro", O.SetCard(enabled=False))
    elif has("intro", "opening title", "title card", "hook title"):
        m = re.search(r"intro[^\"'“]*[\"'“]([^\"'”]{2,80})[\"'”]", text)
        title = m.group(1) if m else (first_sentence[:60] or project_name[:60] or "Watch this")
        style = "kinetic" if has("kinetic", "energetic intro") else ("minimal" if has("minimal", "clean intro") else ("step" if has("step") else "glow"))
        add("set_intro", O.SetCard(enabled=True, title=title, style=style))
    if has("remove (the )?outro", "no outro", "without (an |the )?outro", "no (cta|call to action)"):
        add("set_outro", O.SetCard(enabled=False))
    elif has("outro", "end card", "end screen", "call to action", "cta", "follow for more") or wants_all:
        m = re.search(r"(?:outro|end card|cta|call to action)[^\"'“]*[\"'“]([^\"'”]{2,80})[\"'”]", text)
        add("set_outro", O.SetCard(enabled=True, title=m.group(1) if m else None))

    # ---------- voiceover ----------
    m = re.search(r"(?:voice ?over|narration|narrate|say)[^\"'“]{0,40}[\"'“]([^\"”]{3,1500})[\"'”]", text, flags=re.I)
    if has("remove (the )?(voice ?over|narration)", "no (voice ?over|narration)"):
        add("set_voiceover", O.SetVoiceover(enabled=False))
    elif m:
        voice = "male_us" if has("male voice", "man'?s voice", "deep voice") else "female_us"
        if has("british", "uk accent"):
            voice = voice.replace("_us", "_uk")
        if has("indian"):
            voice = voice.replace("_us", "_in")
        add("set_voiceover", O.SetVoiceover(enabled=True, text=m.group(1).strip(), voice=voice))
    elif has("voice ?over", "narration"):
        unknown.append("For a voiceover, put the script in quotes, e.g. add a voiceover saying \"Here's how I edit reels in 60 seconds\".")

    # ---------- colour grade ----------
    if has("black and white", "b&w", "monochrome", "grayscale", "greyscale"):
        add("set_color_grade", O.SetColorGrade(grade="bw"))
    elif has("vintage", "retro", "film look"):
        add("set_color_grade", O.SetColorGrade(grade="vintage"))
    elif has("warm(er)?", "golden"):
        add("set_color_grade", O.SetColorGrade(grade="warm"))
    elif has("cool(er)? (tone|look|colou?rs?)", "cold look", "blue tone"):
        add("set_color_grade", O.SetColorGrade(grade="cool"))
    elif has("moody", "dark look"):
        add("set_color_grade", O.SetColorGrade(grade="moody"))
    elif has("vibrant", "saturated", "pop(ping)? colou?rs?", "colorful", "colourful"):
        add("set_color_grade", O.SetColorGrade(grade="vibrant"))
    elif has("cinematic (look|colou?r|grade|feel)", "color grade", "colour grade", "film grade") or (has("cinematic") and wants_all):
        add("set_color_grade", O.SetColorGrade(grade="cinematic"))
    elif has("no (colou?r )?grad(e|ing)", "original colou?rs?", "natural colou?rs?"):
        add("set_color_grade", O.SetColorGrade(grade="none"))
    elif wants_all:
        add("set_color_grade", O.SetColorGrade(grade="vibrant"))

    # ---------- misc ----------
    if has("progress bar"):
        add("set_progress_bar", O.SetProgressBar(enabled=not has("no progress bar", "remove (the )?progress bar")))
    if has("brand style", "my style", "brand kit", "saved style", "house style") or any(n.lower() in t for n in brand_names if len(n) > 2):
        name = next((n for n in brand_names if n.lower() in t), None)
        add("apply_brand_style", O.ApplyBrandStyle(name=name))
    if has("more engaging", "more exciting", "more dynamic", "spice it up", "make it pop") and not wants_all:
        add("set_segments_bulk", O.SetSegmentsBulk(selector="all", effects_cycle=["punch_in", "zoom_in", "none"],
                                                   transitions_cycle=["whip", "zoom", "none"], transition_duration=0.35))
        add("set_captions", O.SetCaptions(enabled=True, animation="pop", size_scale=1.1))
        add("set_sfx", O.SetSfx(enabled=True))
        add("set_silence_removal", O.SetSilenceRemoval(enabled=True, min_silence=0.4))
    return ops, unknown
