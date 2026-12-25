"""Loopback-only test origin with isolated fault plans and persisted experiment evidence."""

import argparse
import json
import mimetypes
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .media import local_path, sha256
from .qualification import qualify, validate_observations, validate_plan

ROOT = Path(__file__).resolve().parents[1]
MAX_BODY = 1_000_000


class LabServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, runtime=None):
        super().__init__(address, Handler)
        self.runtime = Path(runtime or ROOT / "runtime" / "runs")
        self.runtime.mkdir(parents=True, exist_ok=True)
        self.sessions = {}
        self.lock = threading.RLock()

    def persist(self, session):
        record = {key: value for key, value in session.items() if key != "clock"}
        target = self.runtime / f"{session['id']}.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        temporary.replace(target)


APP_RULES = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; media-src 'self' blob:; "
    "worker-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'"
)
# The bathtub page is one closed file: everything it needs is inside it, and it can't fetch anything.
PAGE_RULES = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; "
    "font-src data:; frame-ancestors 'none'"
)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle(self):
        # Browser contexts may close pooled sockets while the handler awaits another request.
        try:
            super().handle()
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            pass

    def log_message(self, *_args):
        pass

    def send_bytes(self, status, content, content_type="application/json", rules=APP_RULES):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", rules)
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def json(self, status, value):
        self.send_bytes(status, json.dumps(value, allow_nan=False).encode("utf-8"))

    def safe_request(self):
        expected = {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }
        if self.headers.get("Host") not in expected:
            self.close_connection = True
            self.json(403, {"error": "Loopback Host required"})
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in {f"http://{host}" for host in expected}:
            self.close_connection = True
            self.json(403, {"error": "Same-origin requests only"})
            return False
        return True

    def do_POST(self):
        if not self.safe_request():
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if (
                not 1 <= length <= MAX_BODY
                or self.headers.get("Content-Type") != "application/json"
            ):
                self.close_connection = True
                raise ValueError("Expected application/json body of at most 1MB")
            body = json.loads(self.rfile.read(length))
            if self.path == "/api/sessions":
                plan = validate_plan(body)
                with self.server.lock:
                    active = sum(
                        session["state"] == "running" for session in self.server.sessions.values()
                    )
                    if active >= 16 or len(self.server.sessions) >= 256:
                        self.json(
                            429,
                            {"error": "Session capacity reached; restart the local server"},
                        )
                        return
                    session_id = uuid.uuid4().hex[:16]
                    session = {
                        "id": session_id,
                        "fingerprints": {
                            "package_derivation_sha256": sha256(ROOT / "media" / "derivation.json"),
                            "origin_sha256": sha256(Path(__file__)),
                            "qualification_sha256": sha256(
                                ROOT / "playbacklab" / "qualification.py"
                            ),
                            "player_sha256": sha256(ROOT / "web" / "app.js"),
                            "hls_js_sha256": sha256(ROOT / "web" / "vendor" / "hls.min.js"),
                        },
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "plan": plan,
                        "clock": time.monotonic(),
                        "state": "running",
                        "requests": [],
                        "attempts": {},
                        "fault_count": 0,
                        "report": None,
                    }
                    self.server.sessions[session_id] = session
                    self.server.persist(session)
                self.json(
                    201,
                    {
                        "id": session_id,
                        "plan": plan,
                        "manifest": f"/hls/{session_id}/master.m3u8",
                    },
                )
                return
            match = re.fullmatch(r"/api/sessions/([a-f0-9]{16})/finish", self.path)
            if not match:
                self.json(404, {"error": "Unknown endpoint"})
                return
            observations = validate_observations(body)
            with self.server.lock:
                session = self.server.sessions.get(match[1])
                if session is None:
                    self.json(404, {"error": "Unknown session"})
                    return
                if session["state"] != "running":
                    self.json(409, {"error": "Finished evidence is immutable"})
                    return
                if any(request["status"] is None for request in session["requests"]):
                    self.json(
                        409,
                        {"error": "Wait for pending origin requests before finishing"},
                    )
                    return
                session["state"] = "finished"
                session["report"] = dict(
                    qualify(session["plan"], observations, session["requests"]),
                    observations=observations,
                )
                self.server.persist(session)
                self.json(200, session["report"])
        except (ValueError, TypeError) as error:
            self.json(400, {"error": str(error)})

    def do_GET(self):
        if not self.safe_request():
            return
        path = urlsplit(self.path).path
        if unquote(path) != path or "\\" in path or ".." in path.split("/"):
            self.json(400, {"error": "Encoded or traversing paths are forbidden"})
            return
        if path == "/api/package":
            return self.file(ROOT / "evidence" / "package-validation.json")
        if path == "/api/examples":
            directory = ROOT / "evidence" / "runs"
            examples = []
            for file in sorted(directory.glob("*.json")):
                record = json.loads(file.read_text(encoding="utf-8"))
                examples.append(dict(record, name=file.stem))
            return self.json(200, examples)
        match = re.fullmatch(r"/api/sessions/([a-f0-9]{16})", path)
        if match:
            with self.server.lock:
                session = self.server.sessions.get(match[1])
                if session:
                    return self.json(
                        200,
                        {key: value for key, value in session.items() if key != "clock"},
                    )
            # Persisted evidence remains readable after a local server restart.
            saved = self.server.runtime / f"{match[1]}.json"
            if saved.is_file():
                return self.file(saved)
            return self.json(404, {"error": "Unknown session"})
        match = re.fullmatch(r"/hls/([a-f0-9]{16})/(.+)", path)
        if match:
            return self.media(match[1], match[2])
        static = {
            "/": ROOT / "web" / "index.html",
            "/app.js": ROOT / "web" / "app.js",
            "/style.css": ROOT / "web" / "style.css",
            "/vendor/hls.min.js": ROOT / "web" / "vendor" / "hls.min.js",
            "/fonts/Chewy.woff2": ROOT / "web" / "fonts" / "Chewy.woff2",
            "/fonts/DMSans.woff2": ROOT / "web" / "fonts" / "DMSans.woff2",
            "/poster.jpg": ROOT / "media" / "poster.jpg",
        }
        if path == "/tub":
            return self.send_bytes(
                200, (ROOT / "bath" / "index.html").read_bytes(), "text/html", PAGE_RULES
            )
        if path in static:
            return self.file(static[path])
        self.json(404, {"error": "Unknown path"})

    def file(self, path):
        if not path.is_file():
            return self.json(404, {"error": "File not found"})
        types = {
            ".m3u8": "application/vnd.apple.mpegurl",
            ".ts": "video/mp2t",
            ".js": "text/javascript",
            ".woff2": "font/woff2",
        }
        content_type = (
            types.get(path.suffix)
            or mimetypes.guess_type(path.name)[0]
            or "application/octet-stream"
        )
        self.send_bytes(200, path.read_bytes(), content_type)

    def media(self, session_id, uri):
        try:
            target = local_path(ROOT / "media" / "hls", uri)
        except ValueError as error:
            return self.json(400, {"error": str(error)})
        if not target.is_file() or target.suffix not in {".ts", ".m3u8"}:
            return self.json(404, {"error": "Unknown media"})
        segment_match = re.fullmatch(r"(?:240p|480p|720p)/segment_(\d{3})\.ts", uri)
        segment = int(segment_match[1]) if segment_match else None
        with self.server.lock:
            session = self.server.sessions.get(session_id)
            if session is None:
                return self.json(404, {"error": "Unknown session"})
            if session["state"] != "running":
                return self.json(409, {"error": "Session already finished"})
            if len(session["requests"]) >= 512:
                return self.json(429, {"error": "Request budget exceeded"})
            plan = session["plan"]
            fault = ""
            if segment == plan["segment"]:
                if plan["scenario"] == "persistent404" or (
                    plan["scenario"] in {"transient404", "delay"} and session["fault_count"] == 0
                ):
                    fault = plan["scenario"]
                    session["fault_count"] += 1
            session["attempts"][uri] = session["attempts"].get(uri, 0) + 1
            request = {
                "request_id": len(session["requests"]) + 1,
                "uri": uri,
                "segment": segment,
                "attempt": session["attempts"][uri],
                "start_ms": round((time.monotonic() - session["clock"]) * 1000, 2),
                "end_ms": None,
                "duration_ms": None,
                "status": None,
                "bytes": 0,
                "fault": fault,
            }
            session["requests"].append(request)
        started = time.monotonic()
        if fault == "delay":
            time.sleep(plan["delay_ms"] / 1000)
        status = 404 if fault in {"transient404", "persistent404"} else 200
        content = b"Injected segment failure\n" if status == 404 else target.read_bytes()
        with self.server.lock:
            request.update(
                status=status,
                end_ms=round((time.monotonic() - session["clock"]) * 1000, 2),
                duration_ms=round((time.monotonic() - started) * 1000, 2),
                bytes=len(content),
            )
            self.server.persist(session)
        self.send_bytes(
            status,
            content,
            "video/mp2t" if target.suffix == ".ts" else "application/vnd.apple.mpegurl",
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8794)
    args = parser.parse_args()
    server = LabServer(("127.0.0.1", args.port))
    print(f"Playback QA: http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
