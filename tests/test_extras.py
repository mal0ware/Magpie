"""On-screen text, carousel slides, comments, and how they reach the merged text."""

import json

import pytest

from magpie.models import DONE, NONE, Item
from magpie.pipeline import fetch, merge, visual
from magpie.sources import comments, feed
from magpie.store import (Store, comments_path, slide_path, slide_paths, thumb_path,
                          transcript_path, video_path, visual_path)
from magpie.web import seams


@pytest.fixture
def lib(tmp_path, monkeypatch):
    monkeypatch.setenv("MAGPIE_HOME", str(tmp_path))
    s = Store()
    s.add_listing([
        Item(shortcode="vid", url="https://www.instagram.com/reel/vid/", author="maker",
             caption="cap"),
        Item(shortcode="pic", url="https://www.instagram.com/p/pic/", kind="carousel",
             author="maker", images=json.dumps(["https://cdn/1.jpg", "https://cdn/2.jpg"])),
        Item(shortcode="new", url="https://www.instagram.com/reel/new/"),
    ])
    video_path("vid").write_bytes(b"v")
    s.set_media("vid", DONE)
    transcript_path("vid").write_text("[0:00] hello", encoding="utf-8")
    s.set_transcript("vid", DONE)
    s.set_media("pic", NONE)
    s.set_transcript("pic", NONE)
    return s


# -- the vision answer ------------------------------------------------------------

def test_tidy_drops_repeats_and_keeps_both_parts():
    raw = ("ON-SCREEN TEXT:\nSlide One\nslide one!\nP = np.array([[0.9, 0.1]])\n\nSlide One\n"
           "**WHAT IS SHOWN:**\nA person talks.\nThen a chart appears.")
    assert visual.tidy(raw) == ("ON-SCREEN TEXT:\nSlide One\nP = np.array([[0.9, 0.1]])\n\n"
                                "WHAT IS SHOWN:\nA person talks. Then a chart appears.")
    assert visual.tidy("ON-SCREEN TEXT:\n(none)\n\nWHAT IS SHOWN:\nA dog runs.") == \
        "WHAT IS SHOWN:\nA dog runs."
    assert visual.tidy("ON-SCREEN TEXT:\n(none)\nWHAT IS SHOWN:\n") == ""


def test_look_reads_videos_and_slides_and_skips_what_has_no_media(lib, monkeypatch):
    monkeypatch.setattr(visual, "sample_frames", lambda video, out, want=8: [video])
    monkeypatch.setattr(visual, "shrink", lambda images, out: images)
    slide_path("pic", 1).write_bytes(b"1")
    slide_path("pic", 2).write_bytes(b"2")
    shown = {}

    def ask(model, images):
        shown[images[0].parent.name] = [p.name for p in images]
        return "ON-SCREEN TEXT:\nBuy low\n\nWHAT IS SHOWN:\nA chart."

    c = visual.look_pending(lib, ask=ask)
    assert (c["done"], c["none"], c["failed"], c["total"]) == (2, 1, 0, 3)
    assert shown == {"vid": ["video.mp4"], "pic": ["slide-01.jpg", "slide-02.jpg"]}
    assert visual_path("vid").read_text(encoding="utf-8").startswith("ON-SCREEN TEXT:\nBuy low")
    assert not visual_path("new").exists()
    # done items are not asked about again; the one without media still is
    again = visual.look_pending(lib, ask=ask)
    assert (again["done"], again["total"]) == (0, 1)
    assert visual.look_pending(lib, redo=True, ask=ask)["done"] == 2


def test_look_stops_quietly_when_ollama_is_missing(lib, monkeypatch):
    monkeypatch.setattr(visual, "sample_frames", lambda video, out, want=8: [video])
    said = []

    def ask(model, images):
        raise visual.VisionUnavailable("Ollama is not running, so on-screen text was skipped.")

    c = visual.look_pending(lib, ask=ask, progress=said.append)
    assert c["done"] == 0 and "Ollama is not running" in c["skipped"]
    assert said == [c["skipped"]] and not visual_path("vid").exists()


