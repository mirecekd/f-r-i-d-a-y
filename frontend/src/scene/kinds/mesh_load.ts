// frontend/src/scene/kinds/mesh_load.ts
import * as THREE from "three";
import { MAX_MESH_BYTES, lengthAllowed, type MeshFormat } from "./mesh_logic";

/** Fetches a model file; rejects before reading when `content-length` exceeds the limit and again after reading. */
export async function fetchBuffer(url: string, max: number = MAX_MESH_BYTES): Promise<ArrayBuffer> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  if (!lengthAllowed(res.headers.get("content-length"), max)) throw new Error(`file larger than ${max} bytes`);
  const buf = await res.arrayBuffer();
  if (buf.byteLength > max) throw new Error(`file larger than ${max} bytes`);
  return buf;
}

/** Parses the buffer with the loader of `format`; each loader is imported lazily so the main bundle stays small. */
export async function parseMesh(format: MeshFormat, buf: ArrayBuffer): Promise<THREE.Object3D> {
  if (format === "stl") {
    const { STLLoader } = await import("three/addons/loaders/STLLoader.js");
    return new THREE.Mesh(new STLLoader().parse(buf));
  }
  if (format === "ply") {
    const { PLYLoader } = await import("three/addons/loaders/PLYLoader.js");
    return new THREE.Mesh(new PLYLoader().parse(buf));
  }
  const { OBJLoader } = await import("three/addons/loaders/OBJLoader.js");
  return new OBJLoader().parse(new TextDecoder().decode(buf));
}
