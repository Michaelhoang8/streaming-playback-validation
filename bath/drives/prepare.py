"""Get the drives out of the 5G logs: python bath/drives/prepare.py path/to/5G-production-dataset

Keeps one number for each second, the download speed in kilobits, and leaves out the places. Seconds the phone
didn't log are filled with the last one before.
"""

import csv
import json
import sys
from datetime import datetime
from pathlib import Path


def main():
    out = []
    for file in sorted((Path(sys.argv[1]) / "Download/Driving").glob("*.csv")):
        seconds = {}
        for row in csv.DictReader(file.open(encoding="utf-8")):
            when = datetime.strptime(row["Timestamp"], "%Y.%m.%d_%H.%M.%S")
            seconds.setdefault(when, []).append(int(row["DL_bitrate"]))
        first, speeds, last = min(seconds), [], 0
        for k in range(int((max(seconds) - first).total_seconds()) + 1):
            here = seconds.get(datetime.fromtimestamp(first.timestamp() + k))
            last = round(sum(here) / len(here)) if here else last
            speeds.append(last)
        out.append(
            {"day": first.strftime("%Y-%m-%d"), "start": first.strftime("%H:%M"), "speeds": speeds}
        )
    (Path(__file__).parent / "speeds.json").write_text(
        json.dumps(out, separators=(",", ":")) + "\n", newline="\n"
    )
    print(len(out), "drives,", sum(len(d["speeds"]) for d in out), "seconds")


if __name__ == "__main__":
    main()
