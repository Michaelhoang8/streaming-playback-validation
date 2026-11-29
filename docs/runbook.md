# Running and diagnosing a qualification

Python 3.12+ and `ffmpeg`/`ffprobe` on PATH are required. Runtime Python code uses only the standard library. The pinned hls.js browser bundle and media are included, so opening the application needs no npm install or external media requests.

```sh
python -m playbacklab.validate
python -m playbacklab.server
```

Open `http://127.0.0.1:8794` in Chromium or Edge. Select a scenario and starting rendition, then run qualification. The starting rendition is a player preference; error recovery can select another rendition. The 404 experiment deliberately allows that fallback. The player starts muted; the music button enables audio. Audio bytes are independently decoded by the package gate, but the browser suite does not claim audible speaker validation.

Use a fresh run to change conditions. Pause/stop controls support manual investigation; stopping early intentionally fails completion. An experimental run is limited to 45 seconds, and finishing waits for any pending delayed response. A scenario that never fetches its configured target cannot pass the fault-exercised gate.

The complete run lives at `runtime/runs/<session-id>.json`. The export contains the exact request IDs, fault plan, player observations, package/code fingerprints and gate decisions. Recorded experiments in the page load committed evidence; they do not silently replay the video or replace current playback with a synthetic animation. API records remain readable after a restart. The server permits 16 active sessions and 256 total sessions per process; restart it after reaching capacity.

## Checks and browser evidence

```sh
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m unittest discover -s tests -v
python scripts/check_mutations.py
python scripts/capture_browser.py --record
```

The last command requires the origin running. It defaults to Playwright's pinned Chromium browser; `PLAYWRIGHT_CHANNEL=msedge` selects an installed Edge version for additional exploratory testing. The suite performs four actual normal-speed playback experiments, asserts expected verdicts and fault behavior, verifies exported JSON, captures screenshots and records the delay experiment. Expected permanent-outage failure is a successful negative test; an unexpectedly passing outage fails the suite.

CI uses Ubuntu 24.04, Python 3.12 and Playwright 1.58. Tool/browser installation needs network access; the media package, mutation checks and browser experiments use committed files and a loopback origin. No CDN, source-media download, Microsoft account or paid service is used by the tests.

## Failure triage

| Symptom | Inspect and respond |
| --- | --- |
| Hash gate fails | Compare exact file hash to `media/derivation.json`; do not regenerate the manifest just to accept an unknown change |
| Codec/resolution/bitrate mismatch | Inspect `ffprobe` stream output and master attributes; rebuild with the intended profile |
| Alignment or continuity fails | Compare segment presentation starts and spans; confirm 24fps, 48-frame fixed GOP and disabled scene-cut keyframes |
| 404 recovery fails | Follow the failed request ID, next rendition playlist, successful segment URI and matching client fragment-load event |
| Delay shows no stall | Inspect target segment, buffer samples and actual injected delay; do not claim visible recovery when the buffer masks the fault |
| Persistent fault unexpectedly passes | Confirm the fault targets every rendition and the completion gate is based on an actual `ended` event |
| Evidence finish returns 409 | An origin request is still running or the record has already finished; never overwrite a completed result |
| Package unavailable | Run the offline validator to generate its report before starting the UI |

To repackage the included excerpt, run `python scripts/package_media.py`, then validate and recapture evidence. To recreate the excerpt from the original download, explicitly run `python scripts/fetch_source.py` and `python scripts/package_media.py --from-source`. The download step requires the pinned source hash. Changes to encoder versions produce new derived hashes and require fresh evidence. The raw source stays ignored.
