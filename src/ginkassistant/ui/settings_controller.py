"""
Behind the Settings window (ui/settings_page.py draws it): owns every value,
applies changes immediately, and runs actions (save city, export, delete
account, ...). Everything a switch says is something Gink actually does.
"""

import asyncio
import time
from datetime import datetime

from ..services import personality, data_export, languages, launch_at_login, prefs, server_config, system_notify, voice_bridge
from ..services.profile import WORK_OPTIONS
from ..services.voice_profiles import SPEECH_LANG_CODES, SPEECH_LANGS, VOICE_PROFILES
from ..services.api_client import ApiClient, ApiError
from ..services.paths import data_dir

LANG_NOTES = {
    "en": "English", "fr": "French", "wo": "Wolof", "kri": "Krio (Sierra Leone)", "ar": "Arabic",
    "pt": "Portuguese", "es": "Spanish",
}
METHOD_LABELS = {"wave": "Wave", "orange_money": "Orange Money", "free_money": "Free Money", "card": "Card",
                 "mtn_momo": "MTN MoMo", "moov_money": "Moov Money", "mpesa": "M-Pesa"}
PLAN_LABELS = {"pro_1m": "Pro \u00b7 1 month", "pro_3m": "Pro \u00b7 3 months", "pro_12m": "Pro \u00b7 12 months"}
STATUS_LABELS = {"success": "Paid", "pending": "Pending", "failed": "Not completed"}
BOOL_KEYS = {"read_aloud", "notify_reminders", "notify_system", "briefing_enabled", "briefing_speak", "use_memory",
             "web_search", "video_suggestions", "single_keys", "wake_enabled", "wake_followup", "wake_front",
             "wake_background", "briefing_projects", "use_location", "agent_confirm", "send_errors",
             "wake_short", "memory_suggest", "people_on", "memory_sensitive", "location_metadata",
             # 0.1.167
             "spellcheck", "notify_sound", "follow_answer", "code_wrap", "notify_answers", "notify_tasks", "quiet_on",
             "voice_sounds", "voice_captions", "read_links", "watch_videos", "maps", "artifacts", "run_code", "chat_memory",
             "briefing_weather", "briefing_plans", "briefing_news",
             # 0.1.172
             "research", "live_keep_watching"}
CHOICES = {"app_lock_after": {"1", "5", "15", "60", "launch"},
           "effort": {"low", "medium", "high", "extra", "max"}, "theme": {"system", "light", "dark"}, "chat_font": {"sans", "serif", "mono"},
           "motion": {"system", "reduced"}, "voice_speed": {"slow", "normal", "fast"},
           "reply_language": set(languages.BY_CODE), "send_key": {"enter", "mod"},
           "speech_lang": SPEECH_LANG_CODES,
           "style_base": set(personality.STYLES), "style_warmth": personality.LEVELS,
           "style_enthusiasm": personality.LEVELS, "style_emoji": personality.LEVELS, "style_headers": personality.LEVELS,
           # 0.1.167
           "text_size": {"small", "default", "large", "larger"}, "chat_width": {"default", "wide"}, "open_with": {"new", "last"},
           "auto_delete": {"never", "30", "90", "365"}, "units": {"auto", "metric", "imperial"}, "temp_unit": {"auto", "c", "f"},
           "time_format": {"auto", "24", "12"}, "briefing_days": {"every", "weekdays", "weekends"},
           # 0.1.173
           "data_saver": {"auto", "on", "off"}}
TIME_KEYS = {"quiet_from", "quiet_to"}                    # HH:MM
TEXT_PREFS = {"home_place": 200, "work_place": 200}       # Settings > Location > Saved places
# how the page looks and behaves (settings_page.js PAGE): sent with set_page_prefs()
PAGE_KEYS = ("text_size", "chat_width", "follow_answer", "code_wrap", "spellcheck", "run_code", "notify_sound",
             "quiet_on", "quiet_from", "quiet_to", "voice_sounds", "voice_captions", "live_keep_watching", "data_saver")


def _platform_text() -> str:
    """Settings > About > Device: "macOS 10.15 (Intel)", "Windows 11", "Android 14"... (0.1.167)."""
    import platform
    try:
        from ..services import platform_utils
        if platform_utils.is_android():
            return "Android"
    except Exception:
        pass
    system = platform.system()
    if system == "Darwin":
        ver = platform.mac_ver()[0]
        chip = "Apple silicon" if platform.machine() == "arm64" else "Intel"
        return f"macOS {ver} ({chip})" if ver else "macOS"
    if system == "Windows":
        return f"Windows {platform.release()}"
    if system == "Linux":
        return "Linux " + platform.release().split("-")[0]
    return system or "This device"


def _first_words(session: dict) -> str:
    for m in session.get("messages", []):
        if m.get("role") == "user" and m.get("content"):
            text = " ".join(str(m["content"]).split())
            return text[:50] + ("\u2026" if len(text) > 50 else "")
    return "Untitled chat"


