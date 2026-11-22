"""The comments worth keeping for a post: what the creator added, and what
other people liked most. Read through the browser extension, one request per
post, spaced out like a sync, and stopping at the first sign of trouble.
"""

from __future__ import annotations

import json
import random
import time
from collections.abc import Callable

from .. import store as paths
from ..models import Item
from ..store import Store
from . import bridge, feed

DELAY = (2.5, 5.0)  # seconds between posts
KEEP = 8  # comments kept per post
MAX_CHARS = 500
PER_RUN = 150  # posts per run at most, to stay unremarkable


def media_id(shortcode: str) -> str:
    from ..manage import media_id as _id  # one definition of the shortcode maths

    return _id(shortcode)


def pick(body: dict, author: str) -> list[dict]:
    """Choose from a comments reply: the creator's own comments first (they
    often hold the link or the correction), then the most liked."""
    rows = []
    for c in body.get("comments") or []:
        text = " ".join(str(c.get("text") or "").split())
        user = (c.get("user") or {}).get("username") or ""
        if not text or not user:
            continue
        if user != author and len(text.split()) < 3:
            continue  # "MARKOV", "🔥🔥", "link pls": replies to a comment-for-the-link prompt
        rows.append({
            "user": user,
            "text": text[:MAX_CHARS],
            "likes": int(c.get("comment_like_count") or 0),
            "by_author": bool(author) and user == author,
        })
    rows.sort(key=lambda r: (not r["by_author"], -r["likes"]))
    return rows[:KEEP]


class CommentsStopped(Exception):
    """Instagram, or the bridge, answered with something other than success."""


def fetch_comments(store: Store, last: int | None = None, *,
                   shortcodes: list[str] | None = None, redo: bool = False,
                   request: Callable[[str, dict], dict] | None = None,
                   sleep: Callable[[float], None] = time.sleep,
                   progress: Callable[[str], None] | None = None) -> dict:
    """Save comments.json for posts that have none yet. Returns
    {"done", "total", "left", "stopped": reason or ""}. Never raises for
    Instagram or bridge trouble."""
    say = progress or (lambda _msg: None)
    if shortcodes:
        found = (store.get(c) for c in dict.fromkeys(shortcodes))
        pool: list[Item] = [i for i in found if i and not i.hidden]
    else:
        pool = store.recent(last) if last else store.recent(-1)
    todo = [i for i in pool if redo or not paths.comments_path(i.shortcode).is_file()]
    batch = todo[:PER_RUN]
    out = {"done": 0, "total": len(batch), "left": len(todo) - len(batch), "stopped": ""}
    if not batch:
        return out
    try:
        if request is None:
            if not bridge.ensure_daemon().get("extension_connected", True):
                say("Waiting for the browser extension to connect (up to 40 s)...")
            request = bridge.request
    except bridge.BridgeDown as e:
        out["stopped"] = str(e)
        return out
    for n, item in enumerate(batch, 1):
        try:
            reply = request("comments", {"media_id": media_id(item.shortcode)})
            if not reply.get("ok") and "unknown action" in str(reply.get("error")):
                raise CommentsStopped(
                    "The browser extension is an older version. Open the extensions page, "
                    "press the reload arrow on Magpie Bridge, and try again.")
            if not reply.get("ok"):
                raise CommentsStopped(str(reply.get("error") or "the bridge gave no answer"))
            data = reply.get("data") or {}
            body = data.get("body") if isinstance(data.get("body"), dict) else {}
            if data.get("status") == 200 and body.get("comments_disabled"):
                body = {"comments": []}
            else:
                feed.read_reply(reply)  # raises on rate limit, login, checkpoint, non-200
        except CommentsStopped as e:
            out["stopped"] = str(e)
            break
        except Exception as e:  # noqa: BLE001 - SourceStop and anything unexpected
            out["stopped"] = f"Stopped at {item.shortcode}: {e}"
            break
        kept = pick(body, item.author)
        paths.comments_path(item.shortcode).write_text(
            json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
        out["done"] += 1
        if n % 10 == 0 or n == len(batch):
            say(f"comments: {n} of {len(batch)}")
        if n < len(batch):
            sleep(random.uniform(*DELAY))
    if out["stopped"]:
        say(out["stopped"])
    return out
