// Makes docs/goblin.gif from the web demo: no screen recorder, no ffmpeg, nothing to install.
//
// Usage: node _tools/record_demo_gif.mjs [--demo DIR] [--out FILE] [--scale 2] [--chrome PATH]
//   --demo    prompt-goblin-demo checkout (default: $GOBLIN_DEMO_DIR or ../prompt-goblin-demo)
//   --out     default: docs/goblin.gif in this repo
//
// It opens index.html#gif from disk in a headless Chrome with a throw-away profile and the network
// blocked, replaces the page's timers with a virtual clock, takes one screenshot of the card per
// frame and encodes the GIF here (LZW, one shared palette, only the changed area per frame).
// Needs Node 22+ and Chrome.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath, pathToFileURL } from 'node:url';

const REPO = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const arg = (name, dflt) => { const i = process.argv.indexOf('--' + name); return i > 0 ? process.argv[i + 1] : dflt; };
const DEMO = path.resolve(arg('demo', process.env.GOBLIN_DEMO_DIR || path.join(REPO, '..', 'prompt-goblin-demo')));
const OUT = path.resolve(arg('out', path.join(REPO, 'docs', 'goblin.gif')));
const SCALE = Number(arg('scale', '2'));
const CHROME = arg('chrome', process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
const FRAME_CS = 8;          // 12.5 frames per second (GIF delays are in 1/100 s)
const HOLD_CS = 250;         // keep the last frame before the loop restarts
const MAX_FRAMES = 400;
const TIME_LIMIT_MS = 5 * 60 * 1000;
const VIEW = { width: 672, height: 640 }; // gives a card about 640 px wide

// ---------- PNG -> RGB (8-bit, non-interlaced, as Chrome writes them) ----------
function decodePng(buf) {
  let p = 8, w = 0, h = 0, ch = 0; const idat = [];
  while (p < buf.length) {
    const len = buf.readUInt32BE(p), type = buf.toString('latin1', p + 4, p + 8), d = buf.subarray(p + 8, p + 8 + len);
    if (type === 'IHDR') {
      w = d.readUInt32BE(0); h = d.readUInt32BE(4); ch = { 2: 3, 6: 4 }[d[9]];
      if (d[8] !== 8 || !ch || d[12]) throw new Error('unexpected PNG format');
    } else if (type === 'IDAT') idat.push(d);
    p += 12 + len;
  }
  const raw = zlib.inflateSync(Buffer.concat(idat)), bpp = ch, row = w * ch;
  const px = new Uint32Array(w * h); let prev = new Uint8Array(row), q = 0;
  for (let y = 0; y < h; y++) {
    const f = raw[q++], cur = new Uint8Array(row);
    for (let i = 0; i < row; i++) {
      const a = i >= bpp ? cur[i - bpp] : 0, b = prev[i], c = i >= bpp ? prev[i - bpp] : 0;
      let add = 0;
      if (f === 1) add = a; else if (f === 2) add = b; else if (f === 3) add = (a + b) >> 1;
      else if (f === 4) { const e = a + b - c, pa = Math.abs(e - a), pb = Math.abs(e - b), pc = Math.abs(e - c); add = pa <= pb && pa <= pc ? a : pb <= pc ? b : c; }
      cur[i] = raw[q++] + add;
    }
    for (let x = 0; x < w; x++) px[y * w + x] = (cur[x * ch] << 16) | (cur[x * ch + 1] << 8) | cur[x * ch + 2];
    prev = cur;
  }
  return { w, h, px };
}

// ---------- shared palette of 255 colours ----------
// Greedy: always add the colour that is worst served so far (distance x how often it appears, damped).
// Picking only the most used ones would drop rare but important colours, such as the snort face.
function makePalette(frames) {
  const count = new Map();
  for (const f of frames) for (const c of f.px) count.set(c, (count.get(c) || 0) + 1);
  const all = [...count.keys()], weight = all.map((c) => Math.cbrt(count.get(c)));
  const dist = new Float64Array(all.length).fill(Infinity), near = new Uint8Array(all.length), pal = [];
  let pick = all.reduce((b, c, i) => (count.get(c) > count.get(all[b]) ? i : b), 0);
  while (pal.length < 255) {
    const p = all[pick], k = pal.push(p) - 1; let best = -1, worst = 0;
    for (let i = 0; i < all.length; i++) {
      const c = all[i], r = (c >> 16) - (p >> 16), g = ((c >> 8) & 255) - ((p >> 8) & 255), b = (c & 255) - (p & 255);
      const d = 2 * r * r + 4 * g * g + 3 * b * b;
      if (d < dist[i]) { dist[i] = d; near[i] = k; }
      if (dist[i] * weight[i] > worst) { worst = dist[i] * weight[i]; best = i; }
    }
    if (best < 0) break; // every colour is in
    pick = best;
  }
  return { pal, map: new Map(all.map((c, i) => [c, near[i]])), colours: count.size };
}

// ---------- GIF ----------
const CLEAR_IDX = 255; // transparent: "same pixel as in the frame before"
function lzw(idx) {
  const out = []; let acc = 0, bits = 0, size = 9, next = 258, dict = new Map();
  const emit = (c) => { acc |= c << bits; bits += size; while (bits >= 8) { out.push(acc & 255); acc >>>= 8; bits -= 8; } };
  emit(256);
  let cur = idx[0];
  for (let i = 1; i < idx.length; i++) {
    const key = (cur << 8) | idx[i], hit = dict.get(key);
    if (hit !== undefined) { cur = hit; continue; }
    emit(cur);
    if (next < 4096) { dict.set(key, next); if (next === (1 << size) && size < 12) size++; next++; }
    else { emit(256); dict = new Map(); size = 9; next = 258; }
    cur = idx[i];
  }
  emit(cur); emit(257); if (bits) out.push(acc & 255);
  const parts = [Buffer.from([8])];
  for (let i = 0; i < out.length; i += 255) { const b = out.slice(i, i + 255); parts.push(Buffer.from([b.length, ...b])); }
  parts.push(Buffer.from([0]));
  return Buffer.concat(parts);
}
function encodeGif(frames, w, h) {
  const { pal, map, colours } = makePalette(frames);
  const u16 = (n) => [n & 255, n >> 8], table = Buffer.alloc(768);
  pal.forEach((c, i) => { table[i * 3] = c >> 16; table[i * 3 + 1] = (c >> 8) & 255; table[i * 3 + 2] = c & 255; });
  const parts = [Buffer.from('GIF89a'), Buffer.from([...u16(w), ...u16(h), 0xf7, 0, 0]), table,
    Buffer.from([0x21, 0xff, 11]), Buffer.from('NETSCAPE2.0'), Buffer.from([3, 1, 0, 0, 0])];
  let prev = null;
  for (const f of frames) {
    const idx = Uint8Array.from(f.px, (c) => map.get(c));
    let x0 = 0, y0 = 0, x1 = w - 1, y1 = h - 1, body = idx;
    if (prev) {
      x0 = w; y0 = h; x1 = y1 = -1;
      for (let i = 0; i < idx.length; i++) if (idx[i] !== prev[i]) { const x = i % w, y = (i / w) | 0; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
      if (x1 < 0) { x0 = y0 = x1 = y1 = 0; }
      body = new Uint8Array((x1 - x0 + 1) * (y1 - y0 + 1)); let k = 0;
      for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { const i = y * w + x; body[k++] = idx[i] === prev[i] ? CLEAR_IDX : idx[i]; }
    }
    parts.push(Buffer.from([0x21, 0xf9, 4, 0x05, ...u16(f.cs), CLEAR_IDX, 0]));
    parts.push(Buffer.from([0x2c, ...u16(x0), ...u16(y0), ...u16(x1 - x0 + 1), ...u16(y1 - y0 + 1), 0]), lzw(body));
    prev = idx;
  }
  parts.push(Buffer.from([0x3b]));
  return { gif: Buffer.concat(parts), colours };
}

// ---------- the page's timers on a virtual clock ----------
const CLOCK = `(() => {
  let t = 0, seq = 0; const q = new Map(), base = 1700000000000;
  window.setTimeout = (f, ms) => { q.set(++seq, { f, due: t + (ms || 0) }); return seq; };
  window.clearTimeout = (id) => { q.delete(id); };
  Date.now = () => base + t;
  window.__advance = (ms) => {
    const end = t + ms;
    for (;;) {
      let id = 0, m = null;
      for (const [k, v] of q) if (v.due <= end && (!m || v.due < m.due)) { id = k; m = v; }
      if (!m) break;
      q.delete(id); t = m.due; m.f();
    }
    t = end;
    document.getAnimations().forEach((a) => { a.pause(); a.currentTime = t; });
    return document.getElementById('prompt').textContent;
  };
})()`;

// ---------- Chrome over its debugging protocol ----------
async function main() {
  if (!fs.existsSync(path.join(DEMO, 'index.html'))) throw new Error('no demo at ' + DEMO + ' (use --demo DIR)');
  if (!fs.existsSync(CHROME)) throw new Error('Chrome not found (use --chrome PATH)');
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'goblin-gif-'));
  let chrome;
  try {
    chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + profile, '--no-first-run',
      '--no-default-browser-check', '--disable-extensions', '--disable-sync', '--disable-background-networking', '--hide-scrollbars', 'about:blank'],
    { stdio: ['ignore', 'ignore', 'pipe'] });
  } catch (e) { fs.rmSync(profile, { recursive: true, force: true }); throw e; }
  // One promise that fails when Chrome dies, cannot start, hangs, or the user presses Ctrl-C.
  let give_up; const trouble = new Promise((_, bad) => { give_up = (m) => bad(new Error(m)); });
  trouble.catch(() => {});
  const closed = new Promise((ok) => { chrome.once('close', ok); chrome.once('error', ok); });
  chrome.once('error', (e) => give_up('Chrome could not start: ' + e.message));
  chrome.once('exit', (code, sig) => give_up('Chrome stopped unexpectedly (' + (sig || 'exit ' + code) + ')'));
  const limit = setTimeout(() => give_up('took longer than 5 minutes'), TIME_LIMIT_MS);
  const onSignal = () => give_up('stopped by the user');
  process.once('SIGINT', onSignal); process.once('SIGTERM', onSignal);
  try {
    await Promise.race([record(chrome, give_up), trouble]);
  } finally {
    clearTimeout(limit); process.off('SIGINT', onSignal); process.off('SIGTERM', onSignal);
    chrome.kill();
    const hard = setTimeout(() => chrome.kill('SIGKILL'), 5000);
    await closed; clearTimeout(hard);
    fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }
}

