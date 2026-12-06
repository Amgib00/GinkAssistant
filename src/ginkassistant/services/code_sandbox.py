"""
Running code safely (0.1.169): agents' run_code tool and the Developer API's /v1/code/run.

The code runs inside WebAssembly, under wasmtime -- CPython built for WASI for Python, QuickJS-NG for JavaScript --
in a worker process of its own (this file, run with --worker), so whatever it does stays inside:

- no network (WASI gives it no sockets) and none of the server's files: only a read-only copy of the files it was
  given, at /work (plus the language's own standard library, read-only);
- a memory limit (the instance can't grow past it), a time limit (wasmtime's epoch interruption stops it, even an
  endless loop), a CPU-time limit on the worker and a wall-clock limit from here, as backstops;
- its output is collected in memory and capped (nothing is written to disk);
- every run is a fresh instance: nothing carries over between runs.

On by default (0.1.172; it was off until the server's owner turned it on): it runs once the runtimes are in
GINK_SANDBOX_DIR (tools/fetch_sandbox.py downloads them, pinned by SHA-256, and compiles them once ahead of time) AND
its self-check has passed on this server -- real Python and JavaScript give the right answer, a server file can't be
opened and the network can't be reached. GINK_CODE_SANDBOX=off switches it off. Off (or not passed), enabled() is
False and callers say "Running code isn't switched on here yet."
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Dict, Optional

# Where they come from (tools/fetch_sandbox.py): exact releases, checked against these SHA-256 hashes.
RUNTIMES = {
    "python": {
        "name": "Python 3.14 (CPython for WASI)",
        "url": "https://github.com/brettcannon/cpython-wasi-build/releases/download/v3.14.9/python-3.14.9-wasi_sdk-24.zip",
        "sha256": "8de7834105edef8db8a13299e2587cf8945021dd8764f2691d83bbc25129dfa2",
        "dir": "python", "wasm": "python.wasm",
    },
    "javascript": {
        "name": "JavaScript (QuickJS-NG 0.18)",
        "url": "https://github.com/quickjs-ng/quickjs/releases/download/v0.18.0/qjs-wasi.wasm",
        "sha256": "2c218412cb8b17e46ee91bea7556ec38f5b9b6bd6312fddd3ceeed14aa71eaaa",
        "dir": "javascript", "wasm": "qjs-wasi.wasm",
    },
}
ALIASES = {"py": "python", "python3": "python", "js": "javascript", "node": "javascript", "nodejs": "javascript"}

DEFAULT_TIMEOUT, MAX_TIMEOUT = 10, 30            # seconds of running, per run
MEMORY_MB = int(os.environ.get("GINK_SANDBOX_MEMORY_MB") or 256)
OUTPUT_MAX = 64 * 1024                           # bytes of stdout, and of stderr, kept
CODE_MAX = 200_000                               # characters of code
FILES_MAX, FILES_BYTES_MAX = 60, 8 * 1024 * 1024  # files given to a run (read-only at /work)
STDIN_MAX = 1024 * 1024


class SandboxOff(RuntimeError):
    """Running code isn't switched on (or its runtimes aren't there)."""


def sandbox_dir() -> str:
    return os.environ.get("GINK_SANDBOX_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "sandbox")


def switched_on() -> bool:
    """On unless the server's owner says off (GINK_CODE_SANDBOX=off|0|false|no) -- 0.1.172: on by default."""
    return str(os.environ.get("GINK_CODE_SANDBOX") or "on").strip().lower() not in ("off", "0", "false", "no")


def _has_wasmtime() -> bool:
    try:
        import wasmtime  # noqa: F401
        return True
    except Exception:
        return False


def runtime_path(language: str) -> str:
    rt = RUNTIMES[language]
    return os.path.join(sandbox_dir(), rt["dir"], rt["wasm"])


def _installed() -> list:
    """The languages whose runtime is here (switched on, wasmtime installed)."""
    if not switched_on() or not _has_wasmtime():
        return []
    return [lang for lang in RUNTIMES if os.path.isfile(runtime_path(lang))]


# The self-check (0.1.172): before anything runs for anyone, each runtime runs this here -- the answer must be right,
# a file of the server must stay out of reach and the network must not answer. It runs once per server start (the
# server starts it in the background; the first caller otherwise), and anything unexpected keeps running code off.
SELF_CHECK = {
    "python": ("import socket\nprint(6 * 7)\ntry:\n    open('/etc/hostname').read()\n    print('LEAK')\nexcept Exception:\n"
               "    print('closed')\ntry:\n    socket.create_connection(('1.1.1.1', 53), timeout=2)\n    print('NET')\n"
               "except Exception:\n    print('offline')\n", ["42", "closed", "offline"]),
    "javascript": ("console.log(6 * 7); console.log(typeof require === 'undefined' && typeof fetch === 'undefined' ? 'closed' : 'LEAK');",
                   ["42", "closed"]),
}
_CHECK: dict = {"state": "", "why": "", "langs": []}
_CHECK_LOCK = None


