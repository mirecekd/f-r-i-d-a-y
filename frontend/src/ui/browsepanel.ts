// frontend/src/ui/browsepanel.ts
import "./browsepanel.css";
import type { Msg, Net } from "../net";
import { FrameGate, b64ToBytes, clampPos, clampSize } from "./browsepanel_logic";

/** Floating glass window of a `browse_task` run: latest frame, status line, Stop (sends `stop`), Close. Server text only via textContent. */
export class BrowsePanel {
  private root?: HTMLElement;
  private img?: HTMLImageElement;
  private status?: HTMLElement;
  private stopBtn?: HTMLButtonElement;
  private url?: string;
  private id = "";
  private gate = new FrameGate();
  private timer = 0;
  private x = 24;
  private y = 90;
  private w = 640;
  private h = 460;

  constructor(private net: Net) {}

  handle(m: Msg): void {
    if (m.t === "browse_open") this.open(String(m.id), String(m.title ?? "Browser"));
    else if (m.id !== this.id || !this.root) return;
    else if (m.t === "browse_frame") this.frame(String(m.jpeg_b64), String(m.note ?? ""));
    else if (m.t === "browse_done") this.done(m.ok === true, String(m.summary ?? ""));
  }

  private open(id: string, title: string): void {
    this.close();
    this.id = id;
    const root = document.createElement("div");
    root.className = "bp";
    const bar = document.createElement("div");
    bar.className = "bp-bar";
    const name = document.createElement("span");
    name.className = "bp-title";
    name.textContent = title;
    this.stopBtn = this.button("Stop", () => this.net.send({ t: "stop" }));
    const closeBtn = this.button("Close", () => this.close());
    bar.append(name, this.stopBtn, closeBtn);
    this.img = document.createElement("img");
    this.img.className = "bp-img";
    this.img.alt = "Browser view";
    this.status = document.createElement("div");
    this.status.className = "bp-status";
    this.status.textContent = "Starting";
    const grip = document.createElement("div");
    grip.className = "bp-grip";
    root.append(bar, this.img, this.status, grip);
    document.body.append(root);
    this.root = root;
    this.layout();
    this.drag(bar, (dx, dy, o) => this.move(o.x + dx, o.y + dy));
    this.drag(grip, (dx, dy, o) => this.resize(o.w + dx, o.h + dy));
    this.timer = window.setInterval(() => {
      const f = this.gate.take(performance.now());
      if (f) this.show(f);
    }, 120);
  }

  private frame(b64: string, note: string): void {
    if (this.status && note) this.status.textContent = note;
    if (this.gate.offer(b64, performance.now())) this.show(b64);
  }

  private show(b64: string): void {
    if (!this.img) return;
    const next = URL.createObjectURL(new Blob([b64ToBytes(b64) as BlobPart], { type: "image/jpeg" }));
    this.img.src = next;
    if (this.url) URL.revokeObjectURL(this.url);
    this.url = next;
  }

  private done(ok: boolean, summary: string): void {
    const last = this.gate.take(Infinity);
    if (last) this.show(last);
    if (this.status) this.status.textContent = `${ok ? "done" : "stopped"}: ${summary}`;
    if (this.stopBtn) this.stopBtn.disabled = true;
    clearInterval(this.timer);
  }

  private close(): void {
    clearInterval(this.timer);
    if (this.url) URL.revokeObjectURL(this.url);
    this.url = undefined;
    this.root?.remove();
    this.root = undefined;
    this.id = "";
  }

  private button(label: string, on: () => void): HTMLButtonElement {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "bp-btn";
    b.textContent = label;
    b.onclick = on;
    return b;
  }

  private move(x: number, y: number): void {
    ({ x: this.x, y: this.y } = clampPos(x, y, this.w, innerWidth, innerHeight));
    this.layout();
  }

  private resize(w: number, h: number): void {
    ({ w: this.w, h: this.h } = clampSize(w, h, innerWidth, innerHeight));
    this.layout();
  }

  private layout(): void {
    if (!this.root) return;
    Object.assign(this.root.style, { left: `${this.x}px`, top: `${this.y}px`, width: `${this.w}px`, height: `${this.h}px` });
  }

  private drag(handle: HTMLElement, apply: (dx: number, dy: number, start: { x: number; y: number; w: number; h: number }) => void): void {
    handle.addEventListener("pointerdown", (e) => {
      if ((e.target as HTMLElement).closest("button")) return;
      e.preventDefault();
      handle.setPointerCapture(e.pointerId);
      const start = { x: this.x, y: this.y, w: this.w, h: this.h };
      const sx = e.clientX;
      const sy = e.clientY;
      const mv = (ev: PointerEvent) => apply(ev.clientX - sx, ev.clientY - sy, start);
      const up = () => {
        handle.removeEventListener("pointermove", mv);
        handle.removeEventListener("pointerup", up);
        handle.removeEventListener("pointercancel", up);
      };
      handle.addEventListener("pointermove", mv);
      handle.addEventListener("pointerup", up);
      handle.addEventListener("pointercancel", up);
    });
  }
}
