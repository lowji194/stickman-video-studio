# Stickman Storytelling V2 — engine upgrade

This fork extends the MIT-licensed upstream whiteboard engine. It keeps the legacy stick figure API and does not introduce any animal mascot or per-frame generative AI.

## Features
- 20 distinct expressions, 32 distinct poses and 23 named motion presets; ordinary human stick figures, optional hair, shirt, glasses, props, stable character IDs.
- Motion after the drawing completes, optional timed reaction keyframes, five camera presets.
- 32 contextual scene presets, 200 original/upstream SVG objects in total (40 new original vector props).
- Portrait 9:16 (safe/full), 4:5 and landscape 16:9; landscape currently preserves the original portrait-coordinate drawing in a centered composition rather than a dedicated horizontal storyboard.
- Visual inspector: add a person/scene, choose a scene, mood, pose, hair, action, prop, camera and character ID, adjust size; advanced JSON remains available.
- Storyboard checks: 85% character presence target, consistent appearance by ID, parameter validation, major overlap detection, existing timing/caption rules. AI can attempt repairs; remaining issues surface as warnings, not an unconditional publishing guarantee.
- CPU-only render, default 30 FPS / 1.5x supersampling, selectable 60 FPS, 1–2x; one render job and up to three scene workers by default. Existing clip cache retained.
- System FFmpeg preferred, bundled imageio-ffmpeg fallback.

## Run
Use the upstream launcher, or from repository root:
```sh
python3 -m venv .venv
.venv/bin/pip install -r app/requirements.txt
VIDEO_APP_NO_BROWSER=1 VIDEO_RENDER_WORKERS=2 VIDEO_FFMPEG_THREADS=2 .venv/bin/python app/backend/server.py
```
Default host is localhost. Do not expose the application publicly without authentication and rate/resource limits.

## Tests
```sh
.venv/bin/python -m unittest discover -s tests -v
cd app/frontend && npm ci && npm run build
```
Verified on HeyZalo: backend API responds, renderer handles real Edge Vietnamese TTS, H.264/AAC 9:16 and 16:9 at 30 FPS, 4:5 at 60 FPS, a two-scene API export, and cache reuse on a second export. The short sample is not a long-video throughput benchmark. The full live Claude script/storyboard generation and optional HyperFrames finishing were not exercised in this verification. The motion system is procedural and does not implement fully articulated physics or automatic lip sync.

## Character spec
```json
{"type":"stick","style":"story","character_id":"minh","x":400,"y":300,"h":750,"hair":"side_part","shirt":true,"shirt_color":[214,228,248],"mood":"worried","pose":"phone","prop":"phone","motion":"look_phone","keyframes":[{"at":0.8,"mood":"thinking","pose":"think","motion":"nod"}],"camera":"zoom_in","cue":"Minh"}
```
Keyframe times are seconds after the element's initial drawing completes. Keep character identity fields fixed across shots. Optional `travel` for walking/running is limited to one quarter of the figure height. See `skill/scripts/stickman_style.py` for the catalog.

## Resource controls
- `VIDEO_RENDER_CONCURRENT` (default 1)
- `VIDEO_RENDER_WORKERS` (default 3)
- `VIDEO_FFMPEG_THREADS` (default 2)
- `VIDEO_FFMPEG` to override encoder path

The original application remains a local single-user studio. No external publishing, account integrations, or public VPS service are installed by this engine upgrade.
