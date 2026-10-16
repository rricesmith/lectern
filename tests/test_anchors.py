from lectern.threads import anchors

PARA = ("It also cannot be constrained by matching: the score is a peak-normalized "
        "cross-correlation, so a flat magnitude rescaling of the trace leaves it unchanged.")
BLOCKS = [("03-p1", "An earlier paragraph."), ("03-p2", PARA)]
QUOTE = "peak-normalized cross-correlation"
START = PARA.index(QUOTE)
A = anchors.make_anchor("03-p2", PARA, START, START + len(QUOTE))

GOOD_CONTEXT = "Some prefix words. the rate rises and then a specific suffix marker XYZ."
DUP = "the rate rises"


def test_make_anchor_and_exact():
    assert A["quote"] == QUOTE
    r = anchors.resolve(A, BLOCKS)
    assert (r.pid, r.status) == ("03-p2", "exact")
    assert PARA[r.start:r.end] == QUOTE


def test_duplicate_in_block_disambiguated_by_context():
    dup = "the rate rises. Then the rate rises again."
    second = dup.rindex(DUP)
    a = anchors.make_anchor("03-p9", dup, second, second + len(DUP))
    r = anchors.resolve(a, [("03-p9", dup)])
    assert (r.status, r.start) == ("context", second)


def test_whitespace_change_inside_quote_is_normalized():
    rewrapped = PARA.replace(QUOTE, "peak-normalized   cross-correlation")
    assert anchors.resolve(A, [("03-p2", rewrapped)]).status == "normalized"


def test_inserted_paragraph_falls_back_to_section_search():
    shifted = [("03-p1", "Brand new paragraph."), ("03-p2", "An earlier paragraph."),
               ("03-p3", PARA)]
    r = anchors.resolve(A, shifted)
    assert r.pid == "03-p3" and r.status == "section"
    assert (r.start, r.end) == (START, START + len(QUOTE))


def test_deleted_quote_orphans_with_contractual_zeros():
    r = anchors.resolve(A, [("03-p2", "This paragraph was rewritten entirely.")])
    assert (r.pid, r.start, r.end, r.status) == (None, 0, 0, "orphan")


def test_cross_block_search_scores_globally():
    gstart = GOOD_CONTEXT.index(DUP)
    a = anchors.make_anchor("03-p9", GOOD_CONTEXT, gstart, gstart + len(DUP))
    r = anchors.resolve(a, [("03-p2", "...the rate rises here too, coincidentally."),
                            ("03-p12", GOOD_CONTEXT)])
    assert (r.pid, r.status) == ("03-p12", "section")
    assert GOOD_CONTEXT[r.start:r.end] == DUP


def test_zero_score_cross_block_tie_orphans():
    src = "PREFIX_END_UNIQUEZ the rate rises SUFFIX_START_UNIQUEQ"
    s = src.index(DUP)
    a = anchors.make_anchor("03-p9", src, s, s + len(DUP))
    r = anchors.resolve(a, [("03-p2", "Xthe rate risesY"), ("03-p12", "Wthe rate risesV")])
    assert (r.pid, r.start, r.end, r.status) == (None, 0, 0, "orphan")


def test_nonzero_cross_block_tie_orphans():
    src = "Common prefix here. the rate rises common suffix here."
    s = src.index(DUP)
    a = anchors.make_anchor("03-p9", src, s, s + len(DUP))
    r = anchors.resolve(a, [("03-p2", src), ("03-p5", src), ("03-p12", src)])
    assert r.status == "orphan"


def test_clear_winner_is_not_orphaned():
    gstart = GOOD_CONTEXT.index(DUP)
    a = anchors.make_anchor("03-p9", GOOD_CONTEXT, gstart, gstart + len(DUP))
    r = anchors.resolve(a, [
        ("03-p1", "Nothing similar here at all before the rate rises quite different."),
        ("03-p2", GOOD_CONTEXT),
        ("03-p3", "Another totally unrelated context the rate rises trailing off oddly."),
    ])
    assert (r.pid, r.status) == ("03-p2", "section")


def test_block_level_anchor():
    a = anchors.make_anchor("03-p2", PARA, 0, 0)
    assert a["quote"] == ""
    r = anchors.resolve(a, BLOCKS)
    assert (r.pid, r.start, r.end, r.status) == ("03-p2", 0, 0, "block")
    gone = anchors.resolve({"pid": "nope", "quote": ""}, BLOCKS)
    assert gone.status == "orphan"


def test_default_header():
    assert anchors.default_header(None) == "General comment"
    assert anchors.default_header({"pid": "03-p12", "quote": ""}) == "¶12"
    assert anchors.default_header({"pid": "03-p12", "quote": "the rate\n  rises"}) == \
        "¶12 · “the rate rises”"
    long = "x" * 80
    assert anchors.default_header({"pid": "03-p1", "quote": long}) == \
        "¶1 · “" + "x" * 59 + "…”"
    assert anchors.default_header({"pid": "odd", "quote": ""}) == "¶odd"
    # Caption blocks of markdown figures (P5 spec §7) are named by the label the page shows.
    assert anchors.default_header({"pid": "03-fig2", "quote": ""}) == "Figure 2"
    assert anchors.default_header({"pid": "03-tab1", "quote": "onset  dates"}) == \
        "Table 1 · “onset dates”"
    assert anchors.block_label("03-p12") == "¶12"
    assert anchors.block_label("weird") == "¶weird"
