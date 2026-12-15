# Camera roll revamp (branch `ui-revamp`)

The same visual language as Kiroku's revamp (`ui-revamp` there), so the tools look like one family: dark first, a hextech teal accent with gold, monospace metadata, and SVG line icons with no emoji or symbol glyphs.

| Before | After |
|---|---|
| ![before](before-wide-selected.png) | ![after](after-wide-selected.png) |
| ![viewer before](before-wide-viewer.png) | ![viewer after](after-wide-viewer.png) |

Also: `after-wide-light-selected.png` (light theme), `after-wide-search.png`, `after-narrow-grid.png`.

## What changed
- **Safer actions.** Selection actions moved out of the top bar into a floating bar that appears only when something is selected. **Unsave on Instagram**, the only action that changes your Instagram account, sits apart at the far end, in red, after a divider. All three destructive actions still ask before doing anything.
- **Filters and search.** Status chips (Transcribed, Not yet, Failed, No speech) and a search over author and caption. While one is on, the rest of the roll loads so nothing is missed. Press / to search, and Esc to clear it. The viewer's arrows step through only the posts that match, and shift-range selection skips hidden posts.
- **Tiles** have rounded corners and gaps, show the author on hover, and the count reads "N of 604" while filtering.
- **The viewer** uses the same buttons and panels as Kiroku. SVG arrows replace the text glyphs.
- **Everything else is unchanged**: Sync, Pull, Last 30, Free old videos, drag to select, download on open, copy merged transcripts. The page tests check that every element the script uses exists, that there are no emoji glyphs, and that Unsave stays apart and still asks first.

## Try it without touching the running copy
Run it against a copy of your data, so nothing in `~/.magpie` changes:
```powershell
cd "$HOME\Github Stuff\Magpie-ui-revamp"
$env:MAGPIE_HOME = "$env:TEMP\magpie-preview"   # an empty folder; or copy ~/.magpie there first
$env:PYTHONPATH = "src"
& "$HOME\Github Stuff\Magpie\.venv\Scripts\python.exe" -c "import uvicorn; from magpie.web.app import create_app; uvicorn.run(create_app(), host='127.0.0.1', port=8767)"
```
Then open http://127.0.0.1:8767. Don't use `magpie web` for the preview: it would overwrite the running copy's PID file.
