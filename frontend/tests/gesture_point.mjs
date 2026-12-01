// frontend/tests/gesture_point.mjs - pointing pose classification and debounce - node --experimental-strip-types tests/gesture_point.mjs
import { classify, isPointing, fingersExtended, palmSize } from "../src/gesture/hand.ts";
import { straightness } from "../src/gesture/joints.ts";
import { GestureLogic } from "../src/gesture/logic.ts";
import { Slot } from "../src/gesture/tracks.ts";
import { bendFinger, hand, pinchAt, pointAt, run } from "./gesture_gen.mjs";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };

const pt = hand([0.5, 0.7], "point").landmarks;
check("generator point classifies as point", classify(pt, false) === "point");
const f = fingersExtended(pt);
check("point: only the index is extended", f.index && !f.middle && !f.ring && !f.pinky);
check("open hand is not point", classify(hand([0.5, 0.7], "open").landmarks, false) === "open");
check("fist is not point", classify(hand([0.5, 0.7], "fist").landmarks, false) === "fist");
check("two fingers (other) is not point", classify(hand([0.5, 0.7], "other").landmarks, false) === "other");
check("pinch keeps priority over point", classify(hand([0.5, 0.7], "pinch", { gap: 0.15 }).landmarks, false) === "pinch");
{ // index bent by joint angle: starts at 140 deg or more, stays at 130 or more, ends below (hysteresis)
  const lm = hand([0.5, 0.7], "point").landmarks;
  check("generator point has an almost straight index", straightness(lm, 5) > 170);
  check("index at 150 deg starts a point", isPointing(bendFinger(lm, 5, 150), false));
  check("index at 135 deg does not start a point", !isPointing(bendFinger(lm, 5, 135), false));
  check("index at 135 deg keeps an existing point", isPointing(bendFinger(lm, 5, 135), true));
  check("index at 120 deg ends a point", !isPointing(bendFinger(lm, 5, 120), true));
  const mid = bendFinger(lm, 9, 150); // middle finger half straight: the gap to the index is below 35 deg
  check("middle finger at 150 deg: no point (gap 25 only keeps)", !isPointing(mid, false) && isPointing(mid, true));
}
{ // debounce of 3 frames
  const o = hand([0.5, 0.7], "open").landmarks;
  const s = new Slot(o, 0);
  s.update(o, 10); s.update(o, 20);
  const p = hand([0.5, 0.7], "point").landmarks;
  s.update(p, 33); s.update(p, 66);
  check("point needs 3 frames (not yet after 2)", s.pose === "open");
  for (let i = 3; i <= 8; i++) s.update(p, i * 33); // smoothing (tau 50 ms) delays the classification by a few frames
  check("point after a few more frames", s.pose === "point");
}
{ // a point frame that flickers for 1 frame does not change the pose
  const o = hand([0.5, 0.7], "open").landmarks;
  const s = new Slot(o, 0);
  s.update(o, 10); s.update(o, 20);
  s.update(hand([0.5, 0.7], "point").landmarks, 33);
  s.update(hand([0.5, 0.7], "open").landmarks, 66);
  s.update(hand([0.5, 0.7], "point").landmarks, 99);
  check("one-frame flicker is ignored", s.pose === "open");
}
{ // existing logic is not disturbed: a pointing hand starts no grab
  const logic = new GestureLogic(), clock = { t: 1000 };
  const ev = run(logic, clock, 15, () => [pointAt([0.5, 0.5])]);
  check("pointing alone starts no grab", !ev.some((e) => e.type === "grab"));
  const ev2 = run(logic, clock, 16, () => [pinchAt([0.5, 0.5], { gap: 0.2 })]); // the 200 ms guard delays it
  check("pinch after pointing still grabs", ev2.some((e) => e.type === "grab"));
}
{ // pointAt puts the fingertip where asked, also for a bigger hand
  const a = pointAt([0.4, 0.3]).landmarks[8], b = pointAt([0.4, 0.3], { size: 1.5 }).landmarks[8];
  check("pointAt places the tip", Math.abs(a.x - 0.4) < 1e-9 && Math.abs(b.y - 0.3) < 1e-9);
  check("bigger hand is bigger", palmSize(pointAt([0.4, 0.3], { size: 1.5 }).landmarks) > palmSize(pointAt([0.4, 0.3]).landmarks) * 1.4);
}
console.log(bad ? `${bad} FAILED` : "all ok");
process.exit(bad ? 1 : 0);
