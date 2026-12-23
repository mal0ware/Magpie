<!-- The images in assets/ come in light and dark pairs. They are drawn from a made-up demo library: no real post, face or handle appears in them. -->
<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/cover-dark.svg">
  <img src="assets/cover-light.svg" width="100%" alt="Magpie. Your Instagram saved videos as a camera roll, with transcripts you can paste into an LLM. A magpie holding a shiny diamond beside a scatter of made-up camera-roll tiles.">
</picture>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-7800F0"></a>
  <a href="pyproject.toml"><img alt="Python 3.12 or newer" src="https://img.shields.io/badge/python-3.12%2B-7800F0?logo=python&amp;logoColor=white"></a>
  <a href="https://github.com/mal0ware/Magpie/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/mal0ware/Magpie/actions/workflows/tests.yml/badge.svg"></a>
  <a href="docs/privacy.md"><img alt="Listens on 127.0.0.1 only" src="https://img.shields.io/badge/listens%20on-127.0.0.1%20only-7800F0"></a>
  <a href="#platforms"><img alt="Verified on Windows 11" src="https://img.shields.io/badge/verified%20on-Windows%2011-7800F0"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> &nbsp;&middot;&nbsp;
  <a href="#how-it-works">How it works</a> &nbsp;&middot;&nbsp;
  <a href="#commands">Commands</a> &nbsp;&middot;&nbsp;
  <a href="#privacy">Privacy</a> &nbsp;&middot;&nbsp;
  <a href="#platforms">Platforms</a> &nbsp;&middot;&nbsp;
  <a href="docs/README.md">Docs</a>
</p>

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg">
  <img src="assets/hero-light.svg" width="100%" alt="The Magpie camera roll at 127.0.0.1:8766, drawn from a made-up demo library. A grid of abstract coloured tiles with durations and transcript dots, three selected, and a viewer showing the invented creator @demo_creator with a made-up caption and transcript. No real post is shown.">
</picture>
<br><sub>The library in this picture is made up. Every tile, handle and caption is invented.</sub>
</p>

I save a lot of posts on Instagram and never go back to them. Magpies hoard shiny things and ignore them, and so do I.

Magpie pulls your saved posts onto your own machine and shows them as a grid, like the photo app on a phone. It transcribes the videos, so you can copy the last 30 as one block of text and hand it to Claude.

