# Changelog

Versions are `YYYYMMDD.X` (build day and the counter of that day).

## [Unreleased]

## [20261201.2] - 2026-12-01

### Fixed

- Settings > Models: the row labels no longer wrap letter by letter and the empty duplicate section "Modely" is gone (`tests/settings_dom.mjs`).
- The hand gesture model (`hand_landmarker.task`) is now baked into the Docker image at build time (checksum-verified `ADD`, the build fails
  when the sha256 differs, nothing is downloaded at boot); `scripts/fetch-gesture-model.sh` remains for builds without Docker and checks the
  same sha256 (`scripts/gesture-model.sha256`).
- `browse_task` starts the bundled Chromium when Google Chrome is not installed or `PLAYWRIGHT_BROWSERS_PATH` is set, and adds
  `--no-sandbox` only as root or in a container.

### New

- Image tag `:browse` (and `:<version>-browse`, linux/amd64): the default image plus Playwright, Chromium and `FRIDAY_BROWSE=1`
  (`docker build --target browse .`). The default image stays small.

## [20261201.1] - 2026-12-01

### New

- Tool `image_generate`: a 2D picture from a text description ("make me a unicorn") with a Gemini image model, stored as a new image
  (deck, `image_ready`) and put on the desk as an entity tile; optional style and aspect ratio (1:1, 16:9, 9:16, 4:3, 3:4).
- Tool `open_page` opens an allow-listed https site (built in: `worldmonitor`, the world dashboard; more via `FRIDAY_OPEN_SITES`) in a big
  separate browser window, because such sites cannot be embedded; the browser re-checks the host, reuses one named window and offers an
  "Open" button when the pop-up is blocked.
- `browse_task` (opt-in: `FRIDAY_BROWSE=1`, `backend/requirements-browse.txt`): a Gemini Computer Use model operates an isolated headless Chrome
  (fresh context, host allow-list `FRIDAY_BROWSE_HOSTS`, 20 turns, 180 s, user approval and STOP, stops on login, payment, send or delete),
  with `browse_open` / `browse_frame` / `browse_done` messages. The idea comes from the A.D.A V2 project (MIT).
- Stable floor plan reading: the rotation is a three-call vision vote on a grid of the four turns checked against the plan's own text
  lines (`text_orientation_scores`), the scale is the largest cluster of agreeing printed dimension lines and printed room sizes with
  `scale_agreement` and `scale_confidence: low` notes, and the room reading runs twice in parallel and is merged by room number (rooms
  found once are kept and flagged `single_reading`); `FRIDAY_PLAN_TIMEOUT_S` (default 150) limits each plan vision call.
- Automatic furnishing: tool `building_furnish` places a programme of boxes per room type (kitchen, living room, bedroom, bathroom, wc, hallway,
  pantry, office, children) against the walls, clear of door swings and windows, keeping a 0.8 m walking path; items that do not fit are
  reported as `skipped`. Includes a 2D Pillow preview of a furnished storey.
- Floor plans are read upright and by a stronger model: a vision call turns a rotated scan (0/90/180/270 degrees) before the
  analysis, and `FRIDAY_PLAN_MODEL` / pref `plan_model` selects the plan model (default: the strongest Gemini 3.x pro, then flash;
  `agent` uses the pinned agent model for image plans).
- Room positions from the plan: the analysis reads a polygon per room and printed dimension lines with their image points, the scale
  comes from those lines (median, outliers dropped), neighbouring walls are snapped, non-rectangular rooms (bay windows, L shapes)
  become `polygon` rooms; the old stacking layout stays as a fallback and the result says which path was used.
- Hand reticle: every tracked hand always shows a marker with a different shape per state (seen, point, pinch, fist, lost), amber for the
  second hand, an optional state label (`hint` preference and a lab checkbox); it holds 250 ms through a dropout, fades to gone at 600 ms and
  yields to the pointing cursor ring (`gesture/reticle_logic.ts`, `ui/gesturereticle.ts`).
- File previews: every stored file (PDF first page, Word, spreadsheet and CSV grids, EPUB, text, code, JSON, zip, audio) gets a document-style
  PNG miniature (`<id>.preview.png`, under 40 kB, Pillow only) served by `GET /api/previews/<id>.png`; the Deck tile and the 3D desk tile show it,
  older files are rendered once in the background at the first deck listing.
