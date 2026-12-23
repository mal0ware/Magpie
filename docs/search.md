# Search

`magpie search` finds posts by what is in them: the caption, the transcript, the text read off the screen, and the creator's handle.

```bash
uv run magpie search markov chain
uv run magpie search '"dutch oven"' --author demo_creator
uv run magpie search 'transcri*' --since 2026-11-01
```

Each result shows the creator, the dates, the link, and a short snippet from every field that matched, with the matching words in [brackets]. The best matches come first. A word in the handle or caption counts for more than the same word in a long transcript.

## Query syntax

| Query | Finds |
| --- | --- |
| `markov chain` | posts with both words, anywhere in the post |
| `"markov chain"` | the two words side by side |
| `trans*` | words starting with `trans` |
| `numpy OR pandas` | either word |
| `python NOT snake` | the first without the second |

`OR` and `NOT` must be in capitals. Case and accents do not matter, and `chain` finds `chains`. Emoji work too. Japanese and Chinese are written without spaces, so there a search only finds a whole run of characters.

## Filters

| Option | Meaning |
| --- | --- |
| `--author HANDLE` | only posts by this account |
| `--since`, `--until` | filter on the save date (`YYYY-MM-DD`) |
| `--posted-since`, `--posted-until` | filter on the day the post went up |
| `--limit N` | at most N results (20 by default) |
| `--json` | print the results for another program |
| `--rebuild` | throw the index away and build it again first |
| `--no-refresh` | search the index as it is, without picking up new posts first |

Instagram does not say when you saved something, so the save date is the day Magpie first listed the post, and everything from your first sync shares one date.

## The index

The index is kept in `magpie.db` with everything else. Each search first picks up new and changed posts. The check goes by each file's size and modification time, so an edit that leaves both exactly as they were is only picked up by `--rebuild`. The page has the same search at `GET /api/search?q=...`.

Search needs SQLite's FTS5, which the Python that uv installs has. Without it, Magpie says so and falls back to plain substring matching, which is slower, has no prefix search and orders results more roughly.

## Timings

These numbers come from the project's earlier README and were measured on a made-up library of 10,000 posts (85% with a transcript, 60% with on-screen text) on a Windows 11 desktop. I have not rerun them for this page. `python tests/bench_search.py` repeats the measurement.

| Query | Matching posts | Median | 95th percentile |
| --- | --- | --- | --- |
| one rare word | 275 | 4 ms | 6 ms |
| one common word | 2,832 | 16 ms | 21 ms |
| two words | 927 | 9 ms | 12 ms |
| a phrase | 1,685 | 12 ms | 17 ms |
| a word, one author | 3 | 9 ms | 12 ms |
| a word, a date range | 469 | 11 ms | 18 ms |
| a short prefix, `bre*` | 10,000 | 61 ms | 76 ms |

With 10,000 posts and nothing new, the refresh check took about half a second. Building the index from nothing took 7 seconds when the files had been read before. Right after they were written it took 81 seconds, almost all of it spent opening files, probably because the virus scanner checks each new file the first time it is opened. The index adds about 44 MB.
