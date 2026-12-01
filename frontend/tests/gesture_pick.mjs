// frontend/tests/gesture_pick.mjs - which object a pinch holds: selection first, pick under the fingers second - node --experimental-strip-types tests/gesture_pick.mjs
import { pickHeld, SELECT_GUARD_MS } from "../src/gesture/pick_logic.ts";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };

const objs = { a: {}, b: {}, kid: { parent: "a" }, "ws:ring": {}, lnk: { kind: "link" } };
const q = (o = {}) => ({
  selection: [], underPinch: undefined, sinceSelectMs: Infinity,
  exists: (id) => id in objs, parentOf: (id) => objs[id]?.parent, kindOf: (id) => objs[id]?.kind, ...o,
});

check("single selection wins over the pick under the fingers", pickHeld(q({ selection: ["a"], underPinch: "b" })).id === "a");
check("single selection holds over empty space", pickHeld(q({ selection: ["a"] })).id === "a");
check("single selection reports fromSelection", pickHeld(q({ selection: ["a"], underPinch: "b" })).fromSelection === true);
check("empty selection falls back to the pick", pickHeld(q({ underPinch: "b" })).id === "b");
check("empty selection and empty pick = nothing (camera pans)", pickHeld(q()).id === undefined);
check("several selected ids fall back to the pick", pickHeld(q({ selection: ["a", "b"], underPinch: "b" })).id === "b" && !pickHeld(q({ selection: ["a", "b"], underPinch: "b" })).fromSelection);
check("selected id that no longer exists falls back to the pick", pickHeld(q({ selection: ["gone"], underPinch: "b" })).id === "b");
check("child id maps to its top-level ancestor", pickHeld(q({ selection: ["kid"], underPinch: "b" })).id === "a");
check("ws: id selected: nothing is held, the pick under the fingers is ignored", pickHeld(q({ selection: ["ws:ring"], underPinch: "b" })).id === undefined);
check("link selected: nothing is held", pickHeld(q({ selection: ["lnk"], underPinch: "b" })).id === undefined);
check("pinch within the guard after a select picks nothing", pickHeld(q({ underPinch: "b", sinceSelectMs: SELECT_GUARD_MS - 1 })).id === undefined);
check("pinch at the guard limit picks again", pickHeld(q({ underPinch: "b", sinceSelectMs: SELECT_GUARD_MS })).id === "b");
check("guard keeps the fresh single selection (it is the held one)", pickHeld(q({ selection: ["a"], underPinch: "b", sinceSelectMs: 10 })).id === "a");
check("the guard is 300 ms", SELECT_GUARD_MS === 300);
if (bad) { console.log(`${bad} pick check(s) failed`); process.exit(1); }
console.log("gesture pick ok");
