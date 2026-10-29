import pytest

from anchorcases import PARA, QUOTE, cases
from lectern.threads import anchors


def test_make_anchor():
    start = PARA.index(QUOTE)
    a = anchors.make_anchor("03-p2", PARA, start, start + len(QUOTE))
    assert a["quote"] == QUOTE
    assert a["prefix"] == PARA[start - anchors.CONTEXT:start]
    assert a["suffix"] == PARA[start + len(QUOTE):start + len(QUOTE) + anchors.CONTEXT]
    assert anchors.make_anchor("03-p2", PARA, 0, 0)["quote"] == ""


@pytest.mark.parametrize("name,anchor,blocks,expected", cases(), ids=[c[0] for c in cases()])
def test_resolution(name, anchor, blocks, expected):
    r = anchors.resolve(anchor, [tuple(b) for b in blocks])
    assert (r.pid, r.start, r.end, r.status) == expected
    if r.status in anchors.SPAN_STATUSES:
        text = dict(blocks)[r.pid]
        assert anchors._normalize(text[r.start:r.end])[0] == \
            anchors._normalize(anchor["quote"])[0]


def test_features_are_word_pairs_with_start_and_end():
    assert anchors.features("") == frozenset({" "})
    assert anchors.features("one") == frozenset({" one", "one "})
    assert anchors.features("a  b\nc") == frozenset({" a", "a b", "b c", "c "})
    # Repeated pairs count once: a set, not a multiset (" x", "x y", "y x", "y ").
    assert len(anchors.features("x y x y")) == 4


def test_ratios_are_compared_exactly():
    assert anchors.similarity(frozenset("ab"), frozenset("bc")) == (1, 3)
    assert anchors.containment(frozenset("ab"), frozenset("bc")) == (1, 2)
    assert anchors._ge((1, 2), (2, 4)) and anchors._ge((2, 4), (1, 2))
    assert anchors._ahead((1, 2), (2, 5), anchors.MARGIN)        # exactly 1/10 ahead
    assert not anchors._ahead((1, 2), (3, 7), anchors.MARGIN)    # 1/14 ahead


def test_default_header():
    assert anchors.default_header(None) == "General comment"
    assert anchors.default_header({"pid": "03-p12", "quote": ""}) == "¶12"
    assert anchors.default_header({"pid": "03-p12", "quote": "the rate\n  rises"}) == \
        "¶12 · “the rate rises”"
    long = "x" * 80
    assert anchors.default_header({"pid": "03-p1", "quote": long}) == \
        "¶1 · “" + "x" * 59 + "…”"
    assert anchors.default_header({"pid": "odd", "quote": ""}) == "¶odd"
    # Caption blocks of markdown figures are named by the label the page shows.
    assert anchors.default_header({"pid": "03-fig2", "quote": ""}) == "Figure 2"
    assert anchors.default_header({"pid": "03-tab1", "quote": "onset  dates"}) == \
        "Table 1 · “onset dates”"
    assert anchors.block_label("03-p12") == "¶12"
    assert anchors.block_label("weird") == "¶weird"
