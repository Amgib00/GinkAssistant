"""
GinkAssistant main screen.

Per explicit request, this no longer renders the chat feed with native
Toga widgets alone -- it uses real HTML/CSS/JS (ui/web_chat_view.py, a
toga.WebView) for the message area, since that's what actually gets
rounded message bubbles, a real shadow on code blocks, proper markdown
rendering, and a working syntax-highlighted Copy button -- none of which
toga.Pack can do (no border-radius/box-shadow/border-color support at
all, confirmed earlier in this project). The header, sidebar, and input
bar stay native Toga widgets -- they're plain layout and text entry,
with no real benefit from being HTML, and native controls are simpler
and more predictable for that than bridging a web <input>'s events back
to Python.

Also still true from earlier feedback:
  - Song recognition is ambient (services/audio_engine.py's loop +
    services/song_recognition.py's shazamio-based recognizer), not a
    button -- the assistant notices a playing song and brings it up
    itself, offering to say more or help find where to listen (not
    "download", which would mean facilitating copyrighted-audio
    downloads).
  - "News" (typed or spoken) opens Live TV *and* speaks a headline
    summary together, as one combined action, through the same
    resolve_reply() routing every message goes through -- not separate
    buttons.

Multi-session chat (ui/history_sidebar.py / services/history.py), skill
routing (services/skills.py) checked before Groq, streaming replies
(services/groq_worker.py -- on_token is now an async callback, awaited
per token so it can safely drive the WebView), and voice in/out
(services/voice_bridge.py) are all unchanged in how they work, just in
how the result reaches the screen.

Media Studio moved out of the header and into the sidebar (right below
"+ New chat") per request -- it reads as a persistent nav item next to
session management now, not a one-off header button. A "Log out" button
is new too, using ui/login_screen.py's clear_saved_session() -- nothing
in the app could actually log out before this existed.

The voice model picker and Voice Assistant toggle moved out of the
header too, next to Send/Mic now -- and they auto-hide the moment you
start typing a text message (query_input.on_change), reappearing once
the field's empty again, so the input row stays simple while you're
actually typing.

The generic native toga.ActivityIndicator + "Thinking..." status text
are gone from the typed-chat path -- ui/web_chat_view.py now shows a
small branded spinning logo mark inside the reply itself the moment
start_assistant_message() runs, cleared automatically the moment real
content arrives (first token, or a finalized skill reply). status_label
stays, since set_voice_status() still uses it for the voice loop's own
"Listening..."/"Speaking..." text, a different concern.

The Voice Assistant toggle is icon-only now (a plain circle that
changes color on/off, VOICE_ACTIVE_COLOR when listening) instead of a
text-label button that swapped between "Voice Assistant"/"Stop Voice
Chat" -- closer to how Claude's own input bar shows voice-mode state as
an icon rather than a label, per request to move the input row toward
that look. A disclaimer line sits below the input row the same way too.
Honest limit: native Toga buttons/inputs can't do a true smooth pill
shape, custom hover states, or a glowing/pulsing indicator the way real
CSS can -- this gets the icon-only layout closer, not a pixel match.

The separate one-shot mic_button (tap, speak one message, same as
typing) is gone -- having it sit right next to the Voice Assistant
toggle read as two redundant buttons for "voice" (reported directly,
with a screenshot). The continuous Voice Assistant toggle is the single
voice entry point now; voice_bridge.listen() itself wasn't removed,
since audio_engine.py's continuous loop still genuinely needs it.

A sidebar hide/show toggle (the arrow button left of the title) is new
-- add()/remove() on root_box, the same proven pattern used elsewhere
in this file, rather than an unconfirmed visibility API. history_sidebar.py
itself also changed: each session row now has a "..." button that
reveals/hides Delete, instead of Delete sitting permanently visible.

ui/settings_screen.py is new too, opened from a "Settings" entry in the
sidebar: AI model choice (now a real brain.preferred_model attribute
instead of a hardcoded string in groq_worker.py), the voice picker
(kept in sync with the input row's own selector -- changing it in
either place updates both), Launch at login (macOS-only, real
LaunchAgent implementation in services/launch_at_login.py), and About.
"""

import asyncio
import base64
import time
import json
import os
import shutil
import sys
import re
import tempfile
import uuid
import datetime
import itertools
from typing import Optional

import toga
from toga.style import Pack
from toga.style.pack import ROW

from ..services import skills, voice_bridge
from ..services.voice_bridge import VOICES
from ..services.audio_engine import GinkAudioEngine
from ..services.groq_worker import SPOKEN_REPLY_PROMPT, GroqBrain, UseTools
from ..services import tool_slips
from ..services import link_kinds
from ..services.tool_slips import friendly as friendly_problem
from ..services import system_notify
from ..services import attachments as att_svc, biometric, briefing, prefs
from ..services.actions import looks_like_action
from ..services.paths import data_dir

# "look at my screen", "what's on my screen", "share my screen": Gink looks at the screen by itself (the same words as
# GINK_SCREEN_RE on the chat page, ui/live_media.py)
SCREEN_ASK = re.compile(r"\b(?:look at|see|check|read|watch|what'?s on|whats on|what is on|help me with|explain|share)\b"
                        r"[^.?!\n]{0,40}\bmy (?:screen|display|monitor)\b|\bscreen ?shar(?:e|ing)\b|\bshare (?:my |the )?screen\b", re.I)
from ..services import data_export
from ..services.api_client import ApiClient, ApiError
from ..services.sync import SyncService
from ..services.video_search import video_id_from_url, video_markdown, watch_url
from .pro_screen import build_pro_screen
from .settings_controller import SettingsController
from .viewer import Viewer
from ..services.news import asks_for_news, fetch_world_news
from ..services.song_recognition import identify_ambient_song
from .home_actions import HomeActions
from .login_screen import clear_saved_session
from .media_studio_screen import build_media_studio_screen
from .settings_screen import _initial_model_choices
from .tasks_screen import TasksScreen
from .toga_live_tv import build_live_tv_view
from .web_chat_view import WebChatFeed

# Palette for the native chrome around the WebView (header/sidebar/input
# bar) -- kept in sync with ui/web_chat_view.py's CSS custom properties
# by eye, since one's Python/Pack and the other's an embedded stylesheet;
# there's no single source both read from.
from .theme import (
    BG_SURFACE,
)

NEWS_TRIGGERS = ("news", "what's going on", "whats going on", "what's happening", "whats happening")
SONG_FOLLOWUP_TRIGGERS = ("tell me more", "more about it", "find it", "where can i listen", "download it", "download")

_message_id_counter = itertools.count(1)


def _new_message_id() -> str:
    return f"msg-{next(_message_id_counter)}"


