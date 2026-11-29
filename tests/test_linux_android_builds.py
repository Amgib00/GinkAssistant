"""More Linux and Android builds (0.1.168): .deb for ARM computers, Flatpaks for any Linux (AppImage can't carry
the WebKit web view Gink's chat is), Android release builds signed with Gink's own key plus a Google Play bundle --
and nothing new may hold a release back."""
import base64
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tomllib

import pytest

yaml = pytest.importorskip("yaml")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WF = os.path.join(ROOT, ".github", "workflows")
sys.path.insert(0, os.path.join(ROOT, "src"))


def wf(name):
    return yaml.safe_load(open(os.path.join(WF, name), encoding="utf-8"))


def steps_text(job):
    return "\n".join(s.get("run", "") for s in job["steps"])


def pyproject():
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        return tomllib.load(f)


# ---------------------------------------------------------------- Linux
def test_linux_deb_for_pcs_and_arm_computers():
    job = wf("linux.yml")["jobs"]["linux"]
    legs = {m["arch"]: m for m in job["strategy"]["matrix"]["include"]}
    assert legs["amd64"]["runner"] == "ubuntu-24.04" and legs["amd64"]["new"] is False
    assert legs["arm64"]["runner"] == "ubuntu-24.04-arm" and legs["arm64"]["new"] is True
    assert job["runs-on"] == "${{ matrix.runner }}" and job["continue-on-error"] == "${{ matrix.new }}"
    run = steps_text(job)
    assert 'cp "$(ls dist/*.deb | head -1)" "Gink-linux-${{ matrix.arch }}.deb"' in run
    assert "CMAKE_ARGS" in str(job["steps"]) and "-DGGML_NATIVE=OFF" in str(job["steps"])   # runs on any CPU
    up = job["steps"][-1]["with"]
    assert up["name"] == "Gink-linux-${{ matrix.arch }}" and up["path"] == "Gink-linux-${{ matrix.arch }}.deb"


def test_flatpaks_for_any_linux_never_hold_a_release_back():
    for name, app, out in (("linux.yml", "ginkassistant", "Gink-linux"), ("genie.yml", "ginkgenie", "Gink-Genie-linux")):
        job = wf(name)["jobs"]["flatpak"]
        assert job["continue-on-error"] is True, name
        assert {m["arch"]: m["runner"] for m in job["strategy"]["matrix"]["include"]} == {
            "x86_64": "ubuntu-24.04", "aarch64": "ubuntu-24.04-arm"}
        run = steps_text(job)
        for cmd in ("create", "build", "package"):
            assert f"briefcase {cmd} linux flatpak -a {app} --no-input" in run, (name, cmd)
        assert "apt-get install -y flatpak flatpak-builder" in run
        assert f'"{out}-${{{{ matrix.arch }}}}.flatpak"' in run, name
    assert "AppImage" in open(os.path.join(WF, "linux.yml")).read()           # why not AppImage, said where it's built


def test_the_flatpak_has_everything_but_the_offline_ai():
    job = wf("linux.yml")["jobs"]["flatpak"]
    script = next(s["run"] for s in job["steps"] if s.get("name") == "Settings for the Flatpak")
    code = script.split("<<'PY'", 1)[1].split("\n", 1)[1].split("\nPY", 1)[0]       # the heredoc's Python
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    reqs = json.loads(out.strip().split("=", 1)[1])
    app = pyproject()["tool"]["briefcase"]["app"]["ginkassistant"]
    assert not any(r.startswith("llama-cpp-python") for r in reqs)
    assert set(reqs) == {r for r in app["requires"] + app["linux"]["requires"] if not r.startswith("llama-cpp-python")}


def test_flatpak_settings_gnome_runtime_portaudio_and_access():
    apps = pyproject()["tool"]["briefcase"]["app"]
    for name in ("ginkassistant", "ginkgenie"):
        fp = apps[name]["linux"]["flatpak"]
        assert (fp["flatpak_runtime"], fp["flatpak_runtime_version"], fp["flatpak_sdk"]) == ("org.gnome.Platform", "50", "org.gnome.Sdk")
    fp = apps["ginkassistant"]["linux"]["flatpak"]
    assert fp["finish_arg"] == {"filesystem=home": True, "device=all": True}
    mods = yaml.safe_load("modules:\n" + fp["modules_extra_content"])["modules"]
    assert [m["name"] for m in mods] == ["portaudio"]
    src = mods[0]["sources"][0]
    assert src["url"] == "https://github.com/PortAudio/portaudio.git" and src["tag"] == "v19.7.0"
    assert re.fullmatch(r"[0-9a-f]{40}", src["commit"])                         # pinned to the release's commit
    assert "--without-jack" in mods[0]["config-opts"]


