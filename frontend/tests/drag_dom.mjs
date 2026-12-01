// frontend/tests/drag_dom.mjs - object drag in a real page without WebGL: node tests/drag_dom.mjs
import { execFileSync } from "node:child_process";
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { chromium } from "playwright-core";

const out = "/tmp/drag-dist";
execFileSync("npx", ["vite", "build", "tests/drag_page", "--outDir", out, "--emptyOutDir", "--base", "./"], { stdio: "ignore" });
const types = { html: "text/html", js: "text/javascript", css: "text/css" };
const srv = createServer((req, res) => {
  const path = new URL(req.url, "http://x").pathname.replace(/^\/$/, "/index.html");
  try { res.setHeader("content-type", types[path.split(".").pop()] ?? "application/octet-stream"); res.end(readFileSync(out + path)); }
  catch { res.statusCode = 404; res.end(); }
}).listen(0, "127.0.0.1");
await new Promise((r) => srv.once("listening", r));
const b = await chromium.launch({ executablePath: "/usr/bin/google-chrome", headless: true, args: ["--no-sandbox"] });
const p = await b.newPage();
await p.setViewportSize({ width: 900, height: 700 });
const errs = [];
p.on("pageerror", (e) => errs.push(String(e)));
await p.goto(`http://127.0.0.1:${srv.address().port}/index.html`, { waitUntil: "load" });
await p.waitForFunction(() => window.player?.entries.size === 2, null, { timeout: 15000 });
await p.waitForTimeout(200);
const sleep = (ms) => p.waitForTimeout(ms);
const sent = () => p.evaluate(() => window.sent.length);
const enabled = () => p.evaluate(() => window.controls.enabled);
const pos = () => p.evaluate(() => window.pos("a"));
const [ax, ay] = await p.evaluate(() => window.px("a"));
const [wx, wy] = await p.evaluate(() => window.px("ws:ring"));
const near = (a, b, e) => a.every((v, i) => Math.abs(v - b[i]) <= e);

// click without moving: select, no drag, no scene_move
await p.mouse.move(ax, ay); await p.mouse.down(); await p.mouse.up();
await sleep(100);
assert.equal(await sent(), 0, "click sends no scene_move");
assert.deepEqual(await p.evaluate(() => window.selected.at(-1)), ["a"], "click selects");

// press, small wiggle (4 px): still a click
await p.mouse.move(ax, ay); await p.mouse.down(); await p.mouse.move(ax + 4, ay, { steps: 3 }); 
assert.equal(await enabled(), false, "controls off while the press is on an object");
await p.mouse.up();
await sleep(100);
assert.equal(await sent(), 0, "wiggle under 6 px sends nothing");
assert.equal(await enabled(), true, "controls back on after release");
assert.ok(near(await pos(), [0, 0, 0], 1e-9), "object did not move");

// real drag
await p.mouse.move(ax, ay); await p.mouse.down();
await p.mouse.move(ax + 60, ay, { steps: 6 });
await p.mouse.move(ax + 120, ay - 60, { steps: 6 });
assert.equal(await enabled(), false, "controls disabled during the drag");
assert.equal(await p.evaluate(() => document.getElementById("stage").classList.contains("dragging")), true, "grabbing class during the drag");
await p.mouse.up();
await sleep(300);
assert.equal(await sent(), 1, "exactly one scene_move on release");
const m = await p.evaluate(() => window.sent[0]);
assert.equal(m.t, "scene_move");
assert.equal(m.id, "a");
assert.ok(m.pos[0] > 0.5 && m.pos[1] > 0.3 && Math.abs(m.pos[2]) < 1e-6, `moved right and up in the screen plane: ${m.pos}`);
assert.ok(m.pos.every((v) => Math.abs(v * 1000 - Math.round(v * 1000)) < 1e-6), "three decimals");
assert.ok(near(await pos(), m.pos, 0.01), "scene shows the final position");
assert.equal(await enabled(), true, "controls enabled after the drag");
assert.equal(await p.evaluate(() => document.getElementById("stage").classList.contains("dragging")), false);
assert.deepEqual(await p.evaluate(() => window.camPos()), [0, 0, 9], "the drag did not orbit the camera");
const [bx, by] = await p.evaluate(() => window.px("a"));
assert.ok(Math.abs(bx - (ax + 120)) < 6 && Math.abs(by - (ay - 60)) < 6, `object follows the pointer on screen (${bx},${by})`);

const cam = await p.evaluate(() => window.camPos());
// Escape restores the start position and sends nothing
await p.evaluate(() => (window.sent.length = 0));
const start = await pos();
await p.mouse.move(bx, by); await p.mouse.down(); await p.mouse.move(bx - 100, by + 80, { steps: 8 });
await p.keyboard.press("Escape");
await p.mouse.up();
await sleep(300);
assert.equal(await sent(), 0, "Escape sends nothing");
assert.ok(near(await pos(), start, 0.01), "Escape restores the start position");
assert.equal(await enabled(), true, "controls enabled after Escape");

// ws: object is never dragged (orbit keeps the press), and empty space leaves the controls on
await p.mouse.move(wx, wy); await p.mouse.down(); await p.mouse.move(wx + 80, wy, { steps: 5 });
assert.equal(await enabled(), true, "ws: object does not disable the controls");
await p.mouse.up();
await p.mouse.move(40, 40); await p.mouse.down(); await p.mouse.move(120, 60, { steps: 5 });
assert.equal(await enabled(), true, "empty space keeps orbit");
await p.mouse.up();
await sleep(100);
assert.equal(await sent(), 0, "no scene_move for ws: or empty space");
assert.notDeepEqual(await p.evaluate(() => window.camPos()), cam, "orbit moved the camera for ws: and empty space");

// Alt press: no drag
const [cx, cy] = await p.evaluate(() => window.px("a"));
await p.keyboard.down("Alt"); await p.mouse.move(cx, cy); await p.mouse.down(); await p.mouse.move(cx + 80, cy, { steps: 5 });
assert.equal(await enabled(), true, "Alt press does not drag");
await p.mouse.up(); await p.keyboard.up("Alt");
assert.equal(await sent(), 0);

// move rate: a long drag applies at most about 30 scene updates per second
await p.evaluate(() => { const o = window.player.apply.bind(window.player); window.applies = 0; window.player.apply = (ops) => { window.applies++; return o(ops); }; });
const [dx, dy] = await p.evaluate(() => window.px("a"));
await p.mouse.move(dx, dy); await p.mouse.down();
const t0 = Date.now();
for (let i = 1; i <= 100; i++) await p.mouse.move(dx + i, dy);
const secs = (Date.now() - t0) / 1000;
const applies = await p.evaluate(() => window.applies);
await p.mouse.up();
assert.ok(applies <= Math.ceil(secs * 30) + 2, `applies ${applies} in ${secs.toFixed(2)} s for 100 moves`);

assert.deepEqual(errs, []);
console.log("drag DOM ok; applies", applies, "in", secs.toFixed(2), "s; page errors:", errs.length);
await b.close();
srv.close();
