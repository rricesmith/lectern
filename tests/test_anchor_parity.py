from pathlib import Path

from jsharness import WEB, run_node
from lectern.threads import anchors

DUP = "the rate rises"
PARA = ("It also cannot be constrained by matching: the score is a peak-normalized "
        "cross-correlation, so a flat magnitude rescaling of the trace leaves it unchanged.")
GOOD = "Some prefix words. the rate rises and then a specific suffix marker XYZ."


def cases():
    out = []
    blocks = [["03-p1", "An earlier paragraph."], ["03-p2", PARA]]
    q = "peak-normalized cross-correlation"
    s = PARA.index(q)
    a = anchors.make_anchor("03-p2", PARA, s, s + len(q))
    out.append(("exact", a, blocks))
    dup = "the rate rises. Then the rate rises again."
    second = dup.rindex(DUP)
    out.append(("context-dup", anchors.make_anchor("03-p9", dup, second, second + len(DUP)),
                [["03-p9", dup]]))
    out.append(("normalized", a, [["03-p2", PARA.replace(q, "peak-normalized   "
                                                            "cross-correlation")]]))
    # The Python and JS whitespace normalisers used to disagree here: Python's isspace()
    # treats \x1c-\x1f (file/group/record/unit separator) and \x85 (NEL) as whitespace but
    # not \ufeff (BOM); JS's \s is the mirror image (\ufeff yes, the C1/separator four no).
    # One explicit character class in both must collapse all three the same way.
    out.append(("normalized-fs-gs-rs-us-separator", a, [["03-p2", PARA.replace(
        q, "peak-normalized\x1c\x1d\x1e\x1fcross-correlation")]]))
    out.append(("normalized-nel-separator", a, [["03-p2", PARA.replace(
        q, "peak-normalized\x85cross-correlation")]]))
    out.append(("normalized-bom-separator", a, [["03-p2", PARA.replace(
        q, "peak-normalized\ufeffcross-correlation")]]))
    out.append(("shifted-fallback", a, [["03-p1", "Brand new paragraph."],
                                        ["03-p2", "An earlier paragraph."], ["03-p3", PARA]]))
    out.append(("orphan-deleted", a, [["03-p2", "This paragraph was rewritten entirely."]]))
    g = GOOD.index(DUP)
    a3 = anchors.make_anchor("03-p9", GOOD, g, g + len(DUP))
    out.append(("crossblock-clear", a3, [["03-p2", "...the rate rises here too, "
                                                   "coincidentally."], ["03-p12", GOOD]]))
    src = "PREFIX_END_UNIQUEZ the rate rises SUFFIX_START_UNIQUEQ"
    s2 = src.index(DUP)
    out.append(("crossblock-ambiguous-zero",
                anchors.make_anchor("03-p9", src, s2, s2 + len(DUP)),
                [["03-p2", "Xthe rate risesY"], ["03-p12", "Wthe rate risesV"]]))
    out.append(("block-level", anchors.make_anchor("03-p2", PARA, 0, 0), blocks))
    out.append(("block-orphan", {"pid": "does-not-exist", "quote": "", "prefix": "",
                                 "suffix": ""}, blocks))
    tie = "Common prefix here. the rate rises common suffix here."
    t = tie.index(DUP)
    out.append(("crossblock-tie-nonzero", anchors.make_anchor("03-p9", tie, t, t + len(DUP)),
                [["03-p2", tie], ["03-p5", tie], ["03-p12", tie]]))
    out.append(("crossblock-clearwinner", a3, [
        ["03-p1", "Nothing similar here at all before the rate rises quite different."],
        ["03-p2", GOOD],
        ["03-p3", "Another totally unrelated context the rate rises trailing off oddly."]]))
    out.append(("in-block-tie", {"pid": "03-p9", "quote": DUP, "prefix": "ZZZZ_NOMATCH_",
                                 "suffix": "_NOMATCH_ZZZZ"},
                [["03-p9", "Prefix1 the rate rises Suffix1. Prefix2 the rate rises Suffix2."]]))
    out.append(("crossblock-normalized-fallback",
                {"pid": "does-not-exist", "quote": DUP, "prefix": "", "suffix": ""},
                [["03-p1", "An unrelated first paragraph with nothing relevant."],
                 ["03-p2", "This block has   the rate   rises spread with odd spacing."]]))
    return out


DRIVER = """
import fs from "node:fs";
import * as A from "./web/anchors.js";
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const inf = (x) => (x === Infinity ? "Infinity" : x);
const out = { resolve: {}, headers: [], keys: {}, order: [] };
for (const [name, anchor, blocks] of input.cases) {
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
    for name in ("makeAnchor", "resolveAnchor", "normalizeText", "bestByContext",
                 "threadSortKey", "compareSortKeys", "defaultHeader"):
        assert name in js
    for status in ("exact", "context", "normalized", "section", "orphan", "block"):
        assert f'"{status}"' in js


def test_python_and_js_agree(tmp_path: Path):
    cs = cases()
    payload = {
        "cases": cs,
        "headers": HEADER_ANCHORS,
        "keys": [
            ["span", {"pid": "03-p12", "start": 57, "end": 80, "status": "exact"},
             {"pid": "03-p12", "quote": "x"}],
            ["moved", {"pid": "03-p3", "start": 5, "end": 9, "status": "section"},
             {"pid": "03-p2", "quote": "x"}],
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
    normalized_cases = {"normalized", "normalized-fs-gs-rs-us-separator",
                        "normalized-nel-separator", "normalized-bom-separator"}
    for name, anchor, blocks in cs:
        r = anchors.resolve(anchor, [tuple(b) for b in blocks])
        js = out["resolve"][name]
        assert (js["pid"], js["start"], js["end"], js["status"]) == \
            (r.pid, r.start, r.end, r.status), name
        # Python and JS agreeing is not enough on its own -- they could both have silently
        # fallen back to a different status (e.g. "section") if the whitespace normalisation
        # broke. These cases exist specifically to exercise the normalized path, so pin it.
        if name in normalized_cases:
            assert r.status == "normalized", name
    assert out["headers"] == [anchors.default_header(a) for a in HEADER_ANCHORS]
    assert out["keys"] == {"span": [12, 57], "moved": [3, 5], "orphan": [9, -1],
                           "block": [4, -1], "paragraph": [4, -1],
                           "legacy": ["Infinity", 0], "odd-pid": ["Infinity", -1]}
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
