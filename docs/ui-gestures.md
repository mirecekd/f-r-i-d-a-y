# UI gestures (client only)

## Zoom by drawing

Draw an outline on the screen and the 3D view zooms to it.

- Enable with the magnifier button in the dock or the `Z` key; on a desktop hold `Shift` and drag without any button.
- Drag draws a glowing freehand outline with a dashed bounding rectangle (it does not orbit). Release zooms. `Esc` cancels.
- Strokes shorter than 12 px are taps and are left to selection.
- Top-level objects whose projected bounds are at least half inside the rectangle are framed together. With no object, the camera targets the rectangle centre (camera-facing plane through the orbit target) and dollies so the rectangle fills the viewport.
- Release with `Alt` or `Ctrl` to select the enclosed objects instead (sends `{t:'select', ids}`).
- Every zoom pushes the previous view on a history (max 20): `ZPET` button or `Backspace` pops. Double-tap on empty space (or `Home`) returns to the home view saved at load.
- With zoom mode off the overlay ignores pointers, so one-finger orbit and two-finger pinch/pan are unchanged. With it on, the overlay has `touch-action: none`.

Code: `ui/zoombox.ts` (controller), `ui/zoomdraw.ts` (canvas), `core/zoommath.ts` (math).

## Hand gestures

A webcam tracks both hands (MediaPipe HandLandmarker, in the browser). Enable it with the open-hand button in the dock (next
to the magnifier); a small draggable preview shows the mirrored video, the 21-point skeleton and the current gesture. The
first time it shows "Stand so that both hands are visible". The on/off state is kept in `localStorage` key `friday.gestures`.

| Gesture | Effect |
|---|---|
| Two pinching hands apart / together | Scale the held entity, or dolly the camera when nothing is held (ratio of the current hand distance to the distance at the start) |
| One-hand pinch (thumb + index touching, index not curled onto the palm; the other fingers may be curled) and move | Grab and move the entity under the pinch; pan the camera when nothing is there |
| Pinch with both hands on an entity | Rotate it by the angle of the line between the hands (about the camera axis); with no entity the camera orbits |
| Two open hands, moving | Camera: ratio of the wrist distance = dolly (`camzoom`), change of the angle of the line between the hands = orbit about the vertical axis (`camturn`), midpoint = pan. It starts as soon as the hands move (a 250 ms settling period after they appear only re-anchors) |
| One open hand swung sideways (>= 2 direction reversals of >= 0.2 view width within 2.0 s, peak speed >= 0.3 width/s; works from sparse samples: gaps up to 600 ms between seen frames are bridged, so a hand the model loses for up to 40 percent of the frames still waves) | `wave`: the camera orbits the scene by 25 degrees in the stroke direction (tweened 450 ms); refractory 600 ms; never while pointing or pinching |
| Cross the arms (X, held 250 ms; the recorded label order is assumed until the hands were seen apart) | Close the topmost open panel; during a drag it cancels the drag and restores the start state |
| Open palm held still for 1.8 s (one hand), with no pointing, pinching, grab, camera or wave in the 1.5 s before | `{t:'stop'}`, only if "Otevrena dlan = Stop" is ticked in Settings > Gesta rukou (default off) |
| Fist | Release |
| Point with the index finger (index joint angle >= 140 degrees and at least 35 degrees straighter than the straightest of the other three; thumb ignored) | A cursor ring follows the fingertip through the active zone; over an object the ring turns amber, grows and shows the entity id. No grab or pair starts while pointing |
| Point and hold still (within 0.025 of the screen for 0,8 s) | Dwell select (the only way to select; moving the hand toward the camera does NOT select), a thin ring around the cursor fills meanwhile; selects the object under the cursor (same path as a mouse click, so the server gets `{t:'select'}`) or clears the selection on empty space; 700 ms refractory. Can be switched off in the lab |
| Both hands wide, open and flat (all fingers >= 150 degrees, palms toward the camera) held NEARLY STILL for 1.2 s (wrist distance changes < 3 percent, line angle < 6 degrees), only when the lab flag `flatten` is on (default OFF: it fired by accident in the recordings) | Explode the scene (`explode` op, factor proportional to the spread, at most ~8 per second); bringing the hands together restores it; rotating the line or moving the pair hands over to the camera |

Recognition (`gesture/logic.ts`, pure): pinch = thumb tip to index tip over palm size (wrist to middle MCP) below 0.45, released above 0.6,
and the index tip at least 1.15 palm sizes from the wrist (1.0 once pinching), so a touching pinch with three curled fingers is a pinch and
not a fist (`gesture/hand.ts`); open palm = every fingertip farther from the wrist than its PIP joint; fist = all four fingers curled.
Poses need 3 frames, landmarks are exponentially smoothed. Pinch hysteresis (`gesture/pinchhold.ts`): a pinching hand whose pose flickers (e.g. to fist while the other fingers close during a drag) stays a pinch for up to 250 ms while thumb and index tips are within 0.7 palm sizes and the index tip is at least 0.95 palm sizes from the wrist; a real fist or a longer flicker still releases. Camera mode (two open hands moving) always wins over flatten. A hand lost for up to 500 ms keeps its state (the model often drops the hand);
Joint angles are in
`gesture/joints.ts`, the open-pair decision in `gesture/openpair.ts`, stop in `gesture/stopwatch.ts`, wave in `gesture/wave.ts`.
The logic works in mirrored screen space and ignores the handedness label for identity.

