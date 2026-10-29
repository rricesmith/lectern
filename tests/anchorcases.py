"""Anchor resolution cases shared by tests/test_anchors.py (the expected results) and
tests/test_anchor_parity.py (the Python and JS mirrors agree on every one).

Each case is (name, anchor, blocks, expected): blocks are [pid, text] in document order, expected
is (pid, start, end, status)."""
from lectern.threads.anchors import make_anchor

PARA = ("It also cannot be constrained by matching: the score is a peak-normalized "
        "cross-correlation, so a flat magnitude rescaling of the trace leaves it unchanged.")
QUOTE = "peak-normalized cross-correlation"
START = PARA.index(QUOTE)
DUP = "the rate rises"
GOOD = "Some prefix words. the rate rises and then a specific suffix marker XYZ."

LAKES = ("The lakes froze later in the warm winters, and the shallow lakes froze first in "
         "every winter of the record, which the results below make clear.")
WIND = ("Wind mattered less than expected: the results show no link between exposure and the "
        "date of freeze-up across the six lakes.")
OTHER = "An unrelated paragraph about the cameras and their power supply in the field."


def _anchor(pid, text, quote="", snapshot=True, seen=None):
    """An anchor on `quote` in `text` (the whole block when ""), with the snapshot."""
    start = text.index(quote) if quote else 0
    a = make_anchor(pid, text, start, start + len(quote))
    if snapshot:
        a["snapshot"] = text
    if seen is not None:
        a["seen"] = seen
    return a


def _old(pid, text, quote):
    """An anchor made before snapshots: quote and context only."""
    return _anchor(pid, text, quote, snapshot=False)


