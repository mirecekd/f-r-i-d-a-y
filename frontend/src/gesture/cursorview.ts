// frontend/src/gesture/cursorview.ts - what the mapper needs from the on-screen hand cursor (implemented in ui/gesturecursor.ts).
export interface CursorView {
  /** Shows the cursor at normalised screen coordinates; progress 0..1 is the dwell timer. */
  move(x: number, y: number, progress: number): void;
  /** Cursor over an object (id for the label) or over nothing. */
  hover(id: string | undefined): void;
  pulse(): void;
  hide(): void;
}
