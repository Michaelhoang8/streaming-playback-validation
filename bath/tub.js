// The same bathtub as tub.py. Change one, change both: the tests check they agree on every drive.
export const PIECE = 2, FULL = 30, ASK = 0.1, NICE = [0, 1, 2], STOP = 10, WATER = 1.5, WARY = 3;
export const PEOPLE = [1, 2, 4, 6, 8, 10];

const sum = (list) => list.reduce((a, b) => a + b, 0);
export const usual = (rates) => rates.length / sum(rates.map((r) => 1 / r));

export function fetchPiece(speeds, start, size) {
  let left = (size * 8) / 1000, now = start + ASK;
  for (;;) {
    const second = Math.floor(now), rate = speeds[second % speeds.length], room = second + 1 - now;
    if (rate * room >= left) return now + left / rate;
    left -= rate * room;
    now = second + 1;
  }
}

/** The slowest it lets itself expect, after how wrong its last five guesses were. */
export function careful(seen) {
  let wrong = 0;
  for (let i = Math.max(1, seen.length - 5); i < seen.length; i++)
    wrong = Math.max(wrong, (usual(seen.slice(Math.max(0, i - 5), i)) - seen[i]) / seen[i]);
  return usual(seen.slice(-5)) / (1 + Math.min(WARY, wrong));
}

export const WAYS = {
  best: () => 2,
  speed(tub, seen, last, ahead) {
    if (!seen.length) return 0;
    const speed = usual(seen.slice(-5));
    for (let q = 2; q > 0; q--) if ((ahead[0][q] * 8) / 1000 / PIECE <= speed) return q;
    return 0;
  },
  tub: (tub) => (tub < 8 ? 0 : tub < 16 ? 1 : 2),
  ahead(tub, seen, last, ahead) {
    if (!seen.length) return 0;
    const speed = careful(seen);
    let best = -Infinity, choice = 0;
    const plan = (k, water, score, before, first) => {
      if (k === ahead.length) {
        score += WATER * Math.min(water, 20);
        if (score > best + 1e-9) [best, choice] = [score, first];
        return;
      }
      for (let q = 0; q < 3; q++) {
        const took = ASK + (ahead[k][q] * 8) / 1000 / speed;
        plan(
          k + 1,
          Math.min(FULL, Math.max(0, water - took) + PIECE),
          score + NICE[q] - Math.abs(NICE[q] - NICE[before]) - STOP * Math.max(0, took - water),
          q,
          k ? first : q,
        );
      }
    };
    plan(0, tub, 0, last, 0);
    return choice;
  },
};

export const share = (speeds, people) => speeds.map((speed) => speed / people);

/** One row for each piece: size, asked at, arrived at, tub, stopped, and what the last five downloads ran at. */
export function watch(speeds, film, way) {
  const seen = [], log = [];
  let now = 0, tub = 0, last = 0;
  for (;;) {
    const i = log.length;
    const ahead = [0, 1, 2, 3, 4].map((k) => [0, 1, 2].map((q) => film[q][(i + k) % 12]));
    const q = WAYS[way](tub, seen, last, ahead);
    const there = fetchPiece(speeds, now, ahead[0][q]);
    if (there >= speeds.length) return log;
    const took = there - now, before = tub;
    const thought = !seen.length ? 0 : way === 'ahead' ? careful(seen) : usual(seen.slice(-5));
    seen.push((ahead[0][q] * 8) / 1000 / took);
    const stopped = i ? Math.max(0, took - tub) : 0;
    tub = Math.max(0, tub - took) + PIECE;
    log.push([q, now, there, tub, stopped, before, thought]);
    now = there;
    last = q;
    if (tub > FULL) {
      now += tub - FULL;
      tub = FULL;
    }
  }
}

export function score(log) {
  return {
    pieces: [0, 1, 2].map((q) => log.filter((row) => row[0] === q).length),
    stops: log.filter((row) => row[4] > 0.05).length,
    stopped: sum(log.map((row) => row[4])),
    changes: log.filter((row, i) => i && row[0] !== log[i - 1][0]).length,
  };
}

/** What you'd see at a moment: seconds left in the tub, how far into the film, and whether it's stuck. */
export function moment(log, t) {
  let low = 0, high = log.length; // pieces that have arrived by now
  while (low < high) {
    const mid = (low + high) >> 1;
    if (log[mid][2] <= t) low = mid + 1;
    else high = mid;
  }
  if (!low) return { tub: 0, at: 0, stuck: false, started: false, arrived: 0 };
  const tub = Math.max(0, log[low - 1][3] - (t - log[low - 1][2]));
  return { tub, at: low * PIECE - tub, stuck: tub === 0, started: true, arrived: low };
}
