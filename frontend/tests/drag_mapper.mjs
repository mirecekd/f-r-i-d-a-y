// frontend/tests/drag_mapper.mjs - a hand grab sends one scene_move on release - npm run test:drag (bundles first: the mapper imports extensionless modules)
import * as THREE from "three";
import { GestureMapper } from "../src/gesture/mapper.ts";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? `  ${extra}` : ""}`); if (!ok) bad++; };

const camera = new THREE.PerspectiveCamera(50, 1.5, 0.1, 200);
camera.position.set(0, 0, 9);
camera.updateMatrixWorld(true);
const mk = (extra = {}) => ({ pos: new THREE.Vector3(), rot: new THREE.Vector3(), scale: new THREE.Vector3(1, 1, 1), node: new THREE.Group(), obj: { kind: "box", ...extra } });
const entries = new Map([["a", mk()], ["kid", mk({ parent: "a" })], ["ws:ring", mk()]]);
let picked = "a";
const sent = [];
const hook = {
  camera, controls: { target: new THREE.Vector3() }, stopEnabled: () => false, views: { close() {} },
  net: { send: (m) => sent.push(m) },
  player: { entries, pickAt: () => picked, apply(ops) { for (const o of ops) if (o.op === "set" && o.props.pos) entries.get(o.id).pos.set(...o.props.pos); }, selection: { ids: [], set() {}, onChange() {} } },
};
const grab = { type: "grab", value: 0, anchor: { x: 0.5, y: 0.5 } };
const move = (x, y) => ({ type: "move", value: 0, anchor: { x: 0.5, y: 0.5 }, delta: { x, y } });
const release = { type: "release", value: 0, anchor: { x: 0.5, y: 0.5 } };

let m = new GestureMapper(hook);
m.handle(grab); m.handle(move(0.1, 0)); m.handle(move(0.1, 0)); m.handle(release);
check("one scene_move after a moved grab", sent.length === 1 && sent[0].t === "scene_move" && sent[0].id === "a");
check("final position has three decimals", sent[0].pos.every((v) => Math.abs(v * 1000 - Math.round(v * 1000)) < 1e-6) && sent[0].pos[0] > 0);
sent.length = 0;
m.handle(grab); m.handle(release);
check("grab without motion sends nothing", sent.length === 0);
entries.get("a").pos.set(0, 0, 0);
m.handle(grab); m.handle(move(0.1, 0)); m.handle({ type: "close", value: 1, anchor: grab.anchor });
check("cancel (close) sends nothing and restores", sent.length === 0 && entries.get("a").pos.length() < 1e-9);
m.handle(release);
check("release after cancel sends nothing", sent.length === 0);
picked = "kid";
m.handle(grab); m.handle(move(0.1, 0)); m.handle(release);
check("child of a group is not reported", sent.length === 0);
picked = "ws:ring";
m.handle(grab); m.handle(move(0.1, 0)); m.handle(release);
check("ws: object is not reported", sent.length === 0);
picked = undefined;
m.handle(grab); m.handle(move(0.1, 0)); m.handle(release);
check("camera pan sends nothing", sent.length === 0);

// selected object wins: pickAt says "b", the selection holds "a"
entries.set("b", mk());
const cursorLog = [];
hook.cursor = { move() {}, hover: (id) => cursorLog.push(id), pulse() {}, hide: () => cursorLog.push("hide") };
let clock = 10_000;
m = new GestureMapper(hook, () => clock);
for (const k of ["a", "b"]) entries.get(k).pos.set(0, 0, 0);
picked = "b";
hook.player.selection.ids = ["a"];
m.handle(grab); m.handle(move(0.1, 0));
check("selected a, pinch over b: a moves, b stays", entries.get("a").pos.x > 0 && entries.get("b").pos.x === 0);
check("the cursor label shows the held id", cursorLog.at(-1) === "a");
hook.player.selection.ids = ["b"]; // selection changes mid-grab
m.handle(move(0.1, 0));
check("held object does not change mid-grab", entries.get("b").pos.x === 0 && entries.get("a").pos.x > 0.1);
sent.length = 0;
m.handle(release);
check("release reports the selected object once", sent.length === 1 && sent[0].id === "a");
check("release hides the label", cursorLog.at(-1) === "hide");
hook.player.selection.ids = [];
entries.get("b").pos.set(0, 0, 0);
m.handle(grab); m.handle(move(0.1, 0)); m.handle(release);
check("empty selection: the pick under the pinch moves", entries.get("b").pos.x > 0);
hook.player.selection.ids = ["a"];
entries.get("b").pos.set(0, 0, 0);
m.handle({ type: "select", value: 2, anchor: { x: 0.5, y: 0.5 } });
hook.player.selection.ids = [];
clock += 100;
m.handle(grab); m.handle(move(0.1, 0)); m.handle(release);
check("pinch 100 ms after a select picks nothing (camera pan)", entries.get("b").pos.x === 0);
clock += 400;
hook.player.selection.ids = [];
m.handle(grab); m.handle(move(0.1, 0)); m.handle(release);
check("pinch 500 ms after a select picks again", entries.get("b").pos.x > 0);
console.log(bad ? `${bad} FAILED` : "all passed");
process.exit(bad ? 1 : 0);
