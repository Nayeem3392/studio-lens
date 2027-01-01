"""Expanded coverage: analysis edges, blueprint branches, store, API guards,
and the frontend accessibility/design contract."""
import json
import os
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("STUDIO_LENS_DATA_DIR", "/tmp/studio-lens-test-data")

from backend import store  # noqa: E402
from backend.analysis import (analyze_wav, aspect_label, color_style,  # noqa: E402
                              frame_stats, motion_score, pacing, palette,
                              scene_cuts, text_overlay_heuristic)
from backend.blueprint import STYLE_LIBRARY, answer, blueprint  # noqa: E402
from backend.main import _display_name, _is_private_host  # noqa: E402

HEADERS = {"X-Studio-Lens": "1"}


def solid(b, g, r, h=60, w=90):
    frame = np.zeros((h, w, 3), dtype=np.uint8)
    frame[:] = (b, g, r)
    return frame


def gray(value, h=40, w=60):
    return np.full((h, w), value, np.uint8)


# ---------- analysis edges ----------

def test_frame_stats_black_and_tiny_frames():
    black = frame_stats(solid(0, 0, 0))
    assert black["brightness"] == 0 and black["contrast"] == 0
    tiny = frame_stats(solid(10, 20, 30, h=2, w=2))  # must not crash
    assert tiny["sharpness"] == 0.0 and tiny["mean_rgb"] == [30, 20, 10]


def test_color_style_vivid_and_teal_orange():
    assert color_style(solid(0, 255, 0)) == "Vivid / Neon"
    frame = solid(100, 80, 30)           # dark teal-ish top half (BGR)
    frame[30:] = (80, 170, 255)          # bright warm bottom half
    assert color_style(frame) == "Teal & Orange"
    assert color_style(solid(128, 129, 130)) == "Black & White"


def test_palette_empty_and_limit():
    assert palette([]) == []
    frames = [solid(0, 0, 255), solid(255, 0, 0), solid(0, 255, 0), solid(0, 255, 255)]
    pal = palette(frames, colors=2)
    assert len(pal) == 2
    assert all(p["hex"].startswith("#") and len(p["hex"]) == 7 for p in pal)


def test_scene_cut_kinds():
    fade_in = scene_cuts([gray(5), gray(5), gray(200)], [0, 0.5, 1.0])
    assert [c["type"] for c in fade_in] == ["Fade from black"]
    hard = scene_cuts([gray(100), gray(170)], [0, 0.5])
    assert hard[0]["type"] == "Hard cut" and hard[0]["time"] == 0.5
    assert scene_cuts([gray(120)] * 4, [0, 1, 2, 3]) == []
    assert scene_cuts([gray(120)], [0]) == []
    assert scene_cuts([], []) == []


def test_motion_ignores_hard_cuts():
    # One huge jump (a cut) must not fake camera motion.
    assert motion_score([gray(50), gray(50), gray(240), gray(240)]) == 0.0
    assert motion_score([gray(50)]) == 0.0
    assert motion_score([]) == 0.0
    drifting = [gray(50 + i * 3) for i in range(6)]
    assert motion_score(drifting) == 3.0


def test_text_overlay_heuristic_bands():
    plain = solid(128, 128, 128, h=100, w=160)
    assert text_overlay_heuristic(plain) is False
    captioned = plain.copy()
    captioned[80:, ::4] = 255  # busy stripes in the bottom band
    captioned[80:, 2::4] = 0
    assert text_overlay_heuristic(captioned) is True
    assert text_overlay_heuristic(solid(0, 0, 0, h=2, w=2)) is False


@pytest.mark.parametrize("w,h,ratio,fit", [
    (1920, 1080, "16:9", ["YouTube", "Desktop"]),
    (1080, 1080, "1:1", ["Feed post"]),
    (864, 1080, "4:5", ["Vertical feed"]),
    (1440, 1080, "4:3", ["Landscape feed"]),
    (0, 1080, "unknown", []),
    (1080, 0, "unknown", []),
])
def test_aspect_label(w, h, ratio, fit):
    assert aspect_label(w, h) == {"ratio": ratio, "fit": fit}


def test_pacing_labels_and_zero_duration():
    assert pacing(0, []) == {"shots": 1, "cuts_per_minute": 0,
                              "avg_shot_seconds": 0, "label": "Slow / cinematic"}
    steady = pacing(60, [{"time": i} for i in range(10)])
    assert steady["label"] == "Steady" and steady["shots"] == 11
    slow = pacing(120, [{"time": 30}])
    assert slow["label"] == "Slow / cinematic" and slow["avg_shot_seconds"] == 60.0


