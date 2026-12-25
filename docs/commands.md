# Commands

Everything the page does is also a command. Run them from inside the `Magpie` folder with `uv run magpie ...`. Add `--help` to any command. The options below come from that help output.

| Command | What it does |
| --- | --- |
| `setup` | Sets everything up and opens the camera roll. `--pull N` also downloads and transcribes your newest N. `--no-login` does not start at login. `--port PORT`, `--wait SECONDS`. |
| `uninstall` | Removes everything Magpie put on this machine. `--yes`, `--keep-data`, `--model`, `--port PORT`. See [install](install.md#uninstall). |
| `magpie` or `magpie web` | Opens the camera roll. `--port N` picks another port, `--no-browser` skips opening a tab, `--background` writes to `~/.magpie/web.log`. |
| `web install`, `web uninstall` | Start at login, or stop doing that (Windows and macOS). |
| `sync` | Lists saves until it reaches one it already has. The first time, that is all of them. `--limit N` looks at the newest N. `--all` walks your whole saved history again. `--raw-dir DIR` writes each raw reply to disk for debugging. |
| `pull` | Downloads then transcribes the newest 30. `--last N` changes the count, `--all` does everything, `--retry` takes items that failed before. `--model`, `--device {auto,cuda,cpu}`, `--no-look`, `--no-comments`. `pull SHORTCODE...` does just those posts. |
| `fetch`, `transcribe` | The two halves of `pull`, on their own. With no `--last` they cover everything. |
| `look` | Reads on-screen text and what is shown, with a local vision model. `--last N`, `--redo`, `--model NAME`. |
| `comments` | Saves the creator's and the most liked comments. `--last N`, `--redo`. |
| `search QUERY` | Searches captions, transcripts and on-screen text. See [search](search.md). |
| `copy` | Puts the merged text of the last 30 on the clipboard. `--last N` changes the count, `--stdout` prints it too. Windows only. |
| `free SHORTCODE...` | Deletes those posts' video files. `free --keep N` frees every video older than your newest N saves. If that would delete every video, it refuses unless you add `--all`. |
| `remove SHORTCODE...` | Takes posts out of the roll and deletes their files. |
| `unsave SHORTCODE...` | Unsaves posts on Instagram, then removes them from the roll. |
| `import saved_posts.json` | Adds saves from an Instagram data export. |
| `add URL...` | Adds post links by hand. `-` reads them from stdin. |
| `bridge` | `--status` shows whether the extension is connected (the default). `--stop` stops the background bridge. `--run` runs it in this terminal. |

## Choosing the speech model

Magpie uses Whisper's `small.en` model. It is quick and good for English. For other languages, or for better accuracy at lower speed, pick another:

```bash
uv run magpie transcribe --model medium --retry
```

You can also set `MAGPIE_WHISPER_MODEL` once instead of passing `--model`. `--device cpu` (or `MAGPIE_WHISPER_DEVICE=cpu`) forces the CPU.

## Environment variables

| Variable | Effect |
| --- | --- |
| `MAGPIE_HOME` | Where the library and database live. Default `~/.magpie`. |
| `MAGPIE_WHISPER_MODEL` | Default speech model. |
| `MAGPIE_WHISPER_DEVICE` | `auto`, `cuda` or `cpu`. |
| `MAGPIE_VISION_MODEL` | Default Ollama vision model for `look`. |
