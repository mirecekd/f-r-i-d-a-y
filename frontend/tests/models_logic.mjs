// frontend/tests/models_logic.mjs - pure Settings > Models helpers: node --experimental-strip-types tests/models_logic.mjs
import assert from "node:assert/strict";
import { CHAT_NOTE, NOT_ADJUSTABLE, roleThinking, thinkingOptions, thinkingPayload } from "../src/ui/models_logic.ts";

const msg = {
  t: "models",
  pinned: { agent_model: "claude-opus-5", chat_model: "gemini-3.8-live-extended-thinking" },
  thinking: "high",
  thinking_levels: ["minimal", "low", "medium", "high", "max"],
  thinking_by_role: {
    agent: { model: "claude-opus-5", level: "max", levels: ["minimal", "low", "medium", "high", "max"] },
    chat: { model: "gemini-3.8-live-extended-thinking", level: "low", levels: ["low", "medium", "high"] },
  },
};
assert.deepEqual(roleThinking(msg, "agent"), msg.thinking_by_role.agent);
assert.deepEqual(roleThinking(msg, "chat").levels, ["low", "medium", "high"]);
assert.equal(roleThinking(msg, "chat").level, "low");

// no levels: the dropdown is empty and therefore disabled
const none = { thinking_by_role: { agent: { model: "plain", level: "high", levels: [] }, chat: { model: "x", level: "high", levels: [] } } };
assert.deepEqual(roleThinking(none, "agent").levels, []);
assert.deepEqual(thinkingOptions([]), []);
assert.equal(NOT_ADJUSTABLE, "not adjustable");
assert.equal(CHAT_NOTE, "applies from the next voice session");

// an older server: the global fields and the pinned models are used for both roles
const old = { pinned: { agent_model: "a", chat_model: "c" }, thinking: "low", thinking_levels: ["minimal", "low", "medium", "high", "max"] };
assert.deepEqual(roleThinking(old, "agent"), { model: "a", level: "low", levels: old.thinking_levels });
assert.deepEqual(roleThinking(old, "chat"), { model: "c", level: "low", levels: old.thinking_levels });
assert.deepEqual(roleThinking({}, "chat"), { model: "", level: "", levels: [] });
assert.deepEqual(roleThinking(null, "agent"), { model: "", level: "", levels: [] });

assert.deepEqual(thinkingOptions(["low", "max"]).map((o) => [o.id, o.label]), [["low", "Low"], ["max", "Maximum"]]);
assert.ok(thinkingOptions(["max"])[0].hint);
assert.equal(thinkingOptions(["weird"])[0].label, "weird");

assert.deepEqual(thinkingPayload("agent", "max"), { t: "set_thinking", role: "agent", level: "max" });
assert.deepEqual(thinkingPayload("chat", "low"), { t: "set_thinking", role: "chat", level: "low" });
console.log("models_logic: ok");