def test_the_updater_offers_arm_and_flatpak_their_own_file(monkeypatch):
    from ginkassistant.services import platform_utils, updates
    monkeypatch.setattr(platform_utils, "is_android", lambda: False)
    monkeypatch.setattr(updates.sys, "platform", "linux")
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    real_exists = os.path.exists
    monkeypatch.setattr(updates.os.path, "exists", lambda p: False if p == "/.flatpak-info" else real_exists(p))
    for machine, deb in (("x86_64", "Gink-linux-amd64.deb"), ("aarch64", "Gink-linux-arm64.deb")):
        monkeypatch.setattr(updates.platform, "machine", lambda m=machine: m)
        assert updates.asset_name() == deb
    monkeypatch.setenv("FLATPAK_ID", "com.amgib.ginkassistant")
    for machine, pak in (("x86_64", "Gink-linux-x86_64.flatpak"), ("aarch64", "Gink-linux-aarch64.flatpak")):
        monkeypatch.setattr(updates.platform, "machine", lambda m=machine: m)
        assert updates.asset_name() == pak


# ---------------------------------------------------------------- Android
def test_android_secrets_are_optional_and_passed_on():
    rel = wf("release.yml")["jobs"]
    assert rel["android"]["secrets"] == "inherit" and rel["genie"]["secrets"] == "inherit"
    for name in ("android.yml", "genie.yml"):
        call = wf(name)[True]["workflow_call"]["secrets"]                       # PyYAML reads `on:` as True
        assert set(call) == {"ANDROID_KEYSTORE_BASE64", "ANDROID_KEYSTORE_PASSWORD", "ANDROID_KEY_ALIAS", "ANDROID_KEY_PASSWORD"}
        assert all(v == {"required": False} for v in call.values())
    job = wf("android.yml")["jobs"]["android"]
    assert job["env"]["GINK_KEYSTORE_PASSWORD"] == "${{ secrets.ANDROID_KEYSTORE_PASSWORD }}"


