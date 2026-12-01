// frontend/tests/gesture_mapper.mjs - camera moves behind camzoom, camturn and wave (mapper.ts itself needs a bundler, not strip-only node) - node --experimental-strip-types tests/gesture_mapper.mjs
import * as THREE from "three";
import { dolly, orbit, snapshot } from "../src/gesture/cammove.ts";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };

const camera = new THREE.PerspectiveCamera(50, 1.5);
camera.position.set(0, 0, 10);
const controls = { target: new THREE.Vector3() };
const rig = { camera, controls };
let clock = 0;
const start = snapshot(rig);
dolly(rig, start, 2);
check("camzoom 2 (the mapper calls dolly) halves the camera distance", Math.abs(camera.position.distanceTo(controls.target) - 5) < 1e-6);
orbit(rig, start, Math.PI / 2);
check("camturn (the mapper calls orbit) turns about the vertical axis, y unchanged", Math.abs(camera.position.y) < 1e-6 && Math.abs(camera.position.x) > 1);

camera.position.set(0, 0, 10);
const queue = [];
const { WaveTween, WAVE_ORBIT_DEG, WAVE_TWEEN_MS } = await import("../src/gesture/wavetween.ts");
const tw = new WaveTween(rig, () => clock, (cb) => queue.push(cb));
clock = 0;
tw.start(1);
while (queue.length) { clock += 100; queue.shift()(clock); }
const ang = Math.atan2(camera.position.x, camera.position.z);
check("a wave stroke orbits by 25 degrees after the tween", Math.abs(Math.abs(ang) - (WAVE_ORBIT_DEG * Math.PI) / 180) < 1e-6 && clock >= WAVE_TWEEN_MS, `${(ang * 180 / Math.PI).toFixed(1)}`);
camera.position.set(0, 0, 10);
tw.start(1);
tw.start(-1);
while (queue.length) { clock += 100; queue.shift()(clock); }
const ang2 = Math.atan2(camera.position.x, camera.position.z);
check("opposite stroke goes the other way; a new stroke replaces the running one", Math.sign(ang2) === -Math.sign(ang));
if (bad) { console.log(`${bad} mapper check(s) failed`); process.exit(1); }
console.log("gesture mapper ok");
