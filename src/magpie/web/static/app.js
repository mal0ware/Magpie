"use strict";
const $ = (id) => document.getElementById(id);
const PAGE = 60;
const LAST = 30;

const state = {
  items: [],          // camera-roll order, newest saved first
  total: 0,
  loading: false,
  selected: new Set(), // shortcodes
  anchor: null,        // index of the last tile picked, for shift-click ranges
  open: -1,            // index shown in the viewer
  actions: { sync: false, pull: false },
  jobSeen: null,
  filter: "all",       // transcript status to show, or "all"
  q: "",               // search over author and caption
};

const SVG = {
  video: '<svg class="i" viewBox="0 0 24 24"><rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3"/></svg>',
  image: '<svg class="i" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/></svg>',
};
const icon = (name) => Object.assign(document.createElement("span"), { innerHTML: SVG[name] }).firstChild;

// -- helpers -------------------------------------------------------------------

function h(tag, props, ...kids) {
  const el = Object.assign(document.createElement(tag), props || {});
  el.append(...kids.filter((k) => k != null));
  return el;
}

async function api(path, body) {
  const r = await fetch(path, body === undefined ? undefined : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error || r.statusText), { data });
  return data;
}

let toastTimer;
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2600);
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* fall through */ }
  const ta = h("textarea", { value: text });
  ta.style.cssText = "position:fixed;opacity:0";
  document.body.append(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch { /* denied */ }
  ta.remove();
  return ok;
}

