"""Helpers shared by the SoundCloud and Bandcamp sources."""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait

logger = logging.getLogger(__name__)

MAX_WORKERS = 4  # modest, so we don't get throttled
SEARCH_TIMEOUT = 45  # seconds for one source's whole search


class SearchError(Exception):
    """The source could not be searched at all."""


def split_terms(value: str) -> list[str]:
    """Split comma-separated input, dropping blanks and duplicates."""
    return list(dict.fromkeys(p.strip() for p in value.split(",") if p.strip()))


def run_queries[Q](
    fetch: Callable[[Q], list[dict]], queries: list[Q], timeout: float = SEARCH_TIMEOUT
) -> tuple[list[dict], list[str]]:
    """Run queries concurrently and merge results by id.

    Returns (items, warnings). Raises SearchError if every query fails.
    """
    pool = ThreadPoolExecutor(max_workers=MAX_WORKERS)
    futures = [pool.submit(fetch, q) for q in queries]
    done, _ = wait(futures, timeout=timeout)
    pool.shutdown(wait=False, cancel_futures=True)

    items: dict[str, dict] = {}
    errors: list[str] = []
    for future in futures:  # submission order keeps results stable
        if future not in done:
            errors.append("timed out")
        elif exc := future.exception():
            logger.warning("Query failed: %s", exc)
            errors.append(str(exc))
        else:
            for item in future.result():
                items.setdefault(item["id"], item)

    if errors and len(errors) == len(queries):
        raise SearchError(f"All {len(queries)} requests failed: {errors[0]}")
    warnings = (
        [f"{len(errors)} of {len(queries)} requests failed, so results are incomplete."] if errors else []
    )
    return list(items.values()), warnings
