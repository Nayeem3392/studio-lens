"""Studio Lens v4 API. Local-first: uploads are analysed in a temp file
and deleted; only summary metadata is kept in history."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, store
from .analysis import analyze_video, analyze_wav
from .blueprint import RESOURCES, STYLE_LIBRARY, answer, blueprint

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
MAX_BYTES = 200 * 1024 * 1024
ALLOWED = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}

app = FastAPI(title="Studio Lens", version=__version__)


@app.middleware("http")
async def security(request: Request, call_next):
    if request.method == "POST" and request.headers.get("x-studio-lens") != "1":
        return PlainTextResponse("Missing app header.", status_code=403)
    resp = await call_next(request)
    resp.headers.update({
        "Content-Security-Policy": "default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
    })
    return resp


def _ffmpeg() -> str | None:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _audio(video: Path) -> dict | None:
    exe = _ffmpeg()
    if not exe:
        return None
    wav = video.with_suffix(".wav")
    try:
        subprocess.run([exe, "-i", str(video), "-t", "30", "-vn", "-acodec", "pcm_s16le",
                        "-ar", "22050", "-ac", "1", str(wav), "-y"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=True)
        return analyze_wav(wav)
    except Exception:
        return None
    finally:
        wav.unlink(missing_ok=True)


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__, "ffmpeg": bool(_ffmpeg())}


@app.get("/api/styles")
def styles():
    return {"styles": STYLE_LIBRARY, "resources": RESOURCES}


@app.post("/api/analyze")
async def analyze(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(400, "Please upload MP4, MOV, WebM, MKV or AVI.")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Video is over 200 MB. Trim or compress it first.")
    if len(data) < 1024:
        raise HTTPException(400, "That file looks empty.")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"video{suffix}"
        path.write_bytes(data)
        try:
            result = analyze_video(path)
        except (ValueError, RuntimeError) as e:
            raise HTTPException(400, str(e))
        audio = _audio(path)
    result["audio"] = audio
    result["blueprint"] = blueprint(result, audio)
    summary = {k: result[k] for k in ("duration_seconds", "dominant_color_style", "pacing",
                                       "avg_brightness", "avg_contrast", "motion_label")}
    result["history_id"] = store.save(file.filename or "video", summary)
    result["name"] = file.filename
    return result


class Ask(BaseModel):
    question: str
    result: dict | None = None


@app.post("/api/ask")
def ask(body: Ask):
    if not body.question.strip():
        raise HTTPException(400, "Ask something first.")
    return {"answer": answer(body.question, body.result), "engine": "rule-based, no AI model"}


class Link(BaseModel):
    url: str


@app.post("/api/link-info")
def link_info(body: Link):
    """Metadata only — Studio Lens does not download other people's videos."""
    if not body.url.startswith(("http://", "https://")):
        raise HTTPException(400, "Paste a full http(s) link.")
    try:
        import yt_dlp
    except ImportError:
        raise HTTPException(501, "yt-dlp is not installed. Install requirements, or upload the file instead.")
    try:
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True,
                               "socket_timeout": 15}) as ydl:
            info = ydl.extract_info(body.url, download=False) or {}
    except Exception as e:
        raise HTTPException(400, f"Could not read that link ({type(e).__name__}). Upload the file instead.")
    return {"title": info.get("title", "Unknown"), "uploader": info.get("uploader") or info.get("channel", "Unknown"),
            "duration": info.get("duration"), "view_count": info.get("view_count"),
            "thumbnail": info.get("thumbnail"),
            "note": "Metadata only. For the full frame analysis, upload the video file."}


@app.get("/api/history")
def history():
    return {"items": store.list_history()}


@app.delete("/api/history/{item_id}")
def delete_history(item_id: int):
    return {"deleted": store.delete(item_id)}


@app.get("/")
def index():
    return FileResponse(FRONTEND / "index.html")


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
