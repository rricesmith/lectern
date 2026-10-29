"""The block editor's and the tracked changes' pure parts (modules/reviewer/static/edit.js),
and the text layer with marks painted, under Node."""
from pathlib import Path

from jsharness import run_node
from test_web_reviewer import FAKE_DOM

DRIVER = """
import fs from "node:fs";
import { buttonPlace, draftKey, editablePids, heldNote, linesLabel, saveBody, unchanged }
  from "./modules/reviewer/edit.js";
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
process.stdout.write(JSON.stringify({
  notes: input.notes.map(heldNote),
  editable: input.items.map((item) => [...editablePids(item)]),
  key: draftKey((name) => "lectern:A study:" + name, "reviewer/02", "02-p3"),
  unchanged: input.unchanged.map(([before, text]) => unchanged(before, text)),
  body: saveBody("02", "02-p2", input.src, "Line one,\\r\\nline two changed."),
  labels: input.labels.map(linesLabel),
  places: input.places.map(([block, column, pane, width]) =>
    buttonPlace(block, column, pane, width)),
}));
"""

SRC = {"path": "docs/02-methods.md", "line_start": 5, "line_end": 6,
       "text": "Line one,\nline two.", "shared_with": []}


def test_edit_helpers(tmp_path: Path):
    lines = {"line_start": 3, "line_end": 4}
    out = run_node(tmp_path, DRIVER, {
        "notes": [[], ["02-p13"], ["02-p13", "02-fig2"], ["03-p4", "03-p5", "03-tab1"]],
        "items": [
            {"editable": True, "blocks": [
                {"pid": "a-p1", "source": dict(lines, path="a.md")},
                {"pid": "a-p2", "source": {"path": "a.md", "line_start": None,
                                           "line_end": None}},
                {"pid": "a-p3"},
                {"pid": "a-fig1", "source": dict(lines, path="a.md")}]},
            {"editable": False, "blocks": [{"pid": "b-p1", "source": dict(lines, path="b")}]},
            {"blocks": [{"pid": "c-p1", "source": dict(lines, path="c")}]},
        ],
        "unchanged": [["a\nb", "a\r\nb"], ["a\nb", "a\nb "], ["", ""], ["a", "a\n"]],
        "src": SRC,
        "labels": [SRC, dict(SRC, line_end=5), dict(SRC, path="chapters/method.tex",
                                                   line_start=24, line_end=27)],
        "places": [
            # a wide pane: right of the text column
            [{"left": 100, "right": 700, "top": 300}, {"left": 100, "right": 700, "top": 0},
             {"left": 90, "right": 1000, "top": 50}, 60],
            # a narrow pane: inside the block's top right corner
            [{"left": 100, "right": 700, "top": 300}, {"left": 100, "right": 700, "top": 0},
             {"left": 90, "right": 720, "top": 50}, 60],
            # a block whose top has scrolled above the pane: the button stays in the pane
            [{"left": 100, "right": 700, "top": 10}, {"left": 100, "right": 700, "top": 0},
             {"left": 90, "right": 1000, "top": 50}, 60],
        ],
    })
    assert out["notes"] == [
        None, "These lines also hold ¶13.",
        "These lines also hold ¶13 and the caption of Figure 2.",
        "These lines also hold ¶4, ¶5 and the caption of Table 1."]
    assert out["editable"] == [["a-p1", "a-fig1"], [], []]
    assert out["key"] == "lectern:A study:edit:reviewer/02:02-p3"
    assert out["unchanged"] == [True, False, True, False]
    assert out["body"] == {"item": "02", "pid": "02-p2", "path": "docs/02-methods.md",
                           "line_start": 5, "line_end": 6, "before": "Line one,\nline two.",
                           "after": "Line one,\nline two changed."}
    assert out["labels"] == ["docs/02-methods.md, lines 5–6", "docs/02-methods.md, line 5",
                             "chapters/method.tex, lines 24–27"]
    assert out["places"] == [{"left": 708, "top": 300}, {"left": 636, "top": 300},
                             {"left": 708, "top": 50}]


