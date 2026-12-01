// frontend/src/scene/drag.ts - press on an object and drag: it follows the pointer in the screen plane; the server learns the final position.
import * as THREE from "three";
import type { Op } from "./types";
import { dragPosition, dragStarted, dragTargetId, round3, shouldStartDrag, worldPerPixel, type Vec3 } from "./drag_logic";

const TWEEN_MS = 75;
const MAX_APPLY_PER_SECOND = 30;
const HOVER_PICK_MS = 50;

export interface DragPlayer {
  entries: Map<string, { pos: THREE.Vector3; obj: { parent?: string; kind: string }; node: THREE.Object3D }>;
  apply(ops: Op[]): void;
  selection: { ids: string[]; pickClient(x: number, y: number): string | undefined; choose(ids: string[]): void; ignoreTap: boolean };
}

interface Active {
  pointerId: number;
  id: string;
  startPx: [number, number];
  startPos: Vec3;
  right: Vec3;
  up: Vec3;
  perPx: number;
  started: boolean;
  last: Vec3;
}

const v3 = (v: THREE.Vector3): Vec3 => [v.x, v.y, v.z];

/** Mouse and touch (one finger) drag of scene objects. Empty space and Alt/Ctrl/Meta presses keep orbiting or the entity bar. */
export class ObjectDrag {
  private active: Active | null = null;
  private pointers = new Set<number>();
  private applyTimer = 0;
  private lastApply = 0;
  private lastHover = 0;

  constructor(
    private canvas: HTMLElement,
    private camera: THREE.PerspectiveCamera,
    private controls: { enabled: boolean },
    private player: DragPlayer,
    private send: (m: { t: string; id: string; pos: Vec3 }) => void,
  ) {
    canvas.addEventListener("pointerdown", (e) => this.down(e), true); // capture: before OrbitControls reads the press
    canvas.addEventListener("pointermove", (e) => this.hover(e));
    canvas.addEventListener("lostpointercapture", (e) => this.active?.pointerId === e.pointerId && this.finish(e, false));
    addEventListener("pointermove", (e) => this.move(e));
    addEventListener("pointerup", (e) => this.up(e));
    addEventListener("pointercancel", (e) => this.cancelFor(e));
    addEventListener("keydown", (e) => e.key === "Escape" && this.abort());
    addEventListener("blur", () => this.abort());
  }

  private target(hit: string | undefined): string | undefined {
    if (!hit) return undefined;
    const en = this.player.entries;
    return dragTargetId(hit, (id) => en.get(id)?.obj.parent, (id) => en.get(id)?.obj.kind);
  }

  private down(e: PointerEvent): void {
    this.pointers.add(e.pointerId);
    if (this.pointers.size > 1) return this.abort(); // a second finger: pinch / pan belong to the camera
    const hit = this.player.selection.pickClient(e.clientX, e.clientY);
    const id = this.target(hit);
    if (!id || !shouldStartDrag(hit, e.button, e.pointerType, e)) return;
    const en = this.player.entries.get(id);
    if (!en) return;
    const forward = new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 2).negate();
    const depth = en.node.getWorldPosition(new THREE.Vector3()).sub(this.camera.position).dot(forward);
    this.controls.enabled = false;
    this.active = {
      pointerId: e.pointerId, id, startPx: [e.clientX, e.clientY], startPos: v3(en.pos), started: false, last: v3(en.pos),
      right: v3(new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 0)),
      up: v3(new THREE.Vector3().setFromMatrixColumn(this.camera.matrixWorld, 1)),
      perPx: worldPerPixel(depth, this.camera.fov, this.canvas.clientHeight),
    };
  }

  private move(e: PointerEvent): void {
    const a = this.active;
    if (!a || e.pointerId !== a.pointerId) return;
    try {
      if (!a.started) {
        if (!dragStarted(a.startPx[0], a.startPx[1], e.clientX, e.clientY)) return;
        a.started = true;
        this.player.selection.ignoreTap = true;
        if (this.player.selection.ids.length !== 1 || this.player.selection.ids[0] !== a.id) this.player.selection.choose([a.id]);
        this.canvas.classList.add("dragging");
        try { this.canvas.setPointerCapture(e.pointerId); } catch { /* synthetic pointer: no capture, window listeners still work */ }
      }
      a.last = dragPosition(a.startPx, [e.clientX, e.clientY], a.startPos, a.right, a.up, a.perPx);
      this.schedule();
    } catch (err) {
      this.finish(e, false);
      throw err;
    }
  }

  /** At most MAX_APPLY_PER_SECOND scene updates per second while dragging. */
  private schedule(): void {
    if (this.applyTimer) return;
    const wait = Math.max(0, 1000 / MAX_APPLY_PER_SECOND - (performance.now() - this.lastApply));
    this.applyTimer = window.setTimeout(() => {
      this.applyTimer = 0;
      if (this.active?.started) this.show(this.active.last, TWEEN_MS);
    }, wait);
  }

  private show(pos: Vec3, ms: number): void {
    const a = this.active;
    if (!a) return;
    this.lastApply = performance.now();
    this.player.apply([{ op: "set", id: a.id, props: { pos }, ms }]);
  }

  private up(e: PointerEvent): void {
    this.pointers.delete(e.pointerId);
    if (this.active?.pointerId === e.pointerId) this.finish(e, true);
  }

  private cancelFor(e: PointerEvent): void {
    this.pointers.delete(e.pointerId);
    if (this.active?.pointerId === e.pointerId) this.finish(e, false);
  }

  private abort(): void {
    if (this.active) this.finish(null, false);
  }

  /** Ends the drag. `commit` sends the final position once; otherwise the object goes back to where it was. Controls are ALWAYS re-enabled. */
  private finish(e: PointerEvent | null, commit: boolean): void {
    const a = this.active;
    this.active = null;
    try {
      if (!a) return;
      clearTimeout(this.applyTimer);
      this.applyTimer = 0;
      if (a.started) {
        if (commit) {
          const pos = round3(a.last);
          this.player.apply([{ op: "set", id: a.id, props: { pos }, ms: TWEEN_MS }]);
          this.send({ t: "scene_move", id: a.id, pos });
        } else {
          this.player.apply([{ op: "set", id: a.id, props: { pos: a.startPos }, ms: TWEEN_MS }]);
        }
      }
      if (e) try { this.canvas.releasePointerCapture(e.pointerId); } catch { /* already released */ }
    } finally {
      this.controls.enabled = true;
      this.canvas.classList.remove("dragging");
      setTimeout(() => (this.player.selection.ignoreTap = false), 0); // after the pointerup tap check of the same press
    }
  }

  private hover(e: PointerEvent): void {
    if (this.active || e.pointerType !== "mouse" || e.buttons) return;
    const now = performance.now();
    if (now - this.lastHover < HOVER_PICK_MS) return;
    this.lastHover = now;
    const hit = this.player.selection.pickClient(e.clientX, e.clientY);
    this.canvas.classList.toggle("can-grab", !!this.target(hit) && shouldStartDrag(hit, 0, "mouse", e));
  }
}
