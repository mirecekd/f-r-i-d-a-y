# Friday WebSocket protocol (v0)

One WebSocket at `/ws`. Text frames carry JSON `{"t": "<type>", ...}`. Binary frames carry audio
(PCM16 mono: 16 kHz up from the browser, 24 kHz down from the model) - added in step 3.

Authentication is not built in: a reverse proxy in front of the app handles it; the backend never sees credentials.

## Server -> browser

| `t` | Fields | Meaning |
|---|---|---|
| `hello` | `version`, `models` | first frame after connect |
| `state` | `state`: `idle\|listening\|thinking\|speaking\|drawing\|error` | drives the core orb |
| `transcript` | `role`: `user\|assistant`, `text`, `final` | live and final speech transcript |
| `chat` | `role`, `text`, `id` | a complete chat message |
| `chat_delta` | `id`, `text` | streamed chunk of an assistant message |
| `tool` | `id`, `name`, `status`: `start\|ok\|error`, `ms?` | tool call chip |
| `scene` | `ops`: Op[] | scene patch (see below) |
| `scene_full` | `objects`: Obj[] | full replacement, sent on connect |
| `interrupted` | | barge-in: the browser drops queued playback |
| `stopped` | `cancelled` | answer to `stop`: names of what was cancelled (`draw`, `chat`, `voice`, ...), empty when idle |
| `busy` | `busy`, `count` | sent when the number of running things (voice, long tools, chat turns, open approvals) changes |
| `view` | `id`, `kind`, `title?`, `data` | rich floating panel, see "View panels" below; re-sending an `id` replaces the panel |
| `view_close` | `id` | close a panel |
| `open_page` | `url`, `title`, `hosts` | open an allow-listed https site in a big separate browser window, see "Open a page in a window" |
| `notice` | `text` | informational, e.g. `reconnecting` while the Live session resumes after GoAway or a drop, or `Model X is rate limited, using Y` when the agent model falls back (once per switch) |
| `browse_open` | `id`, `title` | a `browse_task` run started: the browser window opens |
| `browse_frame` | `id`, `jpeg_b64`, `note` | latest screenshot of the run (JPEG, at most 200 kB, at most 3 per second) and what the model just did |
| `browse_done` | `id`, `ok`, `summary` | the run ended (`ok=false` for a stop, a limit or a failure); the window shows done or stopped |
| `usage` | `prompt?`, `response?`, `thoughts?`, `total?` | token counts reported by Gemini Live |
| `models` | `catalog`: {id, provider, label, group}[], `pinned`: {agent_model, chat_model}, `language`, `languages`: {code, label}[], `voice`, `voices`: {id, label, gender, style}[], `thinking`, `thinking_levels`, `thinking_by_role`: {agent, chat}: {model, level, levels} | model catalog, pinned choices, language and voices of the pinned chat model, see "Models"; sent on connect and echoed after `set_model`, `set_language`, `set_voice` and `set_thinking` |
| `confirm_request` | `id`, `tool`, `summary`, `args`, `expires_in` | a risky tool wants to run; the browser must answer with `confirm` within `expires_in` seconds; `args` is truncated and values under keys matching `key\|token\|secret\|password` are `***` |
| `confirm_closed` | `id`, `reason`: `timeout\|cancelled` | the question is over without an answer (timeout counts as deny); drop the prompt |
| `file_ready` | `id`, `client_id?`, `kind`, `name`, `size`, `url`, `meta` | a non-image file is stored and extracted; see "Files" |
| `image_ready` | `id`, `client_id?`, `url`, `w`, `h`, `exif` | an uploaded image is stored; see "Images" |
| `conversation_reset` | `clear_scene` | answer to `new_conversation`: the browser empties its chat log and history, see "Conversation" |
| `error` | `message`, `id?` | non-fatal error (`id` echoes the `image_upload` it answers) |

While a voice session is open, `chat` text goes to the same Live session as a user turn.
Long tools (NON_BLOCKING, see `docs/gemini-live/nonblocking-tools.md`) emit `tool start`, the state `drawing`
while they run, and `tool ok|error` when done; the model announces the late result itself.

## Browser -> server

| `t` | Fields | Meaning |
|---|---|---|
| `chat` | `text`, `attachments?` | typed message |
| `voice_start` | | open a Gemini Live session; binary PCM16 16 kHz frames are then forwarded to it |
| `voice_stop` | | close the Live session |
| `audio_profile` | `profile`: `speaker\|headphones` | output device class (speaker = echo gate on in the browser); stored on the bridge and applied at the next voice session start, see `docs/audio-echo.md`; any other value gets an `error` |
| `stop` | | STOP button / Esc (or the optional open-palm hand gesture, see ui-gestures.md): cancel long tools, agent turns and approvals (denied), end the voice session, back to `idle`; the socket stays open; server replies `stopped` and `notice` "Zastaveno" |
| `new_conversation` | `clear_scene?`: bool | start over, see "Conversation" |
| `select` | `ids`: string[] | scene selection, so "make this bigger" resolves |
| `file_upload` | `id?`, `name`, `mime`, `data_b64`, `analyze?` | upload any file (<= 25 MB decoded); images are routed to the image path; see "Files" |
| `image_upload` | `id?`, `name`, `mime`, `data_b64`, `analyze?` | upload one image (<= 12 MB decoded, jpeg/png/webp/gif); see "Images" |
| `image_to_scene` | `id` | add the stored image to the 3D scene as an `entity` tile (same as the `show_in_scene` tool); unknown id answers `error` |
| `entity_open` | `id` | emit the `image_card` / `file_card` of the entity's stored item; errors answer `error` |
| `entity_link` | `from`, `to` | add a `link` object between two scene objects; the scene patch is broadcast |
| `entity_remove` | `id` | delete the entity and its links from the scene (the stored file or image stays) |
| `set_model` | `role`: `agent\|chat`, `model`: catalog id | pin a model (persisted), server echoes `models` |
| `set_language` | `language`: code from `languages` | pin the conversation language (persisted), server echoes `models`; unknown code answers `error` |
| `set_thinking` | `role`: `agent`\|`chat`, `level`: one of that role's `thinking_by_role.<role>.levels` | pin the thinking level of the model currently pinned for `role` (persisted per model), server echoes `models`; an unknown role or a level the model does not offer answers `error` with the allowed list. Without `role` (older clients) any known level is stored for both pinned models |
| `set_voice` | `voice`: id from `voices` | pin the voice of the current chat model (persisted per model), server echoes `models`; a voice the model does not offer answers `error` |
| `confirm` | `id`, `allow`: bool, `remember?`: `once\|session` | answer to `confirm_request`; `session` remembers an allow for that tool name on this connection only |
| `frame` | `source`: `camera\|screen`, `mime`: `image/jpeg`, `data_b64` | one live vision frame for the model, see "Live vision input" |
| `frames_stop` | | the browser stopped streaming frames |
| `show_memory_graph` | `project?`, `query?` | HUD button: server sends a `notice` ("Loading memory..."), then a `memory_graph` view (or `error` if agentmemory is down) |
| `memory_search` | `query`, `project?` | HUD/search box: server sends a `notice` ("Searching memory..."), then a query-focused `memory_graph` view with `highlight`, `hits` and `summary` (or `error` when agentmemory is down or `query` is empty) |
| `scene_move` | `id`, `pos: [x,y,z]` | final position of an object dragged with the mouse, one finger or a hand grab (sent once on release, 3 decimals). The server checks that `id` is an existing top-level object (not `ws:*`, not a `link`, no `parent`) and that `pos` is three finite numbers with `abs < 1000`, stores it with `set`, journals it as ONE step of the shared undo (`moved <id>`) and answers nothing; a bad request gets `{t:"error", message:"scene_move: ..."}`. Links follow their ends in the browser every frame, so nothing else is sent |
| `undo` / `redo` | `steps?` | UI button for the shared undo (see "Shared undo"); the server answers with a `notice` saying what was undone, or "Nothing to undo." |
| `ping` | | keepalive |
| `demo` | `what: "views"` | server sends one sample of every view kind; only when `FRIDAY_DEMO=1` |

### Workshop (browser side)
Sent by the browser: `workshop_open {id}`, `workshop_new {title?}`, `workshop_leave`, `workshop_param {id, name, value}` (at most 12 per second per
parameter), `workshop_undo {id}`, `workshop_redo {id}`, `workshop_snapshot {req, id, jpeg_b64}` (<= 800 kB decoded, or `{req, id, error}` with
`hidden`, `too_large` or `failed`). Handled from the server: `workshop` with `op` `enter` (`id`, `title`, `camera`, `home`, `params`, `sources`, `notes`),
`params` (`id`, `params`, `notes`) and `leave` (`id`, `camera`); `workshop_snapshot_request {req, id, width?}`. See docs/desk.md "Workshop".
The server tool `workshop_look(question?)` sends `workshop_snapshot_request` (fresh random `req`, `width` 200..1600), waits up to 8 s for the
matching `workshop_snapshot` (same `req` and workshop `id`; bad base64, not a JPEG, > 800 kB, a foreign id, an unknown or repeated `req` are
dropped or fail the request with a readable error, at most 4 requests wait at once) and sends the JPEG to the vision model; it returns
`{ok, critique, parts, image_id?}` (the snapshot is also stored as an upload image). No answer gives `the browser did not answer (the tab may be in the background)`.

#### Workshop sources
A workshop record keeps `sources` (at most 12 deck ids). The `enter` message carries `sources:[{entity_id, title, kind}]`; after it the server
stands each source as an ordinary entity tile on a circle around the table (radius table + 1.2, centred on the workshop origin, idempotent).
Model tool `workshop_sources(add?: string[], remove?: string[])` returns `{ok, sources:[{deck_id, entity_id, title, kind, summary}], notes}`
(summary = stored text, at most 600 characters); removing a source deletes its tile. Items that left the deck (`deck_forget`) are dropped
silently on the next enter or tool call and named in `notes`.

## Conversation

`{t:'new_conversation', clear_scene?: bool}` (button "New conversation" in the chat panel header, Ctrl+Shift+N while the
chat is open; the UI asks "Opravdu?" for 3 s when the chat holds more than 3 messages). The server:

1. stops everything exactly like `stop` (long tools, agent turns, approvals denied, voice session ended);
2. resets the text-chat history to the system prompt, drops the voice resumption handle, transcripts and briefing,
   open model proposals (their ghosts are removed) and the current-model pointer, and forgets the approval
   grants given with `remember: session`;
3. with `clear_scene: true` also clears the scene (`scene` op `clear`) and the selection; the browser closes the view panels;
4. answers `{t:'conversation_reset', clear_scene}` and `notice` "New conversation".

The next `voice_start` opens a fresh Live session (no resumption) and fetches the agent-memory startup briefing again.
Kept: the scene and view panels (unless `clear_scene`), pinned models, language, voice, uploaded files, saved 3D
models, agent memory, MCP connections and the tool registry. Idempotent and safe while idle or while voice is active.

## Live vision input

`frame` messages are forwarded to the open Gemini Live session with
`session.send_realtime_input(video=Blob(jpeg, "image/jpeg"))` (`backend/app/voice/frames.py`); the model then
sees the latest picture when answering voice or `chat` turns (verified with `gemini-3.8-live` and the normal
audio-only session config, no extra setting needed). Limits per connection: 400 kB decoded per frame, 2 frames
per second in total (extra frames are dropped silently), only JPEG, only while a voice session is active
(otherwise dropped). Send roughly 1 frame per second at <= 768 px on the long side. `frames_stop` resets the limiter.

