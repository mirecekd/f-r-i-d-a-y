// frontend/tests/gesture_pair.mjs - flatten (held flat pair) vs camera (moving pair), stop and wave on synthetic hands - node --experimental-strip-types tests/gesture_pair.mjs
import { pairTuning } from "../src/gesture/openpair.ts";
import { GestureLogic } from "../src/gesture/logic.ts";
import { bendFinger, hand, lerp, run } from "./gesture_gen.mjs";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };
const fresh = () => ({ logic: new GestureLogic(), clock: { t: 1000 } });
const count = (ev, t) => ev.filter((e) => e.type === t).length;
const pair = (half, y = 0.7, type = "open") => [hand([0.5 - half, y], type, { label: "Right" }), hand([0.5 + half, y], type, { label: "Left" })];

{ // two flat open hands apart, still: nothing for 0.5 s, then flatten
  const { logic, clock } = fresh();
  pairTuning.flatten = true;
  let ev = run(logic, clock, 30, () => pair(0.3)); // ~1 s
  check("flat pair < 1.2 s: no flatten, no camera", count(ev, "flatten") === 0 && count(ev, "grab") === 0);
  ev = run(logic, clock, 40, () => pair(0.3));
  check("flat pair held: flatten starts (value 0..1)", ev.some((e) => e.type === "flatten" && e.value >= 0) && count(ev, "grab") === 0);
  ev = run(logic, clock, 8, () => pair(0.1));
  check("hands together release the flatten", ev.filter((e) => e.type === "flatten").pop()?.value === 0);
  ev = run(logic, clock, 60, () => pair(0.1));
  check("no immediate re-flatten when the hands stay together", count(ev, "flatten") === 0);
  pairTuning.flatten = false;
}
{ // flatten is off by default: two still flat hands for 3 s do nothing
  const { logic, clock } = fresh();
  const ev = run(logic, clock, 90, () => pair(0.3));
  check("flatten flag off by default: still flat pair gives no flatten", count(ev, "flatten") === 0 && count(ev, "grab") === 0);
}
{ // a bent pinky: not flat, held 1.5 s: no flatten
  const { logic, clock } = fresh();
  pairTuning.flatten = true;
  const bent = () => pair(0.3).map((h) => ({ ...h, landmarks: bendFinger(h.landmarks, 17, 130) }));
  const ev = run(logic, clock, 45, bent);
  check("a pinky bent to 130 deg is not a flat hand: no flatten", count(ev, "flatten") === 0);
  pairTuning.flatten = false;
}
{ // moving the pair apart/together = camzoom, rotating = camturn, no flatten (even with the flatten flag on)
  const { logic, clock } = fresh();
  pairTuning.flatten = true;
  run(logic, clock, 8, () => pair(0.15));
  let ev = run(logic, clock, 30, (i) => pair(lerp(0.15, 0.3, i / 29)));
  check("hands moving apart start the camera (grab value 3)", ev.some((e) => e.type === "grab" && e.value === 3) && count(ev, "flatten") === 0);
  const z = ev.filter((e) => e.type === "camzoom").pop();
  check("camzoom ratio grows with the wrist distance (start is taken when the motion is detected, so < 2)", z && z.value > 1.5 && z.value < 2.2, `${z?.value.toFixed(2)}`);
  ev = run(logic, clock, 30, (i) => { const a = lerp(0, 0.5, i / 29); return [hand([0.5 - 0.3 * Math.cos(a), 0.7 - 0.3 * Math.sin(a)], "open", { label: "Right" }), hand([0.5 + 0.3 * Math.cos(a), 0.7 + 0.3 * Math.sin(a)], "open", { label: "Left" })]; });
  const r = ev.filter((e) => e.type === "camturn").pop();
  check("camturn follows the line angle (~0.5 rad)", r && Math.abs(Math.abs(r.value) - 0.5) < 0.15, `${r?.value.toFixed(2)}`);
  check("no scale or rotate events in camera mode", count(ev, "scale") === 0 && count(ev, "rotate") === 0);
  ev = run(logic, clock, 25, () => []);
  check("losing the hands releases the camera session once", count(ev, "release") === 1);
  pairTuning.flatten = false;
}
{ // steering wheel: a flat pair that rotates slowly (a 5 degree jitter in 1.2 s is still, 40 degrees is a turn); flag on, camera still wins
  const { logic, clock } = fresh();
  pairTuning.flatten = true;
  const at = (a) => [hand([0.5 - 0.3 * Math.cos(a), 0.7 - 0.3 * Math.sin(a)], "open", { label: "Right" }), hand([0.5 + 0.3 * Math.cos(a), 0.7 + 0.3 * Math.sin(a)], "open", { label: "Left" })];
  const ev = run(logic, clock, 120, (i) => at(Math.sin(i / 20) * 0.7));
  check("flag on, rotating flat pair: camturn events, no flatten", count(ev, "camturn") > 5 && count(ev, "flatten") === 0, `turn ${count(ev, "camturn")} flatten ${count(ev, "flatten")}`);
  pairTuning.flatten = false;
}
{ // a pinch pair keeps scale and rotate
  const { logic, clock } = fresh();
  run(logic, clock, 8, () => pair(0.15, 0.6, "pinch"));
  const ev = run(logic, clock, 20, (i) => pair(lerp(0.15, 0.25, i / 19), 0.6, "pinch"));
  check("pinching pair still scales", count(ev, "scale") > 0 && count(ev, "camzoom") === 0);
}
{ // wave: one open hand swings 0.5 widths four times in 2 s
  const { logic, clock } = fresh();
  let ev = run(logic, clock, 70, (i) => [hand([0.5 + 0.28 * Math.sin((i * 0.033 * 2 * Math.PI) / 0.9), 0.7], "open")]);
  const w = ev.filter((e) => e.type === "wave");
  check("a waving open hand emits wave (at least 2)", w.length >= 2, `${w.length}`);
  check("wave carries direction +-1 and amplitude >= 0.25", w.every((e) => Math.abs(e.value) === 1 && e.amplitude >= 0.25));
  ev = run(logic, clock, 40, () => [hand([0.5, 0.7], "open")]);
  check("no wave from a still hand", count(ev, "wave") === 0);
}
{ // sparse wave: 40 percent of the frames dropped (seeded), single dropouts and a 300 ms gap
  const { logic, clock } = fresh();
  const lost = (i) => (i >= 20 && i < 29) || (i * 7919 + 13) % 100 < 40;
  const ev = run(logic, clock, 70, (i) => (lost(i) ? [] : [hand([0.5 + 0.28 * Math.sin((i * 0.033 * 2 * Math.PI) / 0.9), 0.7], "open")]));
  check("wave survives 40 percent dropped frames", count(ev, "wave") >= 1, `${count(ev, "wave")}`);
  const f2 = fresh();
  const still = run(f2.logic, f2.clock, 80, (i) => (lost(i) ? [] : [hand([0.5, 0.7], "open")]));
  check("a still hand with dropouts does not wave", count(still, "wave") === 0);
}
{ // slow drift and small jitter are no wave; pointing or pinching never waves
  let { logic, clock } = fresh();
  let ev = run(logic, clock, 120, (i) => [hand([0.3 + 0.4 * Math.abs(((i % 120) / 60) - 1), 0.7], "open")]);
  check("a single slow sweep with one reversal is no wave", count(ev, "wave") === 0);
  ({ logic, clock } = fresh());
  ev = run(logic, clock, 70, (i) => [hand([0.5 + 0.28 * Math.sin((i * 0.033 * 2 * Math.PI) / 0.9), 0.7], "point")]);
  check("a pointing hand never waves", count(ev, "wave") === 0);
  ({ logic, clock } = fresh());
  ev = run(logic, clock, 70, (i) => [hand([0.5 + 0.02 * Math.sin(i), 0.7], "open")]);
  check("small jitter is no wave", count(ev, "wave") === 0);
}
if (bad) { console.log(`${bad} gesture test(s) failed`); process.exit(1); }
console.log("gesture pair ok");
