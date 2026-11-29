# Evidence index

These are captures and logs of the implemented local application, not conceptual mockups. The media visible within the application is the attributed CC BY 3.0 Big Buck Bunny excerpt described in [`media/NOTICE.txt`](../media/NOTICE.txt).

| File | Capture description |
| --- | --- |
| `screenshots/playback.png` | Actual baseline video playback after media time exceeds five seconds, with decoded-frame and buffer counters |
| `screenshots/baseline-result.png` | Completed clean run and its release gates |
| `screenshots/transient404-result.png` | Completed one-shot 404 run, actual rendition fallback/request evidence and transparent-recovery result |
| `screenshots/delayed-segment.png` | Actual waiting state after the target segment is delayed; origin request still pending when captured |
| `screenshots/delay-result.png` | Recovered delay run with measured waiting-to-playing interval and successful completion |
| `screenshots/persistent404-result.png` | Expected blocked release after the segment is unavailable in every rendition |
| `screenshots/mobile-layout.png` | 390px responsive layout and no-horizontal-overflow assertion; not real mobile-device playback |
| `playback-recovery.mp4` | Actual automated browser recording of the delayed-segment experiment, encoded from Playwright WebM to H.264 MP4; capped at 32 seconds and not composited. It records the UI and media playback, without captured audio |

`runs/*.json` contains complete origin requests and player observations for each case. The recording and PNGs are presentation evidence; assertions operate on the actual run records. `browser-checks.json` includes tool/browser versions, case summaries and capture-script hash. Session records pin the package derivation, origin, qualification logic, player code and vendored hls.js hashes.

The browser export test verifies a real native download event, its suggested filename and the exact browser-created JSON Blob. It does not claim to test the operating system's file-save transfer. Reload checks compare persisted API evidence with the exact exported record.

Additional browser checks verify that the archive keeps complete provenance, visibly identifies recorded evidence, and renders an HTML-looking event literally without executing it. The hostile-text fixture exists only inside a browser interception after normal screenshots are saved; it is never written into the captured run corpus.

`package-validation.json` covers all committed media. `mutation-results.json` refers to deliberately modified copies, separate from the unchanged package. Unit observations in the test source are generated algorithm fixtures, not captured playback. The package and browser fixtures use real film media.
