"""Rebuild the committed package from the attributed excerpt, or create it from source."""

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from playbacklab.media import peak_bandwidth, playlist, run, sha256


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-source", action="store_true")
    args = parser.parse_args()
    commands = []

    def ffmpeg(arguments):
        command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + arguments
        commands.append(command)
        run(command)

    media = ROOT / "media"
    media.mkdir(exist_ok=True)
    excerpt = media / "excerpt.mp4"
    if args.from_source:
        ffmpeg(
            [
                "-ss",
                "35",
                "-i",
                "runtime/source/Big_Buck_Bunny_3min.mp4",
                "-t",
                "24",
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-c:v",
                "libx264",
                "-preset",
                "slow",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-r",
                "24",
                "-c:a",
                "aac",
                "-ac",
                "2",
                "-ar",
                "48000",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                "media/excerpt.mp4",
            ]
        )
    if not excerpt.exists():
        raise SystemExit("Missing committed excerpt; fetch source and use --from-source")
    ffmpeg(["-i", "media/excerpt.mp4", "-frames:v", "1", "media/poster.jpg"])
    profiles = [
        ("240p", 426, 240, 300),
        ("480p", 854, 480, 700),
        ("720p", 1280, 720, 1400),
    ]
    master_lines = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-INDEPENDENT-SEGMENTS"]
    package = media / "hls"
    for name, width, height, rate in profiles:
        (package / name).mkdir(parents=True, exist_ok=True)
        ffmpeg(
            [
                "-i",
                "media/excerpt.mp4",
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-vf",
                f"scale={width}:{height},setsar=1",
                "-c:v",
                "libx264",
                "-preset",
                "slow",
                "-profile:v",
                "high",
                "-level:v",
                "3.1",
                "-b:v",
                f"{rate}k",
                "-maxrate",
                f"{rate}k",
                "-bufsize",
                f"{rate * 2}k",
                "-r",
                "24",
                "-g",
                "48",
                "-keyint_min",
                "48",
                "-sc_threshold",
                "0",
                "-force_key_frames",
                "expr:gte(t,n_forced*2)",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-ac",
                "2",
                "-ar",
                "48000",
                "-b:a",
                "96k",
                "-f",
                "hls",
                "-hls_time",
                "2",
                "-hls_playlist_type",
                "vod",
                "-hls_flags",
                "independent_segments",
                "-hls_segment_filename",
                f"media/hls/{name}/segment_%03d.ts",
                f"media/hls/{name}/index.m3u8",
            ]
        )
        listing = playlist(package / name / "index.m3u8")
        segments = [
            dict(item, bytes=(package / name / item["uri"]).stat().st_size)
            for item in listing["segments"]
        ]
        peak = peak_bandwidth(segments, listing["target_duration"])
        average = math.ceil(
            sum(item["bytes"] for item in segments) * 8 / sum(item["duration"] for item in segments)
        )
        master_lines += [
            f"#EXT-X-STREAM-INF:BANDWIDTH={math.ceil(peak * 1.10)},AVERAGE-BANDWIDTH={average},"
            f'RESOLUTION={width}x{height},FRAME-RATE=24.000,CODECS="avc1.64001f,mp4a.40.2"',
            f"{name}/index.m3u8",
        ]
    (package / "master.m3u8").write_text("\n".join(master_lines) + "\n", encoding="utf-8")
    files = {
        str(path.relative_to(media)).replace("\\", "/"): {
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
        }
        for path in sorted(media.rglob("*"))
        if path.is_file() and path.suffix in {".mp4", ".jpg", ".ts", ".m3u8"}
    }
    report = {
        "schema_version": 1,
        "source_manifest_sha256": sha256(media / "source.json"),
        "ffmpeg_version": run(["ffmpeg", "-version"]).splitlines()[0],
        "commands": commands,
        "files": files,
        "reproducibility": "Exact committed bytes pinned; rebuilding with another encoder version may produce different hashes.",
    }
    (media / "derivation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Packaged {len(files)} files; {sum(item['bytes'] for item in files.values()):,} bytes")


if __name__ == "__main__":
    main()
