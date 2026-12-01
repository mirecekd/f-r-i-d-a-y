// frontend/src/ui/gestureprobe.ts - guided gesture probe panel (`?gestureprobe` or the lab button "Probe"): two big prompts, auto upload.
import "./gestureprobe.css";
import type { Frame } from "../gesture/hand";
import { ProbeRun, type ProbeView } from "../gesture/probe_run";
import { uploadPayload } from "../gesture/probe_payload";
import { SCENARIOS } from "../gesture/probe_scenarios";

const el = <K extends keyof HTMLElementTagNameMap>(tag: K, cls: string, text = ""): HTMLElementTagNameMap[K] => {
  const e = document.createElement(tag);
  e.className = cls;
  e.textContent = text;
  return e;
};

/** One short sine beep; 880 Hz for a step change, lower for the end. No microphone, nothing is recorded. */
function beep(kind: "step" | "end"): void {
  try {
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    osc.frequency.value = kind === "step" ? 880 : 440;
    osc.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + (kind === "step" ? 0.12 : 0.35));
    osc.onended = () => void ctx.close();
  } catch { /* audio not available: the visual prompt is enough */ }
}

export class GestureProbe {
  private root = el("div", "");
  private select = document.createElement("select");
  private start = el("button", "gp-start", "START");
  private stop = el("button", "gp-stop", "STOP");
  private download = el("button", "gp-download", "Download");
  private prompt = el("div", "gp-prompt");
  private hint = el("div", "gp-hint");
  private fill = el("div", "gp-fill");
  private live = el("div", "gp-live", "hands: 0");
  private status = el("div", "gp-status");
  private run: ProbeRun;
  private timer = 0;
  private now: () => number;

  constructor(now: () => number = () => performance.now(), upload = uploadPayload) {
    this.now = now;
    this.run = new ProbeRun({ upload: (p) => upload(p), beep, render: (v) => this.render(v) });
    this.root.id = "gestureprobe";
    this.root.hidden = true;
    for (const s of SCENARIOS) this.select.append(new Option(`${s.id}: ${s.title}`, s.id));
    const close = el("button", "gp-close", "x");
    close.type = this.start.type = this.stop.type = this.download.type = "button";
    close.onclick = () => this.toggle(false);
    this.start.onclick = () => this.begin();
    this.stop.onclick = () => this.run.stop(this.now());
    this.download.onclick = () => this.save();
    const bar = el("div", "gp-bar");
    bar.append(this.fill);
    this.root.append(close, this.select, this.start, this.stop, this.prompt, this.hint, bar, this.live, this.status, this.download);
    document.body.appendChild(this.root);
    this.render({ phase: "idle", prompt: "Pick a scenario and press START", hint: "Two short tasks, the rest is automatic", fraction: 0, hands: 0, status: "", canDownload: false });
  }

  get visible(): boolean {
    return !this.root.hidden;
  }

  toggle(show = this.root.hidden): void {
    this.root.hidden = !show;
  }

  /** Called for every detection frame from the same hook the lab uses. */
  frame(f: Frame): void {
    this.run.frame(f);
  }

  private begin(): void {
    this.run.start(this.select.value, this.now());
    clearInterval(this.timer);
    this.timer = window.setInterval(() => {
      this.run.tick(this.now());
      if (!this.run.running) clearInterval(this.timer);
    }, 100);
  }

  private render(v: ProbeView): void {
    const active = v.phase !== "idle" && v.phase !== "done";
    this.prompt.textContent = v.prompt;
    this.hint.textContent = v.hint;
    this.fill.style.width = `${Math.round(v.fraction * 100)}%`;
    this.live.textContent = `hands: ${v.hands}`;
    this.status.textContent = v.status;
    this.select.hidden = this.start.hidden = active;
    this.stop.hidden = !active;
    this.download.hidden = !v.canDownload;
  }

  private save(): void {
    const p = this.run.payload;
    if (!p) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(p)], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `probe-${p.scenario}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
