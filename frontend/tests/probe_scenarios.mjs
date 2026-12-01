// frontend/tests/probe_scenarios.mjs - probe scenarios and state machine - node --experimental-strip-types tests/probe_scenarios.mjs
import { IDLE, LEAD_S, PAUSE_S, SCENARIOS, nextStep, remaining, startProbe, textFor } from "../src/gesture/probe_scenarios.ts";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };

check("six scenarios A..F", SCENARIOS.map((s) => s.id).join("") === "ABCDEF");
check("each scenario has exactly two steps", SCENARIOS.every((s) => s.steps.length === 2));
const texts = SCENARIOS.flatMap((s) => [s.title, ...s.steps.flatMap((t) => [t.prompt, t.hint])]);
check("texts are ASCII only", texts.every((t) => /^[\x20-\x7e]+$/.test(t)));
check("lead 3 s and pause 2 s", LEAD_S === 3 && PAUSE_S === 2);
check("about 20 s per recording", SCENARIOS.every((s) => { const total = LEAD_S + s.steps[0].seconds + PAUSE_S + s.steps[1].seconds; return total >= 19 && total <= 21; }));

const sc = SCENARIOS[0];
let s = startProbe(sc, 1000);
check("starts in lead", s.phase === "lead" && textFor(s).prompt === "GET READY");
check("still lead before 3 s", nextStep(s, 3999).phase === "lead");
s = nextStep(s, 4000);
check("step1 at 3 s", s.phase === "step1" && textFor(s).prompt === sc.steps[0].prompt && s.phaseStartMs === 4000);
check("remaining at half of step1", Math.abs(remaining(s, 4000 + sc.steps[0].seconds * 500) - 0.5) < 1e-9);
s = nextStep(s, 4000 + sc.steps[0].seconds * 1000);
check("pause after step1", s.phase === "pause");
s = nextStep(s, s.phaseStartMs + 2000);
check("step2 after pause", s.phase === "step2" && textFor(s).prompt === sc.steps[1].prompt);
s = nextStep(s, s.phaseStartMs + sc.steps[1].seconds * 1000);
check("done after step2", s.phase === "done");
check("done is final", nextStep(s, 1e9).phase === "done" && nextStep(IDLE, 1e9).phase === "idle");
check("a very late call skips ahead to done with exact phase starts", nextStep(startProbe(sc, 0), 1e9).phase === "done");
const late = nextStep(startProbe(sc, 0), 3000 + sc.steps[0].seconds * 1000 + 2500);
check("late call lands in step2 with an exact start", late.phase === "step2" && late.phaseStartMs === 3000 + sc.steps[0].seconds * 1000 + 2000);
console.log(bad ? `${bad} FAILED` : "all ok");
process.exit(bad ? 1 : 0);
