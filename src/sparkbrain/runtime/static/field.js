"use strict";
{
const $ = id => document.getElementById(id);
const live = document.documentElement.dataset.kind === "live";
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const GONE = 0.1;          // below a tenth of its starting weight a connection counts as gone
const LIVE_WINDOW = 60000; // field ms shown in the graph of a live run
const PX = 8;              // resolution of the wave layer, pixels per unit
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const color = { wave: css("--wave"), grown: css("--grown"), ink: css("--ink"), soft: css("--soft"), deep: css("--deep"), direct: css("--direct"), chain: css("--chain") };

// ---- what happened: spikes, weights, inputs --------------------------------------------

const newTape = geometry => ({ geometry, spikeT: [], spikeU: [], weights: [], inputs: [], start: 0, end: 0,
  found: null, onsets: [], counts: [], cases: [] });
const bytes = text => Uint8Array.from(atob(text), c => c.charCodeAt(0));

/** Index of the first entry later than t (list sorted by key). */
function after(list, t, key = x => x) {
  let low = 0, high = list.length;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (key(list[mid]) > t) high = mid; else low = mid + 1;
  }
  return low;
}
const spikesUntil = (tape, t) => after(tape.spikeT, t);
const weightsAt = (tape, t) => tape.weights[Math.max(0, after(tape.weights, t, w => w.t) - 1)];

function addEvents(tape, events) {
  for (const [kind, t, value] of events) {
    if (kind === "s") for (const unit of value) { tape.spikeT.push(t); tape.spikeU.push(unit); }
    else if (kind === "w") tape.weights.push(weightRow(tape, t, bytes(value)));
    else if (kind === "i") tape.inputs.push({ t, ...value });
    else addReading(tape, kind, t, value);
  }
}

/** What the reader of the Assemblies saw (assemblies.py): found, came on, links so far, compared. */
function addReading(tape, kind, t, value) {
  if (kind === "g") {
    tape.found = { t, ...value, names: value.groups.map((_, i) => String.fromCharCode(65 + i)) };
    tape.onsets = []; tape.counts = [{ t, links: 0, chance: 0 }]; tape.cases = [];
    if (place) place.dirty = true;
  } else if (!tape.found || t < tape.found.t) return; // read with other Assemblies, before
  else if (kind === "a") for (const [who, from] of value) tape.onsets.push({ t, who, from });
  else if (kind === "n") tape.counts.push({ t, links: value[0], chance: value[1] });
  else if (kind === "c") tape.cases.push(value);
}

function weightRow(tape, t, w) {
  let left = 0;
  for (const b of w) if (b * tape.geometry.weight_step >= GONE) left++;
  return { t, w, left: w.length ? left / w.length : 0 };
}

function forgetOld(tape, before) {
  const n = spikesUntil(tape, before);
  if (n > 5000) { tape.spikeT.splice(0, n); tape.spikeU.splice(0, n); }
  while (tape.weights.length > 1 && tape.weights[1].t < before) tape.weights.shift();
  while (tape.inputs.length && tape.inputs[0].t < before) tape.inputs.shift();
  while (tape.onsets.length && tape.onsets[0].t < before) tape.onsets.shift();
  while (tape.counts.length > 1 && tape.counts[1].t < before) tape.counts.shift();
  tape.start = Math.max(tape.start, before);
}

/** A recorded run: spikes are pairs (ms since the last pair, unit); unit 255 = only time passes. */
function openRun(run) {
  const tape = newTape(run.geometry), s = bytes(run.spikes), w = bytes(run.weights), n = run.geometry.weights;
  let t = 0;
  for (let i = 0; i < s.length; i += 2) {
    t += s[i];
    if (s[i + 1] !== 255) { tape.spikeT.push(t); tape.spikeU.push(s[i + 1]); }
  }
  for (let i = 0; i * n < w.length; i++) tape.weights.push(weightRow(tape, i * run.weight_ms, w.subarray(i * n, i * n + n)));
  tape.inputs = run.inputs;
  for (const [kind, at, value] of run.assemblies || []) addReading(tape, kind, at, value);
  tape.end = run.duration;
  tape.title = run.title;
  tape.note = run.note;
  return tape;
}

// ---- drawing the field -----------------------------------------------------------------

const canvas = $("field"), g = canvas.getContext("2d");
const wires = document.createElement("canvas"), wave = document.createElement("canvas");
let reading = false; // are the Assemblies shown?
let place = null; // where everything is on the screen, for the current size and run

