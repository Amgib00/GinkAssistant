"""
Async HTTP client for GinkAssistant's FastAPI backend -- rewritten to
match the routes actually defined in the real __main__.py, not the
earlier guesses:

    POST {base_url}/send-otp    ?email=...            -> {"status": "success"}
    POST {base_url}/verify-otp  ?email=...&otp=...     -> {"token": ..., "email": ...}

Two things this corrects from earlier versions:
  - No /login (email+password) route exists anywhere in the live app --
    dropped entirely, since __main__.py's GinkAppManager demonstrably
    launches the OTP screen.
  - No /me (session-validation) route exists either, so there's nothing
    to check a saved token against on relaunch. Auto-login here just
    trusts a locally saved session rather than round-tripping to a route
    that isn't there -- if the token has actually expired, the next
    place that would notice is whatever backend call fails, not this
    client.
  - typing_speed/device/behavioral_data params are gone too -- those
    belonged to auth_service.py's router, which is never mounted onto
    the real `app` and is dead code.

The chat itself doesn't go through this client at all -- GroqBrain
(services/groq_worker.py) talks to Groq directly, matching the real
LLMWorker. This client is purely for login.
"""

import base64
from dataclasses import dataclass

import httpx


class ApiError(Exception):
    """A clean, user-facing API failure."""


@dataclass
class Session:
    token: str
    email: str
    name: str = ""


class TwoFactorRequired(Exception):
    """The password (or code, or Google...) was right; now the authenticator code is needed."""
    def __init__(self, ticket: str, email: str = ""):
        super().__init__("Enter the code from your authenticator app.")
        self.ticket, self.email = ticket, email


def unreachable(exc: Exception) -> "ApiError":
    """Say WHY the server couldn't be reached, and what to do -- plus a short technical
    detail, so one screenshot is enough to fix a problem on someone's phone."""
    detail = f"{type(exc).__name__}: {exc}".strip().rstrip(":")[:160]
    low = detail.lower()
    if isinstance(exc, httpx.TimeoutException):
        msg = ("The Gink server didn't answer in time. If it was asleep it can take up to a minute "
               "to wake up, so please try again.")
    elif "certificate" in low or "ssl" in low:
        msg = ("Gink couldn't make a secure connection to the server. Check that your phone's date and "
               "time are set automatically (Settings > Date & time), then try again.")
    elif any(k in low for k in ("name or service not known", "nodename nor servname", "getaddrinfo",
                                "no address associated", "name resolution", "errno -2", "errno 7")):
        msg = "Gink couldn't find its server on the internet. Check that Wi-Fi or mobile data is on."
    elif "network is unreachable" in low or "no route to host" in low:
        msg = "There's no internet connection. Check your Wi-Fi or mobile data."
    elif "connection refused" in low:
        msg = "The Gink server refused the connection. It may be restarting, so try again in a minute."
    else:
        msg = "Can't reach the Gink server. Check your connection."
    return ApiError(f"{msg} (Details: {detail})")


PHONE_DOMAIN = "@phone.gink.invalid"          # the server's key for accounts made with a phone number


def account_label(email: str) -> str:
    """What to show for an account: the phone number for a phone-only account, else the email."""
    if (email or "").endswith(PHONE_DOMAIN):
        return "+" + email[: -len(PHONE_DOMAIN)]
    return email or ""


def device_headers() -> dict:
    """Tell the server which app this is, so Settings > Account can list "Gink for Mac" etc."""
    from .platform_utils import is_android, is_ios
    import sys
    if is_android():
        name = "Gink on Android"
    elif is_ios():
        name = "Gink on iPhone or iPad"
    else:
        name = {"darwin": "Gink for Mac", "win32": "Gink for Windows"}.get(sys.platform, "Gink for Linux")
    from .device_region import place_headers
    return dict({"X-Gink-Device": name}, **place_headers())


