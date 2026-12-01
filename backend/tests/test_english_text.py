# backend/tests/test_english_text.py
"""The interface speaks English: tool descriptions and user-facing backend strings carry no Czech."""

import re
from pathlib import Path

from app import agent_wiring
from app.scene import SceneStore
from app.voice.tools import ToolRegistry

APP = Path(__file__).resolve().parents[1] / "app"
DIACRITICS = re.compile("[ěščřžýáíéúůďťňĚŠČŘŽ]")
# ASCII-folded Czech words that used to appear in notices, HUD labels and tool descriptions.
DENYLIST = re.compile(
    r"\b(Zavrit|Otevrit|Spojit|Zeptat|Hledam|Hledat|Vzpominam|Nacitam|Stavim|Pracuji|Zrusit|Zapomenout|Dilna|"
    r"Zastaveno|Ozvena|potlacena|Nic nenalezeno|Nova dilna|Nova konverzace|pamet|shrn soubor|Odpovez cesky)\b",
    re.IGNORECASE,
)
# Czech is data or the Czech-language instruction itself in these files.
ALLOWLIST = {
    "voice/prompt.py",  # PERSONA_CS tells the model how to speak Czech
    "assets/synonyms.py",  # Czech search synonyms (input words)
    "webpages/extract.py",  # Czech stop words and charset sniffing
    "voice/language.py",  # native language names
}
# Documentation that explains Czech examples (comments and docstrings mention Czech on purpose).
DOC_ONLY = {"files/ops/pdfwrite.py", "agent/prompt.py"}


def test_tool_descriptions_are_english():
    async def emit(msg: dict) -> None:
        return None

    tools = agent_wiring.AgentSession(SceneStore(), emit, ToolRegistry()).registry.tools
    assert tools
    bad = []
    for name, tool in tools.items():
        texts = [tool.description, repr(tool.parameters)]
        for text in texts:
            hit = DIACRITICS.search(text) or DENYLIST.search(text)
            if hit:
                bad.append(f"{name}: {hit.group(0)!r}")
    assert not bad, bad


def test_backend_sources_have_no_czech_ui_text():
    bad = []
    for path in sorted(APP.rglob("*.py")):
        rel = path.relative_to(APP).as_posix()
        if rel in ALLOWLIST or rel in DOC_ONLY:
            continue
        for number, line in enumerate(path.read_text(encoding="utf8").splitlines(), 1):
            hit = DIACRITICS.search(line) or DENYLIST.search(line)
            if hit:
                bad.append(f"app/{rel}:{number}: {hit.group(0)!r}")
    assert not bad, bad


def test_czech_persona_stays_czech_and_the_rest_is_english():
    from app.voice import prompt

    assert "Šéfe" in prompt.PERSONA_CS and "tykáš" in prompt.PERSONA_CS
    assert not DIACRITICS.search(prompt.RULES + prompt.PERSONA_OTHER)
