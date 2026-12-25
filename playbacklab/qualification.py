"""Release decisions from recorded player and origin observations, not screenshots."""

import math
import json

SCENARIOS = {"baseline", "transient404", "delay", "persistent404"}


def validate_plan(value):
    if not isinstance(value, dict) or set(value) - {"scenario", "segment", "delay_ms"}:
        raise ValueError("Expected scenario, segment and optional delay_ms")
    scenario = value.get("scenario")
    segment = value.get("segment", 2)
    delay = value.get("delay_ms", 5500 if scenario == "delay" else 0)
    if scenario not in SCENARIOS:
        raise ValueError("Unknown scenario")
    if type(segment) is not int or not 0 <= segment <= 11:
        raise ValueError("segment must be an integer from 0 to 11")
    if type(delay) is not int or not 0 <= delay <= 6000:
        raise ValueError("delay_ms must be an integer from 0 to 6000")
    if (scenario == "delay" and delay < 100) or (scenario != "delay" and delay != 0):
        raise ValueError("Only the delay scenario accepts a nonzero delay of at least 100ms")
    return {"scenario": scenario, "segment": segment, "delay_ms": delay}


def validate_observations(value):
    if not isinstance(value, dict) or set(value) != {
        "events",
        "samples",
        "environment",
    }:
        raise ValueError("Expected events, samples and environment")
    events, samples = value["events"], value["samples"]
    if not isinstance(events, list) or not 1 <= len(events) <= 1000:
        raise ValueError("Expected 1–1000 player events")
    if not isinstance(samples, list) or len(samples) > 1000:
        raise ValueError("At most 1000 player samples")
    previous = -1
    for event in events:
        if not isinstance(event, dict) or set(event) != {
            "type",
            "t_ms",
            "media_time",
            "detail",
        }:
            raise ValueError("Invalid event contract")
        for field in ("t_ms", "media_time"):
            number = event[field]
            maximum = 120_000 if field == "t_ms" else 30
            if (
                type(number) not in (int, float)
                or not math.isfinite(number)
                or not 0 <= number <= maximum
            ):
                raise ValueError(f"Invalid {field}")
        if event["t_ms"] < previous:
            raise ValueError("Events must use monotonic relative time")
        previous = event["t_ms"]
        if not isinstance(event["type"], str) or len(event["type"]) > 50:
            raise ValueError("Invalid event type")
        if not isinstance(event["detail"], str) or len(event["detail"]) > 1000:
            raise ValueError("Invalid event detail")
    previous_sample_time = -1
    previous_frames = -1
    for sample in samples:
        required = {
            "t_ms",
            "media_time",
            "buffer_seconds",
            "decoded_frames",
            "dropped_frames",
            "level",
        }
        if not isinstance(sample, dict) or set(sample) != required:
            raise ValueError("Invalid sample contract")
        if any(
            type(number) not in (int, float) or not math.isfinite(number)
            for number in sample.values()
        ):
            raise ValueError("Samples must contain finite numbers")
        if any(sample[key] < 0 for key in required - {"level"}) or sample["level"] < -1:
            raise ValueError("Negative sample measurement")
        if sample["t_ms"] < previous_sample_time or sample["t_ms"] > 120_000:
            raise ValueError("Samples must use monotonic relative time within 120 seconds")
        if sample["media_time"] > 30 or sample["buffer_seconds"] > 30:
            raise ValueError("Media clock or buffer exceeds excerpt bounds")
        if any(
            type(sample[key]) is not int for key in ("decoded_frames", "dropped_frames", "level")
        ):
            raise ValueError("Frame counts and level must be integers")
        if (
            not previous_frames <= sample["decoded_frames"] <= 5000
            or sample["dropped_frames"] > sample["decoded_frames"]
        ):
            raise ValueError("Invalid frame counter progression")
        if sample["level"] > 2:
            raise ValueError("Unknown rendition index")
        previous_sample_time = sample["t_ms"]
        previous_frames = sample["decoded_frames"]
    environment = value["environment"]
    if not isinstance(environment, dict) or set(environment) != {
        "user_agent",
        "hls_version",
        "playback_rate",
    }:
        raise ValueError("Invalid environment contract")
    if any(
        not isinstance(environment[key], str) or len(environment[key]) > 500
        for key in ("user_agent", "hls_version")
    ):
        raise ValueError("Invalid environment string")
    if environment["playback_rate"] != 1:
        raise ValueError("Qualification runs must use normal playback speed")
    return value


