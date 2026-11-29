"""
Watching a whole video from a link (0.1.166): frames from across all of it, looked at together, and what's said in it
-- the first 30 minutes of a film -- heard by Whisper. web_reader downloads the file (through its safety checks:
ffmpeg never fetches anything itself) and hands this module the file on disk.

ffmpeg does the work: the system's, or the one the imageio-ffmpeg package ships (Gink's server image installs it).
Without ffmpeg nothing here runs and a link's video is heard the old way (small files only).

Frames are taken with fast seeks (each a short ffmpeg run, never a decode of the whole film), shrunk, and tiled 3x3
into at most two contact sheets -- one look at the vision model for the whole video. Times are said in words beside
the pictures, so no fonts are needed on the server.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from typing import List, Optional, Tuple

FRAMES = 18               # frames looked at, from across the whole video (two sheets of 3x3)
SHEET_COLS, SHEET_ROWS = 3, 3
TILE_W, TILE_H = 448, 252
HEAR_MAX_SECONDS = 1800   # what's said in the first 30 minutes (a film's start; a clip's whole)
RUN_SECONDS = 25          # one ffmpeg run at most


def ffmpeg_path() -> str:
    """ffmpeg on this machine ("" when there's none)."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg                            # a static ffmpeg in a pip package (Gink's server image)
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return ""


def _run(args: list, seconds: float = RUN_SECONDS, want_out: bool = True) -> Tuple[int, bytes, str]:
    exe = ffmpeg_path()
    if not exe:
        return -1, b"", "no ffmpeg"
    # file: only -- ffmpeg never opens a network address or another protocol from what a link gave it
    cmd = [exe, "-hide_banner", "-nostdin", "-protocol_whitelist", "file,pipe"] + args
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE if want_out else subprocess.DEVNULL, stderr=subprocess.PIPE,
                           timeout=seconds)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return -1, b"", type(exc).__name__
    return p.returncode, p.stdout or b"", (p.stderr or b"").decode("utf-8", "replace")


_DURATION = re.compile(r"Duration:\s*(\d+):(\d\d):(\d\d(?:\.\d+)?)")
_STREAM = re.compile(r"Stream #\d+:\d+(?:\[[^\]]*\])?(?:\([^)]*\))?: (Video|Audio): ([^\n]*)")


def media_info(path: str) -> dict:
    """{"duration": seconds (0 when unknown), "video": bool, "audio": bool, "size": "1280x720"} of a media file."""
    _code, _out, err = _run(["-i", path], seconds=15, want_out=False)       # "ffmpeg -i" says it, then stops
    info = {"duration": 0.0, "video": False, "audio": False, "size": ""}
    m = _DURATION.search(err)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    for kind, rest in _STREAM.findall(err):
        if kind == "Video" and "attached pic" not in rest:                # a song's cover isn't a video
            info["video"] = True
            size = re.search(r"\b(\d{2,5})x(\d{2,5})\b", rest)
            if size and not info["size"]:
                info["size"] = f"{size.group(1)}x{size.group(2)}"
        elif kind == "Audio":
            info["audio"] = True
    return info


def frame_times(duration: float, count: int = FRAMES) -> List[float]:
    """When to take each frame: spread over the whole video, the very start and end left out (black, titles)."""
    if duration <= 0:
        return [0.0]
    count = max(1, min(count, int(duration) + 1))
    if count == 1:
        return [min(1.0, duration / 2)]
    start, end = min(0.5, duration * 0.02), max(0.0, duration - min(1.0, duration * 0.03))
    step = (end - start) / (count - 1)
    return [round(start + i * step, 2) for i in range(count)]


def frames(path: str, times: List[float]) -> List[Tuple[float, bytes]]:
    """(time, JPEG) for each time that gave a picture -- a fast seek and one frame each."""
    out = []
    for t in times:
        code, jpg, _err = _run(["-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-an",
                                "-vf", f"scale={TILE_W}:{TILE_H}:force_original_aspect_ratio=decrease,"
                                       f"pad={TILE_W}:{TILE_H}:(ow-iw)/2:(oh-ih)/2:color=black",
                                "-q:v", "5", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"], seconds=15)
        if code == 0 and jpg[:2] == b"\xff\xd8":
            out.append((t, jpg))
    return out


def sheets(shots: List[Tuple[float, bytes]]) -> List[Tuple[List[float], bytes]]:
    """The frames tiled 3x3 (reading order), each sheet with the times of its frames."""
    per = SHEET_COLS * SHEET_ROWS
    out = []
    for start in range(0, len(shots), per):
        group = shots[start:start + per]
        with tempfile.TemporaryDirectory(prefix="gink-sheet-") as tmp:
            for i, (_t, jpg) in enumerate(group):
                with open(os.path.join(tmp, f"f{i:02d}.jpg"), "wb") as f:
                    f.write(jpg)
            cols = min(SHEET_COLS, len(group))
            rows = (len(group) + cols - 1) // cols
            code, jpg, _err = _run(["-framerate", "1", "-i", os.path.join(tmp, "f%02d.jpg"), "-vf",
                                    f"tile={cols}x{rows}:padding=6:color=white", "-frames:v", "1", "-q:v", "4",
                                    "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"], seconds=20)
        if code == 0 and jpg[:2] == b"\xff\xd8":
            out.append(([t for t, _ in group], jpg))
    return out


def audio_for_listening(path: str, max_seconds: int = HEAR_MAX_SECONDS) -> Tuple[bytes, str]:
    """The sound, small for Whisper: mono 16 kHz (Opus in Ogg; MP3 where this ffmpeg has no Opus). (b"", "") if none."""
    for codec, fmt, mime, rate in (("libopus", "ogg", "audio/ogg", "24k"), ("libmp3lame", "mp3", "audio/mpeg", "32k")):
        code, data, err = _run(["-i", path, "-vn", "-ac", "1", "-ar", "16000", "-t", str(int(max_seconds)),
                                "-c:a", codec, "-b:a", rate, "-f", fmt, "pipe:1"], seconds=90)
        if code == 0 and len(data) > 1000:
            return data, mime
        if "Unknown encoder" not in err and "Encoder not found" not in err:
            break                                        # no sound in it (or a broken file): not another codec
    return b"", ""


def mmss(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def sheet_words(sheet_times: List[List[float]]) -> str:
    """How the contact sheets are laid out, for the vision model."""
    lines, n = [], 0
    for i, times in enumerate(sheet_times, 1):
        first = n + 1
        n += len(times)
        lines.append(f"Picture {i} holds frames {first}-{n}, read left to right, top to bottom, taken at "
                     + ", ".join(mmss(t) for t in times) + ".")
    return " ".join(lines)


def available() -> bool:
    return bool(ffmpeg_path())


def temp_file(suffix: str = "") -> str:
    fd, path = tempfile.mkstemp(prefix="gink-watch-", suffix=suffix)
    os.close(fd)
    return path


def forget(path: Optional[str]) -> None:
    if path:
        try:
            os.remove(path)
        except OSError:
            pass
