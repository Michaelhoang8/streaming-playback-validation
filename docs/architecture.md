# Architecture and measurement boundaries

```mermaid
flowchart LR
    A[Licensed source MP4 / ignored] --> B[24-second attributed excerpt]
    B --> C[FFmpeg packaging / 3 HLS renditions]
    C --> D[Hashes + playlists + ffprobe + independent decode]
    D --> E[Package release checks]
    C --> F[Loopback Python origin / isolated fault plan]
    F --> G[hls.js + browser MediaSource]
    F --> H[Origin request IDs and service timings]
    G --> I[Player events + fragment loads + frame counters]
    H --> J[Qualification rules / persisted run JSON]
    I --> J
    E --> K[CI release evidence]
    J --> K
```

## Package profile

This is a strict, small HLS **VOD** profile: three muxed H.264 High@3.1 / AAC-LC MPEG-TS renditions, 24 fps, stereo 48 kHz, twelve two-second segments per rendition, closed 48-frame GOPs and no discontinuities. The dimensions are 426×240, 854×480 and 1280×720. Square-pixel rounding makes the two smaller dimensions very slightly different from exact 16:9; that actual resolution is declared in the master.

The validator checks all pinned media hashes; playlist finalization and safe relative URIs; segment existence/counts; actual stream properties; first-video-packet keyframes; strictly increasing decode timestamps; presentation duration and gap/overlap; matching cross-rendition presentation boundaries; advertised peak/average bitrates; and independent FFmpeg audio/video decode. B-frame **presentation** timestamps need not be in packet order, so continuity uses the presentation span while the decode-order gate uses DTS.

Peak bitrate follows the contiguous-window definition in [RFC 8216](https://www.rfc-editor.org/rfc/rfc8216): qualifying windows span 0.5–1.5 target durations. The master reserves 10% above the measured peak and declares the measured average. This is not a generic HLS conformance parser: encryption, alternate audio groups, live sliding windows, byte ranges, discontinuities and fragmented MP4 are outside its accepted profile.

## Origin and isolation

`LabServer` binds to `127.0.0.1`. Creating a session validates a fixed scenario enum, a segment index from 0 to 11 and a delay no larger than 6000ms. The target is always the committed package. Users cannot supply upstream URLs, filesystem roots or shell commands. A one-shot fault is consumed atomically across renditions within its session; a permanent outage affects that segment index in every rendition. Each request has a sequential session-local ID, URI, attempt number, chosen HTTP status, byte count and fault annotation.

Session JSON is atomically replaced after origin observations and final qualification. Finishing rejects in-flight origin requests and becomes immutable. The process caps active sessions, total sessions, requests per session and submitted observation counts/body size. Previously saved evidence remains readable after a restart; a stopped/restarted run is not resumable. Concurrent runs have separate fault counters and request logs.

## Two clocks, separate questions

Origin `start_ms`, `end_ms` and `duration_ms` come from Python's monotonic clock relative to session creation. Duration covers origin handling and injected delay **before socket delivery**; it is not a claimed end-to-end network RTT or proof the browser consumed every response byte. hls.js `segment_loaded` events record actual received payload bytes and client fragment loading duration.

Player event/sample timestamps use `performance.now()` relative to player attachment. Their absolute numbers must not be subtracted from each other. The recovery evidence joins a failed origin request to a later successful request for the same media segment index and a matching client fragment-load observation. Rendition fallback is permitted and remains visible in the exact URIs and level events.

Startup is attachment-to-first-`playing`. Rebuffering begins only at `waiting` **after** first playback and ends at the next `playing`; initial startup waiting is excluded. A request retry with no such interval is labelled transparent recovery, not a playback stall. Decoded frames use Chromium's `webkitDecodedFrameCount`; dropped frames use `getVideoPlaybackQuality()`. Runs use playback rate 1, a deliberate two-second buffer target and four-second maximum to expose the delayed-segment fault.

## The bathtub

`bath/tub.py` replays 16 recorded drives against the real piece sizes. A download uses each second's recorded speed in turn, so a piece that straddles a slow second takes as long as it would have. The film starts with the first piece and stops whenever the next arrives after the tub is empty. `bath/tub.js` is the same thing for the page, and `bath/tub.test.js` compares the two on every drive. The four ways of choosing are a fixed size, a rate rule (harmonic mean of five downloads), a buffer rule (thresholds at 8 and 16 seconds) and model predictive control over five pieces with the guess lowered by its recent error.

`/tub` is served under its own content policy: scripts and styles only from the file itself, and no connections at all.

## Trust and threat model

Media and public source pages are untrusted inputs. HLS references reject traversal, encoded paths, absolute paths, backslashes and remote URLs. The UI constructs elements with text content rather than inserting event HTML. The origin enforces same-origin writes and loopback Host values; JSON input contracts reject nonfinite values, unbounded delays, invalid frame counters and backwards clocks. Completed records cannot be overwritten through the API.

This remains a single-user development server, not an authenticated multi-tenant product. A local user with filesystem access can alter evidence, source or code. Client measurements are not remotely attested: a custom local client could manufacture syntactically valid observations. The stronger provenance is the committed automated browser harness, independently observed origin records, code/package fingerprints and repeatable CI. Artifact hashes detect changed files relative to the recorded manifest; they are not signatures or claims of tamper-proof storage.
