// Films one scene of the demo from the real website, one frame at a time.
// The page's clock only moves when a frame is taken, so motion is smooth on any machine.
//   node video/film.mjs SCENE        needs voice/length.json from voice.py
import { spawn } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { chromium } from "playwright";

const SITE = process.env.SITE ?? "https://apodikt.vercel.app", FPS = 30, DT = 1000 / FPS;
const name = process.argv[2];
const lines = JSON.parse(readFileSync("video/script.json", "utf8"))[name];
const length = JSON.parse(readFileSync("voice/length.json", "utf8"))[name];
mkdirSync("film", { recursive: true });

/** Runs first in every page: a clock we control. It follows real time until filming starts. */
function clock() {
  delete HTMLCanvasElement.prototype.transferControlToOffscreen; // keep the animation on this clock, not in a worker
  Object.defineProperty(window, "devicePixelRatio", { get: () => 1.75 });
  Object.defineProperty(document, "hidden", { get: () => false });
  const Real = Date, start = Real.now(), realNow = performance.now.bind(performance), every = setInterval.bind(window);
  let now = 0, id = 1, last = realNow();
  const timers = new Map(), frames = new Map(), held = new WeakSet();
  window.Date = class extends Real { constructor(...a) { if (a.length) super(...a); else super(start + now); } static now() { return start + now; } };
  Object.defineProperty(performance, "now", { value: () => now });
  window.setTimeout = (f, ms = 0, ...a) => { timers.set(id, { at: now + Math.max(0, +ms || 0), f, a }); return id++; };
  window.setInterval = (f, ms = 0, ...a) => { const gap = Math.max(4, +ms || 0); timers.set(id, { at: now + gap, gap, f, a }); return id++; };
  window.clearTimeout = window.clearInterval = (n) => { timers.delete(n); };
  window.requestAnimationFrame = (f) => { frames.set(id, f); return id++; };
  window.cancelAnimationFrame = (n) => { frames.delete(n); };
  window.requestIdleCallback = (f) => window.setTimeout(() => f({ didTimeout: false, timeRemaining: () => 10 }), 1);
  const safe = (f, ...a) => { try { f(...a); } catch (e) { console.error(e); } };
  const step = (dt) => {
    const to = now + dt;
    for (let n = 0; n < 2000; n++) {
      let first = null, key = 0;
      for (const [k, t] of timers) if (t.at <= to && (!first || t.at < first.at)) { first = t; key = k; }
      if (!first) break;
      now = Math.max(now, first.at);
      if (first.gap) first.at += first.gap; else timers.delete(key);
      safe(first.f, ...first.a);
    }
    now = to;
    const run = [...frames.values()]; frames.clear();
    for (const f of run) safe(f, now);
    for (const a of document.getAnimations?.() ?? []) {
      if (!held.has(a)) { held.add(a); const t = a.currentTime ?? 0; a.pause(); a.currentTime = t; }
      const t = Number(a.currentTime) + dt, end = Number(a.effect?.getComputedTiming().endTime ?? 0);
      if (t >= end) a.finish(); else a.currentTime = t;
    }
  };
  window.__clock = { step, filming: false };
  every(() => { const t = realNow(); if (!window.__clock.filming) step(Math.min(100, t - last)); last = t; }, 16);
}

const browser = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--force-color-profile=srgb", "--hide-scrollbars", "--disable-background-timer-throttling"] });
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
page.on("pageerror", (e) => console.log("page error:", e.message));
await page.addInitScript(clock);
await page.route("**/*", async (route) => {
  const r = route.request();
  if (r.url() === `${SITE}/__stage`) return route.fulfill({ contentType: "text/html", body: readFileSync("video/stage.html", "utf8") });
  if (r.url() === `${SITE}/__sans.woff2`) return route.fulfill({ contentType: "font/woff2", body: readFileSync("site/node_modules/@fontsource-variable/instrument-sans/files/instrument-sans-latin-wght-normal.woff2") });
  if (r.resourceType() !== "document") return route.continue();
  const got = await route.fetch(), headers = { ...got.headers() };
  delete headers["x-frame-options"]; delete headers["content-security-policy"]; // only so our own stage can show our own site
  return route.fulfill({ response: got, headers });
});
await page.goto(`${SITE}/__stage`);
await page.evaluate(() => document.fonts.load("500 30px Sans"));

