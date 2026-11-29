"""
Downloads the code sandbox's runtimes (0.1.169) -- for Gink's server image and for GitHub's tests -- and checks them.

    python tools/fetch_sandbox.py DEST [--precompile] [--optional]

DEST gets python/ (CPython 3.14 for WASI: python.wasm and its standard library) and javascript/ (QuickJS-NG's
qjs-wasi.wasm). Each download must match the SHA-256 in services/code_sandbox.py RUNTIMES exactly, or it's thrown
away -- a changed file is never used. --precompile compiles each runtime once with wasmtime (a .cwasm next to it), so
a run starts in a moment instead of compiling every time. --optional: a failed download is a warning, not an error
(the server image still builds; running code just stays unavailable).

Running code stays switched off on the server until GINK_CODE_SANDBOX=on (code_sandbox.switched_on).
"""
import hashlib
import io
import os
import shutil
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "ginkassistant", "services"))
import code_sandbox  # noqa: E402  (no dependencies: just its RUNTIMES list and precompile())


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "gink-fetch-sandbox"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _safe_extract(zf: zipfile.ZipFile, dest: str) -> None:
    root = os.path.realpath(dest)
    for info in zf.infolist():
        target = os.path.realpath(os.path.join(dest, info.filename))
        if not (target == root or target.startswith(root + os.sep)):
            raise RuntimeError(f"unsafe path in the archive: {info.filename}")
        if info.is_dir():
            os.makedirs(target, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with zf.open(info) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)


def fetch(dest: str, precompile: bool = False) -> list:
    done = []
    for lang, rt in code_sandbox.RUNTIMES.items():
        folder = os.path.join(dest, rt["dir"])
        wasm = os.path.join(folder, rt["wasm"])
        if not os.path.isfile(wasm):
            data = _download(rt["url"])
            got = hashlib.sha256(data).hexdigest()
            if got != rt["sha256"]:
                raise RuntimeError(f"{lang}: the download's SHA-256 is {got}, not {rt['sha256']} -- not used")
            tmp = folder + ".part"
            shutil.rmtree(tmp, ignore_errors=True)
            os.makedirs(tmp)
            if rt["url"].endswith(".zip"):
                with zipfile.ZipFile(io.BytesIO(data)) as zf:
                    _safe_extract(zf, tmp)
                found = [os.path.join(d, rt["wasm"]) for d, _s, fs in os.walk(tmp) if rt["wasm"] in fs]
                if not found:
                    raise RuntimeError(f"{lang}: {rt['wasm']} isn't in the archive")
                base = os.path.dirname(found[0])          # the folder that holds python.wasm (and lib/)
                if base != tmp:
                    for name in os.listdir(base):
                        shutil.move(os.path.join(base, name), os.path.join(tmp, name))
            else:
                with open(os.path.join(tmp, rt["wasm"]), "wb") as f:
                    f.write(data)
            shutil.rmtree(folder, ignore_errors=True)
            os.replace(tmp, folder)
        if precompile:
            code_sandbox.precompile(wasm)
        done.append(lang)
    return done


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    try:
        langs = fetch(os.path.abspath(args[0]), "--precompile" in sys.argv)
        print("sandbox runtimes ready: " + ", ".join(langs))
    except Exception as exc:
        if "--optional" in sys.argv:
            print(f"warning: the code sandbox's runtimes weren't fetched ({exc}); running code stays unavailable")
        else:
            raise SystemExit(f"fetch_sandbox: {exc}")
