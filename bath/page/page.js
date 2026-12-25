const $ = (id) => document.getElementById(id);
const NAMES = { best: 'Always sharp', speed: 'Watch the tap', tub: 'Watch the water', ahead: 'Think five ahead' };
const COLOURS = ['#a78be0', '#5fd0e2', '#0b8fb0'];
const RED = '#f0325c', INK = '#3a1d63';
const FAST = 6; // how much quicker than life it plays
const BOTTOM = 282, TOP = 116; // the water, inside the tub
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const narrow = matchMedia('(max-width: 760px)');
const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

let drive = 1, people = 6, way = 'best', time = 0, playing = false, logs = {}, speeds = [], shownWater = 0, splash = 0;

// ---- the bathroom ----
const drops = Array.from({ length: 5 }, (_, i) => `<circle class="bub" cx="${150 + i * 88}" r="${7 + ((i * 5) % 9)}" fill="#fff" opacity=".85"/>`).join('');
$('scene').innerHTML = `
<defs>
  <clipPath id="inside"><path d="M46 26C46 190 78 262 158 284H482C562 262 594 190 594 26Z"/></clipPath>
  <clipPath id="glass"><rect x="26" y="24" width="352" height="200" rx="26"/></clipPath>
</defs>
<path id="pipe" fill="none" stroke-linejoin="round" stroke="${INK}" stroke-width="24"/>
<path id="flow" fill="none" stroke-linejoin="round" stroke="#5fd0e2" stroke-width="12"/>
<g id="tv">
  <path d="M120 262l-34 58M286 262l34 58" stroke="${INK}" stroke-width="13" stroke-linecap="round"/>
  <path d="M150 4L104-62M250 4l52-58" stroke="${INK}" stroke-width="7" stroke-linecap="round"/>
  <circle cx="104" cy="-62" r="9" fill="#ffd21c"/><circle cx="302" cy="-54" r="9" fill="#ffd21c"/>
  <rect x="0" y="0" width="404" height="270" rx="44" fill="#ffd21c" stroke="${INK}" stroke-width="7"/>
  <image id="film" x="24" y="22" width="356" height="204" clip-path="url(#glass)" preserveAspectRatio="xMidYMid slice"/>
  <g id="stuck" clip-path="url(#glass)"><rect x="24" y="22" width="356" height="204" fill="${INK}" opacity=".62"/>
    <circle id="ring" cx="202" cy="106" r="30" fill="none" stroke="#fff" stroke-width="9" stroke-dasharray="132 60" stroke-linecap="round"/>
    <text id="stucktext" x="202" y="184" text-anchor="middle" style="font:400 34px Chewy;fill:#fff"></text></g>
  <rect x="26" y="24" width="352" height="200" rx="26" fill="none" stroke="${INK}" stroke-width="7"/>
  <text id="size" x="34" y="254" font-size="22"></text><circle cx="368" cy="247" r="10" fill="${INK}"/><circle cx="338" cy="247" r="10" fill="${INK}"/>
</g>
<g id="bath">
  <path d="M-60-104H52Q84-104 84-72V-58H46V-68Q46-72 40-72H-60Z" fill="#ffd21c" stroke="${INK}" stroke-width="7" stroke-linejoin="round"/>
  <path d="M-8-104V-132M-34-132H18" stroke="${INK}" stroke-width="13" stroke-linecap="round"/>
  <rect x="42" y="-62" width="46" height="13" rx="5" fill="${INK}"/>
  <text id="tap" x="102" y="-86" style="font:400 40px Chewy"></text><text x="103" y="-62" font-size="18">megabits</text><text x="103" y="-41" font-size="18">a second</text>
  <path d="M112 300q-34 6-34 40q0 18 22 18q20 0 30-52M528 300q34 6 34 40q0 18-22 18q-20 0-30-52" fill="#ffd21c" stroke="${INK}" stroke-width="7" stroke-linejoin="round"/>
  <path d="M20 14C20 214 62 290 150 312H490C578 290 620 214 620 14Z" fill="#ff8fbd" stroke="${INK}" stroke-width="7"/>
  <path d="M46 14C46 190 78 262 158 284H482C562 262 594 190 594 14Z" fill="#fff6fb"/>
  <g clip-path="url(#inside)">
    <path id="back" fill="#8fe0ec"/><g id="bubbles">${drops}</g>
    <g id="duck"><g id="quack">
      <path d="M-62-12Q-60 34-4 36Q60 36 66-16Q70-34 52-38Q46-14 18-16Q-2-18-8-28Z" fill="#ffd21c" stroke="${INK}" stroke-width="6" stroke-linejoin="round"/>
      <circle cx="-28" cy="-46" r="35" fill="#ffd21c" stroke="${INK}" stroke-width="6"/>
      <path d="M-7-16Q-26-4-50-19L-30-34Z" fill="#ffd21c"/>
      <path d="M-58-48Q-86-52-88-40Q-84-28-58-32Z" fill="#ff8a1f" stroke="${INK}" stroke-width="5" stroke-linejoin="round"/>
      <path d="M8 2Q30 20 46-2" fill="none" stroke="${INK}" stroke-width="5" stroke-linecap="round"/>
      <circle id="eye" cx="-38" cy="-54" r="6" fill="${INK}"/></g></g>
    <path id="front" fill="#5fd0e2" opacity=".72"/>
    <rect id="stream" y="-52" fill="#5fd0e2"/>
  </g>
  <rect id="stream2" y="-50" height="66" fill="#5fd0e2"/>
  <g id="marks"></g>
  <rect x="-4" y="-2" width="648" height="30" rx="15" fill="#ffc4dc" stroke="${INK}" stroke-width="7"/>
  <text id="left" x="402" y="264" text-anchor="middle" style="font:400 36px Chewy"></text>
</g>
<g id="bubble"><path d="M20 0H360Q380 0 380 20V76Q380 96 360 96H120L84 128L88 96H20Q0 96 0 76V20Q0 0 20 0Z" fill="#fff" stroke="${INK}" stroke-width="6" stroke-linejoin="round"/>
  <foreignObject x="14" y="6" width="352" height="84"><div xmlns="http://www.w3.org/1999/xhtml" id="say"></div></foreignObject></g>`;

