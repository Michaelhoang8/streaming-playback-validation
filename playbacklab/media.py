"""Small, deliberately strict parser for this project's MPEG-TS HLS VOD profile."""

import hashlib
import json
import math
import re
import subprocess
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit


class MediaError(ValueError):
    pass


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(arguments):
    result = subprocess.run(arguments, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise MediaError(result.stderr[-2000:])
    return result.stdout


def probe(path, packets=False):
    command = ["ffprobe", "-v", "error", "-show_streams", "-show_format"]
    if packets:
        command += ["-show_packets", "-select_streams", "v:0"]
    return json.loads(run(command + ["-of", "json", str(path)]))


def local_path(root, uri):
    """Forbid remote, encoded, absolute, backslash and escaping HLS references."""
    decoded = unquote(uri)
    parsed = urlsplit(decoded)
    if (
        decoded != uri
        or parsed.scheme
        or parsed.netloc
        or parsed.query
        or parsed.fragment
        or "\\" in uri
        or "\x00" in uri
        or uri.startswith("/")
        or any(part in {"..", ".", ""} for part in uri.split("/"))
    ):
        raise MediaError(f"Unsafe local URI: {uri!r}")
    base = Path(root).resolve()
    target = base.joinpath(*PurePosixPath(uri).parts).resolve()
    if not target.is_relative_to(base):
        raise MediaError(f"URI escapes package: {uri!r}")
    return target


def attributes(value):
    result = {}
    cursor = 0
    # Commas inside CODECS quotes must remain part of the value.
    for match in re.finditer(r'([A-Z0-9-]+)=("[^"]*"|[^,]+)(?:,|$)', value):
        if match.start() != cursor:
            raise MediaError("Malformed attribute list")
        cursor = match.end()
        key, item = match.groups()
        if key in result:
            raise MediaError(f"Duplicate attribute {key}")
        result[key] = item.strip('"')
    if cursor != len(value):
        raise MediaError("Malformed attribute list")
    return result


def master(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "#EXTM3U":
        raise MediaError("Missing EXTM3U header")
    variants = []
    pending = None
    for line in lines[1:]:
        if line.startswith("#EXT-X-STREAM-INF:"):
            if pending is not None:
                raise MediaError("STREAM-INF has no URI")
            pending = attributes(line.split(":", 1)[1])
        elif line and not line.startswith("#"):
            if pending is None:
                raise MediaError("Unexpected master URI")
            pending["uri"] = line
            local_path(Path(path).parent, line)
            variants.append(pending)
            pending = None
    if pending is not None or not variants:
        raise MediaError("Incomplete master playlist")
    if len({variant["uri"] for variant in variants}) != len(variants):
        raise MediaError("Repeated rendition URI")
    return variants


def playlist(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "#EXTM3U":
        raise MediaError("Missing EXTM3U header")
    target = None
    duration = None
    segments = []
    for line in lines[1:]:
        if line.startswith("#EXT-X-TARGETDURATION:"):
            target = int(line.split(":", 1)[1])
        elif line.startswith("#EXTINF:"):
            if duration is not None:
                raise MediaError("EXTINF without segment")
            duration = float(line.split(":", 1)[1].split(",")[0])
            if not math.isfinite(duration) or duration <= 0:
                raise MediaError("Segment duration must be finite and positive")
        elif line and not line.startswith("#"):
            if duration is None:
                raise MediaError("Segment without EXTINF")
            local_path(Path(path).parent, line)
            segments.append({"uri": line, "duration": duration})
            duration = None
    if target is None or target <= 0 or not segments or duration is not None:
        raise MediaError("Incomplete media playlist")
    if "#EXT-X-ENDLIST" not in lines or "#EXT-X-PLAYLIST-TYPE:VOD" not in lines:
        raise MediaError("Only finalized VOD playlists are accepted")
    # RFC 8216 rounds EXTINF to the nearest integer for TARGETDURATION.
    if any(math.floor(item["duration"] + 0.5) > target for item in segments):
        raise MediaError("EXTINF exceeds target duration")
    if len({item["uri"] for item in segments}) != len(segments):
        raise MediaError("Repeated segment URI")
    return {"target_duration": target, "segments": segments}


def peak_bandwidth(items, target_duration):
    """RFC 8216 peak over contiguous windows spanning 0.5–1.5 target durations."""
    peak = 0
    for first in range(len(items)):
        duration = size = 0
        for item in items[first:]:
            duration += item["duration"]
            size += item["bytes"]
            if duration > target_duration * 1.5:
                break
            if duration >= target_duration * 0.5:
                peak = max(peak, math.ceil(size * 8 / duration))
    if not peak:
        raise MediaError("No segment window qualifies for peak bandwidth")
    return peak
