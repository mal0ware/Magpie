"""Time `magpie search` on a made-up library of 10,000 posts.

    python tests/bench_search.py [N]

Everything is generated: random handles, captions, transcripts and on-screen
text built from a fixed made-up vocabulary, in a temporary MAGPIE_HOME that is
deleted afterwards. Not collected by pytest.
"""

import os
import random
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path


def main(n: int = 10_000) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="magpie-bench-"))
    os.environ["MAGPIE_HOME"] = str(tmp)
    from magpie import store
    from magpie.models import Item
    from magpie.search import Index, fts5_available

    rng = random.Random(7)
    syll = ["ka", "lo", "mi", "tor", "ven", "sa", "ru", "pel", "dan", "qui", "zo", "bre", "fa", "nu"]
    vocab = sorted({"".join(rng.choice(syll) for _ in range(rng.randint(2, 4))) for _ in range(6000)})
    common = vocab[:300]  # a skewed draw, so some words are everywhere
    topics = ["markov chain", "sourdough starter", "night bus", "transition matrix", "dutch oven"]

    def sentence(k):
        words = [rng.choice(common) if rng.random() < 0.5 else rng.choice(vocab) for _ in range(k)]
        if rng.random() < 0.05:
            words.insert(rng.randrange(len(words) + 1), rng.choice(topics))
        return " ".join(words)

    handles = [f"maker_{i}" for i in range(800)]
    s = store.Store()  # a temporary magpie.db under the temp MAGPIE_HOME
    t0 = time.perf_counter()
    # Written in chunks of 500 so the whole corpus is never held in memory.
    for first in range(0, n, 500):
        chunk = [Item(shortcode=f"B{i:07d}", url=f"https://www.instagram.com/reel/B{i:07d}/",
                      author=rng.choice(handles), caption=sentence(rng.randint(8, 40)),
                      taken_at=1_600_000_000 + rng.randrange(150_000_000))
                 for i in range(first, min(n, first + 500))]
        s.add_listing(chunk, backfill=True)
        for it in chunk:
            if rng.random() < 0.85:
                lines = [f"[{k // 15}:{(k * 4) % 60:02d}] {sentence(rng.randint(6, 14))}"
                         for k in range(rng.randint(8, 30))]
                store.transcript_path(it.shortcode).write_text("\n".join(lines) + "\n",
                                                               encoding="utf-8")
            if rng.random() < 0.6:
                store.visual_path(it.shortcode).write_text(
                    f"ON-SCREEN TEXT:\n{sentence(rng.randint(3, 25))}\n\nWHAT IS SHOWN:\n"
                    f"{sentence(20)}\n", encoding="utf-8")
    # Spread the save dates over two years so date filters have something to do.
    s.db.execute("UPDATE items SET first_seen = 1700000000 + 6000 * CAST(substr(shortcode, 2) AS INTEGER)")
    s.db.commit()
    print(f"generated {n:,} posts in {time.perf_counter() - t0:.1f}s "
          f"(SQLite {__import__('sqlite3').sqlite_version}, FTS5 {fts5_available()})")

    idx = Index(s)
    c = idx.rebuild()
    print(f"full build, files just written: {c['seconds'] * 1000:8.0f} ms  ({c['added']:,} posts)")
    c = idx.rebuild()
    print(f"full build, files read before:  {c['seconds'] * 1000:8.0f} ms")
    c = idx.refresh()
    print(f"refresh, nothing changed:       {c['seconds'] * 1000:8.0f} ms")
    for i in rng.sample(range(n), 100):
        store.transcript_path(f"B{i:07d}").write_text("[0:00] a fresh markov chain line\n",
                                                      encoding="utf-8")
    c = idx.refresh()
    print(f"refresh, 100 changed:           {c['seconds'] * 1000:8.0f} ms  ({c['updated']} updated)")
    size = sum(r[0] or 0 for r in s.db.execute(
        "SELECT SUM(pgsize) FROM dbstat WHERE name LIKE 'search%'")) if _has_dbstat(s) else None
    if size:
        print(f"index size:                     {size / 2**20:8.1f} MB")

    word = common[0]
    queries = [
        ("common word", word, {}),
        ("rare word", vocab[-1], {}),
        ("two words", f"{common[1]} {common[2]}", {}),
        ("phrase", '"markov chain"', {}),
        ("prefix", vocab[10][:3] + "*", {}),
        ("OR", f"{vocab[100]} OR {vocab[200]}", {}),
        ("author filter", word, {"author": handles[3]}),
        ("date filter", word, {"since": 1_720_000_000, "until": 1_730_000_000}),
        ("no match", "zzzzqx", {}),
    ]
    print("\nquery time, limit 20 with snippets, median / p95 of 50 runs:")
    for label, q, kw in queries:
        times, hits = [], []
        for _ in range(50):
            t = time.perf_counter()
            hits = idx.search(q, limit=20, **kw)
            times.append((time.perf_counter() - t) * 1000)
        times.sort()
        total = _count(idx, q, kw)
        print(f"  {label:<14} {q[:28]:<30} {statistics.median(times):6.1f} / "
              f"{times[int(len(times) * 0.95) - 1]:6.1f} ms   {total:>6,} matching posts")
    s.db.close()
    shutil.rmtree(tmp, ignore_errors=True)


def _has_dbstat(s) -> bool:
    try:
        s.db.execute("SELECT 1 FROM dbstat LIMIT 1")
        return True
    except Exception:
        return False


def _count(idx, q, kw) -> int:
    """How many posts match, counted in SQL rather than by fetching them."""
    from magpie.search import to_match

    where, args = "", []
    if "author" in kw:
        where, args = " AND d.author = ?", [kw["author"]]
    if "since" in kw:
        where += " AND d.saved_at >= ? AND d.saved_at < ?"
        args += [kw["since"], kw["until"]]
    match = to_match(q)
    return idx.db.execute(
        "SELECT COUNT(*) FROM search_fts JOIN search_docs d ON d.rowid = search_fts.rowid"
        f" WHERE search_fts MATCH ?{where}", (match, *args)).fetchone()[0] if match else 0


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 10_000)
