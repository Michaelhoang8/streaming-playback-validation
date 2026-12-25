"""Watch a film on a moving phone, without the phone: python -m bath.tub

The internet fills a tub, watching drains it, and when the tub runs dry the film stops. Before each two-second
piece of film the player picks a picture size. This plays the same film over the same 16 real drives with four
ways of picking, and counts the stops. One person on 5G hardly ever sees one, so it also shares each drive's
internet out among a carful, a vanful and more.
"""

import json
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "bath"
SIZES = ("240p", "480p", "720p")
PIECE = 2.0  # seconds of film
FULL = 30.0  # the tub holds this many seconds
ASK = 0.1  # seconds to ask for a piece before any of it arrives
NICE = (0.0, 1.0, 2.0)  # what each picture size is worth
STOP = 10.0  # what a second of stopping costs, against that
WATER = 1.5  # what a second left in the tub at the end of a plan is worth, up to 20 of them
WARY = 3.0  # how far off it lets itself believe its guesses could be
PEOPLE = (1, 2, 4, 6, 8, 10)


def pieces():
    """The real sizes, in bytes, of the film in media/hls."""
    return [
        [(ROOT / f"media/hls/{size}/segment_{i:03d}.ts").stat().st_size for i in range(12)]
        for size in SIZES
    ]


def fetch(speeds, start, size):
    """When a download that starts now would finish. Speeds are in kilobits a second, one for each second."""
    left, now = size * 8 / 1000, start + ASK
    while True:
        second = int(now)
        rate = speeds[second % len(speeds)]
        room = second + 1 - now
        if rate * room >= left:
            return now + left / rate
        left -= rate * room
        now = second + 1.0


def usual(rates):
    """The harmonic mean, which one lucky moment can't fool."""
    return len(rates) / sum(1 / r for r in rates)


def always_best(tub, seen, last, ahead):
    return 2


def by_speed(tub, seen, last, ahead):
    """Look at the last five downloads and pick the biggest that would keep up."""
    if not seen:
        return 0
    speed = usual(seen[-5:])
    fits = [q for q in range(3) if ahead[0][q] * 8 / 1000 / PIECE <= speed]
    return fits[-1] if fits else 0


def by_tub(tub, seen, last, ahead):
    """Never mind the speed. Look at the water: small when it's low, big when it's high."""
    return 0 if tub < 8 else 1 if tub < 16 else 2


def think_ahead(tub, seen, last, ahead):
    """Try every plan for the next five pieces, in case the speed is as bad as it's lately been wrong by."""
    if not seen:
        return 0
    guesses = [
        (usual(seen[max(0, i - 5) : i]), seen[i]) for i in range(max(1, len(seen) - 5), len(seen))
    ]
    wrong = min(WARY, max([0.0] + [(guess - real) / real for guess, real in guesses]))
    speed = usual(seen[-5:]) / (1 + wrong)
    best, choice = None, 0
    for plan in product(range(3), repeat=len(ahead)):
        water, score, before = tub, 0.0, last
        for sizes, q in zip(ahead, plan):
            took = ASK + sizes[q] * 8 / 1000 / speed
            score += NICE[q] - abs(NICE[q] - NICE[before]) - STOP * max(0.0, took - water)
            water = min(FULL, max(0.0, water - took) + PIECE)
            before = q
        score += WATER * min(water, 20.0)
        if best is None or score > best + 1e-9:
            best, choice = score, plan[0]
    return choice


WAYS = {
    "best": always_best,
    "speed": by_speed,
    "tub": by_tub,
    "ahead": think_ahead,
}


def watch(speeds, film, way, minutes=None):
    """Play until the drive is over. Returns one line for each piece: size, asked at, arrived at, tub, stopped."""
    end = len(speeds) if minutes is None else minutes * 60
    now, tub, last, seen, log = 0.0, 0.0, 0, [], []
    while True:
        i = len(log)
        ahead = [[film[q][(i + k) % 12] for q in range(3)] for k in range(5)]
        q = WAYS[way](tub, seen, last, ahead)
        there = fetch(speeds, now, ahead[0][q])
        if there >= end:
            return log
        took = there - now
        seen.append(ahead[0][q] * 8 / 1000 / took)
        # Nothing counts as a stop until the film has started.
        stopped = max(0.0, took - tub) if i else 0.0
        tub = max(0.0, tub - took) + PIECE
        log.append([q, now, there, tub, stopped])
        now, last = there, q
        if tub > FULL:  # full to the brim, so wait
            now += tub - FULL
            tub = FULL


def score(log):
    return {
        "pieces": [sum(row[0] == q for row in log) for q in range(3)],
        "stops": sum(row[4] > 0.05 for row in log),
        "stopped": round(sum(row[4] for row in log), 3),
        "changes": sum(a[0] != b[0] for a, b in zip(log, log[1:])),
    }


def drives():
    return json.loads((HERE / "drives/speeds.json").read_text())


def share(speeds, people):
    """Everyone in the car is watching something, so each gets an even part."""
    return [speed / people for speed in speeds]


def add_up(rows, hours):
    pieces_ = [sum(row["pieces"][q] for row in rows) for q in range(3)]
    return {
        "stops_an_hour": round(sum(row["stops"] for row in rows) / hours, 1),
        "minutes_stopped_an_hour": round(sum(row["stopped"] for row in rows) / 60 / hours, 2),
        "size_percent": [round(100 * n / sum(pieces_)) for n in pieces_],
        "changes_a_minute": round(sum(row["changes"] for row in rows) / 60 / hours, 2),
    }


def main():
    film, all_drives = pieces(), drives()
    # The three numbers in think_ahead were picked by trying a few on every other drive, starting with the first.
    # "unseen" is the drives it wasn't picked on, so it's the fair one to quote.
    groups = {"all": range(len(all_drives)), "unseen": range(1, len(all_drives), 2)}
    out = {"film": film, "people": {}}
    for people in PEOPLE:
        rows = [
            {way: score(watch(share(drive["speeds"], people), film, way)) for way in WAYS}
            for drive in all_drives
        ]
        totals = {}
        for name, which in groups.items():
            hours = sum(len(all_drives[i]["speeds"]) for i in which) / 3600
            totals[name] = {way: add_up([rows[i][way] for i in which], hours) for way in WAYS}
        out["people"][people] = {"drives": rows, **totals}
        for way in WAYS:
            print(people, way, totals["all"][way], "unseen", totals["unseen"][way]["stops_an_hour"])
    (HERE / "results.json").write_text(
        json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