const ff = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-r", String(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p", "-r", String(FPS), `film/${name}.mp4`], { stdio: ["pipe", "inherit", "inherit"] });
const closed = new Promise((ok, no) => ff.on("close", (c) => (c ? no(new Error(`ffmpeg ${c}`)) : ok())));
const cdp = await page.context().newCDPSession(page);
const smooth = (x) => (x < 0.5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2);
let count = 0, front = "a", tweens = [];
const heard = [], cues = [];
const cam = { x: 960, y: 540, z: 1 }, hand = { x: 900, y: 640, o: 0 }, veil = { o: 1 }, slide = { v: 1 };
const time = () => count / FPS;

/** Move numbers from where they are to somewhere else, over some seconds. */
function tween(on, to, seconds, delay = 0) { tweens = tweens.filter((w) => w.on !== on || on === hand); tweens.push({ on, to, from: null, t: -delay, seconds }); }
async function frame() {
  for (const w of tweens) {
    w.t += 1 / FPS;
    if (w.t < 0) continue;
    w.from ??= Object.fromEntries(Object.keys(w.to).map((k) => [k, w.on[k]]));
    const p = smooth(Math.min(1, w.t / w.seconds));
    for (const k in w.to) w.on[k] = w.from[k] + (w.to[k] - w.from[k]) * p;
  }
  tweens = tweens.filter((w) => w.t < w.seconds);
  await page.evaluate(({ dt, cam, hand, veil, slide, front, scroll }) => {
    const $ = (s) => document.querySelector(s), f = $(`[data-${front}]`), g = $(`[data-${front === "a" ? "b" : "a"}]`);
    window.__clock.filming = true;
    $(".cam").style.transform = `translate(${960 - cam.x * cam.z}px, ${540 - cam.y * cam.z}px) scale(${cam.z})`;
    $(".hand").style.transform = `translate(${hand.x - 3}px, ${hand.y - 2}px)`; $(".hand").style.opacity = hand.o;
    $(".veil").style.opacity = veil.o;
    f.style.zIndex = 2; g.style.zIndex = 1;
    f.style.transform = slide.v < 1 ? `translateX(${(1 - slide.v) * 100}%)` : ""; g.style.transform = `translateX(${-slide.v * 25}%)`;
    for (const x of [f, g]) { const w = x.contentWindow; if (w?.__clock) { w.__clock.filming = true; if (x === f || slide.v < 1) w.__clock.step(dt); } }
    if (scroll) f.contentWindow.scrollTo({ top: scroll.y, behavior: "instant" });
    window.__clock.step(dt);
  }, { dt: DT, cam, hand, veil, slide, front, scroll: view.on ? { y: view.y } : null });
  const { data } = await cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 95, optimizeForSpeed: true });
  if (!ff.stdin.write(Buffer.from(data, "base64"))) await new Promise((ok) => ff.stdin.once("drain", ok));
  count++;
}
const view = { on: false, y: 0 };
const roll = async (seconds) => { for (let n = Math.round(seconds * FPS); n > 0; n--) await frame(); };

