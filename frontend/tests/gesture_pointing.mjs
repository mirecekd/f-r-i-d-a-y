// frontend/tests/gesture_pointing.mjs - mapper part for point / select (no DOM) - node --experimental-strip-types tests/gesture_pointing.mjs
import { Pointing } from "../src/gesture/pointing.ts";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };

let hit = "box1", picks = 0, now = 0;
const sent = [], calls = [];
const sel = { ids: [], set(ids) { this.ids = ids; calls.push("set"); }, onChange: (ids) => sent.push(ids) };
const cursor = { move: (x, y, p) => calls.push(`move ${x.toFixed(1)}`), hover: (id) => calls.push(`hover ${id}`), pulse: () => calls.push("pulse"), hide: () => calls.push("hide") };
const p = new Pointing({ player: { pickAt: () => (picks++, hit), selection: sel }, cursor }, () => now);

p.point({ type: "point", value: 1, anchor: { x: 0.5, y: 0.5 }, progress: 0.3 });
now = 40;
p.point({ type: "point", value: 1, anchor: { x: 0.5, y: 0.5 } });
check("hover pick is throttled to every 80 ms", picks === 1);
now = 100;
p.point({ type: "point", value: 1, anchor: { x: 0.5, y: 0.5 } });
check("pick again after 80 ms", picks === 2 && calls.includes("hover box1"));
p.select({ type: "select", value: 2, anchor: { x: 0.5, y: 0.5 } });
check("select sets the selection and notifies like a click", sel.ids[0] === "box1" && sent.length === 1 && sent[0][0] === "box1");
hit = undefined;
p.select({ type: "select", value: 1, anchor: { x: 0.1, y: 0.1 } });
check("select on empty space clears the selection", sel.ids.length === 0 && sent.length === 2 && sent[1].length === 0);
check("select pulses the cursor", calls.filter((c) => c === "pulse").length === 2);
p.unpoint();
check("unpoint hides the cursor", calls[calls.length - 1] === "hide");
console.log(bad ? `${bad} FAILED` : "all ok");
process.exit(bad ? 1 : 0);
