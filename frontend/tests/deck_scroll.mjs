// frontend/tests/deck_scroll.mjs - finger scroll model of the Deck list: node --experimental-strip-types tests/deck_scroll.mjs
import assert from "node:assert/strict";
import { ScrollMotion, clampScroll, STOP_SPEED, MAX_SPEED } from "../src/ui/deck_scroll.ts";

assert.equal(clampScroll(5, 0, 3), 3);
assert.equal(clampScroll(-5, 0, 3), 0);

// dragging the hand down moves the content down: scrollTop decreases
let m = new ScrollMotion();
m.setRange(300, 1000);
m.drag(100, 16);
assert.equal(m.top, 200);
m.drag(-250, 16); // hand up
assert.equal(m.top, 450);

// clamping at both ends
m.drag(10000, 16);
assert.equal(m.top, 0);
m.drag(-100000, 16);
assert.equal(m.top, 1000);
m.setRange(5000, 400); // the range shrank (rows collapsed)
assert.equal(m.top, 400);
m.setRange(10, -5);
assert.equal(m.top, 0);

// release speed follows the hand and is capped
m = new ScrollMotion();
m.setRange(500, 2000);
for (let i = 0; i < 6; i++) m.drag(-40, 16); // hand up 2.5 px/ms: content rolls forward
assert.ok(m.speed > 1 && m.speed <= MAX_SPEED, `speed ${m.speed}`);
m.drag(-1e6, 16);
assert.ok(m.speed <= MAX_SPEED);

// inertia: keeps going, slows down, ends below STOP_SPEED
m = new ScrollMotion();
m.setRange(0, 100000);
for (let i = 0; i < 8; i++) m.drag(-30, 16);
const start = m.top, v0 = m.speed;
let frames = 0, last = start;
while (m.glide(16) && frames < 2000) { assert.ok(m.top > last, "moves forward"); last = m.top; frames++; }
assert.ok(frames > 10 && frames < 2000, `glide frames ${frames}`);
assert.ok(m.top > start + 50, "travelled");
assert.equal(m.speed, 0);
assert.ok(v0 > STOP_SPEED);

// the glide stops at the end of the list at once
m = new ScrollMotion();
m.setRange(95, 100);
m.speed = 2;
assert.equal(m.glide(16), true);
assert.equal(m.top, 100);
assert.equal(m.glide(16), false);
assert.equal(m.speed, 0);

// a new grab kills the glide; a slow release does not glide
m.speed = 3;
m.grab();
assert.equal(m.speed, 0);
m.drag(-0.2, 16);
assert.equal(m.glide(16), false);

// zero dt does not divide by zero
m.drag(5, 0);
assert.ok(Number.isFinite(m.speed));
console.log("deck_scroll: all tests passed");
