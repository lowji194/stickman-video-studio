# Third-party notices

This project includes or depends on the following third-party work. Each keeps its own license.

| Component | Where | License |
|---|---|---|
| handdrawn-tech-video-skill (drawing engine this project's `skill/` grew from) | `skill/` | MIT — see [`skill/LICENSE`](skill/LICENSE) |
| srt-whiteboard-animation (SRT parsing, line-then-colour image drawing) | `app/backend/kinds/handdrawn/importer.py`, `skill/scripts/raster_draw.py` | MIT, © geeklee |
| vn-humanize (list of "AI voice" phrases in Vietnamese) | `app/backend/core/story.py` | MIT |
| HyperFrames (finishing step: intro, transitions, outro) | `app/finisher/` (npm dependency) | Apache-2.0 |
| Patrick Hand, Itim, Be Vietnam Pro fonts | `skill/assets/fonts/`, `app/frontend/public/fonts/` | SIL Open Font License 1.1 (license texts next to the fonts) |
| IBM Plex Sans / Mono fonts | `app/frontend/public/fonts/plex/` | SIL Open Font License 1.1 |
| Tabler Icons | `skill/assets/icons/tabler/` | MIT — see `LICENSE` in that folder |

Sound effects are **not** distributed with this repository. `skill/assets/sfx/catalog.json` only lists
where each sound can be downloaded (myinstants.com); the app downloads them on first run. Rights to each
sound belong to its original uploader — check them before commercial use.
