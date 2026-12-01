// frontend/src/gesture/pointing.ts - mapper part for point / unpoint / select: hover feedback and selection through the same path as a mouse click.
import type { GestureEvent } from "./events";
import type { CursorView } from "./cursorview";

export const PICK_EVERY_MS = 80;

export interface PointingHook {
  player: {
    pickAt(nx: number, ny: number): string | undefined;
    selection: { ids: string[]; set(ids: string[]): void; onChange: (ids: string[]) => void };
  };
  cursor?: CursorView;
}

/** True when an open view panel (DOM) is under the normalised screen point, so the 3D scene must not receive the gesture. */
export function panelUnder(nx: number, ny: number): boolean {
  if (typeof document === "undefined") return false;
  return !!document.elementFromPoint(nx * innerWidth, ny * innerHeight)?.closest(".vp");
}

export class Pointing {
  private lastPick = -Infinity;
  private hover: string | undefined;

  private hook: PointingHook;
  private now: () => number;

  constructor(hook: PointingHook, now: () => number) {
    this.hook = hook;
    this.now = now;
  }

  point(e: GestureEvent): void {
    const c = this.hook.cursor;
    c?.move(e.anchor.x, e.anchor.y, e.progress ?? 0);
    const t = this.now();
    if (t - this.lastPick < PICK_EVERY_MS) return;
    this.lastPick = t;
    this.hover = panelUnder(e.anchor.x, e.anchor.y) ? undefined : this.hook.player.pickAt(e.anchor.x, e.anchor.y);
    c?.hover(this.hover);
  }

  unpoint(): void {
    this.hover = undefined;
    this.hook.cursor?.hide();
  }

  /** Selects the object under the anchor; empty space clears; a panel under the anchor swallows it. */
  select(e: GestureEvent): void {
    this.hook.cursor?.pulse();
    if (panelUnder(e.anchor.x, e.anchor.y)) return;
    const id = this.hook.player.pickAt(e.anchor.x, e.anchor.y);
    const sel = this.hook.player.selection;
    const ids = id ? [id] : [];
    sel.set(ids);
    sel.onChange(ids);
  }
}