const clock = (s) => s == null ? "" : `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const BADGE = {
  done: ["", "Transcript ready"],
  pending: ["", "Not transcribed yet"],
  failed: ["failed", "Transcription failed"],
  none: ["", "No speech"],
};

// -- grid ----------------------------------------------------------------------

function tile(item, i) {
  const [label, title] = BADGE[item.transcript_status] || BADGE.pending;
  const placeholder = () => h("div", { className: "ph" },
    icon(item.kind === "image" || item.kind === "carousel" ? "image" : "video"),
    h("span", {}, item.author ? "@" + item.author : item.shortcode));
  let picture = placeholder();
  if (item.has_thumb) {
    picture = h("img", { loading: "lazy", alt: "", draggable: false,
                         src: `/media/${item.shortcode}/thumb.jpg` });
    picture.onerror = () => picture.replaceWith(placeholder());
  }
  const el = h("div", { className: "tile", tabIndex: 0 },
    picture,
    h("button", { className: "pick", title: "Select" }),
    h("span", { className: `badge ${item.transcript_status}`, title }, h("i"), label || null),
    h("span", { className: "dur" }, clock(item.duration)),
    item.author ? h("span", { className: "by" }, "@" + item.author) : null);
  el.dataset.i = i;
  el.hidden = !matches(item);
  el.setAttribute("aria-label", `${item.author ? "@" + item.author : item.shortcode}. ${title}`);
  el.classList.toggle("sel", state.selected.has(item.shortcode));
  return el;
}

// -- filters and search ----------------------------------------------------------
// They work on the loaded roll; while one is on, the rest of the roll loads too.

const filtering = () => state.filter !== "all" || state.q !== "";
function matches(it) {
  if (state.filter !== "all" && (it.transcript_status || "pending") !== state.filter) return false;
  if (!state.q) return true;
  return `${it.author || ""} ${it.caption || ""}`.toLowerCase().includes(state.q);
}
function applyFilter() {
  for (const el of $("grid").children) el.hidden = !matches(state.items[el.dataset.i]);
  for (const c of $("filters").children) {
    c.classList.toggle("on", c.dataset.filter === state.filter);
    c.setAttribute("aria-pressed", String(c.dataset.filter === state.filter));
  }
  paint();
  if (filtering() && state.items.length < state.total) loadMore();
}
$("filters").addEventListener("click", (e) => {
  const c = e.target.closest(".chip");
  if (!c) return;
  state.filter = c.dataset.filter === state.filter ? "all" : c.dataset.filter;
  applyFilter();
});
let searchTimer;
$("search").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { state.q = e.target.value.trim().toLowerCase(); applyFilter(); }, 120);
});
$("search").addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.target.value = ""; state.q = ""; applyFilter(); e.target.blur(); e.stopPropagation(); }
});
const visible = (i) => i >= 0 && i < state.items.length && matches(state.items[i]);
function step(i, dir) {
  for (let k = i + dir; k >= 0 && k < state.items.length; k += dir) if (visible(k)) return k;
  return -1;
}

async function loadMore() {
  if (state.loading || (state.items.length >= state.total && state.total !== -1)) return;
  state.loading = true;
  try {
    const page = await api(`/api/items?limit=${PAGE}&offset=${state.items.length}`);
    state.total = page.total;
    state.toPull = page.to_pull || 0;
    const start = state.items.length;
    state.items.push(...page.items);
    $("grid").append(...page.items.map((it, n) => tile(it, start + n)));
    if (!page.items.length) state.total = state.items.length;
  } catch (e) {
    toast(`Could not load the library: ${e.message}`);
    state.total = state.items.length;
  } finally {
    state.loading = false;
  }
  paint();
  // Keep going until the sentinel is pushed off screen (or to the end while filtering).
  if (state.items.length < state.total &&
      (filtering() || $("more").getBoundingClientRect().top < innerHeight + 600)) loadMore();
}

async function reload() {
  state.items = [];
  state.total = -1;
  state.anchor = null;
  $("grid").replaceChildren();
  await loadMore();
}

function paint() {
  const n = state.selected.size;
  const shown = state.items.filter(matches).length;
  $("count").textContent = state.total <= 0 ? ""
    : filtering() ? `${shown} of ${plural(state.total, "saved post")}` : plural(state.total, "saved post");
  $("nomatch").hidden = !(filtering() && state.items.length && !shown && state.items.length >= state.total);
  $("selbar").hidden = n === 0;
  $("selcount").textContent = `${n} selected`;
  $("empty").hidden = state.total !== 0;
  $("last30").disabled = state.total <= 0;
  $("last30").textContent = `Last ${LAST}`;
  $("clear").hidden = n === 0;
  for (const id of ["free", "remove", "unsave"]) $(id).hidden = n === 0;
  $("freeOld").hidden = n > 0 || state.total <= 0;
  $("copy").disabled = n === 0;
  $("copy").textContent = n ? `Copy merged transcripts (${n})` : "Copy merged transcripts";
  $("grid").classList.toggle("picking", n > 0);
  for (const el of $("grid").children) {
    el.classList.toggle("sel", state.selected.has(state.items[el.dataset.i].shortcode));
  }
  if (state.open >= 0) paintViewerSelect();
}

function toggle(i, range) {
  const code = state.items[i].shortcode;
  if (range && state.anchor != null) {
    const [a, b] = [Math.min(state.anchor, i), Math.max(state.anchor, i)];
    for (let k = a; k <= b; k++) if (visible(k)) state.selected.add(state.items[k].shortcode);
  } else if (state.selected.has(code)) {
    state.selected.delete(code);
  } else {
    state.selected.add(code);
  }
  state.anchor = i;
  paint();
}

$("grid").addEventListener("click", (e) => {
  if (swallowClick) return;
  const el = e.target.closest(".tile");
  if (!el) return;
  const i = +el.dataset.i;
  if (e.target.closest(".pick") || e.shiftKey || e.ctrlKey || e.metaKey) toggle(i, e.shiftKey);
  else openViewer(i);
});
$("grid").addEventListener("keydown", (e) => {
  const el = e.target.closest(".tile");
  if (!el || e.target !== el) return;
  if (e.key === "Enter") openViewer(+el.dataset.i);
  if (e.key === " ") { e.preventDefault(); toggle(+el.dataset.i, e.shiftKey); }
});

// -- drag to select ------------------------------------------------------------
// Press on a tile and drag: every tile between where you started and where the
// pointer is gets selected, in roll order, and the page scrolls when the
// pointer nears the top or bottom. Starting on a selected tile unselects instead.

const drag = { armed: false, on: false, start: -1, last: -1, x: 0, y: 0, x0: 0, y0: 0,
               base: null, add: true, raf: 0 };
let swallowClick = false;

function tileAt(x, y) {
  const hit = document.elementFromPoint(x, y);
  const el = hit && hit.closest ? hit.closest(".tile") : null;
  return el && $("grid").contains(el) ? +el.dataset.i : -1;
}

function dragTo(i) {
  if (i < 0 || i === drag.last || i >= state.items.length) return;
  drag.last = i;
  const next = new Set(drag.base);
  for (let k = Math.min(drag.start, i); k <= Math.max(drag.start, i); k++) {
    if (!visible(k)) continue; // never pick posts hidden by a filter or search
    const code = state.items[k].shortcode;
    if (drag.add) next.add(code); else next.delete(code);
  }
  state.selected = next;
  state.anchor = i;
  paint();
}

function dragStep() {
  if (!drag.on) return;
  const edge = 90;
  const dy = drag.y < edge ? -(edge - drag.y) / 3
    : drag.y > innerHeight - edge ? (drag.y - (innerHeight - edge)) / 3 : 0;
  if (dy) {
    scrollBy(0, dy);
    dragTo(tileAt(drag.x, drag.y));
  }
  drag.raf = requestAnimationFrame(dragStep);
}

function endDrag(cancel) {
  if (!drag.armed) return;
  const was = drag.on;
  drag.armed = drag.on = false;
  cancelAnimationFrame(drag.raf);
  document.body.classList.remove("dragging");
  if (!was) return;
  if (cancel) { state.selected = drag.base; paint(); }
  else toast(`${plural(state.selected.size, "post")} selected`);
  swallowClick = true;                 // the click that ends a drag must not open the viewer
  setTimeout(() => { swallowClick = false; }, 0);
}

$("grid").addEventListener("pointerdown", (e) => {
  if (e.button !== 0 || e.pointerType !== "mouse" || state.open >= 0) return;
  const el = e.target.closest(".tile");
  if (!el) return;
  Object.assign(drag, { armed: true, on: false, start: +el.dataset.i, last: -1,
                        x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY });
});
addEventListener("pointermove", (e) => {
  if (!drag.armed) return;
  drag.x = e.clientX;
  drag.y = e.clientY;
  if (!drag.on) {
    if (Math.hypot(e.clientX - drag.x0, e.clientY - drag.y0) < 8) return;
    drag.on = true;
    drag.base = new Set(state.selected);
    drag.add = !state.selected.has(state.items[drag.start].shortcode);
    document.body.classList.add("dragging");
    dragTo(drag.start);
    drag.raf = requestAnimationFrame(dragStep);
  }
  dragTo(tileAt(e.clientX, e.clientY));
});
addEventListener("pointerup", () => endDrag(false));
addEventListener("pointercancel", () => endDrag(true));
addEventListener("blur", () => endDrag(false));

$("last30").onclick = () => {
  // The newest posts that are showing: with a filter on, hidden posts are never picked.
  state.selected = new Set(state.items.filter(matches).slice(0, LAST).map((it) => it.shortcode));
  state.anchor = null;
  paint();
  toast(`Selected the ${plural(state.selected.size, filtering() ? "newest matching post" : "newest post")}`);
};
$("clear").onclick = () => { state.selected.clear(); state.anchor = null; paint(); };

async function copyMerged(codes, what) {
  try {
    const m = await api("/api/merged", codes);
    if (!m.count) return toast("Nothing to copy");
    const ok = await copyText(m.text);
    const gap = m.without_transcript ? ` (${m.without_transcript} without a transcript yet)` : "";
    toast(ok ? `Copied ${what || plural(m.count, "transcript")}${gap}` : "The browser blocked the clipboard");
  } catch (e) {
    toast(`Copy failed: ${e.message}`);
  }
}
$("copy").onclick = () => copyMerged([...state.selected]);

new IntersectionObserver((es) => es.some((x) => x.isIntersecting) && loadMore(),
  { rootMargin: "800px" }).observe($("more"));

// -- viewer --------------------------------------------------------------------

function paintViewerSelect() {
  const on = state.selected.has(state.items[state.open].shortcode);
  $("vSelect").textContent = on ? "Selected" : "Select";
  $("vSelect").classList.toggle("primary", on);
}

// -- one post at a time: download on open ----------------------------------------
//
// Nothing is downloaded until a post is opened. Opening one that is not on
// this computer fetches and transcribes just that post, after a short pause so
// that flicking through with the arrow keys does not download every post passed.

const DWELL_MS = 1200;
let dwellTimer;
let fetching = null; // shortcode of the post being downloaded for the viewer

function paintStage(i, note) {
  const it = state.items[i];
  const src = `/media/${it.shortcode}`;
  if (it.has_video) {
    $("vStage").replaceChildren(h("video", { src: `${src}/video.mp4`, controls: true, autoplay: true,
      playsInline: true, poster: it.has_thumb ? `${src}/thumb.jpg` : "" }));
    return;
  }
  const busy = fetching === it.shortcode;
  const why = note ? note
    : busy ? "Downloading…"
    : it.media_status === "failed" ? "Download failed" + (it.error ? `: ${it.error}` : "")
    : it.media_status === "none" ? "No video for this post"
    : it.media_status === "freed" ? "Video freed to save space."
    : "Not on this computer yet.";
  const box = h("div", { className: "note" }, why);
  if (!busy && it.media_status !== "none") {
    const b = h("button", {}, it.media_status === "pending" ? "Download" : "Download again");
    b.onclick = () => fetchOne(it.shortcode);
    box.append(" ", b);
  }
  $("vStage").replaceChildren(
    it.has_thumb ? h("img", { src: `${src}/thumb.jpg`, alt: "" }) : h("div", { className: "blank" }, icon("video")),
    box);
}

async function loadTranscript(i) {
  const it = state.items[i];
  const status = { pending: "not transcribed yet", failed: "failed", none: "no speech" }[it.transcript_status];
  try {
    const full = await api(`/api/items/${it.shortcode}`);
    if (state.open !== i) return;
    $("vTranscript").textContent = full.transcript || "";
    const said = (full.comments || []).map((c) =>
      `@${c.user} (${c.by_author ? "creator" : plural(c.likes, "like")}): ${c.text}`).join("\n\n");
    for (const [id, text] of [["vSeen", full.visual || ""], ["vComments", said]]) {
      $(id).textContent = text;
      $(id).hidden = $(id + "H").hidden = !text;
    }
    $("vStatus").textContent = full.transcript ? ""
      : fetching === it.shortcode && it.has_video ? "transcribing…" : status || "empty";
    if (it.transcript_status === "failed" && full.error) $("vStatus").textContent = `failed: ${full.error}`;
  } catch (e) {
    if (state.open === i) $("vStatus").textContent = `could not load (${e.message})`;
  }
}

// Take a fresh copy of one post from the server into the roll and the viewer.
async function refreshOne(shortcode) {
  const i = state.items.findIndex((it) => it.shortcode === shortcode);
  if (i < 0) return null;
  const had = state.items[i].has_video;
  const full = await api(`/api/items/${shortcode}`);
  delete full.transcript;
  Object.assign(state.items[i], full);
  $("grid").children[i]?.replaceWith(tile(state.items[i], i));
  paint(); // its status may have moved it in or out of the filter
  if (state.open === i) {
    if (!had || !state.items[i].has_video) paintStage(i); // never restart a video that is playing
    await loadTranscript(i);
  }
  return state.items[i];
}

async function fetchOne(shortcode) {
  const i = state.items.findIndex((it) => it.shortcode === shortcode);
  if (i < 0 || fetching) return;
  try {
    await api("/api/actions/pull", { shortcodes: [shortcode] });
  } catch (e) {
    // Something else is running (a Sync, a Pull, another download).
    if (state.open === i) paintStage(i, `Busy: ${e.message}. Try again in a moment.`);
    return;
  }
  fetching = shortcode;
  if (state.open === i) paintStage(i);
  try {
    for (;;) {
      await new Promise((r) => setTimeout(r, 1000));
      const { job } = await api("/api/actions");
      paintActions(job);
      const running = job && job.state === "running";
      if (!running) fetching = null;
      const it = await refreshOne(shortcode);
      if (!running) {
        if (job && job.state === "done") { state.jobSeen = job.started; paintActions(job); }
        else if (it && state.open === state.items.indexOf(it)) paintStage(state.open);
        break;
      }
    }
  } catch (e) {
    toast(`Lost track of the download: ${e.message}`);
  } finally {
    fetching = null;
    pollActions(false);
  }
}

async function openViewer(i) {
  if (i < 0 || i >= state.items.length) return;
  clearTimeout(dwellTimer);
  state.open = i;
  const it = state.items[i];
  paintStage(i);
  if (!it.has_video && it.media_status === "pending" && !fetching) {
    dwellTimer = setTimeout(() => { if (state.open === i) fetchOne(it.shortcode); }, DWELL_MS);
  }
  $("vAuthor").textContent = it.author ? "@" + it.author : it.shortcode;
  $("vAuthor").href = it.url;
  $("vAuthor").title = "Open on Instagram";
  const posted = it.taken_at ? new Date(it.taken_at * 1000).toLocaleDateString(undefined,
    { day: "numeric", month: "short", year: "numeric" }) : null;
  const place = filtering()
    ? `${state.items.filter(matches).indexOf(it) + 1} of ${state.items.filter(matches).length} matching`
    : `${i + 1} of ${state.total}`;
  $("vMeta").textContent = [posted && `Posted ${posted}`, clock(it.duration), place]
    .filter(Boolean).join(" · ");
  $("vCaption").textContent = it.caption || "";
  $("vCaption").classList.toggle("dim", !it.caption);
  if (!it.caption) $("vCaption").textContent = "No caption";
  $("vStatus").textContent = "";
  $("vTranscript").textContent = "";
  for (const id of ["vSeen", "vSeenH", "vComments", "vCommentsH"]) $(id).hidden = true;
  $("vPrev").hidden = step(i, -1) < 0;
  $("vNext").hidden = step(i, 1) < 0 && state.items.length >= state.total;
  $("viewer").hidden = false;
  document.body.style.overflow = "hidden";
  paintViewerSelect();
  if (i >= state.items.length - 2) loadMore();
  await loadTranscript(i);
}

function closeViewer() {
  if (state.open < 0) return;
  clearTimeout(dwellTimer);
  const i = state.open;
  state.open = -1;
  $("vStage").replaceChildren(); // stops playback
  $("viewer").hidden = true;
  document.body.style.overflow = "";
  $("grid").children[i]?.focus({ preventScroll: false });
}

$("vClose").onclick = closeViewer;
$("vPrev").onclick = () => openViewer(step(state.open, -1));
$("vNext").onclick = () => openViewer(step(state.open, 1));
$("vSelect").onclick = () => toggle(state.open, false);
$("vCopy").onclick = () => copyMerged([state.items[state.open].shortcode], "this transcript");
document.addEventListener("keydown", (e) => {
  if (state.open < 0) {
    if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey &&
        !e.target.closest?.("input, textarea, select, [contenteditable]")) {
      e.preventDefault(); $("search").focus(); return;
    }
    if (e.key === "Escape" && drag.on) return endDrag(true);
    if (e.key === "Escape" && state.selected.size) $("clear").click();
    return;
  }
  if (e.key === "Escape") closeViewer();
  else if (e.target.tagName === "VIDEO") return; // leave arrow keys to the player
  else if (e.key === "ArrowLeft") openViewer(step(state.open, -1));
  else if (e.key === "ArrowRight") openViewer(step(state.open, 1));
});

// -- Sync / Pull ---------------------------------------------------------------

const NAMES = { sync: "Sync", pull: "Pull" };
const JOBS = { ...NAMES, free: "Free video", remove: "Remove", unsave: "Unsave" };
const NOT_YET = {
  sync: "Sync isn't available yet: the sources track hasn't been merged in.",
  pull: "Pull isn't available yet: the pipeline track hasn't been merged in.",
};

function paintActions(job) {
  const running = job && job.state === "running";
  for (const name of Object.keys(NAMES)) {
    const b = $(name);
    const ok = state.actions[name];
    b.classList.toggle("na", !ok);
    b.setAttribute("aria-disabled", String(!ok));
    b.title = !ok ? NOT_YET[name]
      : name === "sync" ? "List new Instagram saved posts and fetch their thumbnails"
      : "Download and transcribe every post that is not on this computer yet";
    b.disabled = !!running;
    b.classList.toggle("busy", !!running && job.name === name);
    b.textContent = running && job.name === name ? `${NAMES[name]}…` : NAMES[name];
  }
  const bar = $("job");
  bar.hidden = !job || (job.state === "done" && state.jobSeen === job.started);
  if (job) {
    const last = job.lines[job.lines.length - 1];
    bar.className = `job ${job.state}`;
    $("jobText").textContent = `${JOBS[job.name]}: ` + (running ? last || "starting…"
      : job.state === "done" ? last || "finished" : `failed. ${last || `exit code ${job.returncode}`}`);
    $("jobText").title = job.lines.join("\n");
  }
}

let pollTimer;
async function pollActions(wasRunning) {
  clearTimeout(pollTimer);
  let data;
  try { data = await api("/api/actions"); } catch { pollTimer = setTimeout(() => pollActions(wasRunning), 3000); return; }
  state.actions = data.available;
  const job = data.job;
  paintActions(job);
  if (job && job.state === "running") {
    pollTimer = setTimeout(() => pollActions(true), 1000);
  } else if (wasRunning && job) {
    toast(job.state === "done" ? `${JOBS[job.name]} finished` : `${JOBS[job.name]} failed`);
    await reload();
    if (job.state === "done") setTimeout(() => { state.jobSeen = job.started; paintActions(job); }, 6000);
  }
}

for (const name of Object.keys(NAMES)) {
  $(name).onclick = async () => {
    if (!state.actions[name]) return toast(NOT_YET[name]);
    if (name === "pull" && state.toPull > 0 && !confirm(
      `Download and transcribe ${plural(state.toPull, "post")}?

