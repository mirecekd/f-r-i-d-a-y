// frontend/src/ui/gesturelab.ts - gesture lab panel (`?gesturelab` or Shift+L): live numbers, tuning sliders, 20 s recording download.
import "./gesturelab.css";
import type { Frame } from "../gesture/hand";
import { applyLabSettings, LabModel, loadLabSettings, saveLabSettings, type LabSettings, type LabSnapshot } from "../gesture/lab";
import type { GestureEvent } from "../gesture/events";
import type { Slot } from "../gesture/tracks";
import { Recorder } from "../gesture/recorder";
import { GestureProbe } from "./gestureprobe";

interface Tunable { key: Exclude<keyof LabSettings, "dwell" | "flatten">; label: string; min: number; max: number; step: number }

const TUNABLES: Tunable[] = [
  { key: "minCutoff", label: "mincutoff", min: 0.2, max: 4, step: 0.05 },
  { key: "beta", label: "beta", min: 0, max: 0.1, step: 0.001 },
  { key: "pinchOn", label: "pinch on", min: 0.15, max: 0.6, step: 0.01 },
  { key: "pinchOff", label: "pinch off", min: 0.25, max: 0.9, step: 0.01 },
];

export class GestureLab {
  private el = document.createElement("div");
  private live = document.createElement("pre");
  private model = new LabModel();
  private rec = new Recorder();
  private settings = loadLabSettings();
  private recording = true;
  readonly probe = new GestureProbe();

  constructor(private filter: { params: { minCutoff: number; beta: number } }) {
    this.el.id = "gesturelab";
    this.el.hidden = true;
    const title = document.createElement("div");
    title.className = "gl-title";
    title.textContent = "GESTURE LAB";
    this.el.append(title, this.live, ...TUNABLES.map((t) => this.slider(t)), this.checkBox("dwell", " dwell select 0.8 s"), this.checkBox("flatten", " flatten (two still flat hands)"), this.recordButton(), this.probeButton());
    document.body.appendChild(this.el);
    applyLabSettings(this.settings, this.filter);
  }

  /** Adds a control row to the panel (used for the reticle label checkbox). */
  addRow(row: HTMLElement): void {
    this.el.append(row);
  }

  get visible(): boolean {
    return !this.el.hidden;
  }

  toggle(show = this.el.hidden): void {
    this.el.hidden = !show;
  }

  /** Attaches the keyboard toggle (Shift+L) and, with the URL flag, opens the panel at once. */
  static install(make: () => GestureLab, flag: boolean, isOn: () => boolean): void {
    let lab: GestureLab | null = null;
    const get = (): GestureLab => (lab ??= make());
    if (flag) get().toggle(true);
    if (new URLSearchParams(location.search).has("gestureprobe")) get().probe.toggle(true);
    addEventListener("keydown", (e) => {
      if (!(e.shiftKey && e.key.toLowerCase() === "l") || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (isOn() || lab) get().toggle();
    });
    GestureLab.current = () => lab;
  }

  static current: () => GestureLab | null = () => null;

  /** Called for every detection frame (always records; renders only while the panel is open). */
  frame(f: Frame, slots: readonly Slot[], mode: string, events: GestureEvent[]): void {
    if (this.recording) this.rec.push(f);
    this.probe.frame(f);
    const snap = this.model.observe(f, slots, mode, events);
    if (!this.el.hidden) this.live.textContent = render(snap);
  }

  private slider(t: Tunable): HTMLElement {
    const row = document.createElement("label");
    row.className = "gl-row";
    const name = document.createElement("span");
    const input = document.createElement("input");
    input.type = "range";
    input.min = String(t.min);
    input.max = String(t.max);
    input.step = String(t.step);
    input.value = String(this.settings[t.key]);
    const show = (): void => void (name.textContent = `${t.label} ${Number(input.value).toFixed(3)}`);
    input.oninput = () => {
      this.settings = { ...this.settings, [t.key]: Number(input.value) };
      saveLabSettings(this.settings);
      applyLabSettings(this.settings, this.filter);
      show();
    };
    show();
    row.append(name, input);
    return row;
  }

  private checkBox(key: "dwell" | "flatten", text: string): HTMLElement {
    const row = document.createElement("label");
    row.className = "gl-row";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = this.settings[key];
    cb.onchange = () => {
      this.settings = { ...this.settings, [key]: cb.checked };
      saveLabSettings(this.settings);
      applyLabSettings(this.settings, this.filter);
    };
    row.append(cb, text);
    return row;
  }

  private probeButton(): HTMLElement {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "gl-rec";
    b.textContent = "Probe";
    b.onclick = () => this.probe.toggle();
    return b;
  }

  private recordButton(): HTMLElement {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "gl-rec";
    b.textContent = "Record (last 20 s)";
    b.onclick = () => {
      const url = URL.createObjectURL(new Blob([this.rec.toJSON()], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "gesture-recording.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
    return b;
  }
}

const f1 = (v: number, w = 5): string => v.toFixed(2).padStart(w);

function render(s: LabSnapshot): string {
  const lines = [`fps ${s.fps.toFixed(0)}  hands ${s.hands.length}  mode ${s.mode}`];
  s.hands.forEach((h, i) => {
    lines.push(`#${i} ${h.pose.padEnd(5)} pinch ${f1(h.pinchRatio)} curled ${h.curled}  score ${f1(h.score)}`);
    lines.push(`   ${h.fingers}`);
    lines.push(`   palm ${f1(h.palm * 100)}%  d300 ${h.palmChangePct.toFixed(0).padStart(4)}%  speed ${f1(h.speed)}/s`);
  });
  lines.push("events:", ...s.events.map((e) => `  ${e}`));
  return lines.join("\n");
}