def _active_text(s: dict) -> str:
    if s.get("current"):
        return "This device"
    ago = time.time() - float(s.get("last_seen") or 0)
    if ago < 600:
        return "Active now"
    if ago < 86400:
        return "Active today"
    days = int(ago // 86400)
    return "Last active yesterday" if days == 1 else f"Last active {days} days ago"


class SettingsController:
    def __init__(self, app, web_chat, brain, selected_voice, audio_engine, *, email, display_name,
                 models_fn, push_models, open_pro, on_log_out, refresh_sidebar, clear_all_chats,
                 brief_now, sync_fn, open_url):
        self.app, self.web, self.brain = app, web_chat, brain
        self.on_history_changed = None          # main_screen: refresh Recents after archive changes
        self.selected_voice, self.audio_engine = selected_voice, audio_engine
        self.email, self.display_name = email, display_name
        self.models_fn, self.push_models, self.open_pro = models_fn, push_models, open_pro
        self.on_log_out, self.refresh_sidebar, self.clear_all_chats = on_log_out, refresh_sidebar, clear_all_chats
        self.brief_now, self.sync_fn, self.open_url = brief_now, sync_fn, open_url
        self._server_info = None
        self.apply_all()

    # ------------------------------------------------------------ applying
    def p(self) -> dict:
        return prefs.load(self.app)

    def apply_all(self):
        """Make the saved settings take effect (at startup and after changes)."""
        p = self.p()
        voice_bridge.listen_language[0] = p.get("speech_lang") if p.get("speech_lang") in SPEECH_LANG_CODES else "auto"
        voice = p.get("voice")
        if voice in voice_bridge.VOICES:
            self.selected_voice["value"] = voice
            self.audio_engine.voice_key = voice
        voice_bridge.set_speed(p.get("voice_speed", "normal"))
        runner = self.app.task_runner
        from ..services.actions.codebase import MOBILE as _phone
        runner.disabled_tools = ({"web_search", "read_link"} if not p.get("web_search", True) else set()) | \
                                ({"find_video"} if not p.get("video_suggestions", True) else set()) | \
                                ({"project_overview", "search_code", "run_project_check"} if _phone else set())   # computers only
        runner.use_memory = bool(p.get("use_memory", True))
        runner.reply_language_note = self.reply_language_note
        self.brain.reply_language_note = self.reply_language_note
        profile = getattr(self.app, "profile", None)
        profile_note = (profile.as_prompt if profile else (lambda: ""))
        memory_note = (self.app.memory.as_prompt if p.get("use_memory", True) else (lambda: ""))
        self.brain.memory_provider = lambda: profile_note() + memory_note()
        self.brain.capabilities = lambda: {k: prefs.load(self.app).get(k, True) is not False   # Settings (0.1.167)
                                           for k in ("maps", "artifacts", "read_links", "chat_memory")}
        runner.profile_note = profile_note
        self.app.task_scheduler.notifications_enabled = lambda: bool(prefs.load(self.app).get("notify_reminders", True))
        if p.get("model"):
            self.brain.preferred_model = p["model"]

    def reply_language_note(self) -> str:
        p = prefs.load(self.app)               # language + Settings > Personalization (chat and agent)
        return languages.reply_note(p.get("reply_language", "auto")) + personality.note(p)

    async def apply_appearance(self):
        p = self.p()
        await self.web.set_appearance(p.get("theme", "system"), p.get("chat_font", "sans"), p.get("motion", "system"))

    # ------------------------------------------------------------ state for the page
    def _values(self) -> dict:
        p = self.p()
        v = {k: p.get(k) for k in ("theme", "chat_font", "motion", "voice_speed", "read_aloud", "reply_language",
                                   "notify_reminders", "notify_system", "briefing_enabled", "briefing_time", "briefing_speak",
                                   "use_memory", "web_search", "video_suggestions", "speech_lang", "send_key",
                                   "single_keys", "wake_enabled", "wake_followup", "wake_front", "wake_background",
                                   "briefing_projects", "send_errors", "wake_short", "memory_suggest",
                                   "app_lock", "app_lock_after", "people_on", "memory_sensitive", "location_metadata",
                                   "effort", "auto_delete", "open_with", "notify_answers", "notify_tasks", "read_links",
                                   "watch_videos", "maps", "artifacts", "chat_memory", "units", "temp_unit", "time_format",
                                   "home_place", "work_place", "briefing_days", "briefing_weather", "briefing_plans",
                                   "briefing_news", "research") + PAGE_KEYS}
        v.update(voice=self.selected_voice["value"], model=self.brain.preferred_model,
                 city=prefs.city(self.app), server_url=server_config.saved_url(self.app) or "",
                 launch_at_login=bool(launch_at_login.is_supported() and launch_at_login.is_enabled()))
        v["reply_language"] = languages.normalise(v.get("reply_language") or "auto")
        prof = self.app.profile.get() if getattr(self.app, "profile", None) else {}
        v.update(full_name=prof.get("full_name", ""), nickname=prof.get("nickname", ""),
                 work=prof.get("work", ""), instructions=prof.get("instructions", ""), about_me=p.get("about_me", ""))
        return v

    def _chat_count(self) -> int:
        """How many chats this device keeps (Settings > Storage), 0 before the chat history is ready."""
        try:
            return len(self.brain.history.get_meta()) if getattr(self.brain, "history", None) is not None else 0
        except Exception:
            return 0

    def _info(self) -> dict:
        sync = getattr(self.app, "_sync_service", None)
        if sync is None:
            sync_status = "Not running"
        elif sync.last_error:
            sync_status = sync.last_error
        elif sync.last_ok:
            mins = int((time.time() - sync.last_ok) // 60)
            sync_status = "Synced just now" if mins < 1 else f"Last synced {mins} min ago"
        else:
            sync_status = "Waiting to sync\u2026"
        from ..services.api_client import account_label
        info = {"name": self.display_name, "email": account_label(self.email), "voices": list(voice_bridge.VOICES),
                "models": self.models_fn(), "version": getattr(self.app, "version", None) or "0.1.0",
                "server": self.app.state.base_url, "default_server": server_config.platform_default(),
                "launch_supported": launch_at_login.is_supported(), "sync_status": sync_status,
                "plan": getattr(self, "_plan", "free"), "speech_langs": [list(x) for x in SPEECH_LANGS],
                "wake_status": self.wake_status_fn() if self.wake_status_fn else "Off",
                "wake_supported": self.wake_supported,
                "wake_android": self.wake_android,
                "photo": (self.app.profile.get().get("photo", "") if getattr(self.app, "profile", None) else ""),
                "work_options": WORK_OPTIONS,
                "language_label": languages.label(prefs.load(self.app).get("reply_language", "auto")),
                "build": getattr(self.app, "gink_build", ""),
                "location_text": self._location_text(),
                "notify_where": system_notify.where(), "notify_status": system_notify.status(),   # 0.1.162
                "lock_kind": getattr(self, "lock_kind", ""),             # "Face ID", "Touch ID", "Windows Hello"...
                "care": bool(getattr(self, "care", False)),              # a healthcare workspace: People is off
                "platform": _platform_text(), "data_dir": str(data_dir(self.app)),                  # About, Storage (0.1.167)
                "chat_count": self._chat_count()}
        if not getattr(self, "_langs_sent", False):
            info["languages"] = [[c, n, e, x] for c, n, e, x in languages.LANGUAGES]
            self._langs_sent = True
        if getattr(self, "_pro_until", 0):
            info["pro_until_text"] = datetime.fromtimestamp(self._pro_until).strftime("%d %B %Y")
        info.update(self._server_info or {})
        return info

    def _lists(self) -> dict:
        return {"memories": [{"uid": m["uid"], "text": m["text"], "created": m.get("created", 0)} for m in self.app.memory.list()]}

    async def push(self, extra_info: dict = None, extra_lists: dict = None):
        info = self._info()
        info.update(extra_info or {})
        lists = self._lists()
        lists.update(extra_lists or {})
        await self.web.set_settings_state({"values": self._values(), "info": info, "lists": lists})
        await self.push_page_prefs()

    def voice_config(self) -> dict:
        p = self.p()
        return {"intro_seen": bool(p.get("voice_intro_seen")), "voice": self.selected_voice["value"],
                "voices": [{"key": v["key"], "name": v["name"], "desc": v["desc"], "colors": v["colors"]}
                           for v in VOICE_PROFILES]}

    async def push_page_prefs(self):
        """Keyboard prefs + voice list for the chat page (used outside the Settings window too)."""
        p = self.p()
        await self.web.set_keyboard_prefs({"send_mod": p.get("send_key") == "mod",
                                           "single_keys": bool(p.get("single_keys", True))})
        set_page = getattr(self.web, "set_page_prefs", None)            # text size, chat width, quiet hours... (0.1.167)
        if set_page is not None:
            await set_page({k: p.get(k) for k in PAGE_KEYS})
        await self.web.set_voice_config(self.voice_config())

    async def refresh(self, panel: str = ""):
        """Called when the window opens or a section is shown: local values at
        once, then server-side details (plan, usage, payments, links)."""
        await self.push()
        token = getattr(self.app, "session_token", None)
        api = ApiClient(self.app.state.base_url)
        extra_info, extra_lists = {}, {}
        if self._server_info is None:
            self._server_info = {k: v for k, v in (await api.app_info()).items() if v}
            extra_info.update(self._server_info)
        if token and panel in ("general", "account", "billing", "usage", ""):
            try:
                u = await asyncio.wait_for(api.ai_usage(token), timeout=8)
                left = max(0, int(u["resets_at"] - time.time()))
                u["resets_text"] = f"in {left // 3600} h {left % 3600 // 60} min"
                extra_info["usage"] = u
                self._plan = u.get("plan", "free")
            except Exception:
                extra_info["usage_error"] = "Usage isn't available right now (offline, or the server is older)."
            try:
                st = await asyncio.wait_for(api.billing_status(token), timeout=8)
                self._plan, self._pro_until = st.get("plan", "free"), st.get("pro_until", 0)
            except Exception:
                pass
        if token and panel in ("usage", ""):                  # the last 30 days (0.1.167)
            try:
                extra_info["usage_days"] = (await asyncio.wait_for(ApiClient(self.app.state.base_url).usage_history(token, 30), timeout=8)).get("days", [])
            except Exception:
                extra_info["usage_days_error"] = "The last 30 days aren't available right now (offline, or the server is older)."
        if token and panel == "account":                      # when the account was made, and how you sign in
            try:
                extra_info["account"] = await asyncio.wait_for(api.account_info(token), timeout=8)
            except Exception:
                pass
        if panel == "help":                                   # Gink's status
            try:
                st = await asyncio.wait_for(api.status(), timeout=8)
                extra_info["status_text"] = (st.get("message") or "Everything is working.") if st else "Couldn't check right now."
            except Exception:
                extra_info["status_text"] = "Couldn't check right now (offline?)."
        if token and panel == "account":                      # two-step verification
            try:
                status = await asyncio.wait_for(api.twofa_status(token), timeout=8)
                extra_info["twofa"] = dict(status, **self._twofa)
            except Exception:
                extra_info["twofa"] = dict(self._twofa)
        if token and panel == "schedules":                    # Scheduled tasks (0.1.161), and scheduled agents
            try:
                got = await asyncio.wait_for(api.tasks(token), timeout=8)
                extra_info["tasks"], extra_info["tasks_limits"] = got.get("data", []), got.get("limits", {})
                if self.on_tasks:
                    await self.on_tasks(extra_info["tasks"])     # the chat's task cards too
            except Exception:
                extra_info["tasks_error"] = "Scheduled tasks aren't available right now (offline, or the server is older)."
            try:
                extra_info["schedules"] = (await asyncio.wait_for(api.schedules(token), timeout=8)).get("data", [])
            except Exception:
                extra_info["schedules"] = []
        elif not token and panel == "schedules":
            extra_info["tasks_error"] = "Sign in to Gink to schedule tasks."
        if token and panel == "workspace":                    # Workspace (organisations)
            try:
                extra_info["org"] = await asyncio.wait_for(api.org(token), timeout=8)
            except Exception:
                extra_info["org_error"] = "Workspaces aren't available right now (offline, or the server is older)."
        if token and panel == "memory":                       # teens: sensitive topics are never kept
            try:
                extra_info["teen"] = bool((await asyncio.wait_for(api.family(token), timeout=8)).get("teen"))
                self._teen = extra_info["teen"]
            except Exception:
                pass
        if token and panel == "family":                       # Parental controls
            try:
                extra_info["family"] = await asyncio.wait_for(api.family(token), timeout=8)
            except Exception:
                extra_info["family_error"] = "Parental controls aren't available right now (offline, or the server is older)."
        if token and panel == "connected":                    # Connected Apps
            try:
                found = await asyncio.wait_for(api.connected_list(token), timeout=8)
                extra_lists["connected"] = found.get("services", [])
                extra_info["connected_configured"] = found.get("configured", False)
            except Exception:
                extra_lists["connected"] = []
                extra_info["connected_error"] = "Connected apps aren't available right now."
        if token and panel == "account":                      # phone number
            try:
                extra_info["phone"] = dict(await asyncio.wait_for(api.phone(token), timeout=8),
                                           pending=getattr(self, "_phone_pending", ""))
            except Exception:
                pass
        if token and panel == "account":                      # passkeys (added on the web; listed and removed here too)
            try:
                extra_lists["passkeys"] = await asyncio.wait_for(api.passkeys(token), timeout=8)
            except Exception:
                extra_lists["passkeys"] = []
        if token and panel == "account":                      # security history
            try:
                extra_lists["security"] = await asyncio.wait_for(api.security_history(token), timeout=8)
            except Exception:
                extra_lists["security"] = []
        if panel == "storage":                                # Settings > Storage (this device only)
            from ..services import storage
            u = storage.usage(str(data_dir(self.app)))
            extra_info["storage"] = {"total": storage.human(u["total"]), "free": storage.human(u["free"]),
                                     "pct": round(100 * u["total"] / max(u["total"] + u["free"], 1), 1),
                                     "parts": {k: storage.human(v) for k, v in u["parts"].items()},
                                     "bytes": u["parts"], "counts": u["counts"]}
        if panel == "privacy":                                # archived chats (on this device, synced)
            meta = self.brain.history.get_meta()
            sessions = self.brain.history.get_all_sessions()
            extra_lists["archived"] = [{"id": sid, "title": m["title"] or _first_words(sessions.get(sid, {}))}
                                       for sid, m in meta.items() if m["archived"]]
        if panel == "personalization" and getattr(self.app, "prompts", None) is not None:
            extra_lists["prompts"] = self.app.prompts.all()
        if token and panel == "privacy":                      # shared links
            try:
                extra_lists["shared"] = await asyncio.wait_for(api.shared_links(token), timeout=8)
            except Exception:
                extra_lists["shared"] = []
        if token and panel == "privacy":                      # Lockdown mode
            try:
                extra_info["lockdown_on"] = await asyncio.wait_for(api.lockdown(token), timeout=8)
                try:
                    extra_info["training"] = await asyncio.wait_for(api.training(token), timeout=8)
                except Exception:
                    pass
            except Exception:
                pass
        if token and panel == "account":                      # your websites
            try:
                extra_lists["sites"] = await asyncio.wait_for(api.sites(token), timeout=8)
            except Exception:
                extra_lists["sites"] = []
        if token and panel == "account":                      # signed-in devices
            try:
                found = await asyncio.wait_for(api.sessions(token), timeout=8)
                extra_lists["sessions"] = [dict(s, when=_active_text(s)) for s in found]
            except Exception:
                extra_lists["sessions"] = []
                extra_info["sessions_error"] = "Your devices aren't available right now."
        if token and panel == "billing":
            try:
                pays = await asyncio.wait_for(api.billing_history(token), timeout=8)
                extra_lists["payments"] = [dict(p, method_label=METHOD_LABELS.get(p["method"], p["method"] or ""),
                                                plan_label=PLAN_LABELS.get(p["plan"], p["plan"]),
                                                status_label=STATUS_LABELS.get(p["status"], p["status"]),
                                                date=datetime.fromtimestamp(p["created"]).strftime("%d %b %Y"))
                                           for p in pays]
            except Exception:
                extra_lists["payments"] = []
                extra_info["payments_error"] = "Payment history isn't available right now."
        await self.push(extra_info, extra_lists)

    # ------------------------------------------------------------ changes
    async def on_setting(self, key: str, value):
        if key == "app_lock":                         # the device proves it works (and that it's you) first
            check = getattr(self, "lock_check", None)
            ok, message = await check(bool(value)) if check else (False, "Not available here.")
            if ok:
                prefs.save(self.app, app_lock=bool(value))
                await self.web.settings_toast(("Gink now locks with " + (getattr(self, "lock_kind", "") or "your device") + ".")
                                              if value else "Lock Gink is off.")
            else:
                await self.web.settings_toast(message or "Not changed.", "err")
            return await self.push()                   # the switch shows what's really saved
        if key in BOOL_KEYS:
            prefs.save(self.app, **{key: bool(value)})
            if key.startswith("wake_") and self.on_wake_change:      # "Hey Gink": start / stop right away
                await self.on_wake_change()
            if key == "people_on" and getattr(self, "on_people_change", None):   # People: on or off right away
                await self.on_people_change(bool(value))
            if key == "location_metadata":                # the next requests send (or stop sending) the hints
                refresh = getattr(self.brain, "refresh_place_headers", None)
                if refresh:
                    refresh()
                await self.web.settings_toast("Gink uses your general area (city/region) again." if value else
                                              "Location metadata is off: Gink only knows your clock\u2019s time difference from UTC.")
            if key == "memory_sensitive" and value:
                await self.web.settings_toast("Gink may now keep sensitive topics you mention, like health or religion. "
                                              "You can forget any memory in Settings > Memory.")
        elif key in CHOICES:
            if value not in CHOICES[key]:
                return
            prefs.save(self.app, **{key: value})
        elif key in TIME_KEYS:                        # quiet hours (0.1.167)
            import re as _re
            if not _re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", str(value or "")):
                return
            prefs.save(self.app, **{key: str(value)})
        elif key in TEXT_PREFS:                       # saved places
            prefs.save(self.app, **{key: " ".join(str(value or "").split())[:TEXT_PREFS[key]]})
        elif key == "voice" and value in voice_bridge.VOICES:
            prefs.save(self.app, voice=value)
        elif key == "model" and value:
            prefs.save(self.app, model=value)
            self.brain.preferred_model = value
            await self.push_models()
        elif key in ("full_name", "nickname", "work") and getattr(self.app, "profile", None) is not None:
            if key == "work" and value not in WORK_OPTIONS:
                return
            self.app.profile.update(**{key: str(value or "")})
            if self.on_profile_change:
                self.on_profile_change()
        elif key == "launch_at_login":
            ok = launch_at_login.enable() if value else launch_at_login.disable()
            if not ok:
                await self.web.settings_toast("Couldn't change that on this computer.", "err")
        else:
            return
        self.apply_all()
        if key in ("theme", "chat_font", "motion"):
            await self.apply_appearance()
        if key == "auto_delete" and value != "never":     # old chats go now, and every few hours after (main screen)
            removed = self.on_auto_delete() if self.on_auto_delete else 0
            await self.web.settings_toast(f"Chats untouched for {value} days are deleted on all your devices"
                                          + (f" — {removed} just now." if removed else ". Pinned chats stay."))
        await self.push()

    async def on_action(self, name: str, value=None):
        try:
            handler = getattr(self, "_a_" + (name or ""), None)
            if handler is None:                       # never fail silently: a button that does nothing is a bug
                print(f"[gink] Settings action without a handler: {name!r}", flush=True)
                return await self.web.settings_toast("That isn\u2019t available here yet.", "err")
            await handler(value)
        except ApiError as exc:
            await self.web.settings_toast(str(exc), "err")
        except Exception as exc:
            await self.web.settings_toast(f"Something went wrong ({exc.__class__.__name__}).", "err")

    on_profile_change = None           # main screen: refresh avatar + greeting
    on_tasks = None                    # main screen: the chat's task cards get the new list (0.1.161)
    on_open_chat = None                # main screen: open a chat (a scheduled task's)
    on_task_ran = None                 # main screen: sync a few times so a "Run now" result shows soon
    on_wake_change = None              # main screen: start / stop listening for "Hey Gink"
    on_auto_delete = None              # main screen: delete chats older than Settings > Privacy says (0.1.167) -> count
    on_sync_again = None               # main screen: download everything from the account again
    wake_status_fn = None
    wake_supported = True
    wake_android = False               # Android: on-device wording + "Keep listening in the background"

    async def _a_set_photo(self, data_url):
        import base64
        import re as _re
        m = _re.match(r"data:image/(png|jpe?g|webp);base64,(.+)", str(data_url or ""), _re.S)
        if not m:
            return await self.web.settings_toast("Use a PNG, JPEG or WebP photo.", "err")
        try:
            self.app.profile.set_photo(base64.b64decode(m.group(2)))
        except ValueError as exc:
            return await self.web.settings_toast(str(exc), "err")
        if self.on_profile_change:
            self.on_profile_change()
        await self.push()
        await self.web.settings_toast("Profile photo updated.")

    async def _a_remove_photo(self, _):
        self.app.profile.set_photo(None)
        if self.on_profile_change:
            self.on_profile_change()
        await self.push()

    def _location_text(self) -> str:
        p = prefs.load(self.app)
        if not p.get("use_location", True):
            return "Off \u2014 Gink won\u2019t use your location"
        city = (p.get("city") or p.get("briefing_city") or "").strip()
        if city:
            return f"{city} \u00b7 set by you"
        live = getattr(getattr(self.app, "task_runner", None), "live", None)
        place = getattr(live, "_ip_place", None) if live else None
        if place:
            label = ", ".join(x for x in (place.get("name"), place.get("country")) if x)
            return f"{label} \u00b7 estimated from your IP address"
        return "Not set \u2014 add your city, or use your approximate location"

    async def _a_detect_location(self, _):
        live = getattr(getattr(self.app, "task_runner", None), "live", None)
        place = await live.approximate_place(fresh=True) if live else None
        if not place or place.get("name") in (None, "", "your area"):
            await self.web.settings_toast("Couldn\u2019t estimate your location right now. Type your city instead.")
            return
        prefs.save(self.app, city=place["name"], use_location=True)
        await self.push()
        await self.web.settings_toast(f"Location set to {place['name']}" + (f", {place['country']}" if place.get("country") else "") + ".")

    async def _a_save_instructions(self, text):
        self.app.profile.update(instructions=str(text or "")[:2000])
        for cb in list(prefs.on_change):                # on all your devices
            cb({"instructions": str(text or "")[:2000]})
        await self.push()
        await self.web.settings_toast("Instructions saved \u2014 Gink will follow them in every chat.")

    async def _a_test_notify(self, _):
        """Settings > Notifications > "Test notification": one now, even with Gink in front."""
        system_notify.ask_permission()
        sent = system_notify.post("Notifications work", "This is how Gink's notifications look on this device.",
                                  "test", force=True)
        where = system_notify.where() or "this device"
        if sent:
            await self.web.settings_toast(f"Sent to {where} \u2713")
        else:
            await self.web.settings_toast(system_notify.status() or f"{where[0].upper() + where[1:]} didn\u2019t take it.", "err")

    async def _a_test_voice(self, _):
        await self.web.settings_toast("Testing the natural voice\u2026")
        reason = await voice_bridge.test_natural_voice(self.selected_voice["value"])
        if not reason:
            await self.web.settings_toast("The natural voice works \u2713")
        else:
            await self.web.settings_toast(f"Natural voice not working: {reason}", "err")

    async def _a_refresh(self, panel):
        await self.refresh(panel or "")

    async def _a_logout(self, _):
        token = getattr(self.app, "session_token", None)
        if token:                                   # end this device's session on the server too
            try:
                await asyncio.wait_for(ApiClient(self.app.state.base_url).logout(token), timeout=6)
            except Exception:
                pass
        self.on_log_out()

    @property
    def _twofa(self) -> dict:                 # setup in progress / codes to show once (not saved anywhere)
        if not hasattr(self, "_twofa_state"):
            self._twofa_state = {}
        return self._twofa_state

    async def _twofa_call(self, fn, *args):
        token = getattr(self.app, "session_token", None)
        if not token:
            return None
        try:
            return await fn(token, *args)
        except ApiError as exc:
            await self.web.settings_toast(str(exc))
            return None

    async def _a_twofa_setup(self, _):
        api = ApiClient(self.app.state.base_url)
        setup = await self._twofa_call(api.twofa_setup)
        if setup:
            self._twofa.clear(); self._twofa["setup"] = setup
            await self.refresh("account")

    async def _a_twofa_enable(self, code):
        api = ApiClient(self.app.state.base_url)
        done = await self._twofa_call(api.twofa_enable, str(code or "").strip())
        if done:
            self._twofa.clear(); self._twofa["codes"] = done.get("recovery_codes", [])
            await self.web.settings_toast("Two-step verification is on.")
            await self.refresh("account")

    async def _a_twofa_disable(self, code):
        api = ApiClient(self.app.state.base_url)
        if await self._twofa_call(api.twofa_disable, str(code or "").strip()):
            self._twofa.clear()
            await self.web.settings_toast("Two-step verification is off.")
            await self.refresh("account")

    async def _a_twofa_cancel(self, _):
        self._twofa.clear()
        await self.refresh("account")

    async def _a_twofa_done(self, _):
        self._twofa.clear()                    # the codes are never shown again
        await self.refresh("account")

    async def _a_free_storage(self, kind):
        """Two clicks within 6 seconds: deleting files can't be undone."""
        import time as _t
        pending = getattr(self, "_free_pending", {})
        if _t.time() - pending.get(kind, 0) > 6:
            self._free_pending = {kind: _t.time()}
            return await self.web.settings_toast("Click again to delete. This can't be undone.")
        self._free_pending = {}
        from ..services import storage
        try:
            freed = storage.free_up(str(data_dir(self.app)), str(kind))
        except (ValueError, OSError) as exc:
            return await self.web.settings_toast(f"Couldn't free that space ({exc}).")
        await self.web.settings_toast(f"Freed {storage.human(freed)}.")
        await self.refresh("storage")

    async def _a_unarchive_chat(self, sid):
        self.brain.history.set_archived(str(sid), False)
        await self.web.settings_toast("Back in Recents.")
        if self.on_history_changed:
            self.on_history_changed()
        await self.refresh("privacy")

    async def _a_archive_all(self, _):
        n = self.brain.history.archive_all()
        await self.web.settings_toast(f"Archived {n} chat{'s' if n != 1 else ''}.")
        if self.on_history_changed:
            self.on_history_changed()
        await self.refresh("privacy")

    async def _a_phone_send(self, phone):
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        try:
            await ApiClient(self.app.state.base_url).phone_send(token, str(phone or ""))
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))
        self._phone_pending = str(phone).strip()
        await self.web.settings_toast("Code sent by SMS.")
        await self.refresh("account")

    async def _a_phone_verify(self, code):
        token = getattr(self.app, "session_token", None)
        if not token or not getattr(self, "_phone_pending", ""):
            return
        try:
            await ApiClient(self.app.state.base_url).phone_verify(token, self._phone_pending, str(code or ""))
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))
        self._phone_pending = ""
        await self.web.settings_toast("Phone number added.")
        await self.refresh("account")

    async def _a_phone_remove(self, _):
        token = getattr(self.app, "session_token", None)
        if token:
            try:
                await ApiClient(self.app.state.base_url).phone_remove(token)
            except ApiError as exc:
                return await self.web.settings_toast(str(exc))
            await self.web.settings_toast("Phone number removed.")
            await self.refresh("account")

    # ---- Settings > Scheduled tasks (server: /dev/schedules) ----
    async def _sch(self, method: str, path: str, body=None, done: str = ""):
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        try:
            await ApiClient(self.app.state.base_url).org_call(token, method, path, body)
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))
        if done:
            await self.web.settings_toast(done)
        await self.refresh("schedules")

    async def _a_sch_add(self, raw):
        import json as _json
        try:
            v = _json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        except Exception:
            return
        if not str(v.get("input") or "").strip():
            return await self.web.settings_toast("Write the task first.")
        await self._sch("POST", "/dev/schedules", {"input": v["input"].strip(), "every": v.get("every") or "daily",
                                                   "at": v.get("at") or "08:00", "notify_email": bool(v.get("notify_email"))},
                        "Scheduled.")

    async def _a_sch_pause(self, sid):
        await self._sch("PATCH", f"/dev/schedules/{sid}", {"enabled": False}, "Paused.")

    async def _a_sch_resume(self, sid):
        await self._sch("PATCH", f"/dev/schedules/{sid}", {"enabled": True}, "Resumed.")

    async def _a_sch_delete(self, sid):
        await self._sch("DELETE", f"/dev/schedules/{sid}", None, "Deleted.")

    # ---- Settings > Scheduled tasks (0.1.161, server: /tasks): results come into each task's own chat ----
    async def _tsk(self, call, done: str = ""):
        token = getattr(self.app, "session_token", None)
        if not token:
            return await self.web.settings_toast("Sign in to Gink to schedule tasks.", "err")
        try:
            await call(ApiClient(self.app.state.base_url), token)
        except ApiError as exc:
            return await self.web.settings_toast(str(exc), "err")
        if done:
            await self.web.settings_toast(done)
        await self.refresh("schedules")

    async def _a_tsk_add(self, raw):
        import json as _json
        try:
            v = _json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        except Exception:
            return
        if not str(v.get("task") or "").strip():
            return await self.web.settings_toast("Write the task first.", "err")
        body = {k: v[k] for k in ("task", "every", "at", "day", "date", "notify_email") if k in v}
        await self._tsk(lambda api, token: api.task_create(token, body),
                        "Scheduled. Its results will be in its own chat.")
        sync = getattr(self.app, "_sync_service", None)
        if sync is not None:
            sync.changed()                                     # its chat comes with the next sync

    async def _a_tsk_pause(self, tid):
        await self._tsk(lambda api, token: api.task_update(token, str(tid), {"enabled": False}), "Paused.")

    async def _a_tsk_resume(self, tid):
        await self._tsk(lambda api, token: api.task_update(token, str(tid), {"enabled": True}), "Resumed.")

    async def _a_tsk_run(self, tid):
        await self._tsk(lambda api, token: api.task_run(token, str(tid)),
                        "Running now \u2014 the result will be in its chat in a minute.")
        if self.on_task_ran:
            self.on_task_ran()

    async def _a_tsk_delete(self, tid):
        await self._tsk(lambda api, token: api.task_delete(token, str(tid)), "Deleted. Its results stay in its chat.")

    async def _a_tsk_open(self, chat_id):
        if self.on_open_chat:
            await self.web.close_settings()
            await self.on_open_chat(str(chat_id or ""))

    # ---- Settings > Workspace (server: /org) ----
    async def _org(self, method: str, path: str, body: dict = None, done: str = ""):
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        try:
            await ApiClient(self.app.state.base_url).org_call(token, method, path, body)
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))
        if done:
            await self.web.settings_toast(done)
        await self.refresh("workspace")

    async def _a_org_create(self, name):
        await self._org("POST", "/org", {"name": str(name or "").strip()}, "Workspace created.")

    async def _a_org_invite(self, who):
        await self._org("POST", "/org/invite", {"email": str(who or "").strip()}, "Invitation sent.")

    async def _a_org_accept(self, _):
        await self._org("POST", "/org/respond", {"accept": True}, "You joined the workspace.")

    async def _a_org_decline(self, _):
        await self._org("POST", "/org/respond", {"accept": False}, "Declined.")

    async def _a_org_leave(self, _):
        await self._org("POST", "/org/leave", {}, "You left the workspace.")

    async def _a_org_remove(self, who):
        await self._org("POST", "/org/remove", {"email": str(who or "")}, "Removed.")

    async def _a_org_instructions(self, text):
        await self._org("PUT", "/org/settings", {"instructions": str(text or "")}, "Saved.")

    async def _a_org_set(self, raw):
        import json as _json
        try:
            v = _json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        except Exception:
            return
        await self._org("PUT", "/org/settings", {v.get("key"): v.get("value")}, "Saved.")

    async def _a_org_usage(self, _):
        """Settings > Workspace > Download usage: a CSV (no chats) saved where the admin chooses."""
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        try:
            data = await ApiClient(self.app.state.base_url).org_usage_csv(token, 30)
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))

        def write(path):
            with open(path, "wb") as f:
                f.write(data)
        path = await data_export.save_with_dialog(self.app, "gink-workspace-usage.csv", ["csv"], write)
        if path:
            await self.web.settings_toast(f"Saved to {path}")

    async def _a_people_open(self, _):
        """Settings > Privacy > People > Open (the page opens it itself; this is the fallback)."""
        await self.web.open_people()

    async def _a_people_delete(self, _):
        """Settings > Privacy > People > Delete: every face group, name and photo People kept on this device."""
        delete = getattr(self, "on_people_delete", None)
        if delete:
            await delete()
        await self.web.settings_toast("People data deleted from this device.")

    async def _a_org_safety(self, _):
        """Settings > Workspace > Download the safety report: counts only (never words), saved where the admin chooses."""
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        try:
            data = await ApiClient(self.app.state.base_url).org_safety_csv(token, 30)
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))

        def write(path):
            with open(path, "wb") as f:
                f.write(data)
        path = await data_export.save_with_dialog(self.app, "gink-workspace-safety.csv", ["csv"], write)
        if path:
            await self.web.settings_toast(f"Saved to {path}")

    async def _a_org_delete(self, name):
        await self._org("POST", "/org/delete", {"confirm": str(name or "").strip()}, "Workspace deleted.")

    # ---- Settings > Parental controls (server: /family) ----
    async def _family_call(self, what, done: str = ""):
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        try:
            await what(ApiClient(self.app.state.base_url), token)
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))
        if done:
            await self.web.settings_toast(done)
        await self.refresh("family")

    async def _a_family_birth_year(self, year):
        await self._family_call(lambda api, t: api.set_age(t, str(year or "").strip()), "Saved.")

    async def _a_family_invite(self, teen):
        await self._family_call(lambda api, t: api.family_invite(t, str(teen or "").strip()),
                                "Invitation sent. It applies once they accept.")

    async def _a_family_accept(self, _):
        await self._family_call(lambda api, t: api.family_respond(t, True), "Linked.")

    async def _a_family_decline(self, _):
        await self._family_call(lambda api, t: api.family_respond(t, False), "Declined.")

    async def _a_family_unlink(self, teen):
        await self._family_call(lambda api, t: api.family_unlink(t, str(teen or "")), "Unlinked.")

    async def _a_family_set(self, raw):
        import json as _json
        try:
            v = _json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        except Exception:
            return
        controls = {v.get("key"): v.get("value")}
        if str(v.get("key", "")).startswith("quiet") and v.get("tz"):
            controls["tz"] = v["tz"]                        # quiet hours in the parent's time zone
        await self._family_call(lambda api, t: api.family_controls(t, str(v.get("teen") or ""), controls), "Saved.")

    async def _a_passkey_remove(self, pid):
        token = getattr(self.app, "session_token", None)
        if token and pid:
            await ApiClient(self.app.state.base_url).remove_passkey(token, str(pid))
            await self.web.settings_toast("Passkey removed.")
            await self.refresh("account")

    async def _a_add_prompt(self, text):
        try:
            self.app.prompts.add(text)
        except ValueError as exc:
            return await self.web.settings_toast(str(exc), "error")
        await self.app.push_prompts()
        await self.app.sync_prompts(upload=True)
        await self.web.settings_toast("Added. Type / in a message to use it.")
        await self.refresh("personalization")

    async def _a_delete_prompt(self, pid):
        self.app.prompts.delete(str(pid or ""))
        await self.app.push_prompts()
        await self.app.sync_prompts(upload=True)
        await self.refresh("personalization")

    async def _a_delete_shared(self, sid):
        token = getattr(self.app, "session_token", None)
        if token and sid:
            await ApiClient(self.app.state.base_url).delete_shared(token, str(sid))
            await self.web.settings_toast("Link deleted: it no longer works.")
            await self.refresh("privacy")

    async def _training(self, genie: bool, delete: bool, done: str):
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        try:
            await ApiClient(self.app.state.base_url).set_training(token, genie, delete)
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))
        await self.web.settings_toast(done)
        await self.refresh("privacy")

    async def _a_training_on(self, _):
        await self._training(True, False, "Thank you \u2014 your Gink Genie sessions will help train Gink.")

    async def _a_training_off(self, _):
        await self._training(False, False, "Stopped sharing.")

    async def _a_training_delete(self, _):
        await self._training(False, True, "Stopped, and deleted what you shared.")

    async def _a_lockdown_on(self, _):
        await self._set_lockdown(True)

    async def _a_lockdown_off(self, _):
        await self._set_lockdown(False)

    async def _set_lockdown(self, on: bool):
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        try:
            await ApiClient(self.app.state.base_url).lockdown(token, on)
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))
        await self.web.settings_toast("Lockdown mode is on." if on else "Lockdown mode is off.")
        await self.refresh("privacy")

    async def _a_connect_app(self, service):
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        try:
            url = await ApiClient(self.app.state.base_url).connected_begin(token, str(service))
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))
        from .login_screen import _open_in_browser
        if not _open_in_browser(self.app, url):
            return await self.web.settings_toast("Couldn't open your browser.")
        await self.web.settings_toast("Finish in your browser \u2014 Gink will notice when you're done.")
        api = ApiClient(self.app.state.base_url)
        for _ in range(40):                          # up to 2 minutes: show it as connected when it is
            await asyncio.sleep(3)
            try:
                found = await api.connected_list(token)
            except Exception:
                continue
            if any(s["id"] == service and s["connected"] for s in found.get("services", [])):
                await self.web.settings_toast("Connected.")
                return await self.refresh("connected")

    async def _a_disconnect_app(self, service):
        token = getattr(self.app, "session_token", None)
        if token:
            await ApiClient(self.app.state.base_url).connected_disconnect(token, str(service))
            await self.web.settings_toast("Disconnected. Gink can no longer use it.")
            await self.refresh("connected")

    async def _a_delete_site(self, site_id):
        token = getattr(self.app, "session_token", None)
        if token and site_id:
            await ApiClient(self.app.state.base_url).delete_site(token, str(site_id))
            await self.web.settings_toast("Website deleted.")
            await self.refresh("account")

    async def _a_revoke_session(self, sid):
        token = getattr(self.app, "session_token", None)
        if token and sid:
            await ApiClient(self.app.state.base_url).revoke_session(token, str(sid))
            await self.web.settings_toast("That device is signed out.")
            await self.refresh("account")

    async def _a_sign_out_others(self, _):
        token = getattr(self.app, "session_token", None)
        if token:
            await ApiClient(self.app.state.base_url).sign_out_others(token)
            await self.web.settings_toast("All your other devices are signed out.")
            await self.refresh("account")

    async def _a_open_url(self, url):
        if url:
            await self.open_url(url)

    async def _a_save_city(self, name):
        name = (name or "").strip()
        if not name:
            prefs.save(self.app, city="", briefing_city="")
            await self.web.settings_toast("Cleared \u2014 using an approximate location from your connection.")
            return await self.push()
        try:
            place = await self.app.task_runner.live.geocode(name)
        except Exception:
            place = None
        if not place:
            return await self.web.settings_toast(f"Couldn't find \u201c{name}\u201d. Check the spelling.", "err")
        label = place["name"] + (f", {place['country']}" if place.get("country") else "")
        prefs.save(self.app, city=label, briefing_city=label)
        await self.web.settings_toast(f"Saved: {label}")
        await self.push()

    async def _a_save_briefing_time(self, t):
        import re
        m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", t or "")
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            return await self.web.settings_toast("Use a 24-hour time like 07:30.", "err")
        prefs.save(self.app, briefing_time=f"{int(m.group(1)):02d}:{m.group(2)}")
        await self.web.settings_toast("Briefing time saved.")
        await self.push()

    async def _a_brief_now(self, _):
        await self.brief_now()

    async def _a_forget_memory(self, uid):
        self.app.memory.forget(uid or "")
        await self.push()

    async def _a_memory_import_copy(self, _):
        """The page couldn't copy the import prompt (some app web views have no clipboard): the system clipboard does."""
        from ..services import memory_rules
        from ..services.actions.computer import ComputerControl
        try:
            r = await asyncio.to_thread(ComputerControl().copy_to_clipboard, memory_rules.IMPORT_PROMPT)
        except Exception:
            r = {"ok": False}
        if r.get("ok"):
            await self.web.settings_toast("Prompt copied. Paste it into a chat with your other AI assistant.")
        else:
            await self.web.settings_toast("Select the prompt and copy it (Cmd/Ctrl+C).", "err")

    async def _a_memory_import(self, text):
        """Settings > Memory > "Import memory from other AI providers": what the other assistant listed, checked by the
        same rules as everywhere (memory_rules.import_lines), added to the memories on this device (they sync)."""
        from ..services import memory_rules
        p = self.p()
        sensitive = bool(p.get("memory_sensitive")) and not getattr(self, "_teen", False) and not getattr(self, "care", False)
        found = memory_rules.import_lines(str(text or "")[:200000], [m["text"] for m in self.app.memory.list()],
                                          sensitive=sensitive, limit=200)
        added = 0
        for fact in found["facts"]:
            try:
                self.app.memory.add(fact)
                added += 1
            except Exception:
                break                                            # memory full
        bits = [f"Added {added} memor{'ies' if added != 1 else 'y'}." if added else "Nothing new to add."]
        if found["skipped_sensitive"]:
            n = found["skipped_sensitive"]
            bits.append(f"Skipped {n} about sensitive topics (turn on \u201cInclude sensitive topics in memory\u201d to keep them).")
        if found["skipped"]:
            bits.append(f"Skipped {found['skipped']} Gink never keeps (like passwords or numbers).")
        await self.web.settings_toast(" ".join(bits), "ok" if added else "err")
        await self.push()

    # ---- 0.1.167 --------------------------------------------------------------------
    async def _a_memory_add(self, text):
        """Gink's memory > Add: what the person typed, kept like anything Gink remembers (it syncs)."""
        try:
            saved = self.app.memory.add(str(text or "")[:300])
        except ValueError as exc:
            return await self.web.settings_toast(str(exc), "err")
        await self.push()
        await self.web.settings_toast("Updated in memory." if saved.get("replaced") else "Added to memory.")

    async def _a_memory_edit(self, raw):
        """Gink's memory > Edit: the same memory, new words (its id stays, so every device gets the edit)."""
        import json as _json
        try:
            v = _json.loads(raw) if isinstance(raw, str) else dict(raw or {})
            self.app.memory.update(str(v.get("id") or ""), str(v.get("text") or ""))
        except ValueError as exc:
            await self.web.settings_toast(str(exc), "err")
        await self.push()

    async def _a_save_about_me(self, text):
        prefs.save(self.app, about_me=str(text or "")[:2000])
        self.apply_all()
        await self.push()
        await self.web.settings_toast("Saved — Gink will keep it in mind in every chat.")

    async def _a_receipt(self, reference):
        """Settings > Billing: one payment's receipt, saved where the person chooses."""
        token = getattr(self.app, "session_token", None)
        if not token or not reference:
            return
        data = await ApiClient(self.app.state.base_url).receipt(token, str(reference))

        def write(path):
            with open(path, "wb") as f:
                f.write(data)
        path = await data_export.save_with_dialog(self.app, f"gink-receipt-{str(reference)[:24]}.html", ["html"], write)
        if path:
            await self.web.settings_toast(f"Saved to {path}")

    async def _a_delete_all_shared(self, _):
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        api = ApiClient(self.app.state.base_url)
        links = await api.shared_links(token)
        for x in links:
            await api.delete_shared(token, str(x.get("id")))
        await self.web.settings_toast(f"Deleted {len(links)} link{'s' if len(links) != 1 else ''}: they no longer work.")
        await self.refresh("privacy")

    async def _a_disconnect_all(self, _):
        token = getattr(self.app, "session_token", None)
        if not token:
            return
        api = ApiClient(self.app.state.base_url)
        found = (await api.connected_list(token)).get("services", [])
        for s in found:
            if s.get("connected"):
                await api.connected_disconnect(token, str(s["id"]))
        await self.web.settings_toast("Disconnected. Gink can no longer use them.")
        await self.refresh("connected")

    async def _a_sync_again(self, _):
        if not self.on_sync_again:
            return
        ok = await self.on_sync_again()
        await self.web.settings_toast("Downloading everything from your account again…" if ok else "Couldn't sync right now.",
                                      "ok" if ok else "err")
        await self.push()

    async def _a_check_updates(self, _):
        from ..services import updates
        current = getattr(self.app, "version", None) or "0.1.0"
        latest = await ApiClient(self.app.state.base_url).latest_version()
        v = str(latest.get("version") or "").lstrip("v")
        if not v:
            return await self.web.settings_toast("Couldn't check right now. Try again in a minute.", "err")
        if updates.version_tuple(v) <= updates.version_tuple(current):
            return await self.web.settings_toast(f"You have the newest version ({current}).")
        name = updates.asset_name()
        url = ((latest.get("assets") or {}).get(name) if name else None) or latest.get("page") or \
            "https://amgib00.github.io/GinkAssistant/download.html"
        await self.web.settings_toast(f"Gink {v} is out — opening it.")
        await self.open_url(url)

    async def _a_reset_settings(self, _):
        """Settings > Advanced > Reset all settings: every setting to how it started (the ones that follow the account,
        everywhere). Chats, memories, prompts and the account stay; so do Lock Gink, People and this device's markers."""
        keep = {k: v for k, v in self.p().items() if k in ("app_lock", "app_lock_after", "people_on", "policy_seen",
                                                            "voice_intro_seen", "briefing_last_date", "city", "briefing_city")}
        fresh = dict(prefs.DEFAULTS, **keep)
        prefs.save(self.app, **fresh)
        self.apply_all()
        await self.apply_appearance()
        if self.on_wake_change:
            await self.on_wake_change()
        await self.push()
        await self.web.settings_toast("Settings are back to how they started.")

    async def _a_copy_text(self, text):
        from ..services.actions.computer import ComputerControl
        try:
            r = await asyncio.to_thread(ComputerControl().copy_to_clipboard, str(text or ""))
        except Exception:
            r = {"ok": False}
        await self.web.settings_toast("Copied." if r.get("ok") else "Couldn't copy here: select the text and copy it.",
                                      "ok" if r.get("ok") else "err")

    async def _a_org_rename(self, name):
        name = " ".join(str(name or "").split())
        if not name:
            return await self.web.settings_toast("Write the new name first.", "err")
        await self._org("PUT", "/org/settings", {"name": name}, "Renamed.")

    async def _a_org_admin(self, raw):
        import json as _json
        try:
            v = _json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        except Exception:
            return
        await self._org("POST", "/org/admin", {"email": str(v.get("email") or ""), "admin": bool(v.get("admin"))},
                        "They’re an admin now." if v.get("admin") else "They’re a member now.")

    async def _a_tsk_save(self, raw):
        """Settings > Scheduled tasks > Edit: the task's words, how often, when and the email choice."""
        import json as _json
        try:
            v = _json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        except Exception:
            return
        tid = str(v.pop("id", "") or "")
        body = {k: v[k] for k in ("task", "every", "at", "day", "date", "notify_email") if k in v}
        if not tid or not str(body.get("task") or "").strip():
            return await self.web.settings_toast("Write the task first.", "err")
        await self._tsk(lambda api, token: api.task_update(token, tid, body), "Saved.")

    async def _a_forget_all(self, _):
        n = self.app.memory.clear()
        await self.web.settings_toast(f"Forgot {n} thing{'s' if n != 1 else ''}.")
        await self.push()

    async def _a_sync_now(self, _):
        if not self.sync_fn:
            return
        ok = await self.sync_fn()
        await self.web.settings_toast("Synced." if ok else "Couldn't sync right now.", "ok" if ok else "err")
        await self.push()

    async def _a_save_server(self, url):
        server_config.save_url(self.app, url or "")
        self.app.state.base_url = server_config.resolve_base_url(self.app)
        ok, msg = await server_config.check_server(self.app.state.base_url)
        await self.web.settings_toast(f"{msg} ({self.app.state.base_url})", "ok" if ok else "err")
        self._server_info = None
        await self.push()

    async def _a_delete_chats(self, _):
        n = self.clear_all_chats()
        await self.web.settings_toast(f"Deleted {n} chat{'s' if n != 1 else ''}.")
        self.refresh_sidebar()

    async def _a_export_server(self, _):
        """Settings > Download everything on the server: a ZIP of the account's server data, saved where chosen."""
        token = getattr(self.app, "session_token", None)
        if not token:
            return await self.web.settings_toast("Sign in first.")
        await self.web.settings_toast("Preparing your data\u2026")
        try:
            data = await ApiClient(self.app.state.base_url).export_zip(token)
        except ApiError as exc:
            return await self.web.settings_toast(str(exc))

        def write(path):
            with open(path, "wb") as f:
                f.write(data)
        path = await data_export.save_with_dialog(self.app, f"gink-data-{time.strftime('%Y-%m-%d')}.zip", ["zip"], write)
        if path:
            await self.web.settings_toast(f"Saved to {path}")

    async def _a_export(self, _):
        data = data_export.build_export(self.email, self.brain.history, self.app.task_store, self.app.memory, self.p())
        path = await data_export.save_with_dialog(self.app, data_export.export_filename(), ["json"],
                                                  lambda p: data_export.write_export(p, data))
        if path:
            await self.web.settings_toast(f"Exported to {path}")

    async def _a_upgrade(self, _):                     # Settings > Plan > Upgrade
        self.open_pro()

    async def _a_delete_account(self, _):
        token = getattr(self.app, "session_token", None)
        if not token:
            return await self.web.settings_toast("Sign in again first, then delete your account.", "err")
        await ApiClient(self.app.state.base_url).delete_account(token)
        # remove this account's data from the device too
        self.clear_all_chats()
        self.app.memory.clear()
        for it in self.app.task_store.list(include_done=True, top_level_only=True):
            self.app.task_store.delete(it.id)
        await self.web.settings_toast("Your account was deleted.")
        await asyncio.sleep(1.2)
        self.on_log_out()