MARKS = """
import fs from "node:fs";
import { cardLook, marksPlan, mathChanged, openByBlock } from "./modules/reviewer/edit.js";
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
process.stdout.write(JSON.stringify({
  plans: input.plans.map(([before, now]) => marksPlan(before, now)),
  open: [...openByBlock(input.edits).entries()].map(([pid, list]) => [pid, list.map((e) => e.n)]),
  math: input.math.map(([tex, before]) => mathChanged(tex, before)),
  looks: input.looks.map(cardLook),
}));
"""


def edit(n, effective, pid="02-p2", status="block", **extra):
    return dict({"n": n, "effective": effective, "note": None, "noted": False,
                 "now": None if pid is None else {"pid": pid, "status": status}}, **extra)


def test_marks_plans_open_edits_and_card_looks(tmp_path: Path):
    out = run_node(tmp_path, MARKS, {
        "plans": [["The quick brown fox", "The slow brown fox jumps"],
                  ["Same words.", "Same words."], ["", ""],
                  ["Gone entirely", ""]],
        "edits": [edit(3, "unreviewed"), edit(1, "flagged"), edit(2, "accepted"),
                  edit(4, "unreviewed", pid="02-p5"), edit(5, "unreviewed", pid=None),
                  edit(6, "unreviewed", pid="02-p6", status="approximate"),
                  edit(7, "reviewed", pid="02-p7"), edit(8, "reverted", pid="02-p8")],
        "math": [["x_0", ["x_0", "y"]], ["x_1", ["x_0"]], ["x_0", []]],
        "looks": [edit(1, "unreviewed"), edit(2, "flagged"), edit(3, "accepted"),
                  edit(4, "accepted", note="Fixed a typo."),
                  edit(5, "accepted", note="Fixed a typo.", noted=True),
                  edit(6, "reverted"), edit(7, "reviewed")],
    })
    assert out["plans"] == [
        {"ranges": [[4, 8], [18, 24]], "deletions": [[4, "quick"]]},
        {"ranges": [], "deletions": []}, {"ranges": [], "deletions": []},
        {"ranges": [], "deletions": [[0, "Gone entirely"]]}]
    # Open edits only (unreviewed, flagged), on a block found confidently, oldest first.
    assert out["open"] == [["02-p2", [1, 3]], ["02-p5", [4]]]
    assert out["math"] == [False, True, True]
    looks = [(look["chip"], look["closed"], look["revert"], look["unread"])
             for look in out["looks"]]
    assert looks == [("unreviewed", False, True, False), ("flagged", False, False, False),
                     ("accepted", True, False, False), ("accepted", False, False, True),
                     ("accepted", True, False, False), ("reverted", True, False, False),
                     ("reviewed", True, False, False)]


TEXT_LAYER = FAKE_DOM + """
import fs from "node:fs";
const { blockText } = await import("./web/text.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
process.stdout.write(JSON.stringify(input.blocks.map((json) => blockText(build(json, null)).text)));
"""


def t(text):
    return {"text": text}


def el(tag, cls, *children):
    return {"tag": tag, "attrs": {"class": cls} if cls else {}, "children": list(children)}


def test_the_text_layer_reads_marked_blocks_as_unmarked(tmp_path: Path):
    plain = el("p", None, t("The slow brown fox jumps over "), el("em", None, t("it")), t("."))
    marked = el("p", None, t("The "), el("del", "tc-del", t("quick")),
                el("ins", "tc-ins", t("slow")), t(" brown fox"),
                el("ins", "tc-ins", t(" jumps over ")), el("em", None, t("it")), t("."))
    deleted_math = el("p", None, t("Before "), el("del", "tc-del", t("old words ")),
                      el("span", "math", t("x_0")), t(" after."))
    texts = run_node(tmp_path, TEXT_LAYER, {"blocks": [plain, marked, deleted_math]})
    assert texts[0] == texts[1] == "The slow brown fox jumps over it."
    assert texts[2] == "Before  after."
