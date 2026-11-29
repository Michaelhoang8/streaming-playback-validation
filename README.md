# Streaming playback validation

An actual HLS package and browser qualification suite: three video renditions, independent media checks, controlled segment failures, and release decisions backed by request and player evidence.

![Real browser playback with live origin telemetry](evidence/screenshots/playback.png)

Built around the technical responsibilities in [Tubi Canada's Senior QA Automation Engineer posting](docs/job-source.md). This is an independent portfolio project and a senior stretch reference, not employer work.

## What is implemented

- **Real licensed film media.** A 24-second Big Buck Bunny excerpt from a publicly documented Atmark Techno sample; original and derived hashes, exact timestamp selection, transformations and attribution are recorded.
- **Actual encoding and package validation.** 240p, 480p and 720p H.264/AAC renditions; 36 MPEG-TS segments with aligned two-second boundaries. 412 checks cover hashes, playlist contracts, codecs, dimensions, bitrate declarations, keyframes, timing and independent FFmpeg decoding.
- **An instrumented local origin.** Session-scoped one-shot 404, delayed response and persistent-outage conditions, with atomic fault consumption and exact request IDs.
- **Real playback qualification.** hls.js runs in a Playwright-controlled Chromium browser. Startup, decoded frames, fragment loads, waiting/playing intervals and release gates are recorded. Transparent retries and visible stalls are reported separately.
- **Regression evidence.** 34 unit/integration tests, 11 detected semantic package mutations, four automated browser scenarios, persistent JSON exports, screenshots and an actual screen recording.

## Review the evidence

| Artifact | What it shows |
| --- | --- |
| [Playback recovery recording](evidence/playback-recovery.mp4) | Actual browser run with an injected delayed segment, waiting state, recovery and final result; no reconstructed UI footage |
| [Browser checks](evidence/browser-checks.json) | Browser/tool versions, expected verdict assertions, measured startup/stalls and export/reload checks |
| [Clean run](evidence/runs/baseline.json) | Successful normal-speed playback |
| [Transient 404](evidence/runs/transient404.json) | Exact failed/successful request IDs plus client fragment evidence and rendition fallback |
| [Delayed response](evidence/runs/delay.json) | Injected service delay and measured post-start stall interval |
| [Persistent outage](evidence/runs/persistent404.json) | Expected blocked release, fatal error and incomplete playback |
| [Package validation](evidence/package-validation.json) | Individual checks and per-segment presentation timestamps/hashes |
| [Mutation results](evidence/mutation-results.json) | Missing/corrupt segments, invalid timing/alignment, wrong codec/resolution/bitrate declarations and unsafe URIs |

The three recoverable scenarios pass; the persistent outage is correctly rejected. Timings are measurements from one local browser environment, not production performance statistics. All successful complete runs process the 576-frame clip. The 404 case can switch from 480p to 240p for the failed segment and then climb to 720p; exact level events are retained.

Captured with Chromium 145.0.7632.6 and Playwright 1.58.0:

| Scenario | First playback | Post-start stall | Origin requests | Release verdict |
| --- | ---: | ---: | ---: | --- |
| Clean playback | 110.1 ms | 0 ms | 14 | Pass |
| One-shot 404 | 56.6 ms | 0 ms | 17 | Pass; rendition fallback |
| 5,500 ms delayed response | 59.8 ms | 3,553.4 ms | 14 | Pass; visible recovery |
| Persistent segment outage | 58.0 ms | Unrecovered; fatal before completion | 9 | Blocked, as expected |

The last row is not interpreted as a successful zero-stall run; the player terminated without reaching the end. Results change with the local machine and browser, and are retained at full precision in the run files.

![Injected delay and live request evidence](evidence/screenshots/delayed-segment.png)

![An unrecoverable segment blocks the release](evidence/screenshots/persistent404-result.png)

## Run locally

Install Python 3.12+ and FFmpeg/ffprobe, then from the repository directory:

```sh
python -m playbacklab.validate
python -m playbacklab.server
```

Open **http://127.0.0.1:8794** in Chromium or Edge. The application uses committed media and a vendored hls.js bundle. No npm install, external stream, account or API key is needed to run it.

```sh
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m unittest discover -s tests -v
python scripts/check_mutations.py
python scripts/capture_browser.py --record
python scripts/check_provenance.py
```

Keep the local origin running for the browser command. CI installs tooling on Ubuntu 24.04, then uses the committed package offline. See the [runbook](docs/runbook.md) for reproduction, bounded faults, re-encoding and failure triage.

## Engineering details

[Architecture and threat model](docs/architecture.md) · [Source and licence notes](docs/source-notes.md) · [Interview guide](docs/interview-guide.md) · [Role mapping](docs/job-source.md) · [Capture descriptions](evidence/README.md)

The origin and browser have separate monotonic clocks. Recovery joins matching media segments, rendition paths and byte counts; it does not subtract unrelated clocks. B-frame presentation timestamps are handled separately from decode order. Mutation checks disable hash verification so semantic defects must be caught by the corresponding media gate.

Scope is local HLS VOD using one licensed clip and desktop Chromium. There are no claims of DRM, DASH, live streams, mobile/TV hardware, real CDN behavior, load testing, speaker audibility, perceptual quality scoring or production business impact. The narrow responsive screenshot is a layout check only. The server is for single-user local testing, and evidence is reproducible rather than cryptographically attested.

## Licences

Original code: [MIT](LICENSE). Big Buck Bunny excerpt, derivatives and film imagery in captures: [CC BY 3.0](licenses/CC-BY-3.0.txt), **(c) copyright 2008, Blender Foundation / www.bigbuckbunny.org**. Changes and source attribution are retained in [media/NOTICE.txt](media/NOTICE.txt). Vendored hls.js 1.7.4: [Apache-2.0](licenses/hls.js-Apache-2.0.txt). The downloaded source sample is ignored; the committed media set is approximately 16 MB.
