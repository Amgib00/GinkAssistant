"""Settings > Personalization: how Gink writes. Each choice becomes one short instruction for the AI;
"default" adds nothing. The web app mirrors these in webapp/bridge.js (personalityNote)."""

STYLES = {
    "default": "",
    "professional": "Write in a polished, professional tone.",
    "friendly": "Write in a warm, friendly, conversational tone.",
    "concise": "Be brief and to the point: short answers, no filler.",
    "candid": "Be direct and candid: say plainly what you think, including disagreement.",
    "playful": "Be playful and lighthearted where it fits, without getting in the way of the answer.",
}
LEVELS = {"less", "default", "more"}
NOTES = {
    "warmth": {"less": "Keep a neutral, matter-of-fact warmth.", "more": "Be especially warm, encouraging and kind."},
    "enthusiasm": {"less": "Keep enthusiasm low-key; avoid exclamation marks.", "more": "Be upbeat and enthusiastic."},
    "emoji": {"less": "Don't use emoji.", "more": "Use a few fitting emoji."},
    "headers": {"less": "Prefer flowing paragraphs; avoid headers and bullet lists unless asked.",
                "more": "Use headers and lists to structure longer answers."},
}
KEYS = {"style": "style_base", "warmth": "style_warmth", "enthusiasm": "style_enthusiasm",
        "emoji": "style_emoji", "headers": "style_headers"}


# Settings > Personalization > Units and formats (0.1.167): "auto" adds nothing. The same words as webapp/bridge.js
# FORMAT_NOTES (a test keeps them equal).
FORMATS = {
    "units": {"metric": "Use metric units (kilometres, metres, kilograms, litres) unless asked otherwise.",
              "imperial": "Use imperial units (miles, feet, pounds, gallons) unless asked otherwise."},
    "temp_unit": {"c": "Give temperatures in degrees Celsius.", "f": "Give temperatures in degrees Fahrenheit."},
    "time_format": {"24": "Write times in 24-hour form, like 18:30.", "12": "Write times in 12-hour form, like 6:30 PM."},
}


def note(p: dict) -> str:
    parts = [STYLES.get(p.get(KEYS["style"], "default"), "")]
    for name, levels in NOTES.items():
        parts.append(levels.get(p.get(KEYS[name], "default"), ""))
    for key, choices in FORMATS.items():
        parts.append(choices.get(str(p.get(key) or "auto"), ""))
    text = " ".join(x for x in parts if x)
    return (("\n\nHow to write (the user's personalization): " + text) if text else "") + about_note(p)


def about_note(p: dict) -> str:
    """Settings > Personalization > About you, and Settings > Location > Saved places (0.1.167)."""
    bits = []
    about = " ".join(str(p.get("about_me") or "").split())[:2000]
    if about:
        bits.append("What the person told Gink about themselves (use it when it helps; don't repeat it back): " + about)
    places = [f"{label}: {' '.join(str(p.get(key) or '').split())[:200]}"
              for label, key in (("Home", "home_place"), ("Work or school", "work_place")) if str(p.get(key) or "").strip()]
    if places:
        bits.append('Their saved places (for directions, travel times, "at home" or "near work"): ' + "; ".join(places) + ".")
    return ("\n\n" + "\n".join(bits)) if bits else ""
