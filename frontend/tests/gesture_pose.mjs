// frontend/tests/gesture_pose.mjs - pinch vs fist and point by joint angles on synthetic hands - node --experimental-strip-types tests/gesture_pose.mjs
import { classify, curledCount, pinchRatio } from "../src/gesture/hand.ts";
import { GestureLogic } from "../src/gesture/logic.ts";
import { hand, run, types } from "./gesture_gen.mjs";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };

const pc = hand([0.5, 0.7], "pinchcurl", { gap: 0.1 }).landmarks;
check("pinchcurl reproduces the recording: 4 curled fingers and ratio < 0.45", curledCount(pc) === 4 && pinchRatio(pc) < 0.45);
check("thumb touching a reaching index is a pinch, not a fist", classify(pc, false) === "pinch");
check("a real fist with the thumb on the index stays a fist", classify(hand([0.5, 0.7], "fist").landmarks, false) === "fist");
const fistTouch = hand([0.5, 0.7], "fist").landmarks.map((q, i) => (i === 4 ? { ...hand([0.5, 0.7], "fist").landmarks[8] } : q));
check("fist whose thumb sits on the curled index is a fist", classify(fistTouch, false) === "fist");
check("pinch ratio 0.40 (user 5th percentile region) pinches", classify(hand([0.5, 0.7], "pinchcurl", { gap: 0.4 }).landmarks, false) === "pinch");
check("pinch on threshold 0.45: gap 0.5 does not start", classify(hand([0.5, 0.7], "pinchcurl", { gap: 0.5 }).landmarks, false) !== "pinch");
check("pinch off at 0.6: gap 0.55 holds, gap 0.7 ends", classify(hand([0.5, 0.7], "pinchcurl", { gap: 0.55 }).landmarks, true) === "pinch" && classify(hand([0.5, 0.7], "pinchcurl", { gap: 0.7 }).landmarks, true) !== "pinch");
{
  const logic = new GestureLogic();
  const clock = { t: 0 };
  const ev = run(logic, clock, 8, () => [hand([0.5, 0.6], "pinchcurl", { gap: 0.1 })]);
  check("pinch with curled fingers starts a grab", types(ev).includes("grab"));
}
{
  const count = (ev, t) => ev.filter((e) => e.type === t).length;
  let logic = new GestureLogic(), clock = { t: 0 };
  run(logic, clock, 12, () => [hand([0.5, 0.6], "point")]);
  let ev = run(logic, clock, 8, () => [hand([0.5, 0.6], "fist")]);
  ev = ev.concat(run(logic, clock, 8, () => [hand([0.5, 0.6], "point")]));
  check("a 260 ms fist flicker inside pointing gives no unpoint", count(ev, "unpoint") === 0);
  logic = new GestureLogic(); clock = { t: 0 };
  run(logic, clock, 12, () => [hand([0.5, 0.6], "point")]);
  ev = run(logic, clock, 20, () => [hand([0.5, 0.6], "fist")]);
  check("a 660 ms break ends pointing once", count(ev, "unpoint") === 1);
}
{ // dropout hold: 450 ms without a hand keeps the grab; palm size just after a dropout cannot push-select
  const count = (ev, t) => ev.filter((e) => e.type === t).length;
  let logic = new GestureLogic(), clock = { t: 0 };
  run(logic, clock, 8, () => [hand([0.5, 0.6], "pinchcurl", { gap: 0.1 })]);
  let ev = run(logic, clock, 13, () => []);
  ev = ev.concat(run(logic, clock, 6, () => [hand([0.5, 0.6], "pinchcurl", { gap: 0.1 })]));
  check("450 ms dropout keeps the grab (no release, no second grab)", count(ev, "release") === 0 && count(ev, "grab") === 0);
  logic = new GestureLogic(); clock = { t: 0 };
  const sized = (size) => { const h = hand([0.5, 0.6], "point", { score: 0.95 }); const w = h.landmarks[0]; h.landmarks = h.landmarks.map((q) => ({ x: w.x + (q.x - w.x) * size, y: w.y + (q.y - w.y) * size, z: 0 })); return h; };
  run(logic, clock, 12, () => [sized(0.25)]);
  run(logic, clock, 6, () => []);
  ev = run(logic, clock, 9, (i) => [sized(0.25 + i * 0.1)]); // palm size grows 4x within 300 ms: model recovery, not a push
  check("palm size recovery after a dropout is not a push", count(ev, "select") === 0);
}
if (bad) { console.log(`${bad} gesture test(s) failed`); process.exit(1); }
console.log("gesture pose ok");