class ApiClient:
    def __init__(self, base_url: str, timeout: float = None):
        self.base_url = base_url.rstrip("/")
        from .server_config import wait_for
        self.timeout = timeout or wait_for(base_url)   # online servers may need ~60 s to wake

    async def _send(self, method: str, path: str, patience: float = 120, timeout: float = None, **kw) -> httpx.Response:
        """One request, again by itself after a dropped connection or while the server wakes up (0.1.173), with the
        same Idempotency-Key -- a code is sent once per tap, and a code the server accepted isn't refused on a retry."""
        from . import net
        async with httpx.AsyncClient(headers=device_headers(), timeout=timeout or self.timeout) as client:
            return await net.send(method, f"{self.base_url}{path}", client=client, patience=patience, **kw)

    async def send_otp(self, email: str) -> None:
        try:
            resp = await self._send("POST", "/send-otp", params={"email": email})
        except httpx.HTTPError as e:
            raise unreachable(e)
        if resp.status_code != 200:
            raise ApiError(self._detail(resp, "Failed to send the code. Check your connection."))

    async def verify_otp(self, email: str, otp: str) -> Session:
        try:
            resp = await self._send("POST", "/verify-otp", params={"email": email, "otp": otp})
        except httpx.HTTPError as e:
            raise unreachable(e)
        data = self._json(resp)
        if resp.status_code != 200:
            raise ApiError(data.get("detail", "Invalid or expired code."))
        return self._session(data, email)               # two-step verification when it's on

    # -- accounts (password, verification, reset) -------------------------

    async def _post(self, path: str, payload: dict, default_error: str) -> dict:
        try:
            resp = await self._send("POST", path, json=payload)
        except httpx.HTTPError as e:
            raise unreachable(e)
        data = self._json(resp)
        if resp.status_code != 200:
            detail = data.get("detail", default_error)
            if isinstance(detail, list):          # FastAPI validation errors
                detail = default_error
            raise ApiError(detail)
        return data

    def _session(self, data: dict, email: str) -> Session:
        if data.get("twofa_required"):                  # two-step sign-in: the code comes next
            raise TwoFactorRequired(data.get("ticket", ""), data.get("email", email))
        if "token" not in data:
            raise ApiError("The server didn't return a session.")
        return Session(token=data["token"], email=data.get("email", email), name=data.get("name", ""))

    # -- sign in with a phone number (an SMS code; server: /auth/phone/*) -------
    async def phone_signin_enabled(self) -> bool:
        """Does this server send SMS codes? (False when it can't be reached.)"""
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=min(self.timeout, 20)) as client:
                resp = await client.get(f"{self.base_url}/auth/phone/status")
            return resp.status_code == 200 and bool(self._json(resp).get("enabled"))
        except Exception:
            return False

    async def phone_signin_send(self, phone: str) -> None:
        await self._post("/auth/phone/send", {"phone": phone}, "Couldn't send the code. Please try again.")

    async def phone_signin_verify(self, phone: str, code: str, name: str = "", birth_year=None):
        """-> Session, or None when the code is right but this number is new (then ask for a name and
        call again with it). Raises TwoFactorRequired when two-step verification is on."""
        body = {"phone": phone, "code": code, "name": name}
        if birth_year:
            body["birth_year"] = int(birth_year)
        data = await self._post("/auth/phone/verify", body, "That code didn't work. Please try again.")
        if data.get("need_name"):
            return None
        return self._session(data, data.get("email", ""))

    # -- Download my data (server: /account/export.zip) -------------------------------
    async def export_zip(self, token: str) -> bytes:
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=300) as client:
                resp = await client.get(f"{self.base_url}/account/export.zip", headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError as e:
            raise unreachable(e)
        if resp.status_code != 200:
            detail = self._json(resp).get("detail", "Couldn't download your data.")
            raise ApiError(detail if isinstance(detail, str) else "Couldn't download your data.")
        return resp.content

    # -- Scheduled agents (server: /dev/schedules: they work on files in a Genie project) --------------
    async def schedules(self, token: str) -> dict:
        return await self._authed("GET", "/dev/schedules", token)

    # -- Scheduled tasks (server: /tasks, 0.1.161): the result arrives in the task's own synced chat ---------
    async def tasks(self, token: str) -> dict:
        return await self._authed("GET", "/tasks", token)

    async def task_create(self, token: str, data: dict) -> dict:
        return await self._authed("POST", "/tasks", token, json=data)

    async def task_update(self, token: str, task_id: str, data: dict) -> dict:
        return await self._authed("PATCH", f"/tasks/{task_id}", token, json=data)

    async def task_delete(self, token: str, task_id: str) -> dict:
        return await self._authed("DELETE", f"/tasks/{task_id}", token)

    async def task_run(self, token: str, task_id: str) -> dict:
        return await self._authed("POST", f"/tasks/{task_id}/run", token, json={})

    # -- Workspaces (server: /org) --------------------------------------------------
    async def org(self, token: str) -> dict:
        return await self._authed("GET", "/org", token)

    async def org_usage_csv(self, token: str, days: int = 30) -> bytes:
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=60) as client:
                resp = await client.get(f"{self.base_url}/org/usage.csv", params={"days": days},
                                        headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError as e:
            raise unreachable(e)
        if resp.status_code != 200:
            detail = self._json(resp).get("detail", "Couldn't get the usage.")
            raise ApiError(detail if isinstance(detail, str) else "Couldn't get the usage.")
        return resp.content

    async def org_safety_csv(self, token: str, days: int = 30) -> bytes:
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=60) as client:
                resp = await client.get(f"{self.base_url}/org/safety.csv", params={"days": days},
                                        headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError as e:
            raise unreachable(e)
        if resp.status_code != 200:
            detail = self._json(resp).get("detail", "Couldn't get the safety report.")
            raise ApiError(detail if isinstance(detail, str) else "Couldn't get the safety report.")
        return resp.content

    async def org_call(self, token: str, method: str, path: str, body: dict = None) -> dict:
        return await self._authed(method, path, token, json=body or {})

    # -- Help improve Gink (server: /account/training) ----------------------------
    async def training(self, token: str) -> dict:
        return await self._authed("GET", "/account/training", token)

    async def set_training(self, token: str, genie: bool, delete: bool = False) -> dict:
        return await self._authed("PUT", "/account/training", token, json={"genie": bool(genie), "delete": bool(delete)})

    # -- age and parental controls (server: /account/age, /family) ----------------
    async def age(self, token: str) -> dict:
        return await self._authed("GET", "/account/age", token)

    async def set_age(self, token: str, birth_year) -> dict:
        return await self._authed("POST", "/account/age", token, json={"birth_year": birth_year})

    async def family(self, token: str) -> dict:
        return await self._authed("GET", "/family", token)

    async def memory_generate(self, token: str, messages: list, sensitive: bool = False) -> list:
        """Settings > Memory > "Generate memory from chats": the lasting facts in a conversation (not saved on the
        server: the app keeps memories on the device and syncs them)."""
        j = await self._authed("POST", "/memory/generate", token, timeout=30,
                               json={"messages": messages, "sensitive": bool(sensitive), "save": False})
        return [str(x) for x in (j.get("memories") or []) if isinstance(x, str)]

    # -- Settings, 0.1.167 ------------------------------------------------------
    async def usage_history(self, token: str, days: int = 30) -> dict:
        """Settings > Usage: messages, images and songs per day for the last `days` days (today last)."""
        return await self._authed("GET", f"/ai/usage/history?days={int(days)}", token)

    async def account_info(self, token: str) -> dict:
        """Settings > Account: when the account was made and the ways to sign in to it."""
        return await self._authed("GET", "/account/info", token)

    async def receipt(self, token: str, reference: str) -> bytes:
        """Settings > Billing: one payment's receipt (an HTML page to keep or print)."""
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=30) as client:
                resp = await client.get(f"{self.base_url}/billing/receipt/{reference}", headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError as e:
            raise unreachable(e)
        if resp.status_code != 200:
            detail = self._json(resp).get("detail", "Couldn't get the receipt.")
            raise ApiError(detail if isinstance(detail, str) else "Couldn't get the receipt.")
        return resp.content

    async def status(self) -> dict:
        """Gink's status (Settings > Help): {"status": "ok" | ..., "message"}."""
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=10) as client:
                resp = await client.get(f"{self.base_url}/status")
        except httpx.HTTPError as e:
            raise unreachable(e)
        return self._json(resp) if resp.status_code == 200 else {}

    async def latest_version(self) -> dict:
        """The newest release (Settings > Advanced > Check for updates): {"version", "page", "assets"}."""
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=15) as client:
                resp = await client.get(f"{self.base_url}/app/version")
        except httpx.HTTPError as e:
            raise unreachable(e)
        return self._json(resp) if resp.status_code == 200 else {}

    async def news_stories(self, token: str) -> dict:
        """Live News (0.1.166): {"stories", "markdown", "player"} -- each story with the video the player shows while
        Gink reads it (the article's own, or the same story on YouTube; else its picture)."""
        return await self._authed("POST", "/news/stories", token, timeout=40, json={})

    async def family_invite(self, token: str, teen: str) -> dict:
        return await self._authed("POST", "/family/invite", token, json={"teen": teen})

    async def family_respond(self, token: str, accept: bool) -> dict:
        return await self._authed("POST", "/family/respond", token, json={"accept": bool(accept)})

    async def family_unlink(self, token: str, teen: str = "") -> dict:
        return await self._authed("POST", "/family/unlink", token, json={"teen": teen} if teen else {})

    async def family_controls(self, token: str, teen: str, controls: dict) -> dict:
        return await self._authed("PUT", "/family/controls", token, json={"teen": teen, "controls": controls})

    async def login(self, email: str, password: str) -> Session:
        data = await self._post("/auth/login", {"email": email, "password": password}, "Couldn't log in.")
        return self._session(data, email)

    async def verify_2fa(self, ticket: str, code: str) -> Session:
        data = await self._post("/auth/2fa", {"ticket": ticket, "code": code}, "That code didn't work.")
        return self._session(data, data.get("email", ""))

    # -- two-step sign-in settings (Settings > Account) ------------------------
    async def twofa_status(self, token: str) -> dict:
        return await self._authed("GET", "/account/2fa", token)

    async def twofa_setup(self, token: str) -> dict:
        return await self._authed("POST", "/account/2fa/setup", token)

    async def twofa_enable(self, token: str, code: str) -> dict:
        return await self._authed("POST", "/account/2fa/enable", token, json={"code": code})

    async def twofa_disable(self, token: str, code: str) -> dict:
        return await self._authed("POST", "/account/2fa/disable", token, json={"code": code})

    async def register(self, name: str, email: str, password: str, birth_year=None) -> None:
        body = {"name": name, "email": email, "password": password}
        if birth_year:
            body["birth_year"] = int(birth_year)       # Gink is for 13+ (the server checks)
        await self._post("/auth/register", body, "Couldn't create the account.")

    async def verify_register(self, email: str, code: str) -> Session:
        data = await self._post("/auth/register/verify", {"email": email, "code": code}, "Invalid code.")
        return self._session(data, email)

    async def forgot_password(self, email: str) -> None:
        await self._post("/auth/forgot", {"email": email}, "Couldn't send the reset code.")

    async def reset_password(self, email: str, code: str, password: str) -> Session:
        data = await self._post("/auth/reset", {"email": email, "code": code, "password": password},
                                "Couldn't reset the password.")
        return self._session(data, email)

    # -- social / SSO sign-in ------------------------------------------------

    async def providers(self) -> dict:
        """{"google": {"enabled": bool, "label": "Google"}, ...}; {} if offline."""
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=self.timeout) as client:
                resp = await client.get(f"{self.base_url}/auth/providers")
            return resp.json() if resp.status_code == 200 else {}
        except Exception:
            return {}

    async def oauth_begin(self, provider: str, state: str) -> None:
        await self._post(f"/auth/{provider}/begin", {"state": state}, "Couldn't start sign-in.")

    def oauth_start_url(self, provider: str, state: str) -> str:
        return f"{self.base_url}/auth/{provider}/start?state={state}"

    async def oauth_poll(self, state: str):
        """None while the user is still signing in, a Session when done."""
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=10) as client:
                resp = await client.get(f"{self.base_url}/auth/poll", params={"state": state})
        except httpx.HTTPError:
            return None
        data = self._json(resp)
        if resp.status_code != 200:
            raise ApiError(data.get("detail", "Sign-in failed."))
        if data.get("status") == "pending":
            return None
        return self._session(data, data.get("email", ""))

    # -- billing (Gink Pro) ----------------------------------------------------

    async def _authed(self, method: str, path: str, token: str, timeout: float = 25, **kw) -> dict:
        try:
            resp = await self._send(method, path, patience=45, timeout=timeout,
                                    headers={"Authorization": f"Bearer {token}"}, **kw)
        except httpx.HTTPError as e:
            raise unreachable(e)
        data = self._json(resp)
        if resp.status_code == 401:
            raise ApiError("Please sign out and sign in again.")
        if resp.status_code != 200:
            detail = data.get("detail", "Something went wrong.")
            raise ApiError(detail if isinstance(detail, str) else "Something went wrong.")
        return data

    async def billing_options(self, token: str, tz: str = "", locale: str = "", country: str = "") -> dict:
        return await self._authed("GET", "/billing/options", token,
                                  params={"tz": tz, "locale": locale, "country": country})

    async def set_country(self, token: str, country: str) -> dict:
        return await self._authed("POST", "/billing/country", token, json={"country": country})

    async def checkout(self, token: str, plan: str, method: str, country: str) -> dict:
        return await self._authed("POST", "/billing/checkout", token,
                                  json={"plan": plan, "method": method, "country": country})

    async def app_info(self) -> dict:
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=8) as client:
                r = await client.get(f"{self.base_url}/info")
            return r.json() if r.status_code == 200 else {}
        except Exception:
            return {}

    # -- Connected Apps (Google Calendar, Gmail, Drive) ---------------------------
    async def connected_list(self, token: str) -> dict:
        return await self._authed("GET", "/connected", token)

    async def connected_begin(self, token: str, service: str) -> str:
        return (await self._authed("POST", f"/connected/{service}/begin", token))["url"]

    async def connected_disconnect(self, token: str, service: str) -> None:
        await self._authed("DELETE", f"/connected/{service}", token)

    async def connected_call(self, token: str, path: str, payload: dict) -> dict:
        return await self._authed("POST", f"/connected/{path}", token, json=payload, timeout=45)

    # -- security (Settings > Account / Privacy) -----------------------------------
    async def security_history(self, token: str) -> list:
        return (await self._authed("GET", "/account/security-history", token)).get("events", [])

    async def publish_site(self, token: str, html: str, title: str = "") -> dict:
        return await self._authed("POST", "/sites/publish", token, json={"html": html, "title": title}, timeout=60)

    async def get_preferences(self, token: str) -> dict:
        return await self._authed("GET", "/account/preferences", token)

    async def put_preferences(self, token: str, changes: dict) -> dict:
        return await self._authed("PUT", "/account/preferences", token, json={"prefs": changes})

    async def get_prompts(self, token: str) -> dict:
        return await self._authed("GET", "/account/prompts", token)

    async def put_prompts(self, token: str, prompts: list) -> dict:
        return await self._authed("PUT", "/account/prompts", token, json={"prompts": prompts})

    async def share_chat(self, token: str, title: str, messages: list) -> dict:
        return await self._authed("POST", "/share", token, json={"title": title, "messages": messages})

    async def shared_links(self, token: str) -> list:
        return (await self._authed("GET", "/shared", token)).get("shared", [])

    async def delete_shared(self, token: str, sid: str) -> None:
        await self._authed("DELETE", f"/shared/{sid}", token)

    async def phone(self, token: str) -> dict:
        return await self._authed("GET", "/account/phone", token)

    async def phone_send(self, token: str, phone: str) -> dict:
        return await self._authed("POST", "/account/phone/send", token, json={"phone": phone})

    async def phone_verify(self, token: str, phone: str, code: str) -> dict:
        return await self._authed("POST", "/account/phone/verify", token, json={"phone": phone, "code": code})

    async def phone_remove(self, token: str) -> None:
        await self._authed("DELETE", "/account/phone", token)

    async def passkeys(self, token: str) -> list:
        return (await self._authed("GET", "/account/passkeys", token)).get("passkeys", [])

    async def remove_passkey(self, token: str, pid: str) -> None:
        await self._authed("DELETE", f"/account/passkeys/{pid}", token)

    async def lockdown(self, token: str, on=None) -> bool:
        if on is None:
            return bool((await self._authed("GET", "/account/lockdown", token)).get("on"))
        return bool((await self._authed("POST", "/account/lockdown", token, json={"on": bool(on)})).get("on"))

    # -- websites ("make me a website for...") -----------------------------------
    async def create_site(self, token: str, prompt: str) -> dict:
        return await self._authed("POST", "/sites", token, json={"prompt": prompt}, timeout=200)

    async def edit_site(self, token: str, site_id: str, instruction: str) -> dict:
        return await self._authed("POST", f"/sites/{site_id}/edit", token, json={"instruction": instruction}, timeout=200)

    async def sites(self, token: str) -> list:
        return (await self._authed("GET", "/sites", token)).get("sites", [])

    async def delete_site(self, token: str, site_id: str) -> None:
        await self._authed("DELETE", f"/sites/{site_id}", token)

    # -- signed-in devices (Settings > Account) ---------------------------------
    async def sessions(self, token: str) -> list:
        return (await self._authed("GET", "/account/sessions", token)).get("sessions", [])

    async def revoke_session(self, token: str, sid: str) -> None:
        await self._authed("DELETE", f"/account/sessions/{sid}", token)

    async def sign_out_others(self, token: str) -> None:
        await self._authed("POST", "/account/sessions/sign-out-others", token)

    async def logout(self, token: str) -> None:
        """End this device's session on the server (best effort: logging out works offline too)."""
        try:
            await self._authed("POST", "/auth/logout", token)
        except Exception:
            pass

    async def billing_history(self, token: str) -> list:
        return (await self._authed("GET", "/billing/history", token)).get("payments", [])

    async def delete_account(self, token: str) -> None:
        await self._authed("POST", "/account/delete", token, json={"confirm": "DELETE"})

    async def feedback(self, token: str, rating: str, reason: str = "", model: str = "", chars: int = 0) -> None:
        await self._authed("POST", "/feedback", token,
                           json={"rating": rating, "reason": reason, "model": model, "chars": chars})

    async def generate_image(self, token: str, prompt: str, aspect_ratio: str = "1:1", style: str = "",
                             photo: bytes = None) -> dict:
        """Gink Cloud image creation. Raises ApiError with a friendly message
        (daily limit, refused prompt, not set up...)."""
        try:
            async with httpx.AsyncClient(headers=device_headers(), timeout=200) as client:
                resp = await client.post(f"{self.base_url}/media/image", headers={"Authorization": f"Bearer {token}"},
                                         json=dict({"prompt": prompt, "aspect_ratio": aspect_ratio, "style": style},
                                                   **({"photo_b64": base64.b64encode(photo).decode("ascii")} if photo else {})))
        except httpx.HTTPError as e:
            raise unreachable(e)
        data = self._json(resp)
        if resp.status_code != 200:
            err = data.get("error") if isinstance(data.get("error"), dict) else {}
            msg = err.get("message") or data.get("detail") or "The image couldn't be created."
            raise ApiError(msg if isinstance(msg, str) else "The image couldn't be created.")
        return data

    async def identify_song(self, token: str, wav: bytes) -> dict:
        """POST /media/song: a short .wav recording -> {"match", "title", "artist", "url"}."""
        return await self._authed("POST", "/media/song", token, timeout=60,
                                  json={"audio_b64": base64.b64encode(wav).decode("ascii"), "format": "wav"})

    async def ai_usage(self, token: str) -> dict:
        return await self._authed("GET", "/ai/usage", token)

    async def billing_status(self, token: str, reference: str = "") -> dict:
        return await self._authed("GET", "/billing/status", token, params={"reference": reference})

    @staticmethod
    def _json(resp):
        try:
            return resp.json()
        except Exception:
            return {}

    @classmethod
    def _detail(cls, resp, default: str) -> str:
        return cls._json(resp).get("detail", default)
