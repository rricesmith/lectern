import pytest

from helpers import get_json, running_server
from lectern.check import check_project
from lectern.context import load_context
from lectern.errors import ConfigError, NotFound
from lectern.modules.runs import records
from lectern.status import home

KEPT = "2026-01-12-b"

RECORD = """---
title: A run
started: 2026-02-01T09:30
finished: 2026-02-01T10:00
exit: 0
series: sweep-1
status: kept
author: AI
---

## Purpose

Find out
whether it works.

Second paragraph.

## Config

- seed: 4
- `project:data/stations.csv` sha256 abcd
- threshold:
  0.9

## Metrics

- error (rms): 0.12
- none of these: has a backtick `x`

## Conclusions

- none
"""


@pytest.fixture
def ctx(example_project):
    return load_context(example_project)


def runs_dir(project):
    return project / "lectern" / "runs"


def write_run(project, run_id, text):
    path = runs_dir(project) / run_id / "run.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# -- the format -------------------------------------------------------------------------------

def test_parse_a_record():
    run = records.parse(RECORD, "r1")
    assert run.problems == []
    assert (run.title, run.started, run.date, run.finished, run.exit) == (
        "A run", "2026-02-01T09:30", "2026-02-01", "2026-02-01T10:00", 0)
    assert (run.series, run.status, run.author) == ("sweep-1", "kept", "AI")
    assert run.text["Purpose"] == ["Find out whether it works.", "Second paragraph."]
    assert run.lists["Config"] == ["seed: 4", "`project:data/stations.csv` sha256 abcd",
                                   "threshold: 0.9"]
    assert run.pairs("Config") == [("seed", "4"), ("threshold", "0.9")]
    # the name of a pair holds no backtick; its value may
    assert run.pairs("Metrics") == [("error (rms)", "0.12"),
                                    ("none of these", "has a backtick `x`")]
    assert run.lists["Conclusions"] == []           # `- none` alone is an empty list
    assert records.refs(run.lists["Config"][1]) == ["project:data/stations.csv"]


def test_the_defaults_and_what_is_required():
    run = records.parse("---\nstarted: 2026-02-01\n---\n", "r2")
    assert run.status == "scratch" and run.title == "r2" and run.date == "2026-02-01"
    assert run.problems == ["front matter: 'title' is required"]
    run = records.parse("---\ntitle: T\n---\n", "r3")
    assert run.problems == ["front matter: 'started' is required"]


@pytest.mark.parametrize("front, fragment", [
    ("status: done", "status 'done' must be one of"),
    ("finished: yesterday", "finished 'yesterday' must be YYYY-MM-DD"),
    ("exit: ok", "exit 'ok' must be a whole number"),
    ("series: a b", "series 'a b' may hold only"),
    ("superseded_by: r9", "superseded_by is set but the status is not 'superseded'"),
    ("author: 1x", "author '1x' is not a person key"),
    ("id: other", "does not match the directory name"),
    ("colour: red", "unknown key 'colour'"),
])
def test_front_matter_problems(front, fragment):
    text = f"---\ntitle: T\nstarted: 2026-02-01\n{front}\n---\n"
    problems = records.parse(text, "r1").problems
    assert any(fragment in p for p in problems), problems


def test_body_problems_never_hide_the_run():
    text = ("---\ntitle: T\nstarted: 2026-02-01\n---\nstray\n## Purpose\n\nOk.\n"
            "## Purpose\n\nAgain.\n## Results\n\n- x\n## Outputs\n\nnot a bullet\n")
    run = records.parse(text, "r1")
    assert run.text["Purpose"] == ["Ok."] and run.lists["Outputs"] == []
    assert run.problems == ["line 5: text before the first section",
                            "line 9: duplicate section 'Purpose' (ignored)",
                            "line 12: unknown section 'Results' (ignored)",
                            "line 17: Outputs holds '- ' list items only"]
    assert records.parse("no front matter", "r1").problems[0].startswith("no front matter")
    assert records.parse("---\ntitle: T\n", "r1").problems == [
        "front matter: no closing '---' line"]


