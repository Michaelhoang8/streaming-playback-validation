"""Explicit network step. Runtime and CI use the committed excerpt instead."""

import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
URL = "https://download.atmark-techno.com/sample/movie/big_buck_bunny_720p-5.1ch-3min.mp4"
SHA256 = "0a64278ea2a156b163398f39e7ceea2e47c3dc1671ad375698d3a56bf684da34"
SIZE = 38_298_339


def main():
    target = ROOT / "runtime" / "source" / "Big_Buck_Bunny_3min.mp4"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with urlopen(URL, timeout=60) as response, target.open("wb") as output:
            while block := response.read(1024 * 1024):
                output.write(block)
    content = target.read_bytes()
    if len(content) != SIZE or hashlib.sha256(content).hexdigest() != SHA256:
        raise ValueError("Source differs from the pinned download; do not package it")
    record = {
        "url": URL,
        "source_page": "https://manual.atmark-techno.com/armadillo-eva-1500/armadillo-eva-1500_product_manual_ja-1.1.2/ch06.html",
        "publisher_license": "https://peach.blender.org/about/",
        "license": "CC-BY-3.0",
        "license_url": "https://creativecommons.org/licenses/by/3.0/",
        "attribution": "(c) copyright 2008, Blender Foundation / www.bigbuckbunny.org",
        "verified_on": "2026-11-29",
        "bytes": len(content),
        "sha1": hashlib.sha1(content).hexdigest(),
        "sha256": hashlib.sha256(content).hexdigest(),
        "original_ignored": True,
        "excerpt_start_seconds": 35,
        "excerpt_duration_seconds": 24,
        "changes": "24-second excerpt at source-file 35.000-59.000s; H.264/AAC transcode with 5.1-to-stereo downmix, three HLS renditions and poster frame; attribution retained",
    }
    (ROOT / "media").mkdir(exist_ok=True)
    (ROOT / "media" / "source.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
