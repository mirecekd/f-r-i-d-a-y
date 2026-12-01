// frontend/src/gesture/pinchhold.ts - PURE pinch hysteresis: a held pinch survives a short flicker of the pose (the other fingers closing while dragging).
import { dist, palmSize, pinchRatio, type Pose, type Pt } from "./hand.ts";

/** While pinching, thumb and index tips within this many palm sizes still count as pinching during the flicker. */
export const PINCH_OFF = 0.7;
/** ... as long as the index tip stays at least this many palm sizes from the wrist (not curled onto the palm). */
export const PINCH_HOLD_REACH = 0.95;
/** The flicker may last this long after the last true pinch frame. */
export const PINCH_FLICKER_MS = 250;

export class PinchHold {
  private lastPinch = -Infinity;

  /** `raw` = this frame's classification; returns "pinch" instead while a pinching hand only flickers (`was` = the slot is in pinch). */
  apply(raw: Pose, lm: Pt[], was: boolean, t: number): Pose {
    if (raw === "pinch") {
      this.lastPinch = t;
      return raw;
    }
    if (!was || t - this.lastPinch > PINCH_FLICKER_MS) return raw;
    const holds = pinchRatio(lm) < PINCH_OFF && dist(lm[8], lm[0]) / palmSize(lm) >= PINCH_HOLD_REACH;
    return holds ? "pinch" : raw;
  }
}
