// frontend/src/gesture/wavetween.ts - a wave stroke orbits the camera around the scene by a fixed angle, tweened.
import { orbit, snapshot, type CamRig } from "./cammove.ts";

/** Camera orbit per wave stroke, degrees. */
export const WAVE_ORBIT_DEG = 25;
export const WAVE_TWEEN_MS = 450;
const ease = (k: number): number => 1 - (1 - k) * (1 - k);

type Frame = (cb: (t: number) => void) => unknown;

export class WaveTween {
  private run = 0;
  private rig: CamRig;
  private now: () => number;
  private frame: Frame;

  constructor(rig: CamRig, now: () => number = () => performance.now(), frame: Frame = (cb) => requestAnimationFrame(cb)) {
    this.rig = rig;
    this.now = now;
    this.frame = frame;
  }

  /** dir +1 turns the scene to the right on screen, -1 to the left; a running tween is replaced and continues from the current view. */
  start(dir: number): void {
    const id = ++this.run;
    const from = snapshot(this.rig);
    const t0 = this.now();
    const angle = (Math.sign(dir) * WAVE_ORBIT_DEG * Math.PI) / 180;
    const tick = (): void => {
      if (id !== this.run) return;
      const k = Math.min(1, (this.now() - t0) / WAVE_TWEEN_MS);
      orbit(this.rig, from, angle * ease(k));
      if (k < 1) this.frame(tick);
    };
    tick();
  }

  cancel(): void {
    this.run++;
  }
}
