// frontend/tests/replay.mjs - prints a per-second pose and event summary of a gesture recording - node --experimental-strip-types tests/replay.mjs <recording.json>
import { loadFrames, replay } from "./replay_lib.mjs";

const path = process.argv[2];
if (!path) {
  console.log("usage: node --experimental-strip-types tests/replay.mjs <gesture-recording.json>");
  process.exit(2);
}
const r = replay(loadFrames(path));
console.log(`${r.frames} frames, ${r.seconds.toFixed(1)} s, ${r.emptyFrames} without a hand (${Math.round((100 * r.emptyFrames) / r.frames)} %)`);
console.log("second | frames empty | poses (frames) | modes | events");
const countBy = (xs) => Object.entries(xs.reduce((m, x) => ((m[x] = (m[x] || 0) + 1), m), {})).map(([k, n]) => `${k}:${n}`).join(" ");
for (let s = 0; s < Math.ceil(r.seconds); s++) {
  const sec = r.at(s, s + 1);
  if (!sec.length) continue;
  const ev = sec.flatMap((x) => x.events.map((e) => e.type)).filter((t) => t !== "move" && t !== "point");
  console.log(`${String(s).padStart(3)} | ${String(sec.length).padStart(3)} ${String(sec.filter((x) => !x.poses.length).length).padStart(3)} | ${countBy(sec.map((x) => x.poses.join("+") || "-")) || "-"} | ${countBy(sec.map((x) => x.mode))} | ${countBy(ev) || "-"}`);
}
console.log("totals:", Object.entries(r.total).map(([k, n]) => `${k}=${n}`).join(" "));
console.log(`pinch frames ${r.pinchFrames}, point frames ${r.pointFrames}, flatten starts ${r.flatStarts}`);
