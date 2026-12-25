# Using the camera roll

The page is the main way to use Magpie. You rarely need the command line after setup.

| Button | What it does |
| --- | --- |
| **Sync** | Lists new saves from Instagram and fetches their thumbnails. The browser with the extension has to be open. |
| **Pull** | Downloads and transcribes every post that is not on this computer yet. It tells you how many and roughly how big before it starts. |
| **Last 30** | Selects your 30 most recent saves. |
| **Copy merged transcripts** | Copies the selected items as one block of text, ready to paste. |
| **Free old videos…** | Deletes the video files of everything older than your newest N saves. See [Tidying up](#tidying-up). |

Select one or more tiles and three more buttons appear: **Free video**, **Remove** and **Unsave**.

Each tile has a small dot for its transcript: done, waiting, or nothing to transcribe.

## Browsing and selecting

- Click a tile to play the video and read its caption and transcript beside it. If the video is not on this computer yet, opening it downloads and transcribes just that one, and keeps it. The first transcript also downloads the speech model, about 500 MB, once.
- Flicking through with the arrow keys does not download every post you pass. A download starts once you have stayed on a post for a moment.
- Click the corner of a tile, or Ctrl-click, to select it. Shift-click selects a range.
- Press on a tile and drag to select everything between where you started and where the pointer is. Hold the pointer near the bottom of the window and the page scrolls, so you can sweep through a hundred posts in one go. Start the drag on a selected tile to unselect instead. Escape cancels the drag.
- With a tile focused, Enter opens it and Space selects it.
- In the viewer, the left and right arrows move between posts. Escape closes it.

A typical session: open the bookmark, press **Sync**, open the posts you care about, select them, press **Copy**, paste into Claude. Only what you open takes up space.

## Tidying up

Videos are nearly all of the disk space. Transcripts, captions and thumbnails are tiny. There are three ways to take things out, from mild to final. Each one asks before it does anything.

| Button | What happens | Still on Instagram? |
| --- | --- | --- |
| **Free video** | Deletes the video file. The tile, thumbnail, caption and transcript stay, and Copy still works. You just cannot play it in Magpie any more. | Yes |
| **Remove** | Takes the post out of the roll and deletes its files from your computer. Sync will not bring it back. | Yes |
| **Unsave** | Unsaves the post on Instagram, then removes it from the roll. | No |

**Free old videos…** does the first one in bulk: it asks how many of your newest saves should keep their video and frees the rest. If your number would delete every video, it says how many and asks again.

A video that has not been transcribed yet is never freed, because its transcript could not be made afterwards. Run Pull first.

Unsave is the only thing in Magpie that changes your Instagram account. It sends one request per post, a few seconds apart, and stops at the first answer that is not a plain success. If you unsave something by mistake, save it again on Instagram and it comes back on the next Sync as a new save.

None of these can be undone from inside Magpie.

## Going easy on Instagram

Magpie reads your saves and, during a Pull, the comments on them. It never saves, likes, follows, comments or posts. Unsaving is the only change it can make.

Syncing makes one request per page of saves, waits a few seconds between pages, and stops at the first post it already has. Comments take one request per post, with the same kind of pause, and at most 150 posts per run. Unsaving makes one request per post with a pause as well. If Instagram answers with a rate limit, a login page or a checkpoint, Magpie stops and tells you which. It does not retry.
