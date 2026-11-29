"""Mutation score on a copied real-media package. Never modifies the release asset."""

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from playbacklab.validate import validate


def mutate(package, name):
    master = package / "master.m3u8"
    listing = package / "480p" / "index.m3u8"
    segment = package / "480p" / "segment_002.ts"
    if name == "missing-segment":
        segment.unlink()
    elif name == "corrupt-segment":
        segment.write_bytes(b"Deliberately corrupted media fixture\n" * 20)
    elif name == "wrong-resolution":
        master.write_text(master.read_text().replace("RESOLUTION=854x480", "RESOLUTION=640x360"))
    elif name == "wrong-codecs":
        master.write_text(master.read_text().replace("avc1.64001f", "avc1.4d001f", 1))
    elif name == "underdeclared-bandwidth":
        master.write_text(
            re.sub(r"(?<!-)BANDWIDTH=\d+", "BANDWIDTH=1000", master.read_text(), count=1)
        )
    elif name == "short-target-duration":
        listing.write_text(listing.read_text().replace("TARGETDURATION:2", "TARGETDURATION:1"))
    elif name == "false-segment-duration":
        listing.write_text(listing.read_text().replace("EXTINF:2.000000", "EXTINF:1.500000", 1))
    elif name == "unaligned-rendition":
        text = (
            listing.read_text()
            .replace("segment_002.ts", "temporary.ts")
            .replace("segment_003.ts", "segment_002.ts")
            .replace("temporary.ts", "segment_003.ts")
        )
        listing.write_text(text)
    elif name == "unfinished-playlist":
        listing.write_text(listing.read_text().replace("#EXT-X-ENDLIST", ""))
    elif name == "traversing-segment-uri":
        listing.write_text(listing.read_text().replace("segment_002.ts", "../../source.json"))
    elif name == "nonfinite-duration":
        listing.write_text(listing.read_text().replace("EXTINF:2.000000", "EXTINF:nan", 1))
    else:
        raise ValueError(name)


def main():
    manifest = json.loads((ROOT / "tests" / "fixtures" / "package-mutations.v1.json").read_text())
    baseline = validate(ROOT / "media" / "hls")
    assert baseline["verdict"] == "pass", baseline
    cases = []
    for case in manifest["cases"]:
        with tempfile.TemporaryDirectory(prefix="playback-mutation-") as directory:
            package = Path(directory) / "hls"
            shutil.copytree(ROOT / "media" / "hls", package)
            mutate(package, case["id"])
            result = validate(package, verify_hashes=False)
            failures = [check for check in result["checks"] if not check["passed"]]
            detected = any(check["code"] == case["expected_code"] for check in failures)
            cases.append(dict(case, detected=detected, failures=failures))
            print(
                f"{case['id']}: {'KILLED' if detected else 'MISSED'} / {len(failures)} failures",
                flush=True,
            )
    report = {
        "schema_version": 1,
        "baseline_checks": baseline["check_count"],
        "mutations_detected": sum(case["detected"] for case in cases),
        "mutations_total": len(cases),
        "cases": cases,
        "scope": manifest["scope"],
    }
    target = ROOT / "evidence" / "mutation-results.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    assert report["mutations_detected"] == report["mutations_total"], report


if __name__ == "__main__":
    main()
