"""Tests for path resolution (resolve.py) and the figures module's items (module.py)."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from helpers import get_json, running_server
from lectern.check import check_project
from lectern.context import load_context
from lectern.errors import ConfigError, NotFound
from lectern.modules.figures import module as figures_module
from lectern.modules.figures.manifest import FigurePath
from lectern.modules.figures.resolve import images_in, resolve

CONFIG = r"""
[project]
title = "Figures test"

[people.AB]
name = "A. Researcher"
role = "reviewer"

[people.AI]
name = "Assistant"
role = "agent"

[roots]
project = "."
ref = "ref"
out = "out"

[modules.reviewer]
enabled = true
documents = "docs/*.md"
id_pattern = "^(?P<id>\\d{2})-"
figure_list_heading = "Figures"

[modules.figures]
enabled = true
manifest = "figures.md"
reference_label = "Original"
current_label = "This work"
scan = ["out:", "ref:"]
"""

MANIFEST = """\
# Figures

### done: A final figure
- **Status:** final
- **Key:** yes
- **Reference:** `ref:a.png`, `ref:b.png` two panels
- **Final:** `out/final.png`
- **Made by:** `make.py`

### pick: Candidates only
- **Status:** candidate
- **Reference:** `ref:a.png`
- **Candidates:**
  - `out:sweep/` — the sweep
  - `out:gone.png` — deleted since

### later: Not made
- **Status:** to-make
- **Reference:** `nowhere:x.png`
- **To make:** needs $x_0$ data
"""

DOC = """\
# Results

Some text.

## Figures