function arrange(tape) {
  const { width, height, units, edges, receptors } = tape.geometry;
  const box = $("stage").getBoundingClientRect(), ratio = Math.min(2, devicePixelRatio || 1);
  const W = Math.max(1, box.width), H = Math.max(1, box.height);
  const upright = H > W && !reading; // on a phone held upright the long side of the field runs down
  const [nx, ny] = upright ? [height, width] : [width, height];
  // room outside the first and last units; the skin stays away from the screen edge
  const cell = Math.min((W - 72) / (nx - 1 + 0.9), (H - 52) / (ny - 1 + 0.9));
  const x0 = (W - cell * (nx - 1)) / 2, y0 = (H - cell * (ny - 1)) / 2 + 6;
  const at = units.map(([x, y]) => upright ? [x0 + y * cell, y0 + x * cell] : [x0 + x * cell, y0 + y * cell]);
  const curves = edges.map(([s, t, delay]) => {
    const [ax, ay] = at[s], [bx, by] = at[t], dx = bx - ax, dy = by - ay;
    const bend = 0.13; // the two directions of a pair bow to opposite sides
    return { s, t, delay, ax, ay, bx, by, cx: (ax + bx) / 2 - dy * bend, cy: (ay + by) / 2 + dx * bend };
  });
  const out = units.map(() => []);
  edges.forEach(([s], i) => out[s].push(i));
  for (const c of [canvas, wires]) { c.width = Math.round(W * ratio); c.height = Math.round(H * ratio); }
  wave.width = (nx + 3) * PX; wave.height = (ny + 3) * PX;
  place = { tape, W, H, ratio, upright, cell, at, curves, out, nx, ny, x0, y0, drawn: null, dirty: false, areas: tape.found && areasOf(tape.found.groups, units, at),
    maxDelay: Math.max(0, ...edges.map(e => e[2])),
    sum: new Float32Array(wave.width * wave.height), image: g.createImageData(wave.width, wave.height) };
  const skin = $("skin").style, first = at[receptors[0]], last = at[receptors[receptors.length - 1]];
  const pad = Math.max(22, cell / 2);
  skin.left = `${first[0] - pad}px`; skin.top = `${first[1] - pad}px`;
  skin.width = `${last[0] - first[0] + 2 * pad}px`; skin.height = `${last[1] - first[1] + 2 * pad}px`;
}

const mix = (a, b, k) => a.map((v, i) => Math.round(v + (b[i] - v) * k));
const RUST = [178, 88, 68], CREAM = [255, 227, 176];

function drawWires(row) {
  const c = wires.getContext("2d"), { ratio, W, H, cell, curves, tape } = place, n = tape.geometry.weights;
  c.setTransform(ratio, 0, 0, ratio, 0, 0);
  c.clearRect(0, 0, W, H);
  const trace = e => { c.moveTo(e.ax, e.ay); c.quadraticCurveTo(e.cx, e.cy, e.bx, e.by); };
  c.lineWidth = 0.6; c.strokeStyle = "rgba(62,12,4,.7)"; // holding connections: they do not learn
  c.beginPath(); for (let i = n; i < curves.length; i++) trace(curves[i]); c.stroke();
  const groups = new Map(); // same strength, same pen
  for (let i = 0; i < n; i++) {
    const r = row.w[i] * tape.geometry.weight_step;
    if (r < GONE) continue;
    const k = Math.min(30, Math.round(r * 10));
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(curves[i]);
  }
  for (const k of [...groups.keys()].sort((a, b) => a - b)) {
    const r = k / 10, up = Math.max(0, Math.min(1, (r - 1) / 1.2));
    c.lineWidth = Math.max(0.5, cell * 0.034 * r ** 1.3);
    c.strokeStyle = `rgba(${mix(RUST, CREAM, up)},${Math.min(0.95, 0.25 + 0.5 * r)})`;
    c.beginPath(); groups.get(k).forEach(trace); c.stroke();
  }
}

/** The wave: every recent spike raises a soft hill around its unit; high ground turns blue. */
const TINT = Array.from({ length: 256 }, (_, i) => {
  const a = i / 255, rise = Math.max(0, Math.min(1, (a - 0.1) / 0.5)), k = rise * rise * (3 - 2 * rise);
  return [...mix([74, 116, 178], [214, 239, 255], Math.min(1, Math.max(0, (a - 0.25) / 0.65))), Math.round(245 * k)];
});
const HILL = (() => {
  const reach = Math.round(1.5 * PX), rows = [];
  for (let y = -reach; y <= reach; y++) for (let x = -reach; x <= reach; x++) {
    const d2 = (x * x + y * y) / (PX * PX);
    if (d2 <= 2.25) rows.push([x, y, Math.exp(-d2 / 0.36)]);
  }
  return rows;
})();

function drawWave(level) {
  const { sum, image, x0, y0, cell, at } = place, w = wave.width;
  sum.fill(0);
  level.forEach((v, u) => {
    if (v < 0.03) return;
    const px = Math.round(((at[u][0] - x0) / cell + 1.5) * PX), py = Math.round(((at[u][1] - y0) / cell + 1.5) * PX);
    for (const [dx, dy, k] of HILL) {
      const x = px + dx, y = py + dy;
      if (x >= 0 && x < w && y >= 0 && y < wave.height) sum[y * w + x] += v * k;
    }
  });
  for (let i = 0; i < sum.length; i++) {
    const tint = TINT[Math.min(255, Math.round(sum[i] * 255))];
    image.data[4 * i] = tint[0]; image.data[4 * i + 1] = tint[1]; image.data[4 * i + 2] = tint[2]; image.data[4 * i + 3] = tint[3];
  }
  wave.getContext("2d").putImageData(image, 0, 0);
  g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high";
  g.drawImage(wave, x0 - 1.5 * cell, y0 - 1.5 * cell, w / PX * cell, wave.height / PX * cell);
}