const high = (seconds) => BOTTOM - ((BOTTOM - TOP) * Math.min(seconds, FULL + 1)) / FULL;
$('marks').innerHTML = [10, 20, 30].map((s) => `<path d="M${s === 10 ? 546 : s === 20 ? 566 : 574} ${high(s)}h16" stroke="${INK}" stroke-width="4" stroke-linecap="round"/><text x="${s === 10 ? 538 : s === 20 ? 558 : 566}" y="${high(s) + 7}" text-anchor="end" font-size="19">${s} s</text>`).join('');

function arrange() {
  const small = narrow.matches;
  $('scene').setAttribute('viewBox', small ? '0 0 690 1010' : '0 0 1160 560');
  $('bath').setAttribute('transform', small ? 'translate(30 626)' : 'translate(66 176)');
  $('tv').setAttribute('transform', small ? 'translate(200 78) scale(1.04)' : 'translate(744 178)');
  $('bubble').setAttribute('transform', small ? 'translate(262 446) scale(1.1)' : 'translate(330 12)');
  const pipe = small ? 'M350 930V984H672V260H612' : 'M386 480V538H940V440';
  $('pipe').setAttribute('d', pipe);
  $('flow').setAttribute('d', pipe);
}

const pieceAt = (log, at) => log[Math.min(Math.floor(at / PIECE + 1e-6), log.length - 1)];
const megabits = (kilobits) => (kilobits < 9950 ? (kilobits / 1000).toFixed(1) : Math.round(kilobits / 1000));

