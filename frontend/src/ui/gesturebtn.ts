// frontend/src/ui/gesturebtn.ts - dock button, preview and wiring of the hand-gesture pipeline (the MediaPipe code loads lazily).
import "./gesturebtn.css";
import { GestureLogic } from "../gesture/logic";
import { GestureMapper, type GestureHook } from "../gesture/mapper";
import { HandTracker } from "../gesture/tracker";
import { attachDemo, DEMO_HELP } from "../gesture/demo";
import { loadPrefs, savePrefs } from "../gesture/prefs";
import { GesturePreview } from "./gesturepreview";
import { GestureLab } from "./gesturelab";
import { GestureCursor } from "./gesturecursor";
import type { GestureEvent } from "../gesture/events";
import type { CursorView } from "../gesture/cursorview";
import { GestureReticle, hintCheckbox } from "./gesturereticle";
import { applyLabSettings, loadLabSettings } from "../gesture/lab";

const HAND = "M9 11V5.5a1.5 1.5 0 0 1 3 0V10 M12 10V4.5a1.5 1.5 0 0 1 3 0V10 M15 10V5.5a1.5 1.5 0 0 1 3 0V13a7 7 0 0 1-7 7h-.5a6 6 0 0 1-4.7-2.3L3.5 13.5a1.5 1.5 0 0 1 2.3-1.9L9 14.5V11";
const HINT = "Stand so that both hands are visible";

/** Hook from main.ts without the `stopEnabled` flag: that one is owned by the persisted preference here. */
export type GestureWiring = Omit<GestureHook, "stopEnabled"> & {
  /** Offered every event first (with the cursor); true = consumed, the 3D mapper does not see it (the Deck panel uses this). */
  intercept?: (e: GestureEvent, cursor: CursorView) => boolean;
};

export class GestureButton {
  private prefs = loadPrefs();
  private btn = document.createElement("button");
  private logic = new GestureLogic();
  private mapper: GestureMapper;
  private cursor = new GestureCursor();
  private intercept: GestureWiring["intercept"];
  private tracker: HandTracker;
  private preview: GesturePreview;
  private hint = document.createElement("div");
  private running = false;
  /** The pointing cursor ring already marks the `point` state, so the reticle yields there. */
  private reticle = new GestureReticle((state) => state === "point" && this.logic.pointer.active);

  constructor(hook: GestureWiring, settingsSection?: HTMLElement) {
    this.mapper = new GestureMapper({ ...hook, stopEnabled: () => this.prefs.stop, cursor: this.cursor });
    this.intercept = hook.intercept;
    this.preview = new GesturePreview((this.tracker = new HandTracker((f) => this.onFrame(f))).video);
    this.btn.id = "gesturebtn";
    this.btn.type = "button";
    this.btn.title = "Hand gestures";
    this.btn.setAttribute("aria-label", "Hand gestures");
    this.btn.setAttribute("aria-pressed", "false");
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "26");
    svg.setAttribute("height", "26");
    for (const [k, v] of [["fill", "none"], ["stroke", "currentColor"], ["stroke-width", "1.8"], ["stroke-linecap", "round"], ["stroke-linejoin", "round"], ["aria-hidden", "true"]]) svg.setAttribute(k, v);
    const path = document.createElementNS(NS, "path");
    path.setAttribute("d", HAND);
    svg.append(path);
    this.btn.append(svg);
    this.btn.onclick = () => void this.set(!this.running);
    this.hint.id = "gesturehint";
    this.hint.hidden = true;
    this.hint.textContent = HINT;
    const anchor = document.getElementById("zoombtn");
    if (anchor) anchor.after(this.btn);
    else document.getElementById("dock")?.append(this.btn);
    document.body.appendChild(this.hint);
    if (settingsSection) this.stopToggle(settingsSection);
    applyLabSettings(loadLabSettings(), this.logic.pointer.filter);
    this.reticle.setHint(this.prefs.hint);
    GestureLab.install(() => this.makeLab(), new URLSearchParams(location.search).has("gesturelab"), () => this.running);
    if (new URLSearchParams(location.search).has("gesturedemo")) this.demo();
    else if (this.prefs.enabled) void this.set(true);
  }

  /** Enables or disables tracking; the setting persists. */
  async set(on: boolean): Promise<void> {
    if (on === this.running) return;
    this.running = on;
    this.prefs.enabled = on;
    savePrefs(this.prefs);
    this.btn.classList.toggle("on", on);
    this.btn.setAttribute("aria-pressed", String(on));
    this.preview.show(on && this.prefs.preview);
    if (!on) {
      this.tracker.stop();
      this.reticle.hide();
      this.hint.hidden = true;
      return;
    }
    this.preview.say("Loading the model...");
    const err = await this.tracker.start();
    if (!this.running) return;
    this.preview.say(err ?? "");
    if (err) return void this.fail();
    if (!this.prefs.seenHint) {
      this.hint.hidden = false;
      this.prefs.seenHint = true;
      savePrefs(this.prefs);
      setTimeout(() => (this.hint.hidden = true), 5000);
    }
  }

  /** Persisted toggle: the open palm 'stop' gesture sends {t:'stop'} only when this is on (default off). */
  setStopGesture(on: boolean): void {
    this.prefs.stop = on;
    savePrefs(this.prefs);
  }

  stopGesture(): boolean {
    return this.prefs.stop;
  }

  private stopToggle(box: HTMLElement): void {
    const label = document.createElement("label");
    label.className = "st-note";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = this.prefs.stop;
    cb.onchange = () => this.setStopGesture(cb.checked);
    label.append(cb, " Open palm 0.6 s = Stop (off by default)");
    box.append(label);
  }

  private fail(): void {
    this.running = false;
    this.btn.classList.remove("on");
    this.btn.setAttribute("aria-pressed", "false");
    this.tracker.stop();
    this.reticle.hide();
  }

  private makeLab(): GestureLab {
    const lab = new GestureLab(this.logic.pointer.filter);
    lab.addRow(hintCheckbox(this.prefs.hint, (on) => {
      this.prefs.hint = on;
      savePrefs(this.prefs);
      this.reticle.setHint(on);
    }));
    return lab;
  }

  private onFrame(f: Parameters<GestureLogic["feed"]>[0]): void {
    const events = this.logic.feed(f);
    for (const e of events) this.dispatch(e);
    this.reticle.feed(this.logic.hands, f.t);
    GestureLab.current()?.frame(f, this.logic.hands, this.logic.modeName, events);
    this.preview.draw(f);
    this.preview.label(this.mapper.label);
  }

  private dispatch(e: GestureEvent): void {
    if (!this.intercept?.(e, this.cursor)) this.mapper.handle(e);
  }

  private demo(): void {
    this.btn.classList.add("on");
    this.preview.show(true);
    this.preview.say(DEMO_HELP);
    attachDemo((e) => {
      this.dispatch(e);
      this.preview.label(this.mapper.label);
    });
  }
}