The first frame of a stream (and the first one after `source` switches, or after a reconnect) is preceded by one
context turn `[IMAGE SOURCE: WEBCAM]` or `[IMAGE SOURCE: SCREEN]`, sent with
`send_client_content(turn_complete=False)` so the model gets the label without answering it.

Browser side (`frontend/src/ui/capture.ts`): CAMERA and SCREEN HUD toggles (SCREEN is hidden when
`getDisplayMedia` is missing), draggable 160 px preview with a pulsing LIVE dot. Frames (about 1 per second, long
side <= 768 px, JPEG quality 0.7 lowered until <= 350 kB) are sent only while a voice session is active and the tab
is visible. `frames_stop` is sent and the tracks are stopped on toggle off, voice stop and page unload. Nothing is
stored; permission is requested only on click. Headless test: `node frontend/tests/capture.mjs` (Chrome flags
`--use-fake-device-for-media-stream --use-fake-ui-for-media-stream`; screen capture also needs the fake-device flag).

## Approval of risky tools

A `Tool` with `risky=True` (and optionally `confirm_summary=lambda args: "one line"`) is never run before the user
approves it: the backend sends `confirm_request`, waits up to 60 s for `confirm`, and on deny, timeout or disconnect
answers the model `{"error": "denied by user"}` without running the handler. This applies to the Live session and to
text chat / the `draw` agent alike. Nothing is risky by default. Hermes and MCP tools opt in at registration:

```python
registry.register(Tool(name="ask_hermes", ..., long=True, risky=True,
                       confirm_summary=lambda a: "Ask Hermes: " + a["request"][:160]))
```

`ask_hermes(request)` (`tools_friday/hermes.py`) is registered only when `HERMES_URL` and `HERMES_KEY` are set
(`HERMES_MODEL` defaults to `hermes-agent`, `HERMES_TIMEOUT` to 120 s; Hermes session id is `friday`).

## Models

Two user-selectable roles, pinned in `/srv/data/prefs.json` (`FRIDAY_DATA_DIR`) as `{agent_model, chat_model}`:

- `chat`: only Gemini Live models. The pinned chat model is the model the voice session connects with (read at every
  session start; `GEMINI_LIVE_MODEL`, then `gemini-3.8-live`, is the default when nothing valid is pinned). Text chat
  without a voice session also uses it: one short Live connection per turn with the same tools (all called blocking,
  no NON_BLOCKING). `gemini-3.8-live` rejects `response_modalities=['TEXT']` (close 1007), so the turn is answered
  as AUDIO with output transcription; the audio is dropped and the transcription streams as `chat_delta`. Models
  that accept TEXT use it. Only if the Live turn fails before any text is streamed does the old generateContent path
  (agent loop with the pinned agent model) answer, and a warning is logged. Reply text streams as `chat_delta`
  events sharing one `id`; history is kept per connection.
- `agent`: the executing agent behind the long voice tool `draw(request)`: an OpenAI-style tool-calling loop
  (`app/agent/loop.py`, max 8 tool rounds) over the scene/view tools, reporting `tool` events while it works.

Catalog (`app/agent/catalog*.py`, cached 10 minutes, a failing provider is skipped and retried). Entry:
`{id, provider: 'gemini'|'litellm', label, group, roles: ['chat'|'agent'], caps?: {tools, vision, reasoning}}`.

- chat: Gemini models whose `supported_actions` has `bidiGenerateContent`, minus ids containing `transcribe`,
  `translate`, `genie`, `robotics`; group `google live`. Labels mark `*-extended-thinking` as "async only, no
  scheduling" and `gemini-3.1-flash-live*` as "legacy: no async tools".
- agent: LiteLLM chat models from `GET {LITELLM_BASE_URL}/model/info` (falls back to `/models` without caps when the
  key may not read it): mode `chat`, `supports_function_calling` true, ids containing `embed`, `rerank`,
  `stability`, `nova-2-multimodal` or `image` dropped; group = vendor prefix, label `name (region)`; `caps` come
  from `supports_function_calling` / `supports_vision` / `supports_reasoning`. Plus Gemini `generateContent` text
  models whose id starts with `gemini` (live, tts, image, embedding, aqa, robotics, computer-use, omni, gemma, ...
  dropped), group `google`. The list is complete for the Friday key: LiteLLM exposes only what that key sees
  (for xAI only `global.xai.grok-4.7`; there is no grok 4.8).

Server -> browser: `{t:'models', catalog:[...], pinned:{agent_model, chat_model}}`. Browser -> server:
`{t:'set_model', role:'agent'|'chat', model}`; the model must belong to that role, otherwise the server answers
`error` (unknown role, unknown model, or "not available for role"). The UI shows only entries whose `roles`
include the dropdown's role, grouped, with T/V/R badges and a tooltip for the capabilities. Without an agent pin the
default is `FRIDAY_AGENT_MODEL`, then the newest `gemini-3*-flash` in the live catalog (stable before preview, picked
by version number at runtime, `app/agent/agent_model.py`; `gemini-3.8-flash` until the catalog is loaded). A pin whose
model vanished from its provider's catalog falls back to that default and the server sends a `notice`.

## Approval of risky tools

A `Tool` with `risky=True` (and optionally `confirm_summary=lambda args: "one line"`) is never run before the user
approves it: the backend sends `confirm_request`, waits up to 60 s for `confirm`, and on deny, timeout or disconnect
answers the model `{"error": "denied by user"}` without running the handler. This applies to the Live session and to
text chat / the `draw` agent alike. Nothing is risky by default. Hermes and MCP tools opt in at registration:

```python
registry.register(Tool(name="ask_hermes", ..., long=True, risky=True,
                       confirm_summary=lambda a: "Ask Hermes: " + a["request"][:160]))
```

`ask_hermes(request)` (`tools_friday/hermes.py`) is registered only when `HERMES_URL` and `HERMES_KEY` are set
(`HERMES_MODEL` defaults to `hermes-agent`, `HERMES_TIMEOUT` to 120 s; Hermes session id is `friday`).

## Models

The voice model is fixed (Gemini Live). Two other roles are user-selectable and pinned in `/srv/data/prefs.json`
(`FRIDAY_DATA_DIR`) as `{agent_model, chat_model}`:

- `agent`: the executing agent behind the long voice tool `draw(request)`. It is an OpenAI-style tool-calling loop
  (`app/agent/loop.py`, max 8 tool rounds) that uses the scene/view tools and reports `tool` events while it works.
- `chat`: text chat when no voice session is open. `chat` is answered by the pinned model with the same tools;
  the reply streams as `chat_delta` events sharing one `id`, history is kept per connection.

Catalog (`app/agent/catalog.py`, cached 10 minutes, a failing provider is skipped and retried):
Gemini API text models (`generateContent`, TTS/image/audio/agent models dropped; only generation >=
`MIN_GEMINI_GENERATION = 3` in `catalog_gemini.py`, so 2.x, 1.5 and the `*-latest` aliases are not offered;
`gemini-4-neon` is labelled "(high thinking only)"), provider `gemini`, group `google`;
plus LiteLLM chat models (`GET {LITELLM_BASE_URL}/models`, ids containing `embed`, `rerank`, `stability` or
`nova-2-multimodal` dropped), provider `litellm`, group = vendor prefix of the id (`anthropic`, `openai`, ...) and
label `name (region)`. `set_model` with an id missing from the catalog answers `error`. Without a pin the defaults are
`FRIDAY_AGENT_MODEL` (then the dynamic default above) / `FRIDAY_CHAT_MODEL` (then the Live default).

### Thinking level

The level is remembered per model: `thinking_by_model` in `prefs.json` ({model id: level}); the old global `thinking` key
stays as the fallback and is never deleted. `thinking.current(model)` resolves: level of that model, else the global pin,
else env `FRIDAY_THINKING`, else `high` (`minimal` | `low` | `medium` | `high` | `max`), read on every request. `models`
carries `thinking` and `thinking_levels` (old global fields) and `thinking_by_role`: `{agent, chat}: {model, level, levels}`.
`levels` is what `thinking_levels.levels_for(model, role)` derives from the tables below, learned rejections and catalog
caps: `gemini-3.8-live` -> none (no thinking config); `gemini-3.8-live-extended-thinking` -> without `minimal`;
`gemini-4-neon` -> `high` only; other Gemini 3.x -> `minimal`..`high` minus learned bad levels; LiteLLM with
`caps.reasoning` -> `minimal`..`high`, plus `max` only when the catalog advertises max/xhigh effort (or a learned ceiling
says so); LiteLLM without reasoning or one the proxy rejected -> none; unknown model -> all five. A stored level a model no
longer offers is shown as the nearest offered one at or above it. Settings > Models shows a 2x2 grid: per role a model
picker and the thinking dropdown of that model ("not adjustable" and disabled when `levels` is empty); changing a pinned
model re-sends `models`, so the levels refresh. `{t:'set_thinking', role, level}` validates against `levels`, persists,
echoes `models` and, for the chat role during a voice
session, sends the `notice` "applies to the next voice session". Mapping (`app/agent/thinking.py`):

- Live voice and Live text: `thinking_config.thinking_level` (`include_thoughts=false`). Probed: `gemini-3.8-live`
  rejects any thinking config (1007 "Thinking level is not supported"), so it is omitted there; `gemini-3.8-live-extended-thinking`
  requires one (without it 1007 "must be specified"; MINIMAL is rejected, the next level up is sent); `gemini-3.1-flash-live-preview`
  and the native-audio models accept all four levels.
- Gemini agent (`generateContent`): `thinking_level` for 3.x models; `gemini-2.5-*` accept only `thinking_budget`
  (high -1 dynamic, medium 8192, low 1024, minimal 0, or 128 for lite). `gemini-3.1-pro-preview`, `gemini-3.8-flash`, `gemini-flash-latest`
  and `gemini-4-neon` reject MINIMAL. A rejection is learned per model at runtime and the request is retried once.
- `max` is the strongest reasoning each model has. Live voice and Live text clamp it to `high`; Gemini agent models
  have nothing above HIGH (`thinking_level=HIGH`; the 2.5 budget path is -1 dynamic). `gemini-4-neon` accepts HIGH only.
  The UI hint says "Maximum pro agentni modely (hlasovy model max. vysoke)".
- LiteLLM (`thinking_litellm.py`): `reasoning_effort` (`minimal` -> `low`), only for models whose catalog `caps.reasoning`
  is true. `max` sends the model's strongest effort: `caps.max_effort` (`max` or `xhigh`, from `/model/info`
  `supports_max_reasoning_effort` / `supports_xhigh_reasoning_effort` / `reasoning_effort_levels`; such entries get
  the label suffix "(max thinking)"), else `high`. A 400 that lists the allowed values ("must be one of ...") sets the
  model's learned ceiling to the highest listed value and the call is retried; a 400 without a list steps max ->
  xhigh -> high, then drops `reasoning_effort` and remembers that. Probed on the real proxy: Claude, GPT, Kimi,
  Qwen and Grok ids accept low..xhigh and max, and a `thinking: {type:'enabled', budget_tokens}` passthrough as well;
  DeepSeek rejects xhigh/max (400, no list). No `thinking` budget is sent: every Claude id that advertises
  adaptive thinking also advertises max effort.
