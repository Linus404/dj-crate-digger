# DJ Crate Digger

A small local web app that finds **free-to-download** tracks on SoundCloud and
Bandcamp, with previews in the browser. Type genres, press **Dig**, listen, and
follow the link to get the download.

## Run it

Install [uv](https://docs.astral.sh/uv/) and Git, then:

```bash
uvx --from git+https://github.com/Linus404/dj-crate-digger@v1.1.0 dj-crate-digger
```

Or, from a clone of this repository:

```bash
uv run dj-crate-digger
```

Your browser opens at <http://localhost:8000>. Options: `--port 9000`,
`--no-browser`.

## How the search works

Separate several genres with commas. Each one is searched on its own and the
results are merged. Common spellings are searched too (`drum & bass` / `dnb`,
`neurofunk` / `neuro`, `hard techno` / `hardtechno`).

**Exclude** hides genres you don't want. SoundCloud results are checked against
their genre, tags and hashtags; Bandcamp releases against their tags. The list
is remembered between visits if your browser allows site storage.

**SoundCloud** searches each genre as text, as a genre tag, and together with
"free", "free download", "free dl", "remix", "edit", "bootleg", "flip" and "dj
tool", taking up to about 300 tracks each. With more than 8 genre spellings only
"free" is added, to keep the number of requests reasonable. A track is kept if

- it has a download button, or
- its title, description or buy button offers it for free, or
- it links to a download gate (Hypeddit, ToneDen, The Artist Union, Droploud,
  Feedtabs). Gates may ask for a follow or repost.

The text check is a heuristic and can be wrong in both directions.

**Bandcamp** looks up each genre as a tag and scans 500 releases (newest,
best-selling or random). A release is kept if it is a free download or "name your price"
with a minimum of 0.

Bandcamp limits how fast it can be asked, so requests are paced and cached for
ten minutes. Many genres plus exclusions can take a minute or two.

Filters and sorting on the page work on the results already loaded. Only the
Bandcamp "Newest / Best-selling / Random" choice starts a new search.

## Privacy and limits

- The server listens on your computer only.
- Bandcamp previews use a plain audio player, so no Bandcamp cookies are needed.
  The SoundCloud player is loaded from SoundCloud when you press play.
- Both sites are read through **unofficial APIs** that can change or break at any
  time, and whose terms may restrict automated access. Use it gently, and
  support artists when you can.
- The app never downloads or saves audio files.

## Development

```bash
uv sync
uv run pytest
uv run ruff check && uv run ruff format --check
uv run uvicorn crate_digger.app:app --reload
```

```text
crate_digger/
  app.py          web server and API
  soundcloud.py   SoundCloud search
  bandcamp.py     Bandcamp search and tracklists
  free.py         "is this free?" text detection
  genres.py       genre spellings and exclusion
  common.py       concurrent requests, timeouts, de-duplication
  static/         the page (vanilla JS + Bootstrap, no build step)
tests/
```

Issues and pull requests are welcome. Please include a test for changes to the
free-download detection.

## License

[MIT](LICENSE). Bundled [Bootstrap](https://getbootstrap.com) and Bootstrap
Icons are MIT licensed; see `crate_digger/static/vendor/`.
