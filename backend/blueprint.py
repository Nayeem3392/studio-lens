"""Deterministic editing blueprint + style library + rule-based assistant.

No LLM, no invented measurements: every card is triggered by a measured
value from analysis.py, and the assistant is labelled rule-based.
"""
from __future__ import annotations

from typing import Any

STYLE_LIBRARY = [
    {"name": "Teal & Orange", "vibe": "Hollywood blockbuster", "best_for": "Action, trailers",
     "steps": ["CapCut: Filters, search 'Teal Orange', strength ~70%.",
               "DaVinci Resolve: Color wheels, shadows toward cyan, highlights toward orange."],
     "swatches": ["#0e7c86", "#f59e0b", "#111827"]},
    {"name": "Warm Golden Hour", "vibe": "Sunset, cozy, travel", "best_for": "Vlogs, lifestyle",
     "steps": ["CapCut: Adjust, Temperature +25, Tint +10, Saturation +10."],
     "swatches": ["#fbbf24", "#f97316", "#7c2d12"]},
    {"name": "Cool Cinematic Blue", "vibe": "Moody, dramatic", "best_for": "Thriller, sci-fi",
     "steps": ["CapCut: Temperature -20, Contrast +15, filter 'Cinematic Blue'."],
     "swatches": ["#1d4ed8", "#0f172a", "#93c5fd"]},
    {"name": "Sepia / Vintage", "vibe": "Old film, nostalgia", "best_for": "Documentary, artistic",
     "steps": ["CapCut: Filters, 'Sepia'. Add a film-grain overlay, Screen blend, ~30%."],
     "swatches": ["#b45309", "#fde68a", "#451a03"]},
    {"name": "Black & White", "vibe": "Bold and timeless", "best_for": "Portraits, fashion",
     "steps": ["Saturation 0, Contrast +40, Brightness -5."],
     "swatches": ["#000000", "#9ca3af", "#ffffff"]},
    {"name": "Pastel Dreamy", "vibe": "Soft and airy", "best_for": "Beauty, romance",
     "steps": ["Filter 'Pastel', Saturation +5, Contrast -10, Brightness +10."],
     "swatches": ["#fbcfe8", "#bfdbfe", "#fef3c7"]},
    {"name": "Vivid / Neon", "vibe": "Cyberpunk energy", "best_for": "Music, tech, gaming",
     "steps": ["Filter 'Neon', Saturation +20, add a glow effect at ~40%."],
     "swatches": ["#e879f9", "#22d3ee", "#312e81"]},
    {"name": "Natural", "vibe": "Clean and true to life", "best_for": "Tutorials, talking head",
     "steps": ["White-balance first, then Saturation +5 and Contrast +8 only."],
     "swatches": ["#86efac", "#f8fafc", "#334155"]},
]

RESOURCES = [
    {"group": "Music & sound", "name": "YouTube Audio Library", "url": "https://www.youtube.com/audiolibrary", "note": "Royalty-free music and effects."},
    {"group": "Music & sound", "name": "Pixabay Music", "url": "https://pixabay.com/music/", "note": "Free music, no attribution needed."},
    {"group": "Music & sound", "name": "Freesound", "url": "https://freesound.org/", "note": "Creative Commons sound effects."},
    {"group": "Colour", "name": "FreeLUTs", "url": "https://www.freeluts.com/", "note": "Free cinematic LUTs."},
    {"group": "Stock & overlays", "name": "Pexels Videos", "url": "https://www.pexels.com/videos/", "note": "Free HD stock footage."},
    {"group": "Stock & overlays", "name": "Mixkit", "url": "https://mixkit.co/free-stock-video/", "note": "Free video, music and templates."},
    {"group": "Fonts", "name": "Google Fonts", "url": "https://fonts.google.com/", "note": "1,500+ free fonts."},
    {"group": "AI voice", "name": "ElevenLabs", "url": "https://elevenlabs.io/", "note": "AI voiceovers, free tier."},
]


# analysis.color_style() returns short names for two looks; map them to the
# matching library entries so the blueprint steps match the measured style.
_STYLE_ALIASES = {"Warm": "Warm Golden Hour", "Cool": "Cool Cinematic Blue"}


def _library_entry(style: str) -> dict[str, Any]:
    """Style-library entry for a measured style name (Natural fallback)."""
    name = _STYLE_ALIASES.get(style, style)
    return next((s for s in STYLE_LIBRARY if s["name"] == name), STYLE_LIBRARY[-1])


