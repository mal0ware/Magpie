# Design note

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/arch-dark.svg">
  <img src="../assets/arch-light.svg" width="100%" alt="Code layout: extension, sources, pipeline and web on top, the store and models in the middle with search and manage beside it, and the .magpie folder and setup code at the bottom.">
</picture>
</p>

Magpie started from one habit: saving posts on Instagram and never opening them again. It pulls the saved videos onto your machine, shows them as a camera roll, and gives each one a transcript in the same banner format as [Kiroku](https://github.com/mal0ware/Kiroku), ready to paste into Claude.

## What it has to do

1. Show saved videos as a camera roll: a grid of thumbnails, newest saved first.
2. Give me the last 30: one command or one button that puts the merged transcripts of the N most recently saved videos on the clipboard.
3. Make transcripts the point. Video files are kept because the roll plays them, and nothing else is done with them.

Later additions: freeing video files, removing posts from the roll, and unsaving on Instagram (`src/magpie/manage/`). The store gained a `hidden` flag and the `freed` media status for these. Search (an FTS5 index) and the optional on-screen text and comments came after that.

Out of scope: a named-collections view, posting, any platform other than Instagram, and hosting. It is a local tool on `127.0.0.1`.

## Decisions

- **A standalone Python project** (uv, Python 3.12 or newer, `src/` layout). It is not part of Kiroku. It borrows Kiroku's banner format and the feel of its web UI.
- **Listing goes through the logged-in browser, not cookies.** A small MV3 extension runs Instagram's own `/api/v1/feed/saved/posts/` request from inside an instagram.com tab. That is the method that works with Opera GX, and it looks like normal site traffic. Instaloader and cookie extraction were rejected. Opera GX cookies are awkward to read, and a second client logging in with your session is what triggers checkpoints.
- **Fallbacks that need no browser:** the Instagram data export (`saved_posts.json`) and a plain list of pasted URLs.
- **Downloading** uses the CDN `video_url` from the listing when it is fresh, and falls back to yt-dlp on the post URL.
- **Transcription is local.** ffmpeg pulls the audio, faster-whisper runs on CUDA when there is a card (`small.en` by default, configurable), and falls back to the CPU.
- **Go slow and be incremental.** Listing stops at the first post already in the store. Requests are spaced out. A 429 or a checkpoint means stop and say so, never retry harder.
- **One setup command, one removal command.** Setup calls the pieces that already exist, is safe to rerun, and leaves nothing running that `uninstall` cannot take away. Chromium does not allow installing an extension from a folder, so loading it stays a manual step.

## Layout

```
src/magpie/
  models.py, store.py, cli.py   the shared contract: Item, the database, the entry point
  sources/                      bridge daemon, sync, export import, pasted links, comments
  pipeline/                     fetch, transcribe, merge, visual
  web/                          local server and camera-roll page (plain HTML, CSS, JS, no build step)
  search/                       FTS5 index over captions, transcripts, on-screen text
  manage/                       free, remove, unsave
  setup.py                      setup and uninstall
extension/                      MV3 extension for the browser
tests/                          fixtures are recorded JSON, never the live site
```

Each package registers its own subcommands through `register(sub)` in its `cli.py`, and `magpie/cli.py` wires them together.

## The shared contract

`models.Item` is the record. `store.Store` owns the database. Data lives in `$MAGPIE_HOME` (default `~/.magpie`) as described in [output.md](output.md#where-things-live). Code asks the store for paths (`video_path()`, `thumb_path()`, `transcript_path()`) and does not build them by hand.

`media_status` and `transcript_status` are each `pending`, `done`, `failed` or `none`. `none` means there is nothing to do, for example an image post, or a video with no speech. Order comes from `saved_seq`, where a higher number means saved more recently. `Store.recent(limit)` is the camera-roll order and the definition of "last 30".

One failed item never stops a batch. The error is recorded on the item.

## Tests

The tests run against recorded JSON fixtures and a temporary `MAGPIE_HOME` seeded with fake items. They never touch Instagram or the GPU. `tests/bench_search.py` times search on 10,000 made-up posts.
