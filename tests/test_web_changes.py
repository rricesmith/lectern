"""The page's side of threads that follow their text: card notes, where an edited quote now
stands, and the diff colours."""
import re
from pathlib import Path

from jsharness import WEB, run_node

DRIVER = """
import fs from "node:fs";
import { cardNote } from "./web/threads.js";
import { changedSpan } from "./web/text.js";
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
process.stdout.write(JSON.stringify({
  notes: input.notes.map(([status, anchor]) => cardNote(status, anchor)),
  spans: input.spans.map(([anchor, current]) => changedSpan(anchor, current)),
}));
"""

LAKES = ("The lakes froze later in the warm winters, and the shallow lakes froze first in every "
         "winter of the record, which the results below make clear.")
QUOTE = "shallow lakes froze first"


def _anchor(**extra):
    start = LAKES.index(QUOTE)
    return dict({"pid": "03-p2", "quote": QUOTE, "prefix": LAKES[start - 32:start],
                 "suffix": LAKES[start + len(QUOTE):start + len(QUOTE) + 32],
                 "snapshot": LAKES}, **extra)


def test_card_notes_and_changed_spans(tmp_path: Path):
    edited = LAKES.replace("shallow", "smallest")
    seen = LAKES.replace("warm winters", "mild winters")
    out = run_node(tmp_path, DRIVER, {
        "notes": [
            ["exact", _anchor()], ["block", _anchor()], [None, {}],
            ["orphan", _anchor()], ["orphan", {"quote": "x"}],
            ["approximate", _anchor()], ["approximate", {"pid": "03-p2", "quote": ""}],
            ["approximate", {"pid": "03-p2", "quote": "", "seen": "x"}],
            ["changed", _anchor()],
        ],
        "spans": [
            [_anchor(), edited],
            [_anchor(seen=seen), seen.replace("shallow", "smallest")],
            [_anchor(), LAKES.replace(QUOTE + " ", "")],
            [_anchor(snapshot="text without the quote"), edited],
        ],
    })
    assert out["notes"] == [
        None, None, None,
        "text not found (was in ¶2)", "text not found",
        "text changed, best guess", "placed by paragraph number", "text changed, best guess",
        "commented text was edited",
    ]
    s = edited.index("smallest lakes froze first")
    assert out["spans"][0] == {"start": s, "end": s + len("smallest lakes froze first")}
    # Placed in the last-seen text, which holds the quote, and mapped from there.
    now = seen.replace("shallow", "smallest")
    s2 = now.index("smallest lakes froze first")
    assert out["spans"][1] == {"start": s2, "end": s2 + len("smallest lakes froze first")}
    assert out["spans"][2] is None          # its words all deleted
    assert out["spans"][3] is None          # nowhere to place the quote


def _hex(value):
    value = value.lstrip("#")
    return [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def _luminance(rgb):
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(fg, bg):
    a, b = sorted((_luminance(_hex(fg)), _luminance(_hex(bg))), reverse=True)
    return (a + 0.05) / (b + 0.05)


def test_diff_colours_are_readable_in_both_themes():
    css = (WEB / "theme.css").read_text(encoding="utf-8")
    blocks = re.findall(r"\{([^{}]*--diff-del-fg:[^{}]*)\}", css)
    assert len(blocks) == 3                 # light, dark by preference, dark by choice
    tokens = [dict(re.findall(r"--(diff-[a-z-]+):\s*(#[0-9a-f]{6})", b)) for b in blocks]
    assert tokens[1] == tokens[2]
    for t in tokens:
        for kind in ("del", "ins"):
            ratio = _contrast(t[f"diff-{kind}-fg"], t[f"diff-{kind}-bg"])
            assert ratio >= 4.5, (kind, t, round(ratio, 2))


def test_edit_mark_colours_are_readable_in_both_themes():
    css = (WEB / "theme.css").read_text(encoding="utf-8")
    blocks = re.findall(r"\{([^{}]*--edit-bar:[^{}]*)\}", css)
    assert len(blocks) == 3                 # light, dark by preference, dark by choice
    tokens = [dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-f]{6})", b)) for b in blocks]
    assert tokens[1] == tokens[2]
    for t in tokens:
        for ground in ("bg", "panel"):
            # The unreviewed chip's text is the bar's colour; the flagged bar is a bar only.
            assert _contrast(t["edit-bar"], t[ground]) >= 4.5, (t, ground)
            assert _contrast(t["edit-flag"], t[ground]) >= 3, (t, ground)
        # Inserted text keeps the page's ink over the insertion's ground.
        assert _contrast(t["ink"], t["diff-ins-bg"]) >= 4.5, t
