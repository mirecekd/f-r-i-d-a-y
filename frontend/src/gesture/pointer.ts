// frontend/src/gesture/pointer.ts - PURE pointing state machine: point / unpoint / select from the tracked hand slots.
import type { Anchor, GestureEvent } from "./events.ts";
import { dist } from "./hand.ts";
import { OneEuro2D } from "./oneeuro.ts";
import type { Slot } from "./tracks.ts";
import { DEFAULT_ZONE, mapToScreen, type Zone } from "./zone.ts";

/** Run-time tunables (the gesture lab edits them). Selection is by dwell only; dwell = false switches it off. */
export const pointerTuning = { dwell: true };

export const REFRACTORY_MS = 700;
export const DWELL_MS = 800;
export const DWELL_RADIUS = 0.025;
/** A pinch right after the pose left `point` is ignored for this long. */
export const PINCH_GUARD_MS = 200;
/** A break in the point pose shorter than this does not end pointing (the cursor stays frozen); a pinch ends it at once. */
export const POINT_BREAK_MS = 400;

export class Pointer {
  readonly filter = new OneEuro2D();
  zone: Zone = DEFAULT_ZONE;
  active = false;
  /** 0..1 progress of the dwell timer, for the cursor ring. */
  progress = 0;
  private slot: Slot | null = null;
  private cursor: Anchor = { x: 0.5, y: 0.5 };
  private dwell = { c: { x: 0, y: 0 }, since: 0, armed: true };
  private lastSelect = -Infinity;
  private endedAt = -Infinity;
  private lastPoint = -Infinity;

  /** True while a hand points (or just stopped pointing): grab and pair must not start then. */
  guardsGrab(slots: Slot[], t: number): boolean {
    return this.active || slots.some((s) => s.pose === "point") || t - this.endedAt < PINCH_GUARD_MS;
  }

  /** `free` = no grab, pair or flatten session is running. Returns the events of this frame. */
  update(slots: Slot[], t: number, free: boolean): GestureEvent[] {
    const usable = (s: Slot): boolean => s.pose === "point" && !s.blocked;
    const s = free ? (this.slot && slots.includes(this.slot) && usable(this.slot) ? this.slot : slots.find(usable)) : undefined;
    if (!s) return this.active && !this.bridged(slots, t, free) ? this.end(t) : [];
    this.lastPoint = t;
    const out: GestureEvent[] = [];
    if (!this.active) {
      this.filter.reset();
      this.dwell = { c: { x: -1, y: -1 }, since: t, armed: true };
      this.active = true;
      this.slot = s;
    } else if (s !== this.slot) {
      this.slot = s;
      this.filter.reset();
    }
    if (s.seen !== t) return out; // stale slot (detection dropout): cursor frozen, nothing can select
    const c = mapToScreen(this.filter.filter(s.raw[8], t), this.zone);
    this.cursor = c;
    if (dist(c, this.dwell.c) > DWELL_RADIUS) this.dwell = { c, since: t, armed: true };
    this.progress = pointerTuning.dwell && this.dwell.armed ? Math.min(1, (t - this.dwell.since) / DWELL_MS) : 0;
    const ready = t - this.lastSelect >= REFRACTORY_MS;
    if (ready && pointerTuning.dwell && this.dwell.armed && t - this.dwell.since >= DWELL_MS) {
      out.push(this.select(this.dwell.c, t));
    }
    out.unshift({ type: "point", value: 1, anchor: c, progress: this.progress });
    return out;
  }

  /** A pose break (a hand is still tracked, none pinches) shorter than POINT_BREAK_MS keeps pointing. */
  private bridged(slots: Slot[], t: number, free: boolean): boolean {
    return free && slots.length > 0 && t - this.lastPoint < POINT_BREAK_MS && !slots.some((o) => o.pose === "pinch");
  }

  private select(at: Anchor, t: number): GestureEvent {
    this.lastSelect = t;
    this.dwell.armed = false;
    this.progress = 0;
    return { type: "select", value: 2, anchor: at };
  }

  private end(t: number): GestureEvent[] {
    this.active = false;
    this.slot = null;
    this.progress = 0;
    this.endedAt = t;
    return [{ type: "unpoint", value: 0, anchor: this.cursor }];
  }
}
