import pytest

from lectern.errors import BadRequest, NotFound
from lectern.modules.checkpoints import records
from lectern.modules.checkpoints.records import Decision, Record

SPEC_EXAMPLE = """\
---
id: 2026-01-12-a
date: 2026-01-12
title: Onset series extended to 2025
author: AI
acknowledged: AB 2026-01-13
---

## Summary

At most three lines of plain text.

## Done

- Extended the onset series through 2025. Evidence: `data/onset.csv`, `analysis@3f2a9c1`
- Rewrote the methods paragraph on ice thickness. Evidence: `reviewer/02`

## Decisions

- [proposed] Use the 1991–2020 mean as the reference period.
- [approved AB 2026-01-13] Drop the 1978 station record.
- [approved AB 2026-01-13; applied AI 2026-01-14 — noted in the methods] Report dates as day-of-year.
- [rejected AB 2026-01-13 — keep both panels] Merge figures 2 and 3.

## Owes

- AB: send the station list to the co-author.
- AI: regenerate figure 3 with the new reference period.

## Touched

- reviewer/02
- reviewer/03

## Next

- Draft the discussion section.

## Commits

- analysis 3f2a9c1 Extend onset series to 2025
- project 9b1e004 Methods: ice-thickness paragraph
"""

EMPTY_LISTS = """\
---
id: 2026-02-01-b
date: 2026-02-01
title: A quiet session
author: AI
---

## Summary

Nothing but reading.

## Done

- none

## Decisions

- none

## Owes

- none

## Touched

- none

## Next

- none

## Commits

- none
"""


def test_parse_the_spec_example():
    rec = records.parse(SPEC_EXAMPLE, stem="2026-01-12-a")
    assert rec.problems == []
    assert (rec.id, rec.date, rec.title, rec.author) == \
        ("2026-01-12-a", "2026-01-12", "Onset series extended to 2025", "AI")
    assert rec.acknowledged == {"by": "AB", "date": "2026-01-13"}
    assert rec.summary == "At most three lines of plain text."
    assert rec.done == [
        {"text": "Extended the onset series through 2025.",
         "evidence": ["data/onset.csv", "analysis@3f2a9c1"]},
        {"text": "Rewrote the methods paragraph on ice thickness.", "evidence": ["reviewer/02"]}]
    assert [d.state for d in rec.decisions] == ["proposed", "approved", "applied", "rejected"]
    assert [d.n for d in rec.decisions] == [1, 2, 3, 4]
    applied = rec.decisions[2]
    assert (applied.by, applied.date, applied.applied_by, applied.applied_date, applied.note) == \
        ("AB", "2026-01-13", "AI", "2026-01-14", "noted in the methods")
    assert rec.decisions[3].reason == "keep both panels"
    assert rec.decisions[0].text == "Use the 1991–2020 mean as the reference period."
    assert rec.owes == [{"who": "AB", "what": "send the station list to the co-author."},
                        {"who": "AI", "what": "regenerate figure 3 with the new reference period."}]
    assert rec.touched == ["reviewer/02", "reviewer/03"]
    assert rec.next == ["Draft the discussion section."]
    assert rec.commits[1] == {"repo": "project", "sha": "9b1e004",
                              "subject": "Methods: ice-thickness paragraph"}


@pytest.mark.parametrize("text", [SPEC_EXAMPLE, EMPTY_LISTS])
def test_canonical_files_round_trip_byte_for_byte(text):
    rec = records.parse(text)
    assert rec.problems == []
    assert records.serialize(rec) == text


def test_serialize_then_parse_gives_the_same_record():
    rec = Record(id="2026-03-04-a", date="2026-03-04", title="T", author="AI",
                 summary="line one\n\nline two",
                 done=[{"text": "Did `x`.", "evidence": ["a/b.txt", "https://example.org/x"]}],
                 decisions=[Decision(1, "Choose A.", "proposed"),
                            Decision(2, "Choose B.", "approved", by="AB", date="2026-03-04",
                                     reason="it is simpler")],
                 owes=[{"who": "AB", "what": "read it"}], touched=["reviewer/01"],
                 next=["more"], commits=[{"repo": "r", "sha": "abcdef0", "subject": "s"}])
    again = records.parse(records.serialize(rec), stem="2026-03-04-a")
    assert again.problems == []
    for name in ("id", "date", "title", "author", "acknowledged", "summary", "done",
                 "decisions", "owes", "touched", "next", "commits"):
        assert getattr(again, name) == getattr(rec, name), name
    assert records.summary_paragraphs(again.summary) == ["line one", "line two"]


