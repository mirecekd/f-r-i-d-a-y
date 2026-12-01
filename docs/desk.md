# Desk interactions (entities and the Deck)

The desk is the 3D scene. Files, photos and saved items appear on it as entity tiles; the Deck is the browsable list of everything stored.

## After a drop
A dropped or attached file goes to the desk first. When the upload answer (`file_ready` / `image_ready`, id `X`) and the scene object whose
`ref.id` is `X` have both arrived, the client selects the new entity once, glides the camera to it and shows a toast
"File on the desk: <name>" with `Open` (`entity_open`) and `Ask` (chat text `What is the file <name>?`). The toast disappears
after 8 s. The automatic `file_card` / `image_card` view that follows such an upload (within 2.5 s) is not shown; open it with `Open`.
You can also just ask by name in the chat ("co je soubor architect.webp"); the backend resolves the name.

## Action bar
With exactly one entity selected, a bar follows it on screen (above its top edge, below when there is no room, clamped to the viewport):
`Close x` (`entity_remove`: leaves the desk only, the stored item stays in the Deck), `Open`, `Link` (link mode), `Ask`.
Keys: Delete / Backspace remove, Esc deselects, Enter opens. They are ignored while typing in a field or while the Deck is open.
Targets are at least 44 px. Maths: `frontend/src/ui/entitybar_logic.ts`.

## Deck window
Dock button or key D. Sends `deck_list {type?, q?, offset?}` and renders the `deck` answer as tiles: thumbnail or glyph, title, subtitle,
relative time, tag chips, pin star, provenance line "vznikl z: N polozek" (opens the first parent). Type filter chips with counts, debounced
search (250 ms), sort (newest / pinned first / name), `Load more` paging, arrow / Home / End keys between tiles, Enter opens.
Tile actions: `To desk` (`deck_place`), context button with Pin, Tags... (`deck_tag`), Forget (two clicks within 4 s, `deck_forget`).
`deck_changed` while the window is open refreshes the list.

Drag a tile by its thumbnail: a ghost follows the pointer (mouse or touch). Dropping on the 3D canvas sends `deck_place {id, pos}` with the
point where the camera ray meets the desk plane `y = 1.2` (`dropPositionOnDesk`; a drop that misses the desk sends no `pos`). Dropping on the
chat panel sends the chat text `Pouzij <title> (<id>)`.

## File previews

Every stored file gets a miniature like an image does: a white sheet with a thin border, a coloured top bar per kind (PDF red, Word blue,
spreadsheet green, CSV teal, EPUB amber, text and code grey), the file name, then the first ~14 lines (the first page for a PDF), a real
grid of 6 rows and 5 columns for CSV and spreadsheets, monospace for code, JSON and zip listings, a waveform glyph for audio, and a footer
with the kind and the pages or rows. It is drawn with Pillow only (no browser), at 320 x 220 px and under 40 kB, and is deliberately
unreadable at 100 percent: it is meant to be recognised.

- Stored as `<id>.preview.png` next to the file when it is saved (uploads and files the model derives or exports); the sidecar gets
  `preview_done`. A failed render is logged and never breaks the upload.
- Served by `GET /api/previews/<id>.png` (strict 32 hex id, `nosniff`, long cache); the deck item `thumb_url` points there.
- Files stored earlier are rendered once, in a thread, at the first deck listing; the flag keeps it from repeating.
- The 3D desk tile of a file gets the same image as `thumb`. The tile applies `THUMB_GAIN` 0.22 to thumbnails, so the white sheet shows as
  a light grey one there.

## Workshop
A Workshop is a place in the same 3D scene, far from the desk (the server gives each one an origin); the browser only moves the camera
and shows a side panel. Enter with the key W (opens the selected workshop tile, else the last visited one, else creates a new one), by
double-clicking a workshop tile, by `Open workshop` on a Deck tile of type `workshop`, or with `New workshop` in the Deck window (`workshop_new`).
Leave with `Odejit z dilny`, W or Esc (Esc steps aside while a dropdown, dialog, chat or the Deck is open); the camera glides there and back.

Panel (docked right, bottom left on narrow screens, collapsible, 44 px targets): the title, the server's warnings, one slider plus numeric field per
parameter (sent as `workshop_param`, at most 12 per second per parameter, the final value at once on release), the sources (click focuses the entity
in 3D, `x` asks the model `Remove the source <title> from the workshop`), `Undo` / `Redo` (`workshop_undo` / `workshop_redo`) and a question field (chat).
An empty workshop shows `Hod sem obrazek nebo soubor z Decku a rekni, co mam postavit.` Dragging a Deck tile onto the canvas while a workshop is
open sends the chat text `Add <title> (<id>) to the workshop` instead of `deck_place`. The entity bar's `Close x` is hidden inside a workshop.

Snapshots: on `workshop_snapshot_request` the browser renders one frame from the current camera, scales it to at most 1024 px (or the requested
width), encodes a JPEG (quality 0.8 down to 0.3, then narrower renders) until it is at most 800 kB and answers `workshop_snapshot`; with the tab
hidden the answer carries `error: "hidden"`. Code: `frontend/src/ui/workshop*.ts`, `Stage.snapshot`. Tests: `tests/workshop_logic.mjs` (node),
`tests/workshop.mjs` (DOM harness `tests/workshop_page`, no WebGL).

## Moving objects

- **Mouse**: press an object with the left button and drag. The object follows the pointer in the plane parallel to the screen, at its own depth. The cursor shows an open hand over objects and a closed hand while dragging.
- **Touch and pen**: one finger on an object drags it; one finger on empty space orbits; two fingers still pinch and pan.
- **Click**: a press that moves 6 px or less is a click (select), as before.
- **Esc** (or losing focus) cancels the drag and puts the object back.
- **Orbit stays** on empty space, with the middle and right buttons, and with Alt, Ctrl or Meta held (those belong to the entity bar).
- **Never moved**: platform and ring of a workshop stage (`ws:` ids), links (they follow their ends), and objects inside a group (dragging one moves the whole group).
- **Server and undo**: on release the browser sends one `scene_move`; the server keeps the position (a reload shows it) and journals it as one undo step ("moved wall_1"). A hand grab sends the same message when it ends.
