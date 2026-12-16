import json
import os
import time

import pytest
from starlette.testclient import TestClient

from magpie import cli, store
from magpie.models import Item
from magpie.search import (CLOSE, OPEN, Index, SearchError, fts5_available, normalize,
                           plain_terms, to_match)
from magpie.web.app import create_app

needs_fts5 = pytest.mark.skipif(not fts5_available(), reason="this SQLite has no FTS5")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("MAGPIE_HOME", str(tmp_path))
    return tmp_path


def _post(code, author="someone", caption="", transcript=None, onscreen=None, taken_at=None):
    return dict(code=code, author=author, caption=caption, transcript=transcript,
                onscreen=onscreen, taken_at=taken_at)


def _seed(s, posts):
    """posts newest-saved first, like a sync."""
    s.add_listing([Item(shortcode=p["code"], url=f"https://www.instagram.com/reel/{p['code']}/",
                        author=p["author"], caption=p["caption"], taken_at=p["taken_at"])
                   for p in posts])
    for p in posts:
        _write(p["code"], transcript=p["transcript"], onscreen=p["onscreen"])


def _write(code, transcript=None, onscreen=None):
    if transcript is not None:
        store.transcript_path(code).write_text(
            "".join(f"[0:{n * 4:02d}] {line}\n" for n, line in enumerate(transcript.split("\n"))),
            encoding="utf-8")
    if onscreen is not None:
        store.visual_path(code).write_text(
            f"ON-SCREEN TEXT:\n{onscreen}\n\nWHAT IS SHOWN:\nA person talks to the camera.\n",
            encoding="utf-8")


FIXTURES = [
    _post("aaa", "chalkboard_dan", "Markov chains, part 57 #math",
          transcript="today we build a markov chain\nthe transition matrix holds the odds",
          onscreen="P = np.array([[0.9, 0.1], [0.2, 0.8]])", taken_at=1_700_000_000),
    _post("bbb", "pasta_lab", "Weeknight carbonara, no cream",
          transcript="crack three eggs into the bowl\nlots of pecorino",
          taken_at=1_710_000_000),
    _post("ccc", "chalkboard_dan", "Chain rule in five minutes",
          transcript="the chain rule says differentiate the outside first"),
    _post("ddd", "transit_nerd", "Night bus routes of Lisbon",
          onscreen="Route 202 Cais do Sodré"),
]


@pytest.fixture
def index(home):
    s = store.Store()
    _seed(s, FIXTURES)
    idx = Index(s)
    idx.refresh()
    yield idx
    s.db.close()


def codes(hits):
    return [h.shortcode for h in hits]


@needs_fts5
def test_phrase_query_needs_the_words_together(index):
    assert codes(index.search('"markov chain"')) == ["aaa"]
    # Both words appear in aaa and ccc, but only aaa has them side by side.
    assert set(codes(index.search("chain rule"))) == {"ccc"}
    assert codes(index.search('"rule chain"')) == []


@needs_fts5
def test_prefix_query(index):
    assert set(codes(index.search("transit*"))) == {"aaa", "ddd"}  # transition, transit_nerd
    assert codes(index.search("carbo*")) == ["bbb"]
    assert codes(index.search('"markov ch"*')) == ["aaa"]


@needs_fts5
def test_snippet_marks_the_hit_and_names_the_field(index):
    [hit] = index.search("pecorino")
    assert hit.fields == ["transcript"]
    assert f"{OPEN}pecorino{CLOSE}" in hit.snippets["transcript"]
    assert "[0:" not in hit.snippets["transcript"]  # timestamps are not indexed
    [hit] = index.search("np.array")
    assert hit.fields == ["onscreen"]
    [hit] = index.search("carbonara")
    assert hit.fields == ["caption"]


