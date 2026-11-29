# Explaining the project

“I built a local video playback qualification pipeline. It takes a licensed excerpt of a real film, packages it into three HLS renditions, validates the actual encoded segments, and then plays it in a real browser while deliberately delaying or failing specific segment requests. The output is an evidence record and a release decision, not just a screenshot of a player.”

## What makes the checks useful

“A playlist can look correct while the media is wrong. I check the stream dimensions and codecs with ffprobe, decode every audio/video segment independently with FFmpeg, and compare segment presentation boundaries across renditions. Then I deliberately damage copies of the package. Hash checking is disabled during those mutation experiments so a checksum failure can't hide a weak timing or codec check.”

“A network error doesn't necessarily mean the viewer saw a stall. In the one-shot 404 run, hls.js fetched the same segment from another rendition and playback kept going. The delayed response actually exhausted the small buffer, so I measured a waiting-to-playing interval. The persistent outage never completed and was correctly rejected.”

## Questions worth being ready for

**Why keep origin and browser clocks separate?** They start at different moments and use different monotonic clocks. I measure durations within each domain and join evidence by segment index and request IDs. I don't subtract raw browser milliseconds from server milliseconds and call it network latency.

**What did you do about B frames?** Packet presentation timestamps can be reordered. Decode timestamps must increase; presentation spans determine segment duration and continuity. Confusing those checks would reject valid H.264 streams.

**Why is the two-second buffer deliberate?** A normal larger buffer can hide a delayed request. This small, declared buffer setting makes fault behavior observable. It is a test condition, not a claim about Tubi's production player configuration.

**What does the permanent-outage result demonstrate?** hls.js can try alternate renditions, but they all fail the targeted segment. The suite expects a blocked release, incomplete playback and actual recorded fault responses. The negative test passes only when the application's release decision fails.

**Why the fixed package hashes?** They identify the exact media used by the captured run. Rebuilding with another encoder version can produce different bytes, so I preserve the commands and version rather than claiming all FFmpeg builds are byte-identical.

**What hasn't been demonstrated?** Production-scale load, real CDNs, mobile/TV hardware, DASH, DRM, live streaming, speaker audibility, perceptual quality scoring or production business impact. The real scope is local HLS packaging, decoding, browser fault recovery and regression evidence.

## Defensible resume wording

- Built a Python/FFmpeg HLS qualification pipeline for a licensed film excerpt, validating three renditions with pinned hashes, stream checks, segment alignment and independent decode gates.
- Automated real-browser fault tests with Playwright and hls.js, correlating origin request evidence with client fragment events and measuring startup, retry behavior and visible playback stalls.
- Added release decisions, persistent evidence exports, negative tests and semantic package mutations with an offline-media CI workflow.

Use these statements only after reviewing the code and reproducing the runs yourself. The repo shows an independent portfolio implementation, not work performed for the referenced employer.
