# 🎬 Studio Lens v4 — Cut. Grade. Post.

Video intelligence for creators. Drop a video and Studio Lens **measures**
its editing DNA — colour palette and grade style, scene cuts, pacing,
camera motion, brightness timeline, aspect/platform fit and audio profile —
then gives you a step-by-step **editing blueprint** to recreate the look in
CapCut / DaVinci Resolve.

Honest by design: every number is measured from sampled frames/audio.
Text-overlay detection is a labelled edge-density heuristic (not OCR), the
assistant is rule-based (not an AI model), and link inspection returns
metadata only — it never downloads other people's videos. Uploads are
analysed in a temp file and deleted; only summary metadata is kept in
local history.

## What's new in v4
- Rebuilt from a single Streamlit file into **FastAPI + static PWA**
  (film-lab Gen Z UI: butter paper, ink, hot red, film-strip edges).
- New: measured colour palette, brightness timeline chart, scene-strip
  thumbnails, cut map with timestamps, pacing label, platform fit,
  audio loudness/silence (tempo if librosa is installed), searchable
  style library, history, report export, drag-and-drop.
- Security: removed `cookies.txt` from the repo — **delete it on GitHub
  too and rotate those cookies**, they were public. Upload size/type
  limits, security headers, no video storage.

## Run it (VS Code, Windows)
```powershell
git clone https://github.com/Nayeem3392/studio-lens.git
cd studio-lens
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn backend.main:app --reload --port 8000
```
Open http://127.0.0.1:8000 — hard-refresh with Ctrl+Shift+R if the old
page shows. The old Streamlit version remains in `Studio_Lens/` for
reference (`streamlit run Studio_Lens/app.py`).

Optional tempo detection: `pip install librosa` (heavy; app works without).

## Tests
```powershell
pip install pytest httpx
python -m pytest tests -q
```

## Layout
- `backend/analysis.py` — frame/audio measurement (NumPy + OpenCV decode)
- `backend/blueprint.py` — deterministic blueprint, style library, assistant
- `backend/main.py` — API, upload/link/history endpoints
- `frontend/` — PWA UI, no build step, no CDNs