def _release_key_step(tmp_path, keystore_b64):
    job = wf("android.yml")["jobs"]["android"]
    script = next(s["run"] for s in job["steps"] if s.get("name") == "Release key")
    shutil.copytree(os.path.join(ROOT, "tools"), tmp_path / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(ROOT, "pyproject.toml"), tmp_path / "pyproject.toml")
    (tmp_path / "overrides.txt").write_text("")
    env_file = tmp_path / "github_env"
    env_file.write_text("")
    pybin = tmp_path / "pybin"                       # `python` (as on GitHub's machines), whatever this one calls it
    pybin.mkdir()
    (pybin / "python").symlink_to(sys.executable)
    env = {**os.environ, "KEYSTORE_B64": keystore_b64, "GITHUB_ENV": str(env_file), "RUNNER_TEMP": str(tmp_path),
           "GINK_KEY_ALIAS": "gink", "PATH": str(pybin) + os.pathsep + os.environ.get("PATH", "")}
    r = subprocess.run(["bash", "-e", "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True)
    return r, env_file.read_text(), (tmp_path / "overrides.txt").read_text()


@pytest.mark.skipif(shutil.which("bash") is None or os.name == "nt", reason="needs bash")
def test_without_a_key_android_builds_stay_debug_apks(tmp_path):
    r, env, overrides = _release_key_step(tmp_path, "")
    assert r.returncode == 0 and "SIGNED=no" in env and overrides == ""
    assert "tools/make_android_key.sh" in r.stdout


@pytest.mark.skipif(shutil.which("bash") is None or os.name == "nt", reason="needs bash")
def test_with_the_key_gradle_signs_the_release_builds(tmp_path):
    r, env, overrides = _release_key_step(tmp_path, base64.b64encode(b"not a real keystore").decode())
    assert r.returncode == 0, r.stderr
    assert "SIGNED=yes" in env and f"GINK_KEYSTORE={tmp_path}/gink-release.jks" in env
    assert (tmp_path / "gink-release.jks").read_bytes() == b"not a real keystore"
    line = overrides.strip()
    gradle = tomllib.loads(line)["build_gradle_extra_content"]                 # Briefcase's -C reads TOML
    own = pyproject()["tool"]["briefcase"]["app"]["ginkassistant"]["android"]["build_gradle_extra_content"]
    assert gradle.startswith(own.rstrip("\n")) and "staticProxy" in gradle      # Gink's own lines are kept
    for part in ('storeFile file(System.getenv("GINK_KEYSTORE"))', 'storePassword System.getenv("GINK_KEYSTORE_PASSWORD")',
                 'keyAlias System.getenv("GINK_KEY_ALIAS")', "signingConfig signingConfigs.release"):
        assert part in gradle
    assert "not a real keystore" not in line and base64.b64encode(b"not a real keystore").decode() not in line


def test_signed_builds_make_release_apks_and_a_play_bundle():
    run = steps_text(wf("android.yml")["jobs"]["android"])
    assert "briefcase package android -a ginkassistant -p apk --no-input" in run
    assert "briefcase package android -a ginkassistant -p aab --no-input" in run and "cp \"$(ls dist/*.aab | head -1)\" Gink-android.aab" in run
    assert 'if [ "$EDITION" = "64-bit" ]' in run                               # the Play bundle: the 64-bit edition
    assert "briefcase build android -a ginkassistant --no-input" in run          # no key: the debug APK, as before
    assert "apksigner" in run and "verify --print-certs" in run
    up = wf("android.yml")["jobs"]["android"]["steps"][-1]["with"]["path"]
    assert "Gink-android.aab" in up and "${{ matrix.apk }}" in up
    genie = steps_text(wf("genie.yml")["jobs"]["android"])
    assert "python tools/android_signing.py ginkgenie" in genie and "briefcase package android -a ginkgenie -p apk" in genie


def test_android_signing_override_for_each_app():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import android_signing
    for app in ("ginkassistant", "ginkgenie"):
        line = android_signing.override(app)
        gradle = tomllib.loads(line)["build_gradle_extra_content"]
        assert gradle.count("signingConfigs {") == 1 and "android {" in gradle
    with pytest.raises(SystemExit, match="No app called"):
        android_signing.override("nope")


@pytest.mark.skipif(shutil.which("bash") is None or os.name == "nt", reason="needs bash")
def test_make_android_key_makes_one_key_and_adds_the_secrets(tmp_path):
    home, bin_ = tmp_path / "home", tmp_path / "bin"
    home.mkdir(); bin_.mkdir()
    log = tmp_path / "calls.txt"
    (bin_ / "gh").write_text('#!/bin/bash\nbody=""; [ -t 0 ] || body=$(cat)\necho "gh $* stdin=${#body}" >> "$CALLS"\n')
    (bin_ / "keytool").write_text('#!/bin/bash\necho "keytool $*" >> "$CALLS"\nwhile [ $# -gt 0 ]; do [ "$1" = -keystore ] && '
                                  'printf "fake-keystore" > "$2"; shift; done\n')
    for f in (bin_ / "gh", bin_ / "keytool"):
        f.chmod(0o755)
    env = {"HOME": str(home), "PATH": f"{bin_}:{os.path.dirname(sys.executable)}:/usr/bin:/bin", "CALLS": str(log)}
    script = os.path.join(ROOT, "tools", "make_android_key.sh")
    r = subprocess.run(["bash", script], env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    ks, pw = home / ".android" / "gink-release.jks", home / ".android" / "gink-release.txt"
    assert ks.read_text() == "fake-keystore" and len(pw.read_text().strip()) >= 30
    assert stat.S_IMODE(ks.stat().st_mode) == 0o600 and stat.S_IMODE(pw.stat().st_mode) == 0o600
    calls = log.read_text().splitlines()
    assert sum(c.startswith("keytool ") for c in calls) == 1 and "-keysize 4096" in calls[0] and "-storetype PKCS12" in calls[0]
    names = [re.search(r"gh secret set (\S+) -R (\S+)", c).groups() for c in calls if c.startswith("gh secret set")]
    assert names == [("ANDROID_KEYSTORE_BASE64", "Amgib00/GinkAssistant"), ("ANDROID_KEYSTORE_PASSWORD", "Amgib00/GinkAssistant"),
                     ("ANDROID_KEY_ALIAS", "Amgib00/GinkAssistant"), ("ANDROID_KEY_PASSWORD", "Amgib00/GinkAssistant")]
    assert "stdin=" + str(len(base64.b64encode(b"fake-keystore"))) in calls[1]  # the keystore, through stdin
    assert pw.read_text().strip() not in r.stdout                               # the password isn't printed
    # again: the same key (no new one), the secrets put back; another repository with -R
    log.write_text("")
    r = subprocess.run(["bash", script, "-R", "someone/fork"], env=env, capture_output=True, text=True, timeout=60,
                       stdin=subprocess.DEVNULL)
    assert r.returncode == 0 and "Using the key you already have" in r.stdout
    calls = log.read_text().splitlines()
    assert not any(c.startswith("keytool") for c in calls) and all("-R someone/fork" in c for c in calls)
    pw.unlink()                                                                 # a key without its password: stop
    r = subprocess.run(["bash", script], env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert r.returncode == 1 and "Don't make a new key" in r.stderr and ks.read_text() == "fake-keystore"


def test_keys_are_never_published():
    ignore = open(os.path.join(ROOT, ".gitignore")).read().split()
    assert "*.jks" in ignore and "*.keystore" in ignore
    manifest = open(os.path.join(ROOT, "tools", "MANIFEST.txt")).read().split()
    assert not [f for f in manifest if f.endswith((".jks", ".keystore", ".p12"))]
    assert "tools/make_android_key.sh" in manifest and "tools/android_signing.py" in manifest


# ---------------------------------------------------------------- the release and the website
@pytest.mark.skipif(shutil.which("bash") is None or os.name == "nt", reason="needs bash")
def test_release_notes_list_only_the_files_that_were_built(tmp_path):
    run = next(s["run"] for s in wf("release.yml")["jobs"]["publish"]["steps"] if s.get("name") == "Publish the release")
    notes_part = run.split('if gh release view "$VERSION"')[0]
    (tmp_path / "dist").mkdir()
    for f in ("Gink-mac-arm64.dmg", "Gink-android.apk", "Gink-linux-amd64.deb", "Gink-linux-aarch64.flatpak",
              "Gink-Genie-linux-arm64.deb"):
        (tmp_path / "dist" / f).write_text("")
    r = subprocess.run(["bash", "-e", "-c", notes_part], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    notes = (tmp_path / "notes.md").read_text()
    for f in ("Gink-mac-arm64.dmg", "Gink-android.apk", "Gink-linux-amd64.deb", "Gink-linux-aarch64.flatpak", "Gink-Genie-linux-arm64.deb"):
        assert f"`{f}`" in notes, f
    for f in ("Gink-linux-arm64.deb", "Gink-linux-x86_64.flatpak", "Gink-windows-x64.msi", "Gink-Genie-linux-amd64.deb"):
        assert f"| `{f}`" not in notes and f"`{f}` |" not in notes, f
    assert "flatpak install --user" in notes and "release key" not in notes   # no bundle: not signed yet
    (tmp_path / "dist" / "Gink-android.aab").write_text("")
    subprocess.run(["bash", "-e", "-c", notes_part], cwd=tmp_path, check=True, capture_output=True)
    notes = (tmp_path / "notes.md").read_text()
    assert "uninstall Gink first" in notes and "Play Console" in notes


def test_website_download_page_has_arm_and_flatpak():
    page = open(os.path.join(ROOT, "website", "pages", "download.html"), encoding="utf-8").read()
    assert page.count('href="{{REPO}}/releases/latest">ARM and Flatpak</a>') == 2        # Gink and Gink Genie
    assert "use the Flatpak" in page and "Raspberry Pi 5" in page
    docs = open(os.path.join(ROOT, "website", "pages", "docs.html"), encoding="utf-8").read()
    assert "<code>flatpak install --user ./Gink-linux-x86_64.flatpak</code>" in docs
    assert "uninstall Gink once and install again" in page
