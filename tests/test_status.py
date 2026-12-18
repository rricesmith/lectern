import pytest

from helpers import get_json, running_server, with_broken_module
from lectern.context import load_context
from lectern.errors import ConfigError
from lectern.plugins import Registry, module
from lectern.status import home, status

CP = "checkpoints/2026-01-12-a"


def test_a_failing_owes_is_isolated(example_project, capsys):
    ctx = with_broken_module(example_project, ["owes"])
    data = status(ctx)
    assert data["errors"] == [{"module": "broken", "error": "ValueError: boom"}]
    ab = data["people"][0]
    assert {"kind": "decide", "what": "Decide: Use the 1991–2020 mean as the reference period.",
            "address": CP, "n": 1} in ab["owes"]
    err = capsys.readouterr().err
    assert "ValueError" in err and "boom" in err


def test_a_failing_home_card_is_isolated(example_project):
    ctx = with_broken_module(example_project, ["home_card"])
    data = home(ctx)
    assert data["status"]["errors"] == []
    modules = [c["module"] for c in data["cards"]]
    assert modules == ["reviewer", "figures", "runs", "broken"]
    broken_card = data["cards"][modules.index("broken")]
    assert broken_card == {"module": "broken", "title": "Broken", "error": "ValueError: boom"}
    # the other cards, and the activity, are intact
    assert data["cards"][0]["title"] == "Reviewer"
    assert CP in [e["address"] for e in data["activity"]]


def test_a_failing_activity_is_isolated(example_project, capsys):
    ctx = with_broken_module(example_project, ["activity"])
    entries = home(ctx)["activity"]
    assert entries[0] == {"date": "", "kind": "error", "module": "broken",
                          "title": "Broken: ValueError: boom", "address": "broken"}
    assert [e["address"] for e in entries[1:4]] == ["runs/2026-01-14-a",
                                                    "runs/2026-01-12-b", CP]
    assert "boom" in capsys.readouterr().err


def test_activity_is_newest_first_and_capped(example_project):
    ctx = load_context(example_project)
    ctx.modules["reviewer"].activity = lambda: [
        {"date": f"2026-01-{d:02d}", "kind": "edit", "title": f"Edit {d}",
         "address": "reviewer/01"} for d in range(1, 21)]
    entries = home(ctx)["activity"]
    assert len(entries) == 12
    dates = [e["date"] for e in entries]
    assert dates == sorted(dates, reverse=True)
    # a tie keeps nav order: the checkpoint before the edit of the same day
    assert [e["module"] for e in entries if e["date"] == "2026-01-12"] == [
        "checkpoints", "reviewer"]


def test_no_failures_yields_an_empty_errors_list(example_project):
    ctx = with_broken_module(example_project, [])
    assert status(ctx)["errors"] == []
    assert home(ctx)["status"]["errors"] == []


def test_status_for_the_example_project(example_project):
    data = status(load_context(example_project))
    ab, ai = data["people"]
    assert (ab["key"], ab["name"], ab["role"]) == ("AB", "A. Researcher", "reviewer")
    assert ab["owes"] == [
        {"kind": "threads", "what": "2 threads on Overview", "address": "reviewer/01",
         "count": 2},
        {"kind": "threads", "what": "3 threads on Results", "address": "reviewer/03",
         "count": 3},
        {"kind": "decide", "what": "Decide: Use the 1991–2020 mean as the reference period.",
         "address": CP, "n": 1},
        {"kind": "decide", "what": "Decide: Drop the 1978 station record.", "address": CP,
         "n": 2},
        {"kind": "declared", "what": "send the station list to the co-author.",
         "address": CP},
        {"kind": "approve-check",
         "what": "Approve check on Cover sweep, thresholds 0.80-0.95: The station list gained "
                 "two rows after this run; the sweep reads neither of them.",
         "address": "runs/2026-01-12-b", "n": 1},
    ]
    assert ai["owes"] == [
        {"kind": "threads", "what": "1 thread on Onset series extended", "address": CP,
         "count": 1},
        {"kind": "threads", "what": "1 thread on Overview", "address": "reviewer/01",
         "count": 1},
        {"kind": "threads", "what": "1 thread on Results", "address": "reviewer/03",
         "count": 1},
        {"kind": "threads", "what": "1 thread on Discussion", "address": "reviewer/04",
         "count": 1},
        {"kind": "threads", "what": "1 thread on Cover sweep, thresholds 0.80-0.95",
         "address": "runs/2026-01-12-b", "count": 1},
        {"kind": "apply", "what": "Apply: Show the trend line on the results figure.",
         "address": CP, "n": 3},
        {"kind": "declared", "what": "regenerate the cover figure with the new reference period.",
         "address": CP},
        {"kind": "check-run", "what": "Check run Onset map, 2025 season "
                                      "(project:data/stations.csv changed since the run)",
         "address": "runs/2026-01-14-a"},
    ]