- File operations as model tools: `search_files` (passages inside dropped files, FTS5 chunk index with accent folding, scan fallback and
  backfill), `export_file` (md, txt, docx, xlsx, csv, json, pdf with a built-in PDF writer), `convert_file` (xlsx/csv/json/docx/pdf/epub/text
  and image pairs, EXIF and GPS never written), `compare_files` and `bundle_files`. Results are new stored files with provenance in the deck.
- Web model sets: `web_model_set` finds all parts of an assembly (for example the bones of a right arm) in one Commons collection that shares
  a coordinate frame (BodyParts3D), with better title matching (`Radius` finds `Radius bone`, typos such as `Calpal`), a side guess and a
  `same_frame` flag; `web_model_place_set` places them under one group with ONE scale and origin so a humerus stays longer than a clavicle.
  The `mesh` scene kind gets optional `unit` and `origin`. Commons access is now polite: per-host token bucket (`FRIDAY_WEB_MODEL_RPS`),
  descriptive User-Agent with `FRIDAY_CONTACT`, `Retry-After`, two retries on 429 and 5xx, a 10-minute search cache; a rate-limited source is
  a skip note instead of an error.
- Part sets with extras: `web_model_place_set` accepts `extras` (capsule, tapered, box in the source frame of the scans, up to 12) that share the
  group, `unit` and `origin` of the downloaded parts, so a missing part (a radius, an ulna) is bridged between the anchors of real parts. The
  result lists each part's `bbox`, `anchors` (`end_a`, `end_b`, `length`, `axis`) and the union box; `dry_run` only measures. `web_model_set` gets
  `side` (right, left, any), a `gaps` hint for terms found nowhere and a `mirror` offer; `mirror: 'x'` mirrors the group. The prompts tell the
  model to call stand-ins approximations and to offer a better scan.
- Files that change and read: `edit_file` applies a validated list of operations (replace text, append, insert after a Markdown heading,
  JSON `set_path`, docx paragraphs and headings with styles kept, xlsx cells, rows and sheets; formulas only on request) and saves a NEW
  `-edited` file with a diff; `ocr_image` reads the text of an image with a strict transcription prompt and flags answers that only describe
  the picture; `transcribe_audio` makes a timestamped transcript of mp3, wav, flac, ogg, m4a and opus through Gemini (30 minutes, Files API
  above 15 MB). Results are new files that remember their source; originals are never overwritten.
- Scene kind `mesh`: STL, OBJ and PLY models (`url`, `format`, `fit`, `color`, `opacity`, `up`, `wire`) are loaded lazily in the browser (Z-up converted, centred, scaled, one holographic material, flat shading above 400k triangles, 50 MB limit, wireframe box while loading and red box on failure). A failed `gltf` now shows the red box too. See docs/protocol.md.
- Web model catalogs: Friday can search public 3D catalogs (Wikimedia Commons works without a key and holds anatomy bones) with `web_model_search` and import and place one with `web_model_place` (STL, OBJ, PLY, GLB; licence policy, single-model zip, size cap, credits listed). The catalog list is configuration in `backend/app/assets/web/sources.json`.
- Move objects with the mouse: press an object and drag it in the screen plane (one finger on a tablet, Esc cancels, empty space still orbits). The final position is sent once as `scene_move`, kept on the server, replayed on reconnect and undoable as one step; a released hand grab sends it too. See docs/desk.md and docs/protocol.md.
- Hand gestures: two open hands moving drive the camera (`camzoom` dolly, `camturn` orbit, midpoint pan); one open hand waved sideways
  emits `wave` and the camera orbits 25 degrees per stroke; `?gesturedemo` keys `[` and `]`; `frontend/tests/replay.mjs` summarises a
  lab recording per second; private recordings are replayed only through `FRIDAY_RECORDINGS_DIR` and never committed.
- Hand gestures v2: a pointing pose (index finger out) shows a cursor ring on screen; holding still for 0,8 s selects the object under it (the same selection and `select` message as a mouse click). One Euro filtered fingertip and an active zone so the screen corners are reachable.
- Gesture lab (`?gesturelab` or Shift+L): live pose, pinch ratio, finger state, palm size and change, speed, fps, tuning sliders (saved in `localStorage`) and a "Zaznam" button that downloads the last 20 s of landmarks as `gesture-recording.json`.
- `?gesturedemo`: `P` toggles pointing with the mouse as the cursor, Space selects.
- Gesture probe: `POST /api/recordings` (and `GET` for the newest 20 names) stores validated landmark-only recordings in `<FRIDAY_DATA_DIR>/recordings/` (same origin, 2 MB, 60 files).
- Gesture probe (`?gestureprobe` or the lab button "Sonda"): six two-step scenarios A-F with one big prompt, a progress bar and beeps; the recording uploads itself to the server (landmarks only, no image, no audio).

