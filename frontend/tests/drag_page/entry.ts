// frontend/tests/drag_page/entry.ts - real ScenePlayer, Selection raycast, OrbitControls and ObjectDrag on a canvas without a renderer.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { ScenePlayer } from "../../src/scene/player";
import { ObjectDrag } from "../../src/scene/drag";

const w = window as any;
const canvas = document.getElementById("stage") as HTMLCanvasElement;
const camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, 0.1, 200);
camera.position.set(0, 0, 9);
const controls = new OrbitControls(camera, canvas);
const player = new ScenePlayer(() => {});
const scene = new THREE.Scene();
scene.add(player.root);
player.attachPicking(canvas, camera);
player.apply([
  { op: "add", obj: { id: "a", kind: "box", pos: [0, 0, 0], size: [2, 2, 2] } },
  { op: "add", obj: { id: "ws:ring", kind: "box", pos: [4, 0, 0], size: [2, 2, 2] } },
]);
w.sent = [];
w.selected = [];
player.onSelect = (ids) => w.selected.push(ids);
new ObjectDrag(canvas, camera, controls, player as never, (m) => w.sent.push(m));
const loop = (t: number): void => {
  camera.updateMatrixWorld(true);
  scene.updateMatrixWorld(true);
  controls.update();
  player.tick(t / 1000);
  requestAnimationFrame(loop);
};
requestAnimationFrame(loop);
w.px = (id: string): [number, number] => {
  const v = player.entries.get(id)!.node.getWorldPosition(new THREE.Vector3()).project(camera);
  return [((v.x + 1) / 2) * innerWidth, ((1 - v.y) / 2) * innerHeight];
};
w.pos = (id: string) => player.entries.get(id)!.pos.toArray();
w.controls = controls;
w.camPos = () => camera.position.toArray().map((v) => Math.round(v * 1e4) / 1e4);
w.player = player;
