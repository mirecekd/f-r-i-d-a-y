// frontend/tests/mesh_logic.mjs - pure mesh helpers: node --experimental-strip-types tests/mesh_logic.mjs
import assert from "node:assert/strict";
import {
  formatFromUrl, resolveFormat, defaultUp, resolveUp, upAxisRotation, fitScale,
  triangleBudget, triangleCount, clampOpacity, setFrame, setPosition, lengthAllowed, MAX_MESH_BYTES, TRIANGLE_BUDGET,
} from "../src/scene/kinds/mesh_logic.ts";

assert.equal(formatFromUrl("/asset-models/ab12.stl"), "stl");
assert.equal(formatFromUrl("https://x.org/a/Body.OBJ?dl=1#top"), "obj");
assert.equal(formatFromUrl("/m/skull.ply"), "ply");
assert.equal(formatFromUrl("/m/skull.glb"), null);
assert.equal(formatFromUrl("/m.v2/skull"), null);
assert.equal(formatFromUrl("/m/skull"), null);
assert.equal(formatFromUrl(42), null);
assert.equal(resolveFormat("ply", "/a.stl"), "ply");
assert.equal(resolveFormat(undefined, "/a.stl"), "stl");
assert.equal(resolveFormat("fbx", "/a.obj"), "obj");
assert.equal(resolveFormat(undefined, "/a"), null);

assert.equal(defaultUp("stl"), "z");
assert.equal(defaultUp("ply"), "z");
assert.equal(defaultUp("obj"), "y");
assert.equal(resolveUp("y", "stl"), "y");
assert.equal(resolveUp("x", "obj"), "y");
assert.deepEqual(upAxisRotation("y"), [0, 0, 0]);
// Z-up -> Y-up: rotation about X by -90 deg maps (0,0,1) to (0,1,0).
const [rx] = upAxisRotation("z");
assert.ok(Math.abs(-Math.sin(rx) - 1) < 1e-12 && Math.abs(Math.cos(rx)) < 1e-12);

assert.equal(fitScale([4, 1, 2], 2), 0.5);
assert.equal(fitScale([0.01, 0.02, 0.01], 2), 100);
assert.equal(fitScale([0, 0, 0], 2), 1);
assert.equal(fitScale([NaN, 1, 1], 2), 1);
assert.equal(fitScale([4, 1, 2], undefined), 0.5);
assert.equal(fitScale([4, 1, 2], -3), 0.5);

assert.deepEqual(triangleBudget(1000), { smooth: true, note: null });
assert.deepEqual(triangleBudget(TRIANGLE_BUDGET), { smooth: true, note: null });
const big = triangleBudget(TRIANGLE_BUDGET + 1);
assert.equal(big.smooth, false);
assert.match(big.note, /flat shading/);
assert.equal(triangleBudget(10, 5).smooth, false);
assert.equal(triangleCount(null, 30), 10);
assert.equal(triangleCount(12, 999), 4);

assert.equal(clampOpacity(2), 1);
assert.equal(clampOpacity(-1), 0);
assert.equal(clampOpacity(0.4), 0.4);
assert.equal(clampOpacity("a"), 0.9);
assert.equal(clampOpacity(NaN, 0.5), 0.5);

assert.equal(lengthAllowed(null), true);
assert.equal(lengthAllowed(""), true);
assert.equal(lengthAllowed("1000"), true);
assert.equal(lengthAllowed(String(MAX_MESH_BYTES)), true);
assert.equal(lengthAllowed(String(MAX_MESH_BYTES + 1)), false);
assert.equal(lengthAllowed("abc"), true);

// Set parts: unit > 0 switches off per-model fit; origin is subtracted in source units, then scaled by unit.
assert.deepEqual(setFrame(0.02, [100, 200, 300]), { unit: 0.02, origin: [100, 200, 300] });
assert.deepEqual(setFrame(2, undefined), { unit: 2, origin: [0, 0, 0] });
assert.deepEqual(setFrame(2, [1, 2]), { unit: 2, origin: [0, 0, 0] });
assert.deepEqual(setFrame(2, [1, "a", 3]), { unit: 2, origin: [0, 0, 0] });
assert.equal(setFrame(0, [1, 2, 3]), null);
assert.equal(setFrame(-1, [1, 2, 3]), null);
assert.equal(setFrame("1", [1, 2, 3]), null);
assert.equal(setFrame(undefined, [1, 2, 3]), null);
assert.equal(setFrame(NaN, undefined), null);
assert.deepEqual(setPosition([100, 200, 300]), [-100, -200, -300]);
// Shared scale: two parts of one set with the same unit keep their size ratio (a 300 long bone vs a 150 long one).
{
  const unit = 6 / 400;
  assert.ok(Math.abs((300 * unit) / (150 * unit) - 2) < 1e-12);
  assert.ok(Math.abs(300 * unit - fitScale([10, 10, 400], 6) * 300) < 1e-12);
}

console.log("mesh_logic ok");