def build_main_screen(app: toga.App, email: str):
    brain = GroqBrain(app, session_id="default_session")
    agent_answers = {}            # agent mode: approval id -> future answered by Allow / Don't allow
    # Default voice, previously hardcoded with no way to change it anywhere
    # in the UI -- matches the original Settings screen's "Voice Synthesis
    # Profile" idea (never rebuilt here as a full Settings screen yet),
    # just surfaced directly since that's the one setting actually missing.
    selected_voice = {"value": next(iter(VOICES))}
    audio_engine = GinkAudioEngine(voice_key=selected_voice["value"])
    app.audio_engine = audio_engine
    audio_engine.stop_listening()
    current_session = {"id": brain.session_id}
    last_song = {"value": None}

    # Welcome screen: greeting + the composer as a centred bar (it glides
    # to the bottom on the first message -- see web_chat_view.py).
    user_name = (email or "").split("@")[0].split(".")[0].capitalize()
    # Sidebar footer name: "ibrahim.kargbo@x" -> "Ibrahim Kargbo"
    user_display_name = " ".join(
        part.capitalize() for part in (email or "").split("@")[0].replace("_", ".").split(".") if part and not part.isdigit()
    ) or "Gink user"
    # The greeting (0.1.155, like the designs): "Hi Ibrahim" big, a friendly question under it
    # ("How can I help today?"); the composer's placeholder cycles through examples.

    def call_name() -> str:
        prof = getattr(app, "profile", None)
        return prof.call_name(user_name) if prof is not None else user_name

    WELCOME_ENDINGS = ("what\u2019s on your mind?", "how can I help today?", "what shall we work on?",
                       "what would you like to explore?", "ready when you are.")

    def account_name() -> str:
        """The name on the Gink account (it rides in the sign-in token), for the greeting."""
        import base64 as _b64
        import json as _j
        try:
            part = str(getattr(app, "session_token", "") or "").split(".")[1]
            return str(_j.loads(_b64.urlsafe_b64decode(part + "=" * (-len(part) % 4))).get("name") or "").strip()
        except Exception:
            return ""

    def greet_name() -> str:
        """The person's name -- never made from their email address (an address like "ama.k.1990@..." is not a name)."""
        import re as _re
        p = app.profile.get() if getattr(app, "profile", None) is not None else {}
        looks_made = lambda n: not n or bool(_re.search(r"\d{3,}", n)) or n.lower() == (email or "").split("@")[0].lower()
        nick = str(p.get("nickname") or "").strip()
        if nick and not looks_made(nick):
            return nick
        for full in (p.get("full_name"), account_name()):
            first = str(full or "").strip().split(" ")[0]
            if first and not looks_made(first):
                return first
        return ""

    def welcome_title() -> str:
        n = greet_name()
        return f"Hi {n}" if n else "Hi there"

    def welcome_sub() -> str:
        import random as _random
        ending = _random.choice(WELCOME_ENDINGS)
        return ending[:1].upper() + ending[1:]

    # Lock Gink on: the page starts covered, so nothing shows before Face ID / Touch ID / Windows Hello says it's you
    web_chat = WebChatFeed(welcome_title=welcome_title(), welcome_subtitle=welcome_sub(),
                           start_locked=bool(prefs.load(app).get("app_lock")))

    # -- automatic history: smart titles + per-chat drafts -------------------
    import json as _json
    drafts_path = data_dir(app) / "drafts.json"

    def _drafts() -> dict:
        try:
            return _json.loads(drafts_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_draft(session_id: str, text: str):
        d = _drafts()
        text = (text or "")[:20000]
        if text.strip():
            d[session_id] = text
        else:
            d.pop(session_id, None)
        try:
            drafts_path.write_text(_json.dumps(d), encoding="utf-8")
        except OSError:
            pass

    async def maybe_auto_title(session_id: str, message: str, reply: str):
        """After the FIRST answer in a chat, give it a short title (2-6 words)
        -- only if it still has no name (a rename always wins)."""
        try:
            msgs = brain.history.get_all_sessions().get(session_id, {}).get("messages", [])
            if sum(1 for m in msgs if m.get("role") == "user") != 1:
                return
            if brain.history.get_meta().get(session_id, {}).get("title"):
                return
            title = await brain.generate_title(message, reply or "")
            if title and not brain.history.get_meta().get(session_id, {}).get("title"):
                brain.history.set_title(session_id, title)
                refresh_sidebar()
        except Exception:
            pass                                   # the first-line title simply stays

    async def load_session(session_id: str):
        await web_chat.clear()
        push_chat_project(session_id)                      # its Workspace project, beside the wordmark (0.1.169)
        from ..services.chat_reader import WHOLE_CHAT
        history = brain.history.get_history(session_id, limit=WHOLE_CHAT)   # the whole chat (0.1.170: was the last 24)
        if history:                                         # all at once, then a smooth glide to the end
            await web_chat.load_chat(history, _new_message_id)
        else:
            await web_chat.show_welcome(welcome_title(), welcome_sub())
        await web_chat.set_composer_text(_drafts().get(session_id, ""))     # unsent text comes back

    async def add_assistant_message(text: str, save: bool = True):
        await web_chat.add_complete_assistant_message(_new_message_id(), text)
        if save:
            brain.history.save_message(current_session["id"], "assistant", text)
        refresh_sidebar()

    # The input box is now an HTML "composer" card inside the chat page
    # (ui/web_chat_view.py), so the status line lives there too.
    def set_voice_status(s: str):
        asyncio.create_task(web_chat.set_status(s))

    def open_live_tv(channel=None):
        def back_to_main():
            app.main_window.content = root_box

        if viewer.is_open:
            viewer.close()
        app.main_window.content = build_live_tv_view(
            app, on_back=back_to_main, initial_channel=channel if isinstance(channel, str) else None)

    def open_pro(widget=None):
        def back_to_main():
            app.main_window.content = root_box

        if viewer.is_open:
            viewer.close()
        app.main_window.content = build_pro_screen(app, on_back=back_to_main)

    def open_genie(widget=None):
        """Gink Genie (multi-file projects) runs in the browser, signed in with the web app."""
        from .login_screen import _open_in_browser
        _open_in_browser(app, app.state.base_url.rstrip("/") + "/genie")

    def open_media_studio(widget=None):
        def back_to_main():
            app.main_window.content = root_box

        app.main_window.content = build_media_studio_screen(app, on_back=back_to_main)

    def open_tasks(widget=None):
        def back_to_main():
            app.main_window.content = root_box
            refresh_home()

        screen = TasksScreen(app, app.task_store, app.task_agent, on_back=back_to_main)
        app.main_window.content = screen.view

    def open_settings(widget=None, panel="general"):
        """The Settings window lives inside the chat page (ui/settings_page.py)."""
        asyncio.create_task(web_chat.open_settings(panel if isinstance(panel, str) else "general"))

    news_reading = {"on": False}

    async def handle_news_and_tv(message: str = "news") -> str:
        """Live News that shows what it says (0.1.166): Gink reads today's stories one by one, and the player beside
        the chat (full screen on a phone) shows THAT story's video as it's read -- the article's own, or the same
        story on YouTube; else its picture -- never a random channel. Without Gink's server: the headlines over a
        live broadcast, as before."""
        token = getattr(app, "session_token", None)
        try:
            got = await ApiClient(app.state.base_url).news_stories(token) if token else None
        except Exception:
            got = None
        stories = (got or {}).get("stories") or []
        if stories and got.get("player"):
            sid = current_session["id"]
            view = _ChatView(sid)
            await view.add_user_message(message)
            brain.history.save_message(sid, "user", message)
            md = str(got.get("markdown") or "")
            await view.add_complete_assistant_message(_new_message_id(), md)
            brain.history.save_message(sid, "assistant", md)
            refresh_sidebar()
            viewer.show(app.state.base_url.rstrip("/") + got["player"], "Gink News")
            await asyncio.sleep(1.5)                          # the player page loads
            news_reading["on"] = True
            try:
                for i, story in enumerate(stories):
                    if not news_reading["on"] or not viewer.is_open:
                        break                                 # closed, or stopped
                    await viewer.run_js(f"window.newsShow && newsShow({i})")
                    await voice_bridge.speak(str(story.get("spoken") or story.get("title") or ""),
                                             voice_key=selected_voice["value"])
            finally:
                news_reading["on"] = False
            return md
        try:
            summary, _headlines = await fetch_world_news()
        except Exception as exc:
            summary = f"I couldn't reach the news service: {exc}"
        brain.history.save_message(current_session["id"], "user", "news")
        brain.history.save_message(current_session["id"], "assistant", summary)
        open_live_tv()
        await voice_bridge.speak(summary, voice_key=selected_voice["value"])
        return summary

    def song_followup_reply() -> Optional[str]:
        song = last_song["value"]
        if not song:
            return "I haven't noticed a song playing recently."
        title, artist = song.get("title", "that track"), song.get("artist", "")
        who = f" by {artist}" if artist else ""
        query = f"{title} {artist}".strip().replace(" ", "+")
        return f"That was **{title}**{who}. You can find it here: https://www.youtube.com/results?search_query={query}"

    BRIEFING_TRIGGER = re.compile(
        r"^(?:hey gink[, ]*)?(?:brief me|(?:my |the |daily |morning )?briefing|good morning(?: gink)?|"
        r"what'?s (?:on )?my day(?: look like)?|what do i have today|plan for today)[.!?]*$")

    pending_attachments = []

    LIVE_TV_TRIGGER = re.compile(
        r"^(?:play|watch|open|put on|show me|turn on)\s+(.+?)\s+(?:live|tv|channel|live stream|livestream)[.!?]*$|"
        r"^(?:open |show )?live tv[.!?]*$()")

    async def make_briefing():
        """Weather, today's plans, tasks, a headline -- and (if on) what you were working
        on: tasks in progress, recent chats, recently edited files, plus a personal
        opening line written by the AI."""
        p = prefs.load(app)
        chats, files, writer = None, None, None
        if p.get("briefing_projects", True):
            meta = brain.history.get_meta()
            recent = []
            for sid, sess in brain.history.get_all_sessions().items():
                msgs = sess.get("messages", [])
                users = [m for m in msgs if m.get("role") == "user"]
                if not users or sid == current_session["id"]:
                    continue
                title = (meta.get(sid, {}).get("title") or _chat_title(msgs) or "").strip()
                if not title or "briefing" in title.lower():
                    continue
                ts = sess.get("timestamp") or ""
                recent.append((str(ts), sid, title))
            recent.sort(reverse=True)
            today = datetime.date.today()

            def when(ts):
                try:
                    d = datetime.datetime.fromisoformat(str(ts)[:19]).date()
                except Exception:
                    return "recently"
                return "earlier today" if d == today else "yesterday" if (today - d).days == 1 else f"{(today - d).days} days ago"
            chats = [{"id": sid, "title": title[:70], "when": when(ts)} for ts, sid, title in recent[:3]
                     if when(ts) in ("earlier today", "yesterday", "2 days ago", "3 days ago", "recently")]
            try:
                from ..services.actions.computer import MOBILE, recent_files
                if not MOBILE:
                    files = await asyncio.get_event_loop().run_in_executor(None, lambda: recent_files(days=2, limit=3))
            except Exception:
                files = None

            async def writer(facts: str) -> str:
                return await brain.quick_text(
                    "You write the opening line of someone's morning briefing: one or two warm, encouraging sentences "
                    "(max 40 words) that nudge them to continue or finish what they were working on, naming it. "
                    "Plain text, no lists, no quotes, no emoji. Address them by name if given.",
                    f"Name: {call_name() or 'unknown'}\n{facts}")
        return await briefing.build_briefing(app.task_store, p, call_name(), news_fn=fetch_world_news,
                                             chats=chats, files=files, writer=writer)

    async def resolve_reply(message: str) -> Optional[str]:
        """Shared routing for both typed and spoken input: news+TV first
        (it's a special combined action, not a plain text reply), then a
        song follow-up if one was recently announced, then the normal
        skill router, then Groq. Returns None when news+TV already
        handled everything itself (including speaking)."""
        lowered = message.lower().strip()

        if BRIEFING_TRIGGER.match(lowered):
            return "__BRIEFING__"

        m = LIVE_TV_TRIGGER.match(lowered)
        if m:
            open_live_tv(m.group(1))
            return None

        if asks_for_news(lowered):                       # the whole message asks for today's news (0.1.166)
            await handle_news_and_tv(message)
            return None

        if any(trigger in lowered for trigger in SONG_FOLLOWUP_TRIGGERS) and last_song["value"]:
            return song_followup_reply()

        # Real actions (alarms, reminders, timers, tasks, apps, messages,
        # calls, calendar, planning, live lookups) go to the TaskAgent
        # before the plain skill router -- it can actually DO them, and
        # it falls back to a normal answer when no action is needed.
        if looks_like_action(message):
            return "__ASK_AGENT__"

        skill_reply = await skills.try_skill(message)
        if skill_reply is not None:
            return skill_reply

        return "__ASK_BRAIN__"  # sentinel: caller should stream from GroqBrain instead

    async def step_media_for(actions) -> list:
        """Thumbnails for steps that produced something visible (chat_extras.py
        shows them at the right of the step): created images, made files,
        found videos. -> [(step label, [items])]"""
        from ..services.actions.agent import _status_text
        out = []
        for a in actions or []:
            tool, res = a.get("tool"), a.get("result") or {}
            if not res.get("ok"):
                continue
            items = []
            if tool == "create_image" and res.get("file"):
                try:
                    thumb = await asyncio.get_event_loop().run_in_executor(None, images.thumb_data_url, res["file"], 160)
                    items.append({"kind": "img", "src": thumb, "text": res["file"]})
                except Exception:
                    pass
            elif tool == "create_file" and res.get("file"):
                items.append({"kind": "file", "text": os.path.splitext(res["file"])[1].lstrip(".").upper() or "FILE",
                              "title": res["file"]})
            elif tool == "find_video":
                items += [{"kind": "img", "src": v.get("thumb", ""), "text": v.get("title", "")}
                          for v in (res.get("videos") or [])[:3] if v.get("thumb")]
            if items:
                out.append((_status_text(tool), items))
        return out

    async def run_agent(message: str, on_step=None, on_media=None) -> Optional[str]:
        """Runs the TaskAgent with this chat's recent history. Returns
        None if the agent couldn't do anything useful (e.g. no Groq key
        and the offline parser didn't understand the request), so the
        caller can fall back to the normal chat brain instead."""
        agent = app.task_agent
        agent.model = brain.preferred_model

        async def on_status(msg: str):
            if on_step is not None:
                await on_step(msg)              # under the spinner
            else:
                set_voice_status(msg)

        history = brain.get_history()
        if history and history[-1].get("role") == "user":
            history = history[:-1]                  # answer() already saved this message
        # Agent mode (typed chats): live checklist + approvals before sensitive steps.
        # Voice turns keep the old behaviour: the voice screen covers the panel.
        typed = on_step is not None
        asks_ok = typed and prefs.load(app).get("agent_confirm", True)

        async def agent_step(i, label, state):
            await web_chat._js(f"agentStep({int(i)}, {json.dumps(label)}, {json.dumps(state)})")

        async def agent_plan(steps):
            await web_chat._js(f"agentPlan({json.dumps(steps)})")

        async def agent_confirm(tool, args, label):
            ask_id = uuid.uuid4().hex[:12]
            fut = asyncio.get_running_loop().create_future()
            agent_answers[ask_id] = fut
            await web_chat._js(f"agentAsk({json.dumps(ask_id)}, {json.dumps(label)})")
            try:
                return bool(await asyncio.wait_for(fut, timeout=120))   # no answer in 2 minutes = no
            except asyncio.TimeoutError:
                return False
            finally:
                agent_answers.pop(ask_id, None)

        try:
            # typed chats can always ask (Connected Apps' writing actions always do); the
            # "Ask before sensitive actions" switch only controls the optional questions
            result = await agent.run(message, history=history, on_status=on_status,
                                     on_step=agent_step if typed else None,
                                     confirm=agent_confirm if typed else None, ask_sensitive=asks_ok,
                                     on_plan=agent_plan if typed else None)
        finally:
            if typed:
                await web_chat._js("agentEnd()")
        set_voice_status("")
        if on_media is not None:
            for label, items in await step_media_for(result.actions):
                await on_media(label, items)
        if not result.actions and not result.used_ai:
            return None
        text = result.text
        # videos the AI found -> playable cards under its written steps
        videos = [v for a in result.actions if a.get("tool") == "find_video"
                  for v in (a.get("result") or {}).get("videos", [])]
        fresh = [v for v in videos if v["id"] not in text]
        if fresh and result.used_ai:
            text = text.rstrip() + "\n\n" + video_markdown(fresh[:3])
        return text

    class _ChatView:
        """The chat page for ONE chat's answer (0.1.166): when the person moves to another chat while it's being
        written, the answer goes on and is saved in its own chat, but nothing of it lands on the screen they're
        looking at now (it shows when they come back)."""

        def __init__(self, sid):
            self.sid = sid

        def __getattr__(self, name):
            fn = getattr(web_chat, name)

            async def call(*a, **k):
                if current_session.get("id") == self.sid:
                    return await fn(*a, **k)
                return None
            return call

    async def answer(message: str, route: str, spoken: bool = False, attachments=None, speech=None) -> str:
        """Shows the user's message and the reply in the feed, saving each
        turn exactly once. The user's message is saved the MOMENT it's sent
        (before any answer), so nothing is lost if the app closes mid-answer,
        and the chat appears in the sidebar straight away. brain.ask() is told
        not to save it again (save_user=False)."""
        attachments = attachments or []
        started = time.time()
        sid = current_session["id"]                  # the chat this answer belongs to, whichever is open by its end
        view = _ChatView(sid)                        # (0.1.166: answers landed in the chat open at the end)
        saved_message = att_svc.history_text(message, attachments)
        if attachments:
            await view.add_user_message_with(message, [a.chip() for a in attachments])
        else:
            await view.add_user_message(message)
        brain.history.save_message(sid, "user", saved_message)
        if attachments and hasattr(brain, "keep_chat_files"):
            brain.keep_chat_files(sid, attachments)      # its files stay with the chat, for the next messages (0.1.170)
        refresh_sidebar()

        # One reply row per answer, with a centred spinner whose label says what
        # Gink is really doing (chat_extras.py). Simple text replies skip it.
        msg_id = _new_message_id()
        if route == "__BRIEFING__":
            await view.start_assistant_message(msg_id, "Preparing your briefing\u2026")
            md, spoken_text = await make_briefing()
            await view.finalize_message(msg_id, md)
            brain.history.save_message(sid, "assistant", md)
            return spoken_text

        async def step(label: str):
            await view.set_spin_label(msg_id, label)

        async def media(label: str, items: list):
            await view.set_step_media(msg_id, label, items)

        async def with_tools():
            """Gink's agent does it, in this reply row (None: it couldn't do anything useful). Documents can feed an
            action ("turn this timetable into reminders")."""
            try:
                return await run_agent(att_svc.build_prompt_text(message, attachments), on_step=step, on_media=media)
            except asyncio.CancelledError:
                await view.finalize_message(msg_id, "*Stopped.*")
                brain.history.save_message(sid, "assistant", "*Stopped.*")
                raise

        if route == "__ASK_AGENT__":
            await view.start_assistant_message(msg_id, "Thinking\u2026")
            agent_reply = await with_tools()
            if agent_reply is not None:
                await view.finalize_message(msg_id, agent_reply)
                brain.history.save_message(sid, "assistant", agent_reply)
                refresh_home()
                return agent_reply
            route = "__ASK_BRAIN__"                 # same row carries on below
            started = True
        else:
            started = False

        if route != "__ASK_BRAIN__":
            await view.add_complete_assistant_message(msg_id, route)
            brain.history.save_message(sid, "assistant", route)
            return route

        images = any(a.kind in ("image", "video") for a in attachments)
        label = ("Watching your video\u2026" if any(a.kind == "video" for a in attachments) else
                 "Looking at your photo\u2026" if images else
                 "Reading your file\u2026" if attachments else
                 link_kinds.busy_label(message) or "Thinking\u2026")     # a link: the server opens it (0.1.164)
        if started:
            await view.set_spin_label(msg_id, label)
        else:
            await view.start_assistant_message(msg_id, label)

        # Live-rendered streaming: re-render the reply-so-far as formatted
        # text at most ~8 times a second (so **bold** never shows as
        # asterisks), with the spinner riding after the newest line.
        stream = {"text": "", "last": 0.0, "pending": False}
        loop = asyncio.get_event_loop()

        async def flush():
            stream["pending"] = False
            stream["last"] = loop.time()
            await view.render_stream(msg_id, stream["text"])

        async def on_token(token: str):
            stream["text"] += token
            if speech is not None:
                speech(token)                  # voice conversation: speak each sentence as it arrives
            if loop.time() - stream["last"] >= 0.12:
                await flush()
            elif not stream["pending"]:
                stream["pending"] = True

                async def later():
                    await asyncio.sleep(0.12)
                    if stream["pending"]:
                        await flush()
                asyncio.create_task(later())

        # Automatic tools (0.1.162): the AI may hand a request to Gink's tools by itself ("run a check on my camera")
        # -- typed or spoken, not with photos, and only when the agent can reach the AI
        brain.actions_ok = not images and bool(getattr(getattr(app, "task_agent", None), "api_key", ""))
        try:
            reply = await brain.ask(message, on_token=on_token, system_prompt=SPOKEN_REPLY_PROMPT if spoken else None,
                                    attachments=attachments, save_user=False,
                                    on_status=lambda text: asyncio.ensure_future(view.set_spin_label(msg_id, text)),
                                    on_links=lambda links: asyncio.ensure_future(   # what the server opened (0.1.165)
                                        view.show_links(msg_id, links, str(getattr(app.state, "base_url", "") or ""))))
        except asyncio.CancelledError:
            # Stop ring: keep what was already written, mark it, and save the turn
            stream["pending"] = False
            partial = stream["text"].rstrip()
            shown = (partial + "\n\n" if partial else "") + "*Stopped.*"
            await view.finalize_message(msg_id, shown)
            brain.history.save_message(sid, "assistant", shown)
            raise
        except UseTools:
            # the AI chose to act: the agent does it with its real tools, in the same reply
            stream["pending"] = False
            await view.set_spin_label(msg_id, "Working on it\u2026")
            agent_reply = await with_tools()
            reply = agent_reply if agent_reply is not None else tool_slips.NO_ANSWER
            await view.finalize_message(msg_id, reply)
            brain.history.save_message(sid, "assistant", reply)
            refresh_home()
            return reply
        except Exception as exc:
            # anything else: the reply row always ends (never a spinner left behind, never "[error] ..."), keeping
            # what was already written; nothing is saved or read aloud
            stream["pending"] = False
            print(f"[Gink] answer failed: {type(exc).__name__}: {exc}", flush=True)
            partial = stream["text"].rstrip()
            await view.finalize_message(msg_id, (partial + "\n\n" if partial else "") + friendly_problem(exc))
            return ""
        finally:
            brain.actions_ok = False
        stream["pending"] = False
        await view.finalize_message(msg_id, reply)
        answer_ready(sid, reply, started)
        return reply

    def answer_ready(sid: str, reply: str, started: float):
        """Settings > General > Notifications > "When an answer is ready" (0.1.167): a longer answer that finished while
        Gink wasn't in front, on the device (system_notify shows it only when Gink isn't in front)."""
        try:
            if not reply or time.time() - started < 6 or not prefs.load(app).get("notify_answers", True):
                return
            from ..services.md_fences import one_line
            title = (brain.history.get_meta().get(sid, {}).get("title") or "").strip() or "Gink answered"
            device_notification(title, one_line(reply, 140), "answer-" + sid)
        except Exception:
            pass

    _sending = {"value": False}

    _org_care = {"healthcare": False, "at": 0.0}

    async def in_healthcare_workspace() -> bool:
        """Is this account in a workspace in healthcare mode? (asked at most every 10 minutes; signed out: no)"""
        token = getattr(app, "session_token", None)
        if not token:
            return False
        if time.time() - _org_care["at"] > 600:
            try:
                j = await ApiClient(app.state.base_url).org(token)
                org = j.get("org") or {}
                _org_care["healthcare"] = bool(org.get("healthcare")) and j.get("status") == "active"
            except Exception:
                pass                                         # offline: keep what we knew
            _org_care["at"] = time.time()
        return _org_care["healthcare"]

    _teen = {"teen": False, "at": 0.0}

    async def account_is_teen() -> bool:
        """Is this a teen's account (13-17)? Sensitive topics are never kept for them. (Every 10 minutes at most.)"""
        token = getattr(app, "session_token", None)
        if not token:
            return False
        if time.time() - _teen["at"] > 600:
            try:
                _teen["teen"] = bool((await ApiClient(app.state.base_url).family(token)).get("teen"))
            except Exception:
                pass                                         # offline: keep what we knew
            _teen["at"] = time.time()
        return _teen["teen"]

    async def keep_sensitive() -> bool:
        """Settings > Memory > "Include sensitive topics in memory" -- never for teens or in a healthcare workspace."""
        return bool(prefs.load(app).get("memory_sensitive")) and not await account_is_teen() and not await in_healthcare_workspace()

    async def remembered(saved: dict, nid: str = "mem-auto"):
        await web_chat.notify("Updated" if saved.get("replaced") else "Remembered", saved["text"], icon="\U0001F9E0",
                              timeout=6000, nid=nid,
                              actions=[{"label": "Undo", "emit": "memory_undo",
                                        "value": {"uid": saved.get("uid", ""), "replaced": saved.get("replaced", "")}}])

    async def auto_remember(message: str):
        """A lasting fact in what was just said ("I live in Nairobi") is remembered BY ITSELF, with Undo in the
        notification. Health and other sensitive topics only with "Include sensitive topics in memory" on; never in a
        temporary chat or a healthcare workspace, not when memory (or "Generate memory from chats") is off."""
        from ..services import memory_rules
        try:
            p = prefs.load(app)
            if not message or not p.get("use_memory", True) or not p.get("memory_suggest", True):
                return
            if brain.history.is_temporary(current_session["id"]) or await in_healthcare_workspace():
                return
            fact = memory_rules.suggest(message, [x["text"] for x in app.memory.list()], sensitive=await keep_sensitive())
            if not fact:
                return
            await remembered(app.memory.add(fact))
        except Exception:
            pass                                             # memory must never break a chat

    _memgen = {}                                             # chat -> how many of the person's messages were looked at

    async def auto_generate_memories(session_id: str):
        """"Generate memory from chats": every 4 messages the person sends, Gink's AI picks the lasting facts out of the
        conversation (the server's /memory/generate -- nothing kept there) and they're remembered here, with Undo."""
        from ..services import memory_rules
        token = getattr(app, "session_token", None)
        try:
            p = prefs.load(app)
            if not token or not session_id or not p.get("use_memory", True) or not p.get("memory_suggest", True):
                return
            if brain.history.is_temporary(session_id):
                return
            everything = brain.history.get_history(session_id, limit=400)
            said, history = sum(1 for m in everything if m.get("role") == "user"), everything[-16:]
            if said - _memgen.get(session_id, 0) < 4 or await in_healthcare_workspace():
                return
            _memgen[session_id] = said
            sensitive = await keep_sensitive()
            facts = await ApiClient(app.state.base_url).memory_generate(
                token, [{"role": m["role"], "content": str(m.get("content") or "")[:1500]} for m in history], sensitive)
            known = [x["text"] for x in app.memory.list()]
            for i, fact in enumerate(memory_rules.clean_generated(facts, known, sensitive, limit=5)):
                await remembered(app.memory.add(fact), nid=f"mem-gen-{i}")
        except Exception:
            pass                                             # memory must never break a chat

    async def update_chat_memory(session_id: str):
        """This chat's own memory (Chat memory in the chat's menu), brought up to date every few messages -- never in
        a temporary chat or a healthcare workspace (like Gink's other memory), never when memory is off in Settings or
        for this chat."""
        try:
            if not session_id or brain.history.is_temporary(session_id) or not prefs.load(app).get("use_memory", True):
                return
            if await in_healthcare_workspace():
                return
            title = brain.history.get_meta().get(session_id, {}).get("title", "")
            if await brain.update_chat_memory(session_id, title) and current_session.get("id") == session_id:
                await web_chat.set_chat_memory(session_id, brain.history.get_chat_memory(session_id))
        except Exception:
            pass                                             # a chat's memory must never break the chat

    async def send_query(text: str):
        # One message at a time. (The old "every message twice" report came from the
        # Toga text box + button era, long replaced by the HTML composer; page events are
        # now numbered and handled exactly once -- ui/page_events.py.) Checked and set
        # synchronously, before any `await`, so two calls in the same tick can't both pass.
        if _sending["value"]:
            return
        message = text.strip()
        attachments = list(pending_attachments)
        if not message and not attachments:
            return
        _sending["value"] = True
        pending_attachments.clear()
        await web_chat.set_attachments([])
        await web_chat.set_busy(True)
        if message and not attachments and SCREEN_ASK.search(message) and screen_view_supported():
            shot = await screen_picture()                    # "look at my screen": Gink looks, by itself
            if shot is not None:
                attachments = [shot]

        try:
            if attachments:
                has_photo = any(a.kind in ("image", "video") for a in attachments)
                route = ("__ASK_AGENT__" if message and not has_photo and looks_like_action(message)
                         else "__ASK_BRAIN__")
                photos = [a.data_url for a in attachments if a.kind == "image" and a.data_url
                          and not str(a.name or "").startswith("live-")]          # never Live frames
                if photos and not brain.history.is_temporary(current_session["id"]):
                    if await people_on():                  # People: faces grouped on this device, by themselves
                        for data_url in photos:
                            await web_chat.people_auto(data_url)
                    elif not await in_healthcare_workspace():
                        await web_chat.people_pending(photos)       # off: Gink offers once; a yes groups these too
            else:
                route = await resolve_reply(message)
                if route is None:
                    return  # news+TV handled everything, including navigation

            save_draft(current_session["id"], "")              # sent -> no draft any more
            if message and prefs.load(app).get("use_memory", True):     # "Recalled memory": what Gink is using
                recalled = app.memory.recall(message)
                if recalled:
                    await web_chat.show_recalled(recalled)
            asked_in = current_session["id"]                # the chat it was asked in (they may open another meanwhile)
            reply = await answer(message, route, attachments=attachments)
            asyncio.create_task(maybe_auto_title(asked_in, message, reply))
            if reply:
                asyncio.create_task(update_chat_memory(asked_in))   # this chat's own memory, every few messages
            if route == "__ASK_BRAIN__" and reply:
                await auto_remember(message)                # a lasting fact they mentioned: remembered by itself
                asyncio.create_task(auto_generate_memories(asked_in))   # and, every few messages, the AI's picks
        except Exception as exc:
            print(f"[Gink] message failed: {type(exc).__name__}: {exc}", flush=True)
            reply = ""                                     # a sentence on screen, nothing read aloud or remembered
            await add_assistant_message(friendly_problem(exc), save=False)
        finally:
            _sending["value"] = False
            await web_chat.set_busy(False)
            refresh_sidebar()

        spoken, _voice_msg["reply"] = _voice_msg["reply"], False
        if reply:
            if prefs.load(app).get("read_aloud", True) or spoken:      # a voice message gets a spoken answer
                await voice_bridge.speak(reply, voice_key=selected_voice["value"])

    # -- voice messages: hold the mic, speak, let go (the page: ui/live_media.py) -----------
    _voice_msg = {"busy": False, "reply": False}

    async def voice_message(action: str):
        """The app listens (until you pause), sends what you said as a voice message, and answers out loud."""
        if action != "start" or _voice_msg["busy"] or _sending["value"]:
            return
        _voice_msg["busy"] = True
        started, text = time.time(), ""
        set_voice_status("Listening\u2026")
        await take_mic()
        try:
            text = await voice_bridge.listen()
            if not text:
                set_voice_status("Didn't catch that \u2014 try again")
        except voice_bridge.VoiceUnavailable as exc:
            set_voice_status(str(exc))
        except Exception as exc:
            set_voice_status(f"Mic problem: {exc}")
        finally:
            resume_wake()
            _voice_msg["busy"] = False
            await web_chat._js("window.voiceMessageDone && voiceMessageDone()")
        if not text:
            return
        set_voice_status("")
        _voice_msg["reply"] = True
        job = asyncio.create_task(send_query(text))
        await asyncio.sleep(0.4)                              # the message is on the page by now
        await web_chat._js(f"window.markVoiceMessage && markVoiceMessage('', {int(time.time() - started)}, {json.dumps(text)})")
        await job

    # -- screen view: Live shows Gink your screen (frames from here), or one look for "look at my screen" ----------
    _screen = {"task": None}

    def screen_view_supported() -> bool:
        from ..services.platform_utils import is_mobile
        return not is_mobile() and sys.platform in ("darwin", "win32", "linux")

    async def screen_picture():
        """The screen now, as an attachment (named live-...: never kept by People), or None."""
        from ..services.actions.computer import ComputerControl
        data = await asyncio.to_thread(ComputerControl().screen_image)
        if not data:
            set_voice_status("Gink couldn't see the screen" + (" \u2014 allow Screen Recording for Gink in System Settings "
                             "\u2192 Privacy & Security" if sys.platform == "darwin" else "") + ".")
            return None
        try:
            return await asyncio.to_thread(att_svc.load_data_url, data, "live-screen.jpg")
        except Exception:
            return None

    async def screen_frames():
        from ..services.actions.computer import ComputerControl
        pc = ComputerControl()
        while _screen["task"] is not None:
            data = await asyncio.to_thread(pc.screen_image, 1280)
            if data and _screen["task"] is not None:
                await web_chat._js(f"window.liveScreenFrame && liveScreenFrame({json.dumps(data)})")
            await asyncio.sleep(2.0)

    def screen_view(on: bool):
        if on and _screen["task"] is None and screen_view_supported():
            _screen["task"] = asyncio.create_task(screen_frames())
        elif not on and _screen["task"] is not None:
            task, _screen["task"] = _screen["task"], None
            task.cancel()


    # -- voice conversation screen (ui/voice_ui.py) -------------------------
    voice_session = {"active": False, "muted": False, "busy": False, "preview": None, "level_at": 0.0}

    def voice_ui(coro):
        if voice_session["active"]:
            asyncio.create_task(coro)

    def on_voice_status(text: str):
        set_voice_status(text if not voice_session["active"] else "")
        t = (text or "").lower()
        if t.startswith("listening"):
            voice_ui(web_chat.voice_state("muted" if voice_session["muted"] else "listening"))
        elif t.startswith("processing"):
            voice_ui(web_chat.voice_state("thinking"))
        elif t and not t.startswith(("speaking", "gink is ready")):
            voice_ui(web_chat.voice_state("error", text))          # e.g. "No microphone found"

    def on_speak_level(level: float):
        import time as _t
        now = _t.monotonic()
        if voice_session["active"] and now - voice_session["level_at"] > 0.08:
            voice_session["level_at"] = now
            asyncio.create_task(web_chat.voice_level(level))

    async def start_voice_session(voice_key: str):
        from ..services.voice_profiles import BY_KEY
        if voice_key in BY_KEY:
            selected_voice["value"] = voice_key
            audio_engine.voice_key = voice_key
            prefs.save(app, voice=voice_key)
        voice_bridge.stop_speaking()
        await take_mic()
        voice_session.update(active=True, muted=False, busy=False)
        audio_engine.start_listening()
        await web_chat.set_voice_on(True)
        await web_chat.voice_state("listening")

    def end_voice_session():
        voice_session.update(active=False, muted=False)
        asyncio.get_event_loop().call_later(1.0, resume_wake)
        audio_engine.stop_listening()
        voice_bridge.stop_speaking()
        asyncio.create_task(web_chat.set_voice_on(False))
        set_voice_status("")

    async def preview_voice(key: str):
        from ..services.voice_profiles import BY_KEY, sample_text
        if key not in BY_KEY:
            return
        old = voice_session.get("preview")
        if old is not None and not old.done():
            old.cancel()
        voice_bridge.stop_speaking()
        await asyncio.sleep(0.05)
        voice_session["preview"] = asyncio.create_task(voice_bridge.speak(sample_text(key), voice_key=key))

    async def handle_voice_turn(text: str):
        in_session = voice_session["active"]      # this turn belongs to the voice screen
        q = {"queue": None, "started": False, "waited": False}
        if in_session:
            voice_session["busy"] = True
            await web_chat.voice_caption(text, "")
            await web_chat.voice_state("thinking")
        try:
            route = await resolve_reply(text)
            if route is None:
                return  # news+TV handled everything, including navigation and speaking

            # Speak while the reply is still being written: each complete sentence
            # goes to a SpeechQueue (voice_bridge.py), which prepares the next
            # sentence while the current one plays. The mic is paused meanwhile.
            def on_level(level: float):
                if not q["started"] and voice_session["active"]:
                    q["started"] = True
                    asyncio.create_task(web_chat.voice_state("speaking"))
                on_speak_level(level)

            def speech(chunk: str):
                if not (voice_session["active"] or not voice_session["muted"]):
                    return
                if q["queue"] is None:
                    audio_engine.stop_listening()
                    q["queue"] = voice_bridge.SpeechQueue(selected_voice["value"], on_level)
                q["queue"].feed(chunk)

            try:
                asked_in = current_session["id"]
                reply = await answer(text, route, spoken=True, speech=speech)
                asyncio.create_task(maybe_auto_title(asked_in, text, reply))
                if reply:
                    asyncio.create_task(update_chat_memory(asked_in))
            except Exception as exc:
                print(f"[Gink] voice answer failed: {type(exc).__name__}: {exc}", flush=True)
                reply = friendly_problem(exc)               # said and shown, not saved
                await add_assistant_message(reply, save=False)

            refresh_sidebar()
            if reply and (voice_session["active"] or not voice_session["muted"]):
                if voice_session["active"]:
                    shown = voice_bridge._speakable(reply)
                    await web_chat.voice_caption(None, shown[:220] + ("\u2026" if len(shown) > 220 else ""))
                if q["queue"] is None:                      # not streamed (actions, briefing...): speak it all now
                    speech(reply)
                if q["queue"] is not None:
                    q["queue"].finish()
                    q["waited"] = True
                    await q["queue"].wait()
                if voice_session["active"] and not voice_session["muted"]:
                    audio_engine.start_listening()
        finally:
            voice_session["busy"] = False
            if q["queue"] is not None and not q["waited"]:      # stopped / ended mid-reply: always tidy up
                q["queue"].finish()
                asyncio.ensure_future(q["queue"].wait())
            # respect Mute, and End pressed while Gink was thinking or speaking
            if voice_session["muted"] or (in_session and not voice_session["active"]):
                audio_engine.stop_listening()
            elif not in_session and not audio_engine._is_listening and audio_engine.is_running:
                audio_engine.start_listening()             # classic voice mode resumes listening
            if voice_session["active"]:
                await web_chat.voice_state("muted" if voice_session["muted"] else "listening")

    async def on_song_detected(song: dict):
        last_song["value"] = song
        title, artist = song.get("title", "a song"), song.get("artist", "")
        who = f" by {artist}" if artist else ""
        message = (
            f"I'm hearing **{title}**{who} right now. Want to know more, "
            f"or should I find where to listen to it?"
        )
        await add_assistant_message(message)
        await audio_engine.speak(message, on_status=set_voice_status)

    # app.add_background_task is deprecated in newer Toga versions --
    # asyncio.create_task() is the direct replacement, and works fine
    # here since build_main_screen() only ever runs once Toga's own
    # event loop is already active (it's called from an async login
    # handler, or from startup() after the loop has started).
    asyncio.create_task(
        audio_engine.run_loop(handle_voice_turn, on_status=on_voice_status, on_song_detected=on_song_detected)
    )

    # ---- "a newer Gink is out" (services/updates.py): once a day, a little after start
    from ..services import updates as updates_svc, paths as paths_svc     # own names: no clash with names used above
    update_offer = {}
    update_state_path = str(paths_svc.data_dir(app) / "updates.json")

    async def check_for_update():
        await asyncio.sleep(8)
        try:
            offer = await updates_svc.check(app.state.base_url, getattr(app, "version", None) or "0.1.0", update_state_path)
        except Exception:
            offer = None
        if offer:
            update_offer.update(offer)
            await web_chat.show_update(offer["version"])
    asyncio.create_task(check_for_update())

    page_seen = {"visible": True}                           # the chat page on screen (its visibilitychange events)

    def device_notification(title: str, body: str, nid: str = ""):
        """Gink's notifications on the device too (0.1.162): Notification Center on a Mac or iPhone, Windows and Linux
        notifications, Android's -- when Gink isn't in front (services/system_notify.py). Settings > General >
        Notifications > "Show in Notification Center" turns it off."""
        p = prefs.load(app)
        if not p.get("notify_system", True):
            return
        if prefs.quiet_now(p) and not str(nid).startswith(("due", "reminder", "alarm", "timer")):
            return                                          # quiet hours (0.1.167): reminders and alarms still come
        system_notify.post(title, body, nid, page_visible=page_seen["visible"])

    web_chat.on_system_notify = device_notification
    if prefs.load(app).get("notify_system", True):
        system_notify.ask_permission()                      # once: the system's own question (Mac, iPhone, Android 13+)

    async def on_item_due(item):
        """A reminder/alarm/timer came due. Items handed to the OS
        (Android Clock, macOS Reminders, Windows Task Scheduler) already
        rang there -- this just notes it in the chat. Everything else
        rings here: chat line + spoken + a dialog."""
        icon = {"alarm": "\u23F0", "timer": "\u23F2", "reminder": "\U0001F514", "event": "\U0001F4C5"}.get(item.kind, "\u2705")
        text = f"{icon} **{item.title}**"
        await add_assistant_message(text)
        refresh_home()
        if not item.system_scheduled:
            await voice_bridge.speak(f"{item.kind.capitalize()}: {item.title}", voice_key=selected_voice["value"])
            # an Apple-style card in the window (not a dialog that blocks everything) + the computer's own notification
            actions = [{"label": "Snooze 10 min", "emit": "item_snooze", "value": item.id},
                       {"label": "Done", "emit": "item_done", "value": item.id, "primary": True}]
            await web_chat.notify(item.kind.capitalize(), item.title, icon=icon, timeout=0, actions=actions, nid=f"due-{item.id}",
                                  system=bool(prefs.load(app).get("notify_reminders", True)))

    app.task_scheduler.on_due = on_item_due
    if not getattr(app, "_task_scheduler_started", False):
        app.task_scheduler.start()
        app._task_scheduler_started = True

    async def toggle_voice_assistant():
        """Composer's waveform button (shown when the box is empty): the
        same hands-free voice conversation the old \u25cf button started.
        The status orb glows while it's on."""
        if not audio_engine._is_listening:
            await take_mic()
            audio_engine.start_listening()
            await web_chat.set_voice_on(True)
            set_voice_status("Listening\u2026 just talk")
        else:
            audio_engine.stop_listening()
            await web_chat.set_voice_on(False)
            set_voice_status("")
            resume_wake()

    async def dictate():
        """Composer's mic button: listen once and put the words in the
        box, so you can check or edit them before sending."""
        await web_chat.set_dictating(True)
        set_voice_status("Listening\u2026")
        await take_mic()
        try:
            text = await voice_bridge.listen()
            if text:
                await web_chat.insert_text(text)
                set_voice_status("")
            else:
                set_voice_status("Didn't catch that \u2014 try again")
        except voice_bridge.VoiceUnavailable as exc:
            set_voice_status(str(exc))
        except Exception as exc:
            set_voice_status(f"Mic problem: {exc}")
        finally:
            resume_wake()
            await web_chat.set_dictating(False)

    async def identify_song():
        from ..services.song_recognition import SongProblem
        set_voice_status("Listening for a song\u2026")
        problem = ""
        try:
            await take_mic()                    # "Hey Gink" lets go of the microphone first
            song = await identify_ambient_song()
        except SongProblem as exc:
            song, problem = None, str(exc)
        except Exception:
            song = None
        finally:
            resume_wake()
        if song:
            await on_song_detected(song)
            set_voice_status("")
        else:
            set_voice_status(problem or "Couldn't recognise a song \u2014 try closer to the music")

    MODEL_LABELS = {
        "llama-3.3-70b-versatile": ("Llama 3.3 70B", "Smart"),
        "llama-3.1-8b-instant": ("Llama 3.1 8B", "Fast"),
        "openai/gpt-oss-120b": ("Gink Crystal", "Free \u00b7 GPT-OSS 120B"),
        "qwen/qwen3.8-27b": ("Gink Prism", "Free \u00b7 Qwen 3.8"),
        "gink-search": ("Gink Search", "Free \u00b7 searches the web"),
        "claude-sonnet-5-5": ("Gink Frost", "Pro \u00b7 Claude Sonnet"),
        "claude-opus-5-5": ("Gink Glacier", "Pro \u00b7 Claude Opus"),
        "claude-haiku-5-5": ("Gink Flurry", "Pro \u00b7 Claude Haiku"),
        "claude-fable-5-1": ("Gink Aurora", "Pro \u00b7 Claude Fable"),
        "openai/gpt-oss-20b": ("Gink Flake", "Free \u00b7 GPT-OSS 20B"),
        "qwen/qwen3-32b": ("Qwen3 32B", "Balanced"),
        "moonshotai/kimi-k2-instruct": ("Kimi K2", "Deep"),
        "meta-llama/llama-4-scout-17b-16e-instruct": ("Llama 4 Scout", "Fast"),
        "meta-llama/llama-4-maverick-17b-128e-instruct": ("Llama 4 Maverick", "Smart"),
    }

    def _gink_only(ids) -> list:
        """Only Gink's own models in the pickers (Crystal, Flake, Prism, the Pro ones, Gink's own): not
        the provider's raw list (old Llama, Mixtral, DeepSeek...)."""
        out = [m for m in dict.fromkeys(ids) if (MODEL_LABELS.get(m, ("",))[0].startswith("Gink") and m != "gink-search")
               or _is_own_model(m)]
        return out or ["openai/gpt-oss-120b"]

    def _is_own_model(model_id: str) -> bool:
        """Gink's own fine-tuned model (tools/gink_model), listed by the server for testers/everyone."""
        m = str(model_id or "")
        return m.startswith("gink-") and m != "gink-search" and m not in MODEL_LABELS

    def _model_entry(model_id: str) -> dict:
        if _is_own_model(model_id):
            return {"id": model_id, "name": "Gink " + " ".join(w.capitalize() for w in model_id[5:].split("-")),
                    "tier": "Gink's own model", "own": True}
        name, tier = MODEL_LABELS.get(model_id, (model_id.split("/")[-1], ""))
        return {"id": model_id, "name": name, "tier": tier}

    async def add_own_models():
        """If the server offers Gink's own model to this account, put it in the picker too."""
        try:
            active = await asyncio.wait_for(brain.refresh_active_models(), timeout=15)
        except Exception:
            return
        own = [m for m in active or [] if _is_own_model(m)]
        if own:
            ids = _gink_only([brain.preferred_model] + _initial_model_choices() + own)
            await web_chat.set_models([_model_entry(m) for m in ids], brain.preferred_model)

    def prompt_store():
        from ..services.prompts import PromptStore
        if getattr(app, "prompts", None) is None:
            app.prompts = PromptStore(os.path.join(str(app.paths.data), "prompts.json"))
        return app.prompts

    async def push_prompts():
        await web_chat.set_prompts(prompt_store().all())
    app.push_prompts = push_prompts                        # Settings calls it after changes

    async def sync_prompts(upload: bool = False):
        """Signed in: the account holds the list. upload=True after a change here; otherwise take the
        account's list (or, the first time, give it this device's prompts)."""
        from ..services.api_client import ApiClient
        token = getattr(app, "session_token", None)
        if not token:
            return
        api = ApiClient(app.state.base_url)
        try:
            if upload:
                await api.put_prompts(token, prompt_store().all())
                return
            remote = await asyncio.wait_for(api.get_prompts(token), timeout=10)
            if remote.get("updated"):
                prompt_store().replace_all(remote.get("prompts") or [])
            elif prompt_store().all():
                await api.put_prompts(token, prompt_store().all())
        except Exception:
            return                                         # offline: this device's list still works
        await push_prompts()
    app.sync_prompts = sync_prompts

    # ---- settings on every device: upload changes, take the account's settings now and every 2 minutes
    pref_sync = {"pending": {}, "task": None, "seen": 0.0, "loop": None}

    def _queue_pref_upload(changes: dict):
        pref_sync["pending"].update(changes)
        if pref_sync["task"] is None or pref_sync["task"].done():
            pref_sync["task"] = asyncio.ensure_future(_upload_prefs())

    async def _upload_prefs():
        from ..services.api_client import ApiClient
        await asyncio.sleep(1.0)                             # bundle quick successive changes
        token = getattr(app, "session_token", None)
        changes, pref_sync["pending"] = pref_sync["pending"], {}
        if token and changes:
            try:
                pref_sync["seen"] = (await ApiClient(app.state.base_url).put_preferences(token, changes)).get("updated", 0)
            except Exception:
                pref_sync["pending"] = {**changes, **pref_sync["pending"]}      # try again with the next change
    if _queue_pref_upload not in prefs.on_change:
        prefs.on_change[:] = [_queue_pref_upload]

    async def pull_prefs():
        from ..services.api_client import ApiClient
        token = getattr(app, "session_token", None)
        if not token:
            return
        try:
            remote = await asyncio.wait_for(ApiClient(app.state.base_url).get_preferences(token), timeout=10)
        except Exception:
            return
        if not remote.get("updated") or remote["updated"] <= pref_sync["seen"]:
            if not remote.get("updated") and prefs.synced(prefs.load(app)):           # first time: share this device's
                _queue_pref_upload({k: v for k, v in prefs.synced(prefs.load(app)).items() if v != prefs.DEFAULTS.get(k)})
            return
        pref_sync["seen"] = remote["updated"]
        theirs = dict(remote.get("prefs") or {})
        if "instructions" in theirs:                        # these live in the profile, not in prefs
            text = str(theirs.pop("instructions") or "")
            if text != str((app.profile.get() or {}).get("instructions") or ""):
                app.profile.update(instructions=text)
                await settings.push()
        remote = dict(remote, prefs=theirs)
        mine = prefs.load(app)
        from .settings_controller import CHOICES
        changed = {k: v for k, v in prefs.synced(remote.get("prefs") or {}).items() if mine.get(k) != v
                   and (k not in CHOICES or v in CHOICES[k]) and (k != "voice" or v in voice_bridge.VOICES)}
        if changed:
            prefs.save(app, _from_sync=True, **changed)
            if changed.get("model"):
                brain.preferred_model = changed["model"]
                await push_models_only()
            if changed.get("voice"):
                selected_voice["value"] = changed["voice"]
            if changed.get("effort"):
                await web_chat.set_effort(changed["effort"])
            await settings.apply_appearance()
            await settings.push()

    async def _pull_prefs_forever():
        while True:
            await pull_prefs()
            await asyncio.sleep(120)

    async def push_models_only():
        if brain.preferred_model not in _gink_only([brain.preferred_model]):     # an old non-Gink choice: Crystal
            brain.preferred_model = "openai/gpt-oss-120b"
        ids = _gink_only([brain.preferred_model] + _initial_model_choices())
        await web_chat.set_models([_model_entry(m) for m in ids], brain.preferred_model)

    async def maybe_whats_new():
        """Once after an update: the changelog points since the version this device last ran."""
        from ..services import whats_new
        current = str(getattr(app, "version", "") or "")
        if not current or pref_sync.get("whats_new_done"):
            return
        pref_sync["whats_new_done"] = True
        existed = prefs._path(app).exists()
        last = prefs.load(app).get("last_version_seen", "")
        if last == current:
            return
        prefs.save(app, last_version_seen=current)
        if not last and not existed:
            return                                          # a fresh install: nothing was missed
        items = whats_new.since(whats_new.changelog_text(), last or "", current, limit=3 if last else 1)
        if items:
            await web_chat.show_whats_new(current, [[v, p] for v, p in items])

    async def push_models():
        await web_chat.set_effort(prefs.load(app).get("effort", "medium"))
        await push_prompts()
        asyncio.ensure_future(maybe_whats_new())
        asyncio.create_task(sync_prompts())
        if pref_sync["loop"] is None:
            pref_sync["loop"] = asyncio.ensure_future(_pull_prefs_forever())
        if brain.preferred_model not in _gink_only([brain.preferred_model]):     # an old non-Gink choice: Crystal
            brain.preferred_model = "openai/gpt-oss-120b"
        ids = _gink_only([brain.preferred_model] + _initial_model_choices())
        await web_chat.set_models([_model_entry(m) for m in ids], brain.preferred_model)
        asyncio.create_task(add_own_models())

    # ---- Lock Gink (Settings > Privacy): the DEVICE checks it's you -- Face ID, Touch ID, Optic ID, Windows Hello, the
    # phone's face/fingerprint/PIN, or a fingerprint reader -- and says only yes or no (services/biometric.py).
    lock = {"locked": bool(prefs.load(app).get("app_lock")), "prompting": False, "away": None, "kind": "", "quiet_until": 0.0}

    def lock_after():
        """Seconds away before Gink locks again (None: only when Gink opens)."""
        value = str(prefs.load(app).get("app_lock_after") or "1")
        return None if value == "launch" else float(value if value in ("1", "5", "15", "60") else "1") * 60

    async def lock_kind() -> str:
        if not lock["kind"]:
            lock["kind"] = await biometric.kind(app)
            settings.lock_kind = lock["kind"]
        return lock["kind"]

    async def lock_now(message: str = ""):
        """Cover everything and ask the device straight away (like Apple's apps)."""
        lock["locked"] = True
        try:
            if app.main_window.content is not root_box:
                app.main_window.content = root_box          # the lock lives on the chat page
        except Exception:
            pass
        if viewer.is_open:
            viewer.close()
        await web_chat.app_lock(True, await lock_kind() or "your device", message)
        await unlock()

    async def unlock():
        if not lock["locked"] or lock["prompting"]:
            return
        lock["prompting"] = True
        label = await lock_kind() or "your device"
        await web_chat.app_lock(True, label, busy=True)
        try:
            ok, message = await biometric.authenticate("Unlock Gink", app)
        finally:
            lock["prompting"] = False
        if ok:
            lock.update(locked=False, away=None, quiet_until=time.time() + 3)   # the system sheet took the focus
            await web_chat.app_lock(False)
        else:
            await web_chat.app_lock(True, label, message)

    def went_away(*_args, **_kwargs):
        if lock["prompting"] or lock["locked"] or time.time() < lock["quiet_until"]:
            return
        if lock["away"] is None:
            lock["away"] = time.time()

    def came_back(*_args, **_kwargs):
        away, lock["away"] = lock["away"], None
        if away is None or lock["locked"] or lock["prompting"] or not prefs.load(app).get("app_lock"):
            return
        after = lock_after()
        if after is not None and time.time() - away >= after:
            asyncio.create_task(lock_now())

    async def check_lock_setting(turning_on: bool):
        """Settings > Privacy > Lock Gink: proves it works before it's switched on (and that it's you, to switch it off)."""
        if not await lock_kind():
            return False, biometric.NONE_SET_UP.get(biometric.platform(), biometric.UNAVAILABLE)
        lock["prompting"] = True
        try:
            ok, message = await biometric.authenticate("Turn on Lock Gink" if turning_on else "Turn off Lock Gink", app)
        finally:
            lock["prompting"] = False
            lock["quiet_until"] = time.time() + 3
        return ok, message

    LOCKED_OK = {"unlock", "lock_signout", "page_visibility"}       # all that works while Gink is locked

    # ---- People: faces grouped ON THIS DEVICE (the page runs the face model; this keeps people.json in the app's
    # data folder -- never synced, never sent anywhere). Off until turned on; never in a healthcare workspace.
    people_path = data_dir(app) / "people.json"

    async def people_on() -> bool:
        return bool(prefs.load(app).get("people_on")) and not await in_healthcare_workspace()

    async def people_start():
        await web_chat.people_configure(app.state.base_url.rstrip("/") + "/app/faces/")
        try:
            data = json.loads(people_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        await web_chat.people_load(data, await people_on())

    def people_write(text: str):
        if len(text) > 40_000_000:                     # far beyond 400 small photos: something's wrong, keep the old file
            return
        tmp = people_path.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, people_path)

    async def people_delete_all():
        await web_chat.people_delete_all()
        try:
            people_path.unlink()
        except OSError:
            pass

    def people_photo(path) -> dict:
        """A photo chosen for People, made smaller (1,280 px) as JPEG -- read here, looked at in the page."""
        import base64
        import io
        from PIL import Image, ImageOps
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((1280, 1280))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=88)
        return {"name": os.path.basename(str(path)), "data": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()}

    async def people_pick():
        exts = ["jpg", "jpeg", "png", "webp", "heic", "heif", "bmp", "gif"]
        try:
            paths = await app.main_window.dialog(toga.OpenFileDialog("Add photos to People", file_types=exts, multiple_select=True))
        except Exception as exc:
            return set_voice_status(f"Couldn't open the photo picker ({exc.__class__.__name__}).")
        if not paths:
            return
        paths = list(paths) if isinstance(paths, (list, tuple)) else [paths]
        loop = asyncio.get_running_loop()
        batch = []
        for path in paths[:200]:
            try:
                batch.append(await loop.run_in_executor(None, people_photo, path))
            except Exception:
                continue                                   # not a photo this device can read
            if len(batch) == 4:                            # a few at a time: the page starts while the rest load
                await web_chat.people_add_photos(batch)
                batch = []
        if batch:
            await web_chat.people_add_photos(batch)

    async def handle_composer_event(event: dict):
        kind, value = event.get("type"), event.get("value")
        if kind == "bars" and isinstance(value, dict):    # Android: the status bar takes the page's colour (lock screen too)
            from ..services import android_chrome
            return android_chrome.set_bars(app, value.get("bg"), bool(value.get("dark")))
        if lock["locked"] and kind not in LOCKED_OK:
            return                                     # covered: nothing behind the lock can be used
        if kind == "unlock":
            return await unlock()
        if kind == "lock_signout":
            lock["locked"] = False
            return on_log_out()
        if kind == "page_visibility":
            page_seen["visible"] = value != "hidden"           # notifications: on the device only when not in front
            return went_away() if value == "hidden" else came_back()
        if kind == "people_save" and isinstance(value, str):
            return await asyncio.get_running_loop().run_in_executor(None, people_write, value)
        if kind == "people_pick":
            return await people_pick()
        if kind == "send":
            await send_query(value or "")
        elif kind == "voice_toggle":
            await toggle_voice_assistant()
        elif kind == "draft":
            save_draft(current_session["id"], str(value or ""))
        elif kind == "voice_intro_seen":
            prefs.save(app, voice_intro_seen=True)
        elif kind == "voice_preview" and isinstance(value, dict):
            await preview_voice(value.get("key", ""))
        elif kind == "voice_preview_stop":
            voice_bridge.stop_speaking()
        elif kind == "voice_start":
            await start_voice_session((value or {}).get("voice", ""))
        elif kind == "voice_mute" and isinstance(value, dict):
            voice_session["muted"] = bool(value.get("muted"))
            if voice_session["muted"]:
                audio_engine.stop_listening()
            elif voice_session["active"] and not voice_session["busy"]:
                audio_engine.start_listening()
        elif kind == "voice_end":
            end_voice_session()
        elif kind == "dictate":
            await dictate()
        elif kind == "publish_design" and isinstance(value, dict):          # the code viewer's Publish
            # (not "from ... import ApiClient" here: that would make ApiClient local to this whole function
            # and break the feedback branch below -- caught by test_chat_extras)
            from ..services import api_client as _api
            token = getattr(app, "session_token", None)
            if not token:
                await web_chat.cv_published(error="Sign in to Gink to publish your design.")
            else:
                try:
                    r = await _api.ApiClient(app.state.base_url).publish_site(token, value.get("html", ""), value.get("title", ""))
                    await web_chat.cv_published(url=r.get("url", ""))
                except Exception as exc:
                    await web_chat.cv_published(error=str(exc) or "Publishing didn\u2019t work. Please try again.")
        elif kind == "model" and value:
            brain.preferred_model = value
            prefs.save(app, model=value)                    # remembered, and on every device
            await push_models_only()
            set_voice_status(f"Now using {_model_entry(value)['name']}")
        elif kind == "attach_data" and isinstance(value, dict):
            await add_attachment(lambda: att_svc.load_data_url(value.get("data", ""), value.get("name", "file")))
        elif kind == "attach_file":          # (0.1.173) the web app's: a file handed over as itself -- the apps get data
            pass
        elif kind == "attach_part" and isinstance(value, dict):       # (0.1.175) a big file dropped here, in pieces
            await take_part(value)
        elif kind == "attach_video" and isinstance(value, dict):      # the page took a few frames from a video (0.1.162)
            if value.get("error"):
                set_voice_status(att_svc.video_problem(str(value.get("name") or "That video"), str(value.get("error"))))
                await web_chat.set_attachments([a.chip() for a in pending_attachments])
            else:
                await add_attachment(lambda: att_svc.video_attachment(value.get("name"), value.get("duration"), value.get("frames")))
        elif kind == "remove_attachment" and value is not None:
            idx = int(value)
            if 0 <= idx < len(pending_attachments):
                pending_attachments.pop(idx)
            await web_chat.set_attachments([a.chip() for a in pending_attachments])
        elif kind == "play_video" and isinstance(value, dict) and value.get("id"):
            viewer.show(watch_url(value["id"]), value.get("title") or "Video")
        elif kind == "memory_undo" and isinstance(value, dict):   # "Remembered" -> Undo
            if value.get("replaced"):
                app.memory.add(str(value["replaced"]))     # the old fact takes its place back
            elif value.get("uid"):
                app.memory.forget(str(value["uid"]))
            await web_chat.notify("Undone", "Gink won't remember that.", icon="\u21A9\uFE0F", timeout=2500, nid="mem-auto",
                                  system=False)
        elif kind == "item_done" and value:            # a reminder's notification: Done
            app.task_store.set_done(int(value), True)
            refresh_home()
        elif kind == "item_snooze" and value:          # ... or Snooze 10 min: the same item, again in 10 minutes
            it = app.task_store.get(int(value))
            if it:
                from datetime import datetime as _dt, timedelta as _td
                app.task_store.add(it.kind, it.title, due=_dt.now() + _td(minutes=10))
                app.task_store.set_done(it.id, True)
                await web_chat.notify("Snoozed", f"{it.title} \u2014 again in 10 minutes", icon="\U0001F4A4", timeout=3000,
                                      system=False)
        elif kind == "policy_seen" and value:          # the policy notice's OK: don't show it again for this change
            prefs.save(app, policy_seen=str(value)[:20])
        elif kind == "open_url" and value:
            await open_link(str(value))
        elif kind == "artifact_tab" and isinstance(value, dict) and isinstance(value.get("html"), str):
            await open_artifact_outside(value["html"])                    # an artifact page in the browser (0.1.161)
        elif kind == "agent_answer" and isinstance(value, dict):          # Allow / Don't allow
            fut = agent_answers.get(str(value.get("id")))
            if fut is not None and not fut.done():
                fut.set_result(bool(value.get("ok")))
        elif kind == "update_get" and update_offer.get("url"):
            await open_link(update_offer["url"])
            await web_chat.hide_update()
        elif kind == "update_later" and update_offer.get("version"):
            updates_svc.dismiss(update_state_path, update_offer["version"])
        elif kind == "setting" and isinstance(value, dict):
            await settings.on_setting(value.get("key"), value.get("value"))
        elif kind == "settings_action" and isinstance(value, dict):
            await settings.on_action(value.get("name"), value.get("value"))
        elif kind == "save_code" and isinstance(value, dict):
            code, name = str(value.get("code", "")), os.path.basename(str(value.get("name") or "gink-code.txt"))

            def write_code(dest):
                with open(dest, "w", encoding="utf-8") as f:
                    f.write(code)
            saved = await data_export.save_with_dialog(app, name, [os.path.splitext(name)[1].lstrip(".") or "txt"], write_code)
            if saved:
                set_voice_status(f"Saved to {saved}")
        elif kind in ("file_open", "file_save", "file_thumb") and value:
            await file_action(kind.split("_")[1], str(value))
        elif kind == "make_file" and isinstance(value, dict):
            await make_file_from_page(value)             # an artifact as Word, PDF, Excel or PowerPoint (0.1.170)
        elif kind == "feedback" and isinstance(value, dict):
            token = getattr(app, "session_token", None)
            if token:
                try:
                    await ApiClient(app.state.base_url).feedback(
                        token, value.get("rating", ""), value.get("reason", ""),
                        brain.preferred_model, int(value.get("chars") or 0))
                except Exception:
                    pass                         # feedback must never get in the way
        elif kind in ("task_create", "task_action", "task_open", "tasks_load"):   # scheduled tasks (0.1.161)
            await task_event(kind, value)
        elif kind in ("projects_open", "chat_project") or str(kind or "").startswith("project_"):   # Workspace (0.1.169)
            await project_event(kind, value)
        elif kind == "rename_session" and isinstance(value, dict) and value.get("id"):
            brain.history.set_title(value["id"], value.get("title", ""))
            refresh_sidebar()
        elif kind == "map_problem" and value:               # a vector map fell back to the picture one: why (0.1.166)
            print(f"[Gink] map: {str(value)[:200]}", flush=True)
            try:
                from ..services import error_reports
                error_reports.report(RuntimeError(f"vector map unavailable ({str(value)[:160]})"))
            except Exception:
                pass
        elif kind == "chat_memory_open" and value:           # Chat memory, in the chat's menu (0.1.166)
            await web_chat.show_chat_memory(str(value), brain.history.get_chat_memory(str(value)))
        elif kind == "chat_memory_forget" and isinstance(value, dict) and value.get("id"):
            from ..services import chat_memory
            idx = value.get("index")
            brain.history.set_chat_memory(value["id"], chat_memory.forget(
                brain.history.get_chat_memory(value["id"]), None if idx is None else int(idx)))
        elif kind == "chat_memory_off" and isinstance(value, dict) and value.get("id"):
            from ..services import chat_memory
            mem = brain.history.get_chat_memory(value["id"])
            mem = chat_memory.forget(mem) if value.get("off") else mem     # off: what it kept goes too
            mem["off"] = bool(value.get("off"))
            brain.history.set_chat_memory(value["id"], mem)
        elif kind == "pin_session" and isinstance(value, dict) and value.get("id"):
            brain.history.set_pinned(value["id"], bool(value.get("pinned")))
            refresh_sidebar()
        elif kind == "archive_session" and isinstance(value, dict) and value.get("id"):
            brain.history.set_archived(value["id"], bool(value.get("archived", True)))
            if value.get("archived", True) and value["id"] == current_session["id"]:
                on_select_session(None)                # leave the chat you just archived (like New chat)
            refresh_sidebar()
        elif kind == "share_session" and value:
            await share_chat(str(value))
        elif kind == "export_session" and value:
            await export_chat(str(value))
        elif kind == "branch" and value is not None:
            branch_to_new_chat(int(value))
        elif kind == "read_aloud" and value:
            await voice_bridge.speak(value, voice_key=selected_voice["value"])
        elif kind == "voice_note" and isinstance(value, dict) and value.get("id"):     # a reply as a voice note (0.1.172)
            msg_id = str(value["id"])
            await web_chat._js(f"window.voiceNoteBusy && voiceNoteBusy({json.dumps(msg_id)}, true)")
            raw, mime, why = await voice_bridge.voice_note(str(value.get("text") or ""), selected_voice["value"])
            if raw:
                await web_chat._js(f"window.voiceNoteBusy && voiceNoteBusy({json.dumps(msg_id)}, false)")
                await web_chat.add_voice_note(msg_id, f"data:{mime};base64," + base64.b64encode(raw).decode(), autoplay=True)
            else:
                await web_chat._js(f"window.voiceNoteBusy && voiceNoteBusy({json.dumps(msg_id)}, false, {json.dumps(why)})")
        elif kind == "wake_chip":                      # the "Hey Gink" chip: its settings
            open_settings(panel="voice")
        elif kind == "birth_year" and value:            # the one-time question (accounts without one)
            await answer_birth_year(str(value))
        elif kind == "new_chat":
            on_select_session(None)
        elif kind == "temporary":
            # only on the new-chat screen: the empty chat becomes temporary (or normal again)
            on_select_session(None, temporary=bool(value))
        elif kind == "select_session" and value:
            on_select_session(value)
        elif kind == "delete_session" and value:
            on_delete_session(value)
        elif kind == "open":
            {"settings": open_settings, "tasks": open_tasks, "media": open_media_studio,
             "livetv": open_live_tv, "pro": open_pro, "genie": open_genie}.get(value, lambda: None)()
        elif kind == "live_ask" and isinstance(value, dict) and value.get("data"):   # Live camera: this frame + question
            if value.get("spoken"):                     # asked out loud: answered out loud (0.1.172)
                _voice_msg["reply"] = True
            await add_attachment(lambda: att_svc.load_data_url(value["data"], value.get("name") or "live.jpg"))
            await send_query(str(value.get("question") or "What is this?")[:2000])
        elif kind == "camera":                          # Live can't run here: one photo (the page wrote the request)
            await take_photo(str(value or "ask"))
        elif kind == "voice_message" and isinstance(value, dict):   # hold the mic: a voice message
            await voice_message(str(value.get("action") or ""))
        elif kind == "screen_view" and isinstance(value, dict):     # Live screen view: frames on or off
            screen_view(bool(value.get("on")))
        elif kind == "menu":
            if value == "tasks":
                open_tasks()
            elif value == "media":
                open_media_studio()
            elif value == "news":
                await send_query("What's the news today?")
            elif value == "song":
                await identify_song()
            elif value == "newchat":
                on_select_session(None)
            elif value == "attach":
                await pick_files()
            elif value == "briefing":
                await send_query("Morning briefing")

    # -- Scheduled tasks (0.1.161): the chat's task cards and Settings > Scheduled tasks talk to Gink's server
    # (/tasks); each task's results come into its own chat with the usual sync.
    async def push_tasks():
        token = getattr(app, "session_token", None)
        if not token:
            await web_chat.set_tasks([])
            return None
        try:
            data = await ApiClient(app.state.base_url).tasks(token)
        except Exception:
            return None
        await web_chat.set_tasks(data.get("data") or [])
        return data

    async def sync_soon():
        """A task running now: its result in a minute or so -- sync a few times to show it soon."""
        for wait in (25, 25, 40, 60):
            await asyncio.sleep(wait)
            svc = getattr(app, "_sync_service", None)
            if svc is not None:
                await svc.sync_once()

    async def task_event(kind, value):
        token = getattr(app, "session_token", None)
        api = ApiClient(app.state.base_url)
        if kind == "tasks_load":
            await push_tasks()
        elif kind == "task_create" and isinstance(value, dict):
            source = str(value.get("source") or "")
            if not token:
                await web_chat.task_result(source, None, "Sign in to Gink to schedule tasks.")
                return
            try:
                made = await api.task_create(token, {k: value[k] for k in ("title", "task", "every", "at", "day", "date",
                                                                         "source", "notify_email") if k in value})
            except Exception as exc:
                await web_chat.task_result(source, None, str(exc) or "That didn\u2019t work. Please try again.")
                return
            await web_chat.task_result(source, made)
            svc = getattr(app, "_sync_service", None)
            if svc is not None:
                svc.changed()                          # its chat comes with the next sync
        elif kind == "task_action" and isinstance(value, dict) and token:
            tid, action = str(value.get("id") or ""), value.get("action")
            try:
                if action == "delete":
                    await api.task_delete(token, tid)
                    msg = "Deleted. Its results stay in its chat."
                elif action == "run":
                    await api.task_run(token, tid)
                    asyncio.create_task(sync_soon())
                    msg = "Running now \u2014 the result will be in its chat in a minute."
                elif action in ("pause", "resume"):
                    await api.task_update(token, tid, {"enabled": action == "resume"})
                    msg = "Paused." if action == "pause" else "Resumed."
                else:
                    return
            except Exception as exc:
                msg = str(exc) or "That didn\u2019t work. Please try again."
            await web_chat.notify("Scheduled task", msg, icon="\u23f0", timeout=3500, nid="task-action", system=False)
            await push_tasks()
        elif kind == "task_open" and isinstance(value, dict):
            chat = str(value.get("chat_id") or "")
            svc = getattr(app, "_sync_service", None)
            if chat and chat not in brain.history.get_meta() and svc is not None:
                await svc.sync_once()                  # its chat (made by the server) comes with a sync
            if chat in brain.history.get_meta():
                on_select_session(chat)
            else:
                await web_chat.notify("Scheduled task", "Its chat isn\u2019t on this device yet \u2014 it appears with the next sync.",
                                      icon="\u23f0", timeout=4000, nid="task-action", system=False)

    async def add_attachment(loader):
        """Runs a file loader off the UI thread, then shows its chip."""
        if len(pending_attachments) >= 6:
            set_voice_status("You can attach up to 6 files at a time.")
            await web_chat.set_attachments([a.chip() for a in pending_attachments])
            return
        try:
            att = await asyncio.get_event_loop().run_in_executor(None, loader)
            pending_attachments.append(att)
            set_voice_status("")
        except att_svc.AttachmentError as exc:
            set_voice_status(str(exc))
        except Exception as exc:
            set_voice_status(f"Couldn't attach that file ({exc.__class__.__name__}).")
        await web_chat.set_attachments([a.chip() for a in pending_attachments])

    dropped = {}                                             # a big file arriving from the page in pieces (0.1.175)

    def dropped_folder() -> str:
        """Where big dropped files are kept on this device (the app's cache; a day later they're cleared)."""
        try:
            base = str(app.paths.cache)
        except Exception:
            base = tempfile.gettempdir()
        folder = os.path.join(base, "dropped")
        os.makedirs(folder, exist_ok=True)
        for old in os.listdir(folder):
            here = os.path.join(folder, old)
            try:
                if time.time() - os.path.getmtime(here) > 86400:
                    shutil.rmtree(here) if os.path.isdir(here) else os.remove(here)
            except OSError:
                pass
        return folder

    async def take_part(v: dict):
        """A piece of a big file dropped on the window (0.1.175): written to the device in order; when the last one is
        here, it's read like a file picked with + (any size: services/big_files.py)."""
        key = str(v.get("id") or "")[:40]
        name = os.path.basename(str(v.get("name") or "file").replace("\\", "/"))[:120] or "file"
        got = dropped.get(key)
        try:
            size, offset = int(v.get("size") or 0), int(v.get("offset") or 0)
        except (TypeError, ValueError):
            return
        if v.get("error") or v.get("cancel"):
            if got:
                dropped.pop(key, None)
                shutil.rmtree(os.path.dirname(got["path"]), ignore_errors=True)
            if v.get("error"):
                set_voice_status(f"Gink couldn't open {name} here.")
            return
        if got is None:
            if offset:
                return                                       # a piece of a file that was given up on
            folder = dropped_folder()
            if shutil.disk_usage(folder).free - size < 512 * 1024 * 1024:
                set_voice_status(f"There isn't room on this device for {name}.")
                await web_chat.set_attachments([a.chip() for a in pending_attachments])
                return
            safe = re.sub(r"[^\w.() -]", "_", name).rstrip(". ") or "file"
            own = os.path.join(folder, re.sub(r"\W", "", key) or "drop")      # each dropped file in a folder of its own
            os.makedirs(own, exist_ok=True)
            got = dropped[key] = {"path": os.path.join(own, safe + ".part"), "size": size, "at": 0, "name": safe}
            open(got["path"], "wb").close()
        if offset != got["at"]:
            return
        import base64 as _b64
        data = _b64.b64decode(str(v.get("data") or ""))
        with open(got["path"], "ab") as f:
            f.write(data)
        got["at"] += len(data)
        if got["at"] >= got["size"] or v.get("last"):
            dropped.pop(key, None)
            path = got["path"]
            final = os.path.join(os.path.dirname(path), got["name"])
            try:
                os.replace(path, final)                       # its own name: what Gink and the chip show
                path = final
            except OSError:
                pass
            await add_attachment(lambda: att_svc.load_path(path))

    async def take_photo(mode: str = "ask"):
        """Camera where Live can't run in this window: the system camera takes one photo, attached like any picture
        (the page has already written the automatic request into the message box)."""
        camera = getattr(app, "camera", None)
        try:
            if camera is None:
                raise NotImplementedError
            if not camera.has_permission:
                await camera.request_permission()
            if not camera.has_permission:
                set_voice_status("Gink isn't allowed to use the camera. Allow it in your device's settings, or attach a photo instead.")
                return
            photo = await camera.take_photo()
        except NotImplementedError:
            set_voice_status("The camera isn't available in this app on this device yet \u2014 choose a photo instead.")
            return await pick_files()
        except PermissionError:
            set_voice_status("Gink isn't allowed to use the camera. Allow it in your device's settings, or attach a photo instead.")
            return
        except Exception as exc:
            set_voice_status(f"The camera didn't open ({exc.__class__.__name__}) \u2014 choose a photo instead.")
            return await pick_files()
        if photo is None:                                    # cancelled
            return

        def load():
            import tempfile
            fd, path = tempfile.mkstemp(prefix="gink-photo-", suffix=".png")
            os.close(fd)
            try:
                photo.save(path)
                return att_svc.load_path(path)
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
        await add_attachment(load)

    async def hand_video(path: str):
        """A video from the file picker: the chat page takes its frames (the browser engine plays it), then sends
        them back as attach_video. Bigger ones: dragging them into the message box has no size limit."""
        name = os.path.basename(path)
        try:
            size = os.path.getsize(path)
        except OSError:
            size = -1
        if size < 0 or size > att_svc.MAX_VIDEO_HANDOVER:
            set_voice_status(f"{name} is over {att_svc.MAX_VIDEO_HANDOVER // (1024 * 1024)} MB: drag it into the message box "
                             "instead, or pick a shorter clip." if size > 0 else f"Couldn't open {name}.")
            return
        ext = os.path.splitext(name.lower())[1].lstrip(".")
        mime = {"mov": "video/quicktime", "m4v": "video/mp4", "3gp": "video/3gpp", "avi": "video/x-msvideo",
                "mkv": "video/x-matroska"}.get(ext, f"video/{ext or 'mp4'}")
        def read_all():
            with open(path, "rb") as f:
                return f.read()
        raw = await asyncio.get_event_loop().run_in_executor(None, read_all)
        import base64 as _b64
        await web_chat.video_from_data(f"data:{mime};base64," + _b64.b64encode(raw).decode("ascii"), name)

    # -- the Workspace's projects (0.1.169): the page draws them (ui/projects_page.py), app.projects keeps them and
    # syncs them; a chat belongs to one through brain.history.set_project, and its AI reads the project
    # (services/groq_worker.py: projects.context_messages)
    def _project_view(p: dict) -> dict:
        from ..services import projects as _pj
        chats = [c for c in brain.history.chats_in_project(p["id"]) if not c.get("archived")]
        return dict(_pj.summary(p), id=p["id"], updated=p.get("updated"),
                    chats=[{"id": c["id"], "title": c["title"], "when": c["when"]} for c in chats])

    def push_projects():
        store = getattr(app, "projects", None)
        try:
            items = [_project_view(p) for p in store.list()] if store is not None else []
        except Exception as exc:
            print(f"[Gink] projects: {type(exc).__name__}", flush=True)
            items = []
        asyncio.create_task(web_chat.set_projects(items))

    def push_chat_project(session_id):
        store = getattr(app, "projects", None)
        pid = brain.history.get_project(session_id) if session_id and store is not None else ""
        p = store.get(pid) if pid else None
        asyncio.create_task(web_chat.set_chat_project({"id": p["id"], "name": p["name"], "kind": p["kind"]} if p else None))

    async def project_toast(text: str, kind: str = "ok"):
        try:
            await web_chat.settings_toast(text, kind)
        except Exception:
            set_voice_status(text)

    async def project_add(pid: str, loader, name: str = ""):
        """A file for the project: read like an attachment (PDF, Word, Excel...), off the UI thread, then kept."""
        try:
            att = await asyncio.get_event_loop().run_in_executor(None, loader)
        except att_svc.AttachmentError as exc:
            return await project_toast(str(exc), "err")
        except Exception as exc:
            return await project_toast(f"Couldn't read {name or 'that file'} ({exc.__class__.__name__}).", "err")
        if getattr(att, "kind", "") != "text" or not (att.text or "").strip():
            return await project_toast(f"{att.name}: a project keeps documents and text. Photos and videos go in a chat.", "err")
        try:
            app.projects.add_file(pid, att.name, att.text)
        except ValueError as exc:
            return await project_toast(str(exc), "err")
        push_projects()
        await project_toast(f"Added {att.name} to the project.")

    async def project_pick_files(pid: str):
        exts = sorted(e.lstrip(".") for e in att_svc.TEXT_EXT | att_svc.DOC_EXT)
        try:
            paths = await app.main_window.dialog(toga.OpenFileDialog("Add files to the project", file_types=exts,
                                                                     multiple_select=True))
        except AttributeError:
            try:
                paths = await app.main_window.open_file_dialog("Add files to the project", file_types=exts, multiple_select=True)
            except Exception:
                paths = None
        except NotImplementedError:              # phones: the page's own picker, or "Add text"
            await web_chat._js("window.projectsPickFiles && projectsPickFiles()")
            return
        except Exception as exc:
            return await project_toast(f"Couldn't open the file picker ({exc.__class__.__name__}).", "err")
        for path in ([paths] if paths and not isinstance(paths, (list, tuple)) else (paths or [])):
            await project_add(pid, lambda p=path: att_svc.load_path(p), os.path.basename(str(path)))

    def start_project_chat(pid: str, text: str = ""):
        """A new chat in the project: it belongs to it from its first message (and its AI reads the project)."""
        if not app.projects.get(pid):
            return
        on_select_session(None)
        sid = current_session["id"]
        brain.history.set_project(sid, pid)
        push_chat_project(sid)
        if not text.strip():
            return
        loading = current_session.get("loading")

        async def ask():                                   # once the new chat is on screen, then the question
            if loading is not None:
                try:
                    await loading
                except Exception:
                    pass
            if current_session["id"] == sid:
                await send_query(text)
        asyncio.create_task(ask())

    async def project_event(kind: str, value):
        store = getattr(app, "projects", None)
        if store is None:
            return
        v = value if isinstance(value, dict) else {}
        pid = str(v.get("id") or "")
        if kind == "projects_open":
            return push_projects()
        if kind == "project_create":
            try:
                made = store.create(str(v.get("name") or ""), str(v.get("kind") or "general"),
                                    None if v.get("instructions") is None else str(v.get("instructions")))
            except ValueError as exc:
                return await project_toast(str(exc), "err")
            push_projects()
            return await web_chat.project_created(made["id"])
        if kind == "chat_project" and pid:
            brain.history.set_project(pid, str(v.get("project") or ""))
            refresh_sidebar()
            push_projects()
            if pid == current_session["id"]:
                push_chat_project(pid)
            return
        if not pid or not store.get(pid):
            return await project_toast("That project isn't here any more.", "err")
        if kind == "project_update":
            try:
                store.update(pid, name=v.get("name"), kind=v.get("kind"), instructions=v.get("instructions"),
                             pinned=None if v.get("pinned") is None else bool(v.get("pinned")))
            except ValueError as exc:
                await project_toast(str(exc), "err")
            push_projects()
            push_chat_project(current_session["id"])
        elif kind == "project_delete":
            kept = brain.history.clear_project(pid)            # its chats stay, back in Recents
            store.delete(pid)
            push_projects()
            refresh_sidebar()
            push_chat_project(current_session["id"])
            await project_toast("Project deleted." + (f" Its {kept} chat{'s' if kept != 1 else ''} stayed, in Recents." if kept else ""))
        elif kind == "project_files_add":
            await project_pick_files(pid)
        elif kind == "project_file_data" and v.get("data"):
            name = str(v.get("name") or "file")
            await project_add(pid, lambda: att_svc.load_data_url(str(v["data"]), name), name)
        elif kind == "project_text_add":
            try:
                store.add_file(pid, str(v.get("name") or "Notes.md"), str(v.get("text") or ""))
            except ValueError as exc:
                return await project_toast(str(exc), "err")
            push_projects()
        elif kind == "project_file_remove":
            store.remove_file(pid, str(v.get("name") or ""))
            push_projects()
        elif kind == "project_file_view":
            name = str(v.get("name") or "")
            await web_chat.show_project_file(pid, name, store.file_text(pid, name) or "")
        elif kind == "project_chat":
            start_project_chat(pid, str(v.get("text") or ""))

    async def pick_files():
        exts = None                       # (0.1.175) any file, any size: a big one is read in pieces where it is
        paths = None
        try:
            paths = await app.main_window.dialog(toga.OpenFileDialog(
                "Attach photos, videos or files", file_types=exts, multiple_select=True))
        except AttributeError:
            try:   # older Toga
                paths = await app.main_window.open_file_dialog(
                    "Attach photos, videos or files", file_types=exts, multiple_select=True)
            except Exception:
                paths = None
        except NotImplementedError:
            set_voice_status("Picking files isn't supported on this device yet — on a computer you can "
                             "also paste or drag files into the message box.")
            return
        except Exception as exc:
            set_voice_status(f"Couldn't open the file picker ({exc.__class__.__name__}).")
            return
        if not paths:
            return
        if not isinstance(paths, (list, tuple)):
            paths = [paths]
        for path in paths:
            if os.path.splitext(str(path).lower())[1] in att_svc.VIDEO_EXT:
                await hand_video(str(path))
            else:
                await add_attachment(lambda p=path: att_svc.load_path(p))

    async def run_auto_briefing():
        """Once a day at the briefing time (Settings), in its own new chat."""
        p = prefs.load(app)
        prefs.save(app, briefing_last_date=datetime.date.today().isoformat())
        on_select_session(None)
        sid, view = current_session["id"], _ChatView(current_session["id"])   # its own chat, even if they move on
        await asyncio.sleep(0.6)
        md, spoken_text = await make_briefing()
        await view.add_user_message("\u2600\ufe0f Morning briefing")
        brain.history.save_message(sid, "user", "\u2600\ufe0f Morning briefing")
        await view.add_complete_assistant_message(_new_message_id(), md)
        brain.history.save_message(sid, "assistant", md)
        refresh_sidebar()
        if p.get("briefing_speak", True):
            await voice_bridge.speak(spoken_text, voice_key=selected_voice["value"])

    async def briefing_loop():
        await asyncio.sleep(5)
        while getattr(app, "_main_screen_token", None) is screen_token:
            try:
                if not _sending["value"] and briefing.is_due(prefs.load(app)):
                    await run_auto_briefing()
            except Exception:
                pass
            await asyncio.sleep(30)

    # -- sync across devices ---------------------------------------------
    old_sync = getattr(app, "_sync_service", None)
    if old_sync is not None:
        old_sync.stop()

    def on_sync_status(text: str):
        offline = text.startswith("Offline")
        if offline != getattr(app, "_offline", False):          # the connection line (0.1.173): offline / back online
            app._offline = offline
            asyncio.create_task(web_chat.set_connection("offline" if offline else "online"))
        if text == "Synced":
            text = "Synced \u2713"
        asyncio.create_task(web_chat.set_sync_status(text))

    # an answer that waits for the connection says so on the connection line (0.1.173, groq_worker._pick_up)
    brain.on_connection = lambda state: asyncio.ensure_future(web_chat.set_connection(state))

    def on_remote_change(counts: dict):
        refresh_sidebar()
        refresh_home()
        if counts.get("projects") or counts.get("chats"):
            push_projects()
            push_chat_project(current_session["id"])
        if counts.get("chats") and not _sending["value"]:
            asyncio.create_task(load_session(current_session["id"]))
        for news in brain.history.pop_task_news():          # a scheduled task's new result (0.1.161)
            asyncio.create_task(task_news(news))

    async def task_news(news: dict):
        if not prefs.load(app).get("notify_tasks", True):   # Settings > Notifications > Scheduled task results (0.1.167)
            return                                          # (the result is in the task's chat either way)
        body = re.sub(r"^\*\*\u23f0[^\n]*\n+", "", news.get("text") or "")      # without its "Morning news . time" line
        preview = " ".join(re.sub(r"[*#>`_]+", " ", body).split())
        preview = preview[:140] + ("\u2026" if len(preview) > 140 else "")
        if news.get("id") == current_session["id"]:         # the chat on screen: the result is showing -- on the device
            device_notification(news.get("title") or "Scheduled task", preview or "A new result is ready.", "task-" + news["id"])
            return                                          # only if Gink isn't in front
        await web_chat.notify(news.get("title") or "Scheduled task", preview or "A new result is ready.", icon="\u23f0",
                              timeout=12000, nid="task-" + news["id"],
                              actions=[{"label": "Open", "emit": "select_session", "value": news["id"], "primary": True}])

    sync_service = SyncService(
        data_dir(app) / "sync_state.json", base_url_fn=lambda: app.state.base_url,
        token_fn=lambda: getattr(app, "session_token", None), email=email,
        history=brain.history, items=app.task_store, memory=app.memory,
        on_status=on_sync_status, on_remote_change=on_remote_change,
    )
    app._sync_service = sync_service
    brain.history.on_change = sync_service.changed
    app.memory.on_change = sync_service.changed
    if getattr(app, "projects", None) is not None:             # the Workspace's projects (0.1.169), on every device
        sync_service.projects = app.projects
        app.projects.on_change = sync_service.changed
        brain.projects = app.projects                          # a project's chat reads it (groq_worker)
    brain.memory_provider = app.memory.as_prompt

    # -- Gink Cloud: AI goes through YOUR server (no key in the app) --------
    # On for every real user (a release build has no GROQ_API_KEY). On your
    # Mac, .env has a key for development; GINK_CLOUD_AI=1 tests the real path.
    def connect_cloud_ai():
        token = getattr(app, "session_token", None)
        want = os.environ.get("GINK_CLOUD_AI", "").strip() == "1" or not os.environ.get("GROQ_API_KEY", "").strip()
        if want and token and brain.use_cloud(app.state.base_url, token):
            app.task_agent.api_key = token
            app.task_agent.base_url = app.state.base_url.rstrip("/") + "/ai/openai/v1/chat/completions"
            return True
        return False

    connect_cloud_ai()
    # natural voices (Google Gemini TTS) come from your server, like the AI itself
    voice_bridge.cloud["base_url_fn"] = lambda: app.state.base_url
    voice_bridge.cloud["token_fn"] = lambda: getattr(app, "session_token", None)

    # -- files & images Gink makes (file_maker.py / image_service.py) -------
    files_dir = str(data_dir(app) / "files")
    from ..services.image_service import ImageService
    images = ImageService(files_dir, lambda: app.state.base_url, lambda: getattr(app, "session_token", None))
    from ..services import song_recognition as _songs      # phones recognise songs through the server
    _songs.server["fn"] = lambda: (app.state.base_url, getattr(app, "session_token", None))
    app.image_service = images
    app.task_runner.files_dir = files_dir
    brain.files_dir = files_dir                          # files Gink changes in a chat land here too (0.1.170)
    app.task_runner.see_picture = brain.see_picture       # read_file on a picture: what it shows

    async def make_image(prompt, aspect):
        try:
            return await images.create(prompt, aspect)
        except ApiError as exc:
            raise RuntimeError(str(exc))
    app.task_runner.image_maker = make_image

    async def research(query):
        """web_search through the Gink server (real search + sources). None -> the tool's old lookup."""
        token = getattr(app, "session_token", None)
        if not token:
            return None
        import httpx
        async with httpx.AsyncClient(timeout=httpx.Timeout(90, connect=15)) as client:
            r = await client.post(app.state.base_url.rstrip("/") + "/web/search", json={"query": query},
                                  headers={"Authorization": f"Bearer {token}"})
        if r.status_code == 200:
            j = r.json()
            return {"ok": True, "answer": j.get("answer", ""), "sources": j.get("sources", [])}
        if r.status_code == 429:                                   # today's searches are used up: say so
            try:
                return {"ok": False, "message": r.json()["error"]["message"]}
            except Exception:
                return None
        return None
    app.task_runner.web_researcher = research

    async def open_link(url):
        """read_link through the Gink server: it opens the link (a page, a PDF, a post, a reel) and looks at its picture.
        None -> opened on this device instead."""
        token = getattr(app, "session_token", None)
        if not token:
            return None
        import httpx
        async with httpx.AsyncClient(timeout=httpx.Timeout(70, connect=15)) as client:
            r = await client.post(app.state.base_url.rstrip("/") + "/links/read", json={"url": url},
                                  headers={"Authorization": f"Bearer {token}"})
        if r.status_code == 200:
            return {"ok": True, "link": r.json().get("for_ai", "")}
        if r.status_code in (403, 429):                            # turned off, or many links just now: say so
            try:
                return {"ok": False, "message": r.json()["error"]["message"]}
            except Exception:
                return None
        return None
    app.task_runner.link_reader = open_link

    async def site_builder(action, prompt="", instruction="", site_id=None):
        """Websites through the Gink server ("make me a website for...")."""
        from ..services.api_client import ApiClient
        token = getattr(app, "session_token", None)
        if not token:
            raise RuntimeError("sign in to Gink first")
        api = ApiClient(app.state.base_url)
        if action == "create":
            return await api.create_site(token, prompt)
        if not site_id:
            mine = await api.sites(token)
            if not mine:
                raise RuntimeError("you don't have a website yet \u2014 ask me to make one")
            site_id = mine[0]["id"]                     # the most recently changed
        return await api.edit_site(token, site_id, instruction)
    app.task_runner.site_builder = site_builder

    async def connected(path, payload):
        """Connected Apps actions through the Gink server (Settings > Connected apps)."""
        from ..services.api_client import ApiClient
        token = getattr(app, "session_token", None)
        if not token:
            raise RuntimeError("sign in to Gink first")
        if path == "calendar/create":
            try:
                from tzlocal import get_localzone_name
                payload.setdefault("timezone", get_localzone_name())
            except Exception:
                payload.setdefault("timezone", "UTC")
        return await ApiClient(app.state.base_url).connected_call(token, path, payload)
    app.task_runner.connected = connected

    def file_path(name: str) -> str:
        path = os.path.join(files_dir, os.path.basename(name or ""))
        return path if os.path.isfile(path) else ""

    def open_local_file(path: str) -> bool:
        """Open a file in its normal app (Preview, Word, Excel...)."""
        import subprocess
        import sys as _sys
        try:
            if _sys.platform == "darwin":
                subprocess.Popen(["open", path])
            elif _sys.platform.startswith("win"):
                os.startfile(path)                                  # noqa -- Windows only
            elif not getattr(_sys, "getandroidapilevel", None):
                subprocess.Popen(["xdg-open", path])
            else:
                return False
            return True
        except Exception:
            return False

    async def file_action(kind: str, name: str):
        path = file_path(name)
        if not path:
            set_voice_status("That file isn't on this device any more.")
            return
        if kind == "thumb":
            try:
                thumb = await asyncio.get_event_loop().run_in_executor(None, images.thumb_data_url, name)
                await web_chat.set_file_thumb(name, thumb)
            except Exception:
                pass
        elif kind == "open":
            if not open_local_file(path):
                await file_action("save", name)                     # phones: let the user save it somewhere
        elif kind == "save":
            import shutil
            saved = await data_export.save_with_dialog(app, os.path.basename(path), [os.path.splitext(path)[1].lstrip(".")],
                                                       lambda dest: shutil.copyfile(path, dest))
            if saved:
                set_voice_status(f"Saved to {saved}")

    app.gink_file_action = file_action          # Media Studio uses the same Open / Save as

    async def make_file_from_page(value: dict):
        """An artifact as a file in another format (the viewer's "Download as Word / PDF / Excel / PowerPoint"):
        made here, kept in Gink's files, then saved where the person chooses."""
        from ..services import file_maker
        fmt = str(value.get("format") or "").lower()
        title = str(value.get("title") or "Gink file")[:100]
        rows = value.get("rows") if isinstance(value.get("rows"), list) else None
        try:
            made = await asyncio.get_running_loop().run_in_executor(
                None, file_maker.make_file, files_dir, fmt, title, str(value.get("content") or ""), rows)
        except file_maker.FileMakerError as exc:
            set_voice_status(str(exc))
            return
        except Exception as exc:
            set_voice_status(f"Couldn't make the file ({type(exc).__name__}).")
            return
        await file_action("save", made.name)
    brain.city_fn = lambda: prefs.city(app)

    screen_token = object()
    app._main_screen_token = screen_token

    def clear_all_chats() -> int:
        sessions = brain.history.get_all_sessions()
        for sid in list(sessions):
            brain.history.clear_history(sid)
        on_select_session(None)
        refresh_sidebar()
        return len([1 for p in sessions.values() if p.get("messages")])

    async def brief_now():
        await web_chat._js("closeSettings()")
        await send_query("Morning briefing")

    # -- profile (Settings -> Account) + Instructions for Gink (Memory) ------
    from ..services.profile import ProfileStore
    from ..services.profile import profile_path
    app.profile = ProfileStore(profile_path(app, email))
    sync_service.profile = app.profile

    def push_user():
        prof = app.profile.get()
        shown = prof.get("full_name") or user_display_name
        asyncio.create_task(web_chat.set_user(shown, prof.get("photo", ""), app.profile.call_name(user_display_name)))

    def on_profile_change():
        push_user()
        sync_service.changed()
    app.profile.on_change = on_profile_change

    settings = SettingsController(
        app, web_chat, brain, selected_voice, audio_engine, email=email, display_name=user_display_name,
        models_fn=lambda: [_model_entry(m) for m in _gink_only([brain.preferred_model] + _initial_model_choices()
                                                                   + list(getattr(brain, "active_models", None) or []))],
        # these three are defined further down -> looked up when used
        push_models=push_models, open_pro=open_pro, on_log_out=lambda: on_log_out(),
        refresh_sidebar=lambda: refresh_sidebar(), clear_all_chats=clear_all_chats, brief_now=brief_now,
        sync_fn=lambda: sync_service.sync_once(), open_url=lambda u: open_external(u),
    )
    settings.on_profile_change = push_user
    settings.on_tasks = web_chat.set_tasks                      # Settings > Scheduled tasks -> the chat's task cards

    async def open_task_chat(chat_id: str):
        await task_event("task_open", {"chat_id": chat_id})
    settings.on_open_chat = open_task_chat
    settings.on_task_ran = lambda: asyncio.create_task(sync_soon())
    settings.lock_check = check_lock_setting               # Lock Gink: the device proves it works first

    async def people_change(on: bool):
        await web_chat.people_set_on(on and not await in_healthcare_workspace())
    settings.on_people_change = people_change
    settings.on_people_delete = people_delete_all

    # Settings > Privacy > "Delete chats automatically" (0.1.167): now, at start, and every few hours
    def auto_delete_now() -> int:
        days = str(prefs.load(app).get("auto_delete") or "never")
        if not days.isdigit():
            return 0
        n = brain.history.delete_older_than(int(days), keep={current_session["id"]})    # never the chat on screen
        if n:
            refresh_sidebar()
        return n
    settings.on_auto_delete = auto_delete_now

    async def auto_delete_loop():
        await asyncio.sleep(20)
        while getattr(app, "_main_screen_token", None) is screen_token:
            try:
                auto_delete_now()
            except Exception:
                pass
            await asyncio.sleep(6 * 3600)
    asyncio.create_task(auto_delete_loop())

    async def sync_again() -> bool:                         # Settings > Sync > "Sync everything again"
        return await sync_service.sync_again()
    settings.on_sync_again = sync_again

    async def open_last_chat():                             # Settings > General > "Open Gink with: My last chat"
        await asyncio.sleep(0.8)
        if prefs.load(app).get("open_with") != "last" or brain.history.count_messages(current_session["id"]):
            return
        last = brain.history.latest_session()
        if last and last != current_session["id"]:
            on_select_session(last)
    asyncio.create_task(open_last_chat())

    # -- "Hey Gink" wake word (services/wake_word.py + ui/wake_ui.py) ---------
    from ..services import wake_word
    from ..services.platform_utils import is_android as _is_android, is_mobile as _is_mobile
    from ..services import wake_status as _wake_status
    wake = {"listener": None, "status": "Off", "busy": False, "downloading": False, "progress": None,
            "background": None}           # Android: {"on": bool, "error": str} while background listening is wanted
    _loop = asyncio.get_event_loop()

    def wake_state() -> dict:
        """What the composer's "Hey Gink" chip shows (services/wake_status.py)."""
        return _wake_status.describe(
            enabled=bool(prefs.load(app).get("wake_enabled")), supported=not _is_mobile() or _is_android(),
            listener=wake["listener"], downloading=wake["downloading"], progress=wake["progress"],
            busy=wake["busy"], status=wake["status"], device="phone" if _is_android() else "computer",
            background=wake["background"])

    def wake_status() -> str:
        """The longer line in Settings > Voice."""
        if _is_mobile() and not _is_android():
            return "Not available on iPhone yet"
        if not prefs.load(app).get("wake_enabled"):
            return "Off"
        lst = wake["listener"]
        st = wake_state()
        if st["state"] in ("ready", "paused") and lst is not None:
            heard = getattr(lst.engine, "last_heard", "")
            extra = f" \u00b7 woke {lst.detections}\u00d7" if lst.detections else ""
            extra += f" \u00b7 last heard \u201c{heard}\u201d" if heard else ""
            return f"Listening for \u201cHey Gink\u201d \u00b7 {lst.engine.name}{extra}"
        return st["detail"].replace(" \u2014 click to open Voice settings", "")

    _chip_shown = {"value": None}

    async def push_wake_chip(force: bool = False):
        st = wake_state()
        key = (st["state"], st["label"], st["detail"])
        if force or key != _chip_shown["value"]:
            _chip_shown["value"] = key
            await web_chat.wake_chip(st["state"], st["label"], st["detail"])

    def pause_wake():
        if wake["listener"] is not None:
            wake["listener"].pause()

    async def take_mic():
        """Before Gink uses the microphone: the wake listener must have really let go
        of it (two input streams at once = macOS AUHAL -10863 errors)."""
        lst = wake["listener"]
        if lst is not None:
            lst.pause()
            await asyncio.get_event_loop().run_in_executor(None, lambda: lst.pause(wait=True))
            await asyncio.sleep(0.05)                       # let CoreAudio settle

    def resume_wake():
        lst = wake["listener"]
        if lst is not None and not voice_session["active"] and not wake["busy"] and not audio_engine._is_listening:
            lst.resume()

    async def wake_watchdog():
        """Hey Gink must come back by itself: if listening has been paused for 20 s with nothing using the
        microphone (a turn that ended in an error left it paused), or its thread died, start it again."""
        paused_since = None
        while app._main_screen_token is not None:
            await asyncio.sleep(5)
            lst = wake["listener"]
            if lst is None or not prefs.load(app).get("wake_enabled"):
                paused_since = None
                continue
            idle = not voice_session["active"] and not wake["busy"] and not audio_engine._is_listening
            await push_wake_chip()                            # e.g. "Hey Gink can't hear you" (a silent microphone)
            if not lst.running and idle:                      # the listening thread stopped (mic error...)
                wake["listener"] = None
                await configure_wake()
                paused_since = None
            elif lst.paused and idle:
                paused_since = paused_since or asyncio.get_event_loop().time()
                if asyncio.get_event_loop().time() - paused_since > 20:
                    lst.resume()
                    paused_since = None
                    await push_wake_chip()
            else:
                paused_since = None

    def on_wake_detected():                     # runs on the listener's thread
        _loop.call_soon_threadsafe(lambda: asyncio.ensure_future(wake_turn()))

    def sync_background():
        """Android: the "Hey Gink" foreground service (services/android_fgs.py) runs only while Hey Gink
        is on AND "Keep listening in the background" is on. Started here, while Gink is on screen
        (Android 12+ won't start it from the background)."""
        if not _is_android():
            return
        p = prefs.load(app)
        want = bool(p.get("wake_enabled") and p.get("wake_background"))
        try:
            from ..services import android_fgs
        except Exception as exc:                   # a build without the service: listen while open only
            wake["background"] = {"on": False, "error": f"not in this build ({exc.__class__.__name__})"} if want else None
            return
        if want:
            ok = android_fgs.start()
            wake["background"] = {"on": ok, "error": "" if ok else android_fgs.last_error()}
        else:
            if android_fgs.is_running():
                android_fgs.stop()
            wake["background"] = None

    async def configure_wake():
        """Start / stop listening to match Settings (downloads the offline model once)."""
        lst = wake["listener"]
        short = prefs.load(app).get("wake_short", True) is not False      # also wake on just "Gink"
        wake_word.SHORT["on"] = short
        if _is_android():
            from ..services import android_voice as _av
            _av.SHORT["on"] = short
        sync_background()
        if (not prefs.load(app).get("wake_enabled") or (_is_mobile() and not _is_android())
                or voice_bridge.blocked[0]):              # a parent turned voice off
            if lst is not None:
                lst.stop()
                wake["listener"] = None
            await settings.push()
            return
        if lst is not None and lst.running:
            await settings.push()
            return
        if _is_android():                          # the phone's own recognizer (services/android_voice.py)
            from ..services.android_voice import AndroidWakeListener
            wake["listener"] = AndroidWakeListener(on_wake_detected, language=voice_bridge.listen_language[0])
            wake["listener"].start()
            await settings.push()
            return
        engine, reason = await _loop.run_in_executor(None, wake_word.best_engine, data_dir(app))
        if engine is None and "isn't downloaded" in reason and not wake["downloading"]:
            wake.update(downloading=True, progress=None,
                        status=f"Downloading the offline voice model ({wake_word.MODEL_MB} MB, once)\u2026")
            await settings.push()
            await push_wake_chip()
            try:
                await wake_word.download_model(data_dir(app), on_progress=lambda f: wake.update(progress=f))
            except Exception as exc:
                wake.update(downloading=False, progress=None,
                            status=f"Couldn't download the voice model ({exc.__class__.__name__}) \u2014 check your connection and switch it on again")
                await settings.push()
                await push_wake_chip()
                return
            wake.update(downloading=False, progress=None, status="Off")
            engine, reason = await _loop.run_in_executor(None, wake_word.best_engine, data_dir(app))
        if engine is None:
            wake["status"] = "Can\u2019t listen: " + reason
            await settings.push()
            return
        wake["listener"] = wake_word.WakeWordListener(engine, on_wake_detected)
        wake["listener"].start()
        await settings.push()

    def bring_to_front():
        try:
            app.main_window.show()
        except Exception:
            pass
        try:                                                    # macOS: actually come forward
            from rubicon.objc import ObjCClass
            ObjCClass("NSApplication").sharedApplication.activateIgnoringOtherApps_(True)
        except Exception:
            pass

    def play_chime():
        import subprocess
        import sys as _sys
        try:
            if _sys.platform == "darwin" and os.path.exists("/System/Library/Sounds/Tink.aiff"):
                subprocess.Popen(["afplay", "/System/Library/Sounds/Tink.aiff"])
            elif _sys.platform.startswith("win"):
                import winsound
                winsound.MessageBeep()
        except Exception:
            pass

    async def wake_speak_turn(text: str):
        route = await resolve_reply(text)
        if route is None:
            return
        q = {"queue": None, "started": False}

        def on_level(level: float):
            if not q["started"]:
                q["started"] = True
                asyncio.create_task(web_chat.wake_glow("speaking"))

        def speech(chunk: str):
            if q["queue"] is None:
                q["queue"] = voice_bridge.SpeechQueue(selected_voice["value"], on_level)
            q["queue"].feed(chunk)
        try:
            asked_in = current_session["id"]
            reply = await answer(text, route, spoken=True, speech=speech)
            asyncio.create_task(maybe_auto_title(asked_in, text, reply))
            if reply:
                asyncio.create_task(update_chat_memory(asked_in))
            refresh_sidebar()
            if reply and q["queue"] is None:
                speech(reply)
        finally:
            if q["queue"] is not None:
                q["queue"].finish()
                await q["queue"].wait()

    async def wake_turn():
        """'Hey Gink' heard: glow, listen, answer out loud, then a short follow-up window."""
        if wake["busy"] or voice_session["active"] or _sending["value"]:
            resume_wake()
            return
        wake["busy"] = True
        await push_wake_chip()                        # at once: the chip says Gink heard its name
        p = prefs.load(app)
        try:
            if p.get("wake_front", True):
                bring_to_front()
            play_chime()
            await take_mic()
            await web_chat.wake_glow("listening")
            # "Hey Gink, what's the weather?" said in one go (Android): use the question straight away
            said = getattr(wake["listener"], "heard_after_wake", "") if wake["listener"] is not None else ""
            if wake["listener"] is not None:
                wake["listener"].heard_after_wake = ""
            for turn in range(5):
                text = said if (turn == 0 and said) else await voice_bridge.listen()
                if not text:
                    break
                await web_chat.wake_caption(text)
                await web_chat.wake_glow("thinking")
                await wake_speak_turn(text)
                if not p.get("wake_followup", True):
                    break
                await web_chat.wake_glow("listening")
        except Exception as exc:
            set_voice_status(f"Something went wrong ({exc.__class__.__name__}).")
        finally:
            await web_chat.wake_glow("off")
            wake["busy"] = False
            resume_wake()
            await push_wake_chip()

    async def configure_wake_and_chip():
        await configure_wake()
        await push_wake_chip()

    settings.on_wake_change = configure_wake_and_chip
    settings.wake_status_fn = wake_status
    settings.wake_supported = not _is_mobile() or _is_android()
    settings.wake_android = _is_android()
    app.wake = wake

    running = {"task": None}

    def stop_everything():
        """The green ring: stop the answer being written and the voice reading it (the news reading too)."""
        news_reading["on"] = False
        voice_bridge.stop_speaking()
        task = running.get("task")
        if task is not None and not task.done():
            task.cancel()
        running["task"] = None

    def _on_speaking(on: bool):
        asyncio.create_task(web_chat.set_speaking(on))
        pause_wake() if on else resume_wake()
    voice_bridge.on_speaking = _on_speaking

    VOICE_EVENTS = {"voice_toggle", "voice_start", "dictate", "read_aloud", "voice_preview", "voice_message", "voice_note"}

    async def check_family():
        """Age and parental controls: the one-time birth-year question; and if a parent turned voice
        off, this device doesn't listen or speak either (the server refuses its voice services)."""
        token = getattr(app, "session_token", None)
        if not token:
            return
        from ..services.api_client import ApiClient
        api = ApiClient(app.state.base_url)
        try:
            age = await asyncio.wait_for(api.age(token), timeout=10)
        except Exception:
            return                                     # offline or an older server: ask another time
        if age.get("blocked"):
            return await web_chat.ask_birth_year("Gink is for people 13 and older.", blocked=True)
        if age.get("needed"):
            await web_chat.ask_birth_year()
        try:
            fam = await asyncio.wait_for(api.family(token), timeout=10)
        except Exception:
            return
        off = (fam.get("my_controls") or {}).get("voice") is False
        before = voice_bridge.blocked[0]
        voice_bridge.blocked[0] = "Voice is turned off in your parental controls." if off else ""
        if off and not before:
            voice_bridge.stop_speaking()
            if audio_engine._is_listening:
                audio_engine.stop_listening()
                await web_chat.set_voice_on(False)
        if bool(before) != off:
            await configure_wake()

    async def status_loop():
        while app._main_screen_token is not None:
            await asyncio.sleep(300)
            await check_status()

    async def check_status():
        """Gink's status (/status): a thin bar while something on Gink's side isn't working (every 5 minutes).
        Also: is this account in a healthcare workspace? (the Live camera's patient-privacy reminder)"""
        try:
            care = await in_healthcare_workspace()
            settings.care = care
            await web_chat.set_care_mode(care)
            if care:
                await web_chat.people_set_on(False)      # never in a healthcare workspace
        except Exception:
            pass
        import httpx
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                st = (await client.get(app.state.base_url.rstrip("/") + "/status")).json()
            await web_chat.status_bar(str(st.get("status") or "ok"), str(st.get("message") or ""))
        except Exception:
            pass                                       # offline: the app says so elsewhere

    async def configure_offline_model():
        """The server may name a different offline model for computers (e.g. Gink's own GGUF)."""
        from ..services import local_llm
        from ..services.api_client import ApiClient
        info = await ApiClient(app.state.base_url).app_info()
        om = info.get("offline_model") if isinstance(info, dict) else None
        if isinstance(om, dict):
            local_llm.configure(str(om.get("url") or ""), str(om.get("name") or ""))
        # the policies changed since this device last said OK: a short notice, once (terms + privacy policy promise it)
        updated = str((info or {}).get("policies_updated") or "") if isinstance(info, dict) else ""
        if updated and updated > str(prefs.load(app).get("policy_seen") or ""):
            await web_chat.policy_notice(updated, str(info.get("privacy_url") or ""), str(info.get("terms_url") or ""))

    async def answer_birth_year(year: str):
        from ..services.api_client import ApiClient, ApiError
        token = getattr(app, "session_token", None)
        if not token:
            return
        try:
            await ApiClient(app.state.base_url).set_age(token, year)
        except ApiError as exc:
            msg = str(exc)
            return await web_chat.ask_birth_year(msg, blocked="13 and older" in msg)
        except Exception:
            return await web_chat.ask_birth_year("Couldn\u2019t save that \u2014 check your connection and try again.")
        await web_chat.birth_year_done()
        await check_family()

    async def safe_handle(event: dict):
        """Any unexpected error from one action is reported in the status
        line instead of disappearing as a background-task traceback."""
        try:
            if event.get("type") in VOICE_EVENTS and voice_bridge.blocked[0]:
                set_voice_status(voice_bridge.blocked[0])       # a parent turned voice off
                return
            await handle_composer_event(event)
        except asyncio.CancelledError:
            set_voice_status("Stopped")         # Stop ring -- not an error
        except Exception as exc:
            import traceback
            traceback.print_exc()
            from ..services import error_reports
            error_reports.report(exc)                    # the owner sees it on the dashboard (if allowed)
            set_voice_status(f"Something went wrong ({exc.__class__.__name__}) \u2014 please try again.")
            if _sending["value"] and event.get("type") == "send":
                _sending["value"] = False
                await web_chat.set_busy(False)

    async def composer_loop():
        """Polls the composer a few times a second (Toga's WebView can't
        call Python directly). Stops when this screen is replaced, e.g.
        after logging out and back in."""
        await asyncio.sleep(0.6)            # let the page finish loading
        await settings.apply_appearance()
        await settings.push_page_prefs()            # keyboard prefs + voice list (ui/voice_ui.py)
        if prefs.load(app).get("wake_enabled"):
            asyncio.create_task(configure_wake_and_chip())
        await push_models()
        refresh_home()
        push_user()
        refresh_sidebar()
        ticks = 0
        try:
            from ..services import error_reports
            error_reports.watch_loop(asyncio.get_running_loop())
        except Exception:
            pass
        asyncio.create_task(check_family())          # age question / a parent's voice setting
        asyncio.create_task(configure_offline_model())
        asyncio.create_task(check_status())
        try:                                             # Lock Gink: away from the window, then back
            app.main_window.on_lose_focus = went_away
            app.main_window.on_gain_focus = came_back
            app.main_window.on_hide = went_away
            app.main_window.on_show = came_back
        except Exception:
            pass
        if lock["locked"]:
            asyncio.create_task(lock_now())             # opened locked: ask the device straight away
        asyncio.create_task(web_chat.set_server(app.state.base_url))   # the sources' real logos come from Gink's server
        if screen_view_supported():                                     # Live screen view: this app sends the frames
            asyncio.create_task(web_chat._js("window.GINK_NATIVE_SCREEN = true"))
        asyncio.create_task(people_start())
        asyncio.create_task(lock_kind())                 # Settings > Privacy names it: Face ID, Touch ID, Windows Hello...
        asyncio.create_task(status_loop())
        asyncio.create_task(wake_watchdog())             # Hey Gink comes back by itself if it got stuck
        while getattr(app, "_main_screen_token", None) is screen_token:
            for event in await web_chat.poll():
                if event.get("type") == "stop":
                    stop_everything()
                    continue
                task = asyncio.create_task(safe_handle(event))
                if event.get("type") == "send":
                    running["task"] = task
            ticks += 1
            if ticks % 4000 == 0:               # ~10 min: a parent may have changed the controls
                asyncio.create_task(check_family())
            if ticks % 4 == 0:                  # ~0.6 s: the "Hey Gink" chip follows the listener
                try:
                    await push_wake_chip()
                except Exception:
                    pass
            await asyncio.sleep(0.15)

    asyncio.create_task(composer_loop())
    asyncio.create_task(briefing_loop())
    if getattr(app, "session_token", None):
        asyncio.create_task(sync_service.run())
    else:
        asyncio.create_task(web_chat.set_sync_status("Sign in again to sync"))

    # -- Session sidebar --------------------------------------------------

    def on_select_session(session_id, temporary=False):
        leaving = current_session.get("id")
        if leaving and brain.history.is_temporary(leaving) and leaving != session_id:
            brain.history.forget_temporary(leaving)          # a temporary chat is gone once you leave it
        if session_id is None:
            session_id = brain.history.new_session_id(temporary=temporary)
        asyncio.create_task(web_chat.set_temporary(brain.history.is_temporary(session_id)))
        current_session["id"] = session_id
        brain.session_id = session_id
        current_session["loading"] = asyncio.create_task(load_session(session_id))   # (a project's first message waits)
        refresh_sidebar()

    def on_delete_session(session_id):
        brain.history.clear_history(session_id)
        if session_id == current_session["id"]:
            on_select_session(None)
        else:
            refresh_sidebar()

    def _chat_title(messages) -> str:
        from ..services.md_fences import one_line
        for msg in messages:
            if msg.get("role") == "user":
                return one_line(msg.get("content") or "", 61) or "New conversation"     # never ** or ``` (0.1.166)
        return "New conversation"

    async def open_artifact_outside(html: str):
        """An artifact page in the computer's own browser: saved in Gink's folder (never your files), then opened."""
        import hashlib
        import tempfile
        folder = os.path.join(tempfile.gettempdir(), "gink-artifacts")
        try:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, hashlib.sha1(html.encode("utf-8")).hexdigest()[:12] + ".html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
            done = app.task_runner.device.open_file(path)
            ok, why = done.ok, done.message
        except Exception as exc:
            ok, why = False, str(exc)
        if not ok:
            await web_chat.notify("Couldn\u2019t open it", "Download it instead and open the file. " + (why or ""),
                                  icon="\u26a0\ufe0f", timeout=5000, nid="artifact-tab", system=False)

    async def open_link(url: str):
        low = url.lower()
        if low.startswith("gink://chat/"):                      # briefing: "Continue" a conversation
            sid = url[len("gink://chat/"):]
            if sid in brain.history.get_all_sessions():
                on_select_session(sid)
            return
        if low.startswith("gink://open/"):                      # briefing: "Open" a file you were editing
            from urllib.parse import unquote
            path = os.path.realpath(unquote(url[len("gink://open/"):]))
            home = os.path.realpath(os.path.expanduser("~"))
            if path.startswith(home + os.sep) and os.path.isfile(path):   # only your own files
                app.task_runner.device.open_file(path)
            else:
                set_voice_status("That file isn't available any more.")
            return
        if url.lower().startswith("gink://file/"):
            from urllib.parse import unquote
            await file_action("open", unquote(url[len("gink://file/"):]))
            return
        if url.lower().startswith("gink://pro"):
            open_pro()
            return
        """Link clicked in a reply: web pages open in the viewer beside the
        chat (so a guide can be followed step by step); mailto:, tel: and
        similar go to the right app."""
        if url.lower().startswith(("http://", "https://")) and viewer is not None:
            vid = video_id_from_url(url)
            viewer.show(watch_url(vid) if vid else url, "" if vid else url)
            return
        await open_external(url)

    async def open_external(url: str):
        """Default browser (desktop) or the matching app (phone), off the UI thread."""
        def _open():
            try:
                res = app.task_runner.device.open_url(url)
                if getattr(res, "ok", False):
                    return True
            except Exception:
                pass
            try:
                import webbrowser
                return webbrowser.open(url)
            except Exception:
                return False
        ok = await asyncio.get_event_loop().run_in_executor(None, _open)
        set_voice_status("" if ok else f"Couldn't open {url}")

    def branch_to_new_chat(user_index: int):
        """User message "\u22ef" -> Branch to new chat: copies this chat up to
        and including that message and Gink's reply to it into a new chat,
        then opens it -- so you can take the conversation another way
        without losing the original."""
        session = brain.history.get_all_sessions().get(current_session["id"], {})
        messages = session.get("messages", [])
        user_positions = [i for i, m in enumerate(messages) if m.get("role") == "user"]
        if not 0 <= user_index < len(user_positions):
            set_voice_status("Couldn't find that message to branch from")
            return
        later_users = [p for p in user_positions if p > user_positions[user_index]]
        cut = later_users[0] if later_users else len(messages)
        new_id = brain.history.new_session_id()
        for m in messages[:cut]:
            brain.history.save_message(new_id, m.get("role", "user"), m.get("content", ""))
        on_select_session(new_id)
        set_voice_status("Branched into a new chat")

    async def share_chat(session_id: str):
        """A public, read-only snapshot link of a chat (Settings > Privacy > Shared links)."""
        from ..services.api_client import ApiClient, ApiError
        token = getattr(app, "session_token", None)
        if not token:
            return await web_chat.show_share_link("", "Sign in to Gink to share chats.")
        session = brain.history.get_all_sessions().get(session_id, {})
        msgs = [{"role": m.get("role"), "content": m.get("content")} for m in session.get("messages", [])]
        title = brain.history.get_meta().get(session_id, {}).get("title") or _chat_title(session.get("messages", []))
        try:
            made = await ApiClient(app.state.base_url).share_chat(token, title, msgs)
        except ApiError as exc:
            return await web_chat.show_share_link("", str(exc))
        await web_chat.show_share_link(made["url"], made["title"])

    async def export_chat(session_id: str):
        session = brain.history.get_all_sessions().get(session_id, {})
        msgs = session.get("messages", [])
        if not msgs:
            set_voice_status("That chat is empty.")
            return
        title = brain.history.get_meta().get(session_id, {}).get("title") or _chat_title(msgs)
        text = data_export.chat_markdown(title, msgs)

        def write(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        path = await data_export.save_with_dialog(app, data_export.chat_filename(title), ["md", "txt"], write)
        if path:
            set_voice_status(f"Saved to {path}")

    def refresh_sidebar():
        """Sends the Recents list to the HTML sidebar (newest first)."""
        sessions = brain.history.get_all_sessions()
        rows = [
            (payload.get("timestamp") or datetime.datetime.min, sid, payload.get("messages", []))
            for sid, payload in sessions.items() if payload.get("messages")
        ]
        rows.sort(key=lambda r: r[0], reverse=True)
        meta = brain.history.get_meta()
        import calendar as _cal

        def _when(ts) -> int:                     # history keeps UTC times; the page groups by day (Today, Yesterday...)
            try:
                return int(_cal.timegm(ts.timetuple()) * 1000) if ts and ts.year > 1 else 0
            except Exception:
                return 0
        from ..services.md_fences import one_line
        items = [{"id": sid, "title": one_line(meta.get(sid, {}).get("title") or "", 61) or _chat_title(msgs),
                  "pinned": meta.get(sid, {}).get("pinned", False), "current": sid == current_session["id"], "when": _when(_ts),
                  "project": meta.get(sid, {}).get("project", "")}
                 for _ts, sid, msgs in rows
                 if not meta.get(sid, {}).get("archived") or sid == current_session["id"]]   # archived: not in Recents
        asyncio.create_task(web_chat.set_sessions(items))
    settings.on_history_changed = refresh_sidebar

    def on_log_out(widget=None):
        # Lives in Settings now (removed from the main screen header).
        audio_engine.stop_listening()
        if getattr(app, "wake", None) and app.wake.get("listener") is not None:
            app.wake["listener"].stop()
        if _is_android():                      # no background listening for a signed-out Gink
            try:
                from ..services import android_fgs
                android_fgs.stop()
            except Exception:
                pass
        app._main_screen_token = None          # stops this screen's composer loop
        sync_service.stop()
        app.session_token = None
        clear_saved_session(app)
        app.show_login()

    # -- Layout: the whole screen is the chat page now -- sidebar,
    # top bar, chat and composer are all HTML (ui/web_chat_view.py), so
    # the sidebar can slide out on hover and use the delete dialog.
    # HomeActions isn't shown as a strip any more -- its "Today" summary
    # appears as a small chip under the centred welcome bar instead.
    home = HomeActions(app.task_store, on_prompt=None, on_open_tasks=open_tasks, user_name=user_name)

    def refresh_home():
        home.refresh()
        has_items = not home.today.text.startswith("Nothing scheduled")
        asyncio.create_task(web_chat.set_today(home.today.text if has_items else ""))

    app.task_runner.on_change = refresh_home

    def on_store_change():
        sync_service.changed()
    app.task_store.on_change = on_store_change

    root_box = toga.Box(style=Pack(direction=ROW, flex=1, background_color=BG_SURFACE), children=[web_chat.web_view])
    viewer = Viewer(app, root_box, open_external=lambda u: asyncio.create_task(open_external(u)))

    return root_box
