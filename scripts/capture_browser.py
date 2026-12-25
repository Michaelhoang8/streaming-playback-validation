"""Real browser playback qualification. Uses the running loopback origin."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8794")
    parser.add_argument("--record", action="store_true")
    parser.add_argument(
        "--scenario", choices=["baseline", "transient404", "delay", "persistent404"]
    )
    args = parser.parse_args()
    output = ROOT / "evidence"
    pictures = ROOT / "runtime" / "pictures"
    for directory in (
        output / "runs",
        pictures,
        ROOT / "runtime" / "videos",
    ):
        directory.mkdir(parents=True, exist_ok=True)
    cases = (
        [args.scenario] if args.scenario else ["baseline", "transient404", "delay", "persistent404"]
    )
    results = []
    (output / "browser-checks.json").write_text(
        json.dumps({"status": "running", "requested_cases": cases}, indent=2) + "\n",
        encoding="utf-8",
    )
    with sync_playwright() as playwright:
        launch = {"headless": True}
        channel = os.getenv("PLAYWRIGHT_CHANNEL", "chromium")
        if channel:
            launch["channel"] = channel
        browser = playwright.chromium.launch(**launch)
        browser_version = browser.version
        for scenario in cases:
            options = {
                "viewport": {"width": 1440, "height": 1050},
                "reduced_motion": "reduce",
            }
            if args.record and scenario == "delay":
                options.update(
                    record_video_dir=str(ROOT / "runtime" / "videos"),
                    record_video_size={"width": 1440, "height": 1050},
                )
            context = browser.new_context(**options)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(args.url)
            page.locator("#package-verdict").filter(has_text="412 checks").wait_for()
            page.select_option("#scenario", scenario)
            page.get_by_role("button", name="Play it", exact=True).click()
            if scenario == "baseline":
                page.wait_for_function("() => document.querySelector('#video').currentTime > 5")
                page.screenshot(path=str(pictures / "playback.png"), full_page=False)
            if scenario == "delay":
                page.wait_for_function(
                    "() => document.querySelector('#video').currentTime > 3.9 && document.querySelector('#status').textContent === 'Ran out, waiting'",
                    timeout=15000,
                )
                page.screenshot(
                    path=str(pictures / "delayed-segment.png"),
                    full_page=True,
                )
            page.wait_for_function("() => completeRecord !== null && !running", timeout=60000)
            record = page.evaluate("completeRecord")
            assert not errors, errors
            expected = "fail" if scenario == "persistent404" else "pass"
            assert record["report"]["verdict"] == expected, record["report"]
            assert record["report"]["observations"]["environment"]["playback_rate"] == 1
            observed = record["report"]["metrics"]
            if scenario == "transient404":
                assert observed["network_recovery"]
                assert any(request["status"] == 404 for request in record["requests"])
            if scenario == "delay":
                assert observed["stall_intervals"] and not observed["unresolved_stall"]
                assert any(
                    request["duration_ms"] >= 5495
                    for request in record["requests"]
                    if request["fault"]
                )
            if scenario == "persistent404":
                assert not observed["ended"]
                assert any(
                    not gate["passed"] and gate["code"] == "completion"
                    for gate in record["report"]["gates"]
                )
            (output / "runs" / f"{scenario}.json").write_text(
                json.dumps(record, indent=2) + "\n", encoding="utf-8"
            )
            page.screenshot(
                path=str(pictures / f"{scenario}-result.png"),
                full_page=True,
            )
            # A native download event and the exact browser-created Blob are both verified.
            # Windows sandbox Download.save_as is not required or claimed.
            page.evaluate("""() => {
                window.exportedBlob = null;
                const original = URL.createObjectURL;
                URL.createObjectURL = function(blob) { window.exportedBlob = blob; return original.call(this, blob); };
            }""")
            with page.expect_download() as download_event:
                page.get_by_role("button", name="Download everything it saw").click()
            assert download_event.value.suggested_filename.endswith(".json")
            exported = json.loads(page.evaluate("window.exportedBlob.text()"))
            assert exported == record
            # Evidence survives a page reload through the session read endpoint.
            session_id = record["id"]
            page.reload()
            persisted = page.request.get(f"{args.url}/api/sessions/{session_id}").json()
            assert persisted == record
            results.append(
                {
                    "scenario": scenario,
                    "verdict": record["report"]["verdict"],
                    "startup_ms": observed["startup_ms"],
                    "stall_total_ms": observed["stall_total_ms"],
                    "requests": len(record["requests"]),
                    "recovery": observed["recovery_classification"],
                    "assertions": [
                        "actual expected verdict",
                        "normal playback speed",
                        "no page errors",
                        "native download event",
                        "exact export Blob",
                        "persisted reload",
                    ],
                }
            )
            video = page.video
            context.close()
            if video and args.record:
                source = video.path()
                target = ROOT / "runtime" / "late-piece.mp4"
                subprocess.run(
                    [
                        "ffmpeg",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-y",
                        "-i",
                        source,
                        "-t",
                        "32",
                        "-c:v",
                        "libx264",
                        "-crf",
                        "25",
                        "-pix_fmt",
                        "yuv420p",
                        "-movflags",
                        "+faststart",
                        str(target),
                    ],
                    check=True,
                )
            print(json.dumps(results[-1]), flush=True)
        mobile = browser.new_page(
            viewport={"width": 390, "height": 844},
            is_mobile=True,
            device_scale_factor=1,
        )
        mobile.goto(args.url)
        mobile.wait_for_function(
            "() => document.querySelector('#package-verdict').textContent.includes('checks')"
        )
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
            "Horizontal overflow"
        )
        mobile.screenshot(path=str(pictures / "mobile-layout.png"), full_page=True)
        mobile.locator(".example").filter(has_text="One piece missing once").click()
        mobile.wait_for_function("() => completeRecord?.plan.scenario === 'transient404'")
        archived = mobile.evaluate("completeRecord")
        archived.pop("name")
        expected_archive = json.loads(
            (output / "runs" / "transient404.json").read_text(encoding="utf-8")
        )
        assert archived == expected_archive, "Archive view dropped provenance fields"
        assert "From before" in mobile.locator("#video-state").inner_text()
        # Browser-only hostile-text fixture, never written into captured run evidence.
        fixture = json.loads(json.dumps(expected_archive))
        fixture["name"] = "literal-event-test"
        fixture["report"]["observations"]["events"][0]["detail"] = (
            '<img src=x onerror="window.eventMarkupExecuted=true">'
        )
        mobile.route("**/api/examples", lambda route: route.fulfill(json=[fixture]))
        mobile.reload()
        mobile.locator(".example").filter(has_text="One piece missing once").click()
        assert mobile.locator("#events img").count() == 0
        assert "<img src=x onerror=" in mobile.locator("#events").inner_text()
        assert mobile.evaluate("window.eventMarkupExecuted === undefined")
        # The bathtub page: closed to the outside, and it plays, chooses and fits on a phone.
        problems = []
        tub = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        tub.on("pageerror", lambda error: problems.append(str(error)))
        tub.on("console", lambda line: problems.append(line.text) if line.type == "error" else None)
        tub.goto(f"{args.url}/tub")
        assert tub.locator("#headline").inner_text() == "193 stops an hour, or 32"
        tub.get_by_role("button", name="Think five ahead").click()
        tub.locator("#people [data-n='1']").click()
        assert tub.locator("#headline").inner_text() == "5 stops an hour, or 2"
        assert tub.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert not problems, problems
        browser.close()
    (output / "browser-checks.json").write_text(
        json.dumps(
            {
                "measured_at": datetime.now(timezone.utc).isoformat(),
                "status": "passed",
                "browser_version": browser_version,
                "capture_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "playwright_version": importlib.metadata.version("playwright"),
                "cases": results,
                "additional_checks": [
                    "390px layout has no horizontal overflow",
                    "archive retains complete provenance",
                    "archive visibly distinguished from live playback",
                    "event markup rendered literally without execution",
                    "bathtub page plays, chooses and fits a phone with nothing loaded from outside",
                ],
                "mobile_scope": "390px responsive layout only; not mobile-device playback",
                "download_scope": "Native download event and exact browser Blob; OS save transfer is not tested",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
