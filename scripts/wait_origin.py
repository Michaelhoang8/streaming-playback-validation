"""Bounded readiness probe used by CI; no fixed startup sleep."""

import time
from urllib.error import URLError
from urllib.request import urlopen

deadline = time.monotonic() + 10
while time.monotonic() < deadline:
    try:
        with urlopen("http://127.0.0.1:8794/api/package", timeout=1) as response:
            if response.status == 200:
                break
    except URLError:
        time.sleep(0.1)
else:
    raise SystemExit("Local playback origin did not become ready within 10 seconds")
