import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { FULL, WAYS, fetchPiece, moment, score, share, usual, watch } from './tub.js';

const read = (name) => readFileSync(new URL(name, import.meta.url), 'utf8');
const before = read('index.html');
await import('./build.mjs');
const { film, people } = JSON.parse(read('results.json'));
const drives = JSON.parse(read('drives/speeds.json'));

test('the page gets the same answers as the Python program, on every drive', () => {
  for (const [n, { drives: rows }] of Object.entries(people))
    rows.forEach((row, i) => {
      for (const way of Object.keys(WAYS)) {
        const { stopped, ...counts } = score(watch(share(drives[i].speeds, +n), film, way));
        const { stopped: expected, ...rest } = row[way];
        assert.deepEqual(counts, rest, `drive ${i}, ${n} people, ${way}`);
        assert.ok(Math.abs(stopped - expected) < 0.002);
      }
    });
});

test('a download takes as long as it should', () => {
  // 1,000 kilobits at 500 a second, then nothing much until the third second.
  assert.equal(fetchPiece([500, 500, 500], 0, 125000), 2.1);
  assert.equal(fetchPiece([1, 1, 1000000], 0, 125000) > 2, true);
  assert.equal(usual([1, 1000000]) < 2.1, true);
});

test('the tub never overflows, never goes below empty, and only shows film that has arrived', () => {
  const log = watch(share(drives[1].speeds, 6), film, 'ahead');
  let last = 0;
  for (let t = 0; t < drives[1].speeds.length; t += 0.5) {
    const { tub, at, arrived } = moment(log, t);
    assert.ok(tub >= 0 && tub <= FULL + 2);
    assert.ok(at <= arrived * 2 && at >= last - 1e-9);
    last = at;
  }
});

test('the committed page is current', () => assert.equal(read('index.html'), before));