@needs_fts5
def test_caption_hit_outranks_transcript_hit(home):
    s = store.Store()
    _seed(s, [
        _post("talk", caption="a recipe video", transcript="you need a dutch oven for this bread"),
        _post("cap", caption="dutch oven bread", transcript="you need flour water and salt today"),
    ])
    idx = Index(s)
    idx.refresh()
    hits = idx.search("dutch oven")
    assert codes(hits) == ["cap", "talk"]
    assert hits[0].fields == ["caption"] and hits[1].fields == ["transcript"]
    assert hits[0].score < hits[1].score
    # A longer transcript that mentions it twice in passing still ranks
    # below a caption that names it.
    filler = "so then you fold the dough and wait for an hour or so before shaping it\n"
    _seed(s, [_post("loud", caption="more", transcript=(
        filler * 3 + "preheat the dutch oven\n" + filler * 3 + "lid back on the dutch oven"))])
    idx.refresh()
    assert codes(idx.search("dutch oven"))[0] == "cap"
    s.db.close()


@needs_fts5
def test_author_and_date_filters(index):
    assert set(codes(index.search("chain"))) == {"aaa", "ccc"}
    assert set(codes(index.search("chain", author="@Chalkboard_Dan"))) == {"aaa", "ccc"}
    assert codes(index.search("chain", author="pasta_lab")) == []
    # the handle itself is searchable
    assert codes(index.search("pasta_lab")) == ["bbb"]
    # posted dates
    assert codes(index.search("the", posted_since=1_705_000_000)) == ["bbb"]
    assert codes(index.search("the", posted_until=1_705_000_000)) == ["aaa"]
    # save dates: first_seen is "now" for all of them
    now = time.time()
    assert len(index.search("the", since=now - 3600)) == 3
    assert index.search("the", until=now - 3600) == []


@needs_fts5
def test_incremental_refresh_only_touches_what_changed(index):
    s = index.store
    c = index.refresh()
    assert (c["added"], c["updated"], c["removed"], c["unchanged"]) == (0, 0, 0, 4)
    # a transcript arrives for a post that had none
    _write("ddd", transcript="the night bus leaves at one")
    c = index.refresh()
    assert (c["added"], c["updated"], c["unchanged"]) == (0, 1, 3)
    assert codes(index.search("night bus")) == ["ddd"]
    # a new save
    _seed(s, [_post("eee", caption="sourdough starter day one")])
    c = index.refresh()
    assert (c["added"], c["updated"]) == (1, 0)
    assert codes(index.search("sourdough")) == ["eee"]
    # a re-listing changes a caption; the old words go away
    again = Item(shortcode="bbb", url="https://www.instagram.com/reel/bbb/", caption="Cacio e pepe")
    s.add_listing([again])
    assert index.refresh()["updated"] == 1
    assert codes(index.search("carbonara")) == []
    assert codes(index.search("cacio")) == ["bbb"]
    # a post taken out of the roll leaves the index
    s.hide("aaa")
    assert index.refresh()["removed"] == 1
    assert codes(index.search("markov")) == []
    assert s.db.execute("SELECT COUNT(*) FROM search_docs").fetchone()[0] == 4


@needs_fts5
def test_rewritten_file_with_same_size_is_noticed(index):
    path = store.transcript_path("bbb")
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("eggs", "eels"), encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    assert index.refresh()["updated"] == 1
    assert codes(index.search("eels")) == ["bbb"]


@needs_fts5
def test_rebuild_from_scratch(index):
    db = index.db
    # Wreck the index behind its back: the external content and FTS disagree.
    db.execute("DROP TRIGGER search_docs_au")
    db.execute("UPDATE search_docs SET caption = 'nothing here' WHERE shortcode = 'bbb'")
    db.commit()
    c = index.rebuild()
    assert c["added"] == 4 and c["updated"] == 0
    assert codes(index.search("carbonara")) == ["bbb"]
    db.execute("INSERT INTO search_fts(search_fts) VALUES ('integrity-check')")
    assert index.refresh()["unchanged"] == 4