let spoken = 0, free = 0;
/** Start the next line of the script. The scene waits for the line before it to end. */
async function say(gap = 0.35) {
  while (time() < free + (spoken ? gap : 0)) await frame();
  const i = spoken++, long = length[i];
  heard.push({ file: `${name}-${i}.wav`, at: time() });
  free = time() + long;
  // Captions of one row each, split where the voice breathes.
  const parts = [];
  for (const bit of lines[i].match(/[^,.?]+[,.?]*\s*/g)) {
    if (parts.length && (parts.at(-1) + bit).trim().length <= 74 && !/[.?]\s*$/.test(parts.at(-1))) parts[parts.length - 1] += bit;
    else parts.push(bit);
  }
  const all = parts.join("").length;
  let at = time();
  for (const p of parts) { const d = (long * p.length) / all; cues.push({ from: at, to: at + d, text: p.trim() }); at += d; }
  await page.evaluate(({ now, list }) => {
    const box = document.querySelector(".words");
    for (const c of list) setTimeout(() => { box.innerHTML = ""; const s = document.createElement("span"); s.textContent = c.text; box.append(s); s.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 180, easing: "ease-out" }); }, (c.from - now) * 1000);
    clearTimeout(window.__hush); window.__hush = setTimeout(() => (box.innerHTML = ""), (list.at(-1).to - now) * 1000 + 250);
  }, { now: time(), list: cues.slice(-parts.length) });
}
/** Keep filming until `seconds` before the line ends (or after it, if negative). */
const until = async (seconds = 0) => { while (time() < free - seconds) await frame(); };
/** Let real time pass without filming: page loads and real answers from the subnet. */
async function live(work) {
  const set = (on) => page.evaluate((v) => { for (const w of [window, ...[...document.querySelectorAll("iframe")].map((f) => f.contentWindow)]) if (w?.__clock && w !== window) w.__clock.filming = v; }, on);
  await set(false); const out = await work(); await set(true); return out;
}
const inside = (f, arg) => page.evaluate(({ front, code, arg }) => { const w = document.querySelector(`[data-${front}]`).contentWindow; return (0, eval)(`(${code})`)(w, w.document, arg); }, { front, code: f.toString(), arg });
async function wait(f, arg, seconds = 60) {
  const end = Date.now() + seconds * 1000;
  for (;;) {
    const v = await inside(f, arg).catch(() => null);
    if (v) return v;
    if (Date.now() > end) throw new Error(`${name}: waited too long for ${f}`);
    await page.waitForTimeout(250);
  }
}
/** Load a page out of sight, then slide it in. */
async function go(path, { first = false, ready = 1500 } = {}) {
  const back = front === "a" ? "b" : "a";
  await page.evaluate(({ back, url }) => { const f = document.querySelector(`[data-${back}]`); return new Promise((ok) => { f.onload = ok; f.src = url; }); }, { back, url: SITE + path });
  await page.waitForTimeout(ready);
  front = back; view.on = false; view.y = 0; slide.v = first ? 1 : 0;
  await page.evaluate((u) => { document.querySelector(".url").textContent = u; }, (SITE + path).replace("https://", "").replace(/\/$/, ""));
  if (!first) { tween(slide, { v: 1 }, 0.75); }
}
const box = async (sel) => {
  const b = await inside((w, d, s) => { const e = typeof s === "string" ? d.querySelector(s) : [...d.querySelectorAll(s[0])].find((x) => x.textContent.trim().startsWith(s[1])); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height, top: r.y + w.scrollY }; }, sel);
  if (!b) throw new Error(`${name}: nothing matches ${JSON.stringify(sel)}`);
  return b;
};
/** Scroll so that something sits `at` pixels from the top. */
async function scroll(sel, at = 120, seconds = 1.1) {
  const b = await box(sel);
  view.y = await inside((w) => w.scrollY); view.on = true;
  const most = await inside((w, d) => d.documentElement.scrollHeight - w.innerHeight);
  tween(view, { y: Math.max(0, Math.min(most, b.top - at)) }, seconds);
  await roll(seconds + 0.05); view.on = false;
}
/** Point the camera at something. No selector: the whole window. */
async function look(sel, z = 1.35, seconds = 1.1) {
  if (!sel) return tween(cam, { x: 960, y: 540, z: 1 }, seconds);
  const b = await box(sel);
  // Stay on the window: never show more empty space beside it than the wide shot does.
  const hold = (v, low, high) => (low > high ? (low + high) / 2 : Math.max(low, Math.min(high, v)));
  tween(cam, { x: hold(192 + (b.x + b.w / 2) * 1.2, 172 + 960 / z, 1748 - 960 / z), y: hold(76 + (b.y + b.h / 2) * 1.2 + 40 / z, 12 + 540 / z, 940 + 130 / z - 540 / z), z }, seconds);
}
async function point(sel, seconds = 0.75) {
  const b = await box(sel);
  tween(hand, { x: b.x + Math.min(b.w / 2, 90), y: b.y + b.h / 2, o: 1 }, seconds);
  await roll(seconds + 0.08);
}
async function press(sel, seconds = 0.75) {
  await point(sel, seconds);
  await page.evaluate(({ x, y }) => { const r = document.querySelector(".ring"); r.style.left = `${x}px`; r.style.top = `${y}px`; r.animate([{ opacity: .9, transform: "scale(.3)" }, { opacity: 0, transform: "scale(1.25)" }], { duration: 450, easing: "ease-out" }); }, hand);
  await inside((w, d, s) => { const e = typeof s === "string" ? d.querySelector(s) : [...d.querySelectorAll(s[0])].find((x) => x.textContent.trim().startsWith(s[1])); e.click(); }, sel);
}
async function card(html) {
  await page.evaluate((h) => {
    document.body.classList.add("show-cards");
    for (const c of document.querySelectorAll(".card")) { c.classList.add("off"); setTimeout(() => c.remove(), 700); }
    const c = document.createElement("div"); c.className = "card"; c.innerHTML = h; document.body.append(c);
    void c.offsetWidth; setTimeout(() => c.classList.add("on"), 140);
  }, html);
}
const open = () => tween(veil, { o: 0 }, 0.6);
const shut = async (after = 0.45) => { await until(-after); tween(veil, { o: 1 }, 0.45); await roll(0.5); };
const tag = (on) => page.evaluate((v) => document.querySelector(".tag").classList.toggle("on", v), on);
/** Send a sample to the real subnet and wait for its real answer. */
async function settle(word) {
  await live(async () => {
    await wait((w) => /^\/r\/\d+$/.test(w.location.pathname), null, 60);
    await wait((w, d) => d.querySelector("[data-title]")?.textContent === "Miners are on it", null, 60);
  });
  const path = await inside((w) => w.location.pathname);
  console.log("job", path); await tag(true);
  await page.evaluate((u) => { document.querySelector(".url").textContent = u; }, SITE.replace("https://", "") + path);
}
async function answer(word) {
  await until(0.9); await look(null, 1, 0.9); await until(-0.2); await roll(0.9);
  const said = await live(() => wait((w, d) => { const t = d.querySelector("[data-title]").textContent; return t !== "Miners are on it" && t; }, null, 660));
  if (said !== word) throw new Error(`expected "${word}", the subnet said "${said}"`);
  await roll(0.5); await tag(false);
}

