// frontend/tests/gesture_recorder.mjs - recording ring buffer - node --experimental-strip-types tests/gesture_recorder.mjs
import { Recorder } from "../src/gesture/recorder.ts";
import { hand } from "./gesture_gen.mjs";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };

const r = new Recorder();
for (let i = 0; i < 1500; i++) r.push({ t: 1000 + i * 33.333, hands: [hand([0.3 + Math.random() * 0.01, 0.6], "point", { jitter: 0.001 }), hand([0.7, 0.6], "open", { label: "Left" })] });
const json = r.toJSON();
const d = JSON.parse(json);
const span = d.frames[d.frames.length - 1].t - d.frames[0].t;
check("capped by time (about 20 s kept of 50 s)", span <= 20000 && span > 19900, `span=${span.toFixed(0)} ms, frames=${d.frames.length}`);
check("20 s at 30 fps, two hands under 2 MB", json.length < 2e6, `${(json.length / 1e6).toFixed(2)} MB`);
check("landmarks rounded to 4 decimals", d.frames[0].hands[0].landmarks.every((p) => p.every((v) => Math.abs(v * 1e4 - Math.round(v * 1e4)) < 1e-6)));
check("21 landmarks per hand, no image fields", d.frames[0].hands[0].landmarks.length === 21 && !/image|data:|base64/i.test(json));
r.clear();
check("clear empties the buffer", r.length === 0);
console.log(bad ? `${bad} FAILED` : "all ok");
process.exit(bad ? 1 : 0);
