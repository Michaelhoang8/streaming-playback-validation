"""Validate bytes, HLS declarations and independently decodable segment timelines."""

import argparse
import json
import math
import subprocess
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

from .media import (
    MediaError,
    local_path,
    master,
    peak_bandwidth,
    playlist,
    probe,
    sha256,
)

ROOT = Path(__file__).resolve().parents[1]
PROBE_CACHE = {}
DECODE_CACHE = {}


def validate(package, verify_hashes=True):
    package = Path(package)
    checks = []
    renditions = []

    def check(code, scope, passed, observed, expected):
        checks.append(
            {
                "code": code,
                "scope": scope,
                "passed": bool(passed),
                "observed": observed,
                "expected": expected,
            }
        )

    if verify_hashes:
        manifest = json.loads((package.parent / "derivation.json").read_text(encoding="utf-8"))
        for name, pinned in manifest["files"].items():
            path = local_path(package.parent, name)
            actual = sha256(path) if path.is_file() else "missing"
            check("integrity", name, actual == pinned["sha256"], actual, pinned["sha256"])
        check(
            "source_manifest",
            "source.json",
            sha256(package.parent / "source.json") == manifest["source_manifest_sha256"],
            sha256(package.parent / "source.json"),
            manifest["source_manifest_sha256"],
        )
    try:
        variants = master(package / "master.m3u8")
    except (ValueError, OSError) as error:
        check("master", "master.m3u8", False, str(error), "Valid local HLS VOD master")
        return finish(checks, renditions)
    check("variant_count", "master.m3u8", len(variants) == 3, len(variants), 3)
    for variant in variants:
        name = variant["uri"].split("/")[0]
        path = local_path(package, variant["uri"])
        try:
            media = playlist(path)
        except (ValueError, OSError) as error:
            check(
                "playlist",
                variant["uri"],
                False,
                str(error),
                "Finalized local VOD playlist",
            )
            continue
        items = []
        timeline = []
        check(
            "segment_count",
            name,
            len(media["segments"]) == 12,
            len(media["segments"]),
            12,
        )
        for index, segment in enumerate(media["segments"]):
            segment_path = local_path(path.parent, segment["uri"])
            scope = f"{name}/{segment['uri']}"
            check(
                "segment_exists",
                scope,
                segment_path.is_file(),
                segment_path.is_file(),
                True,
            )
            if not segment_path.is_file():
                continue
            items.append(dict(segment, bytes=segment_path.stat().st_size))
            digest = sha256(segment_path)
            try:
                if digest not in PROBE_CACHE:
                    PROBE_CACHE[digest] = (
                        probe(segment_path),
                        probe(segment_path, packets=True),
                    )
                stream_data, packet_data = PROBE_CACHE[digest]
                videos = [
                    stream for stream in stream_data["streams"] if stream["codec_type"] == "video"
                ]
                audios = [
                    stream for stream in stream_data["streams"] if stream["codec_type"] == "audio"
                ]
                if len(videos) != 1 or len(audios) != 1:
                    raise MediaError("Expected one video and one audio stream")
                video, audio = videos[0], audios[0]
                packets = packet_data["packets"]
                if not packets:
                    raise MediaError("No video packets")
                pts = [float(packet["pts_time"]) for packet in packets]
                dts = [float(packet["dts_time"]) for packet in packets]
                frame_duration = float(Fraction(video["avg_frame_rate"])) ** -1
                start = min(pts)
                end = max(
                    float(packet["pts_time"]) + float(packet["duration_time"]) for packet in packets
                )
                timeline.append(
                    {
                        "index": index,
                        "start": start,
                        "end": end,
                        "duration": round(end - start, 6),
                        "sha256": digest,
                    }
                )
                resolution = f"{video['width']}x{video['height']}"
                check(
                    "resolution",
                    scope,
                    resolution == variant.get("RESOLUTION"),
                    resolution,
                    variant.get("RESOLUTION"),
                )
                codecs = (
                    video["codec_name"],
                    video.get("profile"),
                    video.get("level"),
                    audio["codec_name"],
                    audio.get("profile"),
                )
                expected_codecs = ("h264", "High", 31, "aac", "LC")
                check(
                    "codec",
                    scope,
                    codecs == expected_codecs and variant.get("CODECS") == "avc1.64001f,mp4a.40.2",
                    {"streams": codecs, "declaration": variant.get("CODECS")},
                    {
                        "streams": expected_codecs,
                        "declaration": "avc1.64001f,mp4a.40.2",
                    },
                )
                check(
                    "audio",
                    scope,
                    audio["sample_rate"] == "48000" and audio["channels"] == 2,
                    [audio["sample_rate"], audio["channels"]],
                    ["48000", 2],
                )
                actual_fps = float(Fraction(video["avg_frame_rate"]))
                check(
                    "frame_rate",
                    scope,
                    actual_fps == 24 and float(variant.get("FRAME-RATE", "0")) == actual_fps,
                    actual_fps,
                    variant.get("FRAME-RATE"),
                )
                check(
                    "keyframe",
                    scope,
                    "K" in packets[0]["flags"],
                    packets[0]["flags"],
                    "First video packet is keyframe",
                )
                check(
                    "decode_order",
                    scope,
                    all(b > a for a, b in zip(dts, dts[1:])),
                    [dts[0], dts[-1]],
                    "Strictly increasing DTS; PTS may reorder for B frames",
                )
                check(
                    "segment_duration",
                    scope,
                    abs(end - start - segment["duration"]) <= frame_duration + 1e-6,
                    round(end - start, 6),
                    segment["duration"],
                )
                if digest not in DECODE_CACHE:
                    decoded = subprocess.run(
                        [
                            "ffmpeg",
                            "-hide_banner",
                            "-loglevel",
                            "error",
                            "-xerror",
                            "-err_detect",
                            "explode",
                            "-i",
                            str(segment_path),
                            "-map",
                            "0:v:0",
                            "-map",
                            "0:a:0",
                            "-f",
                            "null",
                            "-",
                        ],
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    DECODE_CACHE[digest] = {
                        "returncode": decoded.returncode,
                        "stderr": decoded.stderr[:1200],
                    }
                decoded = DECODE_CACHE[digest]
                check(
                    "decode",
                    scope,
                    decoded["returncode"] == 0 and not decoded["stderr"],
                    decoded,
                    "Independent video + audio decode without errors",
                )
            except (MediaError, KeyError, ValueError, ZeroDivisionError) as error:
                check("probe", scope, False, str(error), "Readable H.264/AAC segment")
        for before, after in zip(timeline, timeline[1:]):
            gap = round(after["start"] - before["end"], 6)
            check(
                "continuity",
                f"{name}:{before['index']}→{after['index']}",
                abs(gap) < 1e-5,
                gap,
                "0-second video presentation gap/overlap",
            )
        if len(items) == len(media["segments"]):
            peak = peak_bandwidth(items, media["target_duration"])
            average = math.ceil(
                sum(item["bytes"] for item in items) * 8 / sum(item["duration"] for item in items)
            )
            try:
                advertised_peak = int(variant.get("BANDWIDTH", "0"))
                advertised_average = int(variant.get("AVERAGE-BANDWIDTH", "0"))
                check(
                    "peak_bandwidth",
                    name,
                    advertised_peak >= peak,
                    peak,
                    advertised_peak,
                )
                check(
                    "average_bandwidth",
                    name,
                    abs(advertised_average - average) <= 1,
                    average,
                    advertised_average,
                )
            except ValueError as error:
                check("bandwidth", name, False, str(error), "Integer bitrates")
        else:
            peak = average = None
        renditions.append(
            {
                "name": name,
                "resolution": variant.get("RESOLUTION"),
                "segments": timeline,
                "peak_bits_per_second": peak,
                "average_bits_per_second": average,
                "duration": sum(item["duration"] for item in media["segments"]),
            }
        )
    if renditions:
        reference = renditions[0]
        for rendition in renditions[1:]:
            pairs = zip(reference["segments"], rendition["segments"])
            offsets = [round(abs(left["start"] - right["start"]), 6) for left, right in pairs]
            aligned = len(rendition["segments"]) == len(reference["segments"]) and all(
                value < 1e-5 for value in offsets
            )
            check(
                "alignment",
                rendition["name"],
                aligned,
                offsets,
                "All video segment starts match the reference within 10 microseconds",
            )
    return finish(checks, renditions)


def finish(checks, renditions):
    return {
        "schema_version": 1,
        "verdict": "pass" if all(item["passed"] for item in checks) else "fail",
        "checks": checks,
        "renditions": renditions,
        "check_count": len(checks),
        "failed_count": sum(not item["passed"] for item in checks),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=ROOT / "media" / "hls")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "evidence" / "package-validation.json"
    )
    args = parser.parse_args()
    report = validate(args.package)
    report["measured_at"] = datetime.now(timezone.utc).isoformat()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"{report['verdict'].upper()}: {report['check_count']} checks; {report['failed_count']} failures"
    )
    for failure in [item for item in report["checks"] if not item["passed"]][:10]:
        print(failure)
    raise SystemExit(report["verdict"] != "pass")


if __name__ == "__main__":
    main()
