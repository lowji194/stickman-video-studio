# Stickman Workflow

Separate private workflow for Vietnamese cautionary storytelling. Public YouTube Atom feeds provide recent titles and view metadata only; no transcript, media or thumbnail is copied. Editorial agents read the exact independent sources and create original storyboards. Source hits are research candidates, not approved scripts.

## Operator commands
On HeyZalo use /usr/local/bin/stickman-workflow (installed). Else use .venv/bin/python workflow/run.py with STICKMAN_WORKFLOW_DATA pointing to a private directory.

- init: add seed topics idempotently
- sync: fetch channel feeds and append matching unseen video IDs
- status: show private queue state
- brief ID: print the editorial and directing task for GPT Web
- submit ID PACKET.json: validate complete script, sources, cues and board
- approve ID "reason": allow rendering only
- render ID: use SaydiVoice, shared Cartoon renderer, choose format by real audio duration, decode final MP4 and check frame count, audio/video duration and resolution
- review ID "actual visual QA findings": mark ready to publish after human/agent review
- reject ID "reason": return a failed script/video to research
- recover ID worker-stopped: recover a stale rendering status only after confirming the worker stopped
- publish-record ID ACTUAL_URL --platform youtube|facebook: record publication already performed; does not post

The queue is locked and persisted outside the web root. The installed AJX dashboard is authenticated and read-only. The metadata snapshot excludes credentials and private storyboards. The source timer templates propose scans every four hours, but installing systemd units requires host-admin permissions. On this VPS /etc/systemd/system was read-only to the connector; timer is not active.

The automatic Cartoon exporter is pinned to SaydiVoice vi-giong-ke-chuyen-thoi-su at 0.95x, guidance 2.8, 450ms sentence and 650ms paragraph breaks. Supply THELOI_TTS_API_KEY or a trusted server-side gateway configuration file through STICKMAN_SAYDI_CONFIG_FILE; do not store keys in the repo. No silent Edge fallback. Word-level timings are estimates. Source discovery is implemented; GPT Web research, story authoring and visual approval are currently explicit operator/agent stages, not unattended scheduled agents. No publisher accounts or posting API configured yet. Proposed initial volume: 2 videos/day after visual acceptance, not an active posting schedule.

The first pilot packet is examples/bank-account-rental.json, based on an official warning, with original fictional narrative. The automatic renderer uses rule-based shot selection; higher-quality bespoke direction, HyperFrames and GPT Image are not automatically invoked. Keep publication gated.
