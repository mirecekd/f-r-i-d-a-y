// frontend/src/gesture/zone.ts - active zone: the central part of the camera view stretched to the whole screen (pure).
import type { Point2 } from "./oneeuro.ts";

export interface Zone { x0: number; x1: number; y0: number; y1: number }

/** The hand usually stays in the lower-middle of the view, so the zone sits a bit low. */
export const DEFAULT_ZONE: Zone = { x0: 0.18, x1: 0.82, y0: 0.12, y1: 0.78 };

const clamp01 = (v: number): number => Math.min(1, Math.max(0, v));

/** Maps a normalised view point to normalised screen coordinates (0..1, clamped) so the corners are reachable without leaving the view. */
export function mapToScreen(p: Point2, zone: Zone = DEFAULT_ZONE): Point2 {
  return { x: clamp01((p.x - zone.x0) / (zone.x1 - zone.x0)), y: clamp01((p.y - zone.y0) / (zone.y1 - zone.y0)) };
}
