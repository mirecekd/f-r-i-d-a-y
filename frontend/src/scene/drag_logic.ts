// frontend/src/scene/drag_logic.ts - pure maths and rules of the mouse / touch drag of scene objects (no THREE, tested in node).

export type Vec3 = [number, number, number];

/** The pointer must move more than this many pixels from the press before an object starts to follow it. */
export const DRAG_START_PX = 6;
export const MAX_COORD = 1000;
/** Platform and ring objects of a workshop stage use this id prefix and never move. */
export const FIXED_PREFIX = "ws:";

export interface Modifiers { altKey: boolean; ctrlKey: boolean; metaKey: boolean }

/** Left mouse button, or any touch / pen contact (button 0); Alt, Ctrl and Meta stay reserved for the entity bar. */
export function shouldStartDrag(hitId: string | undefined, button: number, pointerType: string, mods: Modifiers): boolean {
  if (!hitId || hitId.startsWith(FIXED_PREFIX)) return false;
  if (mods.altKey || mods.ctrlKey || mods.metaKey) return false;
  if (pointerType === "mouse") return button === 0;
  return pointerType === "touch" || pointerType === "pen";
}

/** The object a drag of `hitId` moves: its top-level ancestor (as selection picks the parent), or undefined for ws: objects and links. */
export function dragTargetId(hitId: string, parentOf: (id: string) => string | undefined, kindOf: (id: string) => string | undefined): string | undefined {
  let top = hitId;
  for (let i = 0; i < 50; i++) {
    const p = parentOf(top);
    if (!p) break;
    top = p;
  }
  if (parentOf(top)) return undefined; // parent cycle
  if (hitId.startsWith(FIXED_PREFIX) || top.startsWith(FIXED_PREFIX) || kindOf(top) === "link") return undefined;
  return top;
}

export function dragStarted(startX: number, startY: number, x: number, y: number): boolean {
  return Math.hypot(x - startX, y - startY) > DRAG_START_PX;
}

export function clampPos(p: Vec3): Vec3 {
  const lim = MAX_COORD - 0.001;
  return p.map((v) => Math.max(-lim, Math.min(lim, Number.isFinite(v) ? v : 0))) as Vec3;
}

/** Three decimals, as sent to the server. */
export const round3 = (p: Vec3): Vec3 => p.map((v) => Math.round(v * 1000) / 1000) as Vec3;

/**
 * New world position of a dragged object: the start position plus the pointer delta in the plane parallel to the screen.
 * `right` / `up` are the camera axes in world space, `worldPerPx` the world size of one screen pixel at the grab depth.
 */
export function dragPosition(startPx: [number, number], nowPx: [number, number], startPos: Vec3, right: Vec3, up: Vec3, worldPerPx: number): Vec3 {
  const dx = (nowPx[0] - startPx[0]) * worldPerPx;
  const dy = -(nowPx[1] - startPx[1]) * worldPerPx; // screen y points down
  return clampPos([0, 1, 2].map((i) => startPos[i] + right[i] * dx + up[i] * dy) as Vec3);
}

/** World size of one screen pixel at `depth` (distance along the view axis) for a vertical field of view. */
export function worldPerPixel(depth: number, fovDeg: number, viewportHeightPx: number): number {
  return (2 * Math.max(depth, 0.01) * Math.tan((fovDeg * Math.PI) / 360)) / Math.max(viewportHeightPx, 1);
}
