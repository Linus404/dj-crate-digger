"""Web server: JSON API plus the static single-page UI."""

from __future__ import annotations

import argparse
import logging
import webbrowser
from pathlib import Path
from threading import Timer
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from crate_digger import __version__, bandcamp, soundcloud
from crate_digger.common import SearchError, split_terms

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_TERMS = 30

# Only our own scripts run; remote hosts are limited to artwork, audio and the SoundCloud player.
CSP = (
    "default-src 'self'; "
    "img-src 'self' data: https://*.sndcdn.com https://*.bcbits.com; "
    "media-src 'self' https://*.bcbits.com; "
    "frame-src https://w.soundcloud.com"
)

app = FastAPI(title="DJ Crate Digger", version=__version__)


def _check_query(q: str, exclude: str) -> None:
    terms = split_terms(q)
    if not terms:
        raise HTTPException(422, "Enter at least one genre or search term.")
    if len(terms) > MAX_TERMS:
        raise HTTPException(422, f"Use at most {MAX_TERMS} comma-separated terms.")
    if len(split_terms(exclude)) > MAX_TERMS:
        raise HTTPException(422, f"Exclude at most {MAX_TERMS} genres.")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", headers={"Content-Security-Policy": CSP})


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/api/soundcloud/search")
def soundcloud_search(q: str = Query(...), exclude: str = "") -> dict:
    _check_query(q, exclude)
    try:
        items, warnings = soundcloud.search(q, exclude)
    except SearchError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"items": items, "warnings": warnings}


@app.get("/api/bandcamp/search")
def bandcamp_search(
    q: str = Query(...), sort: Literal["new", "top", "rand"] = "new", exclude: str = ""
) -> dict:
    _check_query(q, exclude)
    try:
        items, warnings = bandcamp.search(q, sort, exclude)
    except SearchError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"items": items, "warnings": warnings}


@app.get("/api/bandcamp/release")
def bandcamp_release(band_id: int = Query(..., ge=1), release_id: int = Query(..., ge=1)) -> dict:
    try:
        return bandcamp.release(band_id, release_id)
    except (OSError, ValueError) as exc:
        logger.warning("Release lookup failed: %s", exc)
        raise HTTPException(502, "Could not load this release from Bandcamp.") from exc


@app.get("/api/bandcamp/stream")
def bandcamp_stream(url: str = Query(...)) -> RedirectResponse:
    try:
        return RedirectResponse(bandcamp.resolve_stream(url))
    except (OSError, ValueError) as exc:
        logger.warning("Stream lookup failed: %s", exc)
        raise HTTPException(502, "Could not load this preview from Bandcamp.") from exc


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def main() -> None:
    parser = argparse.ArgumentParser(prog="dj-crate-digger", description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser window")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    if not args.no_browser:
        Timer(1, webbrowser.open, [f"http://localhost:{args.port}"]).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port)
