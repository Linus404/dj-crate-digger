"""Genre spellings, so one search or exclusion covers the common variants."""

from __future__ import annotations

import re

# Each group is one genre written different ways.
_GROUPS = (
    ("drum & bass", "dnb", "drum and bass", "drum n bass", "drumandbass", "drumnbass"),
    ("neurofunk", "neuro"),
    ("hip hop", "hip-hop", "hiphop", "hip hop rap"),
)


def fold(text: str) -> str:
    """Ignore case, spaces and punctuation: "Hip-Hop" == "hiphop"."""
    return "".join(re.findall(r"[^\W_]+", text.lower()))


def spellings(term: str) -> list[str]:
    """The term plus its known variants, including the joined form ("hardtechno")."""
    key = fold(term)
    for group in _GROUPS:
        if key in map(fold, group):
            return list(dict.fromkeys([term.lower(), *group]))
    joined = re.sub(r"[\s-]+", "", term.lower())
    return list(dict.fromkeys([term.lower(), joined]))


def is_excluded(genre: str, tags: list[str], description: str, exclude: list[str]) -> bool:
    """True if the genre, a tag or a #hashtag matches an excluded genre."""
    banned = {fold(s) for term in exclude for s in spellings(term)} - {""}
    if not banned:
        return False
    found = [genre, *tags, *re.findall(r"#([\w-]+)", description)]
    # "Hip-hop & Rap" also counts as "rap", but "Drum & Bass" must not count as "bass".
    if fold(genre) not in map(fold, _GROUPS[0]):
        found += re.split(r"[&/,|]", genre)
    return any(fold(value) in banned for value in found)
