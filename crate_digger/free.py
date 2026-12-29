"""Decide whether a SoundCloud track is offered as a free download."""

from __future__ import annotations

import re

_FREE_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bfree\s*(dl\b|d/l|download)",  # free DL, freedownload
        r"\bdownload\w*\s*(it\s+|is\s+|for\s+)?free\b",
        r"\bfor\s+free\b",
        r"[\[\(\{]\s*free\b[^\]\)\}]*[\]\)\}]",  # [FREE], (free track)
    )
]
# A bare "free" counts only when set off in a title or buy button: "Song - FREE".
_FREE_LABEL = re.compile(r"(^\s*free\s*[:|!\-]|[|/\-–—!*+]\s*free\b|\bfree\s*[!*]*\s*$)", re.IGNORECASE)

# Download gates. Bandcamp is not one: a Bandcamp link is usually a paid release.
_GATE_DOMAINS = ("hypeddit.com", "toneden.io", "theartistunion.com", "droploud.com", "feedtabs.com")


def detect_free_text(title: str, description: str = "", buy_text: str = "") -> bool:
    """True if the title, description or buy button offers a free download."""
    everything = "\n".join((title, description, buy_text))
    if any(p.search(everything) for p in _FREE_PATTERNS):
        return True
    if _FREE_LABEL.search(title):
        return True
    # Buy button labelled e.g. "FREE" (the URL after the label is ignored).
    if re.search(r"\bfree\b", buy_text.split("http")[0], re.IGNORECASE):
        return True
    lowered = everything.lower()
    return any(domain in lowered for domain in _GATE_DOMAINS)
