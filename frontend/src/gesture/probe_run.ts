// frontend/src/gesture/probe_run.ts - probe controller: clock is injected through tick(now), no DOM, no network of its own.
import type { Frame } from "./hand.ts";
import { Recorder } from "./recorder.ts";
import { buildPayload, type ProbePayload, type StepSpan, type UploadResult } from "./probe_payload.ts";
import { IDLE, nextStep, remaining, scenarioById, startProbe, textFor, type Phase, type ProbeState } from "./probe_scenarios.ts";

export interface ProbeView {
  phase: Phase;
  prompt: string;
  hint: string;
  fraction: number;
  hands: number;
  status: string;
  canDownload: boolean;
}
export interface ProbeDeps {
  upload: (p: ProbePayload) => Promise<UploadResult>;
  beep: (kind: "step" | "end") => void;
  render: (v: ProbeView) => void;
}

export class ProbeRun {
  private state: ProbeState = IDLE;
  private rec = new Recorder(120000);
  private spans: StepSpan[] = [];
  private hands = 0;
  private status = "";
  private last: ProbePayload | null = null;
  private lastNow = 0;

  private deps: ProbeDeps;

  constructor(deps: ProbeDeps) {
    this.deps = deps;
  }

  get running(): boolean {
    return this.state.phase !== "idle" && this.state.phase !== "done";
  }

  get payload(): ProbePayload | null {
    return this.last;
  }

  frame(f: Frame): void {
    if (!this.running) return;
    this.rec.push(f);
    this.hands = f.hands.length;
  }

  start(id: string, now: number): void {
    const sc = scenarioById(id);
    if (!sc || this.running) return;
    this.rec.clear();
    this.spans = [];
    this.last = null;
    this.status = "";
    this.state = startProbe(sc, now);
    this.deps.beep("step");
    this.emit(now);
  }

  tick(now: number): void {
    if (!this.running) return;
    const before = this.state.phase;
    this.state = nextStep(this.state, now);
    if (this.state.phase !== before) this.onPhase(before, this.state.phase, now);
    this.emit(now);
  }

  /** STOP: the frames recorded so far are uploaded too. */
  stop(now: number): void {
    if (!this.running) return;
    this.closeSpan(now);
    this.state = { ...this.state, phase: "done" };
    this.status = "Cancelled, uploading...";
    void this.finish(now);
  }

  private onPhase(from: Phase, to: Phase, now: number): void {
    const steps = this.state.scenario?.steps;
    if (from === "step1" || from === "step2") this.closeSpan(this.state.phaseStartMs);
    if ((to === "step1" || to === "step2") && steps) this.spans.push({ label: steps[to === "step1" ? 0 : 1].prompt, startAbs: this.state.phaseStartMs, endAbs: this.state.phaseStartMs });
    if (to === "done") {
      this.deps.beep("end");
      this.status = "Uploading...";
      void this.finish(now);
    } else this.deps.beep("step");
  }

  private closeSpan(endAbs: number): void {
    const s = this.spans[this.spans.length - 1];
    if (s && s.endAbs === s.startAbs) s.endAbs = endAbs;
  }

  private async finish(now: number): Promise<void> {
    this.emit(now);
    const sc = this.state.scenario;
    this.last = buildPayload(sc?.id ?? "X", this.spans, JSON.parse(this.rec.toJSON()).frames);
    if (!this.last.recording.frames.length) this.status = "No frames: turn the gestures on (hand icon) and try again";
    else {
      try {
        const r = await this.deps.upload(this.last);
        this.status = `Uploaded: ${r.name}, ${r.frames} frames. Tell the assistant: ${sc?.id} done`;
      } catch (e) {
        this.status = `Upload failed: ${e instanceof Error ? e.message : "error"}`;
      }
    }
    this.emit(this.lastNow);
  }

  private emit(now: number): void {
    this.lastNow = now;
    const t = textFor(this.state);
    this.deps.render({
      phase: this.state.phase, prompt: t.prompt, hint: t.hint, fraction: remaining(this.state, now), hands: this.hands,
      status: this.status, canDownload: this.last !== null,
    });
  }
}
