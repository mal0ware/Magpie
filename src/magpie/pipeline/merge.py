"""Banner format for pasting transcripts into an LLM. See docs/PLAN.md.

Track C imports `format_item` and `format_many`; keep the names.
"""

import json

from .. import store
from ..models import FAILED, NONE, Item

RULE = "=" * 80


def format_timestamp(seconds: float) -> str:
    """`[m:ss]`, minutes unbounded."""
    s = max(0, int(seconds))
    return f"[{s // 60}:{s % 60:02d}]"


def _body(item: Item) -> str:
    if item.transcript_status == NONE:
        return "(no speech)"
    path = store.transcript_path(item.shortcode)
    text = path.read_text(encoding="utf-8").strip() if path.exists() else ""
    if text:
        return text
    if FAILED in (item.media_status, item.transcript_status):
        return "(download failed)" if item.media_status == FAILED else "(transcription failed)"
    return "(no transcript yet)"


def visual_text(shortcode: str) -> str:
    """What the vision pass read off the screen, or "" if it has not run or
    found nothing."""
    path = store.visual_path(shortcode)
    text = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
    return "" if text.startswith("(nothing readable)") else text


def comments(shortcode: str) -> list[dict]:
    path = store.comments_path(shortcode)
    try:
        rows = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    except ValueError:
        return []
    return [r for r in rows if isinstance(r, dict) and r.get("text")]


def comments_text(shortcode: str) -> str:
    lines = []
    for r in comments(shortcode):
        who = "creator" if r.get("by_author") else f"{r.get('likes', 0)} likes"
        lines.append(f"- @{r.get('user', '?')} ({who}): {r['text']}")
    return "\n".join(lines)


def format_item(item: Item) -> str:
    """One banner, then what was read off the screen, the comments worth
    keeping, and the transcript. A post with only a transcript keeps the plain
    ytmerge shape: banner, blank line, transcript. No trailing newline."""
    parts = []
    seen = visual_text(item.shortcode)
    if seen:
        parts.append(seen)
    said = comments_text(item.shortcode)
    if said:
        parts.append("COMMENTS:\n" + said)
    body = _body(item)
    parts.append(f"TRANSCRIPT:\n{body}" if parts else body)
    return "\n".join([
        RULE,
        f"CREATOR: @{item.author}" if item.author else "CREATOR: (unknown)",
        f"URL:     {item.url}",
        f"CAPTION: {(item.caption or '').strip()}".rstrip(),
        RULE,
        "",
        "\n\n".join(parts),
    ])


def format_many(items: list[Item]) -> str:
    """Items in the order given, separated by a blank line."""
    if not items:
        return ""
    return "\n\n".join(format_item(i) for i in items) + "\n"