function drawField(tape, t, speed) {
  if (!place || place.tape !== tape || place.dirty) arrange(tape);
  const { ratio, W, H, cell, at, curves, out, maxDelay, upright } = place;
  const row = weightsAt(tape, t);
  if (row !== place.drawn) { drawWires(row); place.drawn = row; }
  // a flash must last long enough for the eye: about 0.15 s of wall time, at least 12 ms of field time
  const tau = Math.max(12, 150 * speed), level = new Float32Array(at.length);
  const to = spikesUntil(tape, t), share = 1 / (1 + 0.005 * tau);
  for (let i = to - 1; i >= 0 && tape.spikeT[i] > t - 5 * tau; i--) level[tape.spikeU[i]] += share * Math.exp((tape.spikeT[i] - t) / tau);

  g.setTransform(ratio, 0, 0, ratio, 0, 0);
  g.clearRect(0, 0, W, H);
  if (reading && tape.found) drawAreas();
  drawWave(level);
  g.globalAlpha = reading ? 0.25 : 1;
  g.drawImage(wires, 0, 0, W, H);
  g.globalAlpha = 1;

  if (speed <= 0.2 && !reading) { // slow enough to follow the firing on its way along the connections
    g.fillStyle = color.ink;
    const n = tape.geometry.weights;
    for (let i = to - 1; i >= 0 && tape.spikeT[i] > t - maxDelay; i--) for (const j of out[tape.spikeU[i]]) {
      const e = curves[j], k = (t - tape.spikeT[i]) / e.delay, r = j < n ? row.w[j] * tape.geometry.weight_step : 0;
      if (k >= 1 || r < GONE) continue;
      const a = (1 - k) * (1 - k), b = 2 * k * (1 - k), c = k * k, size = cell * 0.075 * Math.min(1.6, Math.sqrt(r));
      g.beginPath(); g.arc(a * e.ax + b * e.cx + c * e.bx, a * e.ay + b * e.cy + c * e.by, size, 0, 7); g.fill();
    }
  }
  tape.geometry.units.forEach(([, , pushes], u) => {
    const [x, y] = at[u], v = Math.min(1, level[u]), r = cell * (0.085 + 0.1 * v);
    g.fillStyle = v > 0.15 ? "#fff" : "#e09a80";
    if (pushes) { g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); }
    else { g.fillStyle = v > 0.15 ? "#fff" : "#3e0c04"; g.fillRect(x - r, y - r, 2 * r, 2 * r); }
  });
  if (reading && tape.found) drawChain(tape, t, speed);
  drawSkin(tape, t, Math.max(15, 120 * speed), upright);
}

function drawSkin(tape, t, glow, upright) {
  const { cell, at } = place, { receptors } = tape.geometry, off = cell * 0.42 + 4;
  const touched = new Set();
  for (let i = tape.inputs.length - 1; i >= 0 && tape.inputs[i].t > t - 2000; i--)
    for (const [offset, r] of tape.inputs[i].schedule) {
      const age = t - tape.inputs[i].t - offset;
      if (age >= 0 && age < glow) touched.add(r);
    }
  receptors.forEach((u, r) => {
    const [x, y] = at[u], long = cell * 0.84, on = touched.has(r), thick = on ? 7 : 3;
    g.fillStyle = on ? color.ink : color.soft;
    if (upright) g.fillRect(x - off - thick, y - long / 2, thick, long); else g.fillRect(x - long / 2, y - off - thick, long, thick);
  });
  const [x, y] = at[receptors[0]];
  g.fillStyle = color.soft; g.font = `13px ${getComputedStyle(document.body).fontFamily}`;
  if (upright) { g.textAlign = "left"; g.fillText("皮膚", Math.max(4, x - off - 7), y - cell * 0.42 - 6); }
  else { g.textAlign = "right"; g.fillText("皮膚", x - cell * 0.42 - 8, y - off + 2); }
}

// ---- the Assemblies ------------------------------------------------------------------------

