"""Full-text search over captions, transcripts and on-screen text.

The index lives in magpie.db next to `items`, in two tables:

- `search_docs`, one row per post that is in the roll: the text as indexed,
  plus the author, the dates and a signature of where the text came from.
- `search_fts`, an FTS5 table with `search_docs` as its external content, so
  snippets come straight out of SQLite. Triggers keep the two in step.

`refresh()` is incremental. It looks at each post's row in `items` and at the
size and modification time of its transcript.txt and visual.txt, and only
reads the files of posts where one of those changed. `rebuild()` drops both
tables and indexes everything again.

If this Python's sqlite3 was built without FTS5, `search_docs` is still kept
and `search()` falls back to a plain substring match with a rough ranking.
`fts5_available()` says which one you get.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from .. import store as paths
from ..store import Store

SCHEMA = 3
FIELDS = ("author", "caption", "transcript", "onscreen")
# bm25 weight per column, in FIELDS order. A word in the handle or the caption
# was put there on purpose; one in a two-minute transcript may be in passing.
WEIGHTS = (4.0, 2.0, 1.0, 1.5)
# Snippet markers. The CLI and the web turn these into bold or <mark>.
OPEN, CLOSE = "\x02", "\x03"
SNIPPET_TOKENS = 12

_TIMESTAMP = re.compile(r"^\[\d+:\d{2}(?::\d{2})?\]\s*", re.M)
_QUERY_PART = re.compile(r'"([^"]*)"(\*?)|(\S+)')
_OPERATORS = {"AND", "OR", "NOT"}


class SearchError(Exception):
    """The query could not be run, with a reason worth showing."""


@dataclass
class Hit:
    shortcode: str
    url: str
    author: str
    saved_at: float | None  # when Magpie first listed the post
    taken_at: int | None  # when it was posted
    score: float  # lower is better, as bm25 gives it
    fields: list[str]  # which of FIELDS matched, best first
    snippets: dict[str, str] = field(default_factory=dict)  # field -> text with OPEN/CLOSE


# -- text ------------------------------------------------------------------

@lru_cache(maxsize=4096)
def _is_symbol(ch: str) -> bool:
    return unicodedata.category(ch) == "So"


# Joiners, variation selectors and skin tone modifiers: dropped, so an emoji
# sequence indexes as the plain emoji it is built from.
_DROP = set("\u200d\ufe0e\ufe0f") | {chr(c) for c in range(0x1F3FB, 0x1F400)}


def normalize(text: str) -> str:
    """The text as it goes into the index.

    SQLite's unicode61 tokenizer drops emoji, so we tell it to keep symbols
    (category So) as token characters. Then "fire🔥" would be one token, so
    each symbol gets spaces round it and becomes a token of its own. Zero
    width joiners, variation selectors and skin tones are dropped, which turns
    a family emoji into its separate people; searching for any of them still
    finds it. The query goes through the same function, so both sides agree.
    """
    if not text or text.isascii():  # no symbols to split off: the usual case
        return text or ""
    out = []
    for ch in text:
        if ch in _DROP:
            continue
        out.append(f" {ch} " if _is_symbol(ch) else ch)
    return re.sub(r"[ \t]{2,}", " ", "".join(out)).strip()


def _onscreen(visual: str) -> str:
    """The ON-SCREEN TEXT part of visual.txt (the part copied off the screen,
    not the model's description of what is shown)."""
    if not visual or visual.lstrip().startswith("(nothing readable)"):
        return ""
    head = "ON-SCREEN TEXT:"
    if head not in visual:
        return ""
    body = visual.split(head, 1)[1]
    return body.split("WHAT IS SHOWN:", 1)[0].strip()


def _transcript(raw: str) -> str:
    return _TIMESTAMP.sub("", raw).strip()


# -- the index -------------------------------------------------------------

@lru_cache(maxsize=1)
def fts5_available() -> bool:
    """Whether this Python's SQLite library has FTS5. Probed once, on a
    throwaway in-memory database, so the library's own file is not touched."""
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE VIRTUAL TABLE _probe USING fts5(x)")
        return True
    except sqlite3.OperationalError:
        return False
    finally:
        db.close()


class Index:
    def __init__(self, store: Store, fts5: bool | None = None):
        self.store = store
        self.db = store.db
        self.fts5 = fts5_available() if fts5 is None else fts5
        self._ensure()

    # schema ---------------------------------------------------------------

    def _current(self) -> bool:
        """True when the tables exist and match this schema and mode, so
        opening the index needs no write at all."""
        names = {r[0] for r in self.db.execute(
            "SELECT name FROM sqlite_master WHERE name IN"
            " ('search_meta', 'search_docs', 'search_fts')")}
        want = {"search_meta", "search_docs"} | ({"search_fts"} if self.fts5 else set())
        if not want <= names:
            return False
        meta = dict(self.db.execute("SELECT key, value FROM search_meta"))
        return meta.get("schema") == SCHEMA and meta.get("mode") == self._mode()

    def _mode(self) -> str:
        return "fts5" if self.fts5 else "plain"

    def _begin(self) -> None:
        """Take the write lock now, before reading anything we will act on,
        so two refreshes (the CLI and the page) cannot both insert a post."""
        if self.db.in_transaction:
            self.db.commit()
        self.db.execute("BEGIN IMMEDIATE")

    def _ensure(self) -> None:
        if self._current():
            return
        self._begin()
        try:
            if not self._current():  # someone else may have done it while we waited
                self._create()
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def _create(self) -> None:
        """Make the tables, dropping old ones first if they are from another
        schema or mode. Runs inside the caller's transaction."""
        db = self.db
        db.execute("CREATE TABLE IF NOT EXISTS search_meta (key TEXT PRIMARY KEY, value)")
        meta = dict(db.execute("SELECT key, value FROM search_meta"))
        mode = self._mode()
        if meta.get("schema") != SCHEMA or meta.get("mode", mode) != mode:
            self._drop()
        db.execute(
            "CREATE TABLE IF NOT EXISTS search_docs ("
            " rowid INTEGER PRIMARY KEY, shortcode TEXT UNIQUE NOT NULL,"
            " author TEXT, caption TEXT, transcript TEXT, onscreen TEXT,"
            " saved_at REAL, taken_at INTEGER, sig TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS search_docs_author ON search_docs(author COLLATE NOCASE)")
        db.execute("CREATE INDEX IF NOT EXISTS search_docs_saved ON search_docs(saved_at)")
        if self.fts5:
            cols = ", ".join(FIELDS)
            new = ", ".join(f"new.{c}" for c in FIELDS)
            old = ", ".join(f"old.{c}" for c in FIELDS)
            db.execute(
                f"CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5({cols},"
                " content='search_docs', content_rowid='rowid',"
                " tokenize=\"porter unicode61 remove_diacritics 2 categories 'L* N* Co So'\","
                " prefix='2 3')")
            # One statement per execute(): executescript() would commit the
            # transaction we are holding.
            for trigger in (
                f"CREATE TRIGGER IF NOT EXISTS search_docs_ai AFTER INSERT ON search_docs BEGIN"
                f" INSERT INTO search_fts(rowid, {cols}) VALUES (new.rowid, {new}); END",
                f"CREATE TRIGGER IF NOT EXISTS search_docs_ad AFTER DELETE ON search_docs BEGIN"
                f" INSERT INTO search_fts(search_fts, rowid, {cols})"
                f" VALUES ('delete', old.rowid, {old}); END",
                f"CREATE TRIGGER IF NOT EXISTS search_docs_au AFTER UPDATE ON search_docs BEGIN"
                f" INSERT INTO search_fts(search_fts, rowid, {cols})"
                f" VALUES ('delete', old.rowid, {old});"
                f" INSERT INTO search_fts(rowid, {cols}) VALUES (new.rowid, {new}); END",
            ):
                db.execute(trigger)
        db.execute("INSERT OR REPLACE INTO search_meta VALUES ('schema', ?)", (SCHEMA,))
        db.execute("INSERT OR REPLACE INTO search_meta VALUES ('mode', ?)", (mode,))

    def _drop(self) -> None:
        for sql in ("DROP TRIGGER IF EXISTS search_docs_ai", "DROP TRIGGER IF EXISTS search_docs_ad",
                    "DROP TRIGGER IF EXISTS search_docs_au", "DROP TABLE IF EXISTS search_fts",
                    "DROP TABLE IF EXISTS search_docs"):
            try:
                self.db.execute(sql)
            except sqlite3.OperationalError:
                pass  # an FTS5 table left by a build of SQLite that had FTS5

    def rebuild(self) -> dict:
        """Throw the index away and build it again from every post."""
        t0 = time.perf_counter()
        self._begin()
        try:
            self._drop()
            self._create()
            counts = self._refresh_locked()
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        counts["seconds"] = time.perf_counter() - t0
        return counts

    # keeping it current ---------------------------------------------------

    def refresh(self) -> dict:
        """Index posts that are new or changed, drop ones that left the roll.
        Returns {"added", "updated", "removed", "unchanged", "seconds"}."""
        t0 = time.perf_counter()
        self._begin()
        try:
            counts = self._refresh_locked()
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
        counts["seconds"] = time.perf_counter() - t0
        return counts

    def _refresh_locked(self) -> dict:
        """The body of refresh(), inside a transaction the caller holds."""
        library = paths.home() / "library"
        db = self.db
        known = {r[0]: (r[1], r[2]) for r in
                 db.execute("SELECT shortcode, rowid, sig FROM search_docs")}
        counts = {"added": 0, "updated": 0, "removed": 0, "unchanged": 0}
        seen = set()
        rows = db.execute(
            "SELECT shortcode, author, caption, taken_at, first_seen FROM items WHERE hidden = 0")
        for sc, author, caption, taken_at, first_seen in rows.fetchall():
            seen.add(sc)
            # Built by hand rather than with store.transcript_path(), which
            # would create a folder for every post just to look.
            files = _stat_files(library / sc)
            sig = _signature(author, caption, taken_at, first_seen, files)
            old = known.get(sc)
            if old and old[1] == sig:
                counts["unchanged"] += 1
                continue
            transcript = _read(library / sc / "transcript.txt") if "transcript.txt" in files else ""
            visual = _read(library / sc / "visual.txt") if "visual.txt" in files else ""
            values = (normalize(author or ""), normalize(caption or ""),
                      normalize(_transcript(transcript)), normalize(_onscreen(visual)),
                      first_seen or None, taken_at, sig)
            if old:
                db.execute(
                    "UPDATE search_docs SET author=?, caption=?, transcript=?, onscreen=?,"
                    " saved_at=?, taken_at=?, sig=? WHERE rowid=?", (*values, old[0]))
                counts["updated"] += 1
            else:
                db.execute(
                    "INSERT INTO search_docs (author, caption, transcript, onscreen,"
                    " saved_at, taken_at, sig, shortcode) VALUES (?,?,?,?,?,?,?,?)",
                    (*values, sc))
                counts["added"] += 1
        for sc, (rowid, _) in known.items():
            if sc not in seen:
                db.execute("DELETE FROM search_docs WHERE rowid = ?", (rowid,))
                counts["removed"] += 1
        return counts

    # asking it ------------------------------------------------------------

    def search(self, query: str, *, author: str | None = None,
               since: float | None = None, until: float | None = None,
               posted_since: float | None = None, posted_until: float | None = None,
               limit: int = 20) -> list[Hit]:
        """Best matches first. `since`/`until` are unix seconds on the save
        date (first seen by Magpie), `posted_*` on the date the post went up."""
        where, args = [], []
        if author:
            where.append("d.author = ? COLLATE NOCASE")
            args.append(normalize(author.lstrip("@")))
        for col, op, val in (("d.saved_at", ">=", since), ("d.saved_at", "<", until),
                             ("d.taken_at", ">=", posted_since), ("d.taken_at", "<", posted_until)):
            if val is not None:
                where.append(f"{col} {op} ?")
                args.append(val)
        if self.fts5:
            return self._fts_search(query, where, args, limit)
        return self._plain_search(query, where, args, limit)

    def _fts_search(self, query, where, args, limit) -> list[Hit]:
        match = to_match(query)
        if not match:
            return []
        weights = ", ".join(str(w) for w in WEIGHTS)
        snips = ", ".join(
            f"snippet(search_fts, {n}, '{OPEN}', '{CLOSE}', '...', {SNIPPET_TOKENS})"
            for n in range(len(FIELDS)))
        extra = "".join(f" AND {w}" for w in where)
        sql = (
            f"SELECT d.shortcode, i.url, i.author, d.saved_at, d.taken_at,"
            f" bm25(search_fts, {weights}) AS score, {snips}"
            f" FROM search_fts JOIN search_docs d ON d.rowid = search_fts.rowid"
            f" JOIN items i ON i.shortcode = d.shortcode AND i.hidden = 0"
            f" WHERE search_fts MATCH ?{extra}"
            f" ORDER BY score, i.saved_seq DESC LIMIT ?")
        try:
            rows = self.db.execute(sql, (match, *args, limit)).fetchall()
        except sqlite3.OperationalError as e:
            raise SearchError(f"could not read that query ({e})") from None
        hits = []
        for r in rows:
            snippets = {f: s for f, s in zip(FIELDS, r[6:]) if s and OPEN in s}
            hits.append(Hit(r[0], r[1], r[2], r[3], r[4], r[5],
                            _best_first(snippets), snippets))
        return hits

    def _plain_search(self, query, where, args, limit) -> list[Hit]:
        """No FTS5: every term (or phrase) has to appear somewhere in the post,
        as a substring. Ranked by the same field weights, then newest saved."""
        must, must_not = plain_terms(query)
        terms = [t.lower() for t in must]
        if not terms:
            return []
        cols = " || ' ' || ".join(f"COALESCE(d.{c}, '')" for c in FIELDS)
        conds = ([f"instr(lower({cols}), ?) > 0" for _ in terms]
                 + [f"instr(lower({cols}), ?) = 0" for _ in must_not])
        terms_and_not = (*terms, *(t.lower() for t in must_not))
        sql = (f"SELECT d.shortcode, i.url, i.author, d.saved_at, d.taken_at,"
               f" {', '.join('d.' + c for c in FIELDS)}"
               f" FROM search_docs d JOIN items i ON i.shortcode = d.shortcode AND i.hidden = 0"
               f" WHERE {' AND '.join(conds + where)} ORDER BY i.saved_seq DESC")
        hits = []
        for r in self.db.execute(sql, (*terms_and_not, *args)):
            snippets, score = {}, 0.0
            for f, w, text in zip(FIELDS, WEIGHTS, r[5:]):
                low = (text or "").lower()
                found = [t for t in terms if t in low]
                if found:
                    score -= w * sum(low.count(t) for t in found)
                    snippets[f] = _window(text, found)
            hits.append(Hit(r[0], r[1], r[2], r[3], r[4], score,
                            _best_first(snippets), snippets))
        hits.sort(key=lambda h: h.score)  # stable, so newest saved stays first on ties
        return hits[:limit]


def _best_first(snippets: dict[str, str]) -> list[str]:
    order = sorted(range(len(FIELDS)), key=lambda n: -WEIGHTS[n])
    return [FIELDS[n] for n in order if FIELDS[n] in snippets]


def _window(text: str, terms: list[str], width: int = 80) -> str:
    """A snippet for the fallback: some text round the first hit, hits marked."""
    low = text.lower()
    at = min(low.find(t) for t in terms if t in low)
    start = max(0, at - width // 2)
    end = min(len(text), start + width)
    piece = text[start:end]
    for t in sorted(set(terms), key=len, reverse=True):
        piece = re.sub(re.escape(t), lambda m: f"{OPEN}{m.group(0)}{CLOSE}", piece, flags=re.I)
    return ("..." if start else "") + piece + ("..." if end < len(text) else "")


def _stat_files(folder: Path) -> dict[str, tuple[int, int]]:
    """{name: (size, mtime_ns)} for the two text files, from one directory
    listing. (On Windows the listing carries the sizes and times already.)"""
    out = {}
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.name in ("transcript.txt", "visual.txt"):
                    st = e.stat()
                    out[e.name] = (st.st_size, st.st_mtime_ns)
    except (FileNotFoundError, NotADirectoryError):
        pass
    return out


def _signature(author, caption, taken_at, first_seen, files) -> str:
    h = hashlib.blake2b(digest_size=12)
    for part in (author, caption, taken_at, first_seen,
                 files.get("transcript.txt"), files.get("visual.txt")):
        h.update(repr(part).encode("utf-8", "surrogatepass"))
        h.update(b"\0")
    return h.hexdigest()


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


# -- queries ---------------------------------------------------------------

def _parse(query: str) -> list[str]:
    """Split a query into quoted FTS5 terms and the operators AND, OR, NOT.

    Raises SearchError for anything FTS5 cannot say the way the person meant
    it: a query that starts with NOT, two operators in a row other than
    AND NOT (which means the same as NOT), OR NOT, or an operator with nothing
    on one side. Terms with nothing searchable in them (`!!!`) are dropped
    first, so `hello NOT !!!` is an error too rather than a search for hello.
    """
    parts: list[str] = []
    for m in _QUERY_PART.finditer(query or ""):
        phrase, star, word = m.group(1), m.group(2), m.group(3)
        if word is not None and word in _OPERATORS:
            parts.append(word)
            continue
        if word is not None:
            star = "*" if word.endswith("*") else ""
            phrase = word.rstrip("*")
        text = normalize(phrase).replace('"', " ")
        if _has_token(text):
            parts.append(f'"{text}"{star}')
    if not any(p not in _OPERATORS for p in parts):
        return []  # nothing to search for; operators alone are not worth an error
    out: list[str] = []
    for p in parts:
        if p not in _OPERATORS:
            out.append(p)
            continue
        prev = out[-1] if out else None
        if prev is None:
            raise SearchError(f"a query cannot start with {p}; put a word first, "
                              "like: python NOT snake")
        if prev in _OPERATORS:
            if prev == "AND" and p == "NOT":
                out[-1] = "NOT"  # a AND NOT b is a NOT b
                continue
            raise SearchError(f"{prev} {p} cannot be searched for; "
                              "use a word between them, or one of them")
        out.append(p)
    if out[-1] in _OPERATORS:
        raise SearchError(f"{out[-1]} at the end needs a word after it")
    return out


def to_match(query: str) -> str:
    """Turn what a person types into an FTS5 MATCH expression.

    - words are matched as words, all of them required: `markov chain`
    - "double quotes" make a phrase: `"markov chain"`
    - a trailing * makes a prefix: `trans*`, `"markov ch"*`
    - OR and NOT (in capitals) work as in FTS5: `numpy OR pandas`,
      `python NOT snake`, `python AND NOT snake`

    Everything else is quoted, so punctuation in a query never turns into
    FTS5 syntax. Returns "" when nothing searchable is left; raises
    SearchError when the operators cannot be read (see `_parse`).
    """
    return " ".join(_parse(query))


def plain_terms(query: str) -> tuple[list[str], list[str]]:
    """The query as substrings for the fallback without FTS5:
    (must appear, must not appear). OR needs FTS5."""
    must, must_not = [], []
    negate = False
    for p in _parse(query):
        if p == "OR":
            raise SearchError("OR needs SQLite's FTS5, which this Python does not have")
        if p == "NOT":
            negate = True
        elif p != "AND":
            text = p.rstrip("*").strip('"').strip()
            (must_not if negate else must).append(text)
            negate = False
    return must, must_not


def _has_token(text: str) -> bool:
    return any(ch.isalnum() or _is_symbol(ch) for ch in text)


# -- dates -----------------------------------------------------------------

def parse_day(text: str, end: bool = False) -> float:
    """YYYY-MM-DD (local time) to unix seconds; `end` gives the start of the
    next day, so `--until 2026-12-10` includes the whole of the 10th."""
    try:
        day = datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        raise SearchError(f"dates look like 2026-12-31, not {text!r}") from None
    return (day + timedelta(days=1) if end else day).timestamp()