def test_a_project_without_checkpoints_still_has_status_and_home(notes_project):
    ctx = load_context(notes_project)
    assert status(ctx) == {"people": [
        {"key": "AB", "name": "A. Researcher", "role": "reviewer", "owes": []},
        {"key": "AI", "name": "Assistant", "role": "agent", "owes": []}], "errors": []}
    ctx.threads.create("notes/alpha", text="Question?", author="AB", sha="")
    data = home(ctx)
    assert data["cards"] == [] and data["activity"] == [] and data["you"] == "AB"
    assert data["status"]["people"][1]["owes"] == [
        {"kind": "threads", "what": "1 thread on Alpha", "address": "notes/alpha", "count": 1}]


def test_home_cards_in_nav_order(example_project):
    data = home(load_context(example_project))
    assert [c["module"] for c in data["cards"]] == ["reviewer", "figures", "runs"]
    review = data["cards"][0]
    assert review["title"] == "Reviewer"
    assert review["rows"][0] == {"label": "01 Overview", "detail": "drafting",
                                 "address": "reviewer/01",
                                 "badges": [{"kind": "open-threads", "count": 3}]}
    assert [r["label"] for r in review["rows"]] == ["01 Overview", "02 Methods", "03 Results",
                                                    "04 Discussion", "05 Appendix"]
    assert review["tile"] == {"label": "Documents", "value": "5", "detail": "8 open threads"}
    assert data["cards"][1]["tile"]["label"] == "Figures"


def test_status_and_home_over_http(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        code, body = get_json(port, "/api/status")
        assert code == 200 and [p["key"] for p in body["people"]] == ["AB", "AI"]
        code, body = get_json(port, "/api/home")
        assert code == 200 and set(body) == {"you", "status", "cards", "activity"}


def test_home_is_a_reserved_module_name(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "\n[modules.home]\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="reserved"):
        load_context(notes_project)

    @module
    class Home:
        name = "home"

    with pytest.raises(ConfigError, match="reserved"):
        Registry().add(Home, "plugin x.py")


def test_status_never_locates_thread_sources(example_latex_project):
    """status() counts the threads waiting on each person; where a thread is in the source is
    not needed there, so the reader is never asked. A listing still locates."""
    ctx = load_context(example_latex_project)
    reviewer = ctx.module("reviewer")
    locators, calls = reviewer.source_locators, []

    def counting(item_ids):
        calls.append(list(item_ids))
        return locators(item_ids)
    reviewer.source_locators = counting
    owes = [o for p in status(ctx)["people"] for o in p["owes"]]
    assert [o["address"] for o in owes if o["kind"] == "threads"] == ["reviewer/method"]
    assert calls == []
    assert [t["source"] for t in ctx.threads.list_threads(with_sources=False)["threads"]] == [
        None]
    assert calls == []
    (thread,) = ctx.threads.list_threads()["threads"]
    assert calls == [["method"]] and thread["source"]["path"] == "chapters/method.tex"
