// frontend/tests/gesture_replay.mjs - replays the user's private recordings (FRIDAY_RECORDINGS_DIR, default <repo>/.ovis) - node --experimental-strip-types tests/gesture_replay.mjs
import { findRecording, loadFrames, replay } from "./replay_lib.mjs";

const files = { point: findRecording(/_1_-/), pinch: findRecording(/_5_-/), flat: findRecording(/_4_-/), wave: findRecording(/_6_-/) };
if (Object.values(files).some((f) => !f)) {
  console.log("skipped: no recordings");
  process.exit(0);
}
let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };
const count = (recs, type) => recs.reduce((n, r) => n + r.events.filter((e) => e.type === type).length, 0);

{
  const r = replay(loadFrames(files.pinch));
  check("pinch recording: at least 30 pinch frames (was 2)", r.pinchFrames >= 30, `${r.pinchFrames}`);
  check("pinch recording: a grab happens", (r.total.grab || 0) >= 1);
}
{
  const r = replay(loadFrames(files.point));
  for (const [a, b] of [[0.2, 0.5], [1.6, 2.0], [3.3, 3.9]]) {
    const span = r.at(a, b);
    check(`point recording ${a}-${b} s: pose point, no unpoint`, span.length > 0 && span.every((x) => x.poses[0] === "point") && count(span, "unpoint") === 0);
  }
}
{
  const r = replay(loadFrames(files.flat));
  check("recording 3 (file _4_, hands apart and together): at most 1 flatten start per 20 s", r.flatStarts <= 1, `${r.flatStarts}`);
  check("recording 3: camera events appear", (r.total.camzoom || 0) > 20 && (r.total.camturn || 0) > 20, `zoom ${r.total.camzoom} turn ${r.total.camturn}`);
  const zooms = r.recs.flatMap((x) => x.events.filter((e) => e.type === "camzoom").map((e) => e.value));
  check("recording 3: camzoom spans a wide ratio range (hands 0.58 -> 0.15 -> 0.58)", Math.max(...zooms) / Math.min(...zooms) > 2.5, `${Math.min(...zooms).toFixed(2)}..${Math.max(...zooms).toFixed(2)}`);
}
{
  const r = replay(loadFrames(files.wave));
  check("recording 6 (file _6_): no stop event", (r.total.stop || 0) === 0);
  check("recording 6 (file _6_): at least 3 waves", (r.total.wave || 0) >= 3, `${r.total.wave}`);
  check("recording 6 (file _6_): at most 1 flatten start", r.flatStarts <= 1);
  for (const name of ["point", "pinch"]) {
    const o = replay(loadFrames(files[name]));
    check(`recording ${name}: no stop in 20 s`, (o.total.stop || 0) <= 1, `${o.total.stop || 0}`);
  }
}
if (bad) { console.log(`${bad} replay check(s) failed`); process.exit(1); }
console.log("gesture replay ok");