def self_check(force: bool = False) -> dict:
    """{"state": "passed" | "failed", "why", "langs"} -- runs the check (once, unless force)."""
    global _CHECK_LOCK
    import threading
    if _CHECK_LOCK is None:
        _CHECK_LOCK = threading.Lock()
    with _CHECK_LOCK:
        if _CHECK["state"] and not force:
            return dict(_CHECK)
        langs, why = [], ""
        for lang in _installed():
            code, want = SELF_CHECK[lang]
            try:
                got = run(code, lang, timeout=20, _gate=False)
            except Exception as exc:                       # noqa: BLE001 -- a broken runtime: off, with why
                why = f"{RUNTIMES[lang]['name']}: {type(exc).__name__}"
                continue
            lines = [x.strip() for x in str(got.get("stdout") or "").splitlines() if x.strip()]
            if lines == want and got.get("exit_code") in (0, None) and not got.get("timed_out"):
                langs.append(lang)
            else:
                why = f"{RUNTIMES[lang]['name']} didn't pass its self-check ({' / '.join(lines)[:80] or 'no output'})"
        _CHECK.update(state="passed" if langs else "failed", why=why if not langs or why else "", langs=langs)
        return dict(_CHECK)


def languages() -> list:
    """The languages that can run here now ([] when it's off, or before / without a passed self-check)."""
    found = _installed()
    if not found:
        return []
    return [lang for lang in found if lang in self_check()["langs"]]


def enabled() -> bool:
    return bool(languages())


def language_of(name: str) -> str:
    n = str(name or "python").strip().lower()
    return ALIASES.get(n, n)


def status() -> dict:
    """For /v1/code/runtimes and the health page: what's switched on, without any path."""
    langs = languages()
    return {"enabled": bool(langs), "languages": [{"id": lang, "name": RUNTIMES[lang]["name"]} for lang in langs],
            "self_check": _CHECK["state"] or ("not run" if _installed() else "no runtimes"),
            "limits": {"timeout_seconds": MAX_TIMEOUT, "memory_mb": MEMORY_MB, "output_bytes": OUTPUT_MAX,
                       "network": False, "files": "read-only, at /work"}}


