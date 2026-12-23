# Install

## Before you start

You need three things installed.

| Tool | Why | Windows | macOS | Linux |
| --- | --- | --- | --- | --- |
| [uv](https://docs.astral.sh/uv/) | installs Magpie's packages | `winget install astral-sh.uv` | `brew install uv` | see the uv site |
| [ffmpeg](https://ffmpeg.org/) | pulls the audio out of each video | `winget install Gyan.FFmpeg` | `brew install ffmpeg` | `sudo apt install ffmpeg` |
| git | downloads this repo | `winget install Git.Git` | comes with Xcode tools | `sudo apt install git` |

You also need a Chromium browser where you are logged in to Instagram: Opera GX, Chrome, Edge, Brave or Vivaldi.

An NVIDIA graphics card makes transcription fast. Without one, Magpie uses the CPU. That works, it is just slower. On my RTX 3080 a one-minute reel took about two seconds. That is my own measurement and I have not rerun it for these docs.

Magpie was built on Windows 11 with Opera GX. See [Platforms](../README.md#platforms) for what has and has not been run.

## Install

```bash
git clone https://github.com/mal0ware/Magpie.git
cd Magpie
uv sync
uv run magpie setup
```

Magpie needs Python 3.12 or newer. `uv sync` uses a suitable Python if it finds one and downloads one if it does not. It also installs Magpie's packages. The first time takes a few minutes.

`uv run magpie setup` does the rest and finishes by opening your camera roll:

1. Checks that ffmpeg is installed.
2. Starts the local bridge. If the browser extension is not loaded yet, it shows you the steps below and waits until the extension connects.
3. Lists everything you have ever saved and downloads a thumbnail for each. A few hundred saves took about a minute for me, at about 100 kB per thumbnail.
4. Downloads no videos. You get those one at a time by clicking a post, or all at once with **Pull**. `--pull N` downloads and transcribes your newest N during setup.
5. Makes the camera roll start at login (Windows and macOS), and opens it.

Setup is safe to run again. It picks up where it stopped and never downloads something twice. `--no-login` skips the login item and runs the page in the terminal instead, so nothing keeps running after you press Ctrl+C. `--wait SECONDS` sets how long setup waits for the extension (600 by default).

Every command in these docs is run from inside the `Magpie` folder.

## Load the browser extension

This is the one step setup cannot do for you: browsers do not let a program install an extension from a folder. Setup waits while you do it.

Magpie never logs in to Instagram and never sees your password. A small extension sits in the browser where you are already logged in. When Magpie asks, it requests your Saved posts the way the Instagram site does, and hands the answer back.

1. Open your browser and log in to instagram.com.
2. Go to the extensions page: `opera://extensions`, `chrome://extensions`, `edge://extensions` or `brave://extensions`.
3. Turn on **Developer mode**.
4. Click **Load unpacked** and pick the `extension` folder inside `Magpie`.
5. "Magpie Bridge" shows up in the list. Leave the browser open.

The browser has to be open for a sync, but an Instagram tab does not. If there is none, the extension opens one in the background and closes it again when the sync is done. It never closes a tab you opened.

If setup is not running, you can check that the extension connected:

```bash
uv run magpie bridge --status
```

It should say `Extension: connected`. If it says the extension is not connected, wait half a minute and run it again. The extension checks in every 30 seconds.

What the extension can and cannot do is written up in [../extension/README.md](../extension/README.md).

## Doing setup by hand

`setup` only runs commands you can run yourself:

```bash
uv run magpie sync
uv run magpie pull
uv run magpie
```

1. `sync` lists your saves into the library and fetches their thumbnails. The first time, that is your whole Saved history, a page at a time with a pause between pages. After that it only looks for new saves and stops at the first one it already has. `sync --limit 30` looks at just the newest 30.
2. `pull` downloads the newest 30 videos and transcribes them.
3. `magpie` on its own opens the camera roll at <http://127.0.0.1:8766>.

To download everything rather than the newest 30:

```bash
uv run magpie pull --all
```

That takes a while since it downloads every video. Count on roughly 7 MB of disk per reel.

## Bookmark it

`setup` already did this on Windows and macOS. If you skipped it with `--no-login`, run this once:

```bash
uv run magpie web install
```

Magpie now starts hidden when you log in, and it is running already. Bookmark **http://127.0.0.1:8766** and it will always be there.

`uv run magpie web uninstall` removes the login item and stops the page. All `install` does is add one file: a shortcut in your Startup folder on Windows, or `~/Library/LaunchAgents/com.mal0ware.magpie.web.plist` on macOS. It needs no admin rights.

On macOS, keep the `Magpie` folder outside Desktop, Documents and Downloads. macOS does not let a background program read those folders without asking.

On Linux there is no `install` yet. Run `uv run magpie web` and leave the terminal open, or add that command to your login items yourself.

## What Magpie leaves running

- **The camera roll**, if you let setup start it at login. It is a small local web server that only listens on `127.0.0.1`. `uv run magpie web uninstall` stops it and removes the login item.
- **The bridge**, only while it is being used. It starts when a sync or an unsave needs it and exits by itself after ten minutes with nothing to do.
- **An Instagram tab**, only during a sync or unsave and only if you had none open. The extension closes it afterwards.

## Uninstall

```bash
uv run magpie uninstall
```

This removes the login item, stops the camera roll and the bridge, and deletes `~/.magpie` after showing you its size and asking. `--keep-data` keeps your library. `--yes` skips the question. The speech model is shared with other tools, so it is only deleted if you add `--model`. Otherwise uninstall tells you where it is and how big.

Two things are left for you, and uninstall names them: remove **Magpie Bridge** on your browser's extensions page, and delete the `Magpie` folder.
