// frontend/tests/gesture_pointer.mjs - pointer state machine (point / unpoint / select) - node --experimental-strip-types tests/gesture_pointer.mjs
import { GestureLogic } from "../src/gesture/logic.ts";
import { pointerTuning } from "../src/gesture/pointer.ts";
import { hand, pinchAt, pointAt, run, seeded, types } from "./gesture_gen.mjs";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };
const fresh = () => { pointerTuning.dwell = true; return { logic: new GestureLogic(), clock: { t: 1000 } }; };
const count = (ev, t) => ev.filter((e) => e.type === t).length;
/** run() but returns [time since start, event] pairs. */
function timed(logic, clock, n, make) {
  const t0 = clock.t, out = [];
  for (let i = 0; i < n; i++) { clock.t += 33; for (const e of logic.feed({ t: clock.t, hands: make(i) })) out.push({ ms: clock.t - t0, e }); }
  return out;
}

{ // still pointing: cursor appears, dwell selects at about 800 ms
  const { logic, clock } = fresh();
  const ev = timed(logic, clock, 60, () => [pointAt([0.5, 0.45])]);
  const sel = ev.filter((x) => x.e.type === "select");
  const pts = ev.filter((x) => x.e.type === "point");
  check("point events appear", pts.length > 20 && pts[0].e.value === 1);
  check("cursor at the zone centre", Math.abs(pts[pts.length - 1].e.anchor.x - 0.5) < 0.06, `x=${pts[pts.length - 1].e.anchor.x.toFixed(3)}`);
  check("dwell selects exactly once", sel.length === 1 && sel[0].e.value === 2, `n=${sel.length}`);
  const first = pts[0].ms;
  check("dwell select at about 800 ms after the cursor appears", sel[0].ms - first >= 700 && sel[0].ms - first <= 1000, `${sel[0].ms - first} ms`);
  check("dwell progress rises toward 1", Math.max(...pts.map((x) => x.e.progress)) > 0.9);
}
{ // jitter does not cancel the dwell
  const { logic, clock } = fresh();
  const rnd = seeded(5);
  const ev = run(logic, clock, 60, () => [pointAt([0.5 + (rnd() - 0.5) * 0.006, 0.45 + (rnd() - 0.5) * 0.006])]);
  check("jittering finger still dwell-selects once", count(ev, "select") === 1);
}
{ // moving finger does not select
  const { logic, clock } = fresh();
  const ev = run(logic, clock, 60, (i) => [pointAt([0.3 + i * 0.006, 0.45])]);
  check("moving finger never selects", count(ev, "select") === 0);
}
{ // dwell off
  const { logic, clock } = fresh();
  pointerTuning.dwell = false;
  const ev = run(logic, clock, 60, () => [pointAt([0.5, 0.45])]);
  pointerTuning.dwell = true;
  check("dwell off: no select by waiting", count(ev, "select") === 0);
}
{ // moving a pointing hand quickly toward the camera (palm grows 60 percent in 300 ms) must not select
  const { logic, clock } = fresh();
  run(logic, clock, 15, () => [pointAt([0.5, 0.45])]);
  const ev = run(logic, clock, 10, (i) => [pointAt([0.5, 0.45], { size: 1 + 0.06 * (i + 1) })]);
  check("a push toward the camera does not select", count(ev, "select") === 0, `n=${count(ev, "select")}`);
}
{ // slow drift of the palm size (walking closer) is not a selection either
  const { logic, clock } = fresh();
  const ev = run(logic, clock, 20, (i) => [pointAt([0.5, 0.45], { size: 1 + i * 0.004 })]);
  check("slow approach does not select inside the dwell time", count(ev, "select") === 0);
}
{ // leaving the view ends pointing after the 500 ms dropout window
  const { logic, clock } = fresh();
  run(logic, clock, 15, () => [pointAt([0.5, 0.45])]);
  let ev = run(logic, clock, 5, () => []);
  check("brief dropout keeps pointing", count(ev, "unpoint") === 0);
  ev = run(logic, clock, 14, () => []);
  check("leaving the view ends pointing once", count(ev, "unpoint") === 1);
}
{ // changing to open palm ends pointing; no select after
  const { logic, clock } = fresh();
  run(logic, clock, 15, () => [pointAt([0.5, 0.45])]);
  const ev = run(logic, clock, 20, () => [hand([0.5, 0.7], "open")]);
  check("pose change ends pointing", count(ev, "unpoint") === 1 && count(ev, "select") === 0);
}
{ // a grab does not start while pointing; pinch right after pointing is ignored for 200 ms
  const { logic, clock } = fresh();
  let ev = run(logic, clock, 15, () => [pointAt([0.5, 0.45])]);
  check("no grab while pointing", count(ev, "grab") === 0);
  ev = run(logic, clock, 3, () => [pinchAt([0.5, 0.5], { gap: 0.2 })]);
  check("pinch within 200 ms of the point pose does not grab", count(ev, "grab") === 0);
  ev = run(logic, clock, 15, () => [pinchAt([0.5, 0.5], { gap: 0.2 })]);
  check("a held pinch grabs afterwards", count(ev, "grab") === 1);
  const ev2 = run(logic, clock, 5, () => [pinchAt([0.5, 0.5], { gap: 0.2 }), pointAt([0.2, 0.5], { label: "Right" })]);
  check("no select or point while a grab runs", count(ev2, "point") === 0 && count(ev2, "select") === 0);
}
{ // a pinch and a point appearing together: pointing owns the frame, no grab starts
  const { logic, clock } = fresh();
  const ev = run(logic, clock, 15, () => [pinchAt([0.3, 0.5], { gap: 0.2 }), pointAt([0.7, 0.5], { label: "Right" })]);
  check("simultaneous pinch + point: point wins, no grab", count(ev, "grab") === 0 && count(ev, "point") > 0, types(ev).slice(0, 4).join(","));
}
console.log(bad ? `${bad} FAILED` : "all ok");
process.exit(bad ? 1 : 0);