/** Every Assembly as one shape: thick lines between neighbours of the same group. */
function areasOf(groups, units, at) {
  return groups.map(group => {
    const path = new Path2D();
    group.forEach((a, i) => {
      path.moveTo(...at[a]); path.lineTo(at[a][0] + 0.01, at[a][1]);
      for (const b of group.slice(i + 1))
        if (Math.max(Math.abs(units[a][0] - units[b][0]), Math.abs(units[a][1] - units[b][1])) === 1) { path.moveTo(...at[a]); path.lineTo(...at[b]); }
    });
    const mean = k => group.reduce((sum, u) => sum + at[u][k], 0) / group.length, mx = mean(0), my = mean(1);
    const [x, y] = group.map(u => at[u]).sort((p, q) => Math.hypot(p[0] - mx, p[1] - my) - Math.hypot(q[0] - mx, q[1] - my))[0];
    return { path, x, y };
  });
}

function shape(path, style, width) {
  g.lineCap = g.lineJoin = "round"; g.strokeStyle = style; g.lineWidth = width; g.stroke(path);
}
const drawAreas = () => place.areas.forEach(({ path }) => shape(path, "rgba(62,12,4,.55)", place.cell * 0.8));

const SETTLE = 20; // as in assemblies.py: until 20 ms after its last touch an input fires the field itself
const inputEnd = input => input.t + Math.ceil(Math.max(...input.schedule.map(s => s[0]))) + SETTLE;
const caseOf = (tape, input) => tape.cases.find(c => c.t === input.t);

/** Why an Assembly came on: "direct", "chain", "other", or "wait" while that is being worked out. */
function why(tape, onset) {
  const input = tape.inputs[after(tape.inputs, onset.t - 0.5, i => i.t) - 1];
  if (input && onset.t <= inputEnd(input)) {
    const one = caseOf(tape, input);
    if (!one) return "wait";
    if (one.direct.includes(onset.who)) return "direct";
  }
  return onset.from.length ? "chain" : "other";
}
const TONE = { direct: color.direct, chain: color.chain, other: color.soft, wait: color.soft };

function drawChain(tape, t, speed) {
  const { cell, areas } = place, stay = Math.max(60, 900 * speed), size = Math.max(13, Math.min(20, cell * 0.55));
  const arrows = [];
  for (let i = after(tape.onsets, t, o => o.t) - 1; i >= 0 && tape.onsets[i].t > t - stay; i--) {
    const onset = tape.onsets[i], kind = why(tape, onset), fade = 1 - (t - onset.t) / stay;
    g.globalAlpha = 0.75 * fade;
    shape(areas[onset.who].path, TONE[kind], cell * 0.8);
    if (kind === "chain") for (const [from] of onset.from) arrows.push([areas[from], areas[onset.who], fade]);
  }
  for (const [a, b, fade] of arrows) arrow(a, b, Math.min(1, 0.25 + fade), size * 0.75);
  g.globalAlpha = 1;
  g.font = `600 ${size}px ${getComputedStyle(document.body).fontFamily}`;
  g.textAlign = "center"; g.textBaseline = "middle"; g.lineJoin = "round";
  areas.forEach(({ x, y }, i) => {
    g.strokeStyle = color.deep; g.lineWidth = 5; g.strokeText(tape.found.names[i], x, y);
    g.fillStyle = color.ink; g.fillText(tape.found.names[i], x, y);
  });
  g.textBaseline = "alphabetic";
}

function arrow(a, b, alpha, gap) {
  const dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
  if (d < 2.4 * gap) return;
  const cx = (a.x + b.x) / 2 - dy * 0.18, cy = (a.y + b.y) / 2 + dx * 0.18;
  const cut = (p, k) => { const l = Math.hypot(cx - p.x, cy - p.y); return [p.x + (cx - p.x) * k / l, p.y + (cy - p.y) * k / l]; };
  const [sx, sy] = cut(a, gap), [ex, ey] = cut(b, gap), [hx, hy] = cut(b, gap + 9), turn = Math.atan2(ey - hy, ex - hx);
  g.globalAlpha = alpha; g.lineCap = "round";
  for (const [style, wide] of [[color.deep, 6], [color.chain, 2.5]]) {
    g.strokeStyle = g.fillStyle = style; g.lineWidth = wide;
    g.beginPath(); g.moveTo(sx, sy); g.quadraticCurveTo(cx, cy, hx, hy); g.stroke();
    g.beginPath(); g.moveTo(ex, ey);
    for (const side of [2.65, -2.65]) g.lineTo(ex + 12 * Math.cos(turn + side), ey + 12 * Math.sin(turn + side));
    g.closePath(); g.fill(); if (wide > 3) { g.lineWidth = 3; g.stroke(); }
  }
}