const logo = `<div class="logo">${[...readFileSync("site/src/components/Logo.astro", "utf8").matchAll(/<svg[\s\S]*?<\/svg>/g)].map((m) => m[0]).join("")}</div>`;
const scenes = {
  async intro() {
    await card("<h1>September 2020</h1>"); open(); await roll(0.5);
    await say(); await until(1.2);
    await card('<div class="bal"><small>Balance</small><span data-n>100</span></div><p>Send everything to yourself</p>'); await say(0.3);
    const up = (from, to) => page.evaluate(([a, b]) => { let t = 0; const e = document.querySelector(".card:last-of-type [data-n]"); const go = setInterval(() => { t += 1 / 18; e.textContent = Math.round(a + (b - a) * Math.min(1, t)); e.style.color = "#ff7a5e"; if (t >= 1) clearInterval(go); }, 33); }, [from, to]);
    await roll(0.5); await up(100, 200); await say(0.4); await up(200, 400); await roll(0.9); await up(400, 800); await until(0);
    await card("<h1>About <b>$8 million</b></h1><p>Two audits had missed it</p><p class='small'>bZx, as reported by CryptoSlate and crypto.news</p>"); await say(0.2);
    await until(0); await card("<h1 style='font-size:112px'>One question.<br><em>One answer anyone can check.</em></h1>"); await say(0.3);
    await until(0); await card(`${logo}<p>Prove it, or break it.</p>`);
    await say(0.4); await shut(0.6);
  },
  async home() {
    await go("/", { first: true, ready: 4000 }); hand.o = 0; open(); await roll(0.7);
    await say(); await until(1.6); await press('[data-show="broken"]', 0.6); await look(".story", 1.45); await say(); await until(0.7);
    await press('[data-show="holds"]'); await say(0.1); await until(-0.3);
    await look(); await scroll(".live", 90, 1.4); await say(0.1); await shut();
  },
  async start() {
    await go("/", { first: true, ready: 2500 }); open(); await roll(0.4);
    await press('[aria-controls="m-Learn"]'); await roll(0.35); await point('#m-Learn a[href="/start"]', 0.5);
    await go("/start"); await say(0); await roll(1.6);
    await scroll("[data-machine]", 130, 1.3); await look("[data-machine]", 1.18); await until(0);
    await say(); await press('[data-do="coin"]', 0.6); await until(length[1] * 0.45); await press('[data-do="drink"]', 0.45); await until(0.7); await press('[data-do="back"]', 0.45);
    await say(); await until(0.5); await press("[data-main]", 0.7); await say(0.2);
    await roll(1.1); await press("[data-main]", 0.5); await until(0); await roll(0.8); await say(0.2); await shut();
  },
  async check() {
    await go("/check", { first: true, ready: 2500 }); open(); await roll(0.4); await say(); await roll(0.5);
    await press("[data-sample]", 0.8);
    await live(() => wait((w, d) => !d.querySelector("[data-rules]").hidden)); await scroll(".bench", 90, 1);
    await until(0); await look("[data-rules]", 1.3); await say(); await until(0);
    await press("[data-send]", 0.8); await look(null, 1, 0.9); await say(0.1); await roll(0.4); await settle(); await roll(0.3); await look("[data-aside]", 1.25, 1.4);
    await answer("This rule breaks"); await say(0.1); await roll(1.2);
    await scroll("[data-main] .panel", 100, 1.2); await until(0);
    await say(); await until(length[4] * 0.62); await press(["button", "Run the transactions"], 0.7);
    await live(() => wait((w, d) => d.querySelectorAll(".tag").length > 0 || d.querySelector('.out[data-kind="broken"]')));
    await look(["button", "Run"], 1.2); await roll(2.2); await shut(0.8);
  },
  async fix() {
    await go("/hacks", { first: true }); await scrollNow(".diff", 230); hand.o = 0; open(); await roll(0.3); await look(".diff", 1.4, 1.4); await say(); await until(0);
    await look(null, 1, 0.8); await roll(0.6); await go("/check"); await say(0.3); await roll(0.8);
    await press(["[data-sample]", "The same token"], 0.7);
    await live(() => wait((w, d) => !d.querySelector("[data-rules]").hidden)); await scroll(".bench", 90, 0.9);
    await press("[data-send]", 0.7); await roll(0.3); await settle(); await roll(0.4);
    await answer("Proven"); await say(0.1); await until(2.5); await scroll("[data-main] .panel", 100, 1.2); await until(0);
    await look(".ticks", 1.3); await say(); await shut(0.8);
  },
  async rounds() {
    await go("/how-it-works", { first: true }); hand.o = 0; open(); await roll(0.3); await look(".clock", 1.2, 1.6); await say(); await until(0);
    await say(); await roll(1); await look(null, 1, 1); await scroll(["h2", "Miners seal"], 130, 1.6); await until(0);
    await go("/economics"); await say(); await roll(1); await look(".calc", 1.15); await point("#age", 0.6);
    for (let v = 1; v <= 8; v++) { await inside((w, d, v) => { const s = d.querySelector("#age"); s.value = v; s.dispatchEvent(new w.Event("input")); }, v); hand.x = (await box("#age")).x + 14 + ((await box("#age")).w - 28) * (v / 12); await roll(0.12); }
    await shut(0.7);
  },
  async attacks() {
    await go("/attacks", { first: true, ready: 4000 });
    const paid = await inside((w, d) => ["copycat", "forger"].map((k) => d.querySelector(`[data-paid="${k}"]`).textContent + " " + d.querySelector(`[data-tries="${k}"]`).textContent));
    console.log("cheats", paid);
    if (paid.some((p) => !/^0 [1-9]/.test(p))) throw new Error("the script says the cheats earned nothing; check the page");
    hand.o = 0; open(); await roll(0.3); await say(); await until(0.4); await scroll("[data-who]", 170, 1.2); await say(0.1); await until(0.3);
    await look("[data-who]", 1.1); await say(0.2); await until(1.4); await look(null, 1, 0.8); await scroll("[data-tricks]", 260, 1.2); await shut(0.9);
  },
  async github() {
    await go("/docs/github", { first: true }); hand.o = 0; open(); await roll(0.3); await say(0); await look("#rule + p + pre", 1.35, 1.3); await until(length[0] * 0.45); await look(null, 1, 0.9); await scroll("#add", 110, 1.2); await shut(0.8);
  },
  async pitch() {
    await go("/pitch", { first: true, ready: 2500 }); await scrollNow(".slide:nth-of-type(5)", 60); hand.o = 0; open(); await roll(0.3); await look(".plans", 1.12, 2); await say(); await until(0); await say(); await shut(0.7);
  },
  async end() {
    await card("<h1>Live on testnet.<br><em>Subnet 790.</em></h1><p>Every round is public, and replayed daily on a separate machine</p>"); open(); await roll(0.3); await say(); await until(0);
    await card("<h1>Bring a contract.<br>Bring a rule.<br><em>Or beat our miner.</em></h1>"); await say(0.2); await until(0);
    await card(logo + "<p>Prove it, or break it.</p><div class='links'><div><span>Website</span>apodikt.vercel.app</div><div><span>Code</span>github.com/angelraph/apodikt</div><div><span>Testnet NetUID</span>790</div></div><p class='small'>Voice: Kokoro, an open AI voice</p>");
    await say(0.3); await until(-2.4); tween(veil, { o: 1 }, 0.9); await roll(1);
  },
};
async function scrollNow(sel, at) { const b = await box(sel); await inside((w, d, y) => w.scrollTo({ top: y, behavior: "instant" }), b.top - at); await page.waitForTimeout(300); }

try { await scenes[name](); }
catch (e) { await page.screenshot({ path: `film/${name}-error.png` }); console.error(e); process.exitCode = 1; }
ff.stdin.end(); await closed;
writeFileSync(`film/${name}.json`, JSON.stringify({ seconds: time(), heard, cues }));
console.log(name, count, "frames", time().toFixed(1), "s");
await browser.close();