function thought(log, now) {
  if (!now.started) return 'Here we go. Small picture first, to get some water in.';
  const next = log[Math.min(now.arrived, log.length - 1)], [q, , , , , tub, guess] = next;
  const size = ['blurry', 'fine', 'sharp'][q];
  if (now.stuck) return `Quack! The tub's dry. Waiting for a ${size} one.`;
  if (way === 'best') return tub < 6 ? 'Sharp! …Is it getting shallow in here?' : 'Sharp. Always sharp.';
  if (way === 'speed') return `The tap's been giving ${megabits(guess)} lately. That's good for ${size}.`;
  if (way === 'tub') return `${Math.round(tub)} seconds of water. That means ${size}.`;
  return `If the tap drops to ${megabits(guess)}, five more pieces still work. ${size[0].toUpperCase() + size.slice(1)} next.`;
}

function wave(y, t, size) {
  let d = `M30 ${y}`;
  for (let x = 30; x < 620; x += 74) d += `q18.5 ${-size} 37 0t37 0`;
  return `${d}V300H30Z`;
}

function paint(clock) {
  const log = logs[way], now = moment(log, time), rate = speeds[Math.min(Math.floor(time), speeds.length - 1)];
  shownWater += (now.tub - shownWater) * (reduced || !playing ? 1 : 0.16);
  const y = high(shownWater), t = reduced ? 0 : clock / 1000;
  $('back').setAttribute('d', wave(y - 5, t, 8));
  $('back').setAttribute('transform', `translate(${Math.sin(t * 1.1) * 14})`);
  $('front').setAttribute('d', wave(y + 5, t, -7));
  $('front').setAttribute('transform', `translate(${Math.sin(t * 1.4 + 1) * 14})`);
  const sunk = Math.max(0, 1 - shownWater / 3);
  const duckY = Math.min(y - 14, 248) + (sunk ? 0 : Math.sin(t * 2.1) * 4);
  $('duck').setAttribute('transform', `translate(${212 + (reduced ? 0 : Math.sin(t * 0.5) * 24 * (1 - sunk))} ${duckY})`);
  $('quack').setAttribute('transform', `rotate(${sunk * -16 + (sunk ? 0 : Math.sin(t * 1.7) * 5)})`);
  document.querySelectorAll('.bub').forEach((b, i) => b.setAttribute('cy', y - 1 + Math.sin(t * 2 + i) * 3));
  $('bubbles').style.display = shownWater > 2 ? '' : 'none';
  const wide = Math.max(1.5, Math.min(40, Math.sqrt(rate) * 0.42));
  for (const id of ['stream', 'stream2']) {
    $(id).setAttribute('x', 65 - wide / 2);
    $(id).setAttribute('width', wide);
  }
  $('stream').setAttribute('height', Math.max(0, y + 60));
  $('tap').textContent = megabits(rate);
  $('left').textContent = `${Math.round(now.tub)} second${Math.round(now.tub) === 1 ? '' : 's'} left`;
  $('left').style.fill = now.tub < 4 ? RED : INK;
  $('flow').style.opacity = now.stuck || !now.started ? 0 : 1;
  const playingPiece = pieceAt(log, now.at), q = playingPiece[0];
  const still = `data:image/webp;base64,${DATA.frames[q][Math.floor(now.at / PIECE + 1e-6) % 12]}`;
  if ($('film').getAttribute('href') !== still) $('film').setAttribute('href', still);
  $('stuck').style.display = now.stuck || !now.started ? '' : 'none';
  $('stucktext').textContent = now.started ? 'Stopped' : 'Starting';
  $('ring').setAttribute('transform', `rotate(${(t * 260) % 360} 202 106)`);
  $('size').textContent = `${['Blurry', 'Fine', 'Sharp'][q]}, ${['240p', '480p', '720p'][q]}`;
  const say = thought(log, now);
  if ($('say').textContent !== say) $('say').textContent = say;
  $('eye').setAttribute('r', now.stuck ? 9 : 6);
  document.querySelectorAll('.hand').forEach((hand) => (hand.style.left = `${(100 * time) / speeds.length}%`));
}

