// frontend/src/gesture/oneeuro.ts - One Euro filter (Casiez et al. 2012) for 2D points with explicit timestamps (pure).

/** Speed is measured in percent of the view per second (so beta 0.015 is a useful size), cutoffs in Hz. */
export interface OneEuroParams { minCutoff: number; beta: number; dCutoff: number }

export const ONE_EURO_DEFAULTS: OneEuroParams = { minCutoff: 1.2, beta: 0.015, dCutoff: 1.0 };

const SPEED_UNIT = 100;
const smoothingFactor = (dt: number, cutoff: number): number => 1 / (1 + 1 / (2 * Math.PI * cutoff) / dt);

export interface Point2 { x: number; y: number }

/** Low-pass whose cutoff rises with the point speed: still hand = strong smoothing, fast hand = little lag. */
export class OneEuro2D {
  private last: { t: number; raw: Point2; out: Point2; speed: Point2 } | null = null;

  params: OneEuroParams;

  constructor(params: OneEuroParams = { ...ONE_EURO_DEFAULTS }) {
    this.params = params;
  }

  /** Filters p at time t (ms). A repeated or older timestamp returns the previous output unchanged (no division by zero). */
  filter(p: Point2, t: number): Point2 {
    const s = this.last;
    if (!s) {
      this.last = { t, raw: { ...p }, out: { ...p }, speed: { x: 0, y: 0 } };
      return { ...p };
    }
    const dt = (t - s.t) / 1000;
    if (!(dt > 0)) return { ...s.out };
    const ad = smoothingFactor(dt, this.params.dCutoff);
    const speed = {
      x: s.speed.x + ad * ((p.x - s.raw.x) / dt - s.speed.x),
      y: s.speed.y + ad * ((p.y - s.raw.y) / dt - s.speed.y),
    };
    const cutoff = this.params.minCutoff + this.params.beta * Math.hypot(speed.x, speed.y) * SPEED_UNIT;
    const a = smoothingFactor(dt, cutoff);
    const out = { x: s.out.x + a * (p.x - s.out.x), y: s.out.y + a * (p.y - s.out.y) };
    this.last = { t, raw: { ...p }, out, speed };
    return { ...out };
  }

  reset(): void {
    this.last = null;
  }
}