- **Figure done** — the done one.
"""


def png(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "p"
    (root / "docs").mkdir(parents=True)
    (root / "lectern.toml").write_text(CONFIG, encoding="utf-8")
    (root / "figures.md").write_text(MANIFEST, encoding="utf-8")
    (root / "docs" / "01-results.md").write_text(DOC, encoding="utf-8")
    for rel in ("ref/a.png", "ref/b.png", "out/final.png", "out/sweep/x.png",
                "out/sweep/y.png", "out/loose.png", "out/.hidden/h.png"):
        png(root / rel)
    (root / "out" / "sweep" / "y.svg").write_text("<svg/>", encoding="utf-8")
    (root / "out" / "sweep" / "z.svg").write_text("<svg/>", encoding="utf-8")
    return root


def test_images_in_pairs_svg_siblings(project):
    pairs = [(a.name, b.name if b else None) for a, b in images_in(project / "out" / "sweep")]
    assert pairs == [("x.png", None), ("y.png", "y.svg"), ("z.svg", None)]


def test_resolve_file_dir_and_errors(project):
    roots = {"ref": project / "ref", "out": project / "out"}
    (one,) = resolve(roots, FigurePath("ref", "a.png", "n $x$"))
    assert one["src"] == "/files/ref/a.png" and one["svg_src"] is None and one["error"] is None
    assert one["name"] == "a.png" and one["note"] == "n $x$" and "x" in one["note_html"]
    sweep = resolve(roots, FigurePath("out", "sweep/", "s"))
    assert [im["path"] for im in sweep] == ["sweep/x.png", "sweep/y.png", "sweep/z.svg"]
    assert sweep[1]["svg_src"] == "/files/out/sweep/y.svg"
    assert sweep[1]["svg_path"] == "sweep/y.svg"
    assert all(im["note"] == "s" for im in sweep)
    (bad,) = resolve(roots, FigurePath("out", "gone.png"))
    assert bad["src"] is None and bad["error"] == "not found: out:gone.png"
    (unknown,) = resolve(roots, FigurePath("nowhere", "x.png"))
    assert unknown["error"] == "unknown root 'nowhere'"
    (bare,) = resolve(roots, FigurePath(None, "x.png"))
    assert bare["error"] == "`x.png` has no root: prefix"
    (escape,) = resolve(roots, FigurePath("out", "../ref/a.png"))   # outside its root
    assert escape["src"] is None and escape["error"] == "not found: out:../ref/a.png"
    (whole,) = resolve({"r": project / "ref" / "a.png"}, FigurePath("r", ""))
    assert whole["error"]


def test_items_and_item(project):
    ctx = load_context(project)
    fig = ctx.module("figures")
    assert fig.item_ids() == ["done", "pick", "later"]
    assert fig.labels == {"reference": "Original", "current": "This work"}
    done = fig.item("done")
    assert done["address"] == "figures/done" and done["status"] == "final" and done["key"]
    assert [im["path"] for im in done["reference"]] == ["a.png", "b.png"]
    assert done["final"]["error"] == "`out/final.png` has no root: prefix"
    assert done["current"]["mode"] == "to-make"          # the final did not resolve
    assert done["labels"] == {"reference": "Original", "current": "This work"}
    assert done["made_by"] == "`make.py`"                # caption_html: escaped, not rendered
    pick = fig.item("pick")
    assert pick["current"]["mode"] == "candidates"
    assert [im["path"] for im in pick["current"]["images"]] == \
        ["sweep/x.png", "sweep/y.png", "sweep/z.svg", "gone.png"]
    assert any("gone.png" in p for p in pick["problems"])
    later = fig.item("later")
    assert later["current"] == {"mode": "to-make", "images": []}
    assert "x_0" in later["to_make"]
    with pytest.raises(NotFound):
        fig.item("nope")
    summaries = fig.items()
    assert [s["id"] for s in summaries] == ["done", "pick", "later"]
    s = summaries[1]
    assert s["address"] == "figures/pick" and s["module"] == "figures"
    assert s["thumb"]["reference"]["path"] == "a.png"
    assert s["thumb"]["current"]["path"] == "sweep/x.png"
    assert s["badges"] == [] and s["used_in"] == []


def test_rootless_path_problem_is_not_duplicated(project):
    done = load_context(project).module("figures").item("done")
    message = "`out/final.png` has no root: prefix"
    assert done["problems"].count(message) == 1


def test_final_resolving_wins(project):
    (project / "figures.md").write_text(
        MANIFEST.replace("`out/final.png`", "`out:final.png`"), encoding="utf-8")
    done = load_context(project).module("figures").item("done")
    assert done["current"]["mode"] == "final"
    assert [im["path"] for im in done["current"]["images"]] == ["final.png"]


def test_lookup_parses_once_and_resolves_on_demand(project):
    get = load_context(project).module("figures").lookup()
    assert get("pick")["current"]["mode"] == "candidates"
    assert get("nope") is None


def test_figure_threads_use_the_default_store(project):
    ctx = load_context(project)
    ctx.threads.create("figures/pick", text="Use the second one.", author="AB", sha="")
    assert (project / "reviews" / "figures" / "pick.md").is_file()
    assert ctx.module("figures").items()[1]["badges"] == [{"kind": "open-threads", "count": 1}]


def test_open_figure_thread_is_owed_through_the_thread_service(project):
    """The figures module's owes() is deliberately empty: an open thread on
    figures/<id> must still surface as an owed thread, both through list_threads(waiting_on=)
    and through status()'s per-person "threads" owes, exactly like a reviewer thread."""
    from lectern.status import status

    ctx = load_context(project)
    # AB (reviewer) opens the thread; the counterpart role (agent) then owes the reply.
    ctx.threads.create("figures/pick", text="Use the second one.", author="AB", sha="")

    listed = ctx.threads.list_threads(waiting_on="AI")["threads"]
    assert any(t["address"] == "figures/pick" for t in listed)
    assert not any(t["address"] == "figures/pick"
                  for t in ctx.threads.list_threads(waiting_on="AB")["threads"])

    people = {p["key"]: p for p in status(ctx)["people"]}
    ai_owes = people["AI"]["owes"]
    entry = next((o for o in ai_owes if o["address"] == "figures/pick"), None)
    assert entry is not None and entry["kind"] == "threads" and entry["count"] == 1
    assert not any(o["address"] == "figures/pick" for o in people["AB"]["owes"])


