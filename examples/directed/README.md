# Two hand-directed short films

Original fictional scripts in stories.json. Scene-specific composition in skill/scripts/directed_short.py uses the existing V3.5 character rig and hand-authored portrait sets, inserts, supported callouts and a warning ending. This is a manually directed example, not the automated production backend and not a HyperFrames render. Fresh Vietnamese Edge narration, word cues and karaoke subtitles. No generated AI images or background music.

Render on Linux with the existing repo dependencies and FFmpeg/ffprobe:

    PYTHONPATH=app/backend:skill/scripts .venv/bin/python examples/directed/render.py /tmp/stickman-directed

QA on HeyZalo: Cambodia 4507 frames / 75.116667s; parcel 4092 frames / 68.2s; both 1080x1920 at 60fps, H.264/AAC, six scenes and a 2.5s final tail. FFmpeg decoded without error. A visual inspection identified and corrected the travel scene expression. The graphics are still procedural and limited in character acting, rather than cinematic or hand-animated. Each story explicitly identifies itself as fictional.
