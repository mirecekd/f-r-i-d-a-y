// frontend/src/ui/gesturecursor.ts - the on-screen hand cursor: ring, dwell progress ring, hover label, select pulse.
import "./gesturecursor.css";
import type { CursorView } from "../gesture/cursorview";

const NS = "http://www.w3.org/2000/svg";
const R = 11;
const CIRC = 2 * Math.PI * R;

export class GestureCursor implements CursorView {
  private el = document.createElement("div");
  private arc: SVGCircleElement;
  private label = document.createElement("span");

  constructor() {
    this.el.id = "gesturecursor";
    this.el.hidden = true;
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "-16 -16 32 32");
    const ring = document.createElementNS(NS, "circle");
    ring.setAttribute("r", "13");
    ring.setAttribute("class", "gc-ring");
    this.arc = document.createElementNS(NS, "circle");
    this.arc.setAttribute("r", String(R));
    this.arc.setAttribute("class", "gc-arc");
    this.arc.setAttribute("transform", "rotate(-90)");
    this.arc.style.strokeDasharray = String(CIRC);
    const dot = document.createElementNS(NS, "circle");
    dot.setAttribute("r", "3");
    dot.setAttribute("class", "gc-dot");
    svg.append(ring, this.arc, dot);
    this.label.className = "gc-label";
    this.label.hidden = true;
    this.el.append(svg, this.label);
    document.body.appendChild(this.el);
  }

  move(x: number, y: number, progress: number): void {
    this.el.hidden = false;
    this.el.style.transform = `translate(${(x * innerWidth).toFixed(1)}px, ${(y * innerHeight).toFixed(1)}px)`;
    this.arc.style.strokeDashoffset = String(CIRC * (1 - progress));
  }

  hover(id: string | undefined): void {
    this.el.classList.toggle("over", !!id);
    this.label.hidden = !id;
    this.label.textContent = id ?? "";
  }

  pulse(): void {
    this.el.classList.remove("pulse");
    void this.el.offsetWidth;
    this.el.classList.add("pulse");
  }

  hide(): void {
    this.el.hidden = true;
    this.hover(undefined);
  }
}
