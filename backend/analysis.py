"""Frame/audio analysis. Pure NumPy where possible; OpenCV only for decode.

Every number here is measured from the pixels/samples. Heuristics are
labelled as heuristics in the API response — nothing is invented.
"""
from __future__ import annotations

import base64
import math
import wave
from collections import Counter
from pathlib import Path

import numpy as np

try:
    import cv2
except Exception:  # pragma: no cover - exercised only without OpenCV
    cv2 = None

# Frames are sampled down to this size before measuring: fast on CPU-only
# laptops, plenty for colour/cut/motion statistics.
SAMPLE_WIDTH, SAMPLE_HEIGHT = 320, 180
HARD_CUT_DIFF = 26.0  # mean absolute grayscale difference that counts as a cut


# ---------- per-frame measurements (BGR uint8 frames) ----------

def frame_stats(frame: np.ndarray) -> dict:
    """Brightness, contrast, saturation, sharpness and mean RGB of one frame.

    ``frame`` is a BGR uint8 array (OpenCV channel order); values are on the
    usual 0-255 scale. Tiny frames (<3px) report sharpness 0 rather than
    failing on the Laplacian slice.
    """
    f = frame.astype(np.float64)
    b, g, r = f[:, :, 0], f[:, :, 1], f[:, :, 2]
    gray = 0.114 * b + 0.587 * g + 0.299 * r
    mx, mn = f.max(axis=2), f.min(axis=2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1) * 255, 0)
    # sharpness: variance of a simple Laplacian (needs at least 3x3)
    if gray.shape[0] >= 3 and gray.shape[1] >= 3:
        lap = (-4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1]
               + gray[1:-1, :-2] + gray[1:-1, 2:])
        sharpness = round(float(lap.var()), 1)
    else:
        sharpness = 0.0
    return {
        "brightness": round(float(gray.mean()), 1),
        "contrast": round(float(gray.std()), 1),
        "saturation": round(float(sat.mean()), 1),
        "sharpness": sharpness,
        "mean_rgb": [round(float(r.mean())), round(float(g.mean())), round(float(b.mean()))],
    }


def color_style(frame: np.ndarray) -> str:
    """Classify one frame's colour look from its measured channel means.

    Returns a style-library name (or "Warm"/"Cool", which the blueprint
    maps to the matching library entry).
    """
    s = frame_stats(frame)
    r, g, b = s["mean_rgb"]
    if s["saturation"] < 18:
        return "Black & White"
    if r > g > b and r - b > 45 and s["saturation"] < 90:
        return "Sepia / Vintage"
    # teal shadows + warm highlights check on pixel groups
    f = frame.astype(np.float64)
    lum = f.mean(axis=2)
    dark, bright = lum < 90, lum > 165
    if dark.sum() > 200 and bright.sum() > 200:
        db, dg, dr = (f[:, :, i][dark].mean() for i in range(3))
        bb, bg, br = (f[:, :, i][bright].mean() for i in range(3))
        if db > dr + 8 and br > bb + 8:
            return "Teal & Orange"
    if r - b > 18:
        return "Warm"
    if b - r > 18:
        return "Cool"
    if s["saturation"] > 110:
        return "Vivid / Neon"
    return "Natural"