def cases():
    out = []
    a = _old("03-p2", PARA, QUOTE)
    blocks = [["03-p1", "An earlier paragraph."], ["03-p2", PARA]]

    # -- old anchors: the quote and its context ---------------------------------------------
    out.append(("old-exact", a, blocks, ("03-p2", START, START + len(QUOTE), "exact")))
    dup = "the rate rises. Then the rate rises again."
    second = dup.rindex(DUP)
    out.append(("old-context-dup", make_anchor("03-p9", dup, second, second + len(DUP)),
                [["03-p9", dup]], ("03-p9", second, second + len(DUP), "context")))
    spaced = PARA.replace(QUOTE, "peak-normalized   cross-correlation")
    out.append(("old-normalized", a, [["03-p2", spaced]],
                ("03-p2", START, START + len(QUOTE) + 2, "normalized")))
    # The Python and JS whitespace normalisers used to disagree here: Python's isspace()
    # treats \x1c-\x1f and \x85 as whitespace but not \ufeff; JS's \s is the mirror image.
    # One explicit character class in both must collapse all three the same way.
    for name, sep in (("fs-gs-rs-us", "\x1c\x1d\x1e\x1f"), ("nel", "\x85"), ("bom", "\ufeff")):
        text = PARA.replace(QUOTE, "peak-normalized" + sep + "cross-correlation")
        out.append((f"old-normalized-{name}", a, [["03-p2", text]],
                    ("03-p2", START, START + len(QUOTE) - 1 + len(sep), "normalized")))
    shifted = [["03-p1", "Brand new paragraph."], ["03-p2", "An earlier paragraph."],
               ["03-p3", PARA]]
    out.append(("old-inserted-block", a, shifted, ("03-p3", START, START + len(QUOTE), "exact")))
    out.append(("old-deleted", a, [["03-p2", "This paragraph was rewritten entirely."]],
                (None, 0, 0, "orphan")))
    g = GOOD.index(DUP)
    a3 = make_anchor("03-p9", GOOD, g, g + len(DUP))
    out.append(("old-crossblock-clear", a3,
                [["03-p2", "...the rate rises here too, coincidentally."], ["03-p12", GOOD]],
                ("03-p12", g, g + len(DUP), "exact")))
    src = "PREFIX_END_UNIQUEZ the rate rises SUFFIX_START_UNIQUEQ"
    s2 = src.index(DUP)
    out.append(("old-crossblock-ambiguous-zero", make_anchor("03-p9", src, s2, s2 + len(DUP)),
                [["03-p2", "Xthe rate risesY"], ["03-p12", "Wthe rate risesV"]],
                (None, 0, 0, "orphan")))
    tie = "Common prefix here. the rate rises common suffix here."
    t = tie.index(DUP)
    a4 = make_anchor("03-p9", tie, t, t + len(DUP))
    # Three identical blocks: the quote cannot tell them apart and the pid names none of them,
    # so the thread is a best guess, never placed confidently.
    out.append(("old-tie-without-pid", a4,
                [["03-p2", tie], ["03-p5", tie], ["03-p12", tie]],
                ("03-p2", 0, 0, "approximate")))
    out.append(("old-tie-broken-by-pid", dict(a4, pid="03-p5"),
                [["03-p2", tie], ["03-p5", tie], ["03-p12", tie]],
                ("03-p5", t, t + len(DUP), "exact")))
    out.append(("old-clear-winner", a3, [
        ["03-p1", "Nothing similar here at all before the rate rises quite different."],
        ["03-p2", GOOD],
        ["03-p3", "Another totally unrelated context the rate rises trailing off oddly."]],
        ("03-p2", g, g + len(DUP), "exact")))
    # Two occurrences in one block, neither with its context, and a short quote: not placed.
    out.append(("old-in-block-tie", {"pid": "03-p9", "quote": DUP, "prefix": "ZZZZ_NOMATCH_",
                                     "suffix": "_NOMATCH_ZZZZ"},
                [["03-p9", "Prefix1 the rate rises Suffix1. Prefix2 the rate rises Suffix2."]],
                (None, 0, 0, "orphan")))
    out.append(("old-no-context-normalized",
                {"pid": "does-not-exist", "quote": DUP, "prefix": "", "suffix": ""},
                [["03-p1", "An unrelated first paragraph with nothing relevant."],
                 ["03-p2", "This block has   the rate   rises spread with odd spacing."]],
                ("03-p2", 17, 33, "normalized")))
    out.append(("old-whole-block", make_anchor("03-p2", PARA, 0, 0), blocks,
                ("03-p2", 0, 0, "approximate")))
    out.append(("old-whole-block-gone", {"pid": "nope", "quote": "", "prefix": "",
                                         "suffix": ""}, blocks, (None, 0, 0, "orphan")))
    # The cause of misplacement this rule removes: after an insertion the pid names another
    # paragraph that happens to hold the same short phrase once. Its context does not agree,
    # so it is not taken; the moved paragraph's occurrence, whose context does, is.
    q = "the results"
    old_anchor = _old("03-p2", LAKES, q)
    moved = [["03-p1", OTHER], ["03-p2", WIND], ["03-p3", LAKES]]
    s3 = LAKES.index(q)
    out.append(("old-common-phrase-follows-its-context", old_anchor, moved,
                ("03-p3", s3, s3 + len(q), "exact")))
    # With the moved paragraph gone, the phrase in the pid's block is still not taken.
    out.append(("old-common-phrase-alone-is-not-placed", old_anchor,
                [["03-p1", OTHER], ["03-p2", WIND]], (None, 0, 0, "orphan")))

    # -- anchors with a snapshot -----------------------------------------------------------
    whole = _anchor("03-p2", LAKES)
    out.append(("snap-block-in-place", whole, [["03-p1", OTHER], ["03-p2", LAKES]],
                ("03-p2", 0, 0, "block")))
    out.append(("snap-block-after-insert", whole, moved, ("03-p3", 0, 0, "block")))
    out.append(("snap-quote-after-insert", _anchor("03-p2", LAKES, q), moved,
                ("03-p3", s3, s3 + len(q), "exact")))
    edited = LAKES.replace("shallow", "smallest")
    out.append(("snap-one-word-edited", whole, [["03-p1", OTHER], ["03-p2", WIND],
                                               ["03-p3", edited]], ("03-p3", 0, 0, "block")))
    out.append(("snap-quote-edited", _anchor("03-p2", LAKES, "shallow lakes froze first"),
                [["03-p1", OTHER], ["03-p2", WIND], ["03-p3", edited]],
                ("03-p3", 0, 0, "changed")))
    sentence = "the shallow lakes froze first in every winter of the record"
    out.append(("snap-sentence-moved", _anchor("03-p2", LAKES, sentence),
                [["03-p1", LAKES.replace(sentence + ", ", "")],
                 ["03-p2", WIND + " Indeed " + sentence + ", as noted."]],
                ("03-p2", len(WIND) + 8, len(WIND) + 8 + len(sentence), "exact")))
    # About two fifths of the snapshot's word pairs survive: a best guess, not a placement.
    rewritten = ("The lakes froze later in the warm winters, and the deepest lakes froze last in "
                 "most winters of the record, which the tables below make plain.")
    out.append(("snap-heavy-rewrite", whole, [["03-p1", OTHER], ["03-p2", rewritten]],
                ("03-p2", 0, 0, "approximate")))
    out.append(("snap-deleted", whole, [["03-p1", OTHER], ["03-p2", WIND]],
                (None, 0, 0, "orphan")))
    out.append(("snap-twin-paragraphs-pid-breaks-tie", whole,
                [["03-p1", LAKES], ["03-p2", LAKES]], ("03-p2", 0, 0, "block")))
    out.append(("snap-twin-paragraphs-no-pid", dict(whole, pid="03-p9"),
                [["03-p1", LAKES], ["03-p2", LAKES]], ("03-p1", 0, 0, "approximate")))
    revised = rewritten + " The shallow lakes froze first."
    out.append(("snap-seen-beats-snapshot", _anchor("03-p2", LAKES, seen=revised),
                [["03-p1", OTHER], ["03-p2", WIND], ["03-p3", revised]],
                ("03-p3", 0, 0, "block")))
    out.append(("snap-empty-blocks-by-pid", _anchor("03-p4", ""),
                [["03-p3", ""], ["03-p4", ""], ["03-p5", OTHER]], ("03-p4", 0, 0, "block")))
    out.append(("snap-empty-block-gone", _anchor("03-p4", ""),
                [["03-p3", ""], ["03-p4", OTHER], ["03-p5", ""]],
                ("03-p3", 0, 0, "approximate")))

    # -- the thresholds, exactly -----------------------------------------------------------
    # "a b c" has 4 features; "a b c x" shares 3 of 6 (1/2 = HIGH); "a b" shares 2 of 5 (2/5,
    # exactly MARGIN behind); "a b c x y" shares 3 of 7; "a" shares 1 of 5 (1/5 = LOW).
    abc = {"pid": "03-p9", "quote": "", "prefix": "", "suffix": "", "snapshot": "a b c"}
    out.append(("at-high-and-margin", abc, [["03-p1", "a b c x"], ["03-p2", "a b"]],
                ("03-p1", 0, 0, "block")))
    out.append(("inside-margin", abc, [["03-p1", "a b c x"], ["03-p2", "a b c x y"]],
                ("03-p1", 0, 0, "approximate")))
    out.append(("at-low", abc, [["03-p1", "a"], ["03-p2", "zzz"]],
                ("03-p1", 0, 0, "approximate")))
    out.append(("below-low", abc, [["03-p1", "q a"], ["03-p2", "zzz"]],
                (None, 0, 0, "orphan")))
    return out
