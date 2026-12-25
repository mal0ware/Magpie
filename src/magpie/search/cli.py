"""`magpie search`."""

import json
import sys
import time
from datetime import datetime

from ..argtypes import positive
from ..store import Store
from . import CLOSE, OPEN, Index, SearchError, parse_day

LABEL = {"author": "author", "caption": "caption", "transcript": "transcript",
         "onscreen": "on screen"}


def _say(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _day(ts) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts else "?"


def _plain(snippet: str) -> str:
    return " ".join(snippet.replace(OPEN, "[").replace(CLOSE, "]").split())


def cmd_search(args) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # captions carry emoji
    try:
        since = parse_day(args.since) if args.since else None
        until = parse_day(args.until, end=True) if args.until else None
        posted_since = parse_day(args.posted_since) if args.posted_since else None
        posted_until = parse_day(args.posted_until, end=True) if args.posted_until else None
    except SearchError as e:
        _say(str(e))
        return 2

    index = Index(Store())
    if not index.fts5:
        _say("note: this Python's SQLite has no FTS5, so search falls back to plain "
             "substring matching: slower, no prefix search, rough ranking.")
    if args.rebuild:
        c = index.rebuild()
        _say(f"index rebuilt: {c['added']} posts in {c['seconds']:.1f}s")
    elif not args.no_refresh:
        c = index.refresh()
        if c["added"] or c["updated"] or c["removed"]:
            _say(f"index: {c['added']} new, {c['updated']} changed, "
                 f"{c['removed']} gone ({c['seconds']:.1f}s)")
    if not args.query:
        if not args.rebuild:
            _say('give a query, for example: magpie search "markov chain"')
            return 2
        return 0

    query = " ".join(args.query)
    t0 = time.perf_counter()
    try:
        hits = index.search(query, author=args.author, since=since, until=until,
                            posted_since=posted_since, posted_until=posted_until,
                            limit=args.limit)
    except SearchError as e:
        _say(str(e))
        return 2
    ms = (time.perf_counter() - t0) * 1000

    if args.json:
        json.dump([{"shortcode": h.shortcode, "url": h.url, "author": h.author,
                    "saved_at": h.saved_at, "taken_at": h.taken_at, "score": h.score,
                    "fields": h.fields,
                    "snippets": {f: _plain(s) for f, s in h.snippets.items()}}
                   for h in hits], sys.stdout, ensure_ascii=False, indent=1)
        sys.stdout.write("\n")
        return 0 if hits else 1

    if not hits:
        print(f"no matches for {query!r}")
        return 1
    print(f"{len(hits)} match{'es' if len(hits) != 1 else ''} for {query!r} ({ms:.0f} ms)\n")
    for n, h in enumerate(hits, 1):
        print(f"{n:>2}. @{h.author or '?'}  saved {_day(h.saved_at)}  posted {_day(h.taken_at)}")
        print(f"    {h.url}")
        for f in h.fields:
            print(f"    {LABEL[f] + ':':<12}{_plain(h.snippets[f])}")
        print()
    return 0


def register(sub) -> None:
    p = sub.add_parser("search", help="search captions, transcripts and on-screen text")
    p.add_argument("query", nargs="*",
                   help='words to find; "quotes" for a phrase, word* for a prefix, '
                        "OR and NOT in capitals")
    p.add_argument("--author", metavar="HANDLE", help="only posts by this account")
    p.add_argument("--since", metavar="YYYY-MM-DD",
                   help="saved on or after this day (the day Magpie first listed it)")
    p.add_argument("--until", metavar="YYYY-MM-DD", help="saved on or before this day")
    p.add_argument("--posted-since", metavar="YYYY-MM-DD", help="posted on or after this day")
    p.add_argument("--posted-until", metavar="YYYY-MM-DD", help="posted on or before this day")
    p.add_argument("--limit", type=positive, default=20, metavar="N", help="at most N results (default 20)")
    p.add_argument("--json", action="store_true", help="print the results as JSON")
    p.add_argument("--rebuild", action="store_true",
                   help="throw the search index away and build it again first")
    p.add_argument("--no-refresh", action="store_true",
                   help="search the index as it is, without picking up new posts first")
    p.set_defaults(func=cmd_search)
