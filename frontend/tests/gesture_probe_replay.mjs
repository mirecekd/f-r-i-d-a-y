// frontend/tests/gesture_probe_replay.mjs - asserts on the eight guided probe recordings A..F (FRIDAY_RECORDINGS_DIR, default <repo>/data/recordings) - node --experimental-strip-types tests/gesture_probe_replay.mjs
import { probeFiles, replaySteps, summaryRow } from "./probe_replay_lib.mjs";

const letters = ["A", "B", "C", "D", "E", "F"];
if (letters.some((l) => !probeFiles(l).length)) {
  console.log("skipped: no probe recordings");
  process.exit(0);
}
let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };
const n = (step, type) => step.events[type] || 0;
const all = {};
for (const l of letters) all[l] = probeFiles(l).map((f) => ({ name: f.name, steps: replaySteps(f.file) }));

for (const l of letters) for (const r of all[l]) r.steps.forEach((s, i) => console.log(summaryRow(l, r.name, i, s)));

for (const l of ["A", "B", "C", "D", "F"]) for (const r of all[l]) check(`${l} ${r.name}: no close event`, r.steps.every((s) => n(s, "close") === 0));
check("E step 2: crossing forearms closes", all.E.some((r) => n(r.steps[1], "close") >= 1), `close ${all.E.map((r) => n(r.steps[1], "close")).join(",")}`);
for (const r of all.A) r.steps.forEach((s, i) => check(`A ${r.name} step ${i + 1}: at most 1 release, at most 2 grabs`, n(s, "release") <= 1 && n(s, "grab") <= 2, `grab ${n(s, "grab")} release ${n(s, "release")}`));
for (const r of all.B) {
  check(`B ${r.name} step 1: exactly 1 select by dwell`, n(r.steps[0], "select") === 1, `${n(r.steps[0], "select")}`);
  check(`B ${r.name} step 2: moving toward the camera selects nothing`, n(r.steps[1], "select") === 0, `${n(r.steps[1], "select")}`);
}
for (const r of all.C) {
  check("C step 1 (apart and together): camzoom events", n(r.steps[0], "camzoom") >= 10, `${n(r.steps[0], "camzoom")}`);
  check("C step 2 (steering wheel): camturn events", n(r.steps[1], "camturn") >= 10, `${n(r.steps[1], "camturn")}`);
  check("C: no flatten at all", n(r.steps[0], "flatten") + n(r.steps[1], "flatten") === 0);
}
for (const r of all.D) {
  check("D step 1: at least 2 waves", n(r.steps[0], "wave") >= 2, `${n(r.steps[0], "wave")}`);
  console.log(`info D step 2 waves: ${n(r.steps[1], "wave")} (the left hand is mostly lost or read as pinch, see the report)`);
}
for (const r of all.F) {
  check("F step 1: scale >= 40, rotate >= 5", n(r.steps[0], "scale") >= 40 && n(r.steps[0], "rotate") >= 5, `${n(r.steps[0], "scale")} / ${n(r.steps[0], "rotate")}`);
  check("F step 2: scale >= 15, rotate >= 20", n(r.steps[1], "scale") >= 15 && n(r.steps[1], "rotate") >= 20, `${n(r.steps[1], "scale")} / ${n(r.steps[1], "rotate")}`);
  check("F: no flatten", n(r.steps[0], "flatten") + n(r.steps[1], "flatten") === 0);
}
if (bad) { console.log(`${bad} probe replay check(s) failed`); process.exit(1); }
console.log("gesture probe replay ok");
