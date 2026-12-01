// frontend/src/gesture/lab.ts - pure model of the gesture lab: live per-hand numbers, event log, tunable settings (no DOM).
import type { GestureEvent } from "./events.ts";
import { dist, fingersExtended, palmSize, pinchRatio, tuning, type Frame } from "./hand.ts";
import { ONE_EURO_DEFAULTS } from "./oneeuro.ts";
import { pairTuning } from "./openpair.ts";
import { pointerTuning } from "./pointer.ts";
import type { Slot } from "./tracks.ts";

const KEY = "friday.gesturelab";
const PALM_WINDOW_MS = 300;
const LOG_MAX = 10;

export interface LabSettings { minCutoff: number; beta: number; pinchOn: number; pinchOff: number; dwell: boolean; flatten: boolean }

export const LAB_DEFAULTS: LabSettings = {
  minCutoff: ONE_EURO_DEFAULTS.minCutoff,
  beta: ONE_EURO_DEFAULTS.beta,
  pinchOn: 0.45,
  pinchOff: 0.6,
  dwell: true,
  flatten: false,
};

export interface HandRow {
  pose: string;
  pinchRatio: number;
  curled: number;
  fingers: string;
  palm: number;
  palmChangePct: number;
  speed: number;
  score: number;
}

export interface LabSnapshot { fps: number; hands: HandRow[]; mode: string; events: string[] }

export function loadLabSettings(): LabSettings {
  try {
    const { push: _ignored, ...saved } = JSON.parse(localStorage.getItem(KEY) ?? "{}"); // old saves may carry a dropped `push` key
    return { ...LAB_DEFAULTS, ...saved };
  } catch {
    return { ...LAB_DEFAULTS };
  }
}

export function saveLabSettings(s: LabSettings): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    /* storage may be unavailable: the values then last for this page only */
  }
}

/** Pushes the settings into the live tunables (hand thresholds, pointer dwell, flatten flag) and the pointer's One Euro filter. */
export function applyLabSettings(s: LabSettings, filter: { params: { minCutoff: number; beta: number } }): void {
  filter.params.minCutoff = s.minCutoff;
  filter.params.beta = s.beta;
  tuning.pinchOn = s.pinchOn;
  tuning.pinchOff = Math.max(s.pinchOff, s.pinchOn + 0.02);
  pointerTuning.dwell = s.dwell;
  pairTuning.flatten = s.flatten;
}

const FINGER_KEYS = ["thumb", "index", "middle", "ring", "pinky"] as const;

export class LabModel {
  private times: number[] = [];
  private palms: { t: number; v: number }[][] = [[], []];
  private tips: ({ x: number; y: number; t: number } | null)[] = [null, null];
  private log: string[] = [];

  /** Call once per frame with the slots after the logic ran and the events it produced. */
  observe(f: Frame, slots: readonly Slot[], mode: string, events: GestureEvent[]): LabSnapshot {
    this.times = [...this.times.filter((t) => f.t - t <= 1000), f.t];
    for (const e of events) {
      if (e.type === "point" || e.type === "move") continue;
      this.log = [`${(f.t / 1000).toFixed(1)}s ${e.type} ${e.value.toFixed(2)}`, ...this.log].slice(0, LOG_MAX);
    }
    const hands = slots.map((s, i) => this.row(s, i, f));
    return { fps: this.times.length > 1 ? ((this.times.length - 1) * 1000) / (f.t - this.times[0]) : 0, hands, mode, events: this.log };
  }

  private row(s: Slot, i: number, f: Frame): HandRow {
    const palm = palmSize(s.lm);
    const hist = (this.palms[i] = [...this.palms[i].filter((h) => f.t - h.t <= PALM_WINDOW_MS), { t: f.t, v: palm }]);
    const old = hist[0].v;
    const tip = s.lm[8];
    const prev = this.tips[i];
    const speed = prev && f.t > prev.t ? (dist(tip, prev) / ((f.t - prev.t) / 1000)) : 0;
    this.tips[i] = { x: tip.x, y: tip.y, t: f.t };
    const ext = fingersExtended(s.lm);
    const det = f.hands.length ? Math.max(...f.hands.map((h) => h.score)) : 0;
    return {
      pose: s.pose,
      pinchRatio: pinchRatio(s.lm),
      curled: FINGER_KEYS.filter((k) => k !== "thumb" && !ext[k]).length,
      fingers: FINGER_KEYS.map((k) => `${k[0]}${ext[k] ? "+" : "-"}`).join(" "),
      palm,
      palmChangePct: (palm / old - 1) * 100,
      speed,
      score: det,
    };
  }
}