// ---- the drive, and what each way made of it ----
const lanes = $('lanes');
lanes.innerHTML = `<div class="lane"><b>Speed for each person</b><div style="position:relative"><canvas id="tapline"></canvas><i class="hand"></i></div><b id="need"></b></div>` +
  Object.entries(NAMES).map(([id, name]) => `<div class="lane"><button data-way="${id}">${name}</button><div style="position:relative"><canvas data-lane="${id}" role="img"></canvas><i class="hand"></i></div><b id="n-${id}"></b></div>`).join('');
document.head.append(Object.assign(document.createElement('style'), { textContent: `.hand{position:absolute;top:-5px;bottom:-5px;width:4px;margin-left:-2px;background:${INK};border-radius:4px;pointer-events:none}` }));

function fit(canvas) {
  const box = canvas.getBoundingClientRect(), sharp = devicePixelRatio || 1;
  canvas.width = Math.round(box.width * sharp);
  canvas.height = Math.round(box.height * sharp);
  const pen = canvas.getContext('2d');
  pen.scale(sharp, sharp);
  return [pen, box.width, box.height];
}

function drawLanes() {
  const [pen, w, h] = fit($('tapline')), end = speeds.length;
  const need = (DATA.film[2].reduce((a, b) => a + b, 0) * 8) / 1000 / 24, ceiling = need * 4;
  pen.fillStyle = '#5fd0e2';
  pen.beginPath();
  pen.moveTo(0, h);
  for (let x = 0; x <= w; x++) {
    const part = speeds.slice(Math.floor((x / w) * end), Math.max(1, Math.ceil(((x + 1) / w) * end)));
    const mean = part.length ? part.reduce((a, b) => a + b, 0) / part.length : 0;
    pen.lineTo(x, h - Math.min(1, mean / ceiling) * h);
  }
  pen.lineTo(w, h);
  pen.fill();
  pen.fillStyle = INK;
  for (let x = 0; x < w; x += 12) pen.fillRect(x, h - h / 4, 7, 2.5);
  $('need').textContent = `Dashes: ${megabits(need)} megabits, enough for sharp`;
  for (const id of Object.keys(NAMES)) {
    const canvas = document.querySelector(`[data-lane=${id}]`), log = logs[id], [draw, width, height] = fit(canvas), x = (t) => (t / end) * width;
    draw.fillStyle = '#e9e0fb';
    draw.fillRect(0, 0, width, height);
    // When each piece was on the screen, and every wait between.
    let shown = log[0][2];
    const waits = [];
    log.forEach((row, i) => {
      if (i && row[2] > shown + 0.05) {
        waits.push([shown, row[2]]);
        shown = row[2];
      }
      draw.fillStyle = COLOURS[row[0]];
      draw.fillRect(x(shown), 0, Math.max(1, x(shown + PIECE) - x(shown) + 0.5), height);
      shown += PIECE;
    });
    draw.fillStyle = RED;
    for (const [a, b] of waits) draw.fillRect(x(a), 0, Math.max(2.2, x(b) - x(a)), height);
    const { pieces, stops } = score(log), sharp = Math.round((100 * pieces[2]) / log.length);
    $(`n-${id}`).textContent = `${stops === 1 ? '1 stop' : `${stops} stops`}, ${sharp}% sharp`;
    canvas.setAttribute('aria-label', `${NAMES[id]}: ${stops} stops, ${sharp}% of it sharp`);
  }
}

