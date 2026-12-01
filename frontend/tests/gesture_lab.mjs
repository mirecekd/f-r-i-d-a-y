// frontend/tests/gesture_lab.mjs - lab model (pure part) - node --experimental-strip-types tests/gesture_lab.mjs
import { LabModel, applyLabSettings, LAB_DEFAULTS, loadLabSettings } from "../src/gesture/lab.ts";
import { tuning } from "../src/gesture/hand.ts";
import { pairTuning } from "../src/gesture/openpair.ts";
import { pointerTuning } from "../src/gesture/pointer.ts";
import { GestureLogic } from "../src/gesture/logic.ts";
import { pointAt, STEP_MS } from "./gesture_gen.mjs";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };

globalThis.localStorage = { getItem: () => '{"push":0.3,"beta":0.01}', setItem: () => {} };
const logic = new GestureLogic(), lab = new LabModel();
let t = 1000, snap;
for (let i = 0; i < 20; i++) {
  t += STEP_MS;
  const f = { t, hands: [pointAt([0.5, 0.45], { size: i < 10 ? 1 : 1.2 })] };
  const ev = logic.feed(f);
  snap = lab.observe(f, logic.hands, logic.modeName, ev);
}
check("fps about 30", snap.fps > 28 && snap.fps < 32, `fps=${snap.fps.toFixed(1)}`);
check("one hand row with pose point", snap.hands.length === 1 && snap.hands[0].pose === "point");
check("fingers string marks index extended", snap.hands[0].fingers.includes("i+") && snap.hands[0].fingers.includes("m-"));
check("palm change over 300 ms is reported", snap.hands[0].palmChangePct > 5);
check("mode is point", snap.mode === "point");
applyLabSettings({ ...LAB_DEFAULTS, pinchOn: 0.3, pinchOff: 0.31, dwell: false, flatten: true }, logic.pointer.filter);
check("settings reach the live tunables", tuning.pinchOn === 0.3 && tuning.pinchOff >= 0.32 && pointerTuning.dwell === false && pairTuning.flatten === true);
check("flatten defaults to off, an old saved push key is ignored", LAB_DEFAULTS.flatten === false && !("push" in loadLabSettings()));
console.log(bad ? `${bad} FAILED` : "all ok");
process.exit(bad ? 1 : 0);