### Pointing, cursor and the active zone

The fingertip (landmark 8) is filtered with a One Euro filter (`gesture/oneeuro.ts`, mincutoff 1.2, beta 0.015, dcutoff 1.0) and mapped
through the active zone (`gesture/zone.ts`): the central part of the camera view x 0.18..0.82, y 0.12..0.78 is stretched to the whole
screen, so the corners are reachable without leaving the view. Pointing is decided by joint angles (mean of the MCP-PIP-DIP and
PIP-DIP-TIP angles of the index >= 140 degrees to start, >= 130 to keep; the gap to the straightest of the other three fingers >= 35 to
start, >= 25 to keep); a break of the pose shorter than 400 ms does not end pointing, a pinch does; a hand lost for over 500 ms ends pointing; a pinch within 200 ms after the pose changed from
point is ignored. A select over an open view panel (DOM) is not sent to the 3D scene. The state machine is `gesture/pointer.ts`
(pure), the DOM cursor `ui/gesturecursor.ts`, the scene side `gesture/pointing.ts`.
Two-finger rotate and zoom of a selected object (tablet style) is a later step and is not implemented.

### Hand reticle

While gestures are on, every tracked hand (at most two) always has a small marker on the screen, so you can tell whether the camera
sees the hand, which pose the system recognises and where the hand maps. The shape changes with the state:

| State | Shape | Anchor |
| --- | --- | --- |
| `seen` (open palm or any other pose) | thin open ring with four ticks | middle finger knuckle (MCP) |
| `point` | the cursor ring with the dwell arc (`ui/gesturecursor.ts`); the reticle draws nothing there, so there is one ring only | index fingertip |
| `pinch` | filled dot inside a ring that keeps closing | midpoint of thumb and index tip |
| `fist` | small solid square | middle finger knuckle |
| `lost` | dashed ring at 40 percent opacity, fading out | last known position |

The position uses the same zone mapping as the pointer, mirrored like the other gesture code, with a 40 ms exponential smoothing. A hand
that flickers out and back stays drawn unchanged for 250 ms; from 250 ms to 600 ms without the hand the marker is `lost` and fades; after
600 ms it is gone. The first hand is cyan, the second amber. A small label under the marker names the state (hand, point, pinch, fist,
lost); `gestures.hint` (stored as `hint` in the `friday.gestures` entry of localStorage, default on) switches it off, and the gesture lab
has a checkbox for it. The reticle is hidden when gestures are switched off or the tab is hidden.

Tunable constants are in `gesture/reticle_logic.ts`: `HOLD_MS` 250, `GONE_MS` 600, `SMOOTH_MS` 40, `LOST_OPACITY` 0.4. The pure logic is
tested by `tests/reticle_logic.mjs` (part of `npm run test:gesture`), the DOM without WebGL by `tests/reticle_dom.mjs` (`npm run test:reticle`).

### Selected object wins

Select first, then drag, as on a tablet (`gesture/pick_logic.ts`, called by `GestureMapper.grab`). When the selection holds exactly one id
that still exists, a one-hand pinch moves THAT object wherever the fingers are (over empty space or over another object), and a two-hand
pinch scales and rotates it; children map to their top-level ancestor, `ws:` objects and links hold nothing (the same `dragTargetId` rule as
the mouse drag). With an empty or multiple selection the pinch picks the object under the fingers as before, and an empty pick pans the camera.
A pinch that starts within 300 ms after a `select` event picks nothing, so an accidental pinch while the cursor ring still shows does not
overwrite the dwell selection (`SELECT_GUARD_MS`). The held object does not change when the selection changes mid-grab. Releasing keeps the
selection; point at empty space and dwell, or press Esc, to clear it. While a selected object is held the cursor ring follows the hand and
its label shows the held id.

### Gesture lab and recording

Open the lab with `?gesturelab` or Shift+L (while gestures are on). It shows per hand the pose, pinch ratio, curled fingers (which),
palm size, its change over 300 ms, fingertip speed and detection score, plus fps, hand count,
the mode of the logic and the last 10 events. Sliders: mincutoff, beta, pinch on / off, dwell on / off, flatten on / off (a saved `push` key from older versions is ignored); stored in
`localStorage` key `friday.gesturelab`. The button "Record" downloads the last 20 s of raw frames as `gesture-recording.json`
(landmarks x, y, z rounded to 4 decimals, timestamps, handedness, score; no image data) so a real hand can be replayed through the
pure logic tests.

### Gesture probe

A guided recording with exactly two actions per run, so nothing has to be read or coordinated while the hands move. Open it with the
"Probe" button in the gesture lab or with the URL flag `?gestureprobe` (the gesture dock button must be on so the tracker runs). Pick a
scenario, press START and follow the one big line of text: a 3 s "GET READY", step 1, a 2 s pause, step 2 (about 20 s in all). A thin bar
shows the time left of the step, a short beep marks every change and a lower beep the end; a small `hands: N` line shows that the tracker
sees the hands. STOP ends the run early and still uploads what was recorded.

