"""Local paths, atomic writes and process boundaries."""
import contextlib
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import tempfile
import time

TOOL = Path(__file__).resolve().parents[1]
ROOT = TOOL.parents[1]
DEFAULT_WORKSPACE = ROOT / ".sparkles-studio"
HF_VERSION = "0.10.17"
FFMPEG_VERSION = "9.0.2"
WHISPER_VERSION = "1.9.6"
MODEL_SHA = "a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002"
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}\Z")
VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
AUDIO = {".wav", ".mp3", ".flac", ".m4a", ".aac", ".aiff", ".opus"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp"}
ENV = {key: value for key, value in os.environ.items()
       if key in {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "XDG_CACHE_HOME",
                  "STUDIO_CHROME", "PUPPETEER_EXECUTABLE_PATH",
                  "HYPERFRAMES_BROWSER_PATH", "CHROME_PATH", "SYSTEMROOT"}}
ENV.update(HYPERFRAMES_NO_TELEMETRY="1", DO_NOT_TRACK="1", NO_UPDATE_NOTIFIER="1",
           PUPPETEER_SKIP_DOWNLOAD="1", HYPERFRAMES_NO_UPDATE_CHECK="1",
           HYPERFRAMES_NO_AUTO_INSTALL="1", HYPERFRAMES_SKIP_SKILLS="1", CI="1", LC_ALL="C")


class StudioError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise StudioError(message)


def executable(name):
    path = shutil.which(name)
    require(path, f"Missing {name}. See docs/video-studio/setup.md.")
    return path


def run(args, *, cwd=None, timeout=3600, binary=False, allow_failure=False, output=None):
    start = time.monotonic()
    try:
        result = subprocess.run(
            [str(arg) for arg in args], cwd=cwd, env=ENV, stdin=subprocess.DEVNULL,
            stdout=output if output is not None else subprocess.PIPE,
            stderr=subprocess.PIPE, text=not binary, timeout=timeout, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise StudioError(f"{Path(args[0]).name}: {exc}") from exc
    if result.returncode and not allow_failure:
        detail = result.stderr or result.stdout or ""
        if isinstance(detail, bytes):
            detail = detail.decode(errors="replace")
        raise StudioError(f"{Path(args[0]).name} failed ({result.returncode}): {detail.strip()[-3000:]}")
    return result, round(time.monotonic() - start, 3)


def ff(*args, **kwargs):
    return run([executable("ffmpeg"), "-hide_banner", "-nostdin", "-y", *args], **kwargs)


def input_args(path):
    return ["-protocol_whitelist", "file,pipe", "-format_whitelist",
            "mov,matroska,webm,wav,mp3,flac,aac,aiff,ogg,image2,png_pipe,jpeg_pipe,webp_pipe",
            "-i", path]


def local_file(path, suffixes=None):
    path = Path(path).expanduser().resolve(strict=True)
    require(path.is_file(), "Expected a regular local file.")
    if suffixes:
        require(path.suffix.lower() in suffixes, f"Unsupported media extension {path.suffix}.")
    return path


def slug(value, label="identifier"):
    require(isinstance(value, str) and SLUG.fullmatch(value), f"Invalid {label}.")
    return value


def finite(value, label, low, high):
    require(type(value) in (int, float) and math.isfinite(value) and low <= value <= high,
            f"{label} must be a number from {low} to {high}.")
    return value


def read(path):
    def invalid(value):
        raise StudioError(f"Invalid JSON number {value}.")
    return json.loads(Path(path).read_text(), parse_constant=invalid)


def json_bytes(data):
    return (json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(json_bytes(data)).hexdigest()


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, content):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if isinstance(content, str):
        content = content.encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(content if isinstance(content, bytes) else json_bytes(content))
            stream.flush()
            os.fsync(stream.fileno())
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


@contextlib.contextmanager
def lock(path, *, wait=False):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError as exc:
            raise StudioError("This project is already running. Resume after that process exits.") from exc
        yield


def peak_memory():
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    import sys
    return peak if sys.platform == "darwin" else peak * 1024
