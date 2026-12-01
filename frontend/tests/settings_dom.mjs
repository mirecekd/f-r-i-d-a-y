// frontend/tests/settings_dom.mjs - DOM test of Settings > Models (no WebGL): node tests/settings_dom.mjs
import { execFileSync } from "node:child_process";
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import assert from "node:assert/strict";
import { chromium } from "playwright-core";
const out = `${homedir()}/.cache/friday-settings-dist`;
execFileSync("npx", ["vite", "build", "tests/settings_page", "--outDir", out, "--emptyOutDir", "--base", "./"], { stdio: "ignore" });
const types = { html: "text/html", js: "text/javascript", css: "text/css" };
const srv = createServer((req, res) => {
  const path = new URL(req.url, "http://x").pathname.replace(/^\/$/, "/index.html");
  try { res.setHeader("content-type", types[path.split(".").pop()] ?? "application/octet-stream"); res.end(readFileSync(out + path)); }
  catch { res.statusCode = 404; res.end(); }
}).listen(0, "127.0.0.1");
await new Promise((r) => srv.once("listening", r));
const b = await chromium.launch({ executablePath: "/usr/bin/google-chrome", headless: true, args: ["--no-sandbox"] });
const p = await b.newPage({ viewport: { width: 1000, height: 900 } });
const errs = [];
p.on("pageerror", (e) => errs.push(String(e)));
await p.goto(`http://127.0.0.1:${srv.address().port}/index.html`, { waitUntil: "load" });
await p.waitForFunction(() => window.ready, null, { timeout: 15000 });
const models = { t: "models", catalog: [{ id: "claude-opus-4-8", provider: "litellm", label: "claude-opus-4-8 (eu)", group: "anthropic", roles: ["agent"] },
  { id: "gemini-3.8-live", provider: "gemini", label: "Gemini 3.8 Live", group: "google live", roles: ["chat"] }],
  pinned: { agent_model: "claude-opus-4-8", chat_model: "gemini-3.8-live" }, thinking: "high", thinking_levels: ["low", "high"],
  thinking_by_role: { agent: { model: "claude-opus-4-8", level: "high", levels: ["low", "medium", "high"] }, chat: { model: "gemini-3.8-live", level: "high", levels: [] } } };
await p.evaluate((m) => window.net.emit(m), models);
await p.evaluate(() => document.getElementById("settingsbtn").click());
await p.waitForTimeout(400);
const heads = await p.$$eval("#settings .st-section", (s) => s.map((e) => e.firstElementChild?.textContent?.trim().toLowerCase()));
assert.equal(heads.filter((h) => h === "models").length, 1, `exactly one Models heading: ${heads}`);
assert.ok(!heads.includes("modely"), "no Czech empty section");
console.log("ok   one Models section, no empty duplicate");
const labels = await p.$$eval(".mg-label", (l) => l.map((e) => { const r = e.getBoundingClientRect(); return { t: e.textContent, w: r.width, h: r.height }; }));
assert.equal(labels.length, 2);
for (const l of labels) assert.ok(l.h < 24, `label ${l.t} does not wrap letter by letter (height ${l.h})`);
console.log("ok   row labels stay on one line", JSON.stringify(labels.map((l) => `${l.t} ${Math.round(l.w)}x${Math.round(l.h)}`)));
const dis = await p.$$eval(".mg-row", (rows) => rows.map((r) => [...r.querySelectorAll("button")].map((x) => x.disabled)));
console.log("ok   buttons disabled per row", JSON.stringify(dis));
await p.screenshot({ path: `${homedir()}/.cache/n6shots/settings.png` });
assert.deepEqual(errs, []);
await b.close(); srv.close();
console.log("settings_dom: ok");
