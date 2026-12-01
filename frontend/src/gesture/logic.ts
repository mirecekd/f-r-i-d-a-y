// frontend/src/gesture/logic.ts - PURE gesture state machine: landmark frames in, GestureEvents out.
import type { Anchor, GestureEvent, GestureType } from "./events.ts";
import { CrossDetector } from "./crossing.ts";
import { dist, pinchPoint, type Frame } from "./hand.ts";
import { OpenPair, SPREAD_ON, type PairMode } from "./openpair.ts";
import { Pointer } from "./pointer.ts";
import { StopWatch } from "./stopwatch.ts";
import { WaveDetector } from "./wave.ts";
import { assign, Slot } from "./tracks.ts";

/** A hand missing for up to this long keeps its state (the model often loses the hand for a few frames). */
export const DROPOUT_RELEASE_MS = 500;
const MOVE_DEADZONE = 0.005;
const SCALE_STEP = 0.02;
const ROTATE_STEP = 0.03;
const SPREAD_FULL = 0.9;
const FLATTEN_STEP = 0.02;

type Mode = "none" | "one" | "pair" | "flat" | "cam";

export class GestureLogic {
  private slots: Slot[] = [];
  private mode: Mode = "none";
  private cross = new CrossDetector();
  readonly pointer = new Pointer();
  private origin: Anchor = { x: 0, y: 0 };
  private last: Anchor = { x: 0, y: 0 };
  private d0 = 1;
  private aPrev = 0;
  private aSum = 0;
  private sentScale = 1;
  private sentRot = 0;
  private sentFlat = 0;
  private openPair = new OpenPair();
  private stopWatch = new StopWatch();
  wave = new WaveDetector();
  private out: GestureEvent[] = [];

  /** Mode name for the gesture lab: none, one (grab), pair, flat, cam (two open hands move the camera). */
  get modeName(): string {
    return this.pointer.active ? "point" : this.mode;
  }

  get hands(): readonly Slot[] {
    return this.slots;
  }

  /** Feeds one detection frame (t in ms); returns the events it caused. */
  feed(f: Frame): GestureEvent[] {
    this.out = [];
    const had = this.slots.length > 0;
    this.slots = this.slots.filter((s) => f.t - s.seen <= DROPOUT_RELEASE_MS);
    this.slots = assign(this.slots, f.hands, f.t);
    for (const s of this.slots) if (s.blocked && s.pose !== "pinch") s.blocked = false;
    if (this.cross.update(f.hands, f.t)) {
      this.emit("close", this.mode === "one" || this.mode === "pair" || this.mode === "cam" ? 1 : 0, this.centre());
      this.mode = "none";
      for (const s of this.slots) if (s.pose === "pinch") s.blocked = true;
      return this.out;
    }
    let next = this.wanted(f.t);
    if (this.mode === "pair" && next === "one") {
      for (const s of this.slots) if (s.pose === "pinch") s.blocked = true; // a pair never degrades into a single grab
      next = "none";
    }
    if (this.mode === "none" && this.pointer.guardsGrab(this.slots, f.t)) next = "none";
    this.enter(next);
    this.run();
    this.detectIdleGestures(f.t);
    for (const e of this.pointer.update(this.slots, f.t, this.mode === "none")) this.out.push(e);
    if (had && !this.slots.length && this.mode === "none") this.emit("idle", 0, this.last);
    return this.out;
  }

  private wanted(t: number): Mode {
    const pinching = this.slots.filter((s) => s.pose === "pinch" && !s.blocked);
    const cur: PairMode | "other" = this.mode === "none" || this.mode === "flat" || this.mode === "cam" ? this.mode : "other";
    const open = this.openPair.want(this.slots, t, cur);
    if (this.slots.length === 2 && pinching.length === 2) return "pair";
    if (pinching.length === 1) return "one";
    return open;
  }

