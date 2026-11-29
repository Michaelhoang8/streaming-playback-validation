"""Check pinned licence/vendor files and recompute recorded release decisions."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from playbacklab.qualification import qualify, validate_observations, validate_plan  # noqa: E402


def main():
    manifest = json.loads((ROOT / "licenses" / "manifest.json").read_text(encoding="utf-8"))
    for name, record in manifest["files"].items():
        digest = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        assert digest == record["sha256"], f"Pinned third-party content changed: {name}"
    runs = sorted((ROOT / "evidence" / "runs").glob("*.json"))
    assert len(runs) == 4, "Expected four recorded scenarios"
    for path in runs:
        run = json.loads(path.read_text(encoding="utf-8"))
        plan = validate_plan(run["plan"])
        observations = validate_observations(run["report"]["observations"])
        result = qualify(plan, observations, run["requests"])
        for key in ("verdict", "metrics", "gates"):
            assert result[key] == run["report"][key], (
                f"Recorded decision differs: {path.name}/{key}"
            )
        assert result["verdict"] == ("fail" if plan["scenario"] == "persistent404" else "pass")
        expected_fingerprints = {
            "package_derivation_sha256": ROOT / "media" / "derivation.json",
            "origin_sha256": ROOT / "playbacklab" / "server.py",
            "qualification_sha256": ROOT / "playbacklab" / "qualification.py",
            "player_sha256": ROOT / "web" / "app.js",
            "hls_js_sha256": ROOT / "web" / "vendor" / "hls.min.js",
        }
        for key, source in expected_fingerprints.items():
            assert hashlib.sha256(source.read_bytes()).hexdigest() == run["fingerprints"][key], (
                f"Stale evidence fingerprint: {path.name}/{key}"
            )
    print(
        f"Verified {len(manifest['files'])} licence/vendor hashes and recomputed all {len(runs)} recorded decisions"
    )


if __name__ == "__main__":
    main()
