"""Running code safely (0.1.169, services/code_sandbox.py): Python and JavaScript in WebAssembly under wasmtime, in a
worker process of its own -- no network, files read-only, time, memory and output limits -- and switched OFF on the
server until its owner turns it on (GINK_CODE_SANDBOX=on).

Three layers of tests:
- always: how it's set up (pinned downloads, read-only folders, off by default, what the API and agents say);
- with wasmtime installed: the worker itself, with tiny WebAssembly modules written here (output, exit codes,
  endless loops stopped, output capped, memory limited);
- in GitHub's "sandbox" job (GINK_SANDBOX_REAL=1, after tools/fetch_sandbox.py): the REAL runtimes -- real Python and
  JavaScript, reading files, unable to write or reach the network, stopped at their limits."""
import hashlib, io, json, os, sys, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.dirname(__file__))
import pytest
from ginkassistant.services import code_sandbox as sb

try:
    import wasmtime
except Exception:                          # not installed here: the worker's own tests are skipped (GitHub runs them)
    wasmtime = None
REAL = os.environ.get("GINK_SANDBOX_REAL") == "1"


# ---------------------------------------------------------------- how it's set up
def test_the_runtimes_are_exact_pinned_releases():
    for lang, rt in sb.RUNTIMES.items():
        assert rt["url"].startswith("https://github.com/") and "/releases/download/v" in rt["url"]
        assert len(rt["sha256"]) == 64 and int(rt["sha256"], 16) >= 0
        assert rt["wasm"].endswith(".wasm") and rt["dir"] == lang
    assert sb.language_of("PY") == "python" and sb.language_of("node") == "javascript" and sb.language_of("") == "python"


def test_it_is_on_by_default_but_runs_nothing_without_its_runtimes(monkeypatch, tmp_path):
    """0.1.172: switched on unless the server's owner says off -- yet nothing runs until the runtimes are there AND
    the self-check passed on that server."""
    monkeypatch.delenv("GINK_CODE_SANDBOX", raising=False)
    monkeypatch.setenv("GINK_SANDBOX_DIR", str(tmp_path))            # on, but no runtimes there: still nothing runs
    assert sb.switched_on() and sb.languages() == [] and not sb.enabled()
    with pytest.raises(sb.SandboxOff):
        sb.run("print(1)")
    st = sb.status()
    assert st["enabled"] is False and st["languages"] == [] and st["limits"]["network"] is False
    assert st["self_check"] == "no runtimes"
    assert str(tmp_path) not in json.dumps(st) and "/" not in json.dumps(st["languages"])
    for word in ("on", "1", "TRUE", "yes", ""):
        monkeypatch.setenv("GINK_CODE_SANDBOX", word)
        assert sb.switched_on()
    for word in ("off", "0", "false", "NO"):
        monkeypatch.setenv("GINK_CODE_SANDBOX", word)
        assert not sb.switched_on()


def test_nothing_runs_for_anyone_until_the_self_check_passes(monkeypatch, tmp_path):
    monkeypatch.setenv("GINK_CODE_SANDBOX", "on")
    monkeypatch.setattr(sb, "_installed", lambda: ["python", "javascript"])
    ran = []

    def fake_run(code, lang="python", timeout=10, _gate=True, **kw):
        ran.append((lang, _gate))
        if lang == "python":
            return {"stdout": "42\nclosed\noffline\n", "exit_code": 0}
        return {"stdout": "42\nLEAK\n", "exit_code": 0}                # JavaScript could reach out: never on
    monkeypatch.setattr(sb, "run", fake_run)
    monkeypatch.setitem(sb._CHECK, "state", "")
    assert sb.languages() == ["python"] and ran == [("python", False), ("javascript", False)]
    assert sb.self_check()["state"] == "passed" and "didn't pass its self-check" in sb._CHECK["why"]
    assert sb.languages() == ["python"] and len(ran) == 2                 # once per server start
    monkeypatch.setattr(sb, "run", lambda *a, **k: {"stdout": "41\n", "exit_code": 0})
    assert sb.self_check(force=True)["state"] == "failed" and sb.languages() == [] and sb.status()["self_check"] == "failed"
    monkeypatch.setitem(sb._CHECK, "state", "")