def _write_wav(path, samples, channels=1, width=2, sr=22050):
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(width)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())


def test_wav_silence_stereo_and_invalid(tmp_path):
    silent = tmp_path / "silent.wav"
    _write_wav(silent, np.zeros(22050, dtype=np.int16))
    result = analyze_wav(silent)
    assert result["loudness_dbfs"] is None and result["silence_percent"] == 100.0

    stereo = tmp_path / "stereo.wav"
    tone = (np.sin(2 * np.pi * 440 * np.arange(22050) / 22050) * 16000).astype(np.int16)
    _write_wav(stereo, np.column_stack([tone, tone]).ravel(), channels=2)
    assert analyze_wav(stereo)["silence_percent"] < 10

    assert analyze_wav(tmp_path / "missing.wav") is None
    junk = tmp_path / "junk.wav"
    junk.write_bytes(b"not a wav file at all")
    assert analyze_wav(junk) is None


# ---------- blueprint + assistant ----------

def _result(**overrides):
    base = {"dominant_color_style": "Natural", "pacing": pacing(30, []),
            "avg_contrast": 50, "motion_label": "Mostly static",
            "motion_score": 0.5, "text_overlay_heuristic": False,
            "aspect": aspect_label(1920, 1080), "width": 1920, "height": 1080}
    return {**base, **overrides}


def test_blueprint_warm_cool_aliases_use_matching_steps():
    warm = blueprint(_result(dominant_color_style="Warm"))[0]
    assert "Temperature +25" in warm["steps"][0]  # Warm Golden Hour, not Natural
    cool = blueprint(_result(dominant_color_style="Cool"))[0]
    assert "Cinematic Blue" in cool["steps"][0]
    unknown = blueprint(_result(dominant_color_style="Something New"))[0]
    assert unknown["steps"] == STYLE_LIBRARY[-1]["steps"]  # Natural fallback


def test_blueprint_branches():
    cards = blueprint(
        _result(avg_contrast=20, motion_label="Gentle movement",
                text_overlay_heuristic=True),
        audio={"tempo_bpm": 140, "silence_percent": 60},
    )
    titles = [c["title"] for c in cards]
    assert "Soft / low contrast" in titles
    assert "Camera: Gentle movement" in titles
    assert "Likely text / captions on screen" in titles
    assert any("fast / energetic" in t and "140 BPM" in t for t in titles)
    assert "Lots of silence" in titles
    assert any(t.startswith("Format fit: YouTube") for t in titles)

    calm = blueprint(_result(), audio={"tempo_bpm": 70, "silence_percent": None})
    assert any("slow / calm" in c["title"] for c in calm)
    assert blueprint(_result(), audio=None)  # no audio must not crash


@pytest.mark.parametrize("question,fragment", [
    ("add sparkles please", "Sparkles"),
    ("green screen help", "Chroma Key"),
    ("best export settings?", "1080x1920"),
    ("how to stabilise shaky video", "Stabilize"),
    ("caption fonts", "Auto captions"),
])
def test_assistant_topics(question, fragment):
    assert fragment in answer(question)


def test_assistant_music_quotes_measured_tempo_and_survives_no_audio():
    with_tempo = answer("which music bpm?", {"audio": {"tempo_bpm": 128}})
    assert "128 BPM" in with_tempo
    # Regression: result with audio=None used to raise AttributeError.
    assert "YouTube Audio Library" in answer("music?", {"audio": None})
    assert "rule-based" in answer("unrelated question", None)


# ---------- store ----------

def test_store_crud_order_and_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    assert store.list_history() == []
    first = store.save("a.mp4", {"duration_seconds": 3})
    second = store.save("b.mp4", {"duration_seconds": 5})
    items = store.list_history()
    assert [i["id"] for i in items] == [second, first]  # newest first
    assert items[0]["summary"]["duration_seconds"] == 5
    assert len(store.list_history(limit=1)) == 1
    assert len(store.list_history(limit=10_000)) == 2  # clamped, no crash
    assert store.delete(first) is True
    assert store.delete(first) is False  # already gone
    assert [i["name"] for i in store.list_history()] == ["b.mp4"]


# ---------- API guards ----------

@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from backend.main import app
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    return TestClient(app)


