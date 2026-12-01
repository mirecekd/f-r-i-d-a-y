// frontend/src/gesture/probe_scenarios.ts - the six gesture probe scenarios and the pure step state machine (no DOM, no clock).
export interface ProbeStep { prompt: string; hint: string; seconds: number }
export interface Scenario { id: string; title: string; steps: [ProbeStep, ProbeStep] }

export const LEAD_S = 3;
export const PAUSE_S = 2;
const S1 = 7;
const S2 = 8;

const sc = (id: string, title: string, a: [string, string], b: [string, string]): Scenario => ({
  id,
  title,
  steps: [{ prompt: a[0], hint: a[1], seconds: S1 }, { prompt: b[0], hint: b[1], seconds: S2 }],
});

export const SCENARIOS: readonly Scenario[] = [
  sc("A", "Pinch and drag", ["Thumb and index finger together (pinch), then drag slowly to the right", "Step 1 of 2"], ["Release, pinch again and drag to the left", "Step 2 of 2"]),
  sc("B", "Point and approach", ["Point with the index finger and hold still for 3 s", "Step 1 of 2"], ["Point and quickly move the hand toward the camera and back", "Step 2 of 2"]),
  sc("C", "Two hands zoom and wheel", ["Both hands open: move them apart and together", "Step 1 of 2"], ["Both hands open: turn the line between them like a steering wheel", "Step 2 of 2"]),
  sc("D", "Wave", ["Right hand: wave left to right and back 3 times", "Step 1 of 2"], ["Left hand: the same 3 times", "Step 2 of 2"]),
  sc("E", "Fist, palm, cross", ["Fist, then open palm, then fist again", "Step 1 of 2"], ["Cross the forearms for 1 s", "Step 2 of 2"]),
  sc("F", "Two hands pinch", ["Both hands in a pinch: apart and together", "Step 1 of 2"], ["Both hands in a pinch: turn the line between them", "Step 2 of 2"]),
];

export type Phase = "idle" | "lead" | "step1" | "pause" | "step2" | "done";
export interface ProbeState { phase: Phase; scenario: Scenario | null; phaseStartMs: number }

export const IDLE: ProbeState = { phase: "idle", scenario: null, phaseStartMs: 0 };
const ORDER: Phase[] = ["lead", "step1", "pause", "step2", "done"];

export function scenarioById(id: string): Scenario | undefined {
  return SCENARIOS.find((s) => s.id === id);
}

export function startProbe(scenario: Scenario, nowMs: number): ProbeState {
  return { phase: "lead", scenario, phaseStartMs: nowMs };
}

export function phaseSeconds(state: ProbeState): number {
  const steps = state.scenario?.steps;
  if (!steps) return 0;
  return { idle: 0, lead: LEAD_S, step1: steps[0].seconds, pause: PAUSE_S, step2: steps[1].seconds, done: 0 }[state.phase];
}

/** Advances through every phase whose time has run out (a late call skips ahead); idle and done never change. */
export function nextStep(state: ProbeState, nowMs: number): ProbeState {
  let s = state;
  while (s.phase !== "idle" && s.phase !== "done" && nowMs - s.phaseStartMs >= phaseSeconds(s) * 1000) {
    s = { ...s, phase: ORDER[ORDER.indexOf(s.phase) + 1], phaseStartMs: s.phaseStartMs + phaseSeconds(s) * 1000 };
  }
  return s;
}

/** Fraction of the current phase still to go, 1 -> 0. */
export function remaining(state: ProbeState, nowMs: number): number {
  const total = phaseSeconds(state) * 1000;
  return total <= 0 ? 0 : Math.max(0, Math.min(1, 1 - (nowMs - state.phaseStartMs) / total));
}

export interface ProbeText { prompt: string; hint: string }

/** The one line the user reads in each phase. */
export function textFor(state: ProbeState): ProbeText {
  const steps = state.scenario?.steps;
  switch (state.phase) {
    case "lead": return { prompt: "GET READY", hint: state.scenario?.title ?? "" };
    case "step1": return { prompt: steps?.[0].prompt ?? "", hint: steps?.[0].hint ?? "" };
    case "pause": return { prompt: "Relax your hands", hint: "Step 2 in a moment" };
    case "step2": return { prompt: steps?.[1].prompt ?? "", hint: steps?.[1].hint ?? "" };
    case "done": return { prompt: "DONE", hint: "" };
    default: return { prompt: "", hint: "" };
  }
}
