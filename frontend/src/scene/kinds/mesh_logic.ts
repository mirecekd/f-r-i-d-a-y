// frontend/src/scene/kinds/mesh_logic.ts
// Pure helpers of the `mesh` kind (STL, OBJ, PLY): no THREE import so they run under plain node tests.

export type MeshFormat = "stl" | "obj" | "ply";
export type UpAxis = "y" | "z";

/** Hard limit of one mesh response, in bytes. */
export const MAX_MESH_BYTES = 50 * 1024 * 1024;
/** Above this many triangles the loader skips normal smoothing and shades flat (there is no decimation library). */
export const TRIANGLE_BUDGET = 400_000;
export const DEFAULT_FIT = 2;

const FORMATS: readonly string[] = ["stl", "obj", "ply"];

/** Mesh format from the extension of the url path (query and fragment ignored); null when unknown. */
export function formatFromUrl(url: unknown): MeshFormat | null {
  if (typeof url !== "string") return null;
  const path = url.split(/[?#]/, 1)[0] ?? "";
  const dot = path.lastIndexOf(".");
  if (dot < 0 || path.indexOf("/", dot) >= 0) return null;
  const ext = path.slice(dot + 1).toLowerCase();
  return FORMATS.includes(ext) ? (ext as MeshFormat) : null;
}

/** Explicit `format` wins over the url extension; null when neither is a known mesh format. */
export function resolveFormat(format: unknown, url: unknown): MeshFormat | null {
  if (typeof format === "string" && FORMATS.includes(format)) return format as MeshFormat;
  return formatFromUrl(url);
}

/** Scientific STL and PLY files are Z-up, OBJ is usually Y-up. */
export function defaultUp(format: MeshFormat): UpAxis {
  return format === "obj" ? "y" : "z";
}

export function resolveUp(up: unknown, format: MeshFormat): UpAxis {
  return up === "y" || up === "z" ? up : defaultUp(format);
}

/** Euler XYZ rotation (radians) that turns a model with the given up axis into the scene's Y-up. */
export function upAxisRotation(up: UpAxis): [number, number, number] {
  return up === "z" ? [-Math.PI / 2, 0, 0] : [0, 0, 0];
}

/** Uniform scale that makes the largest dimension of `size` equal `fit`; 1 for degenerate input. */
export function fitScale(size: readonly [number, number, number], fit: unknown): number {
  const target = typeof fit === "number" && Number.isFinite(fit) && fit > 0 ? fit : DEFAULT_FIT;
  const largest = Math.max(size[0], size[1], size[2]);
  return Number.isFinite(largest) && largest > 1e-9 ? target / largest : 1;
}

/** Validated shared-frame transform of a set part: `unit` (scene units per source unit, > 0) and `origin` (source units); null without a usable `unit`. */
export function setFrame(unit: unknown, origin: unknown): { unit: number; origin: [number, number, number] } | null {
  if (typeof unit !== "number" || !Number.isFinite(unit) || unit <= 0) return null;
  const o = Array.isArray(origin) && origin.length === 3 && origin.every((v) => typeof v === "number" && Number.isFinite(v));
  return { unit, origin: o ? [origin[0] as number, origin[1] as number, origin[2] as number] : [0, 0, 0] };
}

/** Position of the unscaled, Z-up converted content inside the scaled holder: `-origin * unit` expressed in the source axes (before `up`). */
export function setPosition(origin: readonly [number, number, number]): [number, number, number] {
  return [-origin[0], -origin[1], -origin[2]];
}

export interface TriangleDecision {
  /** true: compute smooth vertex normals when the file has none; false: flat shading, no normal pass. */
  smooth: boolean;
  /** console note to print, or null. */
  note: string | null;
}

export function triangleBudget(count: number, budget: number = TRIANGLE_BUDGET): TriangleDecision {
  if (count <= budget) return { smooth: true, note: null };
  return {
    smooth: false,
    note: `mesh has ${count} triangles (budget ${budget}): flat shading, no normal smoothing, no decimation`,
  };
}

export function triangleCount(indexCount: number | null, positionCount: number): number {
  return Math.floor((indexCount ?? positionCount) / 3);
}

export function clampOpacity(v: unknown, d = 0.9): number {
  return typeof v === "number" && Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : d;
}

/** Size check on the `content-length` header: true when absent (checked again after reading) or within the limit. */
export function lengthAllowed(header: string | null, max: number = MAX_MESH_BYTES): boolean {
  if (header === null || header.trim() === "") return true;
  const n = Number(header);
  return !Number.isFinite(n) || n <= max;
}
