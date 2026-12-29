"""Bandcamp search and previews, using unofficial Bandcamp APIs.

Search browses by tag and returns releases. A release counts as free when
Bandcamp flags it as a free download or its minimum price is 0
("name your price"). Previews use the public stream URLs, so no Bandcamp
cookies are needed in the browser.
"""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from crate_digger import __version__
from crate_digger.common import SearchError, run_queries, split_terms
from crate_digger.genres import spellings

_DISCOVER_API = "https://bandcamp.com/api/discover/1/discover_web"
_RELEASE_API = "https://bandcamp.com/api/mobile/24/tralbum_details"
_STREAM_REDIRECT = "https://bandcamp.com/stream_redirect?"
PAGE_SIZE = 500  # releases scanned per tag; only the free ones are kept

# Bandcamp answers "429 Too Many Requests" to bursts, so pace, retry and cache.
MIN_INTERVAL = 0.5  # seconds between requests
RETRIES = 3
CACHE_SECONDS = 600
SEARCH_TIMEOUT = 150  # large paced searches take a while

_lock = threading.Lock()
_next_slot = 0.0
_cache: dict[tuple[str, bytes | None], tuple[float, dict]] = {}


def _wait_for_slot() -> None:
    global _next_slot
    with _lock:
        slot = max(time.monotonic(), _next_slot)
        _next_slot = slot + MIN_INTERVAL
    time.sleep(max(0.0, slot - time.monotonic()))


def _fetch_json(request: urllib.request.Request) -> dict:
    for attempt in range(RETRIES + 1):
        _wait_for_slot()
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == RETRIES:
                raise
            retry_after = exc.headers.get("Retry-After", "")
            time.sleep(min(int(retry_after), 30) if retry_after.isdigit() else 3 * 2**attempt)
    raise AssertionError("unreachable")


def _request_json(url: str, body: dict | None = None, cache: bool = True) -> dict:
    data = json.dumps(body).encode() if body else None
    cached = _cache.get((url, data)) if cache else None
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": f"dj-crate-digger/{__version__}"},
    )
    result = _fetch_json(request)
    if len(_cache) >= 500:
        _cache.clear()
    _cache[(url, data)] = (time.monotonic(), result)
    return result


def _art_url(art_id: int | None) -> str | None:
    return f"https://f4.bcbits.com/img/a{art_id}_7.jpg" if art_id else None


def tag_name(term: str) -> str:
    return "-".join(re.findall(r"\w+", term.lower()))


def to_release(item: dict) -> dict | None:
    """Convert a discover item to a result, or None if it isn't free."""
    price = item.get("price") or {}
    url = (item.get("itemUrl") or "").split("?")[0]
    if not url or not (item.get("isFreeDownload") or price.get("amount") == 0):
        return None
    duration = item.get("duration")
    return {
        "id": str(item.get("itemId")),
        "band_id": item.get("bandId"),
        "title": (item.get("title") or "").strip(),
        "artist": (item.get("albumArtist") or item.get("bandName") or "Unknown").strip(),
        "url": url,
        "artwork": _art_url((item.get("primaryImage") or {}).get("imageId")),
        "duration": round(duration) if duration else None,
        "date": (item.get("releaseDate") or "")[:10],
        "location": item.get("bandLocation") or "",
        "track_count": item.get("trackCount") or 0,
        "free_via": "download" if item.get("isFreeDownload") else "name_your_price",
    }


def tag_names(value: str) -> list[str]:
    """All tag spellings for comma-separated genres."""
    return list(dict.fromkeys(tag_name(s) for term in split_terms(value) for s in spellings(term)))


def _discover(tags: tuple[str, ...], sort: str) -> list[dict]:
    """Free releases that carry all of `tags`."""
    data = _request_json(
        _DISCOVER_API,
        {
            "category_id": 0,
            "tag_norm_names": list(tags),
            "geoname_id": 0,
            "slice": sort,
            "time_facet_id": None,
            "cursor": "*",
            "size": PAGE_SIZE,
            "include_result_types": ["a"],
        },
        cache=sort != "rand",  # a repeated random search should give new releases
    )
    if "results" not in data:
        raise ValueError(f"Bandcamp API error: {data.get('error_type', 'unexpected response')}")
    return [{**release, "tag": tags[0]} for item in data["results"] if (release := to_release(item))]


def search(query: str, sort: str = "new", exclude: str = "") -> tuple[list[dict], list[str]]:
    """Free releases for comma-separated genres. `sort` is "new", "top" or "rand"."""
    tags = tag_names(query)
    releases, warnings = run_queries(lambda tag: _discover((tag,), sort), tags, SEARCH_TIMEOUT)

    # Search results carry no tags, so ask which releases have a searched AND an excluded tag.
    used = {release["tag"] for release in releases}  # no need to check tags that found nothing
    pairs = [(tag, banned) for tag in tags if tag in used for banned in tag_names(exclude)]
    if pairs:
        try:
            unwanted, problems = run_queries(lambda pair: _discover(pair, sort), pairs, SEARCH_TIMEOUT)
        except SearchError:
            unwanted, problems = [], ["failed"]
        if problems:
            warnings.append("Some excluded genres could not be checked and may still show up.")
        if sort == "rand":
            warnings.append("With random releases, some excluded genres may still show up.")
        unwanted_ids = {release["id"] for release in unwanted}
        releases = [r for r in releases if r["id"] not in unwanted_ids]
    return releases, warnings


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def resolve_stream(url: str) -> str:
    """Turn a stream redirect link into the audio file's address.

    Chromium browsers block the redirect itself (ERR_BLOCKED_BY_ORB), so the
    server follows it for them.
    """
    if not url.startswith(_STREAM_REDIRECT):
        raise ValueError("Not a Bandcamp stream link")
    try:
        urllib.request.build_opener(_NoRedirect).open(url, timeout=15).close()
    except urllib.error.HTTPError as exc:
        target = exc.headers.get("Location", "")
        host = urllib.parse.urlsplit(target).hostname or ""
        if target.startswith("https://") and host.endswith(".bcbits.com"):
            return target
    raise ValueError("Bandcamp did not return an audio address")


def release(band_id: int, release_id: int) -> dict:
    """Tracklist with preview streams, plus tags and description."""
    params = urllib.parse.urlencode({"band_id": band_id, "tralbum_type": "a", "tralbum_id": release_id})
    data = _request_json(f"{_RELEASE_API}?{params}")
    if "tracks" not in data:
        raise ValueError("Bandcamp did not return a tracklist")
    return {
        "tracks": [
            {
                "title": track.get("title") or "",
                "artist": track.get("band_name") or "",
                "duration": round(track["duration"]) if track.get("duration") else None,
                "stream": (track.get("streaming_url") or {}).get("mp3-128"),
            }
            for track in data["tracks"]
        ],
        "tags": [tag.get("name") for tag in data.get("tags") or [] if not tag.get("isloc")],
        "about": data.get("about") or "",
    }
