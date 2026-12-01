// frontend/tests/probe_page/entry.ts
import { GestureProbe } from "../../src/ui/gestureprobe";

const w = window as any;
w.fakeNow = 0;
w.uploads = [];
const probe = new GestureProbe(() => w.fakeNow, async (p) => { w.uploads.push(p); return { name: "A-test.json", frames: p.recording.frames.length }; });
probe.toggle(true);
const lm = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.5, z: 0 }));
w.feed = (t: number) => probe.frame({ t, hands: [{ handedness: "Right", score: 0.9, landmarks: lm }] } as any);
w.probe = probe;
