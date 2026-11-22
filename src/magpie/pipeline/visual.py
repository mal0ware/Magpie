"""Read what is on screen: sample frames from a video (or take a photo
post's images) and ask a local vision model, through Ollama, to copy out the
visible text and say what is shown. The result is `visual.txt` beside the
transcript. Nothing leaves the machine.

Optional by design: with no Ollama running, the pass says so once and the
rest of Magpie carries on.
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from .. import store as paths
from ..models import DONE, Item
from ..store import Store

Progress = Callable[[str], None]

DEFAULT_MODEL = "qwen3.5:9b"
OLLAMA = "http://127.0.0.1:11434"
MAX_FRAMES = 8
SCENE = 0.20  # ffmpeg scene-change score that counts as a new shot
EMPTY = "(nothing readable)"  # written when the model found nothing, so we do not ask again

PROMPT = """These are frames from one short video (or the images of one post), in order. \
Answer in exactly this form:

ON-SCREEN TEXT:
<every piece of readable text shown, copied exactly, in the order it appears, one line each. \
Include slide text, captions burned into the video, code, numbers on charts and labels. \
Do not repeat a line you already wrote. Skip watermarks and app buttons. \
If there is none, write (none).>

WHAT IS SHOWN:
<2 to 4 plain sentences on what the video shows and does: who or what is on screen, slides, \
charts, code, screen recordings, demonstrations, and what changes over time. \
Describe only what is visible.>"""


class VisionUnavailable(Exception):
    """Ollama is not running, or the model is not installed."""


def model_name(model: str | None = None) -> str:
    return model or os.environ.get("MAGPIE_VISION_MODEL") or DEFAULT_MODEL


def _run(cmd: list[str]) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, check=False,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


def sample_frames(video: Path, out: Path, want: int = MAX_FRAMES) -> list[Path]:
    """Up to `want` frames as JPEGs: the first frame of each shot, or an even
    spread when the video hardly changes (a talking head, a single slide)."""
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
          f"select='eq(n,0)+gt(scene,{SCENE})',scale=-2:720", "-vsync", "vfr",
          "-q:v", "4", str(out / "s%04d.jpg")])
    got = sorted(out.glob("s*.jpg"))
    if len(got) < 4:
        dur = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "csv=p=0", str(video)]).strip()
        try:
            seconds = float(dur)
        except ValueError:
            seconds = 0.0
        if seconds > 0:
            for f in got:
                f.unlink()
            for k in range(want):
                _run(["ffmpeg", "-v", "error", "-y", "-ss", f"{seconds * (k + 0.5) / want:.2f}",
                      "-i", str(video), "-frames:v", "1", "-vf", "scale=-2:720",
                      "-q:v", "4", str(out / f"s{k:04d}.jpg")])
            got = sorted(out.glob("s*.jpg"))
    if len(got) > want:
        step = len(got) / want
        got = [got[int(i * step)] for i in range(want)]
    return got


def shrink(images: list[Path], out: Path) -> list[Path]:
    """Copies of still images no taller or wider than 960 px. A full-size
    carousel slide costs the model several thousand tokens; seven of them
    do not fit in its context. An image ffmpeg cannot read is passed as it is."""
    small = []
    for n, src in enumerate(images):
        dst = out / f"p{n:02d}.jpg"
        _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf",
              "scale='min(960,iw)':'min(960,ih)':force_original_aspect_ratio=decrease",
              "-q:v", "4", str(dst)])
        small.append(dst if dst.is_file() and dst.stat().st_size else src)
    return small


def ask_ollama(model: str, images: list[Path], timeout: float = 600) -> str:
    body = {
        "model": model, "stream": False, "think": False,
        "options": {"temperature": 0, "num_ctx": 16384, "num_predict": 1500},
        "messages": [{"role": "user", "content": PROMPT,
                      "images": [base64.b64encode(p.read_bytes()).decode() for p in images]}],
    }
    req = urllib.request.Request(f"{OLLAMA}/api/chat", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)["message"]["content"]
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:200]
        if e.code == 404:
            raise VisionUnavailable(
                f"the vision model {model} is not installed; run `ollama pull {model}`") from e
        raise RuntimeError(f"Ollama answered HTTP {e.code}: {detail}") from e
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        raise VisionUnavailable(
            "Ollama is not running, so on-screen text was skipped. Install it from "
            f"ollama.com and run `ollama pull {model}` to turn this on.") from e


_KEY = re.compile(r"[^a-z0-9]+")


def tidy(answer: str) -> str:
    """Drop lines the model repeated across frames (small models love to),
    and normalise the two headings. Returns "" when nothing useful came back."""
    text, shown, seen = [], [], set()
    part = text
    for raw in answer.replace("\r", "").split("\n"):
        line = raw.strip()
        upper = line.upper().strip("*# ")
        if upper.startswith("ON-SCREEN TEXT"):
            part = text
            continue
        if upper.startswith("WHAT IS SHOWN"):
            part = shown
            continue
        if not line or line.lower() in ("(none)", "none", "(none).", "none."):
            continue
        if part is text:
            key = _KEY.sub("", line.lower())
            if not key or key in seen:
                continue
            seen.add(key)
        part.append(line)
    out = []
    if text:
        out.append("ON-SCREEN TEXT:\n" + "\n".join(text))
    if shown:
        out.append("WHAT IS SHOWN:\n" + " ".join(shown))
    return "\n\n".join(out)


def images_for(item: Item, workdir: Path) -> list[Path]:
    """The pictures to show the model for one item."""
    sc = item.shortcode
    video = paths.video_path(sc)
    slides = paths.slide_paths(sc)
    if item.media_status == DONE and video.is_file():
        frames = sample_frames(video, workdir)
        if slides:  # a carousel with one video among photos: some of each
            return frames[:MAX_FRAMES // 2] + shrink(slides[:MAX_FRAMES // 2 + 1], workdir)
        return frames
    if slides:
        return shrink(slides[:MAX_FRAMES + 2], workdir)
    thumb = paths.thumb_path(sc)
    if item.kind in ("image", "carousel") and thumb.is_file() and thumb.stat().st_size:
        return shrink([thumb], workdir)
    return []


def look_item(item: Item, model: str,
              ask: Callable[[str, list[Path]], str] = ask_ollama) -> str:
    """Write visual.txt for one item. Returns "done", "none" (nothing to look
    at yet) or raises."""
    with tempfile.TemporaryDirectory(prefix="magpie-frames-") as tmp:
        images = images_for(item, Path(tmp))
        if not images:
            return "none"
        try:
            answer = tidy(ask(model, images))
        except RuntimeError as e:
            if "context size" not in str(e) or len(images) < 2:
                raise
            # Too much for one question: ask about each half and join the answers.
            half = len(images) // 2
            answer = tidy(ask(model, images[:half]) + "\n" + ask(model, images[half:]))
    paths.visual_path(item.shortcode).write_text((answer or EMPTY) + "\n", encoding="utf-8")
    return "done"


def _wanted(store: Store, last: int | None, redo: bool,
            shortcodes: list[str] | None) -> list[Item]:
    if shortcodes:
        found = (store.get(c) for c in dict.fromkeys(shortcodes))
        pool = [i for i in found if i and not i.hidden]
    else:
        pool = store.recent(last) if last else store.recent(-1)
    return [i for i in pool if redo or not paths.visual_path(i.shortcode).is_file()]


def look_pending(store: Store, last: int | None = None, *, model: str | None = None,
                 redo: bool = False, progress: Progress | None = None,
                 shortcodes: list[str] | None = None,
                 ask: Callable[[str, list[Path]], str] = ask_ollama) -> dict:
    """Read the screen of every item that has media and no visual.txt yet.

    Same `last` meaning as `fetch_pending`; `redo` looks again at items already
    done. One failed item never stops the batch, but a missing Ollama or model
    does: the rest would fail the same way.
    Returns {"done", "none", "failed", "total", "skipped": reason or ""}.
    """
    say = progress or (lambda _msg: None)
    items = _wanted(store, last, redo, shortcodes)
    counts = {"done": 0, "none": 0, "failed": 0, "total": len(items), "skipped": ""}
    name = model_name(model)
    for n, item in enumerate(items, 1):
        t0 = time.perf_counter()
        try:
            status = look_item(item, name, ask)
        except VisionUnavailable as e:
            counts["skipped"] = str(e)
            say(str(e))
            break
        except Exception as e:  # noqa: BLE001 - one bad item must not stop the batch
            counts["failed"] += 1
            say(f"[{n}/{len(items)}] look {item.shortcode}: FAILED {type(e).__name__}: {e}"[:200])
            continue
        counts[status] += 1
        if status == "done":
            say(f"[{n}/{len(items)}] look {item.shortcode}: done "
                f"({time.perf_counter() - t0:.1f}s)")
    return counts
