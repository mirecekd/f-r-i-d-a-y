// frontend/src/ui/deck_gesture.ts
import type { GestureEvent } from "../gesture/events";
import type { CursorView } from "../gesture/cursorview";
import { clampScroll, ScrollMotion } from "./deck_scroll";

const FRAME_MS = 16;

/**
 * Hand adapter of the Deck panel. It consumes the existing gesture events while the panel is open and the hand is over it:
 * point = hover a row, select (dwell or push) = tap what is under the finger, a one-hand pinch drag (grab 1, move, release) = scroll the list with inertia.
 * `handle` returns true when it consumed the event; false lets the 3D scene mapper have it. The recogniser is not touched.
 */
export class DeckHand {
  private motion = new ScrollMotion();
  private dragging = false;
  private lastT = 0;
  private raf = 0;
  private hovered: HTMLElement | null = null;

  constructor(
    private panel: HTMLElement,
    private list: HTMLElement,
    private now: () => number = () => performance.now(),
  ) {}

  handle(e: GestureEvent, cursor?: CursorView): boolean {
    if (this.panel.hidden) { this.stop(); return false; }
    const x = e.anchor.x * innerWidth, y = e.anchor.y * innerHeight;
    const inside = this.inside(x, y);
    switch (e.type) {
      case "point":
        if (!inside) {
          this.unhover(cursor);
          return false;
        }
        cursor?.move(e.anchor.x, e.anchor.y, e.progress ?? 0);
        this.hover(x, y, cursor);
        return true;
      case "unpoint":
        this.unhover(cursor);
        return false;
      case "select":
        if (!inside) return false;
        cursor?.pulse();
        this.tap(x, y);
        return true;
      case "grab":
        if (e.value !== 1 || !inside) return false;
        this.dragging = true;
        this.stopGlide();
        this.motion.setRange(this.list.scrollTop, this.list.scrollHeight - this.list.clientHeight);
        this.motion.grab();
        this.lastT = this.now();
        return true;
      case "move": {
        if (!this.dragging) return false;
        const t = this.now();
        this.motion.drag((e.delta?.y ?? 0) * innerHeight, t - this.lastT);
        this.lastT = t;
        this.list.scrollTop = this.motion.top;
        cursor?.move(e.anchor.x, e.anchor.y, 0);
        return true;
      }
      case "release":
        if (!this.dragging) return false;
        this.dragging = false;
        cursor?.hide();
        this.glide();
        return true;
      case "close":
        if (!this.dragging) return false;
        this.dragging = false;
        this.motion.grab();
        cursor?.hide();
        return true;
      default:
        return false;
    }
  }

  private inside(x: number, y: number): boolean {
    const r = this.panel.getBoundingClientRect();
    return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
  }

  private hover(x: number, y: number, cursor?: CursorView): void {
    const row = document.elementFromPoint(x, y)?.closest<HTMLElement>(".dk-row, .dk-folder") ?? null;
    if (row !== this.hovered) {
      this.hovered?.classList.remove("hand");
      row?.classList.add("hand");
      this.hovered = row;
    }
    cursor?.hover(row?.querySelector(".dk-title, .dk-fname")?.textContent ?? undefined);
  }

  private unhover(cursor?: CursorView): void {
    this.hovered?.classList.remove("hand");
    this.hovered = null;
    cursor?.hover(undefined);
  }

  /** Taps the control under the finger; a tap on the thumbnail or empty row space opens the row like a click on its title. */
  private tap(x: number, y: number): void {
    const hit = document.elementFromPoint(x, y);
    const target = hit?.closest<HTMLElement>("button, input, .dk-body, .dk-folder, .dk-fchip") ?? hit?.closest(".dk-row")?.querySelector<HTMLElement>(".dk-body");
    if (target && this.panel.contains(target)) target.click();
  }

  private glide(): void {
    const step = (): void => {
      this.raf = 0;
      if (this.panel.hidden || this.dragging) return;
      this.motion.setRange(this.motion.top, this.list.scrollHeight - this.list.clientHeight);
      const more = this.motion.glide(FRAME_MS);
      this.list.scrollTop = clampScroll(this.motion.top, 0, this.list.scrollHeight);
      if (more) this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }

  private stopGlide(): void {
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
  }

  private stop(): void {
    this.dragging = false;
    this.stopGlide();
    this.unhover();
  }
}
