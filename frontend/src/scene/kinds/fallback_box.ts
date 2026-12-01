// frontend/src/scene/kinds/fallback_box.ts
import * as THREE from "three";
import { disposeTree } from "../entry";

/** Wireframe cube of edge `size`: a faint placeholder while a model loads, a red one when it failed. */
export function fitBox(size: number, color: THREE.ColorRepresentation, opacity: number): THREE.LineSegments {
  const geom = new THREE.EdgesGeometry(new THREE.BoxGeometry(size, size, size));
  return new THREE.LineSegments(geom, new THREE.LineBasicMaterial({ color, transparent: true, opacity }));
}

export const LOADING_OPACITY = 0.25;
export const FAILED_COLOR = 0xff4444;

/** Replaces the placeholder in `holder` by a red wireframe box and logs a console warning. */
export function showFailure(holder: THREE.Object3D, placeholder: THREE.Object3D | null, size: number, what: string): void {
  if (placeholder) {
    holder.remove(placeholder);
    disposeTree(placeholder);
  }
  holder.add(fitBox(size, FAILED_COLOR, 0.9));
  console.warn(what);
}

/** True while `node` is still part of a scene graph that is rooted in a THREE.Scene (not removed or rebuilt away). */
export function isAttached(node: THREE.Object3D): boolean {
  let top: THREE.Object3D = node;
  while (top.parent) top = top.parent;
  return (top as THREE.Scene).isScene === true;
}
