// frontend/tests/probe_replay_lib.mjs - replays the guided probe recordings (friday-gesture-probe) and buckets events and poses per step.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { GestureLogic } from "../src/gesture/logic.ts";
import { recordingsDir } from "./replay_lib.mjs";

/** Probe recordings of one scenario letter: [{ file, name }] sorted by name, or [] when the directory or files are missing. */
export function probeFiles(letter) {
  const dir = process.env.FRIDAY_RECORDINGS_DIR || recordingsDir();
  if (!existsSync(dir)) return [];
  return readdirSync(dir).filter((f) => new RegExp(`^${letter}-.*\\.json$`).test(f)).sort().map((f) => ({ file: join(dir, f), name: f }));
}

/** Per step: { label, events: {type: n}, poses: {pose: n}, frames, empty }. Step times are relative to the first frame. */
export function replaySteps(file) {
  const d = JSON.parse(readFileSync(file, "utf8"));
  const t0 = d.frames[0].t;
  const logic = new GestureLogic();
  const steps = d.steps.map((s) => ({ ...s, events: {}, poses: {}, frames: 0, empty: 0 }));
  for (const f of d.frames) {
    const ms = f.t - t0;
    const frame = { t: f.t, hands: f.hands.map((h) => ({ handedness: h.handedness, score: h.score, landmarks: h.landmarks.map(([x, y, z]) => ({ x, y, z })) })) };
    const events = logic.feed(frame);
    const st = steps.find((s) => ms >= s.startMs && ms < s.endMs);
    if (!st) continue;
    st.frames++;
    if (!f.hands.length) st.empty++;
    for (const e of events) if (e.type !== "move" && e.type !== "point") st.events[e.type] = (st.events[e.type] || 0) + 1;
    for (const s of logic.hands) st.poses[s.pose] = (st.poses[s.pose] || 0) + 1;
  }
  return steps;
}

/** Measured with the logic BEFORE the G7 changes (same recordings): key events per file name, per step. */
export const BEFORE = {
  "A-20261122-132042.json": [{ select: 1, grab: 1 }, { grab: 2, release: 1 }],
  "A-20261122-132108.json": [{ grab: 1 }, { grab: 1, release: 1 }],
  "A-20261122-132131.json": [{ grab: 1, release: 1 }, { grab: 1, release: 1 }],
  "B-20261122-132208.json": [{ select: 1 }, {}],
  "C-20261122-132235.json": [{ flatten: 4 }, { flatten: 50 }],
  "D-20261122-132300.json": [{ grab: 1, release: 1, wave: 2 }, { grab: 2, release: 2 }],
  "E-20261122-132326.json": [{}, { grab: 1, camzoom: 2, camturn: 2, release: 1 }],
  "F-20261122-132350.json": [{ flatten: 5, grab: 2, release: 1, scale: 67, rotate: 14 }, { grab: 4, release: 3, scale: 27, rotate: 34 }],
};

const KEYS = ["select", "grab", "release", "flatten", "camzoom", "camturn", "scale", "rotate", "wave", "close", "stop"];
const fmt = (ev) => KEYS.filter((k) => ev[k]).map((k) => `${k} ${ev[k]}`).join(", ") || "-";

/** One printable table row per step: before (key events) and after (events and poses). */
export function summaryRow(letter, name, i, step) {
  const before = fmt(BEFORE[name]?.[i] ?? {});
  const poses = Object.entries(step.poses).map(([p, n]) => `${p} ${n}`).join(", ") || "-";
  return `${letter} step ${i + 1} (${name.slice(2, 17)}): after [${fmt(step.events)}]  before [${before}]  poses [${poses}]  no-hand ${step.empty}/${step.frames}`;
}
