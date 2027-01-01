import os
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["STUDIO_LENS_DATA_DIR"] = "/tmp/studio-lens-test-data"

from backend.analysis import (analyze_wav, aspect_label, color_style,  # noqa: E402
                              frame_stats, pacing, palette, scene_cuts)
from backend.blueprint import answer, blueprint  # noqa: E402


def solid(b, g, r, h=60, w=90):
    f = np.zeros((h, w, 3), dtype=np.uint8)
    f[:] = (b, g, r)
    return f


def test_color_styles():
    assert color_style(solid(128, 128, 128)) == "Black & White"
    assert color_style(solid(30, 90, 200)) in ("Warm", "Sepia / Vintage")
    assert color_style(solid(220, 90, 30)) == "Cool"


def test_stats_and_palette():
    s = frame_stats(solid(0, 0, 255))
    assert s["mean_rgb"] == [255, 0, 0] and s["saturation"] > 200
    pal = palette([solid(0, 0, 255), solid(255, 0, 0)])
    assert len(pal) == 2 and abs(sum(p["share"] for p in pal) - 100) < 1


def test_cuts_and_pacing():
    grays = [np.full((40, 60), 200, np.uint8)] * 3 + [np.full((40, 60), 10, np.uint8)] * 3
    cuts = scene_cuts(grays, [0, .5, 1, 1.5, 2, 2.5])
    assert len(cuts) == 1 and cuts[0]["type"] == "Fade to black"
    assert pacing(60, cuts * 30)["label"] == "Fast-cut"
    assert aspect_label(1080, 1920)["fit"] == ["Reels", "Shorts", "TikTok"]


def test_wav(tmp_path):
    p = tmp_path / "tone.wav"
    sr = 22050
    y = (np.sin(2 * np.pi * 440 * np.arange(sr) / sr) * 16000).astype(np.int16)
    with wave.open(str(p), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(y.tobytes())
    a = analyze_wav(p)
    assert a["loudness_dbfs"] is not None and a["silence_percent"] < 10


def test_blueprint_and_assistant():
    result = {"dominant_color_style": "Warm", "pacing": pacing(30, []),
              "avg_contrast": 80, "motion_label": "Mostly static",
              "text_overlay_heuristic": False, "aspect": aspect_label(1920, 1080),
              "width": 1920, "height": 1080}
    cards = blueprint(result)
    assert any("Warm" in c["title"] for c in cards)
    assert "Zoom" in answer("how to zoom transition")
    assert "rule-based" in answer("what is the meaning of life")


def test_api(tmp_path):
    cv2 = pytest.importorskip("cv2")
    from fastapi.testclient import TestClient
    from backend.main import app
    video = tmp_path / "clip.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 10, (160, 90))
    for i in range(30):
        writer.write(solid(30, 90, 200, 90, 160) if i < 15 else solid(220, 60, 20, 90, 160))
    writer.release()
    client = TestClient(app)
    assert client.get("/api/health").json()["ok"]
    assert client.get("/").status_code == 200
    assert client.post("/api/ask", json={"question": "music?"}).status_code == 403  # header guard
    with open(video, "rb") as fh:
        r = client.post("/api/analyze", headers={"X-Studio-Lens": "1"},
                        files={"file": ("clip.mp4", fh, "video/mp4")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["samples"] > 0 and d["palette"] and d["blueprint"]
    assert client.get("/api/history").json()["items"]
