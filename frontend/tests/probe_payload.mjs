// frontend/tests/probe_payload.mjs - probe upload payload and run controller - node --experimental-strip-types tests/probe_payload.mjs
import { buildPayload, uploadPayload } from "../src/gesture/probe_payload.ts";
import { ProbeRun } from "../src/gesture/probe_run.ts";
import { hand } from "./gesture_gen.mjs";

let bad = 0;
const check = (name, ok, extra = "") => { console.log(`${ok ? "ok  " : "FAIL"} ${name}${extra ? "  " + extra : ""}`); if (!ok) bad++; };

const lm = Array.from({ length: 21 }, () => [0.1, 0.2, 0.3]);
const frames = [5000, 5033.3, 5066.6].map((t) => ({ t, image: "data:x", hands: [{ handedness: "Right", score: 0.9, extra: "no", landmarks: lm }] }));
const p = buildPayload("A", [{ label: "one", startAbs: 5000, endAbs: 5033.3 }], frames, "note");
check("steps are relative to the first frame", p.steps[0].startMs === 0 && p.steps[0].endMs === 33.3);
check("only allowed keys are kept", !JSON.stringify(p).includes("data:x") && !JSON.stringify(p).includes("extra") && Object.keys(p.recording).join() === "format,version,frames");
check("payload keys", Object.keys(p).join() === "scenario,note,steps,recording");
check("frame cap 1200 keeps the newest", buildPayload("A", [], Array.from({ length: 1500 }, (_, i) => ({ t: i, hands: [] }))).recording.frames[0].t === 300);

const post = [];
const fakeFetch = async (url, init) => { post.push([url, JSON.parse(init.body)]); return { ok: true, json: async () => ({ name: "A-1.json", frames: 3 }) }; };
const r = await uploadPayload(p, fakeFetch);
check("upload posts to /api/recordings", post[0][0] === "/api/recordings" && r.name === "A-1.json");
let msg = "";
try { await uploadPayload(p, async () => ({ ok: false, status: 413 })); } catch (e) { msg = e.message; }
check("upload error text", msg.includes("413"));

function make() {
  const log = { views: [], beeps: [], uploads: [] };
  const run = new ProbeRun({
    upload: async (pl) => { log.uploads.push(pl); return { name: "A-2.json", frames: pl.recording.frames.length }; },
    beep: (k) => log.beeps.push(k),
    render: (v) => log.views.push(v),
  });
  return { run, log };
}
const feed = (run, t) => run.frame({ t, hands: [hand([0.5, 0.5], "open")] });
const settle = () => new Promise((res) => setTimeout(res, 5));

{
  const { run, log } = make();
  run.start("A", 0);
  check("start shows lead prompt, one beep", log.views.at(-1).prompt === "GET READY" && log.beeps.length === 1);
  for (let t = 0; t <= 3000; t += 100) { feed(run, t); run.tick(t); }
  check("prompt changes to step 1 after the lead", log.views.at(-1).prompt.startsWith("Thumb") && log.views.at(-1).hands === 1);
  for (let t = 3100; t <= 21000; t += 100) { feed(run, t); run.tick(t); }
  await settle();
  check("upload called once at the end", log.uploads.length === 1 && log.beeps.at(-1) === "end");
  check("both steps are in the payload with relative times", log.uploads[0].steps.length === 2 && log.uploads[0].steps[0].startMs >= 0 && log.uploads[0].steps[1].startMs > log.uploads[0].steps[0].endMs);
  check("status after upload names the letter", log.views.at(-1).status.includes("Uploaded: A-2.json") && log.views.at(-1).status.includes("A done") && log.views.at(-1).canDownload);
  run.tick(30000);
  check("still one upload", log.uploads.length === 1);
}
{
  const { run, log } = make();
  run.start("B", 0);
  for (let t = 0; t <= 5000; t += 100) { feed(run, t); run.tick(t); }
  run.stop(5000);
  await settle();
  check("stop uploads too, once", log.uploads.length === 1 && log.uploads[0].scenario === "B" && log.uploads[0].steps.length === 1);
  run.stop(5100);
  check("second stop does nothing", log.uploads.length === 1);
}
{
  const { run, log } = make();
  run.start("C", 0);
  run.stop(1000);
  await settle();
  check("no frames: no upload, clear message", log.uploads.length === 0 && log.views.at(-1).status.includes("No frames"));
}
console.log(bad ? `${bad} FAILED` : "all ok");
process.exit(bad ? 1 : 0);
