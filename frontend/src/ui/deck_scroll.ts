// frontend/src/ui/deck_scroll.ts

/** Pure finger-scroll model for the Deck list: hand drag distance -> scrollTop with clamping, release velocity -> inertia. No DOM, so node can test it. */
export const FRICTION_MS = 320; // velocity decays by 1/e every this many ms
export const STOP_SPEED = 0.03; // px per ms below which the glide ends
export const MAX_SPEED = 4; // px per ms, so one jittery frame cannot throw the list
const SMOOTH = 0.5; // weight of the newest speed sample

export const clampScroll = (v: number, lo: number, hi: number): number => Math.min(hi, Math.max(lo, v));

export class ScrollMotion {
  top = 0;
  /** Current speed in px per ms (scrollTop direction). */
  speed = 0;
  private max = 0;

  /** Sets the scroll range (scrollHeight - clientHeight) and the current position; clamps both. */
  setRange(top: number, max: number): void {
    this.max = Math.max(0, max);
    this.top = clampScroll(top, 0, this.max);
  }

  /** The hand moved `dyPx` down (positive) in `dtMs`: the content follows the hand, so scrollTop goes the other way. */
  drag(dyPx: number, dtMs: number): void {
    this.top = clampScroll(this.top - dyPx, 0, this.max);
    if (dtMs <= 0) return;
    const v = clampScroll(-dyPx / dtMs, -MAX_SPEED, MAX_SPEED);
    this.speed = this.speed * (1 - SMOOTH) + v * SMOOTH;
  }

  /** Starts a new drag: no glide left over. */
  grab(): void {
    this.speed = 0;
  }

  /** One glide frame; returns false when the list stopped (speed too low, or the end was reached). */
  glide(dtMs: number): boolean {
    if (Math.abs(this.speed) < STOP_SPEED) { this.speed = 0; return false; }
    const before = this.top;
    this.top = clampScroll(this.top + this.speed * dtMs, 0, this.max);
    this.speed *= Math.exp(-dtMs / FRICTION_MS);
    if (this.top === before) { this.speed = 0; return false; }
    return true;
  }
}
