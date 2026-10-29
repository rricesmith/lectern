from pathlib import Path

from anchorcases import cases
from jsharness import WEB, run_node
from lectern.threads import anchors


DRIVER = """
import fs from "node:fs";
import * as A from "./web/anchors.js";
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const inf = (x) => (x === Infinity ? "Infinity" : x);
const out = { resolve: {}, headers: [], keys: {}, order: [] };
for (const [name, anchor, blocks] of input.cases) {
  // Twice: the second call reads the feature cache the first filled.
  A.resolveAnchor(anchor, blocks.map(([pid, text]) => ({ pid, text })));
  out.resolve[name] = A.resolveAnchor(anchor, blocks.map(([pid, text]) => ({ pid, text })));
}
out.headers = input.headers.map((a) => A.defaultHeader(a));
for (const [name, res, anchor] of input.keys) {
  const k = A.threadSortKey(res, anchor);
  out.keys[name] = [inf(k[0]), inf(k[1])];
}
const items = input.order.map(([name, res, anchor]) => ({ name, key: A.threadSortKey(res, anchor) }));
items.sort((a, b) => A.compareSortKeys(a.key, b.key));
out.order = items.map((x) => x.name);
process.stdout.write(JSON.stringify(out));
"""

HEADER_ANCHORS = [None, {"pid": "03-p12", "quote": ""},
                  {"pid": "03-p12", "quote": "the rate\n  rises"},
                  {"pid": "03-p1", "quote": "x" * 80}, {"pid": "odd", "quote": ""},
                  {"pid": "03-fig2", "quote": ""}, {"pid": "03-tab1", "quote": "a  table"},
                  {"pid": "03-fig12", "quote": "caption"}]


def test_js_mirror_is_structurally_complete():
    js = (WEB / "anchors.js").read_text(encoding="utf-8")
    for name in ("makeAnchor", "resolveAnchor", "normalizeText", "bestByContext", "features",
                 "similarity", "containment", "choose", "byQuote", "threadSortKey",
                 "compareSortKeys", "defaultHeader"):
        assert name in js
    for status in ("exact", "context", "normalized", "block", "changed", "approximate",
                   "orphan"):
        assert f'"{status}"' in js
    assert '"section"' not in js
    for name in ("HIGH", "LOW", "MARGIN"):
        num, den = getattr(anchors, name)
        assert f"export const {name} = [{num}, {den}];" in js
    for name in ("CONTEXT", "CONTEXT_AGREE", "QUOTE_ALONE"):
        assert f"export const {name} = {getattr(anchors, name)};" in js


def test_python_and_js_agree(tmp_path: Path):
    cs = [c[:3] for c in cases()]
    payload = {
        "cases": cs,
        "headers": HEADER_ANCHORS,
        "keys": [
            ["span", {"pid": "03-p12", "start": 57, "end": 80, "status": "exact"},
             {"pid": "03-p12", "quote": "x"}],
            ["moved", {"pid": "03-p3", "start": 5, "end": 9, "status": "exact"},
             {"pid": "03-p2", "quote": "x"}],
            ["relocated-block", {"pid": "03-p7", "start": 0, "end": 0, "status": "block"},
             {"pid": "03-p4", "quote": ""}],
            ["changed", {"pid": "03-p6", "start": 0, "end": 0, "status": "changed"},
             {"pid": "03-p5", "quote": "x"}],
            ["orphan", {"pid": None, "start": 0, "end": 0, "status": "orphan"},
             {"pid": "03-p9", "quote": "gone"}],
            ["block", {"pid": "03-p4", "start": 0, "end": 0, "status": "block"},
             {"pid": "03-p4", "quote": ""}],
            ["paragraph", None, {"pid": "03-p4", "quote": ""}],
            ["legacy", None, {}],
            ["odd-pid", None, {"pid": "weird"}],
        ],
        "order": [
            ["legacy-a", None, {}],
            ["p12-span57", {"pid": "03-p12", "start": 57, "end": 60, "status": "exact"},
             {"pid": "03-p12"}],
            ["p4-paragraph", None, {"pid": "03-p4", "quote": ""}],
            ["p12-span3", {"pid": "03-p12", "start": 3, "end": 6, "status": "context"},
             {"pid": "03-p12"}],
            ["p9-orphan", {"pid": None, "start": 0, "end": 0, "status": "orphan"},
             {"pid": "03-p9"}],
            ["p12-paragraph", None, {"pid": "03-p12", "quote": ""}],
            ["legacy-b", None, {}],
        ],
    }
    out = run_node(tmp_path, DRIVER, payload)
    for name, _anchor, _blocks, expected in cases():
        js = out["resolve"][name]
        # Agreeing is not enough on its own: both could have fallen back to the same wrong
        # status (the whitespace cases once did). Each must also give the expected result.
        assert (js["pid"], js["start"], js["end"], js["status"]) == expected, name
    assert out["headers"] == [anchors.default_header(a) for a in HEADER_ANCHORS]
    assert out["keys"] == {"span": [12, 57], "moved": [3, 5], "relocated-block": [7, -1],
                           "changed": [6, -1], "orphan": [9, -1], "block": [4, -1],
                           "paragraph": [4, -1], "legacy": ["Infinity", 0],
                           "odd-pid": ["Infinity", -1]}
    assert out["order"] == ["p4-paragraph", "p9-orphan", "p12-paragraph", "p12-span3",
                            "p12-span57", "legacy-a", "legacy-b"]


