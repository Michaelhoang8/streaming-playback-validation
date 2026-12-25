# Source and derivation

The real media is **Big Buck Bunny** (Blender Foundation, 2008), supplied as a public hardware playback sample by [Atmark Techno](https://manual.atmark-techno.com/armadillo-eva-1500/armadillo-eva-1500_product_manual_ja-1.1.2/ch06.html). That manual identifies the film's CC BY 3.0 licence and attribution. The [original publisher licence page](https://peach.blender.org/about/) also identifies CC BY 3.0 in its indexed public text.

The selected source file is 38,298,339 bytes, 173.75 seconds, 1280×720 at 24 fps, H.264 video with 48 kHz 5.1 AAC audio. Its pinned SHA-256 is:

```text
0a64278ea2a156b163398f39e7ceea2e47c3dc1671ad375698d3a56bf684da34
```

The committed excerpt uses **35.000–59.000 seconds of that source file**. This is a source-file timestamp, not a claim that every online edition has the same edit. Audio is downmixed to stereo and retained with its associated film imagery. No video upscaling is performed: source and highest rendition are both 720p. The source file remains ignored in `runtime/source/`; the 24-second excerpt, poster and HLS package are committed.

[`media/source.json`](../media/source.json) pins the source URL, exact source hash, licence, attribution, selected interval and modifications. [`media/derivation.json`](../media/derivation.json) records the complete FFmpeg argument arrays, encoder version, excerpt hash and every derived asset hash. Re-encoding is reproducible as a process; different FFmpeg/libx264 versions can produce different byte hashes. Offline CI validates the committed package instead of silently substituting a re-encoded asset.

[`media/NOTICE.txt`](../media/NOTICE.txt) applies to the film excerpt, poster, HLS segments and the film imagery visible in screenshots and recordings. The CC BY 3.0 legal-code copy was obtained from [SPDX's licence data](https://github.com/spdx/license-list-data/blob/main/text/CC-BY-3.0.txt). [`licenses/manifest.json`](../licenses/manifest.json) pins that copy and the vendored hls.js licence and script. Original project code is MIT licensed. The media creators do not endorse this project.

The deliberately broken package copies and small algorithm unit-test observations are **generated test fixtures**. They are kept distinct from the real film and actual browser evidence.

## Speeds

`bath/drives/speeds.json` comes from the driving downloads in [uccmisl/5Gdataset](https://github.com/uccmisl/5Gdataset) (GPL-3.0): Darijo Raca, Dylan Leahy, Cormac J. Sreenan and Jason J. Quinlan, "Beyond Throughput, The Next Generation: a 5G Dataset with Channel and Context Metrics", ACM Multimedia Systems Conference, 2020. `bath/drives/prepare.py` keeps the download speed for each second, the day and the starting time, and drops the positions and everything else. A second with no reading takes the one before.

## Fonts

Chewy (Apache-2.0) and DM Sans (OFL 1.1), from the Fontsource packages, version 5.3.1.
