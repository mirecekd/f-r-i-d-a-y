// frontend/tests/openpage_logic.mjs - pure open_page helpers: node --experimental-strip-types tests/openpage_logic.mjs
import assert from "node:assert/strict";
import { isSafeUrl, pageTitle, windowFeatures } from "../src/ui/openpage_logic.ts";

const D = "https://www.worldmonitor.app/dashboard";
assert.ok(isSafeUrl(D));
assert.ok(isSafeUrl("https://WWW.WorldMonitor.app/x?y=1"));
assert.ok(isSafeUrl("https://quakes.example.org/live", ["quakes.example.org"]));
assert.ok(!isSafeUrl("https://quakes.example.org/live"));
assert.ok(!isSafeUrl("https://quakes.example.org/live", "quakes.example.org"));
assert.ok(!isSafeUrl("http://www.worldmonitor.app/dashboard"));
assert.ok(!isSafeUrl("javascript:alert(1)"));
assert.ok(!isSafeUrl("https://user:pw@www.worldmonitor.app/"));
assert.ok(!isSafeUrl("https://www.worldmonitor.app@evil.example/"));
assert.ok(!isSafeUrl("https://www.worldmonitor.app.evil.example/"));
assert.ok(!isSafeUrl(D + "?" + "a".repeat(300)));
assert.ok(!isSafeUrl(undefined) && !isSafeUrl(5) && !isSafeUrl(""));

assert.equal(windowFeatures(1920, 1080), "popup=yes,width=1728,height=972,left=96,top=54");
assert.equal(windowFeatures(1000, 800, 1920, 0), "popup=yes,width=900,height=720,left=1970,top=40");
assert.equal(windowFeatures(100, 100), "popup=yes,width=320,height=240,left=0,top=0");

assert.equal(pageTitle("  World   dash "), "World dash");
assert.equal(pageTitle(undefined), "page");
assert.equal(pageTitle("x".repeat(200)).length, 80);
console.log("openpage_logic: ok");