def palette(frames: list[np.ndarray], colors: int = 6) -> list[dict]:
    """Quantised dominant colours across sampled frames (measured, not AI)."""
    if not frames:
        return []
    px = np.concatenate([f.reshape(-1, 3)[::37] for f in frames]).astype(int)
    q = (px // 32) * 32 + 16
    counts = Counter(map(tuple, q.tolist()))
    total = sum(counts.values())
    out = []
    for (b, g, r), n in counts.most_common(colors):
        out.append({"hex": f"#{r:02x}{g:02x}{b:02x}", "share": round(n / total * 100, 1)})
    return out


def scene_cuts(grays: list[np.ndarray], times: list[float],
               threshold: float = HARD_CUT_DIFF) -> list[dict]:
    """Detect cuts between consecutive sampled grayscale frames.

    A jump to/from near-black is labelled a fade; any other large mean
    difference is a hard cut. ``times[i]`` is the timestamp of ``grays[i]``.
    """
    cuts = []
    for i in range(1, len(grays)):
        diff = float(np.abs(grays[i].astype(float) - grays[i - 1].astype(float)).mean())
        prev_b, curr_b = float(grays[i - 1].mean()), float(grays[i].mean())
        kind = None
        if prev_b > 90 and curr_b < 22:
            kind = "Fade to black"
        elif prev_b < 22 and curr_b > 90:
            kind = "Fade from black"
        elif diff > threshold:
            kind = "Hard cut"
        if kind:
            cuts.append({"time": round(times[i], 2), "type": kind, "strength": round(diff, 1)})
    return cuts


def motion_score(grays: list[np.ndarray]) -> float:
    """Median frame-to-frame difference, ignoring hard cuts (0 = static)."""
    if len(grays) < 2:
        return 0.0
    diffs = [float(np.abs(grays[i].astype(float) - grays[i - 1].astype(float)).mean())
             for i in range(1, len(grays))]
    # exclude hard cuts so one cut does not fake "camera motion"
    calm = [d for d in diffs if d <= HARD_CUT_DIFF] or diffs
    return round(float(np.median(calm)), 2)


def text_overlay_heuristic(frame: np.ndarray) -> bool:
    """Edge density in top/bottom bands. A heuristic, labelled as such."""
    if frame.shape[0] < 4 or frame.shape[1] < 2:
        return False
    gray = frame.mean(axis=2)
    edges = np.abs(np.diff(gray, axis=1)) > 40
    h = edges.shape[0]
    top = edges[: max(1, int(h * 0.28))].mean()
    bottom = edges[int(h * 0.72):].mean()
    return bool(top > 0.06 or bottom > 0.06)


def aspect_label(w: int, h: int) -> dict:
    """Reduced aspect ratio plus which platforms that shape fits."""
    if not w or not h:
        return {"ratio": "unknown", "fit": []}
    ratio = w / h
    fits = []
    if abs(ratio - 9 / 16) < 0.06:
        fits = ["Reels", "Shorts", "TikTok"]
    elif abs(ratio - 16 / 9) < 0.06:
        fits = ["YouTube", "Desktop"]
    elif abs(ratio - 1) < 0.06:
        fits = ["Feed post"]
    elif ratio < 1:
        fits = ["Vertical feed"]
    else:
        fits = ["Landscape feed"]
    g = math.gcd(w, h)
    return {"ratio": f"{w // g}:{h // g}", "fit": fits}


def pacing(duration: float, cuts: list[dict]) -> dict:
    """Shot count, cuts/minute, average shot length and a pacing label."""
    shots = len(cuts) + 1
    return {
        "shots": shots,
        "cuts_per_minute": round(len(cuts) / duration * 60, 1) if duration else 0,
        "avg_shot_seconds": round(duration / shots, 1) if duration else 0,
        "label": ("Fast-cut" if duration and len(cuts) / duration * 60 >= 20
                  else "Steady" if duration and len(cuts) / duration * 60 >= 6 else "Slow / cinematic"),
    }


# ---------- audio (WAV via stdlib; tempo only if librosa present) ----------

def analyze_wav(path: str | Path) -> dict | None:
    """Measure loudness/silence/speech-likeness of a 16-bit PCM WAV file.

    Returns None for unreadable/unsupported files. Tempo is only filled in
    when the optional (heavy) librosa is already installed.
    """
    try:
        with wave.open(str(path), "rb") as wf:
            sr, n, ch, width = wf.getframerate(), wf.getnframes(), wf.getnchannels(), wf.getsampwidth()
            raw = wf.readframes(n)
    except Exception:
        return None
    if width != 2 or n == 0:
        return None
    y = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    if ch > 1:
        y = y.reshape(-1, ch).mean(axis=1)
    rms = float(np.sqrt(np.mean(y ** 2)))
    # silence share in 100ms windows
    win = max(1, sr // 10)
    frames = [y[i:i + win] for i in range(0, len(y), win)]
    silent = sum(1 for f in frames if len(f) and np.sqrt(np.mean(f ** 2)) < 0.01)
    zcr = float(np.mean(np.abs(np.diff(np.sign(y))) > 0))
    result = {
        "loudness_dbfs": round(20 * math.log10(rms), 1) if rms > 0 else None,
        "silence_percent": round(silent / max(len(frames), 1) * 100, 1),
        "speech_like": bool(zcr > 0.08),
        "tempo_bpm": None,
        "tempo_note": "Install librosa for tempo detection.",
    }
    try:
        import librosa  # optional, heavy — only if already installed
        tempo, _ = librosa.beat.beat_track(y=y.astype(np.float32), sr=sr)
        result["tempo_bpm"] = round(float(np.atleast_1d(tempo)[0]))
        result["tempo_note"] = "Estimated with librosa beat tracking."
    except Exception:
        pass
    return result


# ---------- full video ----------

def _thumb(frame: np.ndarray) -> str | None:
    if cv2 is None:
        return None
    small = cv2.resize(frame, (320, max(1, int(320 * frame.shape[0] / frame.shape[1]))))
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 72])
    return "data:image/jpeg;base64," + base64.b64encode(buf).decode() if ok else None