DOC2 = """\
# Methods

Text.

## Figures

- **Table t1** — a table first.
- **Figure pick** — pick.
- **Figure done** — done again.
- **Figure ghost** — not in the manifest.
"""


def test_uses_numbering_and_order(project):
    (project / "docs" / "02-methods.md").write_text(DOC2, encoding="utf-8")
    ctx = load_context(project)
    uses = ctx.module("reviewer").figure_uses()
    assert uses["done"] == [{"address": "reviewer/01", "title": "01 Results", "number": 1,
                             "order": 0, "strict": True},
                            {"address": "reviewer/02", "title": "02 Methods", "number": 2,
                             "order": 2, "strict": True}]
    assert uses["pick"] == [{"address": "reviewer/02", "title": "02 Methods", "number": 1,
                             "order": 1, "strict": True}]
    assert "ghost" in uses
    fig = ctx.module("figures")
    assert [s["id"] for s in fig.items()] == ["done", "pick", "later"]
    assert fig.item("pick")["used_in"] == uses["pick"]
    assert "ghost" not in {s["id"] for s in fig.items()}
    item = ctx.module("reviewer").item("02")
    slots = [(f["kind"], f["number"]) for f in item["figures"]]
    assert slots == [("table", 1), ("manifest", 1), ("manifest", 2), ("missing", 3)]
    assert item["figures"][1]["figure"]["current"]["mode"] == "candidates"
    assert item["figures"][1]["open_threads"] == 0


def test_placed_figures_without_an_order_sort_by_number(project, monkeypatch):
    """Placed figures sort by `order`, falling back to `number` for a use that
    has none (a reviewer whose figure_uses predates `order`)."""
    ctx = load_context(project)
    use = {"address": "reviewer/01", "title": "01 Results"}
    monkeypatch.setattr(ctx.module("reviewer"), "figure_uses", lambda: {
        "done": [dict(use, number=2)], "pick": [dict(use, number=1)]})
    assert [s["id"] for s in ctx.module("figures").items()] == ["pick", "done", "later"]


def test_reviewer_without_figures_module_is_unchanged(project):
    text = (project / "lectern.toml").read_text(encoding="utf-8")
    (project / "lectern.toml").write_text(
        text.replace("[modules.figures]\nenabled = true", "[modules.figures]\nenabled = false"),
        encoding="utf-8")
    item = load_context(project).module("reviewer").item("01")
    assert [f["kind"] for f in item["figures"]] == ["placeholder"]


@pytest.mark.parametrize("extra, message", [
    ('scan = ["nowhere:"]', "unknown root"),
    ('scan = "out:"', "must be a list"),
    ('scan = ["out"]', "root:dir"),
    ('reference_label = ""', "reference_label"),
])
def test_config_errors(project, extra, message):
    # A bare append (`CONFIG + extra`) would land `reference_label` twice in the same TOML
    # table, which tomllib refuses as a duplicate key before our own validation ever runs
    # ("Cannot overwrite a value", no field name in the message) -- replace the existing
    # line instead, for both mutated keys, so each case reaches FiguresModule's own check.
    if extra.startswith("scan"):
        text = CONFIG.replace('scan = ["out:", "ref:"]', extra)
    else:
        text = CONFIG.replace('reference_label = "Original"', extra)
    (project / "lectern.toml").write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_context(project)


def test_unclaimed(project):
    got = load_context(project).module("figures").unclaimed()
    flat = {(g["dir"], im["path"]) for g in got["groups"] for im in g["images"]}
    # Claimed: ref/a.png, ref/b.png (reference) and the whole out/sweep/ directory (candidate).
    # out/final.png is named without a root prefix, so it claims nothing. .hidden is skipped.
    assert flat == {("out:", "final.png"), ("out:", "loose.png")}
    assert got["truncated"] is False


def test_unclaimed_cap(project, monkeypatch):
    monkeypatch.setattr(figures_module, "MAX_SCAN", 1)
    got = load_context(project).module("figures").unclaimed()
    assert got["truncated"] is True
    assert sum(len(g["images"]) for g in got["groups"]) == 1


