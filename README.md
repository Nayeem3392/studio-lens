# 🎬 Studio Lens — Cut. Grade. Post.

**Video intelligence for creators, running entirely on your laptop.**
Drop a video and Studio Lens **measures** its editing DNA — colour palette
and grade style, scene cuts, pacing, camera motion, brightness timeline,
aspect/platform fit and audio profile — then gives you a step-by-step
**editing blueprint** to recreate the look in CapCut / DaVinci Resolve.

Honest by design: every number is measured from sampled frames/audio.
Text-overlay detection is a labelled edge-density heuristic (not OCR), the
assistant is rule-based (not an AI model), and link inspection returns
metadata only — it never downloads other people's videos.

![Version](https://img.shields.io/badge/version-4.1.0-e63b2e)
![Python](https://img.shields.io/badge/python-3.11%2B-0e7c86)
![Tests](https://img.shields.io/badge/tests-47%20passing-ffc531)

## Screenshots

> 📸 **Placeholder — screenshots to be added.** Capture these from the
> running app (`http://127.0.0.1:8000`) and save them under
> `docs/screenshots/`, then replace this note with the images:
>
> | File | What to capture |
> |---|---|
> | `docs/screenshots/hero.png` | Landing hero + analyze card (desktop) |
> | `docs/screenshots/result.png` | Stats, palette, scene strip and blueprint after an analysis |
> | `docs/screenshots/mobile.png` | Same result at phone width (≈390 px) |

## Features

- **Measured analysis** — up to 240 sampled frames per video (CPU-light):
  dominant colour style + vote counts, quantised colour palette with share %,
  brightness/contrast/saturation/sharpness averages, brightness timeline
  chart, scene-strip thumbnails, cut map (hard cut / fade to / from black,
  with timestamps and strength), pacing label, motion score, aspect ratio
  and platform fit (Reels / Shorts / YouTube / feed).
- **Audio profile** — loudness (dBFS), silence %, speech-like heuristic from
  the first 30 seconds; tempo (BPM) when the optional `librosa` is installed.
- **Editing blueprint** — deterministic cards triggered by the measured
  values (grade steps for CapCut/DaVinci, pacing, contrast, camera, captions,
  format, music), each with the measured reason attached.
- **Style library** — 8 searchable looks with swatches and recreation steps,
  plus free creator resources (music, LUTs, stock, fonts).
- **Rule-based assistant** — keyword help for transitions, grading, captions,
  music, speed, overlays, green screen and export; quotes your video's
  measured BPM back for music questions. Clearly labelled, no fake AI.
- **Link inspection** — metadata only (title, uploader, duration, views) via
  yt-dlp. It never downloads the video.
- **History + export** — local summary history with delete, one-click
  plain-text report export, drag-and-drop upload, installable PWA shell
  (works offline for the UI; analysis needs the local server).
- **Accessible, responsive UI** — film-lab Gen Z identity (butter paper, ink,
  hot red, film-strip edges) built on a design-token system: keyboard
  navigation with visible focus, skip link, ARIA live regions, labelled
  controls and charts, WCAG-AA text contrast, `prefers-reduced-motion`
  support, and layouts for mobile / tablet / desktop with no overflow.
  Empty, loading (skeleton + spinner) and error states throughout.

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Browser (PWA, no build step, no CDNs)"]
        UI["frontend/<br/>index.html · styles.css · app.js"]
    end
    subgraph Local["Your laptop — FastAPI (backend/)"]
        API["main.py<br/>API + security headers"]
        AN["analysis.py<br/>NumPy + OpenCV frame/audio measurement"]
        BP["blueprint.py<br/>deterministic cards · style library · assistant"]
        ST["store.py<br/>SQLite summary history"]
    end
    UI -->|"upload (temp file, deleted after)"| API
    API --> AN --> BP --> API
    API --> ST
    API -->|"metadata only"| YT["yt-dlp (link inspection)"]
```

| Path | Responsibility |
|---|---|
| `backend/analysis.py` | Frame/audio measurement. Pure NumPy; OpenCV only for decode. |
| `backend/blueprint.py` | Deterministic blueprint, style library, rule-based assistant. |
| `backend/main.py` | API, streamed upload with size cap, link/history endpoints. |
| `backend/store.py` | SQLite history of summaries (videos are never stored). |
| `frontend/` | Static PWA: design tokens in `styles.css`, logic in `app.js`. |
| `tests/` | Pytest suite: analysis, blueprint, store, API guards, frontend contract. |
| `Studio_Lens/` | Legacy Streamlit v1, kept for reference only. |

### API

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | GET | Version + ffmpeg availability |
| `/api/styles` | GET | Style library + resources |
| `/api/analyze` | POST (multipart) | Analyse an uploaded video |
| `/api/ask` | POST | Rule-based assistant |
| `/api/link-info` | POST | Link metadata only |
| `/api/history` | GET | Recent summaries |
| `/api/history/{id}` | DELETE | Delete one history entry |

Mutating requests must send the `X-Studio-Lens: 1` header (CSRF guard).

## Run it (VS Code, Windows)

```powershell
git clone https://github.com/Nayeem3392/studio-lens.git
cd studio-lens
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn backend.main:app --reload --port 8000
```

Then open <http://127.0.0.1:8000> — hard-refresh with `Ctrl+Shift+R` if an
old page shows. In VS Code you can also just press **F5** (a launch config is
included in `.vscode/launch.json`).

Notes:

- Optimised for CPU-only laptops: frames are sampled at 320×180, uploads are
  streamed to disk (never fully loaded into RAM), no GPU needed.
- Optional tempo detection: `pip install librosa` (heavy; the app works
  fully without it and says so in the audio card).
- The legacy Streamlit version remains in `Studio_Lens/` for reference
  (`streamlit run Studio_Lens/app.py`).

## Tests

```powershell
pip install pytest httpx
python -m pytest tests -q
```

47 tests: colour/cut/motion/pacing measurement, WAV audio, blueprint
branches, assistant topics, SQLite history, API validation and security
guards, plus a frontend contract (accessibility hooks, design tokens,
reduced-motion, no inline handlers).

## Security & privacy

- **Your videos stay on your machine.** Uploads are streamed to a temporary
  file, analysed, and deleted with the temp directory. Only summary metadata
  (name, date, style/pacing/brightness numbers) is kept in local history
  (`data/history.db`, git-ignored), and entries can be deleted in the UI.
- **Upload limits:** MP4 / MOV / WebM / MKV / AVI / M4V only, 200 MB cap
  enforced while streaming, empty files rejected.
- **Link inspection is metadata-only** and refuses localhost / private /
  link-local addresses, so it cannot be used to probe your own network.
  It never downloads video, and no cookies are used or stored.
  ⚠️ A `cookies.txt` was committed in an early version of this repo:
  **delete it on GitHub and rotate those cookies — they were public.**
  `cookies.txt` is now git-ignored; never commit one again.
- **Headers & CSRF:** CSP, `nosniff`, frame denial and a permissions policy
  on every response; state-changing requests require the app header, which
  cross-site pages cannot set.
- **No tracking, no CDNs, no external calls** except the link you explicitly
  ask to inspect. The service worker caches only the app shell, never API
  data.

## Honest limitations

- Colour style, cuts and motion are sampled-frame measurements, not a full
  decode of every frame; very short cuts between samples can be missed.
- Text-overlay detection is an edge-density heuristic, not OCR.
- The assistant is keyword rules, not an AI model — it says so in the UI.
- Tempo needs the optional `librosa`; without it the audio card says "n/a".

## Changelog

See [CHANGELOG.md](CHANGELOG.md).
