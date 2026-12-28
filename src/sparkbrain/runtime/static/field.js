"use strict";
{
const $ = id => document.getElementById(id);
const live = document.documentElement.dataset.kind === "live";
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const GONE = 0.1;          // below a tenth of its starting weight a connection counts as gone
const LIVE_WINDOW = 60000; // field ms shown in the graph of a live run
const PX = 8;              // resolution of the wave layer, pixels per unit
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const color = { wave: css("--wave"), grown: css("--grown"), ink: css("--ink"), soft: css("--soft"), deep: css("--deep") };

// ---- what happened: spikes, weights, inputs --------------------------------------------

const newTape = geometry => ({ geometry, spikeT: [], spikeU: [], weights: [], inputs: [], start: 0, end: 0 });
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
  }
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
  tape.end = run.duration;
  tape.title = run.title;
  tape.note = run.note;
  return tape;
}

// ---- drawing the field -----------------------------------------------------------------

const canvas = $("field"), g = canvas.getContext("2d");
const wires = document.createElement("canvas"), wave = document.createElement("canvas");
let place = null; // where everything is on the screen, for the current size and run

function arrange(tape) {
  const { width, height, units, edges, receptors } = tape.geometry;
  const box = $("stage").getBoundingClientRect(), ratio = Math.min(2, devicePixelRatio || 1);
  const W = Math.max(1, box.width), H = Math.max(1, box.height);
  const upright = H > W; // on a phone held upright the long side of the field runs down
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
  place = { tape, W, H, ratio, upright, cell, at, curves, out, nx, ny, x0, y0, drawn: null,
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
  if (!place || place.tape !== tape) arrange(tape);
  const { ratio, W, H, cell, at, curves, out, maxDelay, upright } = place;
  const row = weightsAt(tape, t);
  if (row !== place.drawn) { drawWires(row); place.drawn = row; }
  // a flash must last long enough for the eye: about 0.15 s of wall time, at least 12 ms of field time
  const tau = Math.max(12, 150 * speed), level = new Float32Array(at.length);
  const to = spikesUntil(tape, t), share = 1 / (1 + 0.005 * tau);
  for (let i = to - 1; i >= 0 && tape.spikeT[i] > t - 5 * tau; i--) level[tape.spikeU[i]] += share * Math.exp((tape.spikeT[i] - t) / tau);

  g.setTransform(ratio, 0, 0, ratio, 0, 0);
  g.clearRect(0, 0, W, H);
  drawWave(level);
  g.drawImage(wires, 0, 0, W, H);

  if (speed <= 0.2) { // slow enough to follow the firing on its way along the connections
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
      drawField(tape, now, speed); drawPast(tape, now); drawNumbers(tape, now);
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
  for (const id of ["run-label", "seek", "next", "about"]) $(id).hidden = false;
  if (tapes.length < 2) $("run-label").hidden = true;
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
    const { gate, idle, forget, count } = s.settings;
    choices("gate", (tape?.geometry.gates || []).map(v => [v, GATE[v] || v]), gate, set("gate"));
    $("idle").hidden = idle === undefined; $("forget").hidden = forget === undefined; $("count").hidden = count === undefined;
    if (idle !== undefined) choices("idle", with_([[0, "0"], [0.03, "0.03"], [0.1, "0.1"], [0.3, "0.3"], [1, "1（弱めない）"]], idle), idle, set("idle"));
    if (forget !== undefined) choices("forget", with_([[0, "0（忘れない）"], [0.25, "0.25"], [0.5, "0.5"], [1, "1"], [2, "2"]], forget), forget, set("forget"));
    if (count !== undefined) choices("count", [["all", "いつも"], ["input", "入力中だけ"]], count, set("count"));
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

  for (const id of ["forward", "backward", "settings", "skin"]) $(id).hidden = false;
  const stroke = direction => order({ do: "stroke", direction });
  $("forward").onclick = () => stroke("forward");
  $("backward").onclick = () => stroke("backward");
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
