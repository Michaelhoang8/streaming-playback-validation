import json
import unittest

from playbacklab.qualification import qualify, validate_observations, validate_plan


def observations():
    return {
        "events": [
            {"type": "attach", "t_ms": 0, "media_time": 0, "detail": ""},
            {"type": "waiting", "t_ms": 10, "media_time": 0, "detail": ""},
            {"type": "playing", "t_ms": 120, "media_time": 0, "detail": ""},
            {
                "type": "segment_loaded",
                "t_ms": 600,
                "media_time": 0,
                "detail": json.dumps({"segment": 2, "level": 1, "bytes": 1000, "load_ms": 100}),
            },
            {"type": "ended", "t_ms": 24120, "media_time": 24, "detail": ""},
        ],
        "samples": [
            {
                "t_ms": 24120,
                "media_time": 24,
                "buffer_seconds": 0,
                "decoded_frames": 576,
                "dropped_frames": 0,
                "level": 1,
            }
        ],
        "environment": {
            "user_agent": "unit-test fixture, not a browser run",
            "hls_version": "test",
            "playback_rate": 1,
        },
    }


def request(number=1, status=200, fault="", end=300):
    return {
        "request_id": number,
        "uri": "480p/segment_002.ts",
        "segment": 2,
        "attempt": number,
        "start_ms": 100,
        "end_ms": end,
        "duration_ms": end - 100,
        "status": status,
        "bytes": 1000,
        "fault": fault,
    }


class QualificationTests(unittest.TestCase):
    def test_plan_bounds(self):
        for value in [
            {"scenario": "unknown"},
            {"scenario": "delay", "delay_ms": 6001},
            {"scenario": "delay", "delay_ms": -1},
            {"scenario": "delay", "delay_ms": True},
            {"scenario": "baseline", "delay_ms": 1},
            {"scenario": "baseline", "segment": 12},
            {"scenario": "baseline", "segment": False},
            {"scenario": "baseline", "url": "http://example.com"},
        ]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_plan(value)

    def test_valid_baseline(self):
        value = validate_observations(observations())
        report = qualify(validate_plan({"scenario": "baseline"}), value, [request()])
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["metrics"]["stall_total_ms"], 0)

    def test_initial_waiting_is_not_rebuffering(self):
        report = qualify(validate_plan({"scenario": "baseline"}), observations(), [request()])
        self.assertEqual(report["metrics"]["stall_intervals"], [])

    def test_retry_without_stall_is_not_visible_recovery(self):
        report = qualify(
            validate_plan({"scenario": "transient404"}),
            observations(),
            [request(status=404, fault="transient404"), request(number=2, end=600)],
        )
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(
            report["metrics"]["recovery_classification"],
            "request retry; no post-start stall observed",
        )
        self.assertEqual(report["metrics"]["network_recovery"][0]["after_failure_ms"], 300)

    def test_wrong_segment_does_not_prove_retry_recovery(self):
        successful = request(number=2, end=600)
        successful["segment"] = 3
        report = qualify(
            validate_plan({"scenario": "transient404"}),
            observations(),
            [request(status=404, fault="transient404"), successful],
        )
        self.assertEqual(report["verdict"], "fail")

    def test_mismatched_client_bytes_do_not_prove_recovery(self):
        successful = request(number=2, end=600)
        successful["bytes"] = 999
        report = qualify(
            validate_plan({"scenario": "transient404"}),
            observations(),
            [request(status=404, fault="transient404"), successful],
        )
        self.assertEqual(report["verdict"], "fail")

    def test_visible_stall_interval_is_measured(self):
        value = observations()
        value["events"][4:4] = [
            {"type": "waiting", "t_ms": 4120, "media_time": 4, "detail": ""},
            {"type": "playing", "t_ms": 7620, "media_time": 4, "detail": ""},
        ]
        report = qualify(
            validate_plan({"scenario": "delay"}),
            value,
            [request(fault="delay", end=5600)],
        )
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["metrics"]["stall_total_ms"], 3500)

    def test_delay_without_observed_stall_fails_scenario(self):
        report = qualify(
            validate_plan({"scenario": "delay"}),
            observations(),
            [request(fault="delay", end=5600)],
        )
        self.assertEqual(report["verdict"], "fail")

    def test_unresolved_stall_fails_even_if_finish_called(self):
        value = observations()
        value["events"][4] = {
            "type": "waiting",
            "t_ms": 4120,
            "media_time": 4,
            "detail": "",
        }
        report = qualify(
            validate_plan({"scenario": "persistent404"}),
            value,
            [request(status=404, fault="persistent404")],
        )
        self.assertFalse(report["metrics"]["ended"])
        self.assertTrue(report["metrics"]["unresolved_stall"])
        self.assertEqual(report["verdict"], "fail")

    def test_fabricated_numeric_contract_rejected(self):
        for field, number in [
            ("media_time", 1000),
            ("t_ms", float("nan")),
            ("t_ms", True),
        ]:
            value = observations()
            value["events"][0][field] = number
            with (
                self.subTest(field=field, number=number),
                self.assertRaises(ValueError),
            ):
                validate_observations(value)

    def test_decreasing_clocks_rejected(self):
        value = observations()
        value["events"][2]["t_ms"] = 1
        with self.assertRaises(ValueError):
            validate_observations(value)

    def test_sample_frame_counter_contract(self):
        for field, number in [
            ("decoded_frames", 2.5),
            ("dropped_frames", 600),
            ("level", 3),
            ("buffer_seconds", 31),
        ]:
            value = observations()
            value["samples"][0][field] = number
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_observations(value)

    def test_nonstandard_playback_rate_rejected(self):
        value = observations()
        value["environment"]["playback_rate"] = 2
        with self.assertRaises(ValueError):
            validate_observations(value)

    def test_origin_success_without_client_fragment_is_not_recovery(self):
        value = observations()
        value["events"] = [event for event in value["events"] if event["type"] != "segment_loaded"]
        report = qualify(
            validate_plan({"scenario": "transient404"}),
            value,
            [request(status=404, fault="transient404"), request(number=2, end=600)],
        )
        self.assertEqual(report["verdict"], "fail")


if __name__ == "__main__":
    unittest.main()