def test_requests_are_checked_before_anything_runs(monkeypatch):
    with pytest.raises(ValueError, match="Python and JavaScript"):
        sb.run("x", language="ruby")
    with pytest.raises(ValueError, match="no code"):
        sb.run("   ", _plan={"wasm": "x", "dirs": [], "argv": [], "env": []})
    with pytest.raises(ValueError, match="too long"):
        sb.run("x" * (sb.CODE_MAX + 1), _plan={"wasm": "x", "dirs": [], "argv": [], "env": []})


def test_every_folder_it_sees_is_read_only_and_holds_only_what_it_was_given(tmp_path):
    p = sb.plan("python", "print(1)", str(tmp_path))
    assert p["wasm"].endswith("python.wasm") and p["argv"][:3] == ["python", "-S", "-B"]
    assert [g for _h, g in p["dirs"]] == ["/", "/gink"] and ("PYTHONHOME", "/") in [tuple(e) for e in p["env"]]
    assert "os.chdir('/work')" in p["argv"][-1] and "/gink/main.py" in p["argv"][-1]
    js = sb.plan("javascript", "console.log(1)", str(tmp_path))
    assert js["argv"] == ["qjs", "/gink/main.js"]
    assert sb.plan("js", "import * as std from 'qjs:std';\nstd.puts('x')", str(tmp_path))["argv"] == ["qjs", "-m", "/gink/main.js"]
    src = open(sb.__file__, encoding="utf-8").read()
    assert "wasi.preopen_dir(host, guest, False)" in src                 # False: not writable, for every folder
    assert "resource.RLIMIT_FSIZE, (0, 0)" in src and "stdout_custom" in src
    assert '"-I", os.path.abspath(__file__), "--worker"' in src and "def _worker_env" in src
    for bad in ("../etc/passwd", "/etc/passwd/..", "a/../../b", ".gink/x", ""):
        assert sb._safe_name(bad) is None, bad
    assert sb._safe_name("data/a.csv") == "data/a.csv" and sb._safe_name("/etc/passwd") == "etc/passwd"   # inside /work
    work = tmp_path / "work"; work.mkdir()
    sb._job_files(str(work), {"data/a.csv": "a,b\n1,2", "../escape.txt": "no", "b.bin": b"\x00\x01"})
    assert (work / "data" / "a.csv").read_text() == "a,b\n1,2" and (work / "b.bin").read_bytes() == b"\x00\x01"
    assert not (tmp_path / "escape.txt").exists()
    with pytest.raises(ValueError, match="over"):
        sb._job_files(str(work), {"big.txt": "x" * (sb.FILES_BYTES_MAX + 1)})


def test_the_worker_gets_no_secrets_from_the_server(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "secret-groq"); monkeypatch.setenv("GINK_SECRET", "s")
    env = sb._worker_env()
    assert "GROQ_API_KEY" not in env and "GINK_SECRET" not in env and set(env) <= {"PATH", "LANG", "LC_ALL", "TMPDIR",
                                                                                    "SYSTEMROOT", "PYTHONIOENCODING"}


def test_what_an_agent_reads_from_a_run():
    t = sb.tool_text({"exit_code": 0, "stdout": "45\n", "stderr": "", "truncated": False})
    assert t.startswith("exit code: 0") and "--- output ---\n45" in t
    assert "past its time limit" in sb.tool_text({"exit_code": None, "timed_out": True})
    assert "more than" in sb.tool_text({"exit_code": 1, "out_of_memory": True, "stderr": "MemoryError"})
    assert "print what you want to see" in sb.tool_text({"exit_code": 0})
    assert sb.RUN_CODE_TOOL["function"]["name"] == "run_code" and "read-only, at /work" in sb.RUN_CODE_TOOL["function"]["description"]