def test_nothing_readable_is_remembered_but_not_printed(lib, monkeypatch):
    monkeypatch.setattr(visual, "sample_frames", lambda video, out, want=8: [video])
    visual.look_pending(lib, shortcodes=["vid"], ask=lambda m, i: "ON-SCREEN TEXT:\n(none)")
    assert visual_path("vid").is_file() and merge.visual_text("vid") == ""
    assert merge.format_item(lib.get("vid")).endswith("=\n\n[0:00] hello")  # plain shape kept


# -- carousel slides ----------------------------------------------------------------

def test_listing_keeps_every_slide_and_sync_downloads_them(lib, monkeypatch):
    def child(n):
        return {"image_versions2": {"candidates": [{"url": f"https://cdn/{n}.jpg"}]}}
    item = feed.item_from_media({"code": "car", "media_type": 8, "user": {"username": "u"},
                                 "carousel_media": [child(1), child(2), child(3)]})
    assert json.loads(item.images) == ["https://cdn/1.jpg", "https://cdn/2.jpg", "https://cdn/3.jpg"]

    got = []
    monkeypatch.setattr(fetch, "download_url",
                        lambda url, dest, timeout=60: (got.append(url), dest.write_bytes(b"j")))
    c = fetch.fetch_slides(lib)
    assert c["done"] == 1 and got == ["https://cdn/1.jpg", "https://cdn/2.jpg"]
    assert [p.name for p in slide_paths("pic")] == ["slide-01.jpg", "slide-02.jpg"]
    assert fetch.fetch_slides(lib)["total"] == 0  # already there


def test_a_failed_slide_download_leaves_no_half_set(lib, monkeypatch):
    def flaky(url, dest, timeout=60):
        if url.endswith("2.jpg"):
            raise OSError("410 Gone")
        dest.write_bytes(b"j")
    monkeypatch.setattr(fetch, "download_url", flaky)
    assert fetch.fetch_slides(lib)["failed"] == 1 and slide_paths("pic") == []


def test_relisting_refreshes_slide_links(lib):
    lib.add_listing([Item(shortcode="pic", url="u", images='["https://cdn/new.jpg"]')])
    assert lib.get("pic").images == '["https://cdn/new.jpg"]'


# -- comments -----------------------------------------------------------------------

BODY = {"status": "ok", "comments": [
    {"text": "first one here", "user": {"username": "a"}, "comment_like_count": 2},
    {"text": "the repo is\n github.com/x/y", "user": {"username": "maker"}, "comment_like_count": 0},
    {"text": "this saved me hours", "user": {"username": "b"}, "comment_like_count": 310},
    {"text": "", "user": {"username": "c"}, "comment_like_count": 999},
]}


def _ok(body):
    return {"ok": True, "data": {"status": 200, "body": body}}


def test_pick_puts_the_creator_first_then_most_liked():
    rows = comments.pick(BODY, "maker")
    assert [(r["user"], r["likes"], r["by_author"]) for r in rows] == [
        ("maker", 0, True), ("b", 310, False), ("a", 2, False)]
    assert rows[0]["text"] == "the repo is github.com/x/y"
    many = {"comments": [{"text": "word " * 300, "user": {"username": f"u{n}"},
                          "comment_like_count": n} for n in range(30)]}
    kept = comments.pick(many, "")
    assert len(kept) == comments.KEEP and len(kept[0]["text"]) == comments.MAX_CHARS


def test_comments_are_fetched_once_per_post_with_a_pause(lib):
    asked, naps = [], []

    def request(action, params):
        asked.append(action)
        return _ok(BODY)

    c = comments.fetch_comments(lib, request=request, sleep=naps.append)
    assert (c["done"], c["total"], c["left"], c["stopped"]) == (3, 3, 0, "")
    assert asked == ["comments"] * 3 and len(naps) == 2 and all(2.5 <= n <= 5 for n in naps)
    assert json.loads(comments_path("vid").read_text(encoding="utf-8"))[0]["user"] == "maker"
    assert comments.fetch_comments(lib, request=request, sleep=naps.append)["total"] == 0