# One astral character (an emoji): a single Python code point, but two UTF-16 code units in JS
# -- exactly the gap that lets a fixed-offset slice boundary split it there and nowhere else.
ASTRAL = chr(0x1F600)


def _js_offset(text, py_index):
    """The UTF-16 code-unit offset JS would use for the same logical position that `py_index`
    names in Python's code-point-indexed `text`: each astral character before it counts for two
    JS units but only one Python index, so JS's offset runs ahead by one per such character."""
    return py_index + sum(1 for ch in text[:py_index] if ord(ch) > 0xFFFF)


MAKE_ANCHOR_DRIVER = """
import fs from "node:fs";
import { makeAnchor, CONTEXT } from "./web/anchors.js";
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const a = makeAnchor(input.pid, input.text, input.start, input.end);
process.stdout.write(JSON.stringify({
  anchor: a,
  prefixWellFormed: a.prefix.isWellFormed(),
  suffixWellFormed: a.suffix.isWellFormed(),
  prefixLength: a.prefix.length,
  suffixLength: a.suffix.length,
  context: CONTEXT,
}));
"""


def test_make_anchor_snaps_surrogate_boundaries_and_python_still_resolves(tmp_path: Path):
    """makeAnchor slices `text` at a fixed CONTEXT (32) offset from the selection boundary;
    `text` is UTF-16 in JS, so that fixed offset can land between an astral character's high
    and low surrogate code units, producing a prefix/suffix that ends or starts with a lone
    surrogate -- which the server refuses outright (Group B3a of the first fix wave). Build
    text where the prefix-start boundary and the suffix-end boundary each sit exactly inside
    such a pair, and confirm makeAnchor snaps both to keep the pair whole (never splitting it),
    and that the resulting anchor still round-trips into a correct Python-side resolve()."""
    quote = "QUOTE"
    text = "A" * 67 + ASTRAL + "B" * 31 + quote + "C" * 31 + ASTRAL + "D" * 10
    start = text.index(quote)
    end = start + len(quote)
    js_start, js_end = _js_offset(text, start), _js_offset(text, end)

    out = run_node(tmp_path, MAKE_ANCHOR_DRIVER,
                   {"pid": "p1", "text": text, "start": js_start, "end": js_end})
    assert out["anchor"]["quote"] == quote
    assert out["prefixWellFormed"] is True
    assert out["suffixWellFormed"] is True
    # Both boundaries fell exactly between an astral character's surrogate halves; the snap
    # widens the slice by one UTF-16 unit to keep the pair whole rather than split it, so each
    # side is one JS code unit longer than the nominal CONTEXT.
    assert out["prefixLength"] == out["context"] + 1
    assert out["suffixLength"] == out["context"] + 1

    resolved = anchors.resolve(out["anchor"], [("p1", text)])
    assert (resolved.pid, resolved.start, resolved.end, resolved.status) == \
        ("p1", start, end, "exact")