def test_route(project):
    ctx = load_context(project)
    with running_server(ctx) as port:
        status, body = get_json(port, "/api/figures/unclaimed")
    assert status == 200 and body["truncated"] is False and body["groups"]


def test_home_card(project):
    (project / "docs" / "02-methods.md").write_text(DOC2, encoding="utf-8")
    card = load_context(project).module("figures").home_card()
    rows = {r["label"]: r["detail"] for r in card["rows"]}
    assert card["module"] == "figures" and card["title"] == "Figures"
    assert rows == {"Final": "1", "Candidate": "1", "To make": "1", "Unplaced": "1",
                    "Key": "1", "Problems": rows["Problems"]}
    assert int(rows["Problems"]) >= 3
    assert all(r["address"] == "figures" for r in card["rows"])
    assert card["tile"] == {"label": "Figures", "value": "1/3",
                            "detail": "final · 1 to make · 1 candidate"}


def test_check(project):
    (project / "docs" / "02-methods.md").write_text(DOC2, encoding="utf-8")
    problems = load_context(project).module("figures").check()
    joined = "\n".join(problems)
    assert "done: `out/final.png` has no root: prefix" in joined
    assert "pick: not found: out:gone.png" in joined
    assert "later: unknown root 'nowhere'" in joined
    assert "reviewer/02 cites Figure ghost, which the manifest lacks" in joined
    assert any(p.startswith("modules.figures: ") for p in check_project(load_context(project)))


def test_check_does_not_duplicate_the_rootless_problem(project):
    # The reader already reports a rootless path (with its manifest line); the module's own
    # resolve loop must not add a second, line-less copy of the same message.
    (project / "docs" / "02-methods.md").write_text(DOC2, encoding="utf-8")
    problems = load_context(project).module("figures").check()
    count = sum(1 for p in problems if "`out/final.png` has no root: prefix" in p)
    assert count == 1, problems


def test_check_and_items_with_reviewer_disabled(project):
    # With the reviewer module off entirely,
    # `_all_uses()` returns {} (module.py already guards `reviewer is None`), so items() should
    # fall back to manifest order with no used_in, and check() should raise no "cites Figure"
    # cross-check problems (there is nothing to cross-check against).
    text = (project / "lectern.toml").read_text(encoding="utf-8")
    (project / "lectern.toml").write_text(
        text.replace("[modules.reviewer]\nenabled = true", "[modules.reviewer]\nenabled = false"),
        encoding="utf-8")
    fig = load_context(project).module("figures")
    summaries = fig.items()
    assert [s["id"] for s in summaries] == ["done", "pick", "later"]
    assert all(s["used_in"] == [] for s in summaries)
    problems = fig.check()
    assert not any("cites Figure" in p for p in problems)


def make_junction(link, target):
    # Same recipe as test_reviewer_figures.py::test_resolve_kind_through_a_junction_root.
    if sys.platform == "win32":
        ok = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                            capture_output=True).returncode == 0
    else:
        link.symlink_to(target, target_is_directory=True)
        ok = True
    assert ok, "could not create a junction/symlink"


def test_unclaimed_skips_a_junction_that_escapes_its_root(project, tmp_path):
    outside = tmp_path / "outside"
    png(outside / "secret.png")
    make_junction(project / "out" / "escape", outside)
    got = load_context(project).module("figures").unclaimed()
    flat = {(g["dir"], im["path"]) for g in got["groups"] for im in g["images"]}
    assert flat == {("out:", "final.png"), ("out:", "loose.png")}
    assert got["truncated"] is False
    assert not any("secret" in im["path"] for g in got["groups"] for im in g["images"])


def test_unclaimed_terminates_on_a_self_referential_junction(project):
    make_junction(project / "out" / "loop", project / "out")
    got = load_context(project).module("figures").unclaimed()
    flat = {(g["dir"], im["path"]) for g in got["groups"] for im in g["images"]}
    assert flat == {("out:", "final.png"), ("out:", "loose.png")}
    assert got["truncated"] is False
