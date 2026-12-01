// frontend/tests/deck_hand.mjs - the Deck list under the hand adapter, driven by ?gesturedemo events (no camera, no WebGL):
// node tests/deck_hand.mjs [baseUrl]   (baseUrl: the built frontend, e.g. python3 -m http.server in backend/static)
import { chromium } from "playwright-core";

const base = process.argv[2] ?? "http://127.0.0.1:8781/";
const browser = await chromium.launch({
  executablePath: process.env.CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
});
const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
page.setDefaultTimeout(20000);
const errs = [];
page.on("pageerror", (e) => errs.push(String(e)));
// A fake socket that is always open and records everything the page sends.
await page.addInitScript(() => {
  window.__sent = [];
  window.WebSocket = class {
    static OPEN = 1;
    constructor() { this.readyState = 1; setTimeout(() => this.onopen && this.onopen(), 0); }
    send(d) { window.__sent.push(JSON.parse(d)); }
    close() {}
  };
});
// This sandbox may have no WebGL at all: give three.js a permissive fake context so the DOM code under test still runs.
await page.addInitScript(() => {
  const real = HTMLCanvasElement.prototype.getContext;
  const fake = () => new Proxy(function () {}, {
    get: (_t, k) => {
      if (k === "canvas") return document.createElement("canvas");
      if (k === "getContextAttributes") return () => ({ alpha: true, antialias: false });
      if (k === "getShaderPrecisionFormat") return () => ({ rangeMin: 127, rangeMax: 127, precision: 23 });
      if (k === "getParameter") return (p) => ([7936, 7937, 7938, 35724].includes(p) ? "WebGL 2.0 stub" : 16);
      if (k === "getExtension") return () => null;
      if (k === "getSupportedExtensions") return () => [];
      if (k === "getProgramParameter" || k === "getShaderParameter") return () => true;
      if (k === "getProgramInfoLog" || k === "getShaderInfoLog") return () => "";
      if (typeof k === "symbol") return undefined;
      const text = { VERSION: 7938, SHADING_LANGUAGE_VERSION: 35724, VENDOR: 7936, RENDERER: 7937 };
      if (k in text) return text[k];
      return /^[A-Z_0-9]+$/.test(k) ? 1 : () => ({});
    },
  });
  HTMLCanvasElement.prototype.getContext = function (type, ...a) {
    const ctx = real.call(this, type, ...a);
    return ctx || (/webgl/.test(String(type)) ? fake() : ctx);
  };
});

let bad = 0;
const check = (ok, msg) => { console.log(ok ? "ok:" : "FAIL:", msg); if (!ok) bad = 1; };
const sent = (t) => page.evaluate((x) => window.__sent.filter((m) => m.t === x), t);
await page.goto(base + "?gesturedemo&noorb", { waitUntil: "load" });
await page.waitForTimeout(800);
const now = Date.now() / 1000;
const items = Array.from({ length: 30 }, (_, i) => ({ id: `it${i}`, type: i < 20 ? "image" : "note", title: `Item ${i}`, subtitle: "demo", created_at: now - i * 90, updated_at: now - i * 90, pinned: false, tags: [], parent_ids: [] }));
await page.keyboard.press("d");
await page.waitForSelector(".dk-panel:not([hidden])");
await page.fill(".dk-search", ""); // the D key leaves a literal "d" in the freshly focused search field
await page.evaluate((its) => window.__friday.emit({ t: "deck", items: its, total: 30, stats: { by_type: { image: 20, note: 10 } } }), items);

await page.evaluate(() => document.activeElement.blur()); // the demo keys ignore typing targets
const list = ".dk-tree";
const scrollTop = () => page.evaluate((l) => document.querySelector(l).scrollTop, list);
const range = await page.evaluate((l) => { const e = document.querySelector(l); return e.scrollHeight - e.clientHeight; }, list);
check(range > 100, `the list is taller than the panel (range ${range})`);
const box = await page.locator(list).boundingBox();
const cx = box.x + box.width / 2;
// pinch drag upwards with M held: the list rolls forward and keeps gliding after the release
await page.mouse.move(cx, box.y + 300);
await page.keyboard.down("m");
await page.mouse.down();
for (let i = 1; i <= 8; i++) { await page.mouse.move(cx, box.y + 300 - i * 25); await page.waitForTimeout(16); }
const during = await scrollTop();
check(during > 100, `a vertical hand drag scrolls the list (${during}px)`);
await page.mouse.up();
await page.keyboard.up("m");
await page.waitForTimeout(40);
const atRelease = await scrollTop();
await page.waitForTimeout(500);
const after = await scrollTop();
check(after > atRelease || after === range, `inertia keeps rolling after release (${atRelease} -> ${after})`);
check(after <= range, "scrollTop never passes the end");
// a long drag down clamps at 0
await page.keyboard.down("m");
await page.mouse.move(cx, box.y + 40);
await page.mouse.down();
for (let i = 1; i <= 30; i++) { await page.mouse.move(cx, box.y + 40 + i * 20); await page.waitForTimeout(8); }
await page.mouse.up();
await page.keyboard.up("m");
await page.waitForTimeout(800);
check((await scrollTop()) === 0, "dragging down clamps at the top");
// point hovers a row, select taps it
const row = await page.locator(".dk-row").nth(2).boundingBox();
await page.mouse.move(row.x + 150, row.y + row.height / 2);
await page.keyboard.press("p");
await page.mouse.move(row.x + 152, row.y + row.height / 2);
check((await page.locator(".dk-row.hand").count()) === 1, "pointing marks the row under the finger");
await page.keyboard.press(" ");
check((await sent("deck_open")).some((m) => m.id === "it2"), "select opens the row under the finger");
// select on a folder row toggles it
const fold = await page.locator(".dk-folder").first().boundingBox();
const before = await page.locator(".dk-row").count();
await page.mouse.move(fold.x + 100, fold.y + fold.height / 2);
await page.evaluate(() => document.activeElement.blur()); // the demo Space key would also toggle a focused folder; a real hand sends no key
await page.keyboard.press(" ");
check((await page.locator(".dk-row").count()) < before, "select on a folder collapses it");
// outside the panel the event is not consumed (the panel stays; nothing opens)
const n = (await sent("deck_open")).length;
await page.mouse.move(5, 790);
await page.keyboard.press(" ");
check((await sent("deck_open")).length === n, "select outside the panel does not touch the Deck");
// closed Deck: nothing consumed, no hover class left
await page.keyboard.press("Escape");
check((await page.locator(".dk-row.hand").count()) === 0, "no hover mark after closing");
const real = errs.filter((e) => !/reading .length.|WebGL/.test(e));
check(real.length === 0, `no page errors besides the stubbed WebGL ones ${real.join("|")}`);
await browser.close();
process.exitCode = bad;
