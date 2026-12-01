// frontend/tests/reticle_logic.mjs - hand reticle position, state, hold, fade and ids - node --experimental-strip-types tests/reticle_logic.mjs
import { GestureLogic } from "../src/gesture/logic.ts";
import { pointerTuning } from "../src/gesture/pointer.ts";
import { ReticleTracker, HOLD_MS, GONE_MS } from "../src/gesture/reticle_logic.ts";
import { mapToScreen } from "../src/gesture/zone.ts";
import { hand, pinchAt, pointAt, STEP_MS } from "./gesture_gen.mjs";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };
const fresh = () => { pointerTuning.dwell = false; return { logic: new GestureLogic(), rt: new ReticleTracker(), clock: { t: 1000 } }; };
/** One frame through the real gesture logic, then the reticle tracker; returns the reticles. */
const step = (s, hands) => { s.clock.t += STEP_MS; s.logic.feed({ t: s.clock.t, hands }); return s.rt.reticleFor(s.logic.hands, s.clock.t); };
const steps = (s, n, make) => { let r = []; for (let i = 0; i < n; i++) r = step(s, make(i)); return r; };
const near = (a, b, tol = 0.03) => Math.abs(a - b) < tol;

// x of a hand whose camera-space anchor is cx appears mirrored: screen x follows 1 - cx through the zone
const expect = (cam) => mapToScreen({ x: 1 - cam[0], y: cam[1] });
for (const [name, make, state, cam] of [
  ["open", () => hand([0.5, 0.7], "open"), "seen", [0.5, 0.7 - 0.08]],
  ["other", () => hand([0.5, 0.7], "other"), "seen", [0.5, 0.7 - 0.08]],
  ["fist", () => hand([0.5, 0.7], "fist"), "fist", [0.5, 0.7 - 0.08]],
  ["point", () => pointAt([0.3, 0.4]), "point", [0.3, 0.4]],
  ["pinch", () => pinchAt([0.6, 0.5]), "pinch", [0.6, 0.5]],
]) {
  const s = fresh();
  const r = steps(s, 12, () => [make()]);
  const e = expect(cam);
  check(`${name}: one reticle, state ${state}`, r.length === 1 && r[0].state === state, `state=${r[0]?.state}`);
  check(`${name}: at the mapped, mirrored anchor`, r.length === 1 && near(r[0].x, e.x) && near(r[0].y, e.y), `got ${r[0]?.x.toFixed(3)},${r[0]?.y.toFixed(3)} want ${e.x.toFixed(3)},${e.y.toFixed(3)}`);
}
{ // mirrored x: a hand moving to the camera's right goes to the screen's left
  const s = fresh();
  const left = steps(s, 12, () => [hand([0.3, 0.7], "open")])[0].x;
  const s2 = fresh();
  const right = steps(s2, 12, () => [hand([0.7, 0.7], "open")])[0].x;
  check("mirrored x: camera x 0.7 is left of camera x 0.3 on screen", right < left, `${left.toFixed(2)} vs ${right.toFixed(2)}`);
}
{ // 200 ms dropout: reticle keeps its state at full opacity; no blink
  const s = fresh();
  steps(s, 12, () => [pointAt([0.4, 0.4])]);
  const r = steps(s, 6, () => []); // 6 x 33 = 198 ms
  check("hold through a 200 ms dropout: still `point` and opaque", r.length === 1 && r[0].state === "point" && r[0].opacity === 1, `state=${r[0]?.state} op=${r[0]?.opacity}`);
  const back = steps(s, 3, () => [pointAt([0.4, 0.4])]);
  check("hand back: same id, no second reticle", back.length === 1 && back[0].id === r[0].id && back[0].state === "point");
}
{ // lost between 250 and 600 ms, fading; gone after 600 ms
  const s = fresh();
  steps(s, 12, () => [hand([0.5, 0.7], "open")]);
  const seenAt = s.clock.t;
  let r = [];
  while (s.clock.t - seenAt < HOLD_MS + 100) r = step(s, []);
  check("after 350 ms: lost, translucent", r.length === 1 && r[0].state === "lost" && r[0].opacity > 0 && r[0].opacity < 0.4, `op=${r[0]?.opacity.toFixed(2)}`);
  const x0 = r[0].x;
  while (s.clock.t - seenAt <= GONE_MS - 40) r = step(s, []);
  check("lost reticle keeps the last position and fades further", r.length === 1 && r[0].x === x0 && r[0].opacity < 0.1);
  while (s.clock.t - seenAt <= GONE_MS + 40) r = step(s, []);
  check("gone after 600 ms", r.length === 0);
}
{ // two hands
  const s = fresh();
  const mk = () => [hand([0.3, 0.7], "open", { label: "Left" }), hand([0.7, 0.7], "open")];
  const r = steps(s, 12, mk);
  check("two hands: two reticles with ids 0 and 1", r.length === 2 && r[0].id === 0 && r[1].id === 1);
  const first = r.map((q) => [q.id, q.x.toFixed(2)].join("@"));
  const r2 = steps(s, 15, mk);
  check("ids stay stable", r2.map((q) => [q.id, q.x.toFixed(2)].join("@")).join() === first.join());
  const r3 = steps(s, 3, () => [hand([0.7, 0.7], "open")]);
  check("one hand drops: its reticle holds, the other keeps its id", r3.length === 2 && r3.map((q) => q.id).join() === "0,1");
  const r4 = steps(s, 20, () => [hand([0.7, 0.7], "open")]);
  check("after the loss only the remaining hand is drawn", r4.length === 1);
  const rx = r4[0].id;
  const r5 = steps(s, 12, () => [hand([0.7, 0.7], "open"), hand([0.3, 0.7], "fist", { label: "Left" })]);
  check("a hand returning gets the free id, the other id is unchanged", r5.length === 2 && r5.find((q) => q.state === "seen").id === rx && r5.map((q) => q.id).sort().join() === "0,1");
}
{ // pose changes switch the state at once
  const s = fresh();
  steps(s, 12, () => [hand([0.5, 0.7], "open")]);
  const r = steps(s, 8, () => [hand([0.5, 0.7], "fist")]);
  check("open to fist changes the state", r[0].state === "fist");
}
{ // the smoothing follows a moving hand with little lag
  const s = fresh();
  let r = [];
  for (let i = 0; i < 30; i++) r = step(s, [hand([0.4 + i * 0.005, 0.7], "open")]);
  const want = expect([0.4 + 29 * 0.005, 0.62]);
  check("moving hand: lag below 0.05 of the screen", Math.abs(r[0].x - want.x) < 0.05, `dx=${(r[0].x - want.x).toFixed(3)}`);
}
if (bad) { console.log(`${bad} failed`); process.exit(1); }
console.log("reticle logic: all ok");
