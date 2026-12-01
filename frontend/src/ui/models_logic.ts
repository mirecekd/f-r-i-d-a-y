// frontend/src/ui/models_logic.ts
/** Pure helpers of the Settings > Models grid: thinking levels per role and the `set_thinking` payload. */

export type Role = "agent" | "chat";
export interface ThinkingOption { id: string; label: string; hint?: string }
export interface RoleThinking { model: string; level: string; levels: string[] }

export const ROLE_LABEL: Record<Role, string> = { agent: "Agent", chat: "Chat" };
export const NOT_ADJUSTABLE = "not adjustable";
export const CHAT_NOTE = "applies from the next voice session";

const LABEL: Record<string, string> = { minimal: "Minimal", low: "Low", medium: "Medium", high: "High", max: "Maximum" };
const HINT: Record<string, string> = { max: "The strongest effort this model takes" };

/** Thinking state of one role from a `models` message; older servers only send the global `thinking` fields. */
export function roleThinking(m: any, role: Role): RoleThinking {
  const own = m?.thinking_by_role?.[role];
  if (own && Array.isArray(own.levels)) return { model: String(own.model ?? ""), level: String(own.level ?? ""), levels: own.levels.map(String) };
  const levels: string[] = Array.isArray(m?.thinking_levels) ? m.thinking_levels.map(String) : [];
  return { model: String(m?.pinned?.[role === "agent" ? "agent_model" : "chat_model"] ?? ""), level: String(m?.thinking ?? ""), levels };
}

/** Dropdown options for the levels one model offers; empty when the model has no thinking setting. */
export function thinkingOptions(levels: string[]): ThinkingOption[] {
  return levels.map((id) => ({ id, label: LABEL[id] ?? id, hint: HINT[id] }));
}

export function thinkingPayload(role: Role, level: string): { t: "set_thinking"; role: Role; level: string } {
  return { t: "set_thinking", role, level };
}