@needs_fts5
def test_unicode_and_emoji(home):
    s = store.Store()
    _seed(s, [
        _post("uni", "café_crème", "Crème brûlée at the café 🔥🔥 so good",
              transcript="Привет, это рецепт\nthe naïve way burns it"),
        _post("emo", caption="morning run🏃‍♀️ then coffee ☕"),
        _post("jp", caption="東京 ラーメン 散歩"),
    ])
    idx = Index(s)
    idx.refresh()
    assert codes(idx.search("creme brulee")) == ["uni"]  # accents fold away
    assert codes(idx.search("brûlée")) == ["uni"]
    assert codes(idx.search("рецепт")) == ["uni"]
    assert codes(idx.search("NAIVE")) == ["uni"]
    assert codes(idx.search("café_crème")) == ["uni"]  # handle with an accent
    assert codes(idx.search("🔥")) == ["uni"]
    [hit] = idx.search("☕")
    assert hit.shortcode == "emo" and f"{OPEN}☕{CLOSE}" in hit.snippets["caption"]
    assert codes(idx.search("🏃")) == ["emo"]  # glued to a word, joined with ZWJ
    assert codes(idx.search("run")) == ["emo"]
    assert codes(idx.search("ラーメン")) == ["jp"]
    s.db.close()


@needs_fts5
def test_empty_results_and_odd_queries(index):
    assert index.search("zeppelin") == []
    assert index.search("") == []
    assert index.search("   ") == []
    assert index.search('!!! "" ???') == []
    assert index.search("OR NOT") == []  # operators alone: nothing to look for
    # punctuation never turns into FTS5 syntax
    assert index.search('c++ (AND "unbalanced') == []
    assert codes(index.search("eggs OR pecorino")) == ["bbb"]
    assert codes(index.search("chain NOT rule")) == ["aaa"]


def test_to_match():
    assert to_match('markov "transition matrix" trans*') == \
        '"markov" "transition matrix" "trans"*'
    assert to_match("a OR b NOT c") == '"a" OR "b" NOT "c"'
    assert to_match("hello AND NOT x") == '"hello" NOT "x"'
    assert to_match('say "hi"') == '"say" "hi"'
    assert to_match("fire🔥") == '"fire 🔥"'
    assert normalize("a🔥🔥b") == "a 🔥 🔥 b"


def test_fallback_without_fts5(home):
    s = store.Store()
    _seed(s, FIXTURES)
    idx = Index(s, fts5=False)
    c = idx.refresh()
    assert c["added"] == 4
    hits = idx.search("markov chain")
    assert codes(hits) == ["aaa"]
    assert OPEN in hits[0].snippets["caption"]
    assert set(codes(idx.search("chain"))) == {"aaa", "ccc"}
    assert codes(idx.search("chain", author="pasta_lab")) == []
    assert idx.search("zeppelin") == []
    s.db.close()
    if fts5_available():
        # switching back builds the FTS5 index
        s = store.Store()
        idx = Index(s)
        idx.refresh()
        assert codes(idx.search('"markov chain"')) == ["aaa"]
        s.db.close()


@needs_fts5
def test_cli(index, capsys):
    index.store.db.close()
    assert cli.main(["search", "markov", "chain"]) == 0
    out = capsys.readouterr().out
    assert "1 match for 'markov chain'" in out
    assert "@chalkboard_dan" in out and "https://www.instagram.com/reel/aaa/" in out
    assert "caption:" in out and "[Markov] [chains]" in out
    assert cli.main(["search", "zeppelin"]) == 1
    assert "no matches" in capsys.readouterr().out
    assert cli.main(["search", "chain", "--author", "transit_nerd"]) == 1
    capsys.readouterr()
    assert cli.main(["search", "--json", "pecorino"]) == 0
    [row] = json.loads(capsys.readouterr().out)
    assert row["shortcode"] == "bbb" and row["fields"] == ["transcript"]
    assert "[pecorino]" in row["snippets"]["transcript"]
    assert cli.main(["search", "--since", "yesterday", "x"]) == 2
    assert cli.main(["search", "--rebuild"]) == 0
    assert "index rebuilt: 4 posts" in capsys.readouterr().err


