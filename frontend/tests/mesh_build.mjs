// frontend/tests/mesh_build.mjs - MESH.build with a stubbed fetch, no WebGL (geometry and scene graph only).
// Run: rolldown tests/mesh_build.mjs --file /tmp/friday-mesh-build.mjs --platform node && node /tmp/friday-mesh-build.mjs
import assert from "node:assert/strict";
import * as THREE from "three";
import { MESH } from "../src/scene/kinds/mesh.ts";
import { GLTF } from "../src/scene/kinds/media.ts";

const warns = [];
console.warn = (...a) => warns.push(a.join(" "));
console.info = (...a) => warns.push(a.join(" "));

// Z-up slab 10 x 4 x 2 (x, y, z), ASCII STL with two triangles.
const STL = `solid t
facet normal 0 0 1
 outer loop
  vertex 0 0 0
  vertex 10 0 0
  vertex 10 4 2
 endloop
endfacet
facet normal 0 0 1
 outer loop
  vertex 0 0 0
  vertex 10 4 2
  vertex 0 4 2
 endloop
endfacet
endsolid t
`;

function stubFetch(body, status = 200, headers = {}) {
  globalThis.fetch = async () => ({
    ok: status === 200,
    status,
    headers: { get: (k) => headers[k.toLowerCase()] ?? null },
    arrayBuffer: async () => new TextEncoder().encode(body).buffer,
  });
}
const attach = (holder) => new THREE.Scene().add(holder);
const settle = () => new Promise((r) => setTimeout(r, 50));
const boxOf = (n) => new THREE.Box3().setFromObject(n);

// 1. success: placeholder replaced by the fitted, centred, Y-up model
stubFetch(STL);
let holder = MESH.build({ id: "m1", kind: "mesh", url: "/asset-models/a.stl", fit: 4 });
attach(holder);
assert.equal(holder.children.length, 1, "placeholder box while loading");
assert.equal(holder.children[0].isLineSegments, true);
await settle();
assert.equal(holder.children.length, 1);
holder.updateMatrixWorld(true);
const b = boxOf(holder);
const size = b.getSize(new THREE.Vector3());
assert.ok(Math.abs(Math.max(size.x, size.y, size.z) - 4) < 1e-6, `largest dimension is fit, got ${size.toArray()}`);
assert.ok(size.y > 0.3 && size.y < size.x, "Z-up input: the 2-unit Z extent becomes height (Y), 4 deep Y becomes Z");
const near = (a, b) => a.every((v, i) => Math.abs(v - b[i]) < 1e-6);
assert.ok(near(size.toArray(), [4, 0.8, 1.6]), `Z-up slab (10,4,2) fit 4 -> (4, 0.8, 1.6), got ${size.toArray()}`);
assert.ok(b.getCenter(new THREE.Vector3()).length() < 1e-6, "centred on the origin");
let mesh;
holder.traverse((n) => n.isMesh && (mesh = n));
assert.equal(mesh.material.side, THREE.DoubleSide);
assert.equal(mesh.material.color.getHexString(), "4fd8ff");

// 2. explicit colour, up=y, opacity and wire
stubFetch(STL);
holder = MESH.build({ id: "m2", kind: "mesh", url: "/x.stl", fit: 2, up: "y", color: "#ff0000", opacity: 0.5, wire: true });
attach(holder);
await settle();
holder.traverse((n) => n.isMesh && (mesh = n));
assert.equal(mesh.material.color.getHexString(), "ff0000");
assert.equal(mesh.material.opacity, 0.5);
assert.equal(mesh.material.wireframe, true);
holder.updateMatrixWorld(true);
const size2 = boxOf(holder).getSize(new THREE.Vector3()).toArray();
assert.ok(near(size2, [2, 0.8, 0.4]), `up=y keeps axes: (10,4,2) fit 2 -> (2, 0.8, 0.4), got ${size2}`);

// 3. failures: HTTP error, oversize header, unknown format, garbage content
for (const [label, setup, o] of [
  ["http", () => stubFetch("", 404), { url: "/a.stl" }],
  ["size", () => stubFetch(STL, 200, { "content-length": String(60 * 1024 * 1024) }), { url: "/a.stl" }],
  ["format", () => stubFetch(STL), { url: "/a.fbx" }],
  ["empty", () => stubFetch("solid x\nendsolid x\n"), { url: "/a.stl" }],
]) {
  setup();
  warns.length = 0;
  holder = MESH.build({ id: label, kind: "mesh", fit: 2, ...o });
  attach(holder);
  await settle();
  assert.equal(holder.children.length, 1, label);
  assert.equal(holder.children[0].material.color.getHex(), 0xff4444, `${label}: red failure box`);
  assert.ok(warns.some((w) => w.includes(label)), `${label}: console warning`);
}

// 4. removed before the load finishes: nothing is added and nothing throws
stubFetch(STL);
holder = MESH.build({ id: "gone", kind: "mesh", url: "/a.stl" });
await settle();
assert.equal(holder.children.length, 1);
assert.equal(holder.children[0].material.color.getHex(), 0x4fd8ff, "detached holder keeps its placeholder");

// 5. glTF failure fallback
globalThis.fetch = async () => ({ ok: false, status: 404, headers: { get: () => null }, arrayBuffer: async () => new ArrayBuffer(0) });
warns.length = 0;
holder = GLTF.build({ id: "g1", kind: "gltf", url: "http://localhost/missing.glb", fit: 2 });
await settle();
assert.ok(warns.some((w) => w.includes("g1")), "gltf warning");
assert.equal(holder.children.length, 1);
assert.equal(holder.children[0].material.color.getHex(), 0xff4444);

console.log("mesh_build ok");