### Changed

- Thinking level is remembered per model (`thinking_by_model` in `prefs.json`, the old global `thinking` stays as the fallback) and
  each model offers only the levels it accepts (`thinking_by_role` in `models`, `set_thinking {role, level}`; the form without `role` still
  works). Settings > Models is a 2x2 grid: a model picker and the thinking level of that model per role (agent, chat).

- The house is detached from the agent: `house_from_sources`, `house_refine`, `plan_check`, `building_furnish`, the `building` pack in
  `pack_generate` and the building lines of the prompts are no longer offered to the model unless `FRIDAY_HOUSE_TOOLS=1`; the modules stay.
- The Deck is now a glass folder tree instead of a tile grid: one folder per item type (Images, Files, Web pages, Models, Notes, ...)
  with a count, rows of at least 44 px (thumbnail or type glyph, name, subtitle and tags, age, pin, To desk, More). Search, sort, type
  chips, Load more, open on click or Enter, drag a thumbnail onto the desk or chat, Pin, Tags and the two-step Forget work as before;
  a search opens every folder that has a match. Keys: Up, Down, Home, End, Left and Right (close, open, go to the folder). The list
  scrolls by wheel and touch. With hand gestures on and the Deck open, pointing over it highlights a row, a dwell or push select
  taps it, and a one-hand pinch drag scrolls the list with inertia (not yet tried with a real camera). No protocol change.
- Hand pick: a single selected object is the one the hand moves ("select first, then drag"): a one-hand pinch moves it wherever the
  fingers are and a two-hand pinch scales and rotates it; with an empty or multiple selection the pick under the pinch works as before.
  A pinch within 300 ms after a dwell select is ignored for picking, the held object stays fixed during a grab, and the cursor label
  shows the held id (`gesture/pick_logic.ts`, `SELECT_GUARD_MS`).
- Hand gestures, round 2 (from the eight guided probe recordings): selection is by dwell only (0,8 s hold; the push toward the camera
  is gone, an old saved `push` lab value is ignored); two open hands that move are the camera and always win over flatten, which now
  needs a 1.2 s nearly still hold and is OFF by default behind the lab flag `flatten`; a wave is >= 2 reversals of >= 0.2 view width in
  2.0 s and survives dropped frames (gaps up to 600 ms bridged); crossed forearms close after 250 ms (and also when the hands are first
  seen already crossed); a held pinch survives 250 ms of pose flicker (pinch hysteresis) so dragging no longer releases when the other
  fingers close; new `tests/gesture_probe_replay.mjs` replays the probe recordings with a before/after table.
- Hand gestures v2 (from real recordings): a touching thumb and index with a reaching index is a pinch even when the other fingers are
  curled (it was swallowed by "fist"; pinch on/off 0.45/0.6); pointing is decided by joint angles with hysteresis and a 400 ms break
  bridge; a hand lost for up to 500 ms keeps its state and the palm size is ignored for 300 ms after it; "stop" needs a 1.8 s still palm
  after 1.5 s without other activity; "flatten" needs two flat open hands held 0.6 s.

## [20261122.2] - 2026-11-22

### New
- Voice picker lists only female voices. `FRIDAY_SHOW_MALE_VOICES=1` (env / `.env`, for example in Docker) shows the male voices too; a pinned or `GEMINI_VOICE` male voice falls back to the default (`Kore`) while they are hidden.

### Changed
- The version is now the same everywhere: the image, `/health` and the changelog carry the number the release pipeline tags (a local build passes it with `FRIDAY_VERSION`).
- README: the default voice is `Kore` (it said `Algieba`).

## [20261122.1] - 2026-11-22

### New
- 3D asset catalog (`backend/app/assets`): a curated index of 271 CC0 models (furniture, plants, trees, animals, people, vehicles, buildings,
  street items, props from Quaternius and Kenney packs). Tools `asset_find` (offline search, Czech and English words), `asset_place` (downloads
  on first use, adds a labelled `gltf` object) and `asset_credits`; the settings gear has a collapsible "Zdroje modelu" list. Models are
  never committed: they are fetched into `<FRIDAY_DATA_DIR>/assets` through the SSRF-guarded fetcher. `scripts/build_asset_index.py`
  regenerates the index from `scripts/asset_packs.json`. See docs/protocol.md.
