"""Small app preferences file (prefs.json in the config folder):
morning briefing on/off, time, city, read aloud; last briefing date."""

import json

from .paths import config_dir

DEFAULTS = {
    "effort": "medium",            # the model menu's Effort (low, medium, high, extra, max)
    "briefing_enabled": True,
    "briefing_time": "07:30",
    "briefing_city": "",            # kept for older saves; "city" is the one to use
    "city": "",
    "use_location": True,
    "style_base": "default", "style_warmth": "default", "style_enthusiasm": "default",   # Settings > Personalization
    "style_emoji": "default", "style_headers": "default",
    "agent_confirm": True,        # agent mode: ask before sending messages, calls, deleting...         # Settings -> Location: use the city / approximate location in answers
    "briefing_speak": True,
    "briefing_last_date": "",
    # Settings window
    "theme": "system",            # system | light | dark
    "chat_font": "sans",          # sans | serif | mono
    "motion": "system",           # system | reduced
    "voice_speed": "normal",      # slow | normal | fast
    "read_aloud": True,           # speak replies to typed messages
    "reply_language": "auto",     # auto | en | fr | wo | kri | ar | pt | es
    "notify_reminders": True,     # system notifications for due reminders/alarms
    "notify_system": True,        # this device: Gink's notifications in Notification Center etc. when it isn't in front
    "use_memory": True,           # use saved memories in answers
    "memory_suggest": True,       # Settings > Memory > "Generate memory from chats" (lasting facts, remembered by themselves)
    "memory_sensitive": False,    # ... "Include sensitive topics in memory" (health, religion...): off unless turned on
    "location_metadata": True,    # Settings > Privacy > "Location metadata": time zone + region hints (off: the clock only)
    "web_search": True,           # let Gink search the web
    "video_suggestions": True,    # add YouTube guides to how-to answers
    "speech_lang": "auto",        # Settings -> Voice -> Language (speech recognition); auto = any language
    "voice_intro_seen": False,    # "Meet Voice" shown once
    "send_key": "enter",          # Settings -> Keyboard: enter | mod (Cmd/Ctrl+Enter)
    "single_keys": True,          # "/" focus, Space mutes in voice
    "wake_enabled": False,        # "Hey Gink" -- off until the user turns it on (privacy)
    "wake_followup": True,        # keep listening a few seconds for a follow-up
    "wake_front": True,           # bring Gink to the front when woken
    "wake_background": False,     # Android: keep listening for "Hey Gink" in the background (services/android_fgs.py)
    "send_errors": True,
    "wake_short": True,           # Hey Gink: also wake on just "Gink"
    "policy_seen": "",            # the policies' date this device said OK to (the notice shows once per change)          # Settings > Privacy: tell the server when something breaks (services/error_reports.py)
    "briefing_projects": True,    # briefing: "pick up where you left off" (tasks, chats, recent files)
    # this device only (never synced): Lock Gink with Face ID / Touch ID / Windows Hello / the phone's own unlock,
    # and People (faces grouped on this device)
    "app_lock": False,
    "app_lock_after": "1",        # minutes away before it locks again: 1 | 5 | 15 | 60 | launch (only when Gink opens)
    "people_on": False,           # off until the person turns it on (faces are personal)
    # 0.1.167: the rest of Settings
    "text_size": "default",       # this device: small | default | large | larger
    "chat_width": "default",      # this device: default | wide
    "spellcheck": True,           # this device: underline misspellings in the message box
    "notify_sound": False,        # this device: a soft chime with notifications
    "open_with": "new",           # Gink opens with: new (a new chat) | last (the last chat)
    "follow_answer": True,        # keep the newest words in view while Gink writes
    "code_wrap": False,           # wrap long lines of code
    "notify_answers": True,       # tell me when a longer answer is ready and Gink isn't in front
    "notify_tasks": True,         # tell me when a scheduled task has a new result
    "quiet_on": False,            # quiet hours: no sounds or banners between quiet_from and quiet_to
    "quiet_from": "22:00",
    "quiet_to": "07:00",
    "voice_sounds": True,         # a tone when Gink listens, and when it heard you
    "voice_captions": True,       # the words on screen in a voice conversation
    "auto_delete": "never",       # delete chats untouched for: never | 30 | 90 | 365 (days); pinned ones stay
    "read_links": True,           # open the links in my messages
    "watch_videos": True,         # watch videos from links
    "research": True,             # research beyond the open web: papers, books, code history, open data (0.1.172)
    "live_keep_watching": False,  # Live: keep watching the shared screen and speak up when it changes (0.1.172)
    "data_saver": "auto",         # auto | on | off: smaller photos and fewer checks on a slow connection (0.1.173)
    "maps": True,                 # maps in answers about places
    "artifacts": True,            # artifacts beside the chat
    "run_code": True,             # Run for Python and JavaScript
    "chat_memory": True,          # keep a memory for each chat
    "about_me": "",               # Settings > Personalization > About you
    "units": "auto",              # auto | metric | imperial
    "temp_unit": "auto",          # auto | c | f
    "time_format": "auto",        # auto | 24 | 12
    "home_place": "",             # Settings > Location > Saved places
    "work_place": "",
    "briefing_days": "every",     # every | weekdays | weekends
    "briefing_weather": True,
    "briefing_plans": True,
    "briefing_news": True,
}