- A first Live connect failure ends with an `error` ("voice model X did not accept the connection: ...") and `state: idle`.

### Language and voice

`prefs.json` additionally holds `language` (default `cs-CZ`, fallback env `GEMINI_LANGUAGE`; also `en-US`, `sk-SK`,
`de-DE`, `pl-PL`, `es-ES`, `fr-FR`, `it-IT`, `uk-UA`) and `voice` (a map model id -> prebuilt voice id). Both are read
at every Live session start: `speech_config.language_code`, the voice, the system prompt (Czech persona for `cs-CZ`,
otherwise a first line "Answer in X unless the user switches language") and `input_audio_transcription.language_codes`.
Text chat uses the same language. Changing the chat model re-sends `models` with that model's voices; a pinned voice
that the new model does not offer falls back to the default voice (Kore, a female voice, documented as "firm";
`GEMINI_VOICE` overrides the default). Male voices are left out of `voices` and refused by `set_voice` unless `FRIDAY_SHOW_MALE_VOICES` is `1`; a pinned or env voice that is hidden falls back to the default. When a voice session is active a language, voice or chat-model change is answered
with a `notice` ("applies to the next voice session"); the session is not restarted.

Probed against the real API (Live turn with audio out, all 30 prebuilt voices): every voice connects on
`gemini-3.8-live` and `gemini-2.5-flash-native-audio-latest`, so `voices_for(model)` returns all 30 for every model
(override table `MODEL_VOICES` in `app/voice/voices.py`). The native-audio models reject `cs-CZ`, `sk-SK` and `es-ES`
(close 1007 "Unsupported language code"); for them the code is omitted from `speech_config` and the model follows the
prompt. `gemini-3.8-live-extended-thinking` needs a thinking level and does not connect with this config.

### Speaker profile and self-echo

With `audio_profile: speaker` the next Live session uses `automatic_activity_detection` with `silence_duration_ms` 900,
`prefix_padding_ms` 300 and low start/end sensitivity (constants `SPEAKER_*` in `voice/session.py`); `headphones` uses
the `FRIDAY_VAD_*` values above. `activity_handling` is always `START_OF_ACTIVITY_INTERRUPTS` (barge-in stays on). The relay
also drops a model turn whose input transcript matches Friday's own last output transcript (normalised, similarity
>= 0.85, within 3 s): audio of that turn is not forwarded, the browser gets `interrupted` and, once per connection,
`notice` "Echo suppressed" (`voice/selfecho.py`).

### Czech recognition

- Mic capture downsamples with a windowed-sinc low-pass (cutoff 7.2 kHz) before decimation to 16 kHz, so 48 kHz and
  44.1 kHz input does not alias (`frontend/src/audio/resample.js`, check: `node frontend/tests/resample.mjs`).
- Turn detection (`realtime_input_config.automatic_activity_detection`) env constants: `FRIDAY_VAD_SILENCE_MS` (700),
  `FRIDAY_VAD_PREFIX_MS` (200), `FRIDAY_VAD_START` and `FRIDAY_VAD_END` (`low` or `high`, default `low`). Longer
  silence avoids cutting Czech sentences at mid-sentence pauses; lower the values for snappier turns.
- Also affecting recognition: a headset microphone close to the mouth beats laptop speakers and microphone (echo,
  room noise); browser echo cancellation is on and works best with a headset. Quality can only be judged by ear on the
  real device.

## Approval

A tool that needs the user's consent is held until the browser answers (UI: `frontend/src/ui/confirm.ts`, a modal
dialog; several requests queue and are shown one at a time; Deny is the default focus, Enter never allows).

Server -> browser:

| `t` | Fields | Meaning |
|---|---|---|
| `confirm_request` | `id`, `tool`, `summary`, `args` (any JSON), `expires_in` (seconds) | ask the user; the dialog shows a countdown from `expires_in` |
| `confirm_closed` | `id`, `reason` | the request is no longer pending (expired, answered elsewhere, cancelled); the dialog closes without answering |

Browser -> server:

| `t` | Fields | Meaning |
|---|---|---|
| `confirm` | `id`, `allow: boolean`, `remember?: "once"\|"session"` | answer; `remember` is sent only with `allow: true` (`session` = do not ask again for this tool during the session) |

Closing with Escape or the Deny button sends `allow: false`. The browser never answers a request after `confirm_closed`.

## Scene DSL (v1)

Every object has a stable `id`. Patches are idempotent. The backend (`app/scene_schema.py`) rejects unknown ops,
kinds and props, and caps the scene at 5000 objects; a batch with any invalid op is rejected as a whole.
Frontend kinds live in `frontend/src/scene/kinds/`.

Ops:

| Op | Fields |
|---|---|
| `add` | `obj`: Obj (same id replaces) |
| `set` | `id`, `props` (any Obj prop except `id`/`kind`), `ms?` (tween `pos`/`rot`/`scale`/`color` over that many ms) |
| `del` | `id` (children are removed too) |
| `clear` | |
| `camera` | `pos`, `look?` (camera glides) |
| `explode` | `factor` (0 restores; animated). Top-level objects move away from their centroid, children away from their parent's origin |

Common Obj props: `id`, `kind`, `pos [x,y,z]`, `rot [rx,ry,rz]` (radians), `scale` (number or `[x,y,z]`), `color` (CSS colour),
`label`, `parent` (id of a `group` or any object; transform is relative to it), `opacity`, `visible` (false hides the object and its children),
`ref` `{type: image|file|model|memory|tool, id}` (which stored item the object stands for; id up to 80 chars of letters, digits and `_ . : -`; shown by `scene_get`),
`anim`: `{type: spin|bob|pulse|orbit, speed?, axis?: x|y|z, amp?}` or a list of those.
`spin` rotates around `axis` (default y), `bob` oscillates along `axis` by `amp` (0.25), `pulse` scales by `amp` (0.12),
`orbit` circles in the plane normal to `axis` with radius `amp` (1).

