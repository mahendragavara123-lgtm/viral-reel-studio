"""Built-in editing templates. Each is a starting instruction plus a validated set of operations."""
from . import ops as O

TEMPLATES = [
    {
        "id": "viral-talking-head",
        "name": "Viral Talking Head",
        "description": "Jump cuts on every pause, bold pop captions with yellow keywords, punch-in zooms, whooshes and an upbeat bed.",
        "tags": ["talking", "creator", "fast"],
        "accent": "#FFE14D",
        "instruction": "Make this a viral Instagram Reel: remove pauses, bold animated captions, punch-in zooms, whoosh sound effects and upbeat music.",
        "ops": [
            ("set_output", O.SetOutput(preset="instagram_reel", fit_mode="crop")),
            ("set_silence_removal", O.SetSilenceRemoval(enabled=True, min_silence=0.4)),
            ("set_captions", O.SetCaptions(enabled=True, font="Montserrat", animation="pop", highlight_color="#FFE14D", uppercase=True, max_words=3, size=82)),
            ("set_segments_bulk", O.SetSegmentsBulk(selector="all", effects_cycle=["punch_in", "zoom_in", "none"], transitions_cycle=["none", "whip"], transition_duration=0.3)),
            ("set_music", O.SetMusic(enabled=True, track="upbeat", volume=0.18)),
            ("set_sfx", O.SetSfx(enabled=True, sound="whoosh")),
            ("set_color_grade", O.SetColorGrade(grade="vibrant")),
            ("set_outro", O.SetCard(enabled=True, title="Follow for more", style="minimal")),
        ],
    },
    {
        "id": "cinematic-story",
        "name": "Cinematic Story",
        "description": "Slow dissolves and light leaks, gentle zooms, teal-orange grade, cinematic score and a glowing title intro.",
        "tags": ["story", "travel", "cinematic"],
        "accent": "#FF8A3D",
        "instruction": "Make it cinematic: smooth dissolve and light-leak transitions, slow zooms, cinematic colour grade, cinematic music and a title intro.",
        "ops": [
            ("set_segments_bulk", O.SetSegmentsBulk(selector="all", effects_cycle=["zoom_in", "pan_left", "zoom_out", "pan_right"], transitions_cycle=["dissolve", "light_leak", "fade"], transition_duration=0.9)),
            ("set_color_grade", O.SetColorGrade(grade="cinematic")),
            ("set_music", O.SetMusic(enabled=True, track="cinematic", volume=0.3)),
            ("set_captions", O.SetCaptions(enabled=True, font="Inter", animation="fade", uppercase=False, max_words=6, size=58, position="bottom")),
            ("set_intro", O.SetCard(enabled=True, style="glow", duration=3)),
            ("set_sfx", O.SetSfx(enabled=True, sound="riser", volume=0.35)),
        ],
    },
    {
        "id": "podcast-clip",
        "name": "Podcast Clip",
        "description": "Blurred-background vertical framing, karaoke captions, progress bar and tight pacing for long-form clips.",
        "tags": ["podcast", "interview"],
        "accent": "#3DE7FF",
        "instruction": "Turn this podcast into a vertical clip with blurred background, karaoke captions, a progress bar and tighter pacing.",
        "ops": [
            ("set_output", O.SetOutput(preset="instagram_reel", fit_mode="blur_pad")),
            ("set_captions", O.SetCaptions(enabled=True, animation="karaoke", highlight_color="#3DE7FF", max_words=4, position="middle", size=70)),
            ("set_silence_removal", O.SetSilenceRemoval(enabled=True, min_silence=0.6)),
            ("set_progress_bar", O.SetProgressBar(enabled=True)),
            ("set_accent_color", O.SetAccent(color="#3DE7FF")),
            ("set_music", O.SetMusic(enabled=True, track="lofi", volume=0.12)),
        ],
    },
    {
        "id": "product-showcase",
        "name": "Product Showcase",
        "description": "Energetic beat, punchy cuts with zoom transitions, vibrant grade, kinetic intro and call-to-action outro.",
        "tags": ["product", "ad", "promo"],
        "accent": "#9B5CFF",
        "instruction": "Make an energetic product showcase with zoom transitions, punch-in effects, vibrant colours, a kinetic intro and a call-to-action outro.",
        "ops": [
            ("set_segments_bulk", O.SetSegmentsBulk(selector="all", effects_cycle=["punch_in", "zoom_out", "shake", "zoom_in"], transitions_cycle=["zoom", "slide", "whip"], transition_duration=0.35)),
            ("set_color_grade", O.SetColorGrade(grade="vibrant")),
            ("set_music", O.SetMusic(enabled=True, track="energetic", volume=0.35)),
            ("set_sfx", O.SetSfx(enabled=True, sound="impact", volume=0.5)),
            ("set_intro", O.SetCard(enabled=True, style="kinetic", duration=2.2)),
            ("set_outro", O.SetCard(enabled=True, title="Shop now", subtitle="Link in bio", style="glow")),
            ("set_captions", O.SetCaptions(enabled=True, font="Bebas Neue", size=96, animation="pop")),
        ],
    },
    {
        "id": "minimal-clean",
        "name": "Minimal Clean",
        "description": "Natural colours, clean sentence-case captions, simple fades and soft ambient music.",
        "tags": ["minimal", "education"],
        "accent": "#FFFFFF",
        "instruction": "Keep it clean and minimal: simple fades, natural colours, clean lowercase captions and soft ambient music.",
        "ops": [
            ("set_segments_bulk", O.SetSegmentsBulk(selector="all", effect="none", transition_in="fade", transition_duration=0.5)),
            ("set_captions", O.SetCaptions(enabled=True, font="Inter", animation="fade", uppercase=False, max_words=6, size=56, background_box=True)),
            ("set_music", O.SetMusic(enabled=True, track="ambient", volume=0.15)),
            ("set_color_grade", O.SetColorGrade(grade="none")),
        ],
    },
    {
        "id": "tutorial-steps",
        "name": "Tutorial Steps",
        "description": "Step-style title card, word-by-word captions, progress bar, lo-fi bed and click sounds between steps.",
        "tags": ["tutorial", "how-to"],
        "accent": "#3DFF8A",
        "instruction": "Make a step-by-step tutorial reel with a step-style intro, word-by-word captions, a progress bar, click sounds and lo-fi music.",
        "ops": [
            ("set_intro", O.SetCard(enabled=True, style="step", duration=2.5)),
            ("set_captions", O.SetCaptions(enabled=True, animation="word", max_words=1, size=100, highlight_color="#3DFF8A")),
            ("set_progress_bar", O.SetProgressBar(enabled=True)),
            ("set_accent_color", O.SetAccent(color="#3DFF8A")),
            ("set_sfx", O.SetSfx(enabled=True, sound="click", volume=0.6)),
            ("set_segments_bulk", O.SetSegmentsBulk(selector="all", transition_in="slide", transition_duration=0.35, effects_cycle=["zoom_in", "none"])),
            ("set_music", O.SetMusic(enabled=True, track="lofi", volume=0.15)),
            ("set_silence_removal", O.SetSilenceRemoval(enabled=True, min_silence=0.5)),
        ],
    },
]

BY_ID = {t["id"]: t for t in TEMPLATES}


def public_templates() -> list[dict]:
    return [{k: v for k, v in t.items() if k != "ops"} | {"operations": [n for n, _ in t["ops"]]} for t in TEMPLATES]
