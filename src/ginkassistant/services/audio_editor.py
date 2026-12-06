"""
Audio the way messaging apps handle it, and more (0.1.172): voice notes and audio files trimmed, cut, sped up or slowed
down, made louder or quieter, faded in and out, cleaned (background noise down, loudness evened out), made mono, and
turned into another format -- MP3, WAV, Ogg/Opus (a voice note), M4A, FLAC; the sound of a video taken out as audio.

    edit(raw, name, edits)  -> (bytes, new name, changes, problems)      the edits, in order, in one ffmpeg run
    convert(raw, name, to)  -> (bytes, new name)                         another audio format (a video: its sound)
    info(raw, name)         -> {"seconds", "channels", "rate", "codec"}  what the file is
    seconds("1:23")         -> 83.0                                      times as people write them

ffmpeg does the work (video_watch.ffmpeg_path: the system's, or the imageio-ffmpeg package's -- Gink's server image has
it). It only ever reads and writes files on this computer (-protocol_whitelist file,pipe), never a network address.
"""
from __future__ import annotations

import os
import re
import tempfile
from typing import List, Tuple

try:
    from . import video_watch as _vw
except ImportError:                                      # the server image: modules side by side (deploy/Dockerfile)
    import video_watch as _vw

AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".weba", ".amr", ".aif", ".aiff", ".wma"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".3gp", ".wmv", ".mpeg", ".mpg"}
# format -> (codec, ffmpeg container, its type, extra settings)
FORMATS = {"mp3": ("libmp3lame", "mp3", "audio/mpeg", ["-b:a", "160k"]),
           "wav": ("pcm_s16le", "wav", "audio/wav", []),
           "ogg": ("libopus", "ogg", "audio/ogg", ["-b:a", "48k"]),           # a voice note (Opus)
           "opus": ("libopus", "ogg", "audio/ogg", ["-b:a", "48k"]),
           "m4a": ("aac", "ipod", "audio/mp4", ["-b:a", "160k"]),
           "flac": ("flac", "flac", "audio/flac", [])}
OPS = ("trim", "cut", "speed", "volume", "fade", "normalize", "denoise", "mono", "format")
MAX_SECONDS = 3 * 3600                                   # a file Gink changes: up to three hours
RUN_SECONDS = 180


class AudioError(Exception):
    """Why audio can't be changed, in plain words."""


def available() -> bool:
    return _vw.available()


def seconds(value) -> float:
    """83, "83", "83.5s", "1:23", "01:02:03" -> seconds. ValueError when it isn't a time."""
    if isinstance(value, (int, float)):
        if value < 0:
            raise ValueError("a time can't be negative")
        return float(value)
    t = str(value or "").strip().lower().rstrip("s").strip()
    if not t:
        raise ValueError("no time given")
    if re.fullmatch(r"\d+(?:\.\d+)?", t):
        return float(t)
    m = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)", t)
    if not m:
        raise ValueError(f"{value!r} isn't a time (like 1:23 or 83)")
    return int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def mmss(s: float) -> str:
    return _vw.mmss(s)


def _ext(name: str) -> str:
    return os.path.splitext(str(name or "").lower())[1]


def _temp(raw: bytes, name: str) -> str:
    fd, path = tempfile.mkstemp(prefix="gink-audio-", suffix=_ext(name) or ".bin")
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
    return path