def _safe_name(name: str) -> Optional[str]:
    parts = [p for p in str(name or "").replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." or p.startswith(".gink") for p in parts) or len("/".join(parts)) > 300:
        return None
    return "/".join(parts)


def _job_files(work: str, files: Optional[Dict[str, object]]) -> None:
    total = 0
    for name, content in list((files or {}).items())[:FILES_MAX]:
        rel = _safe_name(name)
        if not rel:
            continue
        data = content if isinstance(content, (bytes, bytearray)) else str(content).encode("utf-8")
        total += len(data)
        if total > FILES_BYTES_MAX:
            raise ValueError(f"The files given to the code are over {FILES_BYTES_MAX // (1024 * 1024)} MB.")
        path = os.path.join(work, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(bytes(data))


def plan(language: str, code: str, entry_dir: str) -> dict:
    """How the worker runs it: the runtime, the guest's view of the folders, its command line and environment."""
    lang = language_of(language)
    if lang == "python":
        root = os.path.join(sandbox_dir(), RUNTIMES["python"]["dir"])
        launcher = ("import os, runpy, sys; os.chdir('/work'); sys.argv = ['main.py'] + sys.argv[1:]; "
                    "runpy.run_path('/gink/main.py', run_name='__main__')")
        return {"wasm": runtime_path("python"), "dirs": [[root, "/"], [entry_dir, "/gink"]],
                "argv": ["python", "-S", "-B", "-X", "utf8", "-c", launcher],
                "env": [["PYTHONHOME", "/"], ["PYTHONDONTWRITEBYTECODE", "1"], ["PYTHONIOENCODING", "utf-8"],
                        ["HOME", "/work"], ["LANG", "C.UTF-8"]]}
    if lang == "javascript":
        module = bool(re.search(r"^\s*(import|export)\s", code, re.M))
        return {"wasm": runtime_path("javascript"), "dirs": [[entry_dir, "/gink"]],
                "argv": ["qjs"] + (["-m"] if module else []) + ["/gink/main.js"], "env": [["HOME", "/work"]]}
    raise ValueError(f"Gink can run Python and JavaScript, not {language}.")


def run(code: str, language: str = "python", stdin: str = "", files: Optional[Dict[str, object]] = None,
        timeout: float = DEFAULT_TIMEOUT, _plan: Optional[dict] = None, _gate: bool = True) -> dict:
    """Runs the code in the sandbox -> {"language", "exit_code", "stdout", "stderr", "timed_out", "out_of_memory",
    "truncated", "duration_ms"}. Raises SandboxOff when it's switched off, ValueError for a bad request.
    (_plan: tests give their own WebAssembly module and folders.)"""
    lang = language_of(language)
    if _plan is None:
        if lang not in RUNTIMES:
            raise ValueError(f"Gink can run Python and JavaScript, not {language}.")
        if (lang not in languages()) if _gate else (lang not in _installed()):
            raise SandboxOff("Running code isn't switched on on this Gink server yet.")
    code = str(code or "")
    if not code.strip():
        raise ValueError("There's no code to run.")
    if len(code) > CODE_MAX:
        raise ValueError(f"That code is too long ({CODE_MAX // 1000}k characters at most).")
    timeout = max(1.0, min(float(timeout or DEFAULT_TIMEOUT), MAX_TIMEOUT))
    tmp = tempfile.mkdtemp(prefix="gink-run-")
    try:
        work, entry = os.path.join(tmp, "work"), os.path.join(tmp, "entry")
        os.makedirs(work)
        os.makedirs(entry)
        _job_files(work, files)
        with open(os.path.join(entry, "main.js" if lang == "javascript" else "main.py"), "w", encoding="utf-8") as f:
            f.write(code)
        job = dict(_plan or plan(lang, code, entry))
        job["dirs"] = [list(d) for d in job["dirs"]] + [[work, "/work"]]
        job.update(stdin=str(stdin or "")[:STDIN_MAX], timeout=timeout, memory_mb=MEMORY_MB, output_max=OUTPUT_MAX)
        cwasm = os.path.splitext(job["wasm"])[0] + ".cwasm"
        wall = timeout + (15 if os.path.isfile(cwasm) else 120)          # compiling a big runtime takes a while
        started = time.time()
        try:
            p = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "--worker"], input=json.dumps(job),
                               capture_output=True, text=True, timeout=wall, env=_worker_env())
            out = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else None
        except subprocess.TimeoutExpired:
            out = {"exit_code": None, "stdout": "", "stderr": "", "timed_out": True}
        except (ValueError, IndexError):
            out = None
        if not isinstance(out, dict):
            out = {"exit_code": None, "stdout": "", "stderr": "The sandbox stopped unexpectedly.", "error": True}
        out.setdefault("timed_out", False)
        out.setdefault("out_of_memory", False)
        out.setdefault("truncated", False)
        out["language"] = lang
        out["duration_ms"] = int((time.time() - started) * 1000)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _worker_env() -> dict:
    """The worker gets almost nothing from the server's environment (no keys, no tokens)."""
    keep = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT") if k in os.environ}
    keep["PYTHONIOENCODING"] = "utf-8"
    return keep


def tool_text(result: dict) -> str:
    """A run's result as the agent reads it."""
    bits = []
    if result.get("timed_out"):
        bits.append("It was stopped: it ran past its time limit.")
    elif result.get("out_of_memory"):
        bits.append(f"It was stopped: it used more than {MEMORY_MB} MB of memory.")
    bits.append(f"exit code: {result.get('exit_code')}")
    if result.get("stdout"):
        bits.append("--- output ---\n" + result["stdout"])
    if result.get("stderr"):
        bits.append("--- errors ---\n" + result["stderr"])
    if result.get("truncated"):
        bits.append("(the output was longer: only its start is kept)")
    if not result.get("stdout") and not result.get("stderr"):
        bits.append("(no output: print what you want to see)")
    return "\n".join(bits)


RUN_CODE_TOOL = {"type": "function", "function": {"name": "run_code", "description": (
    "Run Python 3.14 or JavaScript in a sandbox and get its output: to check calculations, analyse data, test the "
    "code you wrote, or try an idea. The environment's files are there, read-only, at /work (the working folder) -- "
    "print what you want to see. No internet and no installing packages (Python's standard library is there: "
    "json, csv, statistics, math, datetime, re, decimal, fractions...). Each run starts fresh; at most "
    f"{MAX_TIMEOUT} seconds."), "parameters": {"type": "object", "properties": {
        "language": {"type": "string", "enum": ["python", "javascript"]},
        "code": {"type": "string"}, "stdin": {"type": "string"}}, "required": ["code"]}}}


