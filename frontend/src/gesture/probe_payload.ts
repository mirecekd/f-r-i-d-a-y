// frontend/src/gesture/probe_payload.ts - builds the upload body of a probe: whitelisted keys only, step times relative to the first frame.
import type { RecordedFrame } from "./recorder.ts";

export const MAX_UPLOAD_FRAMES = 1200;
export interface StepSpan { label: string; startAbs: number; endAbs: number }
export interface ProbeRecording { format: "friday-gesture-recording"; version: 1; frames: RecordedFrame[] }
export interface ProbePayload {
  scenario: string;
  note?: string;
  steps: { label: string; startMs: number; endMs: number }[];
  recording: ProbeRecording;
}

const clean = (f: RecordedFrame): RecordedFrame => ({
  t: f.t,
  hands: f.hands.slice(0, 2).map((h) => ({ handedness: h.handedness, score: h.score, landmarks: h.landmarks.map((p) => [p[0], p[1], p[2]]) })),
});

export function buildPayload(scenario: string, spans: StepSpan[], frames: readonly RecordedFrame[], note?: string): ProbePayload {
  const kept = frames.slice(-MAX_UPLOAD_FRAMES).map(clean);
  const first = kept.length ? kept[0].t : (spans[0]?.startAbs ?? 0);
  const rel = (v: number): number => Math.round((v - first) * 10) / 10;
  return {
    scenario,
    ...(note ? { note } : {}),
    steps: spans.map((s) => ({ label: s.label, startMs: rel(s.startAbs), endMs: rel(s.endAbs) })),
    recording: { format: "friday-gesture-recording", version: 1, frames: kept },
  };
}

export interface UploadResult { name: string; frames: number }

/** POSTs the payload; throws an Error with a short English text on any failure. */
export async function uploadPayload(p: ProbePayload, doFetch: typeof fetch = fetch): Promise<UploadResult> {
  let r: Response;
  try {
    r = await doFetch("/api/recordings", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(p) });
  } catch {
    throw new Error("the server does not respond");
  }
  if (!r.ok) throw new Error(`the server rejected the recording (${r.status})`);
  const j = (await r.json()) as { name?: string; frames?: number };
  return { name: String(j.name ?? "?"), frames: Number(j.frames ?? p.recording.frames.length) };
}
