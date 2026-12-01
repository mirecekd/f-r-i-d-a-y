// frontend/src/ui/browsepanel_logic.ts - pure helpers of the browser window (frame throttling, size and position clamping)

export const MIN_W = 280;
export const MIN_H = 200;
export const FRAME_GAP_MS = 250;

export interface Box { x: number; y: number; w: number; h: number }

/** Keeps the size between the minimum and the viewport (minus a margin). */
export function clampSize(w: number, h: number, vw: number, vh: number): { w: number; h: number } {
  return { w: Math.round(Math.min(Math.max(w, MIN_W), Math.max(MIN_W, vw - 16))), h: Math.round(Math.min(Math.max(h, MIN_H), Math.max(MIN_H, vh - 16))) };
}

/** Keeps at least the title bar (48 px wide, 32 px high) of the window inside the viewport. */
export function clampPos(x: number, y: number, w: number, vw: number, vh: number): { x: number; y: number } {
  return { x: Math.round(Math.min(Math.max(x, 48 - w), vw - 48)), y: Math.round(Math.min(Math.max(y, 0), vh - 32)) };
}

/** Decides which incoming frames are drawn: at most one per FRAME_GAP_MS, but the newest one is never lost (`pending`). */
export class FrameGate {
  private last = -Infinity;
  pending: string | null = null;

  /** True when `frame` should be drawn now; otherwise it is remembered as the pending frame. */
  offer(frame: string, now: number): boolean {
    if (now - this.last >= FRAME_GAP_MS) {
      this.last = now;
      this.pending = null;
      return true;
    }
    this.pending = frame;
    return false;
  }

  /** The remembered frame once the gap has passed (call from a timer), else null. */
  take(now: number): string | null {
    if (this.pending === null || now - this.last < FRAME_GAP_MS) return null;
    const frame = this.pending;
    this.pending = null;
    this.last = now;
    return frame;
  }
}

export function b64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}
