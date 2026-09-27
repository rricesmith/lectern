import pytest

from lectern.errors import ConfigError, NotFound
from lectern.modules.figures.manifest import (FigureManifest, FigurePath, parse_manifest)

FULL = """\
# Figure manifest

Preamble text is ignored.

## Section 05

### coinc-delta-chi: Δχ vs SNR, coincidences
- **Status:** candidate
- **Key:** yes
- **Reference:** `thesis:delta.png` (fig:coinc_delta_chi, ch5 L295-300)
- **Candidates:**
  - `code:out/chi_vs_chi_weighted.png` — weighted, veto
  - `code:out/` — the whole folder
- **Final:** —
- **Made by:** scripts/08.py --deadtime-veto
- **To make:** the data overlay needs the export
- **Notes:** first line
  continues here

### rates: Rates vs energy
- **status:** FINAL
- **reference:** `thesis:a.png`, `thesis:b.png` two panels
- **final:** `code:rates/final.png`
"""


def parse(text):
    return parse_manifest(text, "figs.md")


def test_full_entry():
    entries, problems = parse(FULL)
    assert problems == []
    one, two = entries
    assert (one.id, one.title, one.line) == ("coinc-delta-chi", "Δχ vs SNR, coincidences", 7)
    assert one.status == "candidate" and one.key is True
    assert one.reference == [FigurePath("thesis", "delta.png",
                                        "(fig:coinc_delta_chi, ch5 L295-300)")]
    assert one.candidates == [FigurePath("code", "out/chi_vs_chi_weighted.png", "weighted, veto"),
                              FigurePath("code", "out/", "the whole folder")]
    assert one.final == []
    assert one.made_by == "scripts/08.py --deadtime-veto"
    assert one.to_make == "the data overlay needs the export"
    assert one.notes == "first line continues here"
    assert one.problems == []
    assert two.status == "final" and two.key is False
    assert [p.token for p in two.reference] == ["thesis:a.png", "thesis:b.png"]
    assert {p.note for p in two.reference} == {"two panels"}
    assert two.final == [FigurePath("code", "rates/final.png", "")]


def test_headings_end_entries_and_comments_are_skipped():
    text = ("### a: A\n- **Status:** to-make\n- **To make:** x\n"
            "## Next group\n- **Status:** final\n"
            "<!-- a comment\n### b: inside a comment\n-->\n"
            "### c: C\n<!-- one-line comment -->\n- **Status:** to-make\n- **To make:** y\n")
    entries, problems = parse(text)
    assert [e.id for e in entries] == ["a", "c"]
    assert entries[0].status == "to-make" and entries[0].problems == []
    assert problems == []


def test_none_values_and_empty_title():
    entries, _ = parse("### a\n- **Status:** to-make\n- **To make:** later\n"
                       "- **Reference:** -\n- **Candidates:**\n- **Notes:** —\n")
    (a,) = entries
    assert a.title == "a" and a.reference == [] and a.candidates == [] and a.notes is None


def test_nested_bullet_continuation_joins_the_last_note():
    entries, _ = parse("### a: A\n- **Status:** candidate\n- **Candidates:**\n"
                       "  - `r:x.png` — first\n    and more\n")
    assert entries[0].candidates == [FigurePath("r", "x.png", "first and more")]


def test_skipped_entries():
    entries, problems = parse("### Bad_Id: nope\n- **Status:** final\n"
                              "### ok: fine\n- **Status:** to-make\n- **To make:** z\n"
                              "### ok: again\n- **Status:** to-make\n")
    assert [e.id for e in entries] == ["ok"]
    assert len(problems) == 2
    assert "figs.md:1:" in problems[0] and "'Bad_Id'" in problems[0]
    assert "figs.md:6:" in problems[1] and "duplicate id 'ok'" in problems[1]


@pytest.mark.parametrize("body, needle", [
    ("- **To make:** x\n", "Status: missing"),
    ("- **Status:** maybe\n", "status 'maybe' must be one of"),
    ("- **Status:** to-make\n- **To make:** x\n- **Key:** perhaps\n", "key 'perhaps'"),
    ("- **Status:** to-make\n- **To make:** x\n- **Colour:** red\n", "unknown field 'colour'"),
    ("- **Status:** final\n", "Status is final but Final is empty"),
    ("- **Status:** candidate\n", "Status is candidate but Candidates is empty"),
    ("- **Status:** to-make\n", "Status is to-make but To make is empty"),
    ("- **Status:** final\n- **Final:** `r:a.png`, `r:b.png`\n", "Final names 2 paths"),
    ("- **Status:** final\n- **Final:** `a.png`\n", "`a.png` has no root: prefix"),
    ("- **Status:** final\n- **Final:** a.png\n", "final: no backticked path"),
    ("- **Status:** to-make\n- **To make:** x\nstray line\n", "not a `- **Field:** value` line"),
])
def test_rules(body, needle):
    entries, _ = parse("### a: A\n" + body)
    assert any(needle in p for p in entries[0].problems), entries[0].problems


def test_reader(tmp_path):
    class Ctx:
        root = tmp_path
    (tmp_path / "figs.md").write_text(FULL + "### broken: B\n", encoding="utf-8")
    rdr = FigureManifest(Ctx(), {"manifest": "figs.md"}, "modules.figures")
    assert rdr.path == tmp_path / "figs.md" and rdr.manifest == "figs.md"
    assert [e.id for e in rdr.entries()] == ["coinc-delta-chi", "rates", "broken"]
    assert rdr.get("rates").status == "final"
    with pytest.raises(NotFound):
        rdr.get("nope")
    assert rdr.check() == ["figs.md:24: broken: Status: missing (one of to-make, candidate, final)"]


def test_reader_caches_the_parse_and_reloads_on_change(tmp_path):
    # F2: repeated entries()/get() calls must not re-parse the manifest; an edit must be seen.
    class Ctx:
        root = tmp_path
    (tmp_path / "figs.md").write_text(FULL, encoding="utf-8")
    rdr = FigureManifest(Ctx(), {"manifest": "figs.md"}, "modules.figures")
    first = rdr.entries()
    second = rdr.entries()
    assert first is second
    assert first[0] is second[0]
    (tmp_path / "figs.md").write_text(FULL + "### more: Extra\n- **Status:** to-make\n"
                                      "- **To make:** x\n", encoding="utf-8")
    third = rdr.entries()
    assert third is not first
    assert [e.id for e in third] == ["coinc-delta-chi", "rates", "more"]


def test_reader_missing_file_and_options(tmp_path):
    class Ctx:
        root = tmp_path
    rdr = FigureManifest(Ctx(), {"manifest": "none.md"}, "modules.figures")
    assert rdr.entries() == []
    assert rdr.check() == ["none.md: file not found; no figures"]
    with pytest.raises(ConfigError):
        FigureManifest(Ctx(), {}, "modules.figures")
    with pytest.raises(ConfigError):
        FigureManifest(Ctx(), {"manifest": "x.md", "colour": 1}, "modules.figures")
