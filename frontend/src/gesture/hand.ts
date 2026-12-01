// frontend/src/gesture/hand.ts - pure single-hand features (no DOM, three or mediapipe imports).

import { othersStraightness, straightness, FINGER_BASE } from "./joints.ts";

export interface Pt { x: number; y: number; z: number }
export interface RawHand { handedness: string; landmarks: Pt[]; score: number }
export interface Frame { t: number; hands: RawHand[] }
export type Pose = "pinch" | "point" | "open" | "fist" | "other";

/** Thresholds the gesture lab can change at run time (pinch hysteresis on/off as thumb-index distance over palm size). */
export const tuning = { pinchOn: 0.45, pinchOff: 0.6 };
/** Pointing by joint angles: the index must be this straight (degrees) to start, POINT_KEEP_ANGLE to stay (hysteresis). */
export const POINT_ANGLE = 140;
export const POINT_KEEP_ANGLE = 130;
/** The straightest of middle, ring and pinky must be at least this many degrees below the index to start, POINT_KEEP_GAP to stay. */
export const POINT_GAP = 35;
export const POINT_KEEP_GAP = 25;
/** A touching thumb and index is a pinch (not a fist) only while the index tip is this many palm sizes from the wrist (PINCH_KEEP_REACH once pinching). */
export const PINCH_REACH = 1.15;
export const PINCH_KEEP_REACH = 1.0;
const OPEN_MIN_RATIO = 0.6;
const TIPS = [8, 12, 16, 20];
const PIPS = [6, 10, 14, 18];

export const dist = (a: { x: number; y: number }, b: { x: number; y: number }): number => Math.hypot(a.x - b.x, a.y - b.y);

/** Wrist (0) to middle-finger MCP (9): the scale all other distances are divided by. */
export const palmSize = (lm: Pt[]): number => Math.max(dist(lm[0], lm[9]), 1e-6);

/** Thumb tip to index tip over palm size. */
export const pinchRatio = (lm: Pt[]): number => dist(lm[4], lm[8]) / palmSize(lm);

/** Fingers (not the thumb) whose tip is closer to the wrist than their PIP joint. */
export function curledCount(lm: Pt[]): number {
  let n = 0;
  for (let i = 0; i < TIPS.length; i++) if (dist(lm[TIPS[i]], lm[0]) < dist(lm[PIPS[i]], lm[0])) n++;
  return n;
}

/** Per finger: true when the tip is farther from the wrist than its PIP joint. The thumb compares its tip and IP joint against the pinky MCP. */
export function fingersExtended(lm: Pt[]): { thumb: boolean; index: boolean; middle: boolean; ring: boolean; pinky: boolean } {
  const ext = (i: number): boolean => dist(lm[TIPS[i]], lm[0]) > dist(lm[PIPS[i]], lm[0]);
  return { thumb: dist(lm[4], lm[17]) > dist(lm[3], lm[17]), index: ext(0), middle: ext(1), ring: ext(2), pinky: ext(3) };
}

/** Index straight by joint angles (mean of its two inner angles) and the other three fingers clearly more bent; the thumb is ignored. */
export function isPointing(lm: Pt[], wasPoint: boolean): boolean {
  const idx = straightness(lm, FINGER_BASE.index);
  const gap = idx - othersStraightness(lm);
  return wasPoint ? idx >= POINT_KEEP_ANGLE && gap >= POINT_KEEP_GAP : idx >= POINT_ANGLE && gap >= POINT_GAP;
}

/** Thumb and index tips touch (hysteresis on tuning.pinchOn/pinchOff) and the index is not curled onto the palm. */
export function isPinching(lm: Pt[], wasPinch: boolean): boolean {
  if (pinchRatio(lm) >= (wasPinch ? tuning.pinchOff : tuning.pinchOn)) return false;
  return dist(lm[8], lm[0]) / palmSize(lm) >= (wasPinch ? PINCH_KEEP_REACH : PINCH_REACH);
}

/** A touching thumb and index with the index out is a pinch even when the other fingers are curled; all four fingers curled otherwise is a fist. Pinch outranks point. */
export function classify(lm: Pt[], wasPinch: boolean, wasPoint = false): Pose {
  if (isPinching(lm, wasPinch)) return "pinch";
  const curled = curledCount(lm);
  if (curled === TIPS.length) return "fist";
  if (isPointing(lm, wasPoint)) return "point";
  if (curled === 0 && pinchRatio(lm) >= OPEN_MIN_RATIO) return "open";
  return "other";
}

/** Midpoint of the thumb and index tips: where a pinching hand "points". */
export const pinchPoint = (lm: Pt[]): { x: number; y: number } => ({ x: (lm[4].x + lm[8].x) / 2, y: (lm[4].y + lm[8].y) / 2 });

/** The preview is mirrored, so the logic works in mirrored screen space. */
export const mirror = (lm: Pt[]): Pt[] => lm.map((p) => ({ x: 1 - p.x, y: p.y, z: p.z }));

/** Exponential smoothing; alpha 1 keeps the new frame. */
export function smoothLandmarks(prev: Pt[] | null, next: Pt[], alpha: number): Pt[] {
  if (!prev) return next.map((p) => ({ ...p }));
  return next.map((p, i) => ({
    x: prev[i].x + (p.x - prev[i].x) * alpha,
    y: prev[i].y + (p.y - prev[i].y) * alpha,
    z: prev[i].z + (p.z - prev[i].z) * alpha,
  }));
}