@needs_fts5
def test_web_endpoint(index):
    index.store.db.close()
    client = TestClient(create_app())
    r = client.get("/api/search", params={"q": "np.array"}).json()
    [hit] = r["results"]
    assert hit["shortcode"] == "aaa" and hit["fields"] == ["onscreen"]
    assert "<mark>" in hit["snippets"]["onscreen"] and "video_url" not in hit
    # snippet text is escaped before it is marked
    s = store.Store()
    _seed(s, [_post("xss", caption="<script>alert(1)</script> tasty")])
    s.db.close()
    [hit] = client.get("/api/search", params={"q": "tasty"}).json()["results"]
    assert "<script>" not in hit["snippets"]["caption"]
    assert client.get("/api/search", params={"q": "zeppelin"}).json()["results"] == []
    assert client.get("/api/search", params={"q": "chain", "author": "pasta_lab"}).json()["results"] == []
    assert client.get("/api/search", params={"q": "x", "since": "soon"}).status_code == 400


@pytest.mark.parametrize("query", [
    "NOT hello", "AND hello", "OR hello", "hello AND", "hello NOT",
    "hello OR NOT x", "hello OR OR x", "hello NOT NOT x", "hello NOT AND x",
    "hello AND OR x", "hello NOT !!!",
])
def test_operators_that_cannot_be_searched_are_refused(query):
    with pytest.raises(SearchError):
        to_match(query)


@needs_fts5
def test_and_not_keeps_its_meaning(index):
    assert codes(index.search("chain AND NOT rule")) == ["aaa"]
    assert codes(index.search("chain NOT rule")) == ["aaa"]
    with pytest.raises(SearchError, match="start with NOT"):
        index.search("NOT rule")


def test_fallback_operators(home):
    assert plain_terms("chain AND NOT rule") == (["chain"], ["rule"])
    with pytest.raises(SearchError, match="OR needs"):
        plain_terms("a OR b")
    s = store.Store()
    _seed(s, FIXTURES)
    idx = Index(s, fts5=False)
    idx.refresh()
    assert codes(idx.search("chain NOT rule")) == ["aaa"]
    s.db.close()


@needs_fts5
def test_cli_refuses_a_leading_not(index, capsys):
    index.store.db.close()
    assert cli.main(["search", "NOT", "chain"]) == 2
    assert "start with NOT" in capsys.readouterr().err
    client = TestClient(create_app())
    assert client.get("/api/search", params={"q": "NOT chain"}).status_code == 400


@needs_fts5
def test_two_refreshes_racing(home):
    """The CLI and the page refreshing at once must not both insert a post."""
    import threading

    s = store.Store()
    _seed(s, [_post(f"p{n:03d}", caption=f"post number {n}") for n in range(300)])
    s.db.close()
    go, errors, counts = threading.Barrier(2), [], []

    def run():
        try:
            st = store.Store()
            idx = Index(st)
            go.wait()
            counts.append(idx.refresh())
            st.db.close()
        except Exception as e:  # noqa: BLE001 - reported below
            errors.append(e)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert sorted(c["added"] for c in counts) == [0, 300]
    s = store.Store()
    assert s.db.execute("SELECT COUNT(*) FROM search_docs").fetchone()[0] == 300
    s.db.execute("INSERT INTO search_fts(search_fts) VALUES ('integrity-check')")
    s.db.close()


@needs_fts5
def test_opening_a_current_index_writes_nothing(index):
    db = index.db
    before = db.total_changes
    Index(index.store)
    assert db.total_changes == before and not db.in_transaction