@pytest.mark.parametrize("reply, said", [
    ({"ok": True, "data": {"status": 429, "body": {}}}, "rate limiting"),
    ({"ok": False, "error": "unknown action: comments"}, "reload"),
    ({"ok": False, "error": "extension is not connected"}, "not connected"),
])
def test_comments_stop_at_the_first_trouble(lib, reply, said):
    replies = [_ok(BODY), reply]
    calls = []

    def request(action, params):
        calls.append(params)
        return replies[len(calls) - 1]

    c = comments.fetch_comments(lib, request=request, sleep=lambda s: None)
    assert c["done"] == 1 and said in c["stopped"] and len(calls) == 2
    assert not comments_path("pic").exists() and not comments_path("vid").exists() or c["done"] == 1


def test_posts_with_comments_turned_off_are_not_asked_again(lib):
    off = _ok({"status": "ok", "comments_disabled": True})
    assert comments.fetch_comments(lib, shortcodes=["vid"], request=lambda a, p: off)["done"] == 1
    assert json.loads(comments_path("vid").read_text(encoding="utf-8")) == []


# -- the merged text ----------------------------------------------------------------

def test_merged_text_carries_screen_comments_and_transcript(lib):
    visual_path("vid").write_text("ON-SCREEN TEXT:\nStep 1\n\nWHAT IS SHOWN:\nA demo.\n",
                                  encoding="utf-8")
    comments_path("vid").write_text(json.dumps(comments.pick(BODY, "maker")), encoding="utf-8")
    text = merge.format_item(lib.get("vid"))
    head, body = text.split(merge.RULE + "\n\n")[-2:] if False else text.rsplit(merge.RULE, 1)
    assert "CAPTION: cap" in head
    assert body == ("\n\nON-SCREEN TEXT:\nStep 1\n\nWHAT IS SHOWN:\nA demo.\n\n"
                    "COMMENTS:\n- @maker (creator): the repo is github.com/x/y\n"
                    "- @b (310 likes): this saved me hours\n- @a (2 likes): first one here\n\n"
                    "TRANSCRIPT:\n[0:00] hello")
    # a photo post: no speech, but its slides were read
    visual_path("pic").write_text("ON-SCREEN TEXT:\nRule of 72\n", encoding="utf-8")
    assert merge.format_item(lib.get("pic")).endswith(
        "ON-SCREEN TEXT:\nRule of 72\n\nTRANSCRIPT:\n(no speech)")


def test_a_click_on_one_post_skips_the_slow_extras():
    assert seams.command("pull", {"shortcodes": ["a"]})[3:] == [
        "pull", "--no-look", "--no-comments", "--", "a"]
    assert seams.command("pull", {})[3:] == ["pull", "--all"]


def test_too_many_images_for_one_question_are_asked_in_two_halves(lib, monkeypatch):
    monkeypatch.setattr(visual, "shrink", lambda images, out: images)
    for n in (1, 2, 3, 4):
        slide_path("pic", n).write_bytes(b"s")
    asked = []

    def ask(model, images):
        asked.append(len(images))
        if len(images) == 4:
            raise RuntimeError("Ollama answered HTTP 400: exceeds the available context size")
        return f"ON-SCREEN TEXT:\nhalf {len(asked)}\nWHAT IS SHOWN:\nSlides."

    assert visual.look_pending(lib, shortcodes=["pic"], ask=ask)["done"] == 1
    assert asked == [4, 2, 2]
    text = visual_path("pic").read_text(encoding="utf-8")
    assert "half 2\nhalf 3" in text and text.count("Slides.") == 2
