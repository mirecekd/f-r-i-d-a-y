// frontend/tests/replay_lib.mjs - replays a friday-gesture-recording through GestureLogic and summarises poses and events.
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { GestureLogic } from "../src/gesture/logic.ts";

const here = dirname(fileURLToPath(import.meta.url));

/** Directory with the private recordings: FRIDAY_RECORDINGS_DIR or <repo>/data/recordings. */
export const recordingsDir = () => process.env.FRIDAY_RECORDINGS_DIR || join(here, "..", "..", "data", "recordings");

/** Path of the recording whose file name matches `re`, or null when the directory or the file is missing. */
export function findRecording(re) {
  const dir = recordingsDir();
  if (!existsSync(dir)) return null;
  const name = readdirSync(dir).find((f) => re.test(f));
  return name ? join(dir, name) : null;
}

export const loadFrames = (path) => JSON.parse(readFileSync(path, "utf8")).frames.map((f) => ({
  t: f.t,
  hands: f.hands.map((h) => ({ handedness: h.handedness, score: h.score, landmarks: h.landmarks.map(([x, y, z]) => ({ x, y, z })) })),
}));

/**
 * Feeds all frames; returns per-frame records { t, poses, mode, events } plus totals.
 * `rec.at(a, b)` returns the records with a <= (t - t0) / 1000 < b.
 */
export function replay(frames) {
  const logic = new GestureLogic();
  const t0 = frames[0].t;
  const recs = [];
  const total = {};
  let pinchFrames = 0, pointFrames = 0, emptyFrames = 0, flatStarts = 0;
  let prevMode = "none";
  for (const f of frames) {
    const events = logic.feed(f);
    const poses = logic.hands.map((s) => s.pose);
    const mode = logic.modeName;
    if (mode === "flat" && prevMode !== "flat") flatStarts++;
    prevMode = mode;
    if (poses.includes("pinch")) pinchFrames++;
    if (poses.includes("point")) pointFrames++;
    if (!f.hands.length) emptyFrames++;
    for (const e of events) total[e.type] = (total[e.type] || 0) + 1;
    recs.push({ s: (f.t - t0) / 1000, poses, mode, events });
  }
  const at = (a, b) => recs.filter((r) => r.s >= a && r.s < b);
  return { recs, total, pinchFrames, pointFrames, emptyFrames, flatStarts, frames: frames.length, seconds: (frames[frames.length - 1].t - t0) / 1000, at };
}
