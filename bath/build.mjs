// Pack the page into one file that opens anywhere: node bath/build.mjs
import { readFileSync, writeFileSync } from 'node:fs';

const at = (name) => new URL(name, import.meta.url);
const text = (name) => readFileSync(at(name), 'utf8').replaceAll('\r\n', '\n');
const base64 = (name) => readFileSync(at(name)).toString('base64');
const { film, people } = JSON.parse(text('results.json'));
const totals = Object.fromEntries(Object.entries(people).map(([n, { all }]) => [n, all]));
const frames = ['240', '480', '720'].map((size) =>
  Array.from({ length: 12 }, (_, i) => base64(`page/frames/${size}-${String(i).padStart(2, '0')}.webp`)),
);

let page = text('page/source.html');
for (const [key, value] of Object.entries({
  '@@SHOW@@': base64('page/Chewy.woff2'),
  '@@TEXT@@': base64('page/DMSans.woff2'),
  '@@DATA@@': JSON.stringify({ film, totals, drives: JSON.parse(text('drives/speeds.json')), frames }),
  '@@UNSEEN@@': people[6].unseen.ahead.stops_an_hour,
  '@@UNSEENTAP@@': people[6].unseen.speed.stops_an_hour,
  '@@CODE@@': (text('tub.js') + text('page/page.js')).replace(/^export /gm, ''),
}))
  page = page.replace(key, () => value);
writeFileSync(at('index.html'), page);
