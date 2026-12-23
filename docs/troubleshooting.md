# Troubleshooting

| What you see | What to do |
| --- | --- |
| `extension is not connected` | Check the browser is open and the extension is loaded, wait 30 seconds, try again. |
| `Instagram wants a login` | Log in to instagram.com in that browser, then sync again. |
| `rate limiting (HTTP 429)` | Leave it for a few hours. Do not keep trying. |
| `checkpoint or challenge` | Open instagram.com and clear the prompt yourself first. |
| A tile has no thumbnail | Thumbnail links expire a few hours after a sync. `uv run magpie sync --all` gets fresh ones. |
| A post will not download or play | Open it and press **Download again**. Posts from private accounts need a recent **Sync** first. |
| Downloads fail a day after a sync | Instagram's video links expire within hours. Run `sync --limit N` again to refresh them, then `pull`. |
| Transcription is slow | You are on the CPU. Check your NVIDIA driver is current, or use a smaller model such as `base.en`. |
| `ffmpeg` not found | Install it (see [install](install.md#before-you-start)) and open a new terminal. |
| Unsave says the extension is an older version | On the extensions page, press the reload arrow on the Magpie Bridge card. |
| The bookmark does not load | Run `uv run magpie`. If Magpie starts at login, look at `~/.magpie/web.log`. |
| The first sync after a while takes half a minute to start | The bridge had exited and the extension checks in every 30 seconds. It is waiting for that. |
| An Instagram tab stays open after a sync | You are on an older extension. Press the reload arrow on the Magpie Bridge card. |
| Port 8766 is taken | `uv run magpie web --port 8777`, and bookmark that address instead. |

The extension has its own console: on the extensions page, click **Service worker** on the Magpie Bridge card. The bridge log is `~/.magpie/bridge.log`.

## Limits

- Built on Windows 11 with Opera GX. Any Chromium browser should work. Linux and macOS have not been run by me, and Linux has no start at login.
- A Mac has no NVIDIA card, so transcription would run on the CPU there. A one-minute reel takes a good deal longer than on a GPU.
- `magpie copy` (the command) is Windows only. On other systems use the page's Copy button, or `copy --stdout` piped to your clipboard tool (`pbcopy` on macOS).
- A carousel that mixes photos and videos only gets its first video.
- Instagram does not say when you saved something, so the order is the order of your Saved tab.
- Named collections are not shown separately. Everything is one roll.
- Instagram can change its private API without notice, which would break sync until Magpie is updated. The data export keeps working either way.