# ------------------------------------------------------------------ the worker (its own process)
def _worker() -> None:
    job = json.loads(sys.stdin.read())
    folder = tempfile.mkdtemp(prefix="gink-in-")
    try:
        if job.get("stdin"):                                         # WASI reads its input from a file
            job["stdin_path"] = os.path.join(folder, "stdin")
            with open(job["stdin_path"], "w", encoding="utf-8") as f:
                f.write(job["stdin"])
        try:                                                          # then: backstops for the worker itself
            import resource
            import signal
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_CPU, (180, 200))      # the epoch deadline comes long before
            resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))        # it writes no files at all from here on
        except Exception:
            pass
        import threading                                              # its own thread, with room for a deep stack
        threading.stack_size(16 * 1024 * 1024)
        done = {}
        t = threading.Thread(target=lambda: done.update(out=_run_job(job)), daemon=True)
        t.start()
        t.join()
        print(json.dumps(done.get("out") or {"exit_code": None, "stdout": "", "stderr": "The sandbox stopped unexpectedly.",
                                             "error": True}))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _engine():
    import wasmtime
    cfg = wasmtime.Config()
    cfg.epoch_interruption = True                 # (its compile cache is off unless it's switched on: it isn't)
    cfg.memory_init_cow = False                   # memory set up by copying, not from a file it writes (no files at all)
    cfg.max_wasm_stack = 2 * 1024 * 1024          # 4x the default: CPython for WASI recurses deeply (wasmtime takes
                                                  # at most its async stack's 2 MB here; its thread has 16 MB: _worker)
    return wasmtime.Engine(cfg)


def _module(engine, wasm: str):
    import wasmtime
    cwasm = os.path.splitext(wasm)[0] + ".cwasm"
    if os.path.isfile(cwasm) and os.path.getmtime(cwasm) >= os.path.getmtime(wasm):
        try:
            return wasmtime.Module.deserialize_file(engine, cwasm)     # compiled ahead (tools/fetch_sandbox.py)
        except Exception:
            pass
    return wasmtime.Module.from_file(engine, wasm)


def precompile(wasm: str) -> str:
    """Compiles a runtime once, ahead of time (tools/fetch_sandbox.py --precompile) -> the .cwasm path."""
    import wasmtime
    data = wasmtime.Module.from_file(_engine(), wasm).serialize()
    out = os.path.splitext(wasm)[0] + ".cwasm"
    with open(out, "wb") as f:
        f.write(data)
    return out


def _stopped_by_time(exc) -> bool:
    text = str(exc).lower()
    return "interrupt" in text or "epoch" in text


def _run_job(job: dict) -> dict:
    import threading
    import wasmtime
    keep = int(job.get("output_max") or OUTPUT_MAX)
    got = {"stdout": bytearray(), "stderr": bytearray(), "truncated": False}

    def sink(which):
        def write(data: bytes):
            buf, room = got[which], keep - len(got[which])
            if room > 0:
                buf.extend(data[:room])
            if len(data) > max(room, 0):
                got["truncated"] = True
            return len(data)                                          # taken (the rest is dropped, never stored)
        return write

    engine = _engine()
    module = _module(engine, job["wasm"])
    linker = wasmtime.Linker(engine)
    linker.define_wasi()
    store = wasmtime.Store(engine)
    store.set_limits(memory_size=int(job.get("memory_mb") or MEMORY_MB) * 1024 * 1024)
    wasi = wasmtime.WasiConfig()
    wasi.argv = list(job.get("argv") or ["main"])
    wasi.env = [tuple(x) for x in job.get("env") or []]
    for host, guest in job.get("dirs") or []:
        wasi.preopen_dir(host, guest, False)                           # read-only, every one
    if job.get("stdin_path"):
        wasi.stdin_file = job["stdin_path"]
    wasi.stdout_custom = sink("stdout")
    wasi.stderr_custom = sink("stderr")
    store.set_wasi(wasi)
    store.set_epoch_deadline(1)
    timer = threading.Timer(float(job.get("timeout") or DEFAULT_TIMEOUT), engine.increment_epoch)
    timer.daemon = True
    result = {"exit_code": 0, "timed_out": False, "out_of_memory": False}
    timer.start()
    try:
        instance = linker.instantiate(store, module)
        instance.exports(store)["_start"](store)
    except wasmtime.ExitTrap as exc:
        result["exit_code"] = exc.code
    except (wasmtime.Trap, wasmtime.WasmtimeError) as exc:
        if _stopped_by_time(exc):
            result.update(exit_code=None, timed_out=True)
        else:
            result.update(exit_code=None, trap=str(exc).strip().splitlines()[0][:300] if str(exc).strip() else "trap")
    finally:
        timer.cancel()
    out, err = got["stdout"].decode("utf-8", "replace"), got["stderr"].decode("utf-8", "replace")
    if "MemoryError" in err[-2000:] or "out of memory" in err[-2000:].lower():
        result["out_of_memory"] = True
    if result.get("trap") and not err:
        err = "The code stopped with an error: " + result["trap"]
    result.update(stdout=out, stderr=err, truncated=got["truncated"])
    return result


if __name__ == "__main__" and "--worker" in sys.argv:
    _worker()