| Kind | Kind-specific props |
|---|---|
| `box sphere cylinder cone torus plane` | none (unit size, use `scale`) |
| `group` | none; children use `parent` and move/animate with it |
| `text` | `text` (use `\n` for lines), `size` (line height, 0.5); camera-facing sprite |
| `label` | `text`, `size`, `target` (id; sits above that object's bounds), `offset [x,y,z]`; framed tag |
| `line` | `from`, `to` |
| `polyline` | `pts [[x,y,z],...]`, `closed` |
| `arrow` | `from`, `to`, `head` (0.3) |
| `particles` | `pts` or generator `gen`: `spiral\|galaxy\|grid\|sphere\|random` with `count` (1500, max 20000), `radius`, `seed`, `turns`, `height`, `arms`, `spacing`; `size`, `color2` (outer colour) |
| `image` | `url` (http(s), `data:` or `/path`), `w` (3), `h` (follows aspect) |
| `graph` | `nodes [{id,pos,label?,color?,size?}]`, `edges [[from,to],...]`, `directed`, `node_size` |
| `chart3d` | `values`, `labels`, `gap`, `height` (tallest bar, 3), `color2`, `show_values` |
| `surface` | `data` (2D array) or `fn` (expression of `x`,`z`, e.g. `sin(x)*cos(z)`), `res`, `range [min,max]`, `size [w,d]`, `height`, `color2` |
| `gltf` | `url`, `fit` (largest dimension, 2) |
| `entity` | `shape` (`image doc book table code audio archive tool model note`), `title`, `subtitle?`, `thumb?` (url, keeps its aspect), `accent?` (frame colour); holographic tile with a link port. Double-click sends `entity_open` when `ref` is set; context menu: open, link, remove from the deck |
| `link` | `from`, `to` (object ids), `label?`, `style?` (`solid\|dashed`), `color?`; glowing curve with flowing particles that follows both endpoints every frame and hides when one is missing |
| `extrude` | `walls [[x1,y1,x2,y2],...]`, `thickness` (0.2), `height` (2.5), or `outline [[x,y],...]` polygon; `floor` (true). Plan x,y maps to world x,z |
| `lathe` | `profile [[r,y],...]` (2..64 points, `r >= 0`, finite, below 1e4) turned around the y axis (vases, bottles, bowls, wheels), `segments` (3..96, 32), `cap` (true: both ends are closed against the axis) |
| `mesh` | `url` (http(s), data: or absolute path, e.g. `/asset-models/<id>.stl`), `format` (`stl`, `obj` or `ply`; default from the url extension), `fit` (largest dimension, above 0 and at most 1000, 2), `color`, `opacity` (0..1), `up` (`y` or `z`; default `z` for stl and ply, `y` for obj; a Z-up model is turned to the scene's Y-up), `wire` (wireframe). Parsed in the browser with lazily loaded three.js loaders, centred, scaled to `fit`, one double-sided tinted material; a faint wireframe box shows while loading and a red one when the load fails (HTTP error, over 50 MB, unknown format, no triangles) with a console warning. Above 400k triangles the loader skips normal smoothing and shades flat (no decimation). The same red box now replaces a failed `gltf` |

Selection: clicking an object in the 3D view sends `{t:"select", ids}` (shift-click toggles, clicking the sole selected
object again selects its parent, empty space clears). The backend keeps `scene.selected` and `scene.describe()` returns a
compact text tree (id, kind, pos, colour, label; `*` marks selected) for the `scene_get` tool. The hand gesture "point" (dwell select, see ui-gestures.md) goes through the same code path and sends the same `select` message; no new message exists. The camera gestures (two open hands, wave) are client only: they move the camera locally and send nothing.

Moving: pressing on an object and dragging it (left mouse, or one finger / pen) moves it in the plane parallel to the screen after a 6 px threshold; Esc cancels. Empty space, Alt/Ctrl/Meta presses, `ws:` objects, links and children (the top-level group moves instead) keep their old behaviour. The release sends `scene_move`.

Demo: with `FRIDAY_DEMO=1`, the browser may send `{t:"demo", what:"scene"}`; the server replies with `scene_full` showing
every kind, then a `camera` op. Open the UI with `?noorb` to hide the orb (headless tests).

Anything beyond these kinds goes through code mode (sandboxed iframe, step 6).

Entities: `show_in_scene`, `file_to_scene` and the `image_to_scene` message add an `entity` object `ent-<kind>-<id8>` with a `ref`,
placed by a deterministic auto-layout (`app/entities/layout.py`: next free slot on an arc in front of the camera, spacing >= 3.5).
Dropping a file no longer opens the 2D card; double-click it. The client selects the new entity, glides to it and shows a toast; see docs/desk.md for the action bar, the Deck window and the browser messages `deck_list`, `deck_open`, `deck_place {id, pos?}`, `deck_pin`, `deck_tag`, `deck_forget` and the server messages `deck`, `deck_changed`. Tools: `entity_link(from_id,to_id,label?,style?)`, `entity_unlink(link_id)`,
`entity_list()`, `entity_open(id)`, `entity_arrange(layout: arc|grid|around, center_id?)` (tweened `set` ops) and
`entity_run(tool_entity_id)`: runs the tool of a `ref.type: "tool"` entity on the file/image entities linked to it through the normal
tool path (risky tools ask for approval); only tools with a `ref` parameter (`read_file`, `summarize_file`, `analyze_image`) accept this.

## Workshop part tree

`backend/app/workshop` turns a data-only spec (no code from the model) into model3d parts. `expand(spec)` returns
`Expanded(parts, params, notes)`; `parts` are dicts accepted by `Part.from_dict` (kind props in `geom`, rotation in radians,
`props.source` = the spec part id), `params` is `[{name,label,value,min,max,step,unit}]`, `notes` lists clamped values and
approximations. `with_params(spec, values)` returns a new spec with values clamped to each parameter's range. Every
`SpecError` message names the field path (`parts[3].size[1]: unknown parameter 'wdth'; did you mean 'width'?`).

Spec: `{name, units: mm|cm|m, params: {name: number | {value,min,max,step,label,unit}}, parts: [...]}`. Kinds: `box`, `sphere`,
`cylinder` (`r` or `r1`+`r2`; a zero radius gives a cone), `capsule`, `torus`, `plane`, `extrude`, `lathe` (`profile [[r,y],...]`, `segments` 24), `polyline`, `label`, `group`.
Common keys: `id`, `kind`, `name`, `pos`, `rot` (degrees), `color`, `material {metal,rough,opacity}`, `parent` (a group), `tags`
(first tag is the layer), `mirror` (`x|y|z`, copy `<id>.m`) and `array` (`linear {count,step}` or `radial {count,axis,radius,
start_deg}`, members `<id>.<i>`). Numbers may be `"=expression"` strings (hand-written evaluator, 160 characters, depth 12,
200 nodes). Caps: 2000 parts after expansion, 40 parameters, group depth 6, array count 200; exceeding one is a `SpecError`.
The LLM-facing description is `app.workshop.doc.SPEC_DOC`.

## View panels

`{t:'view', id, kind, title?, data}` opens a draggable, resizable glass panel over the canvas;
`{t:'view_close', id}` closes it. Built by `backend/app/views.py::view_msg(kind, data, title=None)`,
which rejects unknown kinds and payloads over 2 MB. Model text is never inserted as HTML.

| `kind` | `data` |
|---|---|
| `image` | `{url, alt?, caption?}` - `url` is http(s), a same-origin path, or a `data:image/...` URI |
| `chart` | `{type: line\|bar\|pie\|scatter\|radar, labels?: string[], datasets: [{label?, data: number[]}]}`; for `scatter` each `data` item is `[x, y]`; `pie` uses the first dataset and `labels` |
| `table` | `{columns: string[], rows: (string\|number\|boolean\|null)[][]}` - click a header to sort |
| `markdown` | `{text}` - headings, bold/italic, inline and fenced code, lists, quotes, links (http/https only); raw HTML is shown literally |
| `code` | `{code, lang?}` - monospace, light highlighting, copy button |
| `diagram` | `{code}` - mermaid source, rendered to SVG (mermaid is lazy-loaded, `securityLevel: strict`) |
| `map` | `{center: [lat, lon], zoom?: 0-18, markers?: [{lat, lon, label?}]}` - 3x3 OpenStreetMap tile grid |
| `json` | `{value}` - collapsible tree |
| `memory_graph` | `{nodes: [{id, label, kind: project\|session\|memory\|concept\|file, weight 0-1, ts (ms epoch, 0 = none), project}], links: [{source, target, kind, weight}]}` - memory orbs (3d-force-graph); at most ~300 nodes, every link endpoint is a node id; link kinds: `in` (session/memory to project), `seen_in` (concept/file to session), `tagged` (memory to concept), plus agentmemory edge types (`uses`, `modifies`, `related_to`, ...) Optional keys of a query-focused graph (`memory_search`, `show_memory_graph` with `query`): `query` (string), `highlight` (node ids, most relevant first: the orbs to light up; the rest of `nodes` is 1-hop context, at most 120 nodes, hits first), `hits` (top 12 `{id, label, kind, score, snippet <= 160 chars, ts, project}`) and `summary` (<= 400 chars of plain text built from the top hits, no model call; "Nic nenalezeno k dotazu ..." with empty `nodes`/`highlight` when nothing matches). Node ids are the same as in the generic graph. Labels/snippets are untrusted memory text: control characters stripped, render as text only. |

Client behaviour for a query-focused `memory_graph` (frontend `views/memory_view.ts`, `memory_hits*.ts`): the panel is updated in place when a second `memory_graph` view arrives (`ViewHost.show` folds a view of the same kind into the open panel when its renderer returned an `update` function; no second window, `view_close` of either id closes it). Enter in the toolbar search box or the magnifier button sends `memory_search` and shows "Hledam v pameti..." until that view arrives (30 s timeout). `highlight` ids that are not nodes of `nodes` are ignored; the highlighted orbs get the emphasis ring and full opacity, all others recede to 0.35, the camera flies to `highlight[0]` and fits the highlighted subset once. `hits` (at most 12, best score first) are listed in a collapsible panel under the `summary` and a query chip with the hit count; a row click or Enter selects the node and opens its card. The same state is shown when the model calls `show_memory_graph(query)` without a prior browser message (search box pre-filled with `query`). "Cancel search" / Esc restores the last generic dataset client-side (no server rebuild; if the panel was opened by a query, `show_memory_graph` is sent). Nothing is persisted.
| `file_card` | see "Files" - tile for a dropped document (summary, outline, tables, excerpt, download link, buttons) |
| `image_card` | `{url, summary, kind, people_count, objects: [{label, count}], text_found: string[], exif: {camera_make?, camera_model?, taken_at?, orientation?, lat?, lon?}, notes, scene?, location_hint?, rooms?: [{name, dimensions}], dimensions_hint?, confidence?}` - visual overview of an uploaded image; `kind` is `photo\|floorplan\|screenshot\|drawing\|document\|other`, `people_count` may be null |

## Images

Awareness from images (`backend/app/vision/`). The browser sends `{t:'image_upload', id?, name, mime, data_b64, analyze?}`
(raw WebSocket frames up to 20 MB are accepted by uvicorn `--ws-max-size`). The server checks the magic bytes against
the declared mime (jpeg, png, webp, gif only), decodes the image with Pillow (`MAX_IMAGE_PIXELS` 40 MP, decompression
bombs rejected), stores the untouched original as `<FRIDAY_DATA_DIR>/uploads/<uuid>.<ext>` plus a downscaled
analysis copy (max 1600 px, JPEG) and a metadata file, then answers `image_ready {id, client_id?, url, w, h, exif}`
(`client_id` echoes the message `id`; `w`/`h` are the upright size). A rejected upload answers `error {message, id?}`.
Unless `analyze` is `false` the server then analyses the image in the background and emits an `image_card` view
(panel id `image-<first 8 chars of the id>`) and a `notice`.

HTTP alternative: `POST /api/upload` (multipart field `file`) stores the image and returns the `image_ready` payload as
JSON (400 invalid, 413 too large); it does not start the analysis. `GET /api/uploads/<uuid>.<ext>` serves the original
with `Content-Disposition: inline`, `X-Content-Type-Options: nosniff` and a sandboxing CSP; any other name is 404.

EXIF is parsed to `{camera_make, camera_model, taken_at, orientation, lat, lon}` (GPS as decimal degrees; no
reverse geocoding). Raw EXIF blobs are never sent to the browser nor to a model.

Analysis uses the pinned `agent` model when it supports vision (Gemini models, LiteLLM models whose
`/model/info` says `supports_vision`), else `gemini-flash-latest`, through `agent.llm.chat` with OpenAI-style image
parts (`{type:'image_url', image_url:{url:'data:...'}}`; Gemini receives inline_data). The model must answer one strict
JSON object; an invalid reply is retried once, then the analysis fails with an error. Image content is untrusted data.

## Photo editing and house from sources

Package `backend/app/imaging/`. Tools (all registered per connection by `register_imaging_tools`). The house is detached from the
agent for now: `house_from_sources`, `house_refine`, `plan_check`, `building_furnish` and the `building` entry of `pack_generate`
(and the building sentences of the prompts) are offered to the model only when `FRIDAY_HOUSE_TOOLS=1`; the code and its tests stay.

- `image_edit {image_ids (1-6), instruction, operation?, full_res?}` (long, WHEN_IDLE): sends the stored photos (the 1600 px
  analysis copies unless `full_res`) plus an English prompt template (`merge_people`, `enhance`, `remove_background`,
  `outpaint`, `custom`; the user text is appended) to a Gemini image model via `generate_content` with
  `response_modalities ['IMAGE','TEXT']`. The model is `gemini-3.1-flash-image`, falling back to `gemini-2.5-flash-image`
  when the first errors or is not in the live list; the working one is cached; `FRIDAY_IMAGE_MODEL` (a Gemini image id) pins it.
  Images are never sent to any other model. The result (re-encoded, EXIF-free, <= 12 MB) is stored as a NEW upload with
  `derived: {derived_from: [ids], instruction, operation, model}` in its metadata and announced as
  `image_ready {..., derived}`; the originals are untouched. Empty instruction, more than 6 inputs, unknown ids and a
  `merge_people` with one image are refused; timeout 90 s; a blocked or text-only answer returns a readable `{error}`.
- `image_generate {prompt (<= 1500 chars), style?, aspect? (1:1 default, 16:9, 9:16, 4:3, 3:4), place? (default true)}` (long,
  WHEN_IDLE): a 2D picture from text, with no input image. The same Gemini image models, fallback, timeout and blocked-content
  errors as `image_edit`; `aspect` is sent as the image config `aspect_ratio` and repeated in the prompt text. The result is
  stored like an edit, with `derived: {derived_from: [], instruction: prompt, operation: 'generate', model}`, and announced as
  `image_ready`. With `place` the image is added to the scene as an `entity` tile through the same path as `show_in_scene`.
  Returns `{ok, image_id, url, placed, model, bytes}`; empty or too long prompt, unknown aspect and blocked content give `{error}`.
  The result is AI-generated and may not preserve faces exactly.
- `image_compare {a_id, b_id}`: two `image` views (`compare-before`, `compare-after`).
- `house_from_sources {file_ids?, image_ids?, notes?}` (long): up to 3 PDFs (files store, sent natively as
  `application/pdf`) and 8 images go into ONE analysis (the plan model, see below) that must answer a strict JSON object (storeys, rooms with metre sizes, confidence and
  `dimension_candidates`, relative position, doors/windows per wall, exterior facts, interior facts, scale hints, conflicts,
  open questions); an invalid reply is retried once. `imaging/spec_merge.py` maps it onto the `building` pack: the most
  confident dimension wins and disagreements are reported, rooms are placed next to the room they name (else beside the
  others, with a question), doors and windows that do not fit a wall are dropped one by one and listed, a window grid fills
  the front facade, missing sizes become 3.5 x 4 m with a question (or the outside footprint when no size is stated at
  all), more floors outside than on the plans repeat the ground layout. It replaces the model `house` through
  `pack_generate` and frames the camera. Returns `{ok, model_id, summary, open_questions[], conflicts[], sources, parts}`.
- `house_refine {image_ids, notes?}` (long): reads a later inside photo against the rooms of `house` and stages a
  `model_propose` proposal (floor colour, missing furniture; stable ids, nothing regenerated); the user accepts or rejects.

The `building` pack spec gained an optional `wall_color` (`#rrggbb`).

Plan reading (`house_from_sources`, `plan_check`):

- Orientation: see "Plan stability" below (a vote plus a local check of the text lines). The analysis and `plan_check` use the
  rotated JPEG; the stored original is untouched and the vote record is remembered in `<uploads>/<id>.orient`.
  The result carries `rotations {image id: degrees}`.
- Plan model (`imaging/plan_model.py`): `FRIDAY_PLAN_MODEL` (or the `plan_model` pref in `prefs.json`) names the vision model for
  plans and `plan_check`. Default: the strongest cataloged Gemini 3.x model that sees images (`pro` before `flash`, never older
  than 3.x), else `gemini-flash-latest`. `FRIDAY_PLAN_MODEL=agent` uses the pinned agent model for IMAGE plans when it sees
  images (a LiteLLM model receives `image_url` parts); PDFs always go to Gemini. An unknown or non-vision value is ignored.
- Room positions: the analysis returns per room `number` and `polygon` (integers 0..1000 on the upright image, x right, y down, at
  most 24 corners, inner wall face) and `printed_dims [{value_mm, p1, p2}]` (up to 6 dimension lines, two image points each).
  Metres per image unit come from the largest cluster of agreeing printed dimensions (see "Plan stability"); without any
  dimension the printed outer size, then the stated room sizes are used. `imaging/spec_polygons.py` converts the outlines to metres
  (origin top-left of the plan, y down = plan y), snaps corners and walls of neighbours within 0.15 m, and writes real rectangles as
  `rect`, others as `polygon` (BuildingSpec unchanged). Doors and windows keep `wall n|e|s|w`; on a polygon room it is mapped to
  the edge facing that side. A missing or invalid outline (crossing itself, area below 0.5 m2, no scale) falls back to the stacking
  layout of the earlier versions. The result carries `layout` (which path was used and why) and `rotations`.

### Plan stability

One vision call is one guess, so the unstable inputs are made deterministic or agreed (`house_from_sources` result, `layout` notes):

- Rotation (`imaging/plan_orient.py`, `plan_orient_vote.py`, `plan_orient_text.py`): three parallel vision calls get ONE image, a 2 x 2 grid of
  the plan turned 0/90/180/270 (thumbnails of at most 700 px, cells A..D), and answer `{upright: A|B|C|D, confidence}`; the majority wins
  (ties: higher summed confidence). Locally, `text_orientation_scores(image)` measures the variance of the row ink profile at each turn (text lines
  are horizontal when upright; long wall lines are clipped); it tells the AXIS (0/180 against 90/270) but not the flip. When vision and ink
  agree on the axis the vision answer stands; otherwise the ink decides the axis and the vision answer only the 180 flip; when every call fails
  the ink axis is used (or 0) with a note and nothing is remembered. The `.orient` file holds `{degrees, how, votes, failed_calls, ink_axis,
  ink_scores}`; a bare number from an older version is still read. The model API takes no temperature, so the votes differ only by the model.
- Scale (`plan_check/scale_agreement.py`, `spec_scale.py`): every printed dimension line AND every room size printed inside a room gives
  a metres-per-pixel ratio; ratios are clustered in 1D (tolerance `TOLERANCE` = 8 percent) and the largest cluster's median is the scale.
  The note shows `scale_agreement` (the share of candidates in the cluster) and the outliers by name. With fewer than 2 agreeing candidates
  or an agreement below 0.5 the note says `scale_confidence: low`; the plan_check loop's dimension reading then still corrects the final scale.
- Rooms (`imaging/house_readings.py`): the room reading runs twice in parallel (`asyncio.gather`, each call limited by
  `FRIDAY_PLAN_TIMEOUT_S`, default 150 s) and the readings are merged by room number (by name without a number): outlines with the same
  vertex count and centroids closer than 8 percent of the plan size are averaged vertex-wise, otherwise the larger one is kept; a room
  found by one reading only is KEPT and noted `single_reading`. A failing call falls back to the other reading, with a note.

## Files

Any file can be dropped or attached (`backend/app/files/`). The browser sends
`{t:'file_upload', id?, name, mime, data_b64, analyze?}` (`image_upload` still works and stays image-only; a
`file_upload` whose content is an image takes the image path). The type is decided from the content (magic bytes,
zip members) and the extension; the declared mime is ignored. Kinds: `image`, `pdf`, `docx`, `xlsx`, `epub`, `odt`,
`zip` (listing only, never unpacked), `csv` (also tsv), `text`, `markdown`, `code`, `json`, `yaml`, `toml`, `xml`,
`html`, `rtf`, `audio`, `video` (stored, "transcription not available yet"), `binary` (hex head and size).
A file whose name says pdf/docx/... but whose content is not that format is kept as `binary` with a `note`.

Limits: 25 MB decoded, 200 kB of extracted text (`truncated`), tables 200 rows x 30 columns, zip archives at most
5000 entries / 200 MB unpacked / a compression ratio of 200 (else the file is kept with a `note` and no text). XML goes
through defusedxml, HTML is reduced to text without scripts or styles, control characters are removed, nothing is
fetched and no macro is executed. Files are stored as `<uuid>.bin` (+ `.txt` text and `.file.json` metadata) in
`FRIDAY_DATA_DIR/uploads`; the original name is metadata only.

The server answers `file_ready {id, client_id?, kind, name, size, url, meta}` and, for non-images, emits a `file_card`
view `{id, name, kind, size, title, summary, meta, outline[], tables?: [{name, columns, rows}] (50 rows), text_excerpt
(6000 chars), truncated, download_url, note?}`. `GET /api/files/<id>` downloads the original with
`Content-Disposition: attachment`, `nosniff` and a sandbox CSP. `GET /api/previews/<32 hex>.png` serves the stored 320 x 220 miniature of a file (`<id>.preview.png`, written when the file is
saved; `preview_done` in the sidecar; 404 for anything else); it is the deck `thumb_url` of file items and the `thumb` of their
`entity` tile. `POST /api/upload` accepts any file (images behave as
before; others return the `file_ready` payload). With a Live session active the model also gets a context turn
"User attached <name> (<kind>, <n> pages); use read_file to read it" without being asked to answer.
The card buttons send chat messages ("Precti dalsi cast souboru <name>", "Shrn soubor <name>"). Extracted text is
untrusted data: tools wrap it in `<file-content>` and say so.

Model tools: `read_file(file_id, part?)` (20 kB per part), `list_files()`, `file_to_scene(file_id)` (emits the
`file_card` tile), `summarize_file(file_id)` (agent model, first ~30 kB, <= 600 chars). Run uvicorn with a
`--ws-max-size` of at least 36 MB (a 25 MB file is ~34 MB of base64).

## File operations

Model tools without any new view (`backend/app/files/ops/`). Results are stored like uploads (`<uuid>.bin`, `.txt`,
`.file.json` in `FRIDAY_DATA_DIR/uploads`, deck type `file`, provenance `generated`, or `derived` with `parent_ids` when
a source file is known) and return `{ok, file_id, name, url:'/api/files/<id>', bytes}`; they show up in `list_files`, the
deck and can be downloaded. Names are reduced to letters, digits, `-`, `_`, `.`; results are capped at 10 MB.

- `search_files(query, kinds?, limit<=8)`: passages INSIDE the stored text of dropped files. The deck database has a
  second FTS5 table `file_chunks(file_id, chunk_no, text)` (chunks of ~800 characters, 100 overlap, at most 200 per
  file; filled on upload; a one-shot backfill thread for older files runs at the first search and is reported as
  `backfill {total, done, running}`). Result `results: [{file_id, name, kind, chunk_no, snippet, score}]`, the match in
  `[..]`, at most 2 hits per file. Accents are folded both ways, the query is cut to 200 characters and 8 quoted word
  tokens, so FTS operators never reach the index. With `FRIDAY_DECK_NO_FTS` (or no FTS5) a plain scan over the stored
  text answers instead (`indexed_with: 'scan'`). Removing a file with `deck_forget` + approval drops its chunks.
- `export_file(title, content, format, from_file_id?)`: `md|txt|docx|xlsx|csv|json|pdf`. `content` is Markdown for
  md/txt/docx/pdf (headings, bullets, **bold**, pipe tables), a list of rows for xlsx/csv, any JSON for json. The PDF is
  written by a small built-in writer (A4, Helvetica, wrapping, pagination; Czech is transliterated to ASCII).
- `convert_file(file_id, to, all_sheets?)`: xlsx to csv (first sheet, or a zip with one csv per sheet), csv to xlsx,
  json (list of flat objects) to csv, docx/pdf/epub to txt and md (pdf to txt/md uses pypdf text, no layout), text,
  markdown and code to docx, image to pdf/png/jpg (Pillow, EXIF and GPS are not written, at most 25 MB and 8000 px per
  side; png/jpg results are stored as images). An unsupported pair returns an error listing the supported pairs.
- `compare_files(a_id, b_id, mode=text|table)`: unified diff of the extracted texts (6000 characters) or a cell diff of
  the first sheets/tables (first 100 changes). `bundle_files(file_ids, name?)`: zip of up to 20 files, at most 50 MB in
  total, names de-duplicated. There is no batch summary tool: call `summarize_file` per file.

## Editing, OCR and transcripts

Three model tools make NEW stored files from existing ones. The source is never overwritten: the result is a normal
file (`kind` from its own content) whose metadata carries `provenance` (`edit`, `ocr`, `transcript`), `parent` (the
source id) and a version note with the source id. Results show up in `list_files` and on the deck like any upload.

- `edit_file(file_id, ops, allow_formulas?)`: `ops` is a JSON list (max 50) of `{op, ...}`; there is no free-form code.
  txt/md/csv: `replace_text{find, replace, all?}`, `append{text}`, `insert_after{heading, text}` (md only, headings in
  code fences are ignored); json: those two plus `set_path{path: "a.b.0.c", value}` (dotted, max 20 segments, result
  max 2 MB, an edit that would break valid JSON saves nothing); docx: `replace_text` (works across split runs, keeps
  the style of the run where the match starts, also in tables), `append_paragraph{text}`, `add_heading{text, level?}`;
  xlsx: `set_cells{sheet?, cells: {A1: value}}`, `append_row{sheet?, values}`, `add_sheet{name}`; a value starting with
  `=` is refused unless `allow_formulas` is true. The result is `{ok, file_id, name, source_id, applied, skipped[],
  diff?}`, named `<stem>-edited.<ext>` (`-edited-2` on a clash); `diff` is a unified diff of text kinds (3000 chars).
  An unknown op, a missing heading or sheet, or a value that does not fit is skipped with a reason, never raised; when
  nothing applies, nothing is saved. Other kinds (pdf, epub, ...) are refused.
- `ocr_image(image_id, lang?, offset?, force?)`: reads the text of an uploaded IMAGE through the same vision model
  choice as `analyze_image` with a strict prompt (verbatim, line breaks, tables as Markdown, `[?]` for unreadable, no
  translation). Stored as `<image>-ocr.txt`; the reply has `{file_id, name, source_id, content, offset, next_offset,
  total_chars, uncertain, model}` in 6000-character windows (`offset` continues; the stored result is reused unless
  `force`). A reply that talks about the image instead of transcribing it is returned with `uncertain: true` and a
  warning. An image without text stores nothing (`text_found: false`). Images over 8 MB are read from the 1600 px copy.
  PDF pages are not rasterised: use `read_file` for PDFs. Long tool, WHEN_IDLE.
- `transcribe_audio(file_id, language?, offset?, force?)`: mp3, wav, flac, ogg, m4a, opus (video is out of scope),
  transcribed by Gemini through google-genai (the pinned model when it is a Gemini one, else `gemini-flash-latest`).
  Inline bytes up to 15 MB, the Files API above that (the remote copy is deleted afterwards). Limits: 30 minutes
  (read from the WAV header; other formats are bounded by size) and 40 MB (uploads are capped at 25 MB today). Output
  has `[mm:ss]` per paragraph and speaker labels only for clearly different voices; stored as `<audio>-transcript.txt`
  and returned in the same windows as `ocr_image`. Long tool, WHEN_IDLE. Text from images and audio is untrusted data.

## Web pages on the deck

A web page can be kept as a deck item and a desk entity (`backend/app/webpages/`). The browser sends `{t:'web_add', url}`
(the Deck top bar has a small "Add link" input; Enter sends it); failures come back as `{t:'error', message}`. The model has
`web_add(url, place=true)` (long, WHEN_IDLE), `web_refresh(deck_id)` (long), `web_read(deck_id, part?)` (20 kB parts, text wrapped in
`<web-content>` with an `untrusted` note) and `web_compare(ids[2..6])` (stored texts trimmed to a 24 kB budget, `cut` flag, no
model call). Drag-and-drop of URLs and automatic fetching of links pasted into the chat are NOT implemented.

The server fetches on behalf of the user, so every fetch is guarded (SSRF): only http/https, ports 80/443 (8080/8443 when listed in
`FRIDAY_WEB_PORTS`), no user name or password, URLs up to 2048 characters, no decimal/octal/hex IP spellings, no `localhost`,
`.local`, `.internal` names. The name is resolved once, EVERY answer must be a public address (loopback, private, link-local,
carrier-grade NAT, multicast, reserved, and IPv6 forms that embed an IPv4 address are refused) and the socket is connected to that
checked address (the name is kept for TLS and the Host header), then the connected peer is checked again (DNS rebinding). Redirects
are followed by hand (at most 5) and every hop goes through the same checks. Limits: 10 s connect, 20 s total, 5 MB body (aborted
while streaming), no compression, types text/html, application/xhtml+xml, text/plain, application/pdf and jpeg/png/gif/webp only.
No cookies or credentials are sent; the User-Agent is `FridayBot/<version>`. Static HTML only: no JavaScript is run.
`FRIDAY_WEB_FETCH=0` switches the feature off; `FRIDAY_WEB_ALLOWLIST` / `FRIDAY_WEB_DENYLIST` are comma separated host patterns
(a name matches itself and its subdomains, `*` makes a glob; the deny list wins). A PDF or an image is handed to the existing
file or image pipeline and appears like a dropped file.

### Open a page in a window

Some sites (the world dashboard) forbid framing with `X-Frame-Options` / CSP `frame-ancestors`, and Friday neither strips headers nor
proxies them. The model tool `open_page(site? | url?, title?)` (`backend/app/webpages/open.py`, not risky, not long) therefore asks the
user's own browser for a separate window. Built-in site key: `worldmonitor` = `https://www.worldmonitor.app/dashboard`;
`FRIDAY_OPEN_SITES` adds more as a comma list of `key=https://url`. Only https URLs without credentials, at most 300 characters, whose host
is in that list are accepted; anything else returns `{error}` naming the listed keys. The page is not fetched by the server, so the
SSRF guard of the web tools does not apply: the allow-list is the check. On success the server sends `{t:'open_page', url, title, hosts}`
(`hosts` = all allowed hosts) and the tool returns `{ok, opened, note}`.

The browser (`ui/openpage.ts`, helpers in `ui/openpage_logic.ts`) re-checks `https` and the host (built-in list plus `hosts`), then calls
`window.open` with the name `friday-page` and a centred size of about 90 percent of the available screen; the opener is cleared. A second
request reuses and focuses that window. A tool call is not a user gesture, so the pop-up may be blocked: then a toast offers one
button "Open <title>" whose click opens the window.

HTML becomes readable text with the standard library (headings, lists, tables, up to 50 links as `[text](url)`, 200 kB cap with
`truncated`) plus title, canonical URL, site, author, date, language and description. A snapshot is kept in
`FRIDAY_DATA_DIR/web/<id>/{meta.json,text.txt}` where `<id>` is the hash of the normalised URL (lower-case host, default port,
fragment and tracking parameters dropped), so the same URL again refreshes the same snapshot and raises `fetch_count`; raw HTML is
never stored or served. The deck item has type `web` (subtitle = host, `meta {url, fetched_at, bytes, lang, fetch_count}`, full
text search over the description and the first 4000 characters); the entity has `ref {type:'web', id}` and shape `doc`. Opening
it emits a `file_card` view with `kind:'web'`, `source_url` (the card shows [Open the original], `rel=noopener noreferrer`) and
`web_id` (the buttons [Obnovit] and [Shrnout] send chat messages). A page text is untrusted data.

## Browser agent (`browse_task`)

Idea credit: the browser-agent idea comes from the A.D.A V2 project (MIT, https://github.com/nazirlouis/ada_v2); this code
(`backend/app/browse/`) is an independent implementation with isolation and limits.

`browse_task {goal (<= 500 characters), start_url?, max_turns?}` (risky, long, WHEN_IDLE) lets the model
`gemini-2.5-computer-use-preview-10-2025` (override: `FRIDAY_BROWSE_MODEL`) operate a real page in headless Chrome and shows it live in a
window (`frontend/src/ui/browsepanel.ts`: draggable by its title, resizable by the corner, Stop and Close buttons, a status line with the latest note; at most 4 frames per second are drawn). The result is `{ok, summary, pages: [urls visited], needs_user?, refused?}`. Server messages: `browse_open`, `browse_frame`,
`browse_done` (table above). The window's Stop button sends the normal `stop` message; a stop cancels the run.

Switches: `FRIDAY_BROWSE=1` registers the tool (default off; the default image does not contain a browser); `pip install -r
backend/requirements-browse.txt` installs Playwright (imported lazily; without it the tool returns an error with the install hint).
The browser is Google Chrome when `/usr/bin/google-chrome` exists and `PLAYWRIGHT_BROWSERS_PATH` is not set, otherwise the Chromium
that `playwright install chromium` put under `PLAYWRIGHT_BROWSERS_PATH` (`backend/app/browse/launch.py`). `--no-sandbox` is added only
when the process runs as root or inside a container (the default container profile forbids the user namespaces the Chromium sandbox
needs; the container is the isolation there). `FRIDAY_BROWSE_HOSTS` is a comma list of hosts the browser may visit without a per-run
approval (`example.com` is that host only, `*.example.com` its subdomains).

Docker: the separate image tag `ghcr.io/<owner>/<repo>:browse` (and `:<version>-browse`, linux/amd64 only) is the default image plus
Playwright, a bundled Chromium in `/ms-playwright` and `FRIDAY_BROWSE=1`; build it yourself with `docker build --target browse .`.
The container needs outbound internet to the hosts in `FRIDAY_BROWSE_HOSTS` (and the start host of a run); set `FRIDAY_BROWSE_HOSTS`
in `.env`. The model key (`GEMINI_API_KEY`) is used as before.

Security design (binding):

- The tool is RISKY: every run asks the user first; the prompt shows the goal and the start host.
- A fresh Playwright context per run: no cookies, profile or saved logins, headless, viewport 1280x800, downloads blocked, service
  workers and WebSockets blocked, popups and new tabs closed, no `file://` or `chrome://` (only http/https pass the route handler).
- Navigation allow-list: a `route` handler lets a request out only when its host is in `FRIDAY_BROWSE_HOSTS` or is the start host the
  user approved for THIS run. Everything else is aborted and the model is told `host not allowed`. Private, loopback, link-local and
  other non-public addresses are always refused (the page fetcher's SSRF checks, name resolution included). Redirects and
  sub-requests pass the same handler.
- Limits: 20 turns, 180 s wall clock, one run at a time per connection, one screenshot per turn (only the last 3 stay in the
  model history), cancelled by the user STOP.
- A `safety_decision` that asks for confirmation, a next step that looks like paying, logging in, sending a message or deleting, or a
  login / checkout / payment URL STOPS the run and returns `needs_user`. Credentials are never typed.
- Page text is untrusted: the system instruction tells the model that nothing on a page is an instruction beyond the user's goal.

## Assets

Ready-made CC0 3D models (`backend/app/assets/`). The repository carries only the index `index.json` (at most 300 entries, under 150 kB):
`{id, name, tags[], category, pack, url, license:'CC0-1.0', author, source_page, bytes?}`, generated by `scripts/build_asset_index.py` from the
pack manifest `scripts/asset_packs.json` (one record per pack with author, licence evidence, source page, base url and file list; a url that
does not answer with the `glTF` magic is dropped). Models are downloaded on demand into `<FRIDAY_DATA_DIR>/assets/<id>.glb`: only hosts that
appear in the index, https on port 443, public addresses only (the web page guard: pinned connection, re-checked redirects), 25 MB cap,
`glTF` magic check, atomic and idempotent write.

- Tools: `asset_find(query, category?, limit<=8)` -> `{results:[{id,name,category,pack,tags}]}` (offline fuzzy search over name, tags and category;
  Czech words such as zidle, stul, auto, strom, dum map to English ones); `asset_place(id, pos?, fit?, label?)` (long, WHEN_IDLE) downloads if
  needed and adds `{kind:'gltf', url:'/asset-models/<id>.glb', fit, label, pos?}` to the scene, returns `{object_id, downloaded, credit}`;
  `asset_credits()` lists the credit line of every model placed in the session.
- Route: `GET /asset-models/<id>.glb` serves a cached model; the id must match `^[a-z0-9][a-z0-9-]{0,79}$` and be in the index, the file path is
  built from the validated id only. Unknown or not yet downloaded: 404.
- WebSocket: browser `{t:'assets_credits'}` -> `{t:'assets', items:[{name, author, license, source_page}]}`; the same message is also sent after every
  `asset_place`. The settings panel shows it as the collapsible section "Model credits".

## Web model catalogs

Friday searches public 3D catalogs at run time and imports one model into `<FRIDAY_DATA_DIR>/assets/web/` (`backend/app/assets/web/`; the
repository holds configuration only, never model files). `sources.json` lists the catalogs: `{id, name, adapter, enabled, needs_key_env, hosts,
search{url, params, results_path}, download{how}, formats, license_policy[], attribution_required, rate_limit_s, notes}`. A source is active
when `enabled`, it has an adapter and its `needs_key_env` variable is set. Probed 2026-11-22: Wikimedia Commons works without a key (active;
holds the BodyParts3D per-bone STL files); Sketchfab (search is open, download needs `SKETCHFAB_TOKEN`) and Smithsonian Open Access 3D (open,
but every GLB is Draco-compressed and rows carry no licence) are listed but disabled; NIH 3D has no public API, Poly Pizza is behind a bot
challenge, Europeana needs a key.

- `web_model_search(query, limit<=8)` (long, WHEN_IDLE): queries the active sources concurrently (8 s each, a failing one is listed in
  `skipped_sources`), keeps hits whose licence is in the source policy (default CC0-1.0, CC-BY-4.0, CC-BY-SA-4.0, PDM-1.0, OGL-UK-3.0;
  non-commercial ones only with `FRIDAY_ALLOW_NC_MODELS=1`), ranks by title match then glb > gltf > stl > obj > ply. Result:
  `{results:[{handle, source, id, title, author, license, license_url, nc, formats, size_hint, preview_url, page_url, download}]}`. The query is
  English; the tool description tells the model to translate and to try 2 or 3 synonyms.
- `web_model_place(handle | asset_id, pos?, fit?, label?, color?)` (long, WHEN_IDLE): imports if needed (idempotent per source and id), adds
  `{kind:'gltf', url, fit}` for glb/gltf or `{kind:'mesh', url, format:'stl'|'obj'|'ply', fit, color?}` for the other formats, returns
  `{object_id, asset_id, downloaded, credit}`. The download URL and the licence are looked up again at import time; the handle is never a URL.
- Import guard: https on 443 only, the hosts named in `sources.json` (re-checked after every redirect), public addresses only with a pinned
  connection, 60 MB cap (`FRIDAY_MODEL_MAX_MB`), content check per format (glTF header, STL size formula or `solid`, OBJ `v ` lines, PLY header),
  zip archives only with exactly one model file (read in memory, ratio and size guarded), atomic write of `<id>.<ext>` and the sidecar
  `<id>.json` `{title, author, license, license_url, source, source_id, page_url, format, imported_at, bytes}`. `id` is `w` + 20 hex digits.
- Route: `GET /asset-models/<id>.<ext>` also serves imported models (ext one of glb, gltf, stl, obj, ply and equal to the stored format; media
  types model/gltf-binary, model/gltf+json, model/stl, text/plain; `X-Content-Type-Options: nosniff`); anything else is 404.
- `asset_credits` and the `assets` WebSocket message list web models too (`name, author, license, source_page`). `asset_find` without a hit says
  to try `web_model_search`. Env: `SKETCHFAB_TOKEN` (enables a key source once it has an adapter), `FRIDAY_ALLOW_NC_MODELS`, `FRIDAY_MODEL_MAX_MB`.

## Web model sets

An assembly (the bones of a right arm, a hand) is found and placed as ONE set, never part by part. BodyParts3D parts on Wikimedia Commons are
published as per-part STL files that share one coordinate frame in millimetres (z is the body height axis), so they line up without manual
transforms when the same scale and origin are applied to the whole set.

- `web_model_set(query_terms[], collection?, limit_per_term=2)` (long, WHEN_IDLE): every English term is searched in up to three forms (the term,
  `<term> bone`, `BodyParts3D <term>`; deduplicated) plus the Commons categories `STL files from BodyParts3D` and `3D models of human anatomy`
  (`list=categorymembers`, files only). Title matching ignores plural `s`, the word `bone` and known Commons typos (carpal finds `Calpal bones`).
  One hit per term is chosen from the frame key that covers the most terms (BodyParts3D wins ties; `collection` is a marker such as `BodyParts3D`
  or an author). The side is read from the title: `right` or no side is preferred, `Left` only when nothing else names the term (BodyParts3D
  parts are right-side unless titled Left). Result: `{ok, parts:[{term, found, side, alternatives, handle, title, license, ...}], handles[],
  same_frame, side:'right'|'left'|'mixed'|'none', missing?, hint?, warning?, skipped_sources?}`. `same_frame` is true when all picks are
  BodyParts3D or share author and title prefix. A rate-limited term is reported in `skipped_sources` with the reason, never as an exception.
- `web_model_place_set(handles[], fit_total=6, pos?, label_prefix?, color?)` (long, WHEN_IDLE): imports the parts (at most 2 at a time), reads
  every real bounding box (binary and ASCII STL, OBJ, PLY; over 12 million triangles is refused), and places each part with the SAME `unit` =
  `fit_total / largest dimension of the union box` and the SAME `origin` (the union centre, source units). One `group` object `set:<hash>` at
  `pos` is the parent of all parts, so the set moves together. Each part is `{kind:'mesh', url, format, unit, origin, up, parent, label, color?}`
  with no `fit`. Result: `{ok, group_id, parts:[{title, license, bytes, triangles, object_id, side}], unit, origin, side, same_frame, credits[]}`.
  Credits of every part go to `asset_credits` and the `assets` message.
### Part sets with extras

A part set can contain procedural fill-ins for parts that exist in no scan of the same frame (for example a radius and an ulna between the
humerus and the hand bones). This is generic: any gap in any set. Extras are approximations and the model must say so and offer a better scan.

- `web_model_set(..., side='right'|'left'|'any')` (default `right`): the preferred side is ranked first, an unsided part second, the other side last.
  Result adds `wanted_side`; `gaps: {missing[], text}` when terms were found in no frame (the text names anchors to bridge with extras); and
  `mirror: {wanted_side, other_side_only[], text}` when a part exists only on the other side.
- `web_model_place_set(..., extras[], dry_run?, mirror?)`: `extras` (at most 12) are `{id, shape, from:[x,y,z], to:[x,y,z], radius?, radius_to?, label?, color?}`
  in SOURCE units (the frame of the scans, millimetres for BodyParts3D, z up). `shape`: `capsule` (`radius`; becomes a `cylinder` plus two `sphere`
  end caps), `tapered` (`radius` to `radius_to`; becomes a capped `lathe`), `box` (`from` and `to` are opposite corners; becomes a `box`). They are
  ordinary scene objects `<group>:<id>` parented to the SAME group and use the SAME `unit` and `origin` as the mesh parts: position =
  `unit * R(p - origin)` with `R: (x, y, z) -> (x, z, -y)` (the same turn as `up: z`), `rot` is the Euler XYZ rotation that aims the local y axis
  along the from-to vector. Validation: finite numbers, `|v| < 1e7`, `radius > 0`, capsule `radius <= 0.5 * length`, unique `id` (1 to 40 characters),
  `label` at most 80 characters; an error is returned before anything is downloaded. The extras (with a conservative radius margin) are part of the
  union box, so `unit` is chosen for the whole set.
- Result adds per part `bbox {lo, hi, triangles}` and `anchors {axis, length, end_a, end_b}` (the two bbox end points on the longest axis, source
  units), `union_box`, `extras[]` and a `note` that extras are approximations. `dry_run: true` imports and measures only (no scene change, no credits)
  so the model can choose anchors before it adds extras.
- `mirror: 'x'` sets `scale [-1, 1, 1]` on the group (for example a left-hand scan used as a right hand). three.js flips the front-face winding for
  a negative determinant (`frontFaceCW` from `matrixWorld.determinantAffine() < 0`), so shading stays correct; the result carries `mirrored: 'x'`
  and the model must say the set is a mirror image. Not verified in a real WebGL browser.

- Scene `mesh` kind: new optional `unit` (scene units per source unit, above 0 and at most 1e6) and `origin` ([x,y,z] in source units). With
  `unit` the viewer skips the per-model centring and fit and uses `position = -origin` before scaling by `unit`; `up` still converts Z-up per part.
- Polite access to Commons: a token bucket per host (default 1 request per 1.2 s, burst 3; `FRIDAY_WEB_MODEL_RPS` sets requests per second), the
  User-Agent `FridayAssets/<version> (open-source 3D assistant; model import; <FRIDAY_CONTACT>)` (Wikimedia asks for contact data; there is no
  default), `Retry-After` honoured up to 20 s (longer is a clear error), HTTP 429 and 5xx retried at most twice with backoff, and a 10-minute
  in-memory cache of search and category answers (errors are never cached).

## Model tools

Registered per browser connection by `backend/app/tools_friday/` (`register_all(registry, ctx)`; `ctx.scene` is the
`SceneStore`, `ctx.emit` sends JSON to that browser). Handlers return a JSON object; on failure `{"error": "..."}`
naming the bad field (e.g. `op #1: pos must be [x, y, z] numbers`) so the model can correct itself. A rejected
`scene_apply` changes nothing and emits nothing. The `scene_apply` description is generated from `scene_schema.py`
constants (kinds, props, ops), the `show_view` one from `views.VIEW_KINDS`.

| Tool | Args | Effect / result |
|---|---|---|
| `scene_apply` | `ops`: Op[] | validates and applies atomically, emits `scene {ops}`; `{ok, objects}` |
| `scene_get` | | `{scene}`: text tree from `scene.describe()` incl. selected ids (`*`) |
| `scene_clear` | | `clear` op; `{ok, objects: 0}` |
| `scene_camera` | `pos`, `look?` | `camera` op |
| `scene_explode` | `factor` | `explode` op (0 restores) |
| `selected_objects` | | `{ids, objects}`: what the user clicked in the 3D view |
| `show_view` | `kind`, `data`, `title?`, `id?` | emits `view` (see "View panels"); `{ok, id}` |
| `close_view` | `id` | emits `view_close`; `{ok}` |
| `recall` | `query`, `days?` | long tool (WHEN_IDLE): agentmemory hybrid search, deduplicated, ~1500 chars with ids; `{memory, notice}` |
| `today_digest` | | long tool: last 24 h of sessions by project with key observations; `{memory, notice}` |
| `remember` | `content`, `project?` | blocking; saves to agentmemory only when the user asks; `{ok, id}` |
| `show_memory_graph` | `query?`, `project?`, `days?` | long tool (WHEN_IDLE; a cold build takes 8-12 s): emits `view` kind `memory_graph`; with `query` it is the query-focused graph (use it for "co jsme resili o X"; tell the user the `summary` aloud), without it the generic overview; `{ok, id, nodes, links}` plus `{highlight_count, summary}` for a query |
| `analyze_image` | `image_id` (id or unique 8+ char prefix), `force?` | long tool (WHEN_IDLE); vision analysis, cached per image, emits the `image_card` view; `{ok, image_id, url, exif, analysis}` |
| `list_images` | | `{images: [{image_id, name, url, w, h, analysed, kind}]}` newest first |
| `show_in_scene` | `image_id`, `pos?`, `scale?` | adds scene object `img-<id8>` of kind `image` (3 units on the long side times `scale`, aspect kept) |

Memory tools live in `backend/app/memory/` (`register_memory_tools`, wired in `agent_wiring.py`). They reach agentmemory at
`AGENTMEMORY_URL` with `AGENTMEMORY_SECRET` (bearer); recalled text is returned inside `<memory-data>` with a notice that it
is reference data, not instructions. The voice session start adds a briefing (last 5 decisions plus a 24 h headline,
max 600 chars, `memory.briefing.startup_context()`) to the system prompt and silently skips it when memory is unreachable.

## Parametric models

`backend/app/model3d/` is a domain-agnostic assembly layer (no knowledge of houses, PCBs or enclosures). Tools are
registered by `register_model_tools(registry, ctx)` (wired in `agent_wiring.py`); errors come back as `{error}`.

- **Part**: `id`, `kind` (any scene kind), `name`, `parent`, `pos`, `rot`, `scale` (for unit primitives the size in
  model units), `color`, `opacity`, `layer`, `tags[]`, `props{}` (free metadata, never drawn), `geom{}` (kind props
  such as `pts`, `text`, `url`), `visible`. **Model**: `id`, `units` (mm default), `scale_to_scene`, `parts`,
  `layers{name: {visible, opacity, color, z_index}}`. Limits: 5000 parts, unique ids, existing parent, no cycles.
- **Storage**: `<FRIDAY_DATA_DIR>/models/<id>.json`, atomic write (temp + rename). Every change pushes an undo state
  (cap 50, in memory); named snapshots via `model_snapshot` / `model_restore`.
- **Scene mapping** (`compile.py`): root group `model:<id>` (scale = `scale_to_scene`, so model units become scene
  metres), part objects `m:<id>:<part>`. A redraw is `del model:<id>` plus re-adds, so nothing else in the scene is
  touched. Layer `color` overrides part colour, opacities multiply, hidden layers/parts are not emitted.
- **Explode** (`explode.py`): `set` ops with `ms` animation. `by=layer` stacks layers by `z_index` along `axis`;
  `group` stacks top-level parts; `radial` moves away from the centroid. `factor 0` animates back. The model is not
  modified (a later redraw resets the view).
- **Proposals** (`proposals.py`): `model_propose(changes)` with `changes = [{op: add|edit|remove, part|id, props}]`
  draws translucent ghosts `ghost:<proposal>:<part>` (green add, amber edit, red remove) and returns a diff;
  the model is untouched until `model_accept` (undoable); `model_reject` removes only the ghost.
- **Packs** (`packs/`): `register_pack(name, fn, example=, defaults=, units=, layers=)`; `pack_list` shows an example
  spec per pack. `pack_generate(pack, spec?, model?, dry_run?, frame?)` fills missing spec fields from the pack
  `defaults` (pcb 60x40 mm with 3 parts, enclosure 60x40x20 mm, building two rooms), then creates or replaces the model,
  draws it and frames the camera; `dry_run` returns only part dicts.
- **Ids**: model ids are normalised (lower case, other characters become `_`), so `PCB Model` and `pcb_model` are one
  model. `model_create` on an existing id returns `{error: "... exists ..."}`. `model_list` also returns `details`.
- **Visibility**: `Model.auto_fit` (default true) scales the root group so the longest side is 4 scene units when it
  would otherwise be under 1 or over 20; `scale_to_scene` stays the true scale and `model_measure` reports model units.
  Creating a model, `pack_generate`, `model_explode` and changes that grow/shrink the model by half emit one `camera` op
  (3/4 view from `bounds.py`); pass `frame: false` to suppress it.

| Tool | Args |
|---|---|
| `model_create` | `id`, `units?` |
| `model_add_part` / `model_edit_part` / `model_remove_part` | `part` / `id, props` / `id` (children go too) |
| `model_group` | `id`, `parts[]` |
| `model_layer_set` | `layer`, `visible?`, `opacity?`, `color?`, `z_index?` |
| `model_explode` | `factor`, `by?`, `axis?`, `spacing?` |
| `model_get` / `model_measure` / `model_annotate` | text tree / `a, b` / `part, text` |
| `model_undo` / `model_redo` / `model_snapshot` / `model_restore` | `name` for the last two |
| `model_list` / `model_clear` | `model_clear` is risky (needs approval) |
| `model_propose` / `model_accept` / `model_reject` | `changes` / `proposal` / `proposal` |
| `pack_list` / `pack_generate` | `pack, spec` |

All tools take an optional `model` id; the last used model is the default.

## MCP and search

**Voice search.** The Live session always carries Google's built-in `{'google_search': {}}` next to our function
declarations (`voice/session.py: live_tools`). It runs on Google's side; verified to coexist with NON_BLOCKING
declarations on `gemini-3.8-live`. The text/agent models get the function tool `web_search(query)`
(`tools_friday/search.py`, a `gemini-flash-latest` call with google_search grounding, `FRIDAY_SEARCH_MODEL` to
override) returning `{note, answer, sources[<=5]}`; the answer is capped at 1500 chars and wrapped in
`<web-search-result>` as untrusted data. It is not declared to Live (which has the built-in search).

**MCP client** (`backend/app/mcp/`). Servers come from `mcp_servers.json`: `$FRIDAY_MCP_CONFIG` (empty disables),
else `/srv/data/mcp_servers.json`, else the file shipped in `backend/`. Connections are created lazily once per
process (`hub.discover()`, shared by all browser connections) and each `AgentSession` registers the same tools in
its own registry (`register_mcp_tools`, one line in `agent_wiring.py`). Tools appear in the registry as soon as
discovery finishes; a server that is down only logs a warning (`continue_on_error`).

Rules enforced by the router (`mcp/router.py`):

- Tool name `<server>__<tool>`; description from MCP; `inputSchema` sanitised for Gemini (`mcp/schema.py`: drops
  `$schema`, `additionalProperties`, `default`, `title`, `$defs`; collapses `anyOf` / type lists to one type plus
  `nullable`). Verified against the real Live API.
- Only tools in `allowed_tools` are exposed. Empty or missing allowlist: tools are discovered, none is exposed, a
  warning is logged.
- Every exposed tool is `risky=True` (approval dialog, see above) unless `tool_policies.<tool>.risky` is `false`.
  `"long": true` makes it NON_BLOCKING. `allowed_names` restricts the `name` argument (Home Assistant entities).
- Results: max 6000 chars, wrapped in `<mcp-result server= tool=>` with a note that it is untrusted data.
- Errors, timeouts (`connect_timeout` 15 s, `call_timeout` 60 s) and one reconnect become `{error}` payloads.

`GET /api/mcp/status` returns per server: `enabled`, `connected`, `error`, `discovered`, `exposed`, `blocked`
(names only, no URLs with secrets, no tokens).

**Add a server.** Edit `/srv/data/mcp_servers.json` (it overrides the shipped file) and restart:

```json
{"mcpServers": {"notes": {
  "transport": "streamable-http",
  "url_env": "NOTES_URL", "path": "/mcp",
  "token_env": "NOTES_TOKEN",
  "allowed_tools": ["search_notes", "add_note"],
  "tool_policies": {"search_notes": {"risky": false}, "add_note": {"long": true}}
}}}
```

`url` may be given directly instead of `url_env`; `headers_env` maps extra header names to env var names; `sse`
is the other transport. Secrets are only ever referenced by env var NAME. Environment variable names used by the
shipped config: `MCP_HUB_URL` (URL of an MCP hub, e.g. `https://mcp.example.com`; the shipped `hub` entry stays disabled until it is set; from Docker use
`http://host.docker.internal:<port>` for a hub on the host, the compose file maps it), `MCP_HUB_TOKEN` (full header value or bare
token; a hub usually needs `Authorization: Bearer ...`), `HA_URL` and `HA_TOKEN` (Home Assistant, disabled until `HA_URL`
is set). The shipped `hub` entry exposes only read-only documentation and search tools.

## Model fallback and spoken progress

Agent-role calls (`run_agent`) go through `app/agent/fallback.py`: the ladder is the pinned model plus up to 3 catalog models that have the
same role (other provider first, then other group, cheaper-looking names first, then id; deterministic). Only retryable errors move to the
next model: HTTP 429 and 408, 5xx, timeouts, connection resets and text containing overloaded / quota / rate limit. 400, 401, 403 and content
errors are raised at once. After a failure a model sits out a cooldown (60 s, doubling per repeat up to 5 min, in memory), so later calls skip
it. When every model fails the last error is raised. Once a reply started streaming text no switch happens. Each switch sends one `notice`
`Model X is rate limited, using Y` (`unavailable` for non-quota errors); the same switch is not announced again until the pinned model
answers once more. The Gemini Live chat role is not covered.

Long tools (`long=True`) speak progress through `app/voice/progress.py`: `Working on <tool name> (this may take a moment)` when the tool starts
and `Still working on <tool name>` after 10 s. Lines are at most 120 chars, one per 6 s, at most 3 per tool call, skipped while the model or
the user is speaking and dropped when there is no Live session. They are sent with `send_text` (turn_complete=True) because `send_context`
adds no reply, so the model would stay silent. Env `FRIDAY_SPOKEN_PROGRESS=0` turns it off.

## Shared undo

`backend/app/undo/` (`UndoService`, built last in `AgentSession`) gives one `undo(steps?)` and one `redo()` voice tool, plus the browser
messages `{t:'undo'|'redo', steps?}` (answer: a `notice`). Results: `{ok, message: "Undone: moved wall_1", steps}` or `{error: "Nothing to undo."}`.

- Journaled: every call of a scene tool that is not on the list below (scene_apply, scene_clear, entity_link, entity_unlink, entity_arrange,
  deck placement, vision / file tools that draw, ...). The journal diffs the scene before and after the call (add, set, del with all children,
  clear), so the inverse is exact. Camera moves, explode and view / panel updates change no object and are never recorded. At most 30 entries;
  a new action clears the redo list.
- Not journaled, they keep their own history: `model_*` / `pack_*` (model3d store) and `workshop_*` (workshop session). `last_domain` records
  who made the newest action; `undo` then calls `model_undo` / `workshop_undo` (and `*_redo`), otherwise the scene journal, and when the journal
  is empty the other domains' history. So one phrase always does the natural thing.
- Approval-gated destructive tools (`deck_forget`, file deletes, `model_clear`) are never journaled and cannot be undone this way.

## Task-state line

No new message: the HUD line under the orb (`frontend/src/ui/hudstate*.ts`) reads the existing `tool` events (`status` `start` and the end
states). The tool name maps by token prefix to a label: search / web -> Searching, memory -> Remembering, deck / entity / file -> Handling
files, image / vision -> Looking at images, model / workshop / scene / draw -> Building, `server__tool` / mcp / hermes -> Calling a tool,
anything else -> Working. A label stays at least 600 ms (bursts do not flicker) and fades 1.5 s after the last tool ended.

## Gesture probe recordings

`POST /api/recordings` (JSON, same origin only): `{scenario, note?, steps?: [{label, startMs, endMs}], recording}` where `recording` is a
`friday-gesture-recording` v1 object (landmark frames only, never an image). The request is refused with 403 when an `Origin` header is
present and differs from `Host`, with 413 above 2 MB (checked before parsing), with 400 when `scenario` does not match
`^[A-Za-z0-9-]{1,24}$`, the format/version is wrong, there are more than 1200 frames, a frame has more than 2 hands, a hand does not have
exactly 21 `[x, y, z]` landmarks, or a number is not finite or has `|v| >= 10`. Unknown keys are dropped. The result is written atomically
to `<FRIDAY_DATA_DIR>/recordings/<scenario>-<YYYYMMDD-HHMMSS>.json` (`format: friday-gesture-probe`) and at most 60 files are kept (oldest
deleted). Reply `{ok: true, name, frames, bytes}`. `GET /api/recordings` returns `{recordings: [{name, bytes}]}` for the newest 20 files.

## Furnishing

Tool `building_furnish` (args `model?`, `rooms?` ids or names, `replace?`, `frame?`) furnishes the rooms of a stored building model by rule.
The room type comes from the room name or id (English and Czech words: kitchen, living room, bedroom, children, office, bathroom, wc,
hallway, pantry; garage and stairs get nothing). Items are boxes in the existing spec `furniture` format (`room`, `kind`, `name`, `pos`,
`rot`, `size`, `color`), placed against a wall (0.02 m gap), clear of door swings (door width plus 0.9 m), with tall items kept out of
window zones and a 0.8 m walking path kept from every door to the room centre. Rooms that already have furniture are left alone unless
`replace` is true. The spec is read from the sidecar `<model>.spec` and the model is rebuilt through `pack_generate` (one undo step).
Result: `{ok, model, added, rooms: {room id: count}, skipped: [{room, item, reason}], hint}`. Same input gives the same layout.
Rules live in `backend/app/model3d/packs/building/furnish_rules.py` (data), geometry in `furnish_geom.py`, `furnish_ctx.py`, `furnish_path.py`.
Not done yet: catalogue models instead of boxes and the ergonomics review.