| Id | Step 1 | Step 2 |
| --- | --- | --- |
| A | pinch and pull slowly right | release, pinch again and pull left |
| B | point and hold 3 s still | point and move the hand quickly toward the camera and back |
| C | both open hands apart and together | both open hands: turn the line between them like a steering wheel |
| D | right hand waves left-right 3x | left hand the same |
| E | fist, open palm, fist | cross the forearms for 1 s |
| F | both hands in pinch: apart and together | both hands in pinch: turn the line between them |

At the end the page POSTs the landmark frames to `POST /api/recordings` (see docs/protocol.md) and shows "Nahrano: `name`, N snimku" and
"Tell the assistant: `letter` done"; the file lands in `<FRIDAY_DATA_DIR>/recordings/<letter>-<YYYYMMDD-HHMMSS>.json` (newest 60 are
kept) where the assistant can read it. If the upload fails, "Download" saves the same JSON locally.

Privacy: only the 21 landmark coordinates per hand are recorded and sent. No audio is recorded (the beep is only played), and no camera
image leaves the browser. The server keeps only whitelisted numeric fields and refuses cross-origin requests.

### Test without a camera

- Pure logic: `cd frontend && node --experimental-strip-types tests/gesture_logic.mjs` (synthetic landmark sequences).
- Mapper without a camera: open the app with `?gesturedemo` and drive it with the mouse: hold `G` and drag right/left = scale,
  `R` + drag = rotate, `M` + drag = move, `F` + drag right = flatten, `H` = close the topmost panel, `S` = stop gesture
  (honours the setting), `[` / `]` = wave left / right (the camera orbits 25 degrees), `Esc` during a drag = cancel. The pointed entity is the one under the cursor when the drag starts.

### Replaying a recording

`cd frontend && node --experimental-strip-types tests/replay.mjs gesture-recording.json` prints per second the poses, logic modes and
events of a lab recording. `tests/gesture_replay.mjs` replays private recordings from `FRIDAY_RECORDINGS_DIR` (default `<repo>/data/recordings`,
git-ignored) and prints `skipped: no recordings` when they are missing. `tests/gesture_probe_replay.mjs` replays the guided probe recordings `A-*.json` .. `F-*.json` of the same directory, prints a per-step table (events and poses, before and after the G7 round) and asserts the fixes; it skips cleanly without them. Constants to tune first: `tuning.pinchOn/pinchOff` and
`PINCH_REACH` (hand.ts), `POINT_ANGLE`/`POINT_GAP` (hand.ts), `STOP_HOLD_MS`/`STOP_QUIET_MS` (stopwatch.ts), `FLAT_HOLD_MS`, `FLAT_STILL_DIST`, `FLAT_STILL_ANGLE`,
`MOVE_DIST`, `MOVE_ANGLE` (openpair.ts), `WAVE_TURN`, `WAVE_REVERSALS`, `WAVE_MIN_SPEED`, `WAVE_GAP_MS` (wave.ts), `PINCH_OFF`, `PINCH_HOLD_REACH`, `PINCH_FLICKER_MS` (pinchhold.ts), `CROSS_HOLD_MS` (crossing.ts), `WAVE_ORBIT_DEG` (wavetween.ts).

### Model download

The model and the wasm runtime are not committed. The wasm comes from the npm package `@mediapipe/tasks-vision` (Apache-2.0)
as a lazily loaded chunk. The model `hand_landmarker.task` (Apache-2.0, Google MediaPipe, 7 819 105 bytes) is already inside the Docker image: the Dockerfile
fetches it at build time (never at boot) from
`https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`
and the build fails when its sha256 differs from `scripts/gesture-model.sha256`. Only a build WITHOUT Docker needs
`scripts/fetch-gesture-model.sh`, which downloads the same file, checks the same sha256 and puts it into `frontend/public/models/`
(git-ignored; copied to the served build by `npm run build`). The app requests
`/models/hand_landmarker.task` (override with `?gesturemodel=<url>`); when it is missing the preview says
"The gesture model is not installed: run scripts/fetch-gesture-model.sh". The backend must serve the `/models` directory of its static root.

### Privacy

The camera video never leaves the browser and nothing is stored: frames go only to the local MediaPipe runtime and landmarks
are discarded after each frame. Only the on/off flag and the stop-gesture flag are saved in `localStorage`. Tracking pauses to
about 1 frame per second while the tab is hidden. If the dock camera is already streaming, its stream is reused, otherwise the
tracker opens its own front camera after the click.

Code: `gesture/{hand,joints,tracks,pinchhold,crossing,logic,events,openpair,stopwatch,wave}.ts` (pure), `gesture/{mapper,cammove,wavetween}.ts` (scene), `gesture/{tracker,demo,prefs}.ts`
(glue), `ui/{gesturebtn,gesturepreview}.ts` (UI).
