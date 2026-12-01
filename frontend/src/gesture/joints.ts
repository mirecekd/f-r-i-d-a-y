// frontend/src/gesture/joints.ts - PURE finger joint angles (3D) used by pose classification.
import type { Pt } from "./hand.ts";

/** Wrist-side MCP landmark of each finger; the joints follow as base+1 (PIP), base+2 (DIP), base+3 (tip). */
export const FINGER_BASE = { index: 5, middle: 9, ring: 13, pinky: 17 } as const;

/** Angle in degrees at b between the segments b-a and b-c (180 = straight). */
export function angleAt(a: Pt, b: Pt, c: Pt): number {
  const ux = a.x - b.x, uy = a.y - b.y, uz = a.z - b.z;
  const vx = c.x - b.x, vy = c.y - b.y, vz = c.z - b.z;
  const n = Math.hypot(ux, uy, uz) * Math.hypot(vx, vy, vz);
  if (n < 1e-9) return 0;
  return (Math.acos(Math.max(-1, Math.min(1, (ux * vx + uy * vy + uz * vz) / n))) * 180) / Math.PI;
}

/** Mean of the MCP-PIP-DIP and PIP-DIP-TIP angles of the finger starting at `base`: about 175 straight, 100 to 130 curled. */
export const straightness = (lm: Pt[], base: number): number => (angleAt(lm[base], lm[base + 1], lm[base + 2]) + angleAt(lm[base + 1], lm[base + 2], lm[base + 3])) / 2;

/** Lowest straightness of the four fingers (an open flat hand is near 175). */
export const minStraightness = (lm: Pt[]): number => Math.min(...Object.values(FINGER_BASE).map((b) => straightness(lm, b)));

/** Largest straightness among the middle, ring and pinky fingers. */
export const othersStraightness = (lm: Pt[]): number => Math.max(straightness(lm, FINGER_BASE.middle), straightness(lm, FINGER_BASE.ring), straightness(lm, FINGER_BASE.pinky));

/** Depth spread of the palm landmarks (wrist and the four MCPs) over palm size: small when the palm faces the camera. */
export function palmDepthSpread(lm: Pt[]): number {
  const zs = [0, 5, 9, 13, 17].map((i) => lm[i].z);
  return (Math.max(...zs) - Math.min(...zs)) / Math.max(Math.hypot(lm[0].x - lm[9].x, lm[0].y - lm[9].y), 1e-6);
}
