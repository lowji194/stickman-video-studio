# Cartoon Storytelling V3

Original human cartoon template with four clothing styles, eight moods, nine poses, independently animated arms, legs and head, keyframed reactions, four camera movements and five backgrounds. The legacy whiteboard engine remains available.

## Run
Start the existing Studio and open http://127.0.0.1:8765/cartoon, or use the Cartoon V3 card on the home screen. Use the storyboard editor, character controls, preview, asset import and Render video. The studio is designed for local single-user use; a permanent service and public authentication are not installed.

## Image Provider
Configure the service environment with STICKMAN_IMAGE_BASE_URL (https://gpt.theloi.io.vn/v1), STICKMAN_IMAGE_MODEL (gpt-image-2), and STICKMAN_IMAGE_API_KEY (an authorized gateway credential). Do not store secrets in the repository. The provider uses the image generation endpoint, decodes PNG, removes chroma-green background when appropriate, crops and caches reusable assets. It returns 503 when credentials are missing. Live generation has not been verified. Imported/generated full-body PNG sprites are animated as whole layers, not automatically rigged; the built-in vector characters have procedural articulated limbs.

## Demo and verification
- examples/cartoon/shark-thuy.json: four-scene storyboard with a clearly labeled fictional opening and a dated official notice concerning Egroup/Egame.
- examples/cartoon/shark-thuy-demo.mp4: actual render on HeyZalo, 1920x1080, 30 FPS, H.264/AAC, 33.242 seconds, Vietnamese Edge TTS and word-timed captions. Built-in vector art, not GPT Image. No assertion of a current verdict.
- examples/cartoon/preview.png: renderer preview.
- Official notice: https://bocongan.gov.vn/bai-viet/thong-bao-de-nghi-bi-hai-va-nguoi-lien-quan-cung-cap-thong-tin-dia-chi-moi-sau-ngay-01-7-2025-doi-voi-vu-an-lua-dao-chiem-doat-tai-san-dua-hoi-lo-nhan-hoi-lo-xay-ra-tai-cong-ty-egroup-va-egame-1770094547
- Tests: .venv/bin/python -m unittest discover -s tests -v (13 tests passed). Frontend npm build passed. Full HD landscape video export and decoding passed; portrait and 4:5 verified at frame level only.

Remaining: live GPT Image verification, automatic AI sprite segmentation, true lip sync, dedicated scene director, production service, full browser end-to-end QA and visual approval.

## V3.1 — narrative beats and anti-aliasing
Characters render at 4x logical coordinates (1440x2480) and downsample directly to target size with Lanczos; curves use 48 subdivisions. The encoder uses CRF 16. The title, stage and subtitle bands are separate; actor and camera content is clipped to the stage. Optional `beats` use `cue` (a phrase in the narration) or `at` (seconds) and `prop`, `text`, `x`, `y`, `hold`. Actor events can use cue-timed mood, pose, position and height. The renderer resolves cues against actual word timestamps and uses the original karaoke caption engine with `keywords`. Preview estimates timing before TTS. The four-scene demo contains 15 illustrated beats. This version still uses procedural characters and discrete poses, not the original progressive pencil-stroke animation or live GPT Image generation.

## V3.2 — clean female hair and smooth movement
The female bob uses a single hair silhouette with a separate, asymmetric swept hairline; the duplicate crown outline is removed. Brows use smooth curves. Motion is sampled at 60 Hz, independent of output FPS. Default output is 60 FPS, with a 30 FPS option in Cartoon Studio and storyboard JSON. Pose changes blend joint coordinates for 0.38 seconds using smoothstep, including leg stride and head tilt. Mouth and blink timing use elapsed seconds. The renderer still uses procedural poses, not motion capture or automatic image rigging. 20 unit tests, including tests for non-identical consecutive 60 Hz frames, pose interpolation and FPS validation.

## V3.3 — reusable scenes and props
The renderer adds six original character presets, ten illustrated locations, sixteen additional props and six poses. Storyboard actors may set `facing` to `left` or `right`; events may change it. Walking retains displacement when switching poses. Background changes can be cue-timed with `background_events` and use a short crossfade. Beats support `mode` (`card` or `object`), `width` and independent `track` identifiers; legacy boards remain supported. Scene joining normalizes each video timeline to frame indices, pads/trims audio to the exact video duration, then encodes CFR H.264/AAC. This requires system ffprobe in addition to FFmpeg. Examples include the original Shark Thuy, Cambodia V3.2, Cambodia V3.3 and online-shopping V3.3. The new props remain illustrated overlays, not physically attached to character hands. Facing is horizontal mirroring, not a true 3D turn. No live GPT Image calls are used.

V3.3 demo QA: Cambodia example rendered at 1920x1080, 60 FPS, 2424 frames (40.4 seconds), using the prior verified Vietnamese narration. Five scenes joined with the new muxer, decoded without errors. Online-shopping example exported through the live FastAPI application in an isolated data directory with fresh Edge TTS: 285 frames, 4.75 seconds, Full HD 60 FPS. All 25 unit tests passed. Browser playback and full visual approval are separate from automated QA.

## V3.4 — complete stories
See [the storytelling editorial contract](STORYTELLING-GUIDE.md). Storyboards with complete_story=true enforce six ordered phases, at least 120 words, and a final lesson. Existing short test fixtures remain supported. Render duration is measured using ffprobe on actual narration instead of relying solely on subtitle timestamps. Scene tails are configurable and the final lesson fades out. The reusable set-detail layer adds architectural trim, floor perspective, lighting and location-specific details. Optional beats.rows renders readable close-up message, document and checklist panels. Visual and narrative review are still required: structure checks alone cannot guarantee an engaging story.

V3.4 QA: 29 unit tests passed. Both six-scene fictional storyboards rendered with fresh Edge TTS, 1920x1080/60 FPS, and decoded without error. Cambodia: 3770 frames, 62.83 seconds; online shopping: 3604 frames, 60.07 seconds. Final audio/video durations agree within 20ms; final narration tails are at least 2.5 seconds. See examples/cartoon/*-v34-demo.mp4 and corresponding storyboards. Visuals are still procedural flat vector illustrations, not GPT Image assets or full cinematic character acting.
