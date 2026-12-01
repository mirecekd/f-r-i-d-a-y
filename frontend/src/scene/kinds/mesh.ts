// frontend/src/scene/kinds/mesh.ts
import * as THREE from "three";
import type { Kind, Obj } from "../types";
import { disposeTree } from "../entry";
import { colorOf, num } from "./util";
import { LOADING_OPACITY, fitBox, isAttached, showFailure } from "./fallback_box";
import { fetchBuffer, parseMesh } from "./mesh_load";
import {
  DEFAULT_FIT, clampOpacity, fitScale, resolveFormat, resolveUp, setFrame, setPosition, triangleBudget, triangleCount, upAxisRotation,
} from "./mesh_logic";

/** Meshes of a parsed model; everything else (lights, cameras of OBJ files) is ignored. */
function meshesOf(root: THREE.Object3D): THREE.Mesh[] {
  const out: THREE.Mesh[] = [];
  root.traverse((n) => {
    if ((n as THREE.Mesh).isMesh) out.push(n as THREE.Mesh);
  });
  return out;
}

/** Applies the shared holographic material, normals policy and returns the triangle total. */
function prepare(meshes: THREE.Mesh[], o: Obj): void {
  const total = meshes.reduce((n, m) => {
    const g = m.geometry;
    return n + triangleCount(g.index?.count ?? null, g.getAttribute("position")?.count ?? 0);
  }, 0);
  const plan = triangleBudget(total);
  if (plan.note) console.info(plan.note, o.id);
  const opacity = clampOpacity(o.opacity, 1);
  for (const m of meshes) {
    const g = m.geometry;
    if (plan.smooth && !g.getAttribute("normal")) g.computeVertexNormals();
    const colored = !!g.getAttribute("color");
    m.material = new THREE.MeshStandardMaterial({
      color: colored && !o.color ? 0xffffff : colorOf(o),
      vertexColors: colored && !o.color,
      roughness: 0.5,
      metalness: 0.1,
      side: THREE.DoubleSide,
      flatShading: !plan.smooth,
      wireframe: o.wire === true,
      transparent: opacity < 1,
      opacity,
    });
  }
}

/**
 * Z-up converted and scaled model: holder > scale > orient > content. Alone it is centred and fitted to `fit`; with `unit` (a part of a
 * set) it keeps the source coordinates: content shifted by -origin and scaled by `unit`, so all parts of a set line up.
 */
function arrange(content: THREE.Object3D, o: Obj, up: "y" | "z"): THREE.Group {
  const frame = setFrame(o.unit, o.origin);
  const box = new THREE.Box3().setFromObject(content);
  const size = box.getSize(new THREE.Vector3());
  if (frame) content.position.set(...setPosition(frame.origin));
  else content.position.copy(box.getCenter(new THREE.Vector3()).negate());
  const orient = new THREE.Group();
  orient.rotation.set(...upAxisRotation(up));
  orient.add(content);
  const scaled = new THREE.Group();
  scaled.scale.setScalar(frame ? frame.unit : fitScale([size.x, size.y, size.z], o.fit));
  scaled.add(orient);
  return scaled;
}

/** STL, OBJ or PLY model from `url`: centred, largest dimension `fit` (default 2), `up` axis converted, one tinted material. */
export const MESH: Kind = {
  tint: true,
  build: (o) => {
    const holder = new THREE.Group();
    const fit = num(o.fit, DEFAULT_FIT);
    const format = resolveFormat(o.format, o.url);
    const placeholder = fitBox(fit, colorOf(o), LOADING_OPACITY);
    holder.add(placeholder);
    if (!format) {
      showFailure(holder, placeholder, fit, `mesh format unknown for ${o.id}`);
      return holder;
    }
    void fetchBuffer(String(o.url ?? ""))
      .then((buf) => parseMesh(format, buf))
      .then((content) => {
        if (!isAttached(holder)) {
          disposeTree(content);
          return;
        }
        const meshes = meshesOf(content);
        if (!meshes.length) throw new Error("no triangles in file");
        prepare(meshes, o);
        holder.remove(placeholder);
        disposeTree(placeholder);
        holder.add(arrange(content, o, resolveUp(o.up, format)));
      })
      .catch((err: unknown) => {
        if (isAttached(holder)) showFailure(holder, placeholder, fit, `mesh load failed for ${o.id}: ${String(err)}`);
      });
    return holder;
  },
};