def blueprint(result: dict[str, Any], audio: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Build editing-blueprint cards from measured analysis values.

    Every card is triggered by a measured value; nothing here invents a
    measurement. ``audio`` may be None (no readable audio track).
    """
    cards: list[dict[str, Any]] = []
    style = result.get("dominant_color_style", "Natural")
    lib = _library_entry(style)
    cards.append({"title": f"Colour grade: {style}", "why": "Most sampled frames voted for this look.",
                  "steps": lib["steps"], "swatches": lib["swatches"]})
    pace = result.get("pacing") or {}
    cards.append({"title": f"Pacing: {pace.get('label', 'Steady')}",
                  "why": f"{pace.get('cuts_per_minute', 0)} cuts/min, average shot {pace.get('avg_shot_seconds', 0)}s.",
                  "steps": ["Match it by cutting on action or on the beat.",
                            "Fast-cut feel: keep shots under 3 seconds. Cinematic feel: let shots breathe past 6 seconds."]})
    if result.get("avg_contrast", 50) > 70:
        cards.append({"title": "High contrast", "why": f"Measured contrast {result['avg_contrast']}.",
                      "steps": ["CapCut: Adjust, Contrast +30. Protect highlights so faces do not blow out."]})
    elif result.get("avg_contrast", 50) < 38:
        cards.append({"title": "Soft / low contrast", "why": f"Measured contrast {result['avg_contrast']}.",
                      "steps": ["CapCut: Adjust, Contrast -25, lift shadows slightly for a dreamy look."]})
    if result.get("motion_label") not in (None, "Mostly static"):
        cards.append({"title": f"Camera: {result['motion_label']}",
                      "why": f"Median frame-to-frame motion score {result.get('motion_score')}.",
                      "steps": ["Recreate with a gimbal or slow digital pan/zoom keyframes.",
                                "Stabilise shaky clips before adding movement."]})
    if result.get("text_overlay_heuristic"):
        cards.append({"title": "Likely text / captions on screen",
                      "why": "Edge-density heuristic fired in the top/bottom bands (not OCR).",
                      "steps": ["Add captions in CapCut: Text, Auto captions, then style the font.",
                                "Keep captions inside the safe area for Reels/Shorts."]})
    fit = (result.get("aspect") or {}).get("fit", [])
    if fit:
        cards.append({"title": f"Format fit: {', '.join(fit)}",
                      "why": f"Aspect ratio {result['aspect'].get('ratio')} at {result.get('width')}x{result.get('height')}.",
                      "steps": ["Export at the same ratio; avoid letterboxing on vertical platforms."]})
    if audio and audio.get("tempo_bpm"):
        bpm = audio["tempo_bpm"]
        mood = "fast / energetic" if bpm > 120 else "moderate" if bpm > 90 else "slow / calm"
        cards.append({"title": f"Music: {mood}, about {bpm} BPM",
                      "why": "Estimated with librosa beat tracking on the first 30 seconds.",
                      "steps": [f"Search royalty-free libraries for '{mood} music {bpm} BPM'.",
                                "Cut on the beat for the same energy."]})
    if audio and (audio.get("silence_percent") or 0) > 35:
        cards.append({"title": "Lots of silence", "why": f"{audio['silence_percent']}% of the audio is near-silent.",
                      "steps": ["Trim dead air or add music/room tone under quiet parts."]})
    return cards


_TOPICS = [
    (("sparkle", "particle", "glitter", "magic"), "Sparkles: CapCut, Effects, search 'sparkles', place over the clip, blend Screen."),
    (("overlay", "light leak", "bokeh", "grain"), "Overlays: download a free overlay from Pexels/Pixabay, track above your clip, blend Screen, lower opacity."),
    (("fade", "dissolve"), "Fade: tap the transition box between clips in CapCut and choose Fade or Dissolve."),
    (("zoom",), "Zoom transition: CapCut transition box, search 'Zoom'. Or keyframe Scale from 100% to 130%."),
    (("slide", "whip", "pan"), "Slide/whip: CapCut transitions, search 'Slide' or 'Whip Pan'."),
    (("glitch",), "Glitch: CapCut transitions/effects, search 'Glitch'. Keep it under half a second."),
    (("teal", "orange", "lut", "grade", "cinematic"), "Teal & orange: filter in CapCut, or DaVinci colour wheels (shadows cyan, highlights orange). Free LUTs at freeluts.com."),
    (("sepia", "vintage", "retro"), "Vintage: Sepia filter plus a film-grain overlay on Screen blend."),
    (("black and white", "monochrome", "b&w"), "Black & white: Saturation 0, Contrast +40."),
    (("contrast",), "Contrast: CapCut, Adjust, Contrast. +30 for punch, -25 for a soft look."),
    (("music", "bpm", "song"), "Music: YouTube Audio Library and Pixabay Music are free. Match the BPM, then cut on the beat."),
    (("voice", "narration", "voiceover"), "Voiceover: record close to the mic, or use an AI voice such as ElevenLabs (free tier)."),
    (("text", "caption", "subtitle", "font"), "Captions: CapCut, Text, Auto captions. Free fonts at Google Fonts. Keep text in the safe area."),
    (("speed", "slow motion", "slow-mo"), "Speed: CapCut, Speed, Curve. Film at 60fps or higher for smooth slow motion."),
    (("stabil", "shaky"), "Stabilise: CapCut Stabilize, or Warp Stabilizer in Premiere Pro."),
    (("green screen", "chroma"), "Green screen: CapCut, Chroma Key, pick the green, then clean the edges."),
    (("export", "render", "quality"), "Export: 1080x1920 for Reels/Shorts, 1920x1080 for YouTube, H.264, highest bitrate your platform allows."),
    (("intro", "outro", "hook"), "Hook: put the most interesting frame first, add a big caption in the first second, cut every 2-3 seconds early on."),
]


def answer(question: str, result: dict[str, Any] | None = None) -> str:
    """Rule-based editing help: keyword topics, honestly labelled.

    ``result`` is the caller's last analysis (its audio may be None); the
    measured tempo is quoted back for music questions when available.
    """
    q = question.lower()
    for keys, text in _TOPICS:
        if any(k in q for k in keys):
            extra = ""
            audio = (result or {}).get("audio") or {}
            if "music" in q and audio.get("tempo_bpm"):
                extra = f" Your analysed video is about {audio['tempo_bpm']} BPM."
            return text + extra
    return ("I am a rule-based assistant (no AI model), so I only know editing topics: "
            "transitions, colour grading, captions, music, speed, overlays, green screen and export. "
            "Try one of those words.")
