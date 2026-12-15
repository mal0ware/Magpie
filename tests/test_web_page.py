"""The camera-roll page: every element the script looks up exists, and no emoji or symbol glyphs."""

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "magpie" / "web" / "static"
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
JS = (STATIC / "app.js").read_text(encoding="utf-8")
GLYPHS = re.compile(
    "[\U0001F000-\U0001FAFF☀-➿⬀-⯿⌀-⏿←-⇿■-◿⠀-⣿️✓✕]"
)


def test_every_looked_up_id_exists():
    used = set(re.findall(r'\$\("([A-Za-z0-9]+)"\)', JS))
    defined = set(re.findall(r'id="([A-Za-z0-9]+)"', HTML))
    assert used, "no element lookups found"
    assert sorted(used - defined) == []


def test_no_emoji_or_symbol_glyphs():
    for name, text in (("index.html", HTML), ("app.js", JS)):
        found = sorted({m.group(0) for m in GLYPHS.finditer(text)})
        assert found == [], f"{name}: {found}"


def test_unsave_is_set_apart_and_marked_dangerous():
    bar = HTML[HTML.index('id="selbar"'):HTML.index("</div>", HTML.index('id="selbar"'))]
    assert 'class="btn sm danger" id="unsave"' in bar
    assert bar.index('id="unsave"') > bar.index('class="divider"') > bar.index('id="clear"')


def test_actions_still_confirm():
    for name in ("free", "remove", "unsave"):
        assert f"{name}: (n) =>" in JS
    assert "confirm(ASK[name](codes.length))" in JS