def info(raw: bytes, name: str) -> dict:
    """{"seconds", "channels", "rate", "codec", "video"} -- what ffmpeg says about the file."""
    if not available():
        raise AudioError("changing audio needs ffmpeg on this device (Gink on the web can do it)")
    path = _temp(raw, name)
    try:
        code, _out, err = _vw._run(["-i", path], seconds=30, want_out=False)
    finally:
        _vw.forget(path)
    m = re.search(r"Duration:\s*(\d+):(\d\d):(\d\d(?:\.\d+)?)", err)
    audio = re.search(r"Stream #\d+:\d+(?:\[[^\]]*\])?(?:\([^)]*\))?: Audio: ([^\n]*)", err)
    if not audio:
        raise AudioError(f"{os.path.basename(name)} has no sound Gink can read")
    desc = audio.group(1)
    rate = re.search(r"(\d+) Hz", desc)
    n = re.search(r"(\d+) channels", desc)
    ch = "mono" if " mono" in desc else "stereo" if "stereo" in desc else (f"{n.group(1)} channels" if n else "")
    if ch == "2 channels":
        ch = "stereo"
    elif ch == "1 channels":
        ch = "mono"
    return {"seconds": (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else 0.0,
            "channels": ch, "rate": int(rate.group(1)) if rate else 0,
            "codec": desc.split(",")[0].split(" ")[0].strip(), "video": " Video: " in err}


def _tempo_chain(factor: float) -> List[str]:
    """atempo takes 0.5-2 each: chained for 0.25-4."""
    parts = []
    while factor > 2.0:
        parts.append("atempo=2.0")
        factor /= 2.0
    while factor < 0.5:
        parts.append("atempo=0.5")
        factor /= 0.5
    parts.append(f"atempo={factor:.4f}")
    return parts


def _target(name: str, to: str = "") -> str:
    to = str(to or "").lower().lstrip(".")
    if to in FORMATS:
        return to
    ext = _ext(name).lstrip(".")
    return {"oga": "ogg", "weba": "ogg", "aac": "m4a", "aif": "wav", "aiff": "wav", "amr": "m4a", "wma": "mp3"}.get(
        ext, ext if ext in FORMATS else "mp3")


def _run_ffmpeg(raw: bytes, name: str, filters: List[str], fmt: str, mono: bool = False) -> bytes:
    codec, container, _mime, extra = FORMATS[fmt]
    src, dst = _temp(raw, name), tempfile.mkstemp(prefix="gink-audio-out-", suffix="." + fmt)[1]
    try:
        args = ["-y", "-i", src, "-vn", "-map", "0:a:0"]
        if filters:
            args += ["-af", ",".join(filters)]
        if mono:
            args += ["-ac", "1"]
        if fmt in ("ogg", "opus"):
            args += ["-ar", "48000"]
        args += ["-c:a", codec] + extra + ["-f", container, dst]
        code, _out, err = _vw._run(args, seconds=RUN_SECONDS, want_out=False)
        if code != 0:
            if "Unknown encoder" in err or "Encoder not found" in err:
                raise AudioError(f"this device's ffmpeg can't write {fmt.upper()}")
            raise AudioError("ffmpeg couldn't change it (" + (err.strip().splitlines() or ["unknown problem"])[-1][:160] + ")")
        with open(dst, "rb") as f:
            out = f.read()
        if len(out) < 64:
            raise AudioError("nothing was left of it")
        return out
    finally:
        _vw.forget(src)
        _vw.forget(dst)


def edit(raw: bytes, name: str, edits) -> Tuple[bytes, str, List[str], List[str]]:
    """The edits, in the order given, made in one ffmpeg run -> (bytes, new name, changes, problems). Times are of the
    audio as each edit finds it (after an earlier trim, 0:00 is where the kept part starts)."""
    if isinstance(edits, dict):
        edits = [edits]
    if not isinstance(edits, list) or not edits:
        raise AudioError("Say what to change.")
    about = info(raw, name)
    total = about["seconds"] or 0.0
    if total > MAX_SECONDS:
        raise AudioError(f"Gink changes audio up to {MAX_SECONDS // 3600} hours long")
    filters, changes, problems = [], [], []
    mono, fmt = False, _target(name)
    for op in [e for e in edits if isinstance(e, dict)][:40]:
        kind = str(op.get("op") or "").lower()
        try:
            if kind == "trim":                           # keep only this part
                start = seconds(op.get("start") or 0)
                end = seconds(op["end"]) if op.get("end") not in (None, "") else total
                if total and end > total + 0.5:
                    end = total
                if end <= start:
                    raise AudioError("the end must come after the start")
                filters += [f"atrim=start={start:.3f}:end={end:.3f}", "asetpts=PTS-STARTPTS"]
                total = end - start
                changes.append(f"Kept {mmss(start)} to {mmss(end)} ({mmss(total)} long)")
            elif kind == "cut":                          # take this part out
                start, end = seconds(op.get("start")), seconds(op.get("end"))
                if end <= start:
                    raise AudioError("the end must come after the start")
                if total and start >= total:
                    raise AudioError(f"it's only {mmss(total)} long")
                filters += [f"aselect='not(between(t,{start:.3f},{end:.3f}))'", "asetpts=N/SR/TB"]
                total = max(0.0, total - (min(end, total or end) - start))
                changes.append(f"Took out {mmss(start)} to {mmss(end)}")
            elif kind == "speed":
                factor = float(op.get("factor") or op.get("speed") or 1.5)
                if not 0.25 <= factor <= 4:
                    raise AudioError("the speed can be from 0.25x to 4x")
                filters += _tempo_chain(factor)
                total = total / factor if total else total
                changes.append(f"Played it at {factor:g}x" + (" (faster)" if factor > 1 else " (slower)" if factor < 1 else ""))
            elif kind == "volume":
                if op.get("db") not in (None, ""):
                    db = float(op["db"])
                    if not -40 <= db <= 30:
                        raise AudioError("change the volume by -40 to +30 dB")
                    filters.append(f"volume={db:g}dB")
                    changes.append(f"Made it {'louder' if db > 0 else 'quieter'} ({db:+g} dB)")
                else:
                    factor = float(op.get("factor") or 1.5)
                    if not 0.05 <= factor <= 8:
                        raise AudioError("the volume can be 0.05x to 8x")
                    filters.append(f"volume={factor:g}")
                    changes.append(f"Made it {'louder' if factor > 1 else 'quieter'} ({factor:g}x)")
            elif kind == "fade":
                fin = float(op.get("in") or 0)
                fout = float(op.get("out") or 0)
                if fin <= 0 and fout <= 0:
                    fin = fout = 1.0
                if fin > 0:
                    filters.append(f"afade=t=in:st=0:d={fin:g}")
                if fout > 0:
                    if not total:
                        raise AudioError("its length isn't known, so it can't fade out")
                    filters.append(f"afade=t=out:st={max(0.0, total - fout):.3f}:d={fout:g}")
                changes.append("Faded it " + " and ".join(x for x in (f"in ({fin:g}s)" if fin > 0 else "",
                                                                       f"out ({fout:g}s)" if fout > 0 else "") if x))
            elif kind == "normalize":
                filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
                changes.append("Evened out its loudness")
            elif kind == "denoise":
                filters += ["highpass=f=70", "afftdn=nf=-25"]
                changes.append("Turned down the background noise")
            elif kind == "mono":
                mono = True
                changes.append("Made it mono")
            elif kind == "format":
                to = str(op.get("to") or "").lower().lstrip(".")
                if to not in FORMATS:
                    raise AudioError("audio can be MP3, WAV, OGG (a voice note), M4A or FLAC")
                fmt = to
                changes.append(f"Made it {to.upper()}")
            else:
                raise AudioError(f"audio can't take {kind or '?'!r} (it takes: {', '.join(OPS)})")
        except AudioError as exc:
            problems.append(f"{kind or 'edit'}: {exc}")
        except (TypeError, ValueError, KeyError) as exc:
            problems.append(f"{kind or 'edit'}: {exc if isinstance(exc, ValueError) else 'its times or numbers are missing'}")
    if not changes:
        return raw, name, [], problems
    out = _run_ffmpeg(raw, name, filters, fmt, mono)
    new_name = os.path.splitext(os.path.basename(name))[0] + "." + ("ogg" if fmt == "opus" else fmt)
    return out, new_name, changes, problems


def convert(raw: bytes, name: str, to: str) -> Tuple[bytes, str]:
    """Another audio format -- or a video's sound as audio."""
    to = _target("", to) if str(to or "").lower().lstrip(".") in FORMATS else ""
    if not to:
        raise AudioError("audio can be MP3, WAV, OGG (a voice note), M4A or FLAC")
    info(raw, name)                                      # it has sound (else a plain-words error)
    out = _run_ffmpeg(raw, name, [], to)
    return out, os.path.splitext(os.path.basename(name))[0] + "." + ("ogg" if to == "opus" else to)


def from_wav(wav: bytes, to: str, name: str = "voice") -> Tuple[bytes, str]:
    """A spoken WAV (Gink's voice) as MP3, OGG, M4A or FLAC -- for audio Gink makes (/files/make)."""
    to = str(to or "wav").lower().lstrip(".")
    if to == "wav":
        return wav, f"{name}.wav"
    return convert(wav, f"{name}.wav", to)