def test_downloads_are_checked_and_unsafe_archives_refused(monkeypatch, tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import fetch_sandbox
    monkeypatch.setattr(fetch_sandbox, "_download", lambda url: b"not the real thing")
    with pytest.raises(RuntimeError, match="SHA-256"):
        fetch_sandbox.fetch(str(tmp_path / "rt"))
    assert not (tmp_path / "rt" / "python" / "python.wasm").exists()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../../evil.txt", "x")
    with pytest.raises(RuntimeError, match="unsafe"):
        with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as z:
            fetch_sandbox._safe_extract(z, str(tmp_path / "x"))
    # the right bytes are kept (a pretend runtime whose hash is pinned for the test)
    good = b"\x00asm\x01\x00\x00\x00"
    monkeypatch.setattr(fetch_sandbox.code_sandbox, "RUNTIMES", {
        "javascript": dict(sb.RUNTIMES["javascript"], sha256=hashlib.sha256(good).hexdigest())})
    monkeypatch.setattr(fetch_sandbox, "_download", lambda url: good)
    assert fetch_sandbox.fetch(str(tmp_path / "rt2")) == ["javascript"]
    assert (tmp_path / "rt2" / "javascript" / "qjs-wasi.wasm").read_bytes() == good


def test_the_server_image_and_github_fetch_it_and_switch_it_on():
    docker = open(os.path.join(ROOT, "deploy", "Dockerfile"), encoding="utf-8").read()
    assert "fetch_sandbox.py /srv/sandbox --precompile --optional" in docker and "ENV GINK_SANDBOX_DIR=/srv/sandbox" in docker
    for mod in ("projects.py", "safe_math.py", "code_sandbox.py"):
        assert f"COPY src/ginkassistant/services/{mod} ./{mod}" in docker
    assert "wasmtime==" in open(os.path.join(ROOT, "deploy", "requirements-server.txt"), encoding="utf-8").read()
    render = open(os.path.join(ROOT, "render.yaml"), encoding="utf-8").read()
    assert "key: GINK_CODE_SANDBOX" in render and 'value: "on"' in render.split("key: GINK_CODE_SANDBOX")[1][:200]
    tests_yml = open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8").read()
    job = tests_yml.split("\n  sandbox:\n")[1].split("\n  dependency-review:")[0]
    assert "tools/fetch_sandbox.py" in job and 'GINK_SANDBOX_REAL: "1"' in job and "tests/test_code_sandbox.py" in job


# ---------------------------------------------------------------- the API and agents while it's off
@pytest.fixture
def api(genie_srv, monkeypatch):
    monkeypatch.setenv("GINK_CODE_SANDBOX", "off")       # on by default since 0.1.172: these tests need it off
    b, c, h = genie_srv
    b._upsert_user("ib@example.com", "Ibrahim", None, "password")
    key = b._create_api_key("ib@example.com", "test")["key"]
    return b, c, {"Authorization": f"Bearer {key}"}


def test_while_it_is_off_the_api_says_so_plainly(api):
    from test_genie import SEEN, SCRIPT
    b, c, k = api
    rt = c.get("/v1/code/runtimes", headers=k).json()
    assert rt["object"] == "code_runtimes" and rt["enabled"] is False
    r = c.post("/v1/code/run", headers=k, json={"code": "print(1)"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "code_not_enabled"
    r = c.post("/v1/interactions", headers=k, json={"input": "Run my tests", "tools": ["files", "code"]})
    assert r.status_code == 503 and r.json()["error"]["code"] == "code_not_enabled"
    SEEN.clear(); SCRIPT[:] = [{"content": "Here is the code and how to run it."}]
    it = c.post("/v1/interactions", headers=k, json={"input": "Write a script"}).json()
    names = [t["function"]["name"] for t in SEEN[0]["tools"]]
    assert it["status"] == "completed" and "run_code" not in names and "calculate" in names
    assert b.AGENT_NO_CODE in SEEN[0]["messages"][0]["content"]
    doc = b._developer_openapi("https://gink.example")
    assert "/code/run" in doc["paths"] and "/code/runtimes" in doc["paths"] and "CodeRun" in doc["components"]["schemas"]


def test_the_sdks_and_cli_can_run_code():
    sys.path.insert(0, os.path.join(ROOT, "cli"))
    from gink.client import Client
    sent = []

    class Resp:
        status_code = 200

        def json(self):
            return {"object": "code_run", "exit_code": 0, "stdout": "45\n"}
    c = Client(api_key="gink_live_x")
    c.request = lambda method, path, **kw: sent.append((method, path, kw.get("json"))) or Resp()
    assert c.code.run("print(sum(range(10)))", files={"a.csv": "a"}).stdout == "45\n"
    assert sent[-1] == ("POST", "/code/run", {"code": "print(sum(range(10)))", "language": "python", "timeout": 10,
                                              "files": {"a.csv": "a"}})
    js = open(os.path.join(ROOT, "sdk", "js", "index.js"), encoding="utf-8").read()
    assert 'this.request("POST", "/code/run"' in js and 'run: (code, { language = "python"' in js
    main = open(os.path.join(ROOT, "cli", "gink_cli", "main.py"), encoding="utf-8").read()
    assert 'if argv[:1] == ["run"]:' in main and '"/code/run"' in main


# ---------------------------------------------------------------- the worker, with WebAssembly written here
HELLO = r'''(module
  (import "wasi_snapshot_preview1" "fd_write" (func $w (param i32 i32 i32 i32) (result i32)))
  (import "wasi_snapshot_preview1" "proc_exit" (func $exit (param i32)))
  (memory (export "memory") 1)
  (data (i32.const 64) "hello from wasm\0a")
  (func (export "_start")
    (i32.store (i32.const 0) (i32.const 64)) (i32.store (i32.const 4) (i32.const 16))
    (drop (call $w (i32.const 1) (i32.const 0) (i32.const 1) (i32.const 8)))
    (call $exit (i32.const 3))))'''
LOOP = r'''(module (memory (export "memory") 1) (func (export "_start") (loop $l (br $l))))'''
CHATTY = r'''(module
  (import "wasi_snapshot_preview1" "fd_write" (func $w (param i32 i32 i32 i32) (result i32)))
  (memory (export "memory") 1)
  (func (export "_start") (local $i i32)
    (i32.store (i32.const 0) (i32.const 1024)) (i32.store (i32.const 4) (i32.const 1000))
    (memory.fill (i32.const 1024) (i32.const 120) (i32.const 1000))
    (loop $l
      (drop (call $w (i32.const 1) (i32.const 0) (i32.const 1) (i32.const 8)))
      (local.set $i (i32.add (local.get $i) (i32.const 1)))
      (br_if $l (i32.lt_u (local.get $i) (i32.const 200))))))'''
GREEDY = r'''(module
  (import "wasi_snapshot_preview1" "fd_write" (func $w (param i32 i32 i32 i32) (result i32)))
  (memory (export "memory") 1)
  (data (i32.const 64) "denied\0a")
  (data (i32.const 96) "granted\0a")
  (func (export "_start")
    (if (i32.eq (memory.grow (i32.const 200)) (i32.const -1))
      (then (i32.store (i32.const 0) (i32.const 64)) (i32.store (i32.const 4) (i32.const 7)))
      (else (i32.store (i32.const 0) (i32.const 96)) (i32.store (i32.const 4) (i32.const 8))))
    (drop (call $w (i32.const 1) (i32.const 0) (i32.const 1) (i32.const 8)))))'''


def _module(tmp_path, name, wat):
    path = tmp_path / f"{name}.wasm"
    path.write_bytes(wasmtime.wat2wasm(wat))
    return {"wasm": str(path), "dirs": [], "argv": [name], "env": []}


@pytest.mark.skipif(wasmtime is None, reason="needs wasmtime (pip install wasmtime) -- GitHub's sandbox job has it")
def test_the_worker_runs_webassembly_and_keeps_it_in_its_limits(tmp_path, monkeypatch):
    out = sb.run("x", _plan=_module(tmp_path, "hello", HELLO), timeout=5)
    assert out["exit_code"] == 3 and out["stdout"] == "hello from wasm\n" and not out["timed_out"]
    loop = sb.run("x", _plan=_module(tmp_path, "loop", LOOP), timeout=1)
    assert loop["timed_out"] is True and loop["exit_code"] is None and loop["duration_ms"] < 15000
    chatty = sb.run("x", _plan=_module(tmp_path, "chatty", CHATTY), timeout=5)
    assert chatty["truncated"] is True and len(chatty["stdout"]) == sb.OUTPUT_MAX and set(chatty["stdout"]) == {"x"}
    assert sb.run("x", _plan=_module(tmp_path, "greedy", GREEDY), timeout=5)["stdout"] == "granted\n"
    monkeypatch.setattr(sb, "MEMORY_MB", 1)                               # one megabyte: growing past it is refused
    assert sb.run("x", _plan=_module(tmp_path, "greedy2", GREEDY), timeout=5)["stdout"] == "denied\n"


# ---------------------------------------------------------------- the real runtimes (GitHub's sandbox job)
@pytest.fixture
def real(monkeypatch):
    if not REAL:
        pytest.skip("the real runtimes run in GitHub's sandbox job (GINK_SANDBOX_REAL=1)")
    monkeypatch.setenv("GINK_CODE_SANDBOX", "on")
    assert sb.languages() == ["python", "javascript"], "the runtimes weren't fetched into GINK_SANDBOX_DIR"
    return sb


def test_real_python_runs_reads_its_files_and_nothing_else(real):
    r = real.run("import sys\nprint(sum(range(10)))\nprint(sys.version_info[:2])")
    assert r["exit_code"] == 0, r["stderr"]
    assert r["stdout"].splitlines()[0] == "45" and "(3, 14)" in r["stdout"]
    r = real.run("import csv\nprint([row for row in csv.reader(open('data.csv'))])", files={"data.csv": "city,trips\nAccra,4\n"})
    assert r["exit_code"] == 0 and "['Accra', '4']" in r["stdout"], r["stderr"]
    r = real.run("open('out.txt', 'w').write('x')", files={"data.csv": "a"})
    assert r["exit_code"] != 0 and ("Read-only" in r["stderr"] or "Permission" in r["stderr"] or "OSError" in r["stderr"]
                                    or "not permitted" in r["stderr"]), r["stderr"]
    r = real.run("import socket\nsocket.create_connection(('example.com', 80), timeout=2)\nprint('reached it')")
    assert "reached it" not in r["stdout"] and r["exit_code"] != 0
    r = real.run("import os\nprint(sorted(os.listdir('/')))")
    assert "etc" not in r["stdout"] and "home" not in r["stdout"] and "srv" not in r["stdout"], r["stdout"]
    r = real.run("import sys\nprint(sys.stdin.read().upper())", stdin="karibu")
    assert r["stdout"].strip() == "KARIBU"
    r = real.run("import sys\nsys.exit(4)")
    assert r["exit_code"] == 4


def test_real_python_is_stopped_at_its_limits(real):
    r = real.run("while True:\n    pass", timeout=2)
    assert r["timed_out"] is True and r["duration_ms"] < 30000
    r = real.run("x = bytearray(1024 * 1024 * 1024)\nprint('got it')")
    assert "got it" not in r["stdout"] and r["out_of_memory"] is True, r
    r = real.run("print('x' * 200000)")
    assert r["truncated"] is True and len(r["stdout"]) <= real.OUTPUT_MAX


def test_real_javascript_runs(real):
    r = real.run("console.log(6 * 7)", language="javascript")
    assert r["exit_code"] == 0 and r["stdout"].strip() == "42", r["stderr"]
    r = real.run("export const x = 1;\nconsole.log('module ok')", language="javascript")
    assert r["stdout"].strip() == "module ok", r["stderr"]
    r = real.run("for (;;) {}", language="javascript", timeout=2)
    assert r["timed_out"] is True


def test_real_runs_through_the_api_and_an_agent(real, api, monkeypatch):
    from test_genie import SCRIPT, SEEN, call
    b, c, k = api
    monkeypatch.setenv("GINK_CODE_SANDBOX", "on")                         # (the api fixture switched it off)
    r = c.post("/v1/code/run", headers=k, json={"code": "print(2 ** 10)"}).json()
    assert r["object"] == "code_run" and r["stdout"].strip() == "1024"
    SEEN.clear()
    SCRIPT[:] = [{"content": "", "tool_calls": [call("run_code", language="python", code="print(sum([4, 8, 15, 16, 23, 42]))")]},
                 {"content": "The sum is 108."}]
    it = c.post("/v1/interactions", headers=k, json={"input": "Add up 4, 8, 15, 16, 23 and 42 with code"}).json()
    assert it["status"] == "completed" and it["output_text"] == "The sum is 108."
    tool_msgs = [m["content"] for m in SEEN[1]["messages"] if m["role"] == "tool"]
    assert any("108" in t and "exit code: 0" in t for t in tool_msgs)
    assert b.AGENT_CODE in SEEN[0]["messages"][0]["content"]