@pytest.mark.parametrize("marker, state, fields", [
    ("proposed", "proposed", {}),
    ("approved AB 2026-01-13", "approved", {"by": "AB", "date": "2026-01-13"}),
    ("approved AB 2026-01-13 — fits the data", "approved", {"reason": "fits the data"}),
    ("rejected AB 2026-01-13", "rejected", {"by": "AB", "reason": None}),
    ("rejected AB 2026-01-13 — keep both; they differ", "rejected",
     {"reason": "keep both; they differ"}),
    ("approved AB 2026-01-13; applied AI 2026-01-14", "applied",
     {"applied_by": "AI", "applied_date": "2026-01-14", "note": None}),
    ("approved AB 2026-01-13 — ok; applied AI 2026-01-14 — done in 02", "applied",
     {"reason": "ok", "note": "done in 02"}),
])
def test_every_marker_form(marker, state, fields):
    text = EMPTY_LISTS.replace("## Decisions\n\n- none", f"## Decisions\n\n- [{marker}] Pick one.")
    rec = records.parse(text)
    assert rec.problems == []
    d = rec.decisions[0]
    assert d.state == state and d.text == "Pick one."
    for key, value in fields.items():
        assert getattr(d, key) == value, key
    assert records.marker(d) == marker
    assert records.serialize(rec) == text


@pytest.mark.parametrize("marker", ["accepted AB 2026-01-13", "approved AB 13-01-2026",
                                    "rejected AB 2026-01-13; applied AI 2026-01-14",
                                    "approved 2026-01-13"])
def test_bad_markers_are_problems_and_keep_numbering(marker):
    text = EMPTY_LISTS.replace("## Decisions\n\n- none",
                               f"## Decisions\n\n- [{marker}] Bad.\n- [proposed] Good.")
    rec = records.parse(text)
    assert any("decision 1" in p for p in rec.problems)
    assert [(d.n, d.text) for d in rec.decisions] == [(2, "Good.")]


@pytest.mark.parametrize("line, text, refs", [
    ("Fixed `parse` and `serialize`. Evidence: `src/x.py`", "Fixed `parse` and `serialize`.",
     ["src/x.py"]),
    ("Checked the Evidence: section of the guide. Evidence: `docs/guide.md`",
     "Checked the Evidence: section of the guide.", ["docs/guide.md"]),
    ("Three refs. Evidence: `a.txt`, `repo@abcdef0`,`https://example.org/p`", "Three refs.",
     ["a.txt", "repo@abcdef0", "https://example.org/p"]),
    ("Quoted a label. Evidence: `Evidence: x`", "Quoted a label.", ["Evidence: x"]),
])
def test_evidence_parser_edge_cases(line, text, refs):
    rec = records.parse(EMPTY_LISTS.replace("## Done\n\n- none", f"## Done\n\n- {line}"))
    assert rec.problems == []
    assert rec.done == [{"text": text, "evidence": refs}]


def test_done_without_evidence_is_a_problem():
    rec = records.parse(EMPTY_LISTS.replace(
        "## Done\n\n- none", "## Done\n\n- No refs here. Evidence: none given"))
    assert rec.done == [{"text": "No refs here. Evidence: none given", "evidence": []}]
    assert any("Done item 1" in p and "evidence" in p for p in rec.problems)


def test_continuation_lines_join_with_one_space():
    text = EMPTY_LISTS.replace("## Next\n\n- none",
                               "## Next\n\n- First part\n  second part\n\t third part\n- Another")
    rec = records.parse(text)
    assert rec.problems == []
    assert rec.next == ["First part second part third part", "Another"]


def test_problems_are_collected_not_raised():
    text = SPEC_EXAMPLE.replace("author: AI\n", "author: AI\ncolour: blue\n")
    text = text.replace("## Next", "## Later\n\n- x\n\n## Next")
    text = text.replace("- analysis 3f2a9c1", "- analysis nothex")
    text = text.replace("- reviewer/03", "- not an address")
    text = text.replace("- AI: regenerate", "- regenerate")
    rec = records.parse(text, stem="2026-01-12-b")
    joined = "\n".join(rec.problems)
    for needle in ("unknown key 'colour'", "unknown section 'Later'", "Commits item 1",
                   "not an address", "Owes", "file name"):
        assert needle in joined, needle
    assert rec.next == ["Draft the discussion section."]


def test_structure_problems():
    assert any("front matter" in p for p in records.parse("## Summary\n\nx\n").problems)
    rec = records.parse("---\nid: 2026-01-01-a\n")
    assert any("closing" in p for p in rec.problems)
    moved = SPEC_EXAMPLE.replace("## Summary\n\nAt most three lines of plain text.\n\n", "")
    moved = moved.replace("## Commits", "## Summary\n\nLate.\n\n## Commits")
    assert any("out of order" in p for p in records.parse(moved).problems)
    stray = SPEC_EXAMPLE.replace("---\n\n## Summary", "---\n\nstray text\n\n## Summary")
    assert any("before the first section" in p for p in records.parse(stray).problems)
    bad_ack = SPEC_EXAMPLE.replace("acknowledged: AB 2026-01-13", "acknowledged: yes")
    rec = records.parse(bad_ack)
    assert rec.acknowledged is None and any("acknowledged" in p for p in rec.problems)


