"""Gink on low internet (0.1.173) -- the apps' side (the server's side is services/resumable.py).

* send(): one request to Gink's server, tried again by itself after a dropped connection or while the server restarts
  or wakes up (502, 504, and a 503 that isn't Gink's own answer), with an Idempotency-Key so the server does it once.
* resumed(): the rest of an answer whose connection dropped (GET /ai/resume/{id}?from=N), as the same chunks the
  answer's stream gives -- the answer was still being written on the server meanwhile.
* wait_for_server(): until Gink's server can be reached again (its /health), checking less and less often.

Only httpx (already in every edition) -- nothing here runs on its own."""
import asyncio
import json
import random
import time
import uuid
from types import SimpleNamespace
from typing import Awaitable, Callable, Optional, Union

import httpx

WAKING = (502, 504)                 # the server restarting or waking up (Render) -- always tried again
PATIENCE = 15 * 60                  # the longest a request a person waits for keeps trying
QUICK = 45                          # ...and one in the background


class Gone(Exception):
    """The server no longer has that answer (it restarted): ask for the rest with gink_resume_from."""


class StreamError(Exception):
    """An error event inside an answer's stream (the AI service had a problem)."""

    def __init__(self, message: str, code: str = ""):
        super().__init__(message)
        self.code = code


def new_key() -> str:
    return uuid.uuid4().hex


def waking(resp) -> bool:
    """The server restarting or waking up -- not Gink saying no (Gink's own 503s are JSON: "not set up yet")."""
    if resp.status_code in WAKING:
        return True
    if resp.status_code != 503 or str(resp.headers.get("x-should-retry", "")).lower() == "false":
        return False
    return "json" not in str(resp.headers.get("content-type", ""))


def pause(tries: int) -> float:
    """Seconds before the next try: 0.8, 1.6, 3.2... 20 at most, with a little randomness."""
    return min(20.0, 0.8 * (2 ** min(tries, 5))) * random.uniform(0.75, 1.25)


Notify = Optional[Callable[[str], Union[None, Awaitable[None]]]]


async def _say(on_wait: Notify, text: str):
    if on_wait is None:
        return
    try:
        out = on_wait(text)
        if asyncio.iscoroutine(out):
            await out
    except Exception:                                     # noqa: BLE001 -- a status line never stops the work
        pass


async def send(method: str, url: str, *, client: Optional[httpx.AsyncClient] = None, headers: Optional[dict] = None,
               key: Optional[str] = None, patience: float = QUICK, timeout: float = 60.0, on_wait: Notify = None,
               **kw) -> httpx.Response:
    """The request, again after a dropped connection or a waking server, until `patience` seconds have gone. POST,
    PUT, PATCH and DELETE carry an Idempotency-Key (the same on every try). Raises the last httpx error."""
    headers = dict(headers or {})
    if method.upper() != "GET":
        headers.setdefault("Idempotency-Key", key or new_key())
    started, tries, own = time.monotonic(), 0, client is None
    c = client or httpx.AsyncClient(timeout=timeout)
    try:
        while True:
            try:
                call = getattr(c, "request", None)       # a client given that only knows .post()/.get() (tests, plug-ins)
                resp = await (call(method, url, headers=headers, **kw) if call is not None
                              else getattr(c, method.lower())(url, headers=headers, **kw))
                if not waking(resp) or time.monotonic() - started > patience:
                    return resp
                await _say(on_wait, "Gink's server is waking up…")
            except (httpx.TransportError, httpx.TimeoutException):
                if time.monotonic() - started > patience:
                    raise
                await _say(on_wait, "Connection lost — Gink will carry on when you’re back online…")
            await asyncio.sleep(pause(tries))
            tries += 1
    finally:
        if own:
            await c.aclose()


async def wait_for_server(base_url: str, on_wait: Notify = None, patience: float = PATIENCE,
                          client: Optional[httpx.AsyncClient] = None) -> bool:
    """Until GET {base}/health answers (True) or `patience` seconds have gone (False). client: the app's own (its
    proxy settings and certificates), or a new one."""
    started, tries = time.monotonic(), 0
    base = base_url.rstrip("/")
    async with _borrowed(client, 10) as c:
        while time.monotonic() - started < patience:
            try:
                r = await c.get(base + "/health")
                if r.status_code < 500:
                    return True
            except (httpx.TransportError, httpx.TimeoutException):
                pass
            await _say(on_wait, "Connection lost — Gink will carry on when you’re back online…")
            await asyncio.sleep(pause(tries))
            tries += 1
    return False


class Chunk:
    """A piece of an answer read from the server's events, shaped like the AI library's chunks (choices[0].delta
    .content, gink_status, gink_steps, gink_links) -- so the same code handles a resumed answer."""

    def __init__(self, d: dict):
        self.gink_status = d.get("gink_status")
        self.gink_steps = d.get("gink_steps")
        self.gink_links = d.get("gink_links")
        self.choices = [SimpleNamespace(delta=SimpleNamespace(content=((c or {}).get("delta") or {}).get("content")),
                                        finish_reason=(c or {}).get("finish_reason"))
                        for c in (d.get("choices") or []) if isinstance(c, dict)]


async def resumed(base_url: str, token: str, rid: str, start: int, headers: Optional[dict] = None,
                  stall: float = 90.0, client: Optional[httpx.AsyncClient] = None):
    """The answer's events from number `start` on, as Chunks, until it ends. Gone when the server no longer has it;
    an httpx error when the connection drops again (the caller waits and comes back with its new count)."""
    url = f"{base_url.rstrip('/')}/ai/resume/{rid}"
    h = dict(headers or {}, Authorization=f"Bearer {token}")
    async with _borrowed(client, httpx.Timeout(stall, connect=15)) as c:
        async with c.stream("GET", url, params={"from": int(start)}, headers=h) as r:
            if r.status_code == 404:
                raise Gone(rid)
            if r.status_code != 200:
                await r.aread()
                raise httpx.TransportError(f"resume answered {r.status_code}")
            async for line in r.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    d = json.loads(data)
                except ValueError:
                    continue
                if isinstance(d, dict) and d.get("error"):
                    err = d["error"] if isinstance(d["error"], dict) else {"message": str(d["error"])}
                    raise StreamError(str(err.get("message") or "The AI service had a problem."), str(err.get("code") or ""))
                if isinstance(d, dict):
                    yield Chunk(d)
    raise httpx.RemoteProtocolError("the answer's stream ended early")


class _borrowed:
    """`async with`: the client given (left open), or a new one (closed after)."""

    def __init__(self, client, timeout):
        self.client, self.timeout, self.own = client, timeout, None

    async def __aenter__(self):
        if self.client is not None:
            return self.client
        self.own = httpx.AsyncClient(timeout=self.timeout)
        return self.own

    async def __aexit__(self, *exc):
        if self.own is not None:
            await self.own.aclose()
        return False


def network_error(exc: BaseException) -> bool:
    """A dropped or dead connection (httpx's own errors, or the AI library's wrappers of them)."""
    if isinstance(exc, (httpx.TransportError, httpx.TimeoutException)):
        return True
    name = type(exc).__name__
    if name in ("APIConnectionError", "APITimeoutError"):
        return True
    cause = exc.__cause__ or exc.__context__
    return isinstance(cause, (httpx.TransportError, httpx.TimeoutException))