async function record(chrome, give_up) {
  const url = await new Promise((ok, bad) => {
    let s = ''; const timer = setTimeout(() => bad(new Error('Chrome did not start')), 20000);
    chrome.stderr.on('data', (d) => { s += d; const m = /DevTools listening on (ws:\S+)/.exec(s); if (m) { clearTimeout(timer); ok(m[1]); } });
  });
  const ws = new WebSocket(url); await new Promise((ok, bad) => { ws.onopen = ok; ws.onerror = () => bad(new Error('no connection to Chrome')); });
  ws.onclose = () => give_up('lost the connection to Chrome');
  let n = 0; const wait = new Map(), events = [], problems = [];
  ws.onmessage = (m) => {
    const d = JSON.parse(m.data);
    if (d.id) { const w = wait.get(d.id); wait.delete(d.id); if (d.error) w.bad(new Error(d.error.message)); else w.ok(d.result); return; }
    if (d.method === 'Runtime.exceptionThrown') problems.push(d.params.exceptionDetails.text);
    if (d.method === 'Log.entryAdded' && d.params.entry.level === 'error') problems.push(d.params.entry.text);
    events.filter((e) => e.method === d.method).forEach((e) => e.ok());
  };
  let session;
  const send = (method, params = {}) => new Promise((ok, bad) => { wait.set(++n, { ok, bad }); ws.send(JSON.stringify({ id: n, method, params, sessionId: session })); });
  const run = async (expression) => {
    const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  session = (await send('Target.attachToTarget', { targetId, flatten: true })).sessionId;
  for (const d of ['Page', 'Runtime', 'Log', 'Network']) await send(d + '.enable');
  await send('Network.emulateNetworkConditions', { offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0 });
  await send('Emulation.setDeviceMetricsOverride', { ...VIEW, deviceScaleFactor: SCALE, mobile: false });
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] });
  await send('Page.addScriptToEvaluateOnNewDocument', { source: CLOCK });
  const loaded = new Promise((ok) => events.push({ method: 'Page.loadEventFired', ok }));
  await send('Page.navigate', { url: pathToFileURL(path.join(DEMO, 'index.html')).href + '#gif' });
  await loaded;
  const fonts = await run('document.fonts.ready.then(() => Promise.all(["14px \\"JetBrains Mono\\"", "600 32px \\"Pixelify Sans\\"", "16px Nunito"].map((f) => document.fonts.load(f)))).then((a) => a.map((x) => x.length))');
  if (fonts.some((x) => x !== 1)) throw new Error('a font did not load');
  if (!await run('document.documentElement.classList.contains("gif")')) throw new Error('GIF mode did not start');
  // No focus box in the picture, and a cursor that does not blink: blinking runs on real time.
  await run('(() => { const c = document.getElementById("cmd").style; c.outline = "none"; if (CSS.supports("caret-animation", "manual")) c.setProperty("caret-animation", "manual"); else c.caretColor = "transparent"; })()');
  const r = await run('(() => { const b = document.querySelector(".nook").getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; })()');
  const clip = { x: Math.floor(r[0]), y: Math.floor(r[1]), width: Math.ceil(r[2]), height: Math.ceil(r[3]), scale: 1 };

  const frames = [], faces = []; let w = 0, h = 0, quiet = 0, total = 0;
  for (let i = 0; i < MAX_FRAMES; i++) {
    const prompt = (await run('__advance(' + (i ? FRAME_CS * 10 : 0) + ')')).trim();
    if (faces.at(-1) !== prompt) faces.push(prompt);
    await run('new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)))');
    const shot = decodePng(Buffer.from((await send('Page.captureScreenshot', { format: 'png', clip })).data, 'base64'));
    w = shot.w; h = shot.h; total += FRAME_CS;
    const last = frames.at(-1);
    if (last && last.px.every((c, k) => c === shot.px[k])) { last.cs += FRAME_CS; quiet++; } else { frames.push({ px: shot.px, cs: FRAME_CS }); quiet = 0; }
    if (prompt.includes('*snort*') && quiet >= 3) break;
    if (i === MAX_FRAMES - 1) throw new Error('the show did not settle within ' + MAX_FRAMES + ' frames');
  }
  if (!faces.at(-1).includes('*snort*')) throw new Error('the show did not reach the snort: ' + faces.at(-1));
  if (problems.length) throw new Error('page errors: ' + problems.join(' | '));
  frames.at(-1).cs = HOLD_CS;
  const { gif, colours } = encodeGif(frames, w, h);
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, gif);
  console.log(path.relative(process.cwd(), OUT) + ': ' + w + 'x' + h + ', ' + frames.length + ' frames, ' + (total / 100).toFixed(1) + ' s + hold, '
    + Math.round(gif.length / 1024) + ' KB, ' + colours + ' colours');
  console.log('faces: ' + faces.join('  ->  '));
  ws.onclose = null; ws.close();
}

main().catch((e) => { console.error('error: ' + e.message); process.exit(1); });