def test_person_problems():
    rec = records.parse(SPEC_EXAMPLE)
    assert records.person_problems(rec, {"AB": 1, "AI": 1}) == []
    problems = records.person_problems(rec, {"AI": 1})
    assert len(problems) == 5 and all("'AB'" in p for p in problems)


def test_summary_paragraphs():
    assert records.summary_paragraphs("") == []
    assert records.summary_paragraphs("one\ntwo\n\n  three  \n") == ["one two", "three"]


def test_today_is_iso_and_patchable(monkeypatch):
    assert records.DATE_RE.match(records.today())
    monkeypatch.setattr(records, "today", lambda: "2030-05-06")
    assert records.today() == "2030-05-06"


def test_clean_note():
    assert records.clean_note(None, "reason") is None
    assert records.clean_note("   ", "reason") is None
    assert records.clean_note("  fine  ", "reason") == "fine"
    for bad in ("a ] b", "two\nlines", 3):
        with pytest.raises(BadRequest, match="reason"):
            records.clean_note(bad, "reason")


def _one_line_changed(before: str, after: str) -> int:
    """Index of the single line that differs; every other line (terminator included) must be
    byte-identical."""
    b, a = before.split("\n"), after.split("\n")
    assert len(a) == len(b)
    diffs = [i for i in range(len(b)) if a[i] != b[i]]
    assert len(diffs) == 1, diffs
    return diffs[0]


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_acknowledge_inserts_then_replaces_in_the_files_newline_style(nl):
    base = EMPTY_LISTS.replace("\n", nl)
    once = records.acknowledge(base, "AB", "2026-02-02")
    assert once.replace("acknowledged: AB 2026-02-02" + nl, "", 1) == base
    if nl == "\r\n":
        assert once.count("\n") == once.count("\r\n")
    assert records.parse(once).acknowledged == {"by": "AB", "date": "2026-02-02"}
    twice = records.acknowledge(once, "AB", "2026-02-03")
    changed = _one_line_changed(once, twice)
    assert twice.split("\n")[changed] == "acknowledged: AB 2026-02-03" + ("\r" if nl == "\r\n" else "")


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_decide_and_applied_change_only_their_line(nl):
    base = SPEC_EXAMPLE.replace("\n", nl)
    decided = records.decide(base, 1, "rejected", "AB", "2026-01-15", "not yet")
    line = decided.split("\n")[_one_line_changed(base, decided)]
    assert line.rstrip("\r") == ("- [rejected AB 2026-01-15 — not yet] Use the 1991–2020 mean as "
                                 "the reference period.")
    assert line.endswith("\r") == (nl == "\r\n")
    done = records.applied(decided, 2, "AI", "2026-01-16", "removed from table 1")
    line = done.split("\n")[_one_line_changed(decided, done)]
    assert line.rstrip("\r") == ("- [approved AB 2026-01-13; applied AI 2026-01-16 — removed from "
                                 "table 1] Drop the 1978 station record.")
    rec = records.parse(done)
    assert rec.problems == []
    assert [d.state for d in rec.decisions] == ["rejected", "applied", "applied", "rejected"]


def test_decide_on_a_continued_bullet_touches_only_its_first_line():
    text = EMPTY_LISTS.replace("## Decisions\n\n- none",
                               "## Decisions\n\n- [proposed] Long\n  decision text.")
    out = records.decide(text, 1, "approved", "AB", "2026-02-02")
    _one_line_changed(text, out)
    assert records.parse(out).decisions[0].text == "Long decision text."


def test_state_machine_errors():
    with pytest.raises(BadRequest, match="not proposed"):
        records.decide(SPEC_EXAMPLE, 2, "approved", "AB", "2026-01-15")
    with pytest.raises(BadRequest, match="not approved"):
        records.applied(SPEC_EXAMPLE, 1, "AI", "2026-01-15")
    with pytest.raises(BadRequest, match="already applied"):
        records.applied(SPEC_EXAMPLE, 3, "AI", "2026-01-15")
    with pytest.raises(BadRequest, match="not approved"):
        records.applied(SPEC_EXAMPLE, 4, "AI", "2026-01-15")
    with pytest.raises(NotFound):
        records.decide(SPEC_EXAMPLE, 5, "approved", "AB", "2026-01-15")
    with pytest.raises(NotFound):
        records.decide(EMPTY_LISTS, 1, "approved", "AB", "2026-01-15")
    with pytest.raises(BadRequest, match="verdict"):
        records.decide(SPEC_EXAMPLE, 1, "maybe", "AB", "2026-01-15")
    with pytest.raises(BadRequest, match="front matter"):
        records.acknowledge("## Summary\n\nx\n", "AB", "2026-01-15")
