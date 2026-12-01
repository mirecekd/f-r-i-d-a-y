// frontend/src/gesture/stopwatch.ts - PURE 'stop' detector: one open palm held still, but only after a quiet period.
import type { GestureEvent } from "./events.ts";
import { dist } from "./hand.ts";
import type { Slot } from "./tracks.ts";

/** The open palm must stay within STILL_RADIUS for this long (recording 6 holds a ready palm for 1.7 s, so 1.2 s was too short). */
export const STOP_HOLD_MS = 1800;
/** No pointing, pinching, grab, camera or wave activity in this long before a hold counts. */
export const STOP_QUIET_MS = 1500;
const STILL_RADIUS = 0.04;

export class StopWatch {
  private fired = false;
  private busyAt = -Infinity;

  /** `busy` = something else is going on in this frame. Returns the stop event once per hold. */
  update(slots: Slot[], t: number, busy: boolean): GestureEvent | null {
    if (busy || slots.some((s) => s.pose === "point" || s.pose === "pinch")) this.busyAt = t;
    const s = slots[0];
    if (slots.length !== 1) {
      this.fired = false;
      return null;
    }
    const p = s.lm[9];
    if (s.pose !== "open" || dist(p, s.stillAt) > STILL_RADIUS) {
      s.stillAt = { x: p.x, y: p.y, since: t };
      this.fired = false;
    } else if (!this.fired && t - s.stillAt.since >= STOP_HOLD_MS && t - this.busyAt >= STOP_QUIET_MS) {
      this.fired = true;
      return { type: "stop", value: 1, anchor: { x: p.x, y: p.y } };
    }
    return null;
  }
}