def _path(app):
    return config_dir(app) / "prefs.json"


def load(app) -> dict:
    data = dict(DEFAULTS)
    try:
        data.update(json.loads(_path(app).read_text(encoding="utf-8")))
    except Exception:
        pass
    return data


# Settings that follow the person to every device (signed in). Device-only ones stay here:
# Hey Gink on/off (this device's microphone), location access, and internal markers.
SYNCED = frozenset({
    "theme", "chat_font", "motion", "style_base", "style_warmth", "style_enthusiasm", "style_emoji", "style_headers",
    "reply_language", "voice_speed", "read_aloud", "speech_lang", "web_search", "use_memory", "memory_suggest", "video_suggestions",
    "notify_reminders", "agent_confirm", "send_key", "briefing_enabled", "briefing_time", "briefing_city",
    "briefing_speak", "wake_followup", "voice", "model", "genie_mode", "instructions", "effort",
    "memory_sensitive", "location_metadata",
    # 0.1.167
    "open_with", "follow_answer", "code_wrap", "notify_answers", "notify_tasks", "quiet_on", "quiet_from", "quiet_to",
    "voice_sounds", "voice_captions", "auto_delete", "read_links", "watch_videos", "maps", "artifacts", "run_code",
    "chat_memory", "about_me", "units", "temp_unit", "time_format", "home_place", "work_place", "briefing_days",
    "briefing_weather", "briefing_plans", "briefing_news", "briefing_projects",
    # 0.1.172: research beyond the open web; Live keeps watching the screen
    "research", "live_keep_watching",
    # 0.1.173: Data saver
    "data_saver",
})
on_change = []                     # callbacks(changed_synced_settings) -- the app uploads them


def synced(data: dict) -> dict:
    return {k: v for k, v in data.items() if k in SYNCED}


def save(app, _from_sync: bool = False, **changes) -> dict:
    data = load(app)
    data.update(changes)
    try:
        _path(app).write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass
    shared = synced(changes)
    if shared and not _from_sync:              # changes that came FROM the account aren't sent back
        for cb in list(on_change):
            try:
                cb(shared)
            except Exception:
                pass
    return data


def quiet_now(p: dict, now=None) -> bool:
    """Settings > General > Notifications > Quiet hours (0.1.167): from-to on this device's clock, across midnight too
    (22:00 to 07:00). The same rule as the page's ginkQuiet()."""
    import datetime as _dt
    if not p.get("quiet_on"):
        return False

    def minutes(t):
        try:
            h, m = str(t).split(":")[:2]
            return int(h) * 60 + int(m)
        except (TypeError, ValueError):
            return -1
    a, b = minutes(p.get("quiet_from", "22:00")), minutes(p.get("quiet_to", "07:00"))
    if a < 0 or b < 0 or a == b:
        return False
    now = now or _dt.datetime.now()
    n = now.hour * 60 + now.minute
    return a <= n < b if a < b else (n >= a or n < b)


def city(app) -> str:
    """Settings -> Location (falls back to the older briefing-only field)."""
    p = load(app)
    if not p.get("use_location", True):
        return ""
    return (p.get("city") or p.get("briefing_city") or "").strip()
