import subprocess
import sys

import pytest

from lectern.modules.reviewer.figures import (caption_html, expand_braces,
                                              parse_figure_list, resolve_kind, slot)
from lectern.modules.reviewer.protect import protect, restore

BLOCK = (
    "- **Figure camera_map** (`maps/sites.png`, `maps/alt.png`) — Map of the camera sites.\n"
    "- **Table tab:onset_dates** — Onset dates by lake.\n"
    "- **[FIG: Station photo]** — Photo of a shore station. Source: field notes.\n"
    "- [Fig: ice-sweep.pdf — Candidate ice-cover plots, $\\alpha$ varied] `sweep/`\n"
    "- [FIG: SNR-chi plane] — Scatter of the two scores (score_plane.png, score_plane_alt.png).\n"
    "  It continues on a second line.\n"
    "- **Free-text label.** A caption with a `plots/free.png` reference.\n"
    "<!-- NOTES\n"
    "  - this indented line is inside a comment\n"
    "-->\n"
)


def test_all_five_syntaxes_parse():
    figs = parse_figure_list(BLOCK)
    assert [f.fid for f in figs] == ["camera-map", "tab-onset-dates", "station-photo",
                                     "ice-sweep", "snr-chi-plane", "free-text-label"]
    assert all(f.parsed for f in figs)
    by = {f.fid: f for f in figs}
    assert by["camera-map"].paths == ["maps/sites.png", "maps/alt.png"]
    assert by["camera-map"].caption == "Map of the camera sites."
    assert by["station-photo"].caption == "Photo of a shore station. Source: field notes."
    assert by["ice-sweep"].caption == "Candidate ice-cover plots, $\\alpha$ varied"
    assert by["ice-sweep"].paths == ["sweep/"]
    assert by["snr-chi-plane"].paths == ["score_plane.png", "score_plane_alt.png"]
    assert by["snr-chi-plane"].caption.startswith("Scatter of the two scores")
    assert by["snr-chi-plane"].caption.endswith("It continues on a second line.")
    assert by["free-text-label"].paths == ["plots/free.png"]
    assert all(f.caption.strip() for f in figs)


def test_malformed_entry_surfaces_and_empty_block_is_empty():
    junk = parse_figure_list("- this line matches no known syntax\n")
    assert len(junk) == 1 and not junk[0].parsed
    assert parse_figure_list("") == []


def test_only_newline_splits_lines_not_str_splitlines_extras():
    """str.splitlines() also breaks on \\x1c-\\x1e, \\x85 and \\u2028/\\u2029 -- a caption that
    happens to contain one of those (copy-pasted from a PDF, say) must not be silently cut in
    two and misread as a second, unrelated figure entry."""
    block = ("- **Figure alpha** (`a.png`) — first\x85"
            "- **Figure beta** (`b.png`) — second\n")
    figs = parse_figure_list(block)
    assert [f.fid for f in figs] == ["alpha"]
    assert "first" in figs[0].caption and "second" in figs[0].caption


def test_duplicate_slugs_are_deduplicated():
    figs = parse_figure_list("- **Figure Foo_1** — first caption.\n"
                             "- **Figure Foo-1** — second caption.\n")
    assert [f.fid for f in figs] == ["foo-1", "foo-1-2"]


def test_expand_braces():
    assert expand_braces("a/{x,y}_2026/") == ["a/x_2026/", "a/y_2026/"]
    assert expand_braces("a/b.png") == ["a/b.png"]


@pytest.fixture
def roots(tmp_path):
    project = tmp_path / "proj"
    figs = project / "figures"
    for rel in ("maps/sites.png", "sweep/a.png", "sweep/b.png", "sweep/notes.txt",
                "rates/x_2026/p.png", "rates/y_2026/q.png", "empty/readme.txt"):
        p = figs / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"png")
    return [("project", project), ("figs", figs)]


def test_resolve_kind(roots):
    assert resolve_kind("maps/sites.png", roots) == ("file", ("figs", "maps/sites.png"))
    assert resolve_kind("figures/maps/sites.png", roots) == \
        ("file", ("project", "figures/maps/sites.png"))
    assert resolve_kind("`/maps/sites.png`", roots) == ("file", ("figs", "maps/sites.png"))
    assert resolve_kind("sweep/", roots) == ("dir", [("figs", "sweep/a.png"),
                                                     ("figs", "sweep/b.png")])
    kind, images = resolve_kind("rates/{x,y}_2026/", roots)
    assert kind == "dir" and images == [("figs", "rates/x_2026/p.png"),
                                        ("figs", "rates/y_2026/q.png")]
    assert resolve_kind("empty/", roots) == (None, None)
    assert resolve_kind("maps/*.png", roots) == (None, None)
    assert resolve_kind("missing.png", roots) == (None, None)
    assert resolve_kind("../../../../../../Windows/System32", roots) == (None, None)
    assert resolve_kind("../../../../../../Windows/System32/notepad.exe", roots) == (None, None)


def test_resolve_kind_through_a_junction_root(tmp_path):
    outside = tmp_path / "sibling"
    (outside / "figs").mkdir(parents=True)
    (outside / "figs" / "plot.png").write_bytes(b"png")
    project = tmp_path / "proj"
    project.mkdir()
    link = project / "linked"
    if sys.platform == "win32":
        ok = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                            capture_output=True).returncode == 0
    else:
        link.symlink_to(outside, target_is_directory=True)
        ok = True
    assert ok, "could not create a junction/symlink"
    roots = [("project", project), ("linked", link)]
    assert resolve_kind("figs/plot.png", roots) == ("file", ("linked", "figs/plot.png"))
    assert resolve_kind("linked/figs/plot.png", roots) == (None, None)


