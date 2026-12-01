// frontend/tests/probe_dom.mjs - DOM test of the gesture probe panel (no WebGL, no camera, fake clock, stub upload): node tests/probe_dom.mjs
import { execFileSync } from "node:child_process";
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { chromium } from "playwright-core";
const out = "/tmp/probe-dist";
execFileSync("npx", ["vite", "build", "tests/probe_page", "--outDir", out, "--emptyOutDir", "--base", "./"], { stdio: "ignore" });
const types = { html: "text/html", js: "text/javascript", css: "text/css" };
const srv = createServer((req, res) => {
  const path = new URL(req.url, "http://x").pathname.replace(/^\/$/, "/index.html");
  try { res.setHeader("content-type", types[path.split(".").pop()] ?? "application/octet-stream"); res.end(readFileSync(out + path)); }
  catch { res.statusCode = 404; res.end(); }
}).listen(0, "127.0.0.1");
await new Promise((r) => srv.once("listening", r));
const b = await chromium.launch({ executablePath: "/usr/bin/google-chrome", headless: true, args: ["--no-sandbox"] });
const p = await b.newPage();
const errs = [];
p.on("pageerror", (e) => errs.push(String(e)));
await p.goto(`http://127.0.0.1:${srv.address().port}/index.html`, { waitUntil: "load" });
await p.waitForFunction(() => window.probe, null, { timeout: 15000 });
const prompt = () => p.locator(".gp-prompt").textContent();
const at = async (ms) => { await p.evaluate((t) => { window.fakeNow = t; window.feed(t); }, ms); await p.waitForTimeout(250); };
const ok = (name) => console.log(`ok   ${name}`);

assert.match(await prompt(), /START/);
assert.equal(await p.locator(".gp-stop").isVisible(), false);
await p.selectOption("#gestureprobe select", "A");
await p.click(".gp-start");
assert.equal(await prompt(), "GET READY");
assert.equal(await p.locator(".gp-stop").isVisible(), true);
assert.equal(await p.locator("#gestureprobe select").isVisible(), false);
const size = await p.locator(".gp-prompt").evaluate((e) => parseFloat(getComputedStyle(e).fontSize));
assert.ok(size >= 28, `font ${size}`);
ok("start shows the get-ready line, font >= 28 px, only STOP is offered");
await at(3100);
assert.match(await prompt(), /^Thumb and index finger/);
assert.match(await p.locator(".gp-live").textContent(), /hands: 1/);
ok("first prompt after the lead-in, live hands line");
await at(3000 + 7000 + 2100);
assert.match(await prompt(), /^Release, pinch again/);
assert.equal(await p.evaluate(() => window.uploads.length), 0);
ok("prompt changes after the step time");
await at(3000 + 7000 + 2000 + 8100);
await p.waitForFunction(() => window.uploads.length === 1);
await p.waitForTimeout(300);
assert.equal(await p.evaluate(() => window.uploads.length), 1);
assert.match(await p.locator(".gp-status").textContent(), /Uploaded: A-test\.json, \d+ frames.*A done/);
assert.equal(await p.locator(".gp-download").isVisible(), true);
ok("upload called once, status and Download offered");
const payload = await p.evaluate(() => window.uploads[0]);
assert.equal(payload.steps.length, 2);
assert.equal(payload.recording.format, "friday-gesture-recording");

await p.selectOption("#gestureprobe select", "D");
await p.evaluate(() => { window.fakeNow = 100000; });
await p.click(".gp-start");
await at(100000 + 3200);
await p.click(".gp-stop");
await p.waitForFunction(() => window.uploads.length === 2);
assert.equal((await p.evaluate(() => window.uploads[1])).scenario, "D");
ok("STOP uploads the frames recorded so far");
assert.deepEqual(errs, []);
await b.close();
srv.close();
console.log("all ok");