/** The score: time to the right, one lane for each Assembly, now at the right edge. */
function drawScore(tape, t, speed) {
  const sheet = $("notes"), c = sheet.getContext("2d"), ratio = Math.min(2, devicePixelRatio || 1);
  const W = sheet.clientWidth, H = sheet.clientHeight, w = Math.round(W * ratio), h = Math.round(H * ratio);
  if (sheet.width !== w || sheet.height !== h) { sheet.width = w; sheet.height = h; }
  c.setTransform(ratio, 0, 0, ratio, 0, 0);
  c.clearRect(0, 0, W, H);
  if (!tape.found) return;
  const { names } = tape.found, left = 22, foot = 18, lane = (H - foot) / names.length;
  const span = Math.max(300, Math.min(3000, 6000 * speed)), from = t - span;
  const x = time => left + (time - from) / span * (W - left - 6), y = who => lane * (who + 0.5);
  const size = Math.max(3, Math.min(6, lane * 0.28));
  c.font = `13px ${getComputedStyle(document.body).fontFamily}`;
  c.textBaseline = "middle"; c.textAlign = "left";
  names.forEach((name, i) => {
    c.fillStyle = i % 2 ? "rgba(62,12,4,.28)" : color.deep; c.fillRect(left, lane * i, W - left, lane);
    c.fillStyle = color.soft; c.fillText(name, 4, y(i) + 1);
  });
  const wide = `横幅は${span < 1000 ? `${Math.round(span)}ミリ秒` : `${span / 1000}秒`}`, free = left + c.measureText(wide).width + 10;
  c.fillStyle = color.soft; c.fillText(wide, left, H - foot / 2 + 1);
  c.save(); c.beginPath(); c.rect(left, 0, W - left, H); c.clip();
  for (const input of tape.inputs) {
    if (input.t > t || inputEnd(input) < from) continue;
    const a = x(input.t), b = x(Math.min(t, inputEnd(input)));
    c.fillStyle = "rgba(255,197,61,.2)"; c.fillRect(a, 0, b - a, H - foot);
    c.fillStyle = color.direct;
    if (a > free) c.fillText("刺激", Math.min(a, W - 32), H - foot / 2 + 1);
  }
  const shown = [];
  for (let i = after(tape.onsets, t, o => o.t) - 1; i >= 0 && tape.onsets[i].t > from; i--) shown.push([tape.onsets[i], why(tape, tape.onsets[i])]);
  c.strokeStyle = color.chain; c.lineWidth = 2; c.beginPath();
  for (const [{ t: at, who, from: sources }, kind] of shown) if (kind === "chain") for (const [a, ago] of sources) {
    c.moveTo(x(at - ago), y(a)); c.lineTo(x(at), y(who));
  }
  c.stroke();
  for (const [{ t: at, who }, kind] of shown) {
    c.fillStyle = TONE[kind];
    if (kind === "direct") c.fillRect(x(at) - size, y(who) - size, 2 * size, 2 * size);
    else { c.beginPath(); c.arc(x(at), y(who), kind === "chain" ? size : size * 0.65, 0, 7); c.fill(); }
  }
  c.strokeStyle = color.ink; c.lineWidth = 1.5;
  for (const one of tape.cases) for (const [ago, who] of one.without) {
    const at = one.t + ago;
    if (at <= from || at > t) continue;
    c.beginPath(); c.arc(x(at), y(who), size + 2.5, 0, 7); c.stroke();
  }
  c.restore();
}

const WHAT = { forward: "前へなでる", backward: "後ろへなでる", middle: "真ん中を突く", pair: "組を見せる", cue: "合図だけ" };
const nameOf = label => WHAT[label] || "さわる";
const mean = list => list.reduce((a, b) => a + b, 0) / list.length;

function drawReading(tape, t) {
  const { found } = tape;
  if (!found) return;
  // links of the last ten seconds, beside what chance would give
  // (a live page is drawn a little behind the newest frame: t can lie before the first count)
  const last = tape.counts[Math.max(0, after(tape.counts, t, c => c.t) - 1)];
  const first = tape.counts[Math.max(0, after(tape.counts, last.t - 10000, c => c.t) - 1)] || last;
  $("links").textContent = last.t > first.t
    ? `${Math.round((last.t - first.t) / 1000)}秒の連なり ${last.links - first.links}本（偶然なら${Math.round(last.chance - first.chance)}本）` : "";
  const over = tape.cases.filter(c => c.t + c.window[1] <= t), clean = over.filter(c => c.alone);
  const input = tape.inputs[after(tape.inputs, t, i => i.t) - 1], one = input && caseOf(tape, input);
  let text = "刺激は入っていません。連なりは、刺激がなくても起きます。";
  if (input) {
    const name = nameOf(input.label);
    if (!one || t < one.t + one.window[1]) text = `${name}：直後の0.2秒を数えています`;
    else if (!one.alone) text = `${name}：次の刺激と重なったので比べません`;
    else text = `${name}：直後の0.2秒に${one.links[0]}本、何もしなければ${one.links[1]}本`;
    const same = clean.filter(c => nameOf(c.label) === name);
    if (same.length > 1) text += `\nここまで${same.length}回の平均は${mean(same.map(c => c.links[0])).toFixed(1)}本、何もしなければ${mean(same.map(c => c.links[1])).toFixed(1)}本`;
  }
  if ($("case").textContent !== text) $("case").textContent = text;
  const rows = [...new Set(clean.map(c => nameOf(c.label)))].map(name => {
    const same = clean.filter(c => nameOf(c.label) === name);
    return `<tr><th scope="row">${name}</th><td>${same.length}回</td><td>${mean(same.map(c => c.links[0])).toFixed(1)}本</td><td>${mean(same.map(c => c.links[1])).toFixed(1)}本</td></tr>`;
  });
  const table = rows.length ? `<table><caption>直後の0.2秒の連なり、ここまでの平均</caption><tr><th scope="col">刺激</th><th scope="col">回数</th><th scope="col">入れた</th><th scope="col">入れない</th></tr>${rows.join("")}</table>` : "";
  if ($("table").dataset.now !== table) { $("table").innerHTML = table; $("table").dataset.now = table; }
}