def test_protect_and_restore():
    text, store = protect("a $x_1$ b $$E = mc^2$$ c \\cite{smith_2020} d \\cite{TODO-x}")
    assert "$" not in text and "\\cite" not in text
    out = restore(text, store)
    assert '<span class="math" data-display="0">x_1</span>' in out
    assert '<span class="math" data-display="1">E = mc^2</span>' in out
    assert '<span class="cite" data-key="smith_2020">[smith_2020]</span>' in out
    assert '<span class="cite todo" data-key="TODO-x">[TODO-x]</span>' in out


def test_caption_html_escapes_text_and_protects_math():
    out = caption_html("Plot <b>bold</b> at $x_0$")
    assert "&lt;b&gt;" in out and "$" not in out
    assert '<span class="math" data-display="0">x_0</span>' in out


def test_kinds_and_named():
    figs = parse_figure_list(BLOCK + "- [Table: Onset table] — the table.\n"
                                     "- **[TAB: Costs]** — costs.\n"
                                     "- **Figure bare_id** — cited by id only.\n")
    kinds = {f.fid: (f.kind, f.named) for f in figs}
    assert kinds["bare-id"] == ("figure", True)
    assert kinds["camera-map"] == ("figure", False)      # names its own paths
    assert kinds["tab-onset-dates"] == ("table", False)
    assert kinds["station-photo"] == ("figure", False)
    assert kinds["ice-sweep"] == ("figure", False)
    assert kinds["onset-table"] == ("table", False)
    assert kinds["costs"] == ("table", False)


def test_manifest_table_and_missing_slots(roots):
    fig = parse_figure_list("- **Figure done** — the done one.\n")[0]
    fake = {"id": "done", "title": "Done"}
    got = slot(fig, 3, roots, "01-p2", lookup=lambda fid: fake if fid == "done" else None)
    assert got["kind"] == "manifest" and got["address"] == "figures/done"
    assert got["figure"] is fake and got["number"] == 3 and got["after_pid"] == "01-p2"
    assert got["kind_of"] == "figure"
    missing = slot(parse_figure_list("- **Figure gone** — x.\n")[0], 1, roots,
                   lookup=lambda fid: None)
    assert missing["kind"] == "missing" and missing["wanted"] == "gone"
    loose = slot(parse_figure_list("- **[FIG: Station photo]** — x.\n")[0], 1, roots,
                 lookup=lambda fid: None)
    assert loose["kind"] == "placeholder"            # not named: falls back as before
    # A table entry with its own path (F3) resolves like a figure would: "file"/"gallery",
    # never dropped to the "table" box unless nothing resolves. It is still never looked up in
    # the manifest, even when lookup() is given (a table id never collides with a figure id).
    table = slot(parse_figure_list("- **Table t1** (`maps/sites.png`) — x.\n")[0], 1, roots,
                 lookup=lambda fid: (_ for _ in ()).throw(AssertionError("tables never look up")))
    assert table["kind"] == "file" and table["kind_of"] == "table"
    assert table["src"] == "/files/figs/maps/sites.png"
    table_no_path = slot(parse_figure_list("- **Table t2** — no path here.\n")[0], 1, roots)
    assert table_no_path["kind"] == "table" and table_no_path["kind_of"] == "table"
    plain = slot(parse_figure_list("- **Figure camera** (`maps/sites.png`) — x.\n")[0], 1, roots)
    assert plain["kind"] == "file"                   # no figures module: unchanged


def test_named_figure_with_its_own_path_still_resolves_as_a_manifest_slot(roots):
    """F8: a **Figure <id>** entry whose id IS in the manifest is a manifest slot whatever
    paths it names itself (spec §4.1 "whatever paths the entry itself names") -- the doc's own
    `own/path.png` is not even consulted."""
    fig = parse_figure_list("- **Figure done** (`own/path.png`) — the done one.\n")[0]
    assert fig.paths == ["own/path.png"] and fig.named is False   # names its own path
    fake = {"id": "done", "title": "Done"}
    got = slot(fig, 1, roots, lookup=lambda fid: fake if fid == "done" else None)
    assert got["kind"] == "manifest" and got["address"] == "figures/done"
    assert got["figure"] is fake
    assert "src" not in got and "images" not in got   # the doc's own path is never resolved


def test_slot_shapes(roots):
    figs = {f.fid: f for f in parse_figure_list(
        "- **Figure camera_map** (`maps/sites.png`) — Map.\n"
        "- [Fig: sweep — Candidates] `sweep/`\n"
        "- **[FIG: Missing]** — Not made yet.\n")}
    one = slot(figs["camera-map"], 1, roots, after_pid="02-p1")
    assert one["kind"] == "file" and one["src"] == "/files/figs/maps/sites.png"
    assert one["number"] == 1 and one["after_pid"] == "02-p1"
    gallery = slot(figs["sweep"], 2, roots)
    assert gallery["kind"] == "gallery"
    assert [im["name"] for im in gallery["images"]] == ["a.png", "b.png"]
    assert gallery["images"][0]["src"] == "/files/figs/sweep/a.png"
    missing = slot(figs["missing"], 3, roots)
    assert missing["kind"] == "placeholder"
    assert missing["wanted"] == "no path given in the document"
    assert missing["after_pid"] is None
