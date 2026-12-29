"""SoundCloud search.

Calls SoundCloud's web search API through yt-dlp's extractor, which manages the
client id. Both the API and `_call_api` are unofficial, so an update on either
side can break this.
"""

from __future__ import annotations

import re

import yt_dlp

from crate_digger.common import run_queries, split_terms
from crate_digger.free import detect_free_text
from crate_digger.genres import is_excluded, spellings

PAGE_SIZE = 200
_TAG_RE = re.compile(r'"([^"]+)"|(\S+)')


def parse_tags(tag_list: str) -> list[str]:
    """SoundCloud tags are space-separated; multi-word tags are quoted."""
    return [quoted or bare for quoted, bare in _TAG_RE.findall(tag_list or "")]


def to_track(item: dict) -> dict | None:
    """Convert an API item to a result, or None if it isn't a free download."""
    url = item.get("permalink_url")
    if not url:
        return None
    title = (item.get("title") or "").strip()
    description = item.get("description") or ""
    buy_text = " ".join(filter(None, [item.get("purchase_title"), item.get("purchase_url")]))

    free_via = []
    if item.get("downloadable") and item.get("has_downloads_left"):
        free_via.append("button")
    if detect_free_text(title, description, buy_text):
        free_via.append("text")
    if not free_via:
        return None

    publisher = item.get("publisher_metadata") or {}
    user = item.get("user") or {}
    duration = item.get("full_duration") or item.get("duration")
    return {
        "id": str(item.get("id") or url),
        "title": title,
        "artist": (publisher.get("artist") or user.get("username") or "Unknown").strip(),
        "url": url,
        "artwork": item.get("artwork_url") or user.get("avatar_url"),
        "duration": round(duration / 1000) if duration else None,
        "date": (item.get("created_at") or "")[:10],
        "genre": item.get("genre") or "",
        "tags": parse_tags(item.get("tag_list")),
        "description": description,
        "plays": item.get("playback_count") or 0,
        "likes": item.get("likes_count") or 0,
        "free_via": free_via,
    }


def search(query: str, exclude: str = "") -> tuple[list[dict], list[str]]:
    """Free tracks for comma-separated terms. Returns (tracks, warnings)."""
    queries: list[tuple[str, str]] = []
    for term in dict.fromkeys(s for t in split_terms(query) for s in spellings(t)):
        # Text search, "free" text search, and genre/tag search.
        queries += [("text", term), ("text", f"{term} free"), ("tag", term)]
    tracks, warnings = run_queries(_fetch, queries)
    banned = split_terms(exclude)
    return [t for t in tracks if not is_excluded(t["genre"], t["tags"], t["description"], banned)], warnings


def _fetch(query: tuple[str, str]) -> list[dict]:
    kind, text = query
    params = {"q": text} if kind == "text" else {"q": "*", "filter.genre_or_tag": text}
    opts = {"quiet": True, "no_warnings": True, "socket_timeout": 15}
    with yt_dlp.YoutubeDL(opts) as ydl:
        ie = ydl.get_info_extractor("Soundcloud")
        ie.initialize()
        data = ie._call_api(
            f"{ie._API_V2_BASE}search/tracks",
            text,
            query={**params, "limit": PAGE_SIZE},
            headers=ie._HEADERS,
        )
    return [track for item in data["collection"] if item and (track := to_track(item))]