function setReading(on) {
  reading = on; place = null; dirty = true;
  $("read").setAttribute("aria-pressed", String(on));
  document.querySelector("main").classList.toggle("reading", on);
  for (const id of ["score", "reading", "links"]) $(id).hidden = !on;
  $("left").hidden = on;
}
$("read").onclick = () => setReading(!reading);

// ---- the graph of the past ---------------------------------------------------------------

const past = $("past");
function drawPast(tape, t) {
  const c = past.getContext("2d"), ratio = Math.min(2, devicePixelRatio || 1);
  const W = past.clientWidth, H = past.clientHeight;
  if (past.width !== Math.round(W * ratio)) { past.width = Math.round(W * ratio); past.height = Math.round(H * ratio); }
  c.setTransform(ratio, 0, 0, ratio, 0, 0);
  c.clearRect(0, 0, W, H);
  const to = live ? Math.max(LIVE_WINDOW, tape.end) : tape.end, from = live ? to - LIVE_WINDOW : 0;
  const x = time => (time - from) / (to - from) * W, top = 9, floor = H - 2;
  const step = (to - from) / Math.max(1, Math.floor(W / 2)), n = tape.geometry.units.length;
  c.fillStyle = color.deep; c.fillRect(0, top, W, floor - top);
  c.fillStyle = "#7fb4dc";
  let i = spikesUntil(tape, from);
  for (let a = from; a < Math.min(to, tape.end); a += step) {
    let count = 0;
    while (i < tape.spikeT.length && tape.spikeT[i] <= a + step) { i++; count++; }
    const hz = count / n / (step / 1000), h = Math.min(1, hz / 25) * (floor - top);
    c.fillRect(x(a), floor - h, W * step / (to - from) + 0.3, h);
  }
  c.strokeStyle = color.grown; c.lineWidth = 2; c.beginPath();
  for (const row of tape.weights) c.lineTo(x(row.t), floor - 1 - row.left * (floor - top - 2));
  c.stroke();
  c.fillStyle = color.ink;
  for (const input of tape.inputs) if (input.t >= from) c.fillRect(x(input.t), 0, 1.5, 7);
  if (!live) { c.fillStyle = "#fff"; c.fillRect(x(t) - 1, 0, 2, H); }
}

const fmtTime = ms => {
  const s = Math.max(0, ms) / 1000, m = Math.floor(s / 60);
  return `${m}:${String(Math.floor(s % 60)).padStart(2, "0")}.${String(Math.floor(s % 1 * 100)).padStart(2, "0")}`;
};

function drawNumbers(tape, t) {
  const span = Math.min(1000, Math.max(1, t - tape.start));
  const n = spikesUntil(tape, t) - spikesUntil(tape, t - span);
  $("clock").textContent = fmtTime(t);
  $("rate").textContent = `発火 ${(n / tape.geometry.units.length / span * 1000).toFixed(1)} 回/秒`;
  $("left").textContent = `残っているつながり ${Math.round(weightsAt(tape, t).left * 100)}%`;
}

// ---- time ----------------------------------------------------------------------------------

let tape = null, now = 0, speed = live ? 1 : 0.1, playing = live || !calm, last = 0, dirty = true;
addEventListener("resize", () => { place = null; dirty = true; });

function tick(wall) {
  const dt = Math.min(0.1, (wall - last) / 1000);
  last = wall;
  if (tape && tape.weights.length) {
    if (live) follow(dt);
    else if (playing) {
      now = Math.min(tape.end, now + dt * 1000 * speed);
      if (now >= tape.end) setPlaying(false);
    }
    if (playing || dirty) {
      drawField(tape, now, speed); if (reading) { drawScore(tape, now, speed); drawReading(tape, now); }
      drawPast(tape, now); drawNumbers(tape, now);
      if (!live) $("seek").value = String(now / tape.end * 1000);
      dirty = false;
    }
  }
  requestAnimationFrame(tick);
}

/** Live: stay a little behind the newest frame, so the picture moves evenly between frames. */
function follow(dt) {
  const target = tape.end - Math.max(12, 150 * speed), off = target - now;
  if (Math.abs(off) > Math.max(60, 600 * speed)) now = target;
  else now = Math.min(tape.end, now + (playing ? dt * 1000 * speed : 0) + off * Math.min(1, dt));
}

