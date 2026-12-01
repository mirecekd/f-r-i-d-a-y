// frontend/src/gesture/reticle_logic.ts - PURE: where the always-visible hand reticle is drawn and which state it shows (up to two hands).
import type { Pose, Pt } from "./hand.ts";
import { pinchPoint } from "./hand.ts";
import { DEFAULT_ZONE, mapToScreen, type Zone } from "./zone.ts";

/** A reticle keeps its last state and position undimmed for this long after the hand was last seen (a flicker must not blink it). */
export const HOLD_MS = 250;
/** After this long without the hand the reticle is gone. Between HOLD_MS and GONE_MS it is `lost` and fades out. */
export const GONE_MS = 600;
/** Time constant of the exponential smoothing of the drawn position. */
export const SMOOTH_MS = 40;
export const MAX_RETICLES = 2;
/** Opacity of a `lost` reticle at the moment it becomes lost; it falls to 0 at GONE_MS. */
export const LOST_OPACITY = 0.4;

export type ReticleState = "seen" | "point" | "pinch" | "fist" | "lost";

/** The part of a tracked hand (gesture/tracks.ts Slot) the reticle needs. */
export interface ReticleHand { seen: number; pose: Pose; raw: Pt[]; lm: Pt[] }

export interface Reticle {
  /** 0 or 1, stable while the hand stays tracked (the lowest free id is given to a new hand). */
  id: number;
  /** Normalised screen position (0..1, y down). */
  x: number;
  y: number;
  pose: Pose;
  state: ReticleState;
  opacity: number;
}

interface Entry { id: number; x: number; y: number; pose: Pose; state: ReticleState; seen: number; drawn: number }

/** Same anchor the gestures use: index tip for point, pinch point for pinch, middle MCP otherwise; the zone mapping is the pointer's. */
function anchorOf(h: ReticleHand, zone: Zone): { x: number; y: number } {
  if (h.pose === "point") return mapToScreen(h.raw[8], zone);
  if (h.pose === "pinch") return mapToScreen(pinchPoint(h.lm), zone);
  return mapToScreen(h.lm[9], zone);
}

const liveState = (pose: Pose): ReticleState => (pose === "point" ? "point" : pose === "pinch" ? "pinch" : pose === "fist" ? "fist" : "seen");

export class ReticleTracker {
  private entries = new Map<ReticleHand, Entry>();

  /** Call once per detection frame with the tracked hands and the frame time (ms); returns the reticles to draw, ordered by id. */
  reticleFor(hands: readonly ReticleHand[], nowMs: number, zone: Zone = DEFAULT_ZONE): Reticle[] {
    const tracked = hands.slice(0, MAX_RETICLES);
    for (const h of tracked) {
      const e = this.entries.get(h) ?? this.open(h, nowMs, zone, tracked);
      if (e && h.seen >= nowMs) this.follow(e, h, nowMs, zone);
    }
    for (const [h, e] of this.entries) if (nowMs - e.seen > GONE_MS) this.entries.delete(h);
    return [...this.entries.values()].sort((a, b) => a.id - b.id).map((e) => this.view(e, nowMs));
  }

  reset(): void {
    this.entries.clear();
  }

  /** A new tracked hand takes over the nearest orphaned reticle (its slot was dropped), so a re-detected hand keeps its id and does not double. */
  private open(h: ReticleHand, now: number, zone: Zone, hands: readonly ReticleHand[]): Entry | undefined {
    const p = anchorOf(h, zone);
    const orphans = [...this.entries].filter(([k]) => !hands.includes(k));
    if (orphans.length) {
      orphans.sort((u, v) => Math.hypot(u[1].x - p.x, u[1].y - p.y) - Math.hypot(v[1].x - p.x, v[1].y - p.y));
      const [key, e] = orphans[0];
      this.entries.delete(key);
      this.entries.set(h, e);
      return e;
    }
    if (this.entries.size >= MAX_RETICLES) return undefined;
    const id = [...this.entries.values()].some((e) => e.id === 0) ? 1 : 0;
    const e: Entry = { id, x: p.x, y: p.y, pose: h.pose, state: liveState(h.pose), seen: h.seen, drawn: now };
    this.entries.set(h, e);
    return e;
  }

  private follow(e: Entry, h: ReticleHand, now: number, zone: Zone): void {
    const p = anchorOf(h, zone);
    const a = 1 - Math.exp(-Math.min(Math.max(now - e.drawn, 8), 100) / SMOOTH_MS);
    e.x += a * (p.x - e.x);
    e.y += a * (p.y - e.y);
    e.drawn = now;
    e.seen = h.seen;
    e.pose = h.pose;
    e.state = liveState(h.pose);
  }

  private view(e: Entry, now: number): Reticle {
    const age = now - e.seen;
    const lost = age > HOLD_MS;
    const opacity = lost ? LOST_OPACITY * Math.max(0, 1 - (age - HOLD_MS) / (GONE_MS - HOLD_MS)) : 1;
    return { id: e.id, x: e.x, y: e.y, pose: e.pose, state: lost ? "lost" : e.state, opacity };
  }
}
