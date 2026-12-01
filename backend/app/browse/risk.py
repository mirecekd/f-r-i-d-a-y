# backend/app/browse/risk.py
"""Heuristics that stop a run and hand control back to the user: paying, logging in, sending, deleting."""

import re

_WORDS = re.compile(
    r"\b(pay|paying|payment|checkout|check out|purchase|buy now|place (?:an? |your |the )?order|credit card|card number|cvv|"
    r"password|passcode|log ?in|sign ?in|sign ?up|send (?:the |a |this |an )?(?:message|e-?mail|mail|dm)|delete|"
    r"remove (?:my |the )?account|transfer (?:money|funds)|submit (?:the )?order|confirm (?:the )?order)\b",
    re.IGNORECASE,
)
_URL = re.compile(r"/(?:log-?in|sign-?in|sign-?up|signin|checkout|payments?|billing|account/delete)(?:[/?#.]|$)", re.IGNORECASE)


def risk_in_text(text: str) -> str | None:
    """What the model announced next, if it looks like paying, logging in, sending a message or deleting."""
    m = _WORDS.search(text or "")
    return f"the next step looks like '{m.group(0).lower()}'" if m else None


def risk_in_url(url: str) -> str | None:
    m = _URL.search(url or "")
    return f"the page looks like a login, sign-up, checkout or payment page ({m.group(0).strip('/?#.')})" if m else None