def test_blocks_render_code_and_keep_the_text_the_page_reads():
    run = records.parse(RECORD, "r1")
    blocks = records.build_blocks(run)
    assert [(b["pid"], b["section"], b["index"], b["tag"]) for b in blocks[:3]] == [
        ("r1-p1", "Purpose", 0, "p"), ("r1-p2", "Purpose", 1, "p"), ("r1-p3", "Config", 0, "span")]
    ref = blocks[3]
    assert ref["html"] == "<code>project:data/stations.csv</code> sha256 abcd"
    assert ref["text"] == "project:data/stations.csv sha256 abcd"
    assert records.inline_html("a < `b<c>` & $x$") == (
        'a &lt; <code>b&lt;c&gt;</code> &amp; <span class="math" data-display="0">x</span>')


# -- the reader and the module ----------------------------------------------------------------

def test_items_newest_first(ctx):
    items = ctx.module("runs").items()
    assert [(i["id"], i["status"], i["series"]) for i in items] == [
        ("2026-01-14-a", "key", ""), (KEPT, "kept", "cover-sweep"),
        ("2026-01-11-b", "failed", "cover-sweep"), ("2026-01-11-a", "scratch", "cover-sweep"),
        ("2026-01-09-a", "superseded", "cover-sweep")]
    kept = items[1]
    assert kept["metrics"] == [["shift per step (days)", "0.6"], ["unusable fraction", "0.21"]]
    assert kept["params"] == [["threshold", "0.80-0.95"], ["seed", "17"]]
    assert kept["badges"] == [{"kind": "open-threads", "count": 1},
                              {"kind": "stale", "state": "stale"}]
    assert kept["fresh"] == {"state": "stale", "reasons": 2, "pending": True}
    assert items[2]["fresh"] is None          # only kept and key runs are assessed


def test_a_directory_without_a_record_or_a_file_beside_them_is_not_a_run(ctx, example_project):
    (runs_dir(example_project) / "notes").mkdir()
    (runs_dir(example_project) / "loose.md").write_text("x", encoding="utf-8")
    assert "notes" not in ctx.module("runs").item_ids()


def test_one_item(ctx):
    item = ctx.module("runs").item(KEPT)
    assert item["source"] == f"lectern/runs/{KEPT}/run.md" and item["sha"]
    assert item["exit"] == 0 and item["finished"] == "2026-01-12T14:41"
    assert item["superseded_by"] is None
    assert item["replaces"] == [{"id": "2026-01-09-a",
                                 "title": "Cover sweep, thresholds 0.70-0.85"}]
    outputs = item["lists"]["Outputs"]
    assert outputs[0]["refs"] == [{"ref": "figures:sweep/a-cover.png", "kind": "path",
                                   "href": "/files/figures/sweep/a-cover.png",
                                   "exists": True, "image": True, "root": "figures"}]
    code = item["lists"]["Code"][0]["refs"][0]
    assert (code["kind"], code["exists"], code["root"]) == ("commit", True, None)
    inputs = item["lists"]["Inputs"][0]["refs"][0]
    assert (inputs["href"], inputs["image"]) == ("/files/project/data/stations.csv", False)
    assert [b["section"] for b in item["blocks"]].count("Assumptions") == 2
    older = ctx.module("runs").item("2026-01-09-a")
    assert older["superseded_by"] == {"id": KEPT, "title": "Cover sweep, thresholds 0.80-0.95"}
    with pytest.raises(NotFound):
        ctx.module("runs").item("2030-01-01-a")
    with pytest.raises(NotFound):
        ctx.module("runs").item("..")


def test_a_run_thread_anchors_to_its_block(ctx):
    (thread,) = ctx.threads.list_threads(targets=[f"runs/{KEPT}"])["threads"]
    assert thread["file"] == f"lectern/runs/{KEPT}-review.md"
    assert thread["waiting_on"] == ["AI"]
    blocks = {b["pid"]: b["text"] for b in ctx.module("runs").item(KEPT)["blocks"]}
    assert thread["anchor"]["quote"] in blocks[thread["anchor"]["pid"]]
    out = ctx.threads.create(f"runs/{KEPT}", text="Which commit?", author="AB",
                             sha=ctx.threads.target(f"runs/{KEPT}")["sha"])
    assert out["file"] == f"lectern/runs/{KEPT}-review.md"


