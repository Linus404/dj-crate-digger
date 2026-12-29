"use strict";

const PAGE = 30;
const $ = (selector, root = document) => root.querySelector(selector);

const dark = matchMedia("(prefers-color-scheme: dark)");
const applyTheme = () => { document.documentElement.dataset.bsTheme = dark.matches ? "dark" : "light"; };
dark.addEventListener("change", applyTheme);
applyTheme();

// Build DOM nodes. Text always goes in as text, never as HTML.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(Boolean));
  return node;
}

const icon = (name) => el("i", { className: `bi bi-${name} me-1` });
const badge = (text, style = "text-bg-secondary") => el("span", { className: `badge ${style}`, textContent: text });
const safeUrl = (url) => (url && url.startsWith("https://") ? url : "");

function duration(seconds) {
  if (!seconds) return "";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor(seconds / 60) % 60;
  const s = String(seconds % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

async function getJson(url, signal) {
  const response = await fetch(url, { signal });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (${response.status}).`);
  }
  return data;
}

// Only one player is open at a time.
let closePlayer = () => {};

function playButton(label, open) {
  const button = el("button", { type: "button", className: "btn btn-sm btn-primary" });
  const show = (playing) => button.replaceChildren(icon(playing ? "x-lg" : "play-fill"), playing ? "Close" : label);
  show(false);
  let isOpen = false;
  button.addEventListener("click", () => {
    const wasOpen = isOpen;
    closePlayer();
    if (wasOpen) return;
    const player = open();
    button.closest(".list-group-item").append(player);
    isOpen = true;
    show(true);
    closePlayer = () => { player.remove(); isOpen = false; show(false); };
  });
  return button;
}

function card(item, { meta, badges, button, linkText }) {
  const artwork = safeUrl(item.artwork)
    ? el("img", { src: item.artwork, alt: "", loading: "lazy", className: "artwork rounded flex-shrink-0" })
    : el("div", { className: "artwork rounded flex-shrink-0 bg-body-secondary" });
  return el("li", { className: "list-group-item py-3" },
    el("div", { className: "d-flex gap-3" },
      artwork,
      el("div", { className: "flex-grow-1 min-w-0" },
        el("div", { className: "fw-semibold text-break", textContent: item.title }),
        el("div", { className: "text-body-secondary text-break", textContent: item.artist }),
        el("div", { className: "small text-body-secondary", textContent: meta.filter(Boolean).join(" · ") }),
        el("div", { className: "d-flex flex-wrap gap-1 mt-1" }, ...badges),
        el("div", { className: "d-flex flex-wrap gap-2 mt-2" },
          button,
          el("a", { className: "btn btn-sm btn-outline-secondary", href: safeUrl(item.url), target: "_blank", rel: "noopener noreferrer" },
            icon("box-arrow-up-right"), linkText),
        ),
      ),
    ),
  );
}

function soundcloudPlayer(track) {
  const params = new URLSearchParams({ url: track.url, auto_play: "true", show_teaser: "false", color: "#0d6efd" });
  const frame = el("iframe", { src: `https://w.soundcloud.com/player/?${params}`, title: `Player: ${track.title}`, className: "w-100 border-0", height: "120", allow: "autoplay" });
  const description = track.description.trim() && el("details", { className: "small mt-2" },
    el("summary", { textContent: "Description" }),
    el("div", { className: "description text-body-secondary text-break mt-1", textContent: track.description }));
  return el("div", { className: "mt-3" }, frame, description);
}

function bandcampPlayer(release) {
  const box = el("div", { className: "mt-3" }, el("div", { className: "spinner-border spinner-border-sm", role: "status" }));
  getJson(`/api/bandcamp/release?${new URLSearchParams({ band_id: release.band_id, release_id: release.id })}`)
    .then((data) => {
      if (!box.isConnected) return; // closed while loading
      const audio = el("audio", { controls: true, className: "w-100 mb-2" });
      const playable = data.tracks.filter((t) => safeUrl(t.stream));
      const source = (t) => `/api/bandcamp/stream?${new URLSearchParams({ url: t.stream })}`;
      const rows = playable.map((t) => el("button", { type: "button", className: "list-group-item list-group-item-action d-flex justify-content-between gap-3" },
        el("span", { className: "text-break", textContent: t.title }),
        el("span", { className: "small", textContent: duration(t.duration) })));
      let current = 0;
      const play = (index) => {
        rows[current].classList.remove("active");
        current = index;
        rows[current].classList.add("active");
        audio.src = source(playable[current]);
        audio.play().catch(() => {}); // the browser may require a click on the player
      };
      rows.forEach((row, index) => row.addEventListener("click", () => play(index)));
      audio.addEventListener("ended", () => { if (current + 1 < playable.length) play(current + 1); });

      box.replaceChildren(
        ...(playable.length ? [audio, el("div", { className: "list-group tracklist" }, ...rows)]
          : [el("div", { className: "text-body-secondary small", textContent: "No previews available for this release." })]),
        el("div", { className: "d-flex flex-wrap gap-1 mt-2" }, ...data.tags.map((tag) => badge(tag, "text-bg-light border"))),
      );
      if (playable.length) play(0);
    })
    .catch((error) => { box.replaceChildren(el("div", { className: "alert alert-warning py-2 mb-0", textContent: error.message })); });
  return box;
}

const VIA = { button: "Download button", text: "Free link or text" };
const count = new Intl.NumberFormat("en", { notation: "compact" });

const SOURCES = {
  soundcloud: {
    params: () => ({}),
    matches(track, f) {
      const title = track.title.toLowerCase();
      const isVersion = (v) => new RegExp(v === "tool" ? "\\b(dj)?tools?\\b" : `\\b${v}s?\\b`).test(title);
      return (!f.text || [track.title, track.artist, track.genre, ...track.tags].join(" ").toLowerCase().includes(f.text))
        && (!f.versions.length || f.versions.some(isVersion))
        && (!f.length || (f.length === "long") === (track.duration >= 600))
        && (!f.via || track.free_via.includes(f.via));
    },
    order: (f) => (a, b) => (f.sort === "date" ? b.date.localeCompare(a.date) : b[f.sort] - a[f.sort]),
    render: (track) => card(track, {
      meta: [duration(track.duration), track.date, `${count.format(track.plays)} plays`, `${count.format(track.likes)} likes`],
      badges: [...track.free_via.map((v) => badge(VIA[v], "text-bg-success")), track.genre && badge(track.genre)],
      button: playButton("Play", () => soundcloudPlayer(track)),
      linkText: "Get on SoundCloud",
    }),
  },
  bandcamp: {
    params: () => ({ sort: $("#bc-sort").value }),
    matches: (release, f) =>
      (!f.text || [release.title, release.artist, release.location].join(" ").toLowerCase().includes(f.text))
      && (!f.type || (f.type === "single") === (release.track_count === 1)),
    order: () => () => 0, // keep Bandcamp's own order
    render: (release) => card(release, {
      meta: [`${release.track_count} ${release.track_count === 1 ? "track" : "tracks"}`, duration(release.duration), release.date, release.location],
      badges: [badge(release.free_via === "download" ? "Free download" : "Name your price", "text-bg-success")],
      button: playButton("Listen", () => bandcampPlayer(release)),
      linkText: "Get on Bandcamp",
    }),
  },
};

// Browsers that block cookies also block localStorage; then nothing is remembered.
function remember(value) {
  try {
    if (value !== undefined) localStorage.setItem("exclude", value);
    return localStorage.getItem("exclude") ?? "";
  } catch {
    return "";
  }
}

let query = "";
let exclude = "";

for (const [name, source] of Object.entries(SOURCES)) {
  const pane = $(`#${name}`);
  const status = el("div", { role: "status" });
  const list = el("ul", { className: "list-group" });
  const more = el("button", { type: "button", className: "btn btn-outline-secondary w-100 mt-3 d-none", textContent: "Show more" });
  pane.append(status, list, more);
  const tabCount = $(`#tab-${name} .count`);
  let items = [];
  let pending = [];
  let request;

  const showMore = () => {
    list.append(...pending.splice(0, PAGE).map(source.render));
    more.classList.toggle("d-none", !pending.length);
  };

  const redraw = () => {
    const filters = { versions: [...pane.querySelectorAll("fieldset input:checked")].map((box) => box.value) };
    for (const input of pane.querySelectorAll("[data-filter]")) {
      filters[input.dataset.filter] = input.value.trim().toLowerCase();
    }
    pending = items.filter((item) => source.matches(item, filters)).sort(source.order(filters));
    tabCount.textContent = pending.length;
    closePlayer();
    list.replaceChildren();
    status.replaceChildren();
    if (pending.length < items.length) {
      status.append(el("p", { className: "small text-body-secondary", textContent: `Your filters show ${pending.length} of ${items.length} results.` }));
    }
    if (items.length && !pending.length) {
      status.append(el("p", { className: "text-center text-body-secondary py-4", textContent: "No results match these filters." }));
    }
    showMore();
  };

  source.search = async () => {
    request?.abort();
    request = new AbortController();
    items = [];
    redraw();
    tabCount.replaceChildren(el("span", { className: "spinner-border spinner-border-sm" }));
    status.replaceChildren(el("p", { className: "text-center text-body-secondary py-4", textContent: name === "bandcamp" ? "Digging… many genres can take a minute or two." : "Digging… this can take a little while." }));
    try {
      const data = await getJson(`/api/${name}/search?${new URLSearchParams({ q: query, exclude, ...source.params() })}`, request.signal);
      items = data.items.map((item) => ({ ...item, shuffle: Math.random() }));
      redraw();
      if (!items.length) {
        status.append(el("p", { className: "text-center text-body-secondary py-4", textContent: "Nothing free found. Try another genre or spelling." }));
      }
      status.prepend(...data.warnings.map((text) => el("div", { className: "alert alert-warning py-2", textContent: text })));
    } catch (error) {
      if (error.name === "AbortError") return;
      tabCount.textContent = "!";
      const retry = el("button", { type: "button", className: "btn btn-sm btn-outline-danger ms-2", textContent: "Try again" });
      retry.addEventListener("click", source.search);
      status.replaceChildren(el("div", { className: "alert alert-danger" }, error.message, retry));
    }
  };

  more.addEventListener("click", showMore);
  for (const input of pane.querySelectorAll("[data-filter], fieldset input")) input.addEventListener("input", redraw);
  // Picking "Random order" deals a new order each time.
  $('[data-filter="sort"]', pane)?.addEventListener("change", (event) => {
    if (event.target.value !== "shuffle") return;
    for (const item of items) item.shuffle = Math.random();
    redraw();
  });
}

$("#bc-sort").addEventListener("change", () => SOURCES.bandcamp.search());

function dig() {
  query = $("#q").value.trim();
  if (!query) return;
  exclude = $("#exclude").value.trim();
  remember(exclude);
  history.replaceState(null, "", `?${new URLSearchParams({ q: query, exclude })}`);
  $("#results").classList.remove("d-none");
  for (const source of Object.values(SOURCES)) source.search();
}

$("#search").addEventListener("submit", (event) => { event.preventDefault(); dig(); });

const GENRES = [
  "bounce", "dnb", "drum & bass", "drum n bass", "dubstep", "frenchcore", "gabber", "groove", "hard bounce", "hard groove",
  "hard techno", "hardcore", "industrial", "industrial hardcore", "jungle", "neuro", "neurofunk", "schranz",
  "techno", "trance", "uptempo",
];

for (const genre of GENRES.sort((a, b) => a.localeCompare(b))) {
  const chip = el("button", { type: "button", className: "btn btn-sm btn-outline-secondary rounded-pill", textContent: genre });
  chip.addEventListener("click", () => {
    const terms = $("#q").value.split(",").map((t) => t.trim()).filter(Boolean);
    if (!terms.includes(genre)) terms.push(genre);
    $("#q").value = terms.join(", ");
    $("#q").focus();
  });
  $("#examples").append(chip);
}

const saved = new URLSearchParams(location.search);
$("#q").value = saved.get("q") ?? "";
$("#exclude").value = saved.get("exclude") ?? remember();
dig();
