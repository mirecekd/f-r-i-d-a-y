// frontend/tests/reticle_page/entry.ts
import { GestureReticle, hintCheckbox } from "../../src/ui/gesturereticle";

const w = window as any;
let yieldPoint = false;
const reticle = new GestureReticle((state) => yieldPoint && state === "point");
const lm = (x: number, y: number) => Array.from({ length: 21 }, () => ({ x, y, z: 0 }));
const hand = (seen: number, pose: string, x: number, y: number) => ({ seen, pose, raw: lm(x, y), lm: lm(x, y) });
w.reticle = reticle;
w.hand = hand;
w.setYield = (v: boolean) => (yieldPoint = v);
w.feed = (t: number, hands: { pose: string; x: number; y: number }[]) => reticle.feed(hands.map((h) => hand(t, h.pose, h.x, h.y)) as any, t);
w.tick = (t: number) => reticle.feed([], t);
document.body.append(hintCheckbox(true, (on) => reticle.setHint(on)));
