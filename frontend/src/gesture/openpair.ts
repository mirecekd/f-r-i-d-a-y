// frontend/src/gesture/openpair.ts - PURE decision for two open hands: flatten (still, flat, held) or camera (the hands move).
import { dist, type Pt } from "./hand.ts";
import { minStraightness, palmDepthSpread } from "./joints.ts";
import type { Slot } from "./tracks.ts";

export const SPREAD_ON = 0.45;
export const SPREAD_OFF = 0.38;
/** Run-time tunables (the gesture lab edits them). flatten is OFF by default: the user's recordings show it fires by accident. */
export const pairTuning = { flatten: false };
/** Two flat open hands must be held this long, nearly still, before flatten starts. */
export const FLAT_HOLD_MS = 1200;
/** Nearly still = wrist distance changes less than FLAT_STILL_DIST (relative) and the line angle less than FLAT_STILL_ANGLE (rad) since the hold began. */
export const FLAT_STILL_DIST = 0.03;
export const FLAT_STILL_ANGLE = (6 * Math.PI) / 180;
/** Once flatten runs, rotating the line or moving the midpoint this much hands over to the camera (spreading is the flatten control). */
const FLAT_TO_CAM_ANGLE = 0.2;
/** Camera mode survives a pose flicker of the pair for this long. */
export const CAM_GRACE_MS = 300;
/** Movement right after the hands appeared only re-anchors the reference. */
const SETTLE_MS = 250;
const FLAT_ANGLE = 150;
const FLAT_DEPTH_MAX = 0.4;
const MOVE_DIST = 0.05;
const MOVE_MID = 0.06;
const MOVE_ANGLE = 0.12;

export type PairMode = "none" | "flat" | "cam";
interface Ref { d: number; a: number; m: { x: number; y: number }; since: number; born: number }
interface Hold { d: number; a: number; since: number }

const wrap = (a: number): number => a - Math.round(a / (2 * Math.PI)) * 2 * Math.PI;
const isFlat = (lm: Pt[]): boolean => minStraightness(lm) >= FLAT_ANGLE && palmDepthSpread(lm) <= FLAT_DEPTH_MAX;

export class OpenPair {
  private ref: Ref | null = null;
  private hold: Hold | null = null;
  private flatRef: { a: number; m: { x: number; y: number } } | null = null;
  private armed = true;
  private lastOpen = -Infinity;

  /** `cur` = the pair mode the logic is in now. After flatten ends the pair must leave the view before it can start again. */
  want(slots: Slot[], t: number, cur: PairMode | "other"): PairMode {
    const open = slots.length === 2 && slots.every((s) => s.pose === "open");
    if (!open) {
      if (cur === "cam" && slots.length === 2 && t - this.lastOpen < CAM_GRACE_MS) return "cam";
      this.ref = null;
      this.hold = null;
      this.flatRef = null;
      this.armed = true;
      return "none";
    }
    this.lastOpen = t;
    const [a, b] = slots.map((s) => s.lm);
    const d = dist(a[0], b[0]);
    if (cur === "cam") return "cam";
    const ang = Math.atan2(b[0].y - a[0].y, b[0].x - a[0].x);
    const m = { x: (a[9].x + b[9].x) / 2, y: (a[9].y + b[9].y) / 2 };
    if (cur === "flat") {
      const f = this.flatRef ?? (this.flatRef = { a: ang, m });
      if (Math.abs(wrap(ang - f.a)) > FLAT_TO_CAM_ANGLE || dist(m, f.m) > MOVE_MID) return "cam";
      if (d >= SPREAD_OFF) return "flat";
      this.armed = false;
      return "none";
    }
    this.flatRef = null;
    if (!this.armed) return "none";
    const r = this.ref;
    if (!r) {
      this.ref = { d, a: ang, m, since: t, born: t };
      return "none";
    }
    const moved = Math.abs(d - r.d) > MOVE_DIST || Math.abs(wrap(ang - r.a)) > MOVE_ANGLE || dist(m, r.m) > MOVE_MID;
    if (moved && t - r.born < SETTLE_MS) this.ref = { d, a: ang, m, since: t, born: r.born };
    else if (moved) return "cam";
    else if (pairTuning.flatten && this.stillHeld(d, ang, t) && d >= SPREAD_ON && isFlat(a) && isFlat(b)) return "flat";
    return "none";
  }

  /** True once the pair has stayed nearly still (see FLAT_STILL_*) for FLAT_HOLD_MS. */
  private stillHeld(d: number, ang: number, t: number): boolean {
    const h = this.hold;
    if (!h || Math.abs(d - h.d) > FLAT_STILL_DIST * h.d || Math.abs(wrap(ang - h.a)) > FLAT_STILL_ANGLE) {
      this.hold = { d, a: ang, since: t };
      return false;
    }
    return t - h.since >= FLAT_HOLD_MS;
  }
}
