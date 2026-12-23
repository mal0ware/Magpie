# The output

## The merged text

```
================================================================================
CREATOR: @handle
URL:     https://www.instagram.com/reel/...
CAPTION: the caption, as written
================================================================================

[0:00] first line of the transcript
[0:04] next line
```

Items are separated by a blank line. A video with no speech gets `(no speech)` as its body. Photo posts keep their caption and have nothing to transcribe.

## More than the transcript

A lot of what a reel says is never spoken. It is on a slide, in a line of code on screen, or in the creator's first comment. **Pull** collects those too, and the block for a post grows to hold them:

```
================================================================================
CREATOR: @handle
URL:     https://www.instagram.com/reel/...
CAPTION: the caption, as written
================================================================================

ON-SCREEN TEXT:
Markov Chains, part 57
P = np.array([[0.9, 0.1], [0.2, 0.8]])

WHAT IS SHOWN:
A slide deck with code on the right. A two-state diagram is built up step by step.

COMMENTS:
- @handle (creator): code is in the repo, link in bio
- @someone (310 likes): this finally made it click

TRANSCRIPT:
[0:00] first line of the transcript
```

- **On-screen text and what is shown.** Magpie takes a few frames from each video, one per shot, and asks a vision model on your own machine to copy out the text and describe what happens. Photo posts and every slide of a carousel are read the same way. This needs [Ollama](https://ollama.com) and a vision model: `ollama pull qwen3.5:9b`. Without Ollama this part is skipped and everything else works. Expect 10 to 30 seconds per post on a 10 GB graphics card (my estimate, not a benchmark).
- **Comments.** The creator's own comments first, then the most liked, eight at most. They come through the browser extension, one request per post, at most 150 posts per run.

A model reads the frames, so treat that section as a good draft. It copies clear text well and can misread small print or invent a detail in the description.

`magpie look` and `magpie comments` run the two parts on their own. `pull --no-look --no-comments` leaves them out. Opening a single post in the roll only downloads and transcribes it, so it plays quickly. The extras arrive with the next Pull. To use another model, pass `look --model NAME` or set `MAGPIE_VISION_MODEL`.

Carousel slides are downloaded during **Sync**, because Instagram's image links stop working after a few hours. Posts synced before this feature existed need one `magpie sync --all` to get theirs.

## No extension? Two other ways in

**Instagram's data export.** In Instagram go to Accounts Center, then Your information and permissions, then Download your information. Ask for **Saved** in **JSON** format and unzip what they send you. Then:

```bash
uv run magpie import path/to/your_instagram_activity/saved/saved_posts.json
uv run magpie pull --all
```

This needs no browser. It is only as fresh as your last export, and Instagram can take a while to prepare one.

**Paste links.**

```bash
uv run magpie add https://www.instagram.com/reel/XXXXXXXXXXX/
uv run magpie pull
```

Both of these download through [yt-dlp](https://github.com/yt-dlp/yt-dlp), which works for public posts. Posts from private accounts need the extension.

## Where things live

Data goes in `~/.magpie` (on Windows, `C:\Users\you\.magpie`). Set `MAGPIE_HOME` to put it somewhere else.

```
magpie.db                              the index
library/<shortcode>/video.mp4
library/<shortcode>/thumb.jpg
library/<shortcode>/transcript.txt
library/<shortcode>/transcript.json    the same transcript with exact timings
library/<shortcode>/visual.txt         on-screen text and what is shown
library/<shortcode>/comments.json      the comments worth keeping
library/<shortcode>/slide-01.jpg ...   every image of a carousel
bridge.log, web.log
```

To start over, close Magpie and delete that folder. Nothing on Instagram changes.

The speech model is the one thing kept elsewhere. It sits in the Hugging Face cache (`~/.cache/huggingface/hub`), which other tools such as [Kiroku](https://github.com/mal0ware/Kiroku) share.
