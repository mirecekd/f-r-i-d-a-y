// frontend/src/gesture/recorder.ts - ring buffer of raw landmark frames (no image data), exported as JSON for offline replay (pure).
import type { Frame } from "./hand.ts";

export const RECORD_MS = 20000;
const r4 = (v: number): number => Math.round(v * 1e4) / 1e4;

export interface RecordedFrame { t: number; hands: { handedness: string; score: number; landmarks: number[][] }[] }

export class Recorder {
  private frames: RecordedFrame[] = [];
  /** Timestamps older than `capMs` before the newest frame are dropped. */
  private capMs: number;

  constructor(capMs: number = RECORD_MS) {
    this.capMs = capMs;
  }

  push(f: Frame): void {
    this.frames.push({
      t: Math.round(f.t * 10) / 10,
      hands: f.hands.map((h) => ({ handedness: h.handedness, score: r4(h.score), landmarks: h.landmarks.map((p) => [r4(p.x), r4(p.y), r4(p.z)]) })),
    });
    while (this.frames.length && f.t - this.frames[0].t > this.capMs) this.frames.shift();
  }

  get length(): number {
    return this.frames.length;
  }

  clear(): void {
    this.frames = [];
  }

  /** Landmarks as [x, y, z] triples in raw (unmirrored) camera space, 4 decimals. */
  toJSON(): string {
    return JSON.stringify({ format: "friday-gesture-recording", version: 1, frames: this.frames });
  }
}
