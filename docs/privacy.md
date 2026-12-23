# Privacy and what stays local

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/privacy-dark.svg">
  <img src="../assets/privacy-light.svg" width="100%" alt="What stays on your machine: the browser extension, the bridge on 127.0.0.1:19877, the camera roll on 127.0.0.1:8766, the library in ~/.magpie, the speech model and an optional local vision model. Outside: Instagram, and Hugging Face once for the speech model. There is no Magpie server.">
</picture>
</p>

This page lists what Magpie does, from reading the code. Nothing here comes from a promise.

## What runs on your machine

- **The camera roll** (`magpie web`) is a Starlette app on `127.0.0.1:8766`. It binds to the loopback address only. A host allow list accepts the names `127.0.0.1` and `localhost` (the tests also use a test host name). A request with any other `Host` header is refused.
- **POSTs need JSON.** The page's POST routes reject anything without an `application/json` content type, so a form on another website cannot trigger them.
- **The bridge** is a WebSocket server on `127.0.0.1:19877`. Any web page can open a WebSocket to localhost, so the bridge checks the `Origin` of each connection. A browser extension origin is allowed. The command line sends no `Origin` and is allowed. A website is answered with 403. The extension and the command line also have to connect in their own role.
- **Transcription** runs with faster-whisper on your CPU or GPU. The optional vision model runs in [Ollama](https://ollama.com) at `127.0.0.1:11434`.
- **There is no Magpie server and no account.** Nothing is uploaded.

## What leaves your machine

| Where | What | When |
| --- | --- | --- |
| instagram.com, through your browser | the Saved list, comments you ask for, and unsave requests | when you sync, pull or unsave. The extension makes the request inside your logged-in session. |
| Instagram's media links | thumbnails, videos and carousel slides | when Magpie downloads them. Python's own HTTP client and yt-dlp do this, not the browser. |
| Hugging Face | the speech model, about 500 MB | once, on the first transcript. After that it is cached in `~/.cache/huggingface/hub`. |

Magpie uses Instagram's private web API, the one the site itself uses. It is not an official API, and Instagram can change it without notice. Use Magpie on your own account and at your own risk.

## What is stored

Everything is under `~/.magpie` (or `MAGPIE_HOME`): the SQLite database, thumbnails, videos, transcripts, on-screen text, comments and the logs. Magpie keeps no password or cookie. The extension stores only which tab it opened, for the current browser session, and writes nothing to disk. See [extension/README.md](../extension/README.md) for the permissions it asks for.

`uv run magpie uninstall` removes the login item, stops the camera roll and the bridge, and deletes the folder after asking.

## What can change your Instagram account

Only **Unsave**, and only for posts you select. Magpie never saves, likes, follows, comments or posts. See [using.md](using.md#going-easy-on-instagram) for how it paces its requests.
