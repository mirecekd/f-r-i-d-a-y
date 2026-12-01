// frontend/src/ui/gesturereticle.ts - one small marker per tracked hand, drawn for every pose so the user sees what the camera sees.
import "./gesturereticle.css";
import type { ReticleHand, Reticle, ReticleState } from "../gesture/reticle_logic";
import { ReticleTracker } from "../gesture/reticle_logic";
import type { Zone } from "../gesture/zone";

const NS = "http://www.w3.org/2000/svg";
const LABEL: Record<ReticleState, string> = { seen: "hand", point: "point", pinch: "pinch", fist: "fist", lost: "lost" };

function shape(tag: string, attrs: Record<string, string>): SVGElement {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}

/** The marker drawn in each state; CSS shows the one matching the state class on the element. */
function glyph(): SVGSVGElement {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "-14 -14 28 28");
  svg.append(
    shape("circle", { r: "9", class: "gr-seen" }),
    shape("path", { d: "M0 -13V-10M0 13V10M-13 0H-10M13 0H10", class: "gr-seen" }),
    shape("circle", { r: "11", class: "gr-point" }),
    shape("circle", { r: "3.5", class: "gr-dot" }),
    shape("circle", { r: "11", class: "gr-close" }),
    shape("rect", { x: "-5", y: "-5", width: "10", height: "10", class: "gr-fist" }),
    shape("circle", { r: "11", class: "gr-lost" }),
  );
  return svg;
}

class Marker {
  readonly el = document.createElement("div");
  private label = document.createElement("span");

  constructor(id: number) {
    this.el.className = `gr gr-id${id}`;
    this.el.hidden = true;
    this.label.className = "gr-label";
    this.el.append(glyph(), this.label);
    document.body.appendChild(this.el);
  }

  show(r: Reticle, hint: boolean): void {
    this.el.hidden = false;
    this.el.dataset.state = r.state;
    this.el.style.opacity = String(r.opacity);
    this.el.style.transform = `translate(${(r.x * innerWidth).toFixed(1)}px, ${(r.y * innerHeight).toFixed(1)}px)`;
    this.label.hidden = !hint;
    this.label.textContent = LABEL[r.state];
  }
}

export class GestureReticle {
  private tracker = new ReticleTracker();
  private markers: Marker[] = [];
  private hint = true;

  /** `yields` says that the pointing cursor already marks this state, so the reticle must not draw a second ring there. */
  constructor(private yields: (state: ReticleState) => boolean = () => false) {
    document.addEventListener("visibilitychange", () => document.hidden && this.hide());
  }

  /** Per detection frame: the tracked hands (Slot) and the frame time in ms. */
  feed(hands: readonly ReticleHand[], nowMs: number, zone?: Zone): void {
    const rs = this.tracker.reticleFor(hands, nowMs, zone);
    for (let i = 0; i < 2; i++) {
      const r = rs[i];
      this.marker(i);
      if (!r || this.yields(r.state)) this.markers[i].el.hidden = true;
      else this.markers[i].show(r, this.hint);
    }
  }

  setHint(on: boolean): void {
    this.hint = on;
    for (const m of this.markers) m.el.querySelector<HTMLElement>(".gr-label")!.hidden = !on;
  }

  hide(): void {
    this.tracker.reset();
    for (const m of this.markers) m.el.hidden = true;
  }

  private marker(i: number): Marker {
    return (this.markers[i] ??= new Marker(i));
  }
}

/** Checkbox row for the gesture lab: shows or hides the state label under the reticle. */
export function hintCheckbox(initial: boolean, onChange: (on: boolean) => void): HTMLElement {
  const row = document.createElement("label");
  row.className = "gl-row";
  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.checked = initial;
  cb.onchange = () => onChange(cb.checked);
  row.append(cb, " reticle state label");
  return row;
}