def qualify(plan, observations, requests):
    events = observations["events"]
    samples = observations["samples"]
    first_play = next((event for event in events if event["type"] == "playing"), None)
    ended = any(event["type"] == "ended" for event in events)
    fatal = [event for event in events if event["type"] == "fatal"]
    stalls = []
    pending = None
    for event in events:
        if first_play is not None and event["t_ms"] > first_play["t_ms"]:
            if event["type"] == "waiting" and pending is None:
                pending = event
            elif event["type"] == "playing" and pending is not None:
                stalls.append(
                    {
                        "start_ms": pending["t_ms"],
                        "end_ms": event["t_ms"],
                        "duration_ms": round(event["t_ms"] - pending["t_ms"], 2),
                        "media_time": pending["media_time"],
                    }
                )
                pending = None
    injected = [request for request in requests if request["fault"]]
    fragments = []
    for event in events:
        if event["type"] == "segment_loaded":
            try:
                fragment = json.loads(event["detail"])
                if type(fragment.get("segment")) is int and fragment.get("bytes", 0) > 0:
                    fragments.append(dict(fragment, player_t_ms=event["t_ms"]))
            except (ValueError, TypeError, AttributeError):
                continue
    network_recovery = []
    for failed in injected:
        client_loaded = next(
            (fragment for fragment in fragments if fragment["segment"] == failed["segment"]),
            None,
        )
        if not client_loaded:
            continue
        rendition = {0: "240p", 1: "480p", 2: "720p"}.get(client_loaded.get("level"))
        recovered = next(
            (
                request
                for request in requests
                if request["segment"] == failed["segment"]
                and request["status"] == 200
                and request["bytes"] == client_loaded["bytes"]
                and request["uri"].startswith(f"{rendition}/")
                and request["end_ms"] >= failed["end_ms"]
                and request["request_id"] != failed["request_id"]
            ),
            None,
        )
        if recovered:
            network_recovery.append(
                {
                    "failure_request_id": failed["request_id"],
                    "success_request_id": recovered["request_id"],
                    "client_fragment": client_loaded,
                    "after_failure_ms": round(recovered["end_ms"] - failed["end_ms"], 2),
                }
            )
    decoded = max((sample["decoded_frames"] for sample in samples), default=0)
    metrics = {
        "startup_ms": first_play["t_ms"] if first_play else None,
        "ended": ended,
        "decoded_frames": decoded,
        "dropped_frames": max((sample["dropped_frames"] for sample in samples), default=0),
        "stall_intervals": stalls,
        "stall_total_ms": round(sum(item["duration_ms"] for item in stalls), 2),
        "unresolved_stall": pending is not None,
        "fatal_count": len(fatal),
        "injected_request_ids": [item["request_id"] for item in injected],
        "network_recovery": network_recovery,
        "recovery_classification": "visible stall recovered"
        if stalls
        else "request retry; no post-start stall observed"
        if network_recovery
        else "unrecovered playback"
        if not ended
        else "no retry or post-start stall observed",
    }
    gates = []

    def gate(code, label, passed, observed, expected):
        gates.append(
            {
                "code": code,
                "label": label,
                "passed": bool(passed),
                "observed": observed,
                "expected": expected,
            }
        )

    gate(
        "startup",
        "Started within three seconds",
        first_play is not None and first_play["t_ms"] <= 3000,
        metrics["startup_ms"],
        "≤3000ms from player attachment; includes manifest loading",
    )
    gate("completion", "Reached the end", ended, ended, True)
    gate(
        "decode",
        "Showed the pictures, at least 500 of 576",
        decoded >= 500,
        decoded,
        "≥500 decoded frames for the 576-frame clip",
    )
    gate("fatal", "The player never gave up", not fatal, len(fatal), 0)
    gate(
        "stall_budget",
        "Stopped for no more than eight seconds"
        if plan["scenario"] == "delay"
        else "Stopped for no more than half a second",
        not metrics["unresolved_stall"]
        and metrics["stall_total_ms"] <= (8000 if plan["scenario"] == "delay" else 500),
        metrics["stall_total_ms"],
        "≤8000ms for delayed segment; ≤500ms otherwise; no unresolved waiting",
    )
    if plan["scenario"] == "baseline":
        gate(
            "clean_origin",
            "Every piece arrived first time",
            bool(requests) and all(request["status"] == 200 for request in requests),
            [request["status"] for request in requests],
            "All 200",
        )
    else:
        gate(
            "fault_exercised",
            "The thing meant to go wrong did",
            bool(injected),
            len(injected),
            "At least one actual fault response",
        )
    if plan["scenario"] == "transient404":
        gate(
            "retry_recovered",
            "Got the missing piece in the end",
            bool(network_recovery),
            network_recovery,
            "Successful fetch of same segment index after the injected 404; rendition may change",
        )
    if plan["scenario"] == "delay":
        actual_delays = [item["duration_ms"] for item in injected]
        gate(
            "delay_measured",
            "The piece really was that late",
            any(value >= plan["delay_ms"] - 5 for value in actual_delays),
            actual_delays,
            f"≥{plan['delay_ms'] - 5}ms measured origin service duration",
        )
        gate(
            "stall_recovered",
            "Stopped, then carried on",
            bool(stalls) and not metrics["unresolved_stall"],
            stalls,
            "At least one waiting→playing interval after first playback",
        )
    return {
        "verdict": "pass" if all(item["passed"] for item in gates) else "fail",
        "metrics": metrics,
        "gates": gates,
    }
