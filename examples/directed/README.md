# Two hand-directed short films

Original fictional scripts in stories.json. Scene-specific composition in skill/scripts/directed_short.py uses the existing V3.5 character rig and hand-authored portrait sets, inserts, supported callouts and a warning ending. This is a manually directed example, not the automated production backend and not a HyperFrames render. Fresh Vietnamese Edge narration, word cues and karaoke subtitles. No generated AI images or background music.

Render on Linux with the existing repo dependencies and FFmpeg/ffprobe:

    PYTHONPATH=app/backend:skill/scripts .venv/bin/python examples/directed/render.py /tmp/stickman-directed

QA on HeyZalo: Cambodia 4507 frames / 75.116667s; parcel 4092 frames / 68.2s; both 1080x1920 at 60fps, H.264/AAC, six scenes and a 2.5s final tail. FFmpeg decoded without error. A visual inspection identified and corrected the travel scene expression. The graphics are still procedural and limited in character acting, rather than cinematic or hand-animated. Each story explicitly identifies itself as fictional.

## V3.6 update
Both videos were rebuilt on HeyZalo with compact timed subtitles and occupation-aware characters. Cambodia: 75.25s / 4515 frames; parcel: 69.883s / 4193 frames. Both are portrait 1080x1920 at 60 FPS. Final audio/video durations agree within 1 ms. The two revised narration passages use fresh Edge TTS; unchanged narration is reused from the earlier demo. See costumes-v36.jpg for the illustrated occupational presets. Both final MP4s passed FFmpeg full decoding and the repository passed 39 automated tests. These remain manually directed examples, not HyperFrames or GPT Image renders.

## V3.7 third-topic demo
bank-story.json: fictional bank-impersonation cautionary story, six scenes.
bank-short-v37.mp4: 1080x1920, 60 FPS, 3322 frames, 55.3667 seconds. All narration generated via the Saydi gateway with voice vi-giong-ke-chuyen-thoi-su, speed 0.95, guidance 2.8, sentence break 450ms, paragraph break 650ms. Word timing is estimated; no native Saydi word timestamps. Three comparison recordings in voice-samples/ use the same original text. Bank interiors and uniforms are illustrative, not a specific brand. The new renderer removes foot shadows; old videos are not re-rendered. Reproduce with render_bank.py and configured Saydi API credentials in the process environment, or explicitly choose Edge with STICKMAN_NARRATOR=edge.