function setPlaying(on) {
  playing = on; dirty = true;
  $("play").textContent = on ? "止める" : "動かす";
}

function choices(id, values, current, choose) {
  const box = $(id);
  const list = JSON.stringify(values);
  if (box.dataset.list === list) { // the same buttons: only the pressed one can differ
    box.querySelectorAll("button").forEach((b, i) => b.setAttribute("aria-pressed", String(values[i][0] === current)));
    return;
  }
  box.dataset.list = list;
  box.querySelectorAll("button").forEach(b => b.remove());
  for (const [value, name] of values) {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = name; b.setAttribute("aria-pressed", String(value === current));
    b.onclick = () => choose(value);
    box.append(b);
  }
}

const SPEEDS = [[0.02, "1/50"], [0.1, "1/10"], [1, "実時間"]];

// ---- a recording -----------------------------------------------------------------------------

function showRecording(runs) {
  const tapes = runs.map(openRun);
  document.title = "動いている場の記録";
  $("title").textContent = "動いている場の記録";
  for (const id of ["run", "seek", "next", "about"]) $(id).hidden = false;
  if (tapes.length < 2) $("run").hidden = true;
  tapes.forEach((one, i) => $("run").add(new Option(one.title, String(i))));
  const open = i => { tape = tapes[i]; now = Math.min(now, tape.end); $("note").textContent = tape.note; dirty = true; };
  $("run").onchange = () => open(Number($("run").value));
  const setSpeed = value => { speed = value; dirty = true; choices("speed", [...SPEEDS, [8, "8倍"]], speed, setSpeed); };
  $("play").onclick = () => { if (!playing && now >= tape.end) now = 0; setPlaying(!playing); };
  $("seek").oninput = () => { now = Number($("seek").value) / 1000 * tape.end; dirty = true; };
  $("next").onclick = () => {
    const next = tape.inputs.find(i => i.t > now + 60) || tape.inputs[0];
    if (next) { now = Math.max(0, next.t - 50); dirty = true; }
  };
  $("read").hidden = !tapes.some(one => one.found);
  if (!$("read").hidden) setReading(true);
  const start = tapes[runs.length - 1].inputs[0];
  now = start ? Math.max(0, start.t - 100) : 0;
  setSpeed(speed); setPlaying(playing);
  $("run").value = String(runs.length - 1);
  open(runs.length - 1);
}

// ---- a running field ---------------------------------------------------------------------------