def analyze_video(path: str | Path, max_samples: int = 240) -> dict:
    """Sample up to ``max_samples`` frames and measure the whole video.

    Raises RuntimeError without OpenCV, ValueError for unreadable files.
    """
    if cv2 is None:
        raise RuntimeError("OpenCV is not installed. Run: pip install -r requirements.txt")
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("Could not open this video. Try MP4, MOV, WebM, MKV or AVI.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    duration = total / fps if fps and total else 0
    step = max(1, total // max_samples) if total else max(1, int(fps // 2) if fps else 15)

    frames, grays, times, stats = [], [], [], []
    idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % step == 0:
                small = cv2.resize(frame, (SAMPLE_WIDTH, SAMPLE_HEIGHT))
                frames.append(small)
                grays.append(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
                times.append(idx / fps if fps else len(times) * 0.5)
                stats.append(frame_stats(small))
            idx += 1
    finally:
        cap.release()
    if not frames:
        raise ValueError("No frames could be read from this video.")
    if not duration:
        duration = times[-1] if times else 0

    votes = Counter(color_style(f) for f in frames)
    cuts = scene_cuts(grays, times)
    motion = motion_score(grays)
    # thumbnails: first frame, each cut (max 8), last frame
    thumb_idx = sorted({0, len(frames) - 1} |
                       {min(range(len(times)), key=lambda i: abs(times[i] - c["time"])) for c in cuts[:8]})
    return {
        "duration_seconds": round(duration, 1),
        "fps": round(fps, 2),
        "width": width, "height": height,
        "aspect": aspect_label(width, height),
        "samples": len(frames),
        "dominant_color_style": votes.most_common(1)[0][0],
        "color_style_votes": dict(votes),
        "palette": palette(frames),
        "avg_brightness": round(float(np.mean([s["brightness"] for s in stats])), 1),
        "avg_contrast": round(float(np.mean([s["contrast"] for s in stats])), 1),
        "avg_saturation": round(float(np.mean([s["saturation"] for s in stats])), 1),
        "avg_sharpness": round(float(np.mean([s["sharpness"] for s in stats])), 1),
        "brightness_timeline": [{"t": round(t, 1), "v": s["brightness"]} for t, s in zip(times, stats)],
        "motion_score": motion,
        "motion_label": ("High movement" if motion > 6
                         else "Gentle movement" if motion > 2 else "Mostly static"),
        "cuts": cuts,
        "pacing": pacing(duration, cuts),
        "text_overlay_heuristic": bool(np.mean([text_overlay_heuristic(f) for f in frames[::5]]) > 0.4),
        "thumbnails": [{"time": round(times[i], 1), "src": _thumb(frames[i])} for i in thumb_idx],
        "honesty": "Colour, brightness, cuts and motion are measured from sampled frames. "
                   "Text overlay is an edge-density heuristic, not OCR.",
    }
