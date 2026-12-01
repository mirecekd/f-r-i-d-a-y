# Interface text

All interface text is English: buttons, panels, toasts, dialogs, labels, placeholders, HUD task labels, settings, the gesture lab and
probe, error and notice messages, and the tool descriptions and results the model reads. The spoken language stays selectable
(`GEMINI_LANGUAGE`, default `cs-CZ`); when the user speaks Czech, Friday answers in Czech by voice and in chat (that is model output).

## What stays Czech on purpose

- `PERSONA_CS` in `backend/app/voice/prompt.py`: the instruction that tells the model how to speak Czech (feminine forms, informal address,
  the address "Sefe" only when called by name).
- Input data: Czech synonyms in `backend/app/assets/synonyms.py`, Czech stop words and charset sniffing in `backend/app/webpages/extract.py`,
  native language names in `backend/app/voice/language.py`.

## Glossary

| Term | Used for |
|---|---|
| Close / Open / Link / Ask | entity bar and toast buttons (`Close x` removes from the desk only) |
| Add link | Deck top-bar input for a web page |
| Deck | the library of stored items; tile actions `To desk`, `Pin`/`Unpin`, `Tags...`, `Forget` |
| Workshop | the build place; `New workshop`, `Open workshop`, `Leave workshop`, `Undo`, `Redo` |
| Record / Probe | gesture lab buttons (last 20 s recording, guided probe) |
| Thinking | thinking level setting (Minimal, Low, Medium, High, Maximum) |
| Sound | headphones / speaker / automatic echo handling |
| Voice and language | voice and spoken language pickers |
| Hand gestures | gesture button and settings section |
| Model credits | author and licence list of catalog models |
| HUD labels | Searching, Remembering, Handling files, Looking at images, Building, Calling a tool, Working |

Times read "just now", "5 min ago", "3 h ago", "2 days ago". Counts read "1 result", "12 results". Numbers and units are unchanged.

## Guard tests

`frontend/tests/ui_text.mjs` (`npm run test:text`) scans `frontend/src` and `index.html` for Czech diacritics and ASCII-folded Czech words;
`backend/tests/test_english_text.py` does the same for tool descriptions and `backend/app` (allowlist: the files above).
