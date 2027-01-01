"""Studio Lens API. Local-first: uploads are analysed in a temp file and
deleted; only summary metadata is kept in history. Link inspection returns
metadata only and never downloads other people's videos.
"""
from __future__ import annotations

import ipaddress
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, store
from .analysis import analyze_video, analyze_wav
from .blueprint import RESOURCES, STYLE_LIBRARY, answer, blueprint

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
MAX_BYTES = 200 * 1024 * 1024
MIN_BYTES = 1024
ALLOWED_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}
# State-changing requests must carry this header. A cross-site form/fetch
# cannot set custom headers without a CORS preflight, which we never grant,
# so this is a cheap CSRF guard for a local-only app.
APP_HEADER = "x-studio-lens"
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

app = FastAPI(title="Studio Lens", version=__version__)


@app.middleware("http")
async def security(request: Request, call_next) -> Response:
    """CSRF header guard on mutations + conservative security headers."""
    if request.method in MUTATING_METHODS and request.headers.get(APP_HEADER) != "1":
        return PlainTextResponse("Missing app header.", status_code=403)
    response = await call_next(request)
    response.headers.update({
        "Content-Security-Policy": (
            "default-src 'self'; img-src 'self' data: https:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        ),
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    })
    return response


def _ffmpeg() -> str | None:
    """Locate an ffmpeg binary (system first, then the bundled wheel)."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _audio(video: Path) -> dict[str, Any] | None:
    """Extract the first 30s of audio to a temp WAV and measure it."""
    exe = _ffmpeg()
    if not exe:
        return None
    wav = video.with_suffix(".wav")
    try:
        subprocess.run(
            [exe, "-i", str(video), "-t", "30", "-vn", "-acodec", "pcm_s16le",
             "-ar", "22050", "-ac", "1", str(wav), "-y"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=60, check=True,
        )
        return analyze_wav(wav)
    except Exception:
        return None
    finally:
        wav.unlink(missing_ok=True)


def _display_name(filename: str | None) -> str:
    """Basename only, length-capped — safe to store and show in history."""
    name = Path(filename or "video").name.strip() or "video"
    return name[:120]


@app.get("/api/health")
def health() -> dict[str, Any]:
    """Liveness + version + whether audio extraction is available."""
    return {"ok": True, "version": __version__, "ffmpeg": bool(_ffmpeg())}


@app.get("/api/styles")
def styles() -> dict[str, Any]:
    """The static style library and free creator resources."""
    return {"styles": STYLE_LIBRARY, "resources": RESOURCES}


@app.post("/api/analyze")
async def analyze(file: UploadFile = File(...)) -> dict[str, Any]:
    """Analyse one uploaded video. The file is streamed to a temp file
    (size cap enforced while streaming, so a huge upload never fills RAM),
    measured, and deleted with the temp directory.
    """
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(400, "Please upload MP4, MOV, WebM, MKV or AVI.")

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"video{suffix}"
        size = 0
        with path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(
                        413, "Video is over 200 MB. Trim or compress it first.")
                out.write(chunk)
        if size < MIN_BYTES:
            raise HTTPException(400, "That file looks empty.")
        try:
            result = analyze_video(path)
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc
        audio = _audio(path)

    result["audio"] = audio
    result["blueprint"] = blueprint(result, audio)
    summary = {key: result[key] for key in (
        "duration_seconds", "dominant_color_style", "pacing",
        "avg_brightness", "avg_contrast", "motion_label")}
    result["name"] = _display_name(file.filename)
    result["history_id"] = store.save(result["name"], summary)
    return result


class Ask(BaseModel):
    """Assistant question; ``result`` is the caller's last analysis, if any."""

    question: str = Field(max_length=500)
    result: dict[str, Any] | None = None


@app.post("/api/ask")
def ask(body: Ask) -> dict[str, str]:
    """Answer an editing question with the rule-based assistant."""
    if not body.question.strip():
        raise HTTPException(400, "Ask something first.")
    return {"answer": answer(body.question, body.result),
            "engine": "rule-based, no AI model"}


class Link(BaseModel):
    url: str = Field(max_length=2048)


def _is_private_host(hostname: str) -> bool:
    """True for localhost / private / loopback / link-local literal hosts.

    Link inspection must never be usable to probe the user's own network.
    (Hostnames that merely resolve to private addresses are yt-dlp's and
    the OS resolver's domain; literal addresses and localhost are blocked.)
    """
    host = hostname.strip().lower().rstrip(".")
    if host in {"localhost"} or host.endswith(".localhost") or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved


@app.post("/api/link-info")
def link_info(body: Link) -> dict[str, Any]:
    """Metadata only — Studio Lens does not download other people's videos."""
    parsed = urlparse(body.url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HTTPException(400, "Paste a full http(s) link.")
    if _is_private_host(parsed.hostname):
        raise HTTPException(400, "That link points to a local/private address, so it cannot be inspected.")
    try:
        import yt_dlp
    except ImportError as exc:
        raise HTTPException(
            501, "yt-dlp is not installed. Install requirements, or upload the file instead."
        ) from exc
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True,
                               "skip_download": True, "socket_timeout": 15}) as ydl:
            info = ydl.extract_info(body.url.strip(), download=False) or {}
    except Exception as exc:
        raise HTTPException(
            400, f"Could not read that link ({type(exc).__name__}). Upload the file instead."
        ) from exc
    return {
        "title": info.get("title", "Unknown"),
        "uploader": info.get("uploader") or info.get("channel", "Unknown"),
        "duration": info.get("duration"),
        "view_count": info.get("view_count"),
        "thumbnail": info.get("thumbnail"),
        "note": "Metadata only. For the full frame analysis, upload the video file.",
    }


@app.get("/api/history")
def history() -> dict[str, Any]:
    """Recent analysis summaries (metadata only, newest first)."""
    return {"items": store.list_history()}


@app.delete("/api/history/{item_id}")
def delete_history(item_id: int) -> dict[str, bool]:
    """Delete one history entry."""
    return {"deleted": store.delete(item_id)}


@app.get("/")
def index() -> FileResponse:
    """Serve the single-page frontend."""
    return FileResponse(FRONTEND / "index.html")


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