That is roughly ${Math.round(state.toPull * 7).toLocaleString()} MB of video. To get just one, click it in the roll instead.`)) return;
    try {
      await api(`/api/actions/${name}`, {});
      pollActions(true);
    } catch (e) {
      toast(e.message);
      pollActions(false);
    }
  };
}

// -- Free video / Remove / Unsave ----------------------------------------------

async function runJob(name, opts) {
  try {
    await api(`/api/actions/${name}`, opts);
    state.selected.clear();
    state.anchor = null;
    closeViewer();
    paint();
    pollActions(true);
  } catch (e) {
    toast(e.message);
    pollActions(false);
  }
}

const ASK = {
  free: (n) => `Delete the video files of ${plural(n, "post")}?

Thumbnails, captions and transcripts stay, and the posts stay in the roll. You will not be able to play them here any more.`,
  remove: (n) => `Remove ${plural(n, "post")} from Magpie?

Their videos and transcripts are deleted from this computer. They stay saved on Instagram, and Sync will not bring them back.`,
  unsave: (n) => `Unsave ${plural(n, "post")} on Instagram?

This changes your Instagram account: they leave your Saved tab, and they are removed from Magpie too. Magpie sends one request per post, a few seconds apart.`,
};
for (const name of Object.keys(ASK)) {
  $(name).onclick = () => {
    const codes = [...state.selected];
    if (codes.length && confirm(ASK[name](codes.length))) runJob(name, { shortcodes: codes });
  };
}
$("freeOld").onclick = () => {
  const answer = prompt(`Keep the videos of how many of your newest saves?

Older posts keep their thumbnail, caption and transcript, but their video files are deleted.`, "100");
  if (answer == null) return;
  const keep = Number(answer);
  if (!Number.isInteger(keep) || keep < 0) return toast("Type a whole number");
  runJob("free", { keep });
};

pollActions(false);
reload();