  private enter(next: Mode): void {
    if (next === this.mode) return;
    const prev = this.mode;
    if (prev === "one" || prev === "pair" || prev === "cam") {
      this.emit("release", 0, this.centre());
      if (prev === "pair") for (const s of this.slots) if (s.pose === "pinch") s.blocked = true;
    }
    if (prev === "flat") this.emit("flatten", 0, this.centre());
    this.mode = next;
    this.sentScale = 1;
    this.sentRot = 0;
    this.sentFlat = 0;
    if (next === "one" || next === "pair" || next === "cam") {
      this.origin = this.centre();
      this.last = this.origin;
      if (next === "pair" || next === "cam") {
        const [a, b] = this.points();
        this.d0 = Math.max(dist(a, b), 1e-3);
        this.aPrev = Math.atan2(b.y - a.y, b.x - a.x);
        this.aSum = 0;
      }
      this.emit("grab", next === "pair" ? 2 : next === "cam" ? 3 : 1, this.origin);
    }
  }

  private run(): void {
    const c = this.centre();
    if (this.mode === "one") this.step(c);
    else if (this.mode === "pair" || this.mode === "cam") {
      const cam = this.mode === "cam";
      this.step(c);
      const [a, b] = this.points();
      const ratio = dist(a, b) / this.d0;
      if (Math.abs(ratio - this.sentScale) >= SCALE_STEP) this.emit(cam ? "camzoom" : "scale", (this.sentScale = ratio), c);
      const ang = Math.atan2(b.y - a.y, b.x - a.x);
      let d = ang - this.aPrev;
      d -= Math.round(d / (2 * Math.PI)) * 2 * Math.PI;
      this.aSum += d;
      this.aPrev = ang;
      if (Math.abs(this.aSum - this.sentRot) >= ROTATE_STEP) this.emit(cam ? "camturn" : "rotate", (this.sentRot = this.aSum), c);
    } else if (this.mode === "flat") {
      const v = Math.min(1, Math.max(0, (this.spread() - SPREAD_ON) / (SPREAD_FULL - SPREAD_ON)));
      if (Math.abs(v - this.sentFlat) >= FLATTEN_STEP) this.emit("flatten", (this.sentFlat = v), c);
    }
  }

  private step(c: Anchor): void {
    const dx = c.x - this.last.x;
    const dy = c.y - this.last.y;
    if (Math.hypot(dx, dy) < MOVE_DEADZONE) return;
    this.last = c;
    this.out.push({ type: "move", value: dist(c, this.origin), anchor: c, delta: { x: dx, y: dy } });
  }

  /** Stop (open palm held) and wave (one open hand swung sideways); both only while nothing else is going on. */
  private detectIdleGestures(t: number): void {
    const s = this.slots.length === 1 ? this.slots[0] : null;
    const idle = this.mode === "none" && !this.pointer.active;
    const waving = idle && !!s && (s.pose === "open" || s.pose === "other");
    const w = waving && s && s.seen === t ? this.wave.push(s.lm[9].x, s.lm[9].y, t) : null;
    if (s && !waving) this.wave.reset();
    if (w) this.out.push(w);
    const stop = this.stopWatch.update(this.slots, t, !idle || !!w);
    if (stop) this.out.push(stop);
  }

  private points(): [Anchor, Anchor] {
    const [a, b] = this.slots;
    if (this.mode === "cam") return [{ x: a.lm[9].x, y: a.lm[9].y }, { x: b.lm[9].x, y: b.lm[9].y }];
    return [pinchPoint(a.lm), pinchPoint(b.lm)];
  }

  private spread(): number {
    return dist(this.slots[0].lm[0], this.slots[1].lm[0]);
  }

  private centre(): Anchor {
    const pts = this.slots.map((s) => (this.mode === "none" || this.mode === "flat" || this.mode === "cam" ? { x: s.lm[9].x, y: s.lm[9].y } : pinchPoint(s.lm)));
    if (!pts.length) return this.last;
    const sel = this.mode === "one" ? [this.slots.findIndex((s) => s.pose === "pinch" && !s.blocked)] : pts.map((_, i) => i);
    const use = sel.filter((i) => i >= 0).map((i) => pts[i]);
    if (!use.length) return this.last;
    return { x: use.reduce((n, p) => n + p.x, 0) / use.length, y: use.reduce((n, p) => n + p.y, 0) / use.length };
  }

  private emit(type: GestureType, value: number, anchor: Anchor): void {
    this.out.push({ type, value, anchor });
  }
}
