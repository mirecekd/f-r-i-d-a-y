// frontend/src/gesture/pick_logic.ts - which object a hand pinch holds: the single selected object wins over the one under the fingers (pure, tested in node).
import { dragTargetId } from "../scene/drag_logic.ts";

/** A pinch starting this soon after a `select` event does not pick anything under the fingers (the hand often closes while the ring still shows). */
export const SELECT_GUARD_MS = 300;

export interface PickQuery {
  /** Ids of the current selection. */
  selection: readonly string[];
  /** Object under the pinch (player.pickAt), if any. */
  underPinch: string | undefined;
  /** Milliseconds since the last `select` event; Infinity when there was none. */
  sinceSelectMs: number;
  exists(id: string): boolean;
  parentOf(id: string): string | undefined;
  kindOf(id: string): string | undefined;
}

export interface PickResult {
  /** Object the grab holds; undefined = nothing (the camera pans). */
  id: string | undefined;
  /** True when the held object comes from the selection, not from the pick under the fingers. */
  fromSelection: boolean;
}

/** Exactly one selected, still existing id: that object's top-level drag target (or nothing for ws: objects and links). Otherwise the pick under the pinch, unless the select guard applies. */
export function pickHeld(q: PickQuery): PickResult {
  const only = q.selection.length === 1 ? q.selection[0] : undefined;
  if (only !== undefined && q.exists(only)) {
    const target = dragTargetId(only, q.parentOf, q.kindOf);
    return { id: target && q.exists(target) ? target : undefined, fromSelection: true };
  }
  if (q.sinceSelectMs < SELECT_GUARD_MS) return { id: undefined, fromSelection: false };
  return { id: q.underPinch, fromSelection: false };
}