- Search captions, transcripts and on-screen text.
- Transcription runs on your machine with [faster-whisper](https://github.com/SYSTRAN/faster-whisper). It uses an NVIDIA card if there is one, and the CPU if not.
- Magpie never sees your password. A small extension reads your Saved tab through the browser you are already logged in to.
- One command sets it up. One command removes it.

## Quick start

You need [uv](https://docs.astral.sh/uv/), [ffmpeg](https://ffmpeg.org/), git and a Chromium browser that is logged in to Instagram.

```bash
git clone https://github.com/mal0ware/Magpie.git
cd Magpie
uv sync
uv run magpie setup
```

Setup checks for ffmpeg, then waits for you to load the `extension` folder in your browser. Browsers do not let a program do that step for you. When the extension connects, setup lists your saves, fetches a thumbnail for each one, and opens the camera roll at <http://127.0.0.1:8766>.

Setup downloads no videos unless you ask. Add `--pull 30` to download and transcribe your newest 30 straight away. It is safe to run twice: it picks up where it stopped. The full walkthrough is in [docs/install.md](docs/install.md).

## How it works

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/flow-dark.svg">
  <img src="assets/flow-light.svg" width="100%" alt="How Magpie works, in six steps: save a post on your phone, it lands in your Saved tab, a browser extension reads it as you, the local library keeps thumbnails, videos and transcripts, the camera roll lets you browse and search, you paste merged transcripts into an LLM. Steps three to five stay on your machine.">
</picture>
</p>

A browser extension called Magpie Bridge sits in the browser where you are already logged in. When Magpie asks, it requests your Saved posts the way the Instagram site does and hands the answer to a small bridge on `127.0.0.1`. Magpie stores the listing in a local SQLite database, downloads thumbnails, and downloads and transcribes videos when you ask for them.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/loop-dark.svg">
  <img src="assets/loop-light.svg" width="100%" alt="A typical session: save on your phone, sync, open what you care about, copy the merged transcripts, paste into Claude. Then the next save starts the loop again.">
</picture>
</p>

Only the posts you open or pull take up disk space. A typical session is: open the bookmark, press **Sync**, open the posts you care about, select them, press **Copy merged transcripts**, paste into Claude.

## What you get

- A local page with everything you saved as thumbnails, newest saved first. Click one to play it and read its caption and transcript.
- Search over captions, transcripts, on-screen text and creator handles, from the command line and at `GET /api/search`.
- One button that copies the merged transcripts of your last 30 saves, or of any tiles you pick.
- Optional extras for each post: on-screen text and a description of what is shown (from a local vision model through [Ollama](https://ollama.com)) and the creator's comments.
- Tidying tools: free a video but keep its transcript, remove a post from the roll, or unsave it on Instagram.
- An address you can bookmark. Magpie can start hidden at login.

## Commands

Everything the page does is also a command. Run them from inside the `Magpie` folder.

```bash
uv run magpie                   # open the camera roll
uv run magpie sync              # list new saves
uv run magpie pull              # download and transcribe the last 30
uv run magpie copy --last 30    # merged transcripts to the clipboard
uv run magpie search "dutch oven" --author demo_creator
```

| Command | What it does |
| --- | --- |
| `setup` | Sets everything up and opens the camera roll. `--pull N` also downloads your newest N. `--no-login` skips start at login. |
| `uninstall` | Removes everything Magpie put on this machine. |
| `web` | Opens the camera roll. `web install` and `web uninstall` add or remove start at login. |
| `sync` | Lists new saves. `--limit N` looks at the newest N. `--all` walks the whole history. |
| `pull` | Downloads and transcribes the newest 30. `--last N`, `--all`, `--retry`, or name posts. |
| `search` | Searches captions, transcripts and on-screen text. |
| `copy` | Merged text of the last 30 to the clipboard (Windows). `--stdout` prints it. |
| `look`, `comments` | On-screen text with a local vision model, and comments. |
| `free`, `remove`, `unsave` | Tidy up. `unsave` is the only command that changes your Instagram account. |
| `import`, `add` | Add saves from an Instagram data export, or by pasting links. |
| `fetch`, `transcribe`, `bridge` | The halves of `pull`, and the bridge status. |

Add `--help` to any command. Every option is listed in [docs/commands.md](docs/commands.md).

## What you paste

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/output-dark.svg">
  <img src="assets/output-light.svg" width="100%" alt="One merged block with made-up content: header with creator, link and caption, then optional on-screen text, what is shown, comments, and the timestamped transcript.">
</picture>
</p>

Items are separated by a blank line. A video with no speech gets `(no speech)`. Details are in [docs/output.md](docs/output.md).

## Privacy

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/privacy-dark.svg">
  <img src="assets/privacy-light.svg" width="100%" alt="What stays on your machine: the browser extension, the bridge on 127.0.0.1:19877, the camera roll on 127.0.0.1:8766, the library in ~/.magpie, the speech model and an optional local vision model. Outside: Instagram, and Hugging Face once for the speech model. There is no Magpie server.">
</picture>
</p>

Everything Magpie keeps lives in `~/.magpie` (set `MAGPIE_HOME` to move it). From the code:

- The camera roll binds to `127.0.0.1` and accepts only the host names `127.0.0.1` and `localhost`. Nothing else on your network can reach it.
- Every POST must carry a JSON content type, so another website cannot trigger one with a form.
- The bridge also binds to `127.0.0.1`. It checks the `Origin` of each WebSocket connection: a browser extension is allowed, the command line sends none, and a web page is refused.
- Transcription, and the optional vision model, run on your machine. Magpie has no server and no account.
- Magpie talks to Instagram's private web API through your own browser, and downloads thumbnails and videos from the links Instagram returns. The speech model comes from Hugging Face once, then sits in the shared cache.
- The one thing that changes your Instagram account is **Unsave**, and only for posts you select.

That API is not an official one. Use Magpie on your own account and at your own risk. The long version is in [docs/privacy.md](docs/privacy.md).

## Platforms

| System | Status |
| --- | --- |
| Windows 11 | Built and run here, with Opera GX. This is the one I have verified. |
| macOS | The code exists (a LaunchAgent for start at login, a Homebrew hint for ffmpeg) and the tests stub it out. I have no record of a run on a Mac, so treat it as unverified. |
| Linux | Not run. It has no start at login. |

Any Chromium browser can load the extension: Opera GX, Chrome, Edge, Brave or Vivaldi. `magpie copy` as a command works on Windows only. On other systems use the page's Copy button, or `copy --stdout` piped to your clipboard tool.

## When something goes wrong

| You see | Do this |
| --- | --- |
| `extension is not connected` | Check the browser is open and the extension is loaded. Wait 30 seconds and try again. |
| `Instagram wants a login` | Log in to instagram.com in that browser, then sync again. |
| `rate limiting (HTTP 429)` | Leave it for a few hours. Do not keep trying. |
| A tile has no thumbnail | Thumbnail links expire. `uv run magpie sync --all` gets fresh ones. |
| `ffmpeg` not found | Install it and open a new terminal. |
| Port 8766 is taken | `uv run magpie web --port 8777` and bookmark that address. |

More in [docs/troubleshooting.md](docs/troubleshooting.md).

## Docs

| Page | What is in it |
| --- | --- |
| [docs/install.md](docs/install.md) | Prerequisites, the extension, setup by hand, bookmarking, uninstall |
| [docs/using.md](docs/using.md) | The camera roll, selecting, tidying up |
| [docs/commands.md](docs/commands.md) | Every command and option |
| [docs/search.md](docs/search.md) | Query syntax and timings |
| [docs/output.md](docs/output.md) | The merged text format and the extras |
| [docs/privacy.md](docs/privacy.md) | What runs, what is stored, what leaves the machine |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Messages and fixes |
| [docs/design.md](docs/design.md) | Design decisions and code layout |
| [extension/README.md](extension/README.md) | What the browser extension can and cannot do |

## Development

```bash
uv sync
uv run pytest
```

The tests never touch Instagram or the GPU. `python tests/bench_search.py` times search on 10,000 made-up posts.

## License

[MIT](LICENSE)
