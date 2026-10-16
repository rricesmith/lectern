"""Reference patterns for markdown documents (P5 spec §8.2)."""
import re

import pytest

from lectern.check import check_project
from lectern.context import load_context
from lectern.errors import ConfigError
from lectern.modules.reviewer.documents import html_text
from lectern.modules.reviewer.references import (compile_patterns, link_references,
                                                 resolve_references)

ITEM = [{"pattern": r"§\s?(?P<item>\d+)"}, {"pattern": r"Sections? (?P<item>\d+)"}]
FIGURE = [{"pattern": r"(?:Figure|Table) (?P<figure>[a-z][a-z0-9-]*)"}]


@pytest.mark.parametrize("value, fragment", [
    ("§", "must be a list"),
    (["§"], "[0]: must be a table"),
    ([{"pattern": "x(?P<item>1)", "kind": "item"}], "[0]: unknown key(s) kind"),
    ([{"pattern": ""}], "[0].pattern: must be a non-empty string"),
    ([{"pattern": "(?P<item>"}], "[0].pattern: "),
    ([{"pattern": r"§\d+"}], "exactly one of the named groups"),
    ([{"pattern": r"(?P<item>\d)(?P<figure>\w)"}], "exactly one of the named groups"),
])
def test_bad_patterns_are_config_errors(value, fragment):
    with pytest.raises(ConfigError) as exc:
        compile_patterns(value, "modules.reviewer.references")
    assert fragment in str(exc.value)
    assert str(exc.value).startswith("modules.reviewer.references")


def placeholders(html):
    return re.findall(r'<a class="ref" data-ref="([^"]*)">(.*?)</a>', html)


def test_matches_become_placeholders_and_the_text_is_unchanged():
    patterns = compile_patterns(ITEM + FIGURE, "x")
    html = "<p>As §3 and Sections 4 show, Figure camera-map agrees; see § 12.</p>"
    out = link_references(html, patterns)
    assert placeholders(out) == [("item:3", "§3"), ("item:4", "Sections 4"),
                                 ("figure:camera-map", "Figure camera-map"),
                                 ("item:12", "§ 12")]
    assert html_text(out) == html_text(html)


def test_no_links_inside_code_math_citations_or_links():
    patterns = compile_patterns(ITEM, "x")
    html = ('<p><code>§1</code> <pre>§2</pre> <span class="math" data-display="0">§3</span> '
            '<span class="cite" data-key="k">[§4]</span> <a href="#x">§5</a> '
            '<em>§6</em></p>')
    assert placeholders(link_references(html, patterns)) == [("item:6", "§6")]


def test_an_earlier_pattern_wins_where_matches_overlap():
    first = compile_patterns([{"pattern": r"Section (?P<item>\d+)"},
                              {"pattern": r"(?P<item>\d+) and"}], "x")
    assert placeholders(link_references("<p>Section 2 and 3</p>", first)) == \
        [("item:2", "Section 2")]
    second = compile_patterns([{"pattern": r"(?P<item>\d+) and"},
                               {"pattern": r"Section (?P<item>\d+)"}], "x")
    assert placeholders(link_references("<p>Section 2 and 3</p>", second)) == \
        [("item:2", "2 and")]


def test_resolution_into_links_or_plain_text():
    html = link_references("<p>§3, §9, Figure cam and Figure nope.</p>",
                           compile_patterns(ITEM + FIGURE, "x"))
    missing = []
    out = resolve_references(html, {"3": "03"}.get, {"cam": ("02", "cam")}.get, missing)
    assert out == ('<p><a class="ref" href="#/reviewer/03">§3</a>, §9, '
                   '<a class="ref" href="#/reviewer/02" data-target-fid="cam">Figure cam</a> '
                   'and Figure nope.</p>')
    assert missing == [("item", "9", "§9"), ("figure", "nope", "Figure nope")]


@pytest.fixture
def ctx(example_project):
    return load_context(example_project)


def test_the_example_links_items_and_figures_across_documents(ctx):
    rv = ctx.module("reviewer")
    one = " ".join(b["html"] for b in rv.item("01")["blocks"])
    assert '<a class="ref" href="#/reviewer/02">Section 2</a>' in one
    assert '<a class="ref" href="#/reviewer/03">§03</a>' in one
    assert ('<a class="ref" href="#/reviewer/02" data-target-fid="camera-map">'
            'Figure camera-map</a>') in one
    three = " ".join(b["html"] for b in rv.item("03")["blocks"])
    assert ('<a class="ref" href="#/reviewer/03" data-target-fid="onset-dates">'
            'Table onset-dates</a>') in three
    assert 'data-ref="' not in one + three
    assert not [p for p in check_project(ctx) if "matches no" in p]


def test_check_lists_matches_with_no_target(example_project):
    doc = example_project / "docs" / "03-results.md"
    text = doc.read_text(encoding="utf-8")
    assert "(Table onset-dates)" in text
    doc.write_text(text.replace("(Table onset-dates)", "(§12, Figure nowhere)"),
                   encoding="utf-8")
    ctx = load_context(example_project)
    problems = [p for p in check_project(ctx) if "matches no" in p]
    assert problems == ['modules.reviewer: 03: "§12" matches no item',
                        'modules.reviewer: 03: "Figure nowhere" matches no figure']
    html = " ".join(b["html"] for b in ctx.module("reviewer").item("03")["blocks"])
    assert "(§12, Figure nowhere)" in html


def test_a_document_without_the_option_has_no_links(example_project):
    config = example_project / "lectern.toml"
    text = config.read_text(encoding="utf-8")
    text, n = re.subn(r"\[\[modules\.reviewer\.references\]\]\npattern = .*\n\n?", "", text)
    assert n == 3
    config.write_text(text, encoding="utf-8")
    rv = load_context(example_project).module("reviewer")
    assert 'class="ref"' not in " ".join(b["html"] for b in rv.item("01")["blocks"])
