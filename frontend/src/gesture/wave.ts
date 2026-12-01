// frontend/src/gesture/wave.ts - PURE wave detector: one hand swinging sideways (zigzag of the palm x position), tolerant of dropped frames.
import type { GestureEvent } from "./events.ts";

/** The hand must travel back this far (view widths) to count as a direction reversal; every stroke is at least this long. */
export const WAVE_TURN = 0.2;
/** A wave = at least this many reversals inside WAVE_WINDOW_MS. */
export const WAVE_REVERSALS = 2;
export const WAVE_WINDOW_MS = 2000;
/** Peak speed (view widths per second) of at least one stroke of the wave. */
export const WAVE_MIN_SPEED = 0.3;
export const WAVE_REFRACTORY_MS = 600;
/** A gap longer than this between two seen frames forgets the stroke (shorter gaps are bridged: the model loses a waving hand for single frames). */
export const WAVE_GAP_MS = 600;
const SPEED_SPAN_MS = 150;

interface Sample { x: number; t: number }
interface Reversal { t: number; amp: number; dir: 1 | -1; peak: number }

export class WaveDetector {
  private pivot: Sample | null = null;
  private cand: Sample = { x: 0, t: 0 };
  private prev: Sample | null = null;
  dir: 0 | 1 | -1 = 0;
  private peak = 0;
  private recent: Sample[] = [];
  private revs: Reversal[] = [];
  private lastWave = -Infinity;

  reset(): void {
    this.pivot = this.prev = null;
    this.dir = 0;
    this.peak = 0;
    this.recent = [];
    this.revs = [];
  }

  /** Feeds the palm x/y (mirrored view, 0..1) of the single free hand on a frame where it was actually seen; returns a `wave` event on the reversal that completes a wave. */
  push(x: number, y: number, t: number): GestureEvent | null {
    if (this.prev && t - this.prev.t > WAVE_GAP_MS) this.reset();
    this.track(x, t);
    this.prev = { x, t };
    if (!this.pivot) {
      this.pivot = this.cand = { x, t };
      return null;
    }
    if (this.dir === 0) {
      if (Math.abs(x - this.pivot.x) < WAVE_TURN) return null;
      this.dir = x > this.pivot.x ? 1 : -1;
      this.cand = { x, t };
      return null;
    }
    if (this.dir * (x - this.cand.x) > 0) {
      this.cand = { x, t };
      return null;
    }
    if (this.dir * (this.cand.x - x) < WAVE_TURN) return null;
    const rev: Reversal = { t: this.cand.t, amp: Math.abs(this.cand.x - this.pivot.x), dir: this.dir, peak: this.peak };
    this.pivot = this.cand;
    this.cand = { x, t };
    this.dir = this.dir === 1 ? -1 : 1;
    this.peak = 0;
    return this.complete(rev, y);
  }

  private track(x: number, t: number): void {
    this.recent = [...this.recent.filter((s) => t - s.t <= SPEED_SPAN_MS), { x, t }];
    const o = this.recent.length > 1 ? this.recent[0] : this.prev; // across a dropped-frame gap the previous seen frame is the reference
    if (o && t - o.t >= SPEED_SPAN_MS / 3) this.peak = Math.max(this.peak, Math.abs(x - o.x) / ((t - o.t) / 1000));
  }

  private complete(rev: Reversal, y: number): GestureEvent | null {
    this.revs = [...this.revs.filter((r) => rev.t - r.t <= WAVE_WINDOW_MS), rev];
    if (this.revs.length < WAVE_REVERSALS || rev.t - this.lastWave < WAVE_REFRACTORY_MS) return null;
    if (Math.max(...this.revs.map((r) => r.peak)) < WAVE_MIN_SPEED) return null;
    this.lastWave = rev.t;
    const amp = this.revs.reduce((n, r) => n + r.amp, 0) / this.revs.length;
    return { type: "wave", value: rev.dir, anchor: { x: this.cand.x, y }, amplitude: amp };
  }
}
