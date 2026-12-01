// frontend/tests/browsepanel_logic.mjs - pure helpers of the browser window: node --experimental-strip-types tests/browsepanel_logic.mjs
import assert from "node:assert/strict";
import { FRAME_GAP_MS, FrameGate, MIN_H, MIN_W, b64ToBytes, clampPos, clampSize } from "../src/ui/browsepanel_logic.ts";

assert.deepEqual(clampSize(10, 10, 1200, 800), { w: MIN_W, h: MIN_H });
assert.deepEqual(clampSize(5000, 5000, 1200, 800), { w: 1184, h: 784 });
assert.deepEqual(clampSize(640.4, 460.6, 1200, 800), { w: 640, h: 461 });
assert.deepEqual(clampSize(500, 500, 200, 150), { w: MIN_W, h: MIN_H }, "tiny viewport keeps the minimum");

assert.deepEqual(clampPos(-9999, -50, 640, 1200, 800), { x: 48 - 640, y: 0 });
assert.deepEqual(clampPos(9999, 9999, 640, 1200, 800), { x: 1152, y: 768 });
assert.deepEqual(clampPos(100, 100, 640, 1200, 800), { x: 100, y: 100 });

const g = new FrameGate();
assert.equal(g.offer("a", 1000), true, "first frame is drawn");
assert.equal(g.offer("b", 1100), false, "too soon");
assert.equal(g.offer("c", 1200), false, "too soon, newest replaces b");
assert.equal(g.pending, "c");
assert.equal(g.take(1100), null, "gap not over");
assert.equal(g.take(1000 + FRAME_GAP_MS), "c", "newest pending frame is released");
assert.equal(g.take(5000), null, "nothing pending");
assert.equal(g.offer("d", 1000 + FRAME_GAP_MS + 10), false, "gap counts from the released frame");
assert.equal(g.offer("e", 5000), true);
assert.equal(g.pending, null);
const last = new FrameGate();
last.offer("x", 0);
last.offer("y", 10);
assert.equal(last.take(Infinity), "y", "done flushes the newest frame");

assert.deepEqual([...b64ToBytes("/9j/")], [255, 216, 255]);
console.log("browsepanel_logic ok");
