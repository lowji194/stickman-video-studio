# HyperFrames presentation smoke test

This is a two-second silent vertical motion graphics experiment, not a complete story or the production Cartoon renderer. It uses the pinned HyperFrames and GSAP versions already present in app/finisher. Reproduce from repository root:

```sh
(cd app/finisher && npm ci)
mkdir -p /tmp/cartoon-hf-smoke/assets
cp examples/hyperframes/presentation-smoke/index.html /tmp/cartoon-hf-smoke/
cp app/finisher/node_modules/gsap/dist/gsap.min.js /tmp/cartoon-hf-smoke/assets/
HYPERFRAMES_BROWSER_PATH=/usr/bin/google-chrome HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1 HYPERFRAMES_SKIP_SKILLS=1 node app/finisher/node_modules/hyperframes/bin/hyperframes.mjs render /tmp/cartoon-hf-smoke -o /tmp/cartoon-hf-smoke/output.mp4 --fps 30 --workers 1 --no-browser-gpu
```

Verified on HeyZalo with Node 24 and HyperFrames 0.8.134: 540x960, 30 FPS, 60 frames, decodable MP4. The proof of concept is not wired into the automatic Cartoon export API. Future work: author per-shot compositions, use shared character assets and real narration timing, and compare production-quality outputs before migrating.