def test_home_card_and_activity(ctx):
    runs = ctx.module("runs")
    card = runs.home_card()
    assert card["tile"] == {"label": "Runs", "value": "2", "detail": "kept · 1 scratch · 1 failed"}
    assert card["rows"] == [
        {"label": "Other runs", "address": "runs", "badges": [], "detail": "1 run, 1 kept"},
        {"label": "cover-sweep", "address": "runs", "badges": [], "detail": "4 runs, 1 kept"}]
    entries = runs.activity()
    assert [(e["title"], e["detail"]) for e in entries] == [
        ("Onset map, 2025 season", "key"),
        ("Cover sweep, thresholds 0.80-0.95", "kept · cover-sweep"),
        ("Cover sweep, thresholds 0.70-0.85", "superseded · cover-sweep"),
        ("2 runs", "1 scratch, 1 failed · cover-sweep")]
    assert entries[3]["address"] == "runs" and entries[3]["date"] == "2026-01-11T09:30"
    assert "runs/2026-01-14-a" in [e["address"] for e in home(ctx)["activity"]]


def test_check(ctx, example_project):
    assert ctx.module("runs").check() == []
    write_run(example_project, "bad", "---\ntitle: Bad\nstarted: 2026-02-02\n"
              "status: superseded\nauthor: ZZ\n---\n\n## Inputs\n\n- `nowhere:x.csv`\n"
              "- `project:data/missing.csv`\n- `https://example.org/x`\n- `a: b`\n")
    write_run(example_project, "worse", "---\ntitle: Worse\nstarted: 2026-02-03\n"
              "status: superseded\nsuperseded_by: gone\n---\n")
    problems = ctx.module("runs").check()
    assert problems == [
        "lectern/runs/worse/run.md: superseded_by 'gone' is not a run",
        "lectern/runs/bad/run.md: a superseded run names the run that replaced it "
        "(superseded_by)",
        "lectern/runs/bad/run.md: author 'ZZ' is not in [people]",
        "lectern/runs/bad/run.md: Inputs: `nowhere:x.csv`: unknown root 'nowhere'",
        "lectern/runs/bad/run.md: Inputs: `project:data/missing.csv`: not found"]
    assert any(p.startswith("modules.runs: ") for p in check_project(ctx))


def test_reader_options(example_project):
    cfg = example_project / "lectern.toml"
    text = cfg.read_text(encoding="utf-8")
    cfg.write_text(text.replace("[modules.runs]\nenabled = true",
                                '[modules.runs]\ndir = "../elsewhere"'), encoding="utf-8")
    with pytest.raises(ConfigError, match="modules.runs.dir"):
        load_context(example_project)
    cfg.write_text(text.replace("[modules.runs]\nenabled = true",
                                '[modules.runs]\ncolour = "red"'), encoding="utf-8")
    with pytest.raises(ConfigError, match="unknown option"):
        load_context(example_project)
    (example_project / "records").mkdir()
    (runs_dir(example_project) / KEPT).rename(example_project / "records" / KEPT)
    cfg.write_text(text.replace("[modules.runs]\nenabled = true",
                                '[modules.runs]\ndir = "records"'), encoding="utf-8")
    ctx = load_context(example_project)
    assert ctx.module("runs").item_ids() == [KEPT]
    out = ctx.threads.create(f"runs/{KEPT}", text="Here?", author="AB",
                             sha=ctx.threads.target(f"runs/{KEPT}")["sha"])
    assert out["file"] == f"records/{KEPT}-review.md"


def test_runs_over_http(ctx):
    with running_server(ctx) as port:
        status, items = get_json(port, "/api/runs/items")
        assert status == 200 and items[0]["id"] == "2026-01-14-a"
        status, item = get_json(port, f"/api/runs/items/{KEPT}")
        assert status == 200 and item["blocks"] and item["lists"]["Outputs"]
        assert get_json(port, "/api/runs/items/2030-01-01-a")[0] == 404
        status, home_data = get_json(port, "/api/home")
        tiles = [c["tile"]["label"] for c in home_data["cards"] if "tile" in c]
        assert status == 200 and "Runs" in tiles


def test_the_agent_guide_has_the_run_action_only_when_the_module_is_on(ctx, example_project):
    from lectern.guide import render_agent_guide
    text = render_agent_guide(ctx)
    assert "### Record a run" in text
    assert "`lectern/runs/<id>/run.md`" in text
    assert "| Runs: records | `lectern/runs/` |" in text
    config = example_project / "lectern.toml"
    config.write_text(config.read_text(encoding="utf-8").replace(
        "[modules.runs]\nenabled = true", "[modules.runs]\nenabled = false"), encoding="utf-8")
    assert "Record a run" not in render_agent_guide(load_context(example_project))
