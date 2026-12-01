// frontend/tests/gesture_gen.mjs - synthetic landmark generators for gesture_logic.mjs (raw camera space, not mirrored).
export const P = 0.08; // palm size: wrist to middle MCP

const FINGER_X = { index: -0.3, middle: 0, ring: 0.3, pinky: 0.6 };
const BASE = { index: 5, middle: 9, ring: 13, pinky: 17 };

/** pose: 'open' | 'fist' | 'pinch' | 'pinchcurl' (touching pinch, index curled to 1.25 palm sizes, 4 curled fingers) | 'point' | 'other'; gap = thumb-index distance / palm size (pinch). Wrist at w, hand points up. */
export function hand(w, pose, { gap = 0.15, label = "Right", score = 0.95, jitter = 0, rnd = Math.random } = {}) {
  const lm = Array.from({ length: 21 }, () => ({ x: 0, y: 0, z: 0 }));
  const put = (i, ux, uy) => { lm[i] = { x: w[0] + ux * P, y: w[1] + uy * P, z: 0 }; };
  put(0, 0, 0);
  const curled = { open: [], fist: ["index", "middle", "ring", "pinky"], pinch: ["middle", "ring", "pinky"], pinchcurl: ["middle", "ring", "pinky"], point: ["middle", "ring", "pinky"], other: ["ring", "pinky"] }[pose];
  for (const f of Object.keys(BASE)) {
    const b = BASE[f], x = FINGER_X[f];
    put(b, x, -1);
    put(b + 1, x, -1.5);
    put(b + 2, x, curled.includes(f) ? -1.0 : -1.8);
    put(b + 3, x, curled.includes(f) ? -0.6 : f === "index" && pose === "pinch" ? -1.7 : -2.1);
  }
  if (pose === "pinchcurl") { put(7, -0.3, -1.35); put(8, -0.3, -1.25); } // recorded pinch: index tip at 1.25 palm sizes, nearer the wrist than its PIP joint
  put(1, -0.5, -0.4); put(2, -0.8, -0.7); put(3, -0.9, -0.9);
  if (pose === "pinch") put(4, -0.3 - gap, -1.7);
  else if (pose === "pinchcurl") put(4, -0.3 - gap, -1.25);
  else if (pose === "fist") put(4, -0.1, -0.6);
  else put(4, -1.2, -1.2);
  if (jitter) for (const p of lm) { p.x += (rnd() - 0.5) * 2 * jitter; p.y += (rnd() - 0.5) * 2 * jitter; }
  return { handedness: label, landmarks: lm, score };
}

/** Pinch hand whose thumb/index midpoint sits at target p. */
export function pinchAt(p, opts = {}) {
  const probe = hand([0, 0], "pinch", opts);
  const mid = { x: (probe.landmarks[4].x + probe.landmarks[8].x) / 2, y: (probe.landmarks[4].y + probe.landmarks[8].y) / 2 };
  return hand([p[0] - mid.x, p[1] - mid.y], "pinch", opts);
}

/** Pointing hand (index out, others curled) whose index fingertip sits at target p; `size` scales the whole hand (distance to the camera). */
export function pointAt(p, { size = 1, ...opts } = {}) {
  const probe = hand([0, 0], "point", opts);
  const tip = probe.landmarks[8];
  const h = hand([p[0] - tip.x * size, p[1] - tip.y * size], "point", opts);
  if (size !== 1) {
    const w = h.landmarks[0];
    h.landmarks = h.landmarks.map((q) => ({ x: w.x + (q.x - w.x) * size, y: w.y + (q.y - w.y) * size, z: 0 }));
    const t = h.landmarks[8];
    const dx = p[0] - t.x, dy = p[1] - t.y;
    h.landmarks = h.landmarks.map((q) => ({ x: q.x + dx, y: q.y + dy, z: 0 }));
  }
  return h;
}

export const STEP_MS = 33;

/** Feeds `n` frames produced by make(i) at ~30 fps starting at clock.t; collects all events. */
export function run(logic, clock, n, make) {
  const events = [];
  for (let i = 0; i < n; i++) {
    clock.t += STEP_MS;
    for (const e of logic.feed({ t: clock.t, hands: make(i) })) events.push(e);
  }
  return events;
}

export const types = (ev) => ev.map((e) => e.type);
export const lerp = (a, b, k) => a + (b - a) * k;
export function seeded(seed = 7) {
  let s = seed;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

/** Copy of the landmarks with the finger starting at MCP `base` bent so that both its inner joint angles are `deg` (180 = straight). */
export function bendFinger(lm, base, deg) {
  const out = lm.map((q) => ({ ...q }));
  const turn = ((180 - deg) * Math.PI) / 180;
  let dx = lm[base + 1].x - lm[base].x, dy = lm[base + 1].y - lm[base].y;
  let n = Math.hypot(dx, dy);
  dx /= n; dy /= n;
  for (let i = base + 2; i <= base + 3; i++) {
    const len = Math.hypot(lm[i].x - lm[i - 1].x, lm[i].y - lm[i - 1].y);
    const c = Math.cos(turn), s = Math.sin(turn);
    [dx, dy] = [dx * c - dy * s, dx * s + dy * c];
    out[i] = { ...lm[i], x: out[i - 1].x + dx * len, y: out[i - 1].y + dy * len };
  }
  return out;
}
