import http.client
import json
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from playbacklab.server import LabServer
from test_qualification import observations


class OriginTests(unittest.TestCase):
    def setUp(self):
        self.runtime = tempfile.TemporaryDirectory()
        self.server = LabServer(("127.0.0.1", 0), runtime=self.runtime.name)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.runtime.cleanup()

    def call(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        options = {"Content-Type": "application/json"}
        options.update(headers or {})
        connection.request(
            method,
            path,
            body=json.dumps(body).encode() if body is not None else None,
            headers=options,
        )
        response = connection.getresponse()
        content = response.read()
        status = response.status
        connection.close()
        return status, content

    def session(self, scenario="baseline", **extra):
        status, content = self.call("POST", "/api/sessions", {"scenario": scenario, **extra})
        self.assertEqual(status, 201, content)
        return json.loads(content)["id"]

    def test_transient_fault_is_one_shot_and_isolated(self):
        faulty, clean = self.session("transient404"), self.session()
        path = "/480p/segment_002.ts"
        self.assertEqual(self.call("GET", f"/hls/{faulty}{path}")[0], 404)
        self.assertEqual(self.call("GET", f"/hls/{faulty}{path}")[0], 200)
        self.assertEqual(self.call("GET", f"/hls/{clean}{path}")[0], 200)
        _, content = self.call("GET", f"/api/sessions/{faulty}")
        requests = json.loads(content)["requests"]
        self.assertEqual([item["attempt"] for item in requests], [1, 2])
        self.assertEqual([item["status"] for item in requests], [404, 200])

    def test_persistent_fault_covers_every_rendition(self):
        session = self.session("persistent404")
        for rendition in ("240p", "480p", "720p"):
            self.assertEqual(self.call("GET", f"/hls/{session}/{rendition}/segment_002.ts")[0], 404)

    def test_path_traversal_and_encoded_paths_rejected(self):
        session = self.session()
        for suffix in (
            "../source.json",
            "%2e%2e/source.json",
            "..%2fsource.json",
            "%252e%252e/source.json",
        ):
            with self.subTest(suffix=suffix):
                self.assertEqual(self.call("GET", f"/hls/{session}/{suffix}")[0], 400)

    def test_invalid_fault_configuration_rejected(self):
        self.assertEqual(
            self.call("POST", "/api/sessions", {"scenario": "delay", "delay_ms": 6001})[0],
            400,
        )

    def test_unknown_session_and_route(self):
        self.assertEqual(self.call("GET", "/api/sessions/0000000000000000")[0], 404)
        self.assertEqual(self.call("GET", "/hls/0000000000000000/master.m3u8")[0], 404)
        self.assertEqual(self.call("GET", "/private")[0], 404)

    def test_cross_origin_and_host_rejected(self):
        self.assertEqual(
            self.call(
                "POST",
                "/api/sessions",
                {"scenario": "baseline"},
                {"Origin": "https://evil.invalid"},
            )[0],
            403,
        )
        self.assertEqual(self.call("GET", "/", headers={"Host": "evil.invalid"})[0], 403)

    def test_completed_evidence_is_immutable_and_persisted(self):
        session = self.session()
        self.call("GET", f"/hls/{session}/master.m3u8")
        self.assertEqual(
            self.call("POST", f"/api/sessions/{session}/finish", observations())[0], 200
        )
        first = self.call("GET", f"/api/sessions/{session}")
        self.assertEqual(
            self.call("POST", f"/api/sessions/{session}/finish", observations())[0], 409
        )
        self.assertEqual(self.call("GET", f"/hls/{session}/master.m3u8")[0], 409)
        self.server.sessions.clear()
        second = self.call("GET", f"/api/sessions/{session}")
        self.assertEqual(second[0], first[0])
        self.assertEqual(json.loads(second[1]), json.loads(first[1]))

    def test_inflight_fault_blocks_finish_until_response_recorded(self):
        session = self.session("delay", delay_ms=500)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.call, "GET", f"/hls/{session}/480p/segment_002.ts")
            deadline = time.monotonic() + 2
            while not self.server.sessions[session]["requests"] and time.monotonic() < deadline:
                time.sleep(0.005)
            self.assertEqual(
                self.call("POST", f"/api/sessions/{session}/finish", observations())[0],
                409,
            )
            self.assertEqual(pending.result()[0], 200)
        self.assertEqual(
            self.call("POST", f"/api/sessions/{session}/finish", observations())[0], 200
        )


if __name__ == "__main__":
    unittest.main()