- Model fallback ladder (`backend/app/agent/fallback.py`): the agent role retries a rate limited or failing model on up to 3 same-role
  alternates (other provider first, cheaper names first); only 429, 408, 5xx, timeouts, connection resets and overloaded / quota / rate
  limit text fall back, never 400, 401, 403 or content errors. A failed model cools down 60 s (doubling to 5 min) and each switch sends one
  `notice` ("Model X is rate limited, using Y"). See docs/protocol.md.
- Spoken progress (`backend/app/voice/progress.py`): while a long tool runs the Live model says a short line at the start and once more
  after 10 s (max 3 per call, 1 per 6 s, never over speech). Switch: `FRIDAY_SPOKEN_PROGRESS` (default on). See docs/protocol.md.
- Shared undo: `undo(steps?)` / `redo()` voice tools and `{t:'undo'|'redo'}` messages undo scene edits made by tools (add, move, delete with
  children, clear, links, deck placement), up to 30 steps; model3d and workshop changes are delegated to their own history. Approval-gated
  destructive actions are not undoable. See docs/protocol.md.
- Task-state line in the HUD: plain-word label (Hledam, Vzpominam, Stavim, ...) by tool category, minimum 600 ms, fades 1.5 s after the last tool.

## [20261121.4] - 2026-11-21

### New
- Workshop sources: deck items (images, files, models, pages) as reference tiles around the table; `workshop_sources` tool, `sources` in
  the `enter` message, at most 12 per workshop, forgotten items are dropped with a note. See docs/protocol.md.
- Web pages on the deck: `web_add` (browser message, model tool and the "Pridat odkaz" input of the Deck), `web_refresh`, `web_read`,
  `web_compare`. A guarded fetcher (public addresses only, pinned connection, checked redirects, size and type limits), readable text
  extraction, an offline snapshot per URL, deck type `web`, entity ref `web` and a card with [Otevrit original]. See docs/protocol.md.
- Workshop part tree engine (`backend/app/workshop`): a data-only spec (primitives, extrude, polyline, groups, `mirror`, `array`, parameters and
  safe `=expressions`) is validated and expanded into model3d parts with stable ids; `with_params` clamps; `SPEC_DOC` for the model. See docs/protocol.md.
- Scene kind `lathe` (surface of revolution from a `[r, y]` profile, `segments`, `cap`) and the workshop part kind `lathe` for vases, bottles, bowls and hubs. See docs/protocol.md.
- Workshop frontend (Dilna): camera glide into and out of the table, side panel with parameter sliders (12 msgs/s), sources, undo / redo and a question field,
  key W / Esc, `Nova dilna` and `Otevrit dilnu` in the Deck, drops onto the canvas go to the workshop, JPEG snapshots on request (`Stage.snapshot`).
  The entity shape and ref type `workshop` are accepted by the scene schema. See docs/desk.md.
- Workshop tool `workshop_look(question?)`: the browser renders the work table once (`workshop_snapshot_request` / `workshop_snapshot`, validated by `SnapshotBroker`) and
  the vision model critiques it with part ids; replies are hostile-input safe and waiting requests are cancelled on close. See docs/protocol.md.
- Entity desk UX: a dropped file or photo is selected on the desk with a toast (Otevrit / Zeptat se, 8 s) instead of opening its 2D card;
  a floating action bar next to the selected entity (Zavrit x, Otevrit, Spojit, Zeptat se; Delete, Esc, Enter keys); a Deck window
  (dock button, key D) with filter chips, search, sort, paging, pin, tags, two-step Forget, and drag-from-tile onto the desk or the chat.
  See docs/desk.md.
- Hand gestures (client only, MediaPipe in the browser): dock button + draggable preview; two hands scale/dolly, pinch grabs and moves,
  crossed arms close the topmost panel or cancel a drag, fist releases, flat spread hands explode the scene, optional open-palm Stop
  (off by default). `scripts/fetch-gesture-model.sh` downloads the model; `?gesturedemo` drives it from the mouse. See docs/ui-gestures.md.
- Files and images are entities in the 3D scene: scene kinds `entity` (holographic tile with thumbnail or glyph, title, link port) and `link`
  (glowing curve with flowing particles), common prop `ref`, auto-layout, double-click opens the card, context menu (open, link, remove from the deck).
