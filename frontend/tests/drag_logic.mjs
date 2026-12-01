// frontend/tests/drag_logic.mjs - node --experimental-strip-types tests/drag_logic.mjs
import { DRAG_START_PX, MAX_COORD, clampPos, dragPosition, dragStarted, dragTargetId, round3, shouldStartDrag, worldPerPixel } from "../src/scene/drag_logic.ts";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? `  ${extra}` : ""}`); if (!ok) bad++; };
const near = (a, b, e = 1e-9) => a.every((v, i) => Math.abs(v - b[i]) < e);
const none = { altKey: false, ctrlKey: false, metaKey: false };

// threshold: 6 px, strictly greater
check("threshold constant", DRAG_START_PX === 6);
check("no drag at 6 px", !dragStarted(10, 10, 16, 10));
check("drag above 6 px", dragStarted(10, 10, 16.1, 10));
check("threshold is euclidean", !dragStarted(0, 0, 4, 4) && dragStarted(0, 0, 5, 5));

// plane maths: unrotated camera, right=x, up=y
check("right 100 px = +x", near(dragPosition([0, 0], [100, 0], [1, 2, 3], [1, 0, 0], [0, 1, 0], 0.01), [2, 2, 3]));
check("down 100 px = -y", near(dragPosition([0, 0], [0, 100], [1, 2, 3], [1, 0, 0], [0, 1, 0], 0.01), [1, 1, 3]));
// camera yawed 90 degrees: right = -z, up = y -> moving right on screen moves toward -z, x untouched
check("yawed camera", near(dragPosition([0, 0], [50, -50], [0, 0, 0], [0, 0, -1], [0, 1, 0], 0.02), [0, 1, -1]));
// camera looking down (pitched -90): right = x, up = -z (screen up = world -z)
check("pitched camera", near(dragPosition([5, 5], [5, 25], [0, 0, 0], [1, 0, 0], [0, 0, -1], 0.1), [0, 0, 2]));
check("no motion = same pos", near(dragPosition([7, 7], [7, 7], [1, 2, 3], [0.6, 0, -0.8], [0, 1, 0], 0.5), [1, 2, 3]));
check("movement is perpendicular to view axis", (() => { const r = [0.6, 0, -0.8], u = [0, 1, 0], f = [0.8, 0, 0.6]; const p = dragPosition([0, 0], [30, -40], [0, 0, 0], r, u, 0.05); return Math.abs(p[0] * f[0] + p[1] * f[1] + p[2] * f[2]) < 1e-9; })());

// pixel size: fov 90 at depth 5 over 1000 px -> 10 world units / 1000 px
check("worldPerPixel", Math.abs(worldPerPixel(5, 90, 1000) - 0.01) < 1e-12);
check("worldPerPixel depth guard", worldPerPixel(-3, 50, 800) > 0);

// clamp
check("clamp keeps |v| < 1000", clampPos([5000, -5000, 3]).every((v) => Math.abs(v) < MAX_COORD) && clampPos([5000, -5000, 3])[2] === 3);
check("clamp NaN", near(clampPos([NaN, Infinity, 1]), [0, 0, 1]) || clampPos([NaN, Infinity, 1])[1] < MAX_COORD);
check("drag result is clamped", dragPosition([0, 0], [1e9, 0], [0, 0, 0], [1, 0, 0], [0, 1, 0], 1)[0] < MAX_COORD);
check("round3", near(round3([1.23456, -0.0004, 2]), [1.235, 0, 2]));

// shouldStartDrag matrix
check("mouse left", shouldStartDrag("a", 0, "mouse", none));
check("mouse middle", !shouldStartDrag("a", 1, "mouse", none));
check("mouse right", !shouldStartDrag("a", 2, "mouse", none));
check("touch", shouldStartDrag("a", 0, "touch", none));
check("pen", shouldStartDrag("a", 0, "pen", none));
check("unknown pointer type", !shouldStartDrag("a", 0, "gamepad", none));
check("alt", !shouldStartDrag("a", 0, "mouse", { ...none, altKey: true }));
check("ctrl", !shouldStartDrag("a", 0, "mouse", { ...none, ctrlKey: true }));
check("meta", !shouldStartDrag("a", 0, "mouse", { ...none, metaKey: true }));
check("empty space", !shouldStartDrag(undefined, 0, "mouse", none));
check("ws: id", !shouldStartDrag("ws:ring", 0, "mouse", none));

// target rules
const parents = { kid: "grp", grp: "top", top: undefined, loopA: "loopB", loopB: "loopA", wsKid: "ws:stage", "ws:stage": undefined, under: "ws:x" };
const kinds = { ln: "link", top: "box", lone: "box" };
const parentOf = (id) => parents[id];
const kindOf = (id) => kinds[id];
check("plain object moves itself", dragTargetId("lone", parentOf, kindOf) === "lone");
check("child moves top-level ancestor", dragTargetId("kid", parentOf, kindOf) === "top");
check("link never moves", dragTargetId("ln", parentOf, kindOf) === undefined);
check("ws: never moves", dragTargetId("ws:ring", parentOf, kindOf) === undefined);
check("child of ws: stage never moves", dragTargetId("wsKid", parentOf, kindOf) === undefined);
check("parent cycle is refused", dragTargetId("loopA", parentOf, kindOf) === undefined);

console.log(bad ? `${bad} FAILED` : "all passed");
process.exit(bad ? 1 : 0);