def test_health_and_security_headers(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["version"] == "4.1.0"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in response.headers["content-security-policy"]


def test_styles_shape(client):
    data = client.get("/api/styles").json()
    assert len(data["styles"]) == len(STYLE_LIBRARY)
    assert all(s["name"] and s["steps"] and s["swatches"] for s in data["styles"])
    assert all(r["url"].startswith("https://") for r in data["resources"])


def test_mutations_require_app_header(client):
    assert client.post("/api/ask", json={"question": "zoom?"}).status_code == 403
    assert client.delete("/api/history/1").status_code == 403
    ok = client.post("/api/ask", headers=HEADERS, json={"question": "zoom?"})
    assert ok.status_code == 200 and "Zoom" in ok.json()["answer"]
    assert ok.json()["engine"] == "rule-based, no AI model"


def test_ask_validation(client):
    assert client.post("/api/ask", headers=HEADERS,
                       json={"question": "   "}).status_code == 400
    assert client.post("/api/ask", headers=HEADERS,
                       json={"question": "x" * 501}).status_code == 422


def test_analyze_rejects_bad_type_and_empty_file(client):
    bad = client.post("/api/analyze", headers=HEADERS,
                      files={"file": ("notes.txt", b"x" * 5000, "text/plain")})
    assert bad.status_code == 400 and "MP4" in bad.json()["detail"]
    empty = client.post("/api/analyze", headers=HEADERS,
                        files={"file": ("clip.mp4", b"tiny", "video/mp4")})
    assert empty.status_code == 400 and "empty" in empty.json()["detail"]


@pytest.mark.parametrize("url", [
    "not-a-link",
    "ftp://example.com/video",
    "http://localhost:8000/admin",
    "http://127.0.0.1/video",
    "http://192.168.1.10/video",
    "http://[::1]/video",
])
def test_link_info_rejects_bad_and_private_urls(client, url):
    response = client.post("/api/link-info", headers=HEADERS, json={"url": url})
    assert response.status_code == 400


def test_private_host_detection():
    assert _is_private_host("localhost") and _is_private_host("10.0.0.5")
    assert _is_private_host("printer.local")
    assert not _is_private_host("youtube.com")
    assert not _is_private_host("8.8.8.8")


def test_history_delete_flow(client):
    item_id = store.save("clip.mp4", {"duration_seconds": 4,
                                      "dominant_color_style": "Warm",
                                      "pacing": {"label": "Steady"}})
    assert client.get("/api/history").json()["items"][0]["id"] == item_id
    deleted = client.delete(f"/api/history/{item_id}", headers=HEADERS)
    assert deleted.json() == {"deleted": True}
    assert client.get("/api/history").json()["items"] == []
    again = client.delete(f"/api/history/{item_id}", headers=HEADERS)
    assert again.json() == {"deleted": False}


def test_display_name_is_basename_and_capped():
    assert _display_name("../../etc/passwd.mp4") == "passwd.mp4"
    assert _display_name(None) == "video"
    assert len(_display_name("x" * 300 + ".mp4")) == 120


# ---------- frontend contract ----------

def _read(relative):
    return (ROOT / relative).read_text(encoding="utf-8")


def test_index_semantics_and_accessibility_hooks():
    html = _read("frontend/index.html")
    for hook in ('class="skip-link"', 'aria-label="Primary"', "<main",
                 'role="status"', 'aria-live="polite"', 'role="alert"',
                 'for="url"', 'for="q"', 'for="styleSearch"',
                 'aria-describedby="drop-hint"', 'role="log"',
                 'id="analyze-loading"', 'name="description"'):
        assert hook in html, hook
    assert 'onclick=' not in html


def test_styles_design_tokens_and_motion_safety():
    css = _read("frontend/styles.css")
    for token in ("--paper", "--ink", "--red-strong", "--space-4", "--text-base",
                  "--radius-lg", "--shadow-md", "--tap"):
        assert token in css, token
    assert ":focus-visible" in css
    assert "prefers-reduced-motion" in css
    assert ".skeleton" in css and ".state-empty" in css and ".state-error" in css
    # Nav must stay reachable on mobile, not display:none like v4.0.
    assert ".nav nav{display:none}" not in css.replace(" ", "")


def test_app_js_states_and_no_inline_handlers():
    js = _read("frontend/app.js")
    assert "onclick" not in js and "delHist" not in js
    assert "data-delete-history" in js
    assert 'method: "DELETE", headers: HEADERS' in js
    assert "state-empty" in js and "state-error" in js
    assert "prefers-reduced-motion" in js
    assert "aria-label" in js  # palette/chart/thumbnail labelling


def test_manifest_and_service_worker():
    manifest = json.loads(_read("frontend/manifest.webmanifest"))
    assert manifest["name"].startswith("Studio Lens")
    assert manifest["display"] == "standalone" and manifest["icons"]
    sw = _read("frontend/sw.js")
    assert "studio-lens-v4.1" in sw
    assert "/api/" in sw  # API responses are explicitly never cached
