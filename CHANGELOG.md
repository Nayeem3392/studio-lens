# Changelog

All notable changes to Studio Lens are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versions follow [Semantic Versioning](https://semver.org/).

## [4.1.0] — 2027-01-01

Professional polish pass. No API shape changes; the film-lab Gen Z identity
(butter paper, ink, hot red, film-strip edges) is preserved.

### Added
- Design-token system in `frontend/styles.css`: colour, 4px spacing scale,
  type scale, radius and neo-brutalist shadow tokens used consistently for
  buttons, cards, chips, tiles and inputs.
- Accessibility: skip link, semantic landmarks with labelled sections,
  form labels, `aria-live` status/chat/history regions, `role="alert"`
  errors, keyboard-operable drop zone (Enter/Space), focus management after
  analysis, labelled palette swatches / thumbnails / brightness chart,
  visible `:focus-visible` outlines, 44px touch targets, and full
  `prefers-reduced-motion` support (marquee, shimmer, spinner, transitions).
- Empty / loading / error states everywhere: skeleton + spinner while
  analysing, friendly inline errors with recovery hints, and empty states
  for history, style search, cuts, thumbnails, palette and audio.
- Responsive polish: nav wraps instead of disappearing on mobile, film
  strips shrink, grids use `minmax(min(250px, 100%), 1fr)`, no horizontal
  overflow at mobile/tablet/desktop widths.
- 41 new tests (47 total): analysis edges, blueprint branches, assistant
  topics, SQLite store, API validation/security guards, frontend contract.
- This changelog; professional README (features, architecture diagram, API
  table, screenshot placeholders, VS Code steps, security/privacy notes).

### Changed
- Contrast fix: bright red `#e63b2e` (3.8:1 on paper) is now decorative /
  large-display only; text and buttons use `--red-strong #c6281c`
  (5.1:1 on paper, white text on it 5.6:1 — WCAG AA).
- Uploads are streamed to the temp file with the 200 MB cap enforced while
  streaming, instead of being read fully into RAM first.
- History entries show their date; delete buttons are labelled per entry.
- Service worker cache bumped to `studio-lens-v4.1`, cleans up old caches,
  and still never caches API responses.
- Backend code quality: type hints and docstrings throughout, motion score
  computed once, video capture released via `try/finally`, SQLite
  connections properly closed, history limit clamped.

### Fixed
- Blueprint for "Warm"/"Cool" videos fell back to the Natural grade steps;
  they now map to Warm Golden Hour / Cool Cinematic Blue.
- Assistant crashed when asked about music after analysing a video with no
  audio track (`audio: null`).
- Tiny frames (<3px) could break sharpness/text-overlay measurement.
- Palette labels could be unreadable on light colours (now on a dark pill).

### Security
- CSRF app-header guard now covers all mutating methods (POST/PUT/PATCH/
  DELETE), not just POST; the frontend sends it on history deletes.
- Link inspection rejects localhost / private / link-local / reserved
  addresses and non-http(s) schemes; question and URL lengths are capped.
- Stronger CSP (`script-src 'self'`, `object-src 'none'`,
  `frame-ancestors 'none'`) plus a `Permissions-Policy` header.
- Stored/displayed file names are reduced to a length-capped basename.

## [4.0.0] — 2027-01-01

### Added
- Rebuilt from a single Streamlit file into FastAPI + static PWA
  (film-lab Gen Z UI: butter paper, ink, hot red, film-strip edges).
- Measured colour palette, brightness timeline chart, scene-strip
  thumbnails, cut map with timestamps, pacing label, platform fit,
  audio loudness/silence (tempo if librosa is installed), searchable
  style library, history, report export, drag-and-drop.

### Security
- Removed `cookies.txt` from the repo (delete it on GitHub too and rotate
  those cookies — they were public). Upload size/type limits, security
  headers, no video storage.