function showLive() {
  let until = 0; // an answer to a press stays readable for a while
  const say = (text, stay = 0) => {
    const wall = performance.now();
    if (!stay && wall < until) return;
    until = wall + stay;
    if ($("state").textContent !== text) $("state").textContent = text;
  };
  const order = async what => {
    try {
      const answer = await fetch("/do", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) });
      const body = await answer.json();
      if (answer.ok) status(body); else say(`受け付けませんでした: ${body.error}`, 4000);
    } catch { say("場につながりません。端末で動いているか確かめてください。", 4000); }
  };
  const set = name => value => order({ do: "set", name, value });
  const with_ = (list, value) => list.some(([v]) => v === value) ? list : [...list, [value, String(value)]].sort((a, b) => a[0] - b[0]);
  const GATE = { off: "止める", on: "続ける", input: "入力中だけ" };

  function status(s) {
    speed = s.speed ?? measured;
    if (playing === s.paused) setPlaying(!s.paused);
    choices("speed", s.speed === null ? [...SPEEDS, [null, "全速"]] : with_(SPEEDS, s.speed), s.speed, value => value && order({ do: "speed", value }));
    const { gate, idle, forget, count, refill, own, grow, birth, reuse } = s.settings;
    choices("gate", (tape?.geometry.gates || []).map(v => [v, GATE[v] || v]), gate, set("gate"));
    $("idle").hidden = idle === undefined; $("forget").hidden = forget === undefined; $("count").hidden = count === undefined; $("refill").hidden = refill === undefined; $("own").hidden = own === undefined; $("grow").hidden = grow === undefined; $("birth").hidden = birth === undefined; $("reuse").hidden = reuse === undefined; $("sparks").hidden = !s.sparks;
    if (idle !== undefined) choices("idle", with_([[0, "0"], [0.01, "0.01"], [0.03, "0.03"], [0.1, "0.1"], [0.3, "0.3"], [1, "1（弱めない）"]], idle), idle, set("idle"));
    if (forget !== undefined) choices("forget", with_([[0, "0（忘れない）"], [0.25, "0.25"], [0.5, "0.5"], [1, "1"], [2, "2"]], forget), forget, set("forget"));
    if (count !== undefined) choices("count", [["all", "いつも"], ["input", "入力中だけ"]], count, set("count"));
    if (refill !== undefined) choices("refill", with_([[0, "しない"], [4, "毎秒4回より減ったら"]], refill), refill, set("refill"));
    if (own !== undefined) choices("own", with_([[0, "数えない"], [0.1, "0.1倍で数える"]], own), own, set("own"));
    if (grow !== undefined) choices("grow", with_([[0, "作らない"], [8, "1つに8本まで"]], grow), grow, set("grow"));
    if (birth !== undefined) choices("birth", [["off", "生まない"], ["surprise", "生む"]], birth, set("birth"));
    if (reuse !== undefined) choices("reuse", [["off", "使い回さない"], ["on", "使い回す"]], reuse, set("reuse"));
    if (s.sparks) $("alive").textContent = `いま生きている Spark ${s.sparks.alive}個（これまでに生まれたのは${s.sparks.born}個）`;
    const found = tape?.found;
    $("search").hidden = Boolean(found); $("again").hidden = !s.can_search;
    if (!found) $("search").textContent = s.missing_ms ? `${s.missed ? "さっきの1分では見つかりませんでした。\n" : ""}Assembly を探しています。あと ${Math.ceil(s.missing_ms / 1000)}秒。\n刺激のないあいだの発火だけを見るので、刺激を入れると少し延びます。` : "見ていた1分からまとまりを探しています。";
    $("found").textContent = found ? `いまの${found.groups.length}個は、場の時刻 ${fmtTime(found.t)} に、直前の1分から見つけました。それより前の立ち上がりは出ません。1分だけで探すので、もっと長く見た場合とは少し違うまとまりになります。学びでつながりが変わったら、探し直してください。${s.missed ? "最近の1分からは見つからなかったので、前のまとまりのままです。" : ""}` : "";
    if (s.reason.startsWith("error")) say(`止まりました: ${s.reason}`);
    else if (s.reason === "runaway") say("発火が増えすぎたので止めました");
    else if (s.lag_ms > 500 * Math.max(1, speed)) say("計算が追いつかず、実時間より遅れています");
    else say("");
  }

  let measured = 1, seenWall = 0;
  const stream = new EventSource("/stream");
  stream.addEventListener("field", e => { tape = newTape(JSON.parse(e.data)); place = null; seenWall = 0; });
  stream.addEventListener("frame", e => {
    const { t, events, loop } = JSON.parse(e.data), wall = performance.now();
    if (seenWall) measured += ((t - tape.end) / Math.max(1, wall - seenWall) - measured) * 0.1;
    else tape.start = events.length ? events[0][1] : t;
    seenWall = wall;
    addEvents(tape, events);
    tape.end = t;
    forgetOld(tape, t - LIVE_WINDOW - 1000);
    status(loop);
  });
  stream.onerror = () => say("場とのつながりが切れました。つなぎ直しています。");

  for (const id of ["forward", "backward", "settings", "skin", "read"]) $(id).hidden = false;
  const stroke = direction => order({ do: "stroke", direction });
  $("forward").onclick = () => stroke("forward");
  $("backward").onclick = () => stroke("backward");
  $("whole").onclick = () => order({ do: "pair", whole: true });
  $("cue").onclick = () => order({ do: "pair", whole: false });
  $("again").onclick = () => order({ do: "search" });
  $("play").onclick = () => order({ do: playing ? "pause" : "go" });
  addEventListener("keydown", e => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
    if (e.key === "f") stroke("forward"); else if (e.key === "b") stroke("backward");
  });

  // a finger on the skin: every receptor it comes to is touched once
  let at = null, waiting = [];
  const send = () => { if (waiting.length) order({ do: "poke", receptors: waiting }); waiting = []; };
  const touch = e => {
    const box = $("skin").getBoundingClientRect(), n = tape.geometry.receptors.length, { upright, cell } = place;
    const along = upright ? e.clientY - box.top : e.clientX - box.left, pad = Math.max(22, cell / 2);
    const r = Math.max(0, Math.min(n - 1, Math.round((along - pad) / cell)));
    if (r === at) return;
    const from = at === null ? r : at + Math.sign(r - at);
    for (let i = from; ; i += Math.sign(r - from)) { if (!waiting.includes(i)) waiting.push(i); if (i === r) break; }
    at = r;
    requestAnimationFrame(send);
  };
  $("skin").onpointerdown = e => { if (!place) return; $("skin").setPointerCapture(e.pointerId); at = null; touch(e); };
  $("skin").onpointermove = e => { if (at !== null) touch(e); };
  $("skin").onpointerup = $("skin").onpointercancel = () => { at = null; };
}

// ---- start -------------------------------------------------------------------------------------

requestAnimationFrame(wall => { last = wall; tick(wall); });
if (live) showLive();
else {
  const inside = $("runs").textContent.trim();
  if (inside) showRecording(JSON.parse(inside));
  else fetch("runs.json").then(r => r.json()).then(showRecording)
    .catch(() => { $("state").textContent = "記録を読み込めませんでした。開き直してください。"; });
}
}
