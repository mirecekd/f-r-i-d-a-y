// frontend/src/gesture/events.ts - the event vocabulary shared by logic.ts, mapper.ts and the demo driver.

export type GestureType = "grab" | "move" | "release" | "scale" | "rotate" | "close" | "flatten" | "stop" | "idle" | "point" | "unpoint" | "select" | "camzoom" | "camturn" | "wave";

/** Normalised (0..1) point in the mirrored camera view, which has the same orientation as the screen. */
export interface Anchor { x: number; y: number }

/**
 * value by type: scale = ratio to the start distance; rotate = angle in radians since the two-hand start (unwrapped);
 * flatten = 0..1 proportional to the hand spread; move = distance from the grab point; close = 1 when it cancels an
 * active grab, else 0; the others carry 0 (stop: 1). `delta` (move only) is the anchor step since the last move.
 * point = the index finger points, value 1, anchor = filtered fingertip in screen coordinates (active zone applied),
 * `progress` = 0..1 of the dwell timer; unpoint = pointing ended (anchor = last cursor); select = the object under the
 * anchor is chosen (value 1 = pushed toward the camera, 2 = dwell; anchor = where the finger aimed).
 * Two open hands moving = camera: `grab` with value 3 starts the session (the same `move` pan and `release` apply), camzoom = ratio of the
 * wrist distance to the start, camturn = unwrapped change of the line angle between the hands (radians). wave = one hand swung sideways:
 * value = dominant direction (+1 right, -1 left on screen), `amplitude` = mean swing in view widths.
 */
export interface GestureEvent {
  type: GestureType;
  value: number;
  anchor: Anchor;
  delta?: Anchor;
  /** point only: dwell progress 0..1. */
  progress?: number;
  /** wave only: mean swing in view widths. */
  amplitude?: number;
}

export const ZERO: Anchor = { x: 0.5, y: 0.5 };
