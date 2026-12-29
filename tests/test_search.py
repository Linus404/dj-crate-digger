import io
import urllib.error

import pytest
from fastapi.testclient import TestClient

from crate_digger import app as app_module
from crate_digger import bandcamp, soundcloud
from crate_digger.common import SearchError, run_queries
from crate_digger.free import detect_free_text
from crate_digger.genres import is_excluded, spellings


@pytest.mark.parametrize(
    "title, description, buy_text",
    [
        ("Song (FREE DL)", "", ""),
        ("Song [Free]", "", ""),
        ("Song - FREE", "", ""),
        ("Song", "Download it for free", ""),
        ("Song", "freedownload in bio", ""),
        ("Song", "", "FREE https://example.com/x"),
        ("Song", "", "https://hypeddit.com/a/b"),
    ],
)
def test_free(title, description, buy_text):
    assert detect_free_text(title, description, buy_text)


@pytest.mark.parametrize(
    "title, description, buy_text",
    [
        ("Free Your Mind", "", ""),
        ("Song", "Feel free to follow me", ""),
        ("Song", "Royalty free samples, gluten-free", ""),
        ("High Octane", "", ""),
        ("Song", "", "Buy https://x.bandcamp.com/track/y"),
    ],
)
def test_not_free(title, description, buy_text):
    assert not detect_free_text(title, description, buy_text)


def test_soundcloud_keeps_only_free_tracks():
    item = {
        "id": 1,
        "permalink_url": "https://soundcloud.com/a/b",
        "title": "Song",
        "tag_list": '"industrial hardcore" gabber',
        "full_duration": 61000,
    }
    assert soundcloud.to_track(item) is None
    track = soundcloud.to_track({**item, "downloadable": True, "has_downloads_left": True})
    assert (track["free_via"], track["duration"]) == (["button"], 61)
    assert track["tags"] == ["industrial hardcore", "gabber"]


@pytest.mark.parametrize("amount, is_free", [(0, True), (50, False)])
def test_bandcamp_price(amount, is_free):
    item = {"itemId": 1, "itemUrl": "https://a.bandcamp.com/album/b?from=x", "price": {"amount": amount}}
    assert (bandcamp.to_release(item) is not None) == is_free


def test_partial_and_total_failure():
    def fetch(query):
        if query == "bad":
            raise OSError("offline")
        return [{"id": "1"}]

    items, warnings = run_queries(fetch, ["good", "good", "bad"])
    assert len(items) == 1 and warnings
    with pytest.raises(SearchError):
        run_queries(fetch, ["bad"])


def test_api_errors(monkeypatch):
    def offline(*args):
        raise SearchError("offline")

    monkeypatch.setattr(app_module.soundcloud, "search", offline)
    client = TestClient(app_module.app)
    assert client.get("/api/soundcloud/search", params={"q": " , "}).status_code == 422
    assert client.get("/api/soundcloud/search", params={"q": "gabber"}).status_code == 502
    assert client.get("/api/bandcamp/release", params={"band_id": "x", "release_id": 1}).status_code == 422
    assert "Content-Security-Policy" in client.get("/").headers


@pytest.mark.parametrize("term", ["dnb", "Drum n Bass", "drum&bass", "drumandbass"])
def test_drum_and_bass_spellings(term):
    assert {"dnb", "drum & bass", "drum n bass", "drumnbass"} <= set(spellings(term))


def test_exclusion():
    assert is_excluded("Hip-hop & Rap", [], "", ["hiphop"])
    assert is_excluded("", ["Hip Hop"], "", ["hip-hop"])
    assert is_excluded("Techno", [], "new one #hiphop", ["hip hop"])
    assert not is_excluded("Drum & Bass", [], "", ["bass"])
    assert not is_excluded("Gabber", ["popcore"], "", ["pop"])


def test_bandcamp_excludes_releases_with_both_tags(monkeypatch):
    def discover(tags, sort):
        ids = ["2"] if len(tags) == 2 else ["1", "2"]
        return [{"id": i, "tag": tags[0]} for i in ids]

    monkeypatch.setattr(bandcamp, "_discover", discover)
    releases, warnings = bandcamp.search("gabber", exclude="hiphop")
    assert [r["id"] for r in releases] == ["1"] and not warnings


def test_bandcamp_retries_when_rate_limited(monkeypatch):
    calls = []

    def urlopen(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise urllib.error.HTTPError(request.full_url, 429, "slow down", {"Retry-After": "0"}, None)
        return io.BytesIO(b'{"ok": true}')

    monkeypatch.setattr(bandcamp.urllib.request, "urlopen", urlopen)
    assert bandcamp._request_json("https://example.invalid/") == {"ok": True}
    assert len(calls) == 2


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1/", "https://bandcamp.com.evil.example/stream_redirect?x", "file:///etc/passwd"]
)
def test_stream_only_follows_bandcamp_links(url):
    with pytest.raises(ValueError):
        bandcamp.resolve_stream(url)


@pytest.mark.parametrize("genres, per_genre", [(2, 10), (9, 3)])
def test_soundcloud_searches_deeper_for_few_genres(monkeypatch, genres, per_genre):
    seen = []
    monkeypatch.setattr(soundcloud, "_fetch", lambda query: seen.append(query) or [])
    soundcloud.search(",".join(f"genre{i}" for i in range(genres)))
    assert len(seen) == genres * per_genre