function again(keepTime) {
  speeds = share(DATA.drives[drive].speeds, people);
  logs = Object.fromEntries(Object.keys(WAYS).map((id) => [id, watch(speeds, DATA.film, id)]));
  time = keepTime ? Math.min(time, speeds.length - 1) : 0;
  for (const box of ['people', 'people2'])
    $(box).innerHTML = PEOPLE.map((n) => `<button data-n="${n}" aria-pressed="${n === people}">${n}</button>`).join('');
  document.querySelectorAll('[data-way]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.way === way));
  drawLanes();
  drawScore();
  paint(0);
}

function drawScore() {
  const all = DATA.totals[people], most = all.best.stops_an_hour, n = (x) => Math.round(x);
  $('headline').textContent = `${n(most)} stops an hour, or ${n(all.ahead.stops_an_hour)}`;
  $('under').textContent = `Always asking for sharp against thinking five ahead, over all 16 drives, with ${people === 1 ? "one person watching" : `${people} people sharing the internet`}. A good way of choosing stops rarely, stays sharp, and doesn't keep changing its mind.`;
  $('bars').innerHTML = '<div class="bar top"><span></span><span>Stops an hour</span><span>Sharp picture</span><span>Changes a minute</span></div>' +
    Object.entries(NAMES).map(([id, name]) => {
      const r = all[id], wide = (r.stops_an_hour / most) * 86;
      return `<div class="bar"><span class="name">${name}</span><div class="track"><i style="width:${wide}%"></i><b style="left:calc(${wide}% + 12px)">${r.stops_an_hour}</b></div><span class="u" data-w=" sharp">${r.size_percent[2]}%</span><span class="u" data-w=" changes a minute">${r.changes_a_minute}</span></div>`;
    }).join('');
}

const setPlaying = (on) => {
  playing = on;
  $('play').textContent = on ? 'Pause' : 'Play';
};

let before = 0;
function frame(clock) {
  const gone = Math.min(0.1, (clock - before) / 1000);
  before = clock;
  if (playing) {
    time += gone * FAST;
    if (time >= speeds.length - 1) {
      time = speeds.length - 1;
      setPlaying(false);
    }
  }
  if (playing || !reduced) paint(clock);
  requestAnimationFrame(frame);
}

$('drive').innerHTML = DATA.drives.map((d, i) => {
  const [year, month, day] = d.day.split('-');
  return `<option value="${i}">${+day} ${months[month - 1]} ${year}, ${d.start}, ${Math.round(d.speeds.length / 60)} minutes</option>`;
}).join('');
$('drive').value = drive;
$('drive').addEventListener('change', (e) => { drive = +e.target.value; again(); });
$('play').addEventListener('click', () => {
  if (!playing && time >= speeds.length - 2) time = 0;
  setPlaying(!playing);
});
document.addEventListener('click', (e) => {
  const pick = e.target.closest('[data-n]'), chosen = e.target.closest('[data-way]');
  if (pick) {
    const box = pick.parentElement.id;
    people = +pick.dataset.n;
    again(true);
    document.querySelector(`#${box} [data-n="${people}"]`).focus();
  }
  if (chosen) {
    way = chosen.dataset.way;
    document.querySelectorAll('[data-way]').forEach((b) => b.setAttribute('aria-pressed', b === chosen));
    paint(before);
  }
});
lanes.addEventListener('pointerdown', (e) => {
  if (e.target.tagName !== 'CANVAS') return;
  const move = (at) => {
    const box = e.target.getBoundingClientRect();
    time = Math.max(0, Math.min(0.999, (at.clientX - box.left) / box.width)) * speeds.length;
    if (e.target.dataset.lane && e.target.dataset.lane !== way) document.querySelector(`[data-way=${e.target.dataset.lane}]`).click();
    paint(before);
  };
  move(e);
  e.target.setPointerCapture(e.pointerId);
  e.target.onpointermove = move;
  e.target.onpointerup = () => (e.target.onpointermove = null);
});
narrow.addEventListener('change', arrange);
let resized;
addEventListener('resize', () => { clearTimeout(resized); resized = setTimeout(drawLanes, 120); });

arrange();
again();
time = Math.max(0, (logs.best.find((row, i) => i > 20 && row[4] > 1) ?? [0, 60])[1] - 30);
paint(0);
setPlaying(!reduced);
requestAnimationFrame(frame);