- Tools `entity_link`, `entity_unlink`, `entity_list`, `entity_open`, `entity_arrange`, `entity_run`; `read_file`, `summarize_file`, `analyze_image` accept `ref`.
- Messages `entity_open`, `entity_link`, `entity_remove`. Shared glyph drawing moved to `frontend/src/core/glyphs.ts` (new audio, archive, tool, model, note glyphs).
- Photo editing: `image_edit` (merge people from several photos, enhance, remove background, outpaint, custom) with Gemini image models, stored as a new derived image with provenance, plus `image_compare`.
- `house_from_sources` builds a 3D `building` model from PDF plans and photos in one analysis (conflicts and open questions reported); `house_refine` proposes updates from a later inside photo. The building pack accepts `wall_color`.
- Thinking setting "Premysleni" has a fifth level `max` ("Maximalni"): the strongest reasoning each agent model supports
  (LiteLLM models: the highest effort the catalog advertises or the proxy lists in a 400; Gemini agent models: high); the
  voice model stays at high.
- LiteLLM reasoning models that support max effort are labelled "(max thinking)".
- Memory graph: server-side search from the toolbar (Enter or magnifier sends `memory_search`), highlighted result orbs with the rest dimmed, camera fly-to and fit, a collapsible hits panel (kind glyph, score bar, relative time, project, snippet, summary, keyboard and touch friendly), and "Zrusit hledani" restoring the generic graph without a server rebuild. Query graphs opened by the model via `show_memory_graph(query)` show the same state.
- Views: a second view of the same kind updates the open panel in place when its renderer supports it.
- Tests: `frontend/tests/memhits.mjs` (pure logic, `node --experimental-strip-types`) and `memhits_dom.mjs` (hits panel DOM, no WebGL).

### Changed
- `file_to_scene` and `show_in_scene` place an entity tile instead of a floating card or `image` plane; the file card opens on double-click. Wheel over a card scrolls it and no longer zooms the scene.
- The agent model list offers only Gemini 3.x and newer (no 2.x, 1.5 or `*-latest` aliases); the default agent model is
  the newest `gemini-3*-flash` in the live catalog, and a pin that vanished falls back to it with a notice.

## [20261121.3] - 2026-11-21

### New
- Any file can be dropped or attached (pdf, docx, xlsx, csv, epub, zip, text, code, html, json, audio/video as stored files): content-based type detection, bounded extraction, a `file_card` tile on the desktop, `file_upload`/`file_ready` messages, `GET /api/files/<id>` downloads and the `read_file`, `list_files`, `file_to_scene` and `summarize_file` model tools.
- "Nova konverzace" button (and Ctrl+Shift+N) in the chat header: stops everything, forgets the chat and voice context and starts fresh while memory, MCP, settings and the scene stay (`new_conversation`, optional `clear_scene`).
- Echo protection for phones: playback through a media element (browser echo cancellation reference), richer mic constraints, a half-duplex echo gate with a "Zvuk" settings section (headphones / speaker / automatic), `audio_profile` turn-detection tuning and a self-echo turn filter; see `docs/audio-echo.md` (needs a test on a real phone).
- Conversation language (default Czech) and per-model Live voice selection, with `set_language` / `set_voice` and a "Hlas a jazyk" settings section.
- One "Premysleni" (thinking level) setting, default high, for the Live voice model and the agent models (`set_thinking`, `FRIDAY_THINKING`).
- A Live connection that the model rejects now ends with a readable `error` instead of a stuck thinking state.
- Czech-tuned turn detection (`FRIDAY_VAD_*`) and an input transcription language hint.

### Changed
- Mic downsampling uses a windowed-sinc low-pass instead of box averaging (no aliasing).
- Persona: Friday is a woman and addresses the user as "Šéfe" sparingly, only in Czech.
- Default language is `cs-CZ` everywhere (`.env.example` said `en-US`); default voice is Kore.

## [20261121.1] - 2026-11-21 - first public release

### New
- Voice assistant on Gemini Live with non-blocking tools and session resumption.
- 3D scene DSL, parametric models with undo/redo and the `pcb`, `enclosure` and `building` packs.
- Rich view panels, image awareness, memory orbs, MCP client, web search, approval flow.
- Touch/tablet gestures and zoom by drawing.
- STOP button (and Esc): cancels playback, mic, capture, running tools, agent turns and approvals.
- Release tooling: `scripts/release.py`, privacy pre-commit hook, CI tests and a multi-arch Docker release.

### Changed
- Optional integrations (memory, MCP hub, LiteLLM, Hermes) are configured only through environment variables;
  the hub variables are `MCP_HUB_URL` / `MCP_HUB_TOKEN`, the Home Assistant token is `HA_TOKEN`.

### Fixed
- Nothing yet.

### Security
- No authentication is built in; run it behind an authenticating reverse proxy.
