import pytest

from lectern import safewrite
from lectern.context import load_context
from lectern.errors import BadRequest, ConfigError, Conflict, NotFound
from lectern.modules.checkpoints import records
from lectern.modules.checkpoints.reader import (MarkdownCheckpoints, classify_ref,
                                                validate_draft)

DRAFT = {
    "title": "Onset series extended",
    "summary": "Extended the series.\nTwo choices need a decision.",
    "done": [{"text": "Extended the onset series.",
              "evidence": ["docs/03-results.md", "analysis@3f2a9c1"]},
             {"text": "Rewrote the trend paragraph.",
              "evidence": ["reviewer/03", "https://example.org/lake-ice"]}],
    "decisions": [{"text": "Use the 1991–2020 mean as the reference period."},
                  {"text": "Show the trend line.", "state": "approved", "by": "AB"}],
    "owes": [{"who": "AB", "what": "send the station list to the co-author."}],
    "touched": ["reviewer/03"],
    "next": ["Draft the discussion section."],
    "commits": [{"repo": "analysis", "sha": "3f2a9c1", "subject": "Extend onset series"}],
}


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(records, "today", lambda: "2026-01-12")


@pytest.fixture
def ctx(example_project):
    return load_context(example_project)


@pytest.fixture
def log(ctx):
    return MarkdownCheckpoints(ctx, {"dir": "log"}, "modules.checkpoints")


def test_the_reader_is_a_registered_builtin(ctx):
    assert ctx.registry.reader("markdown-checkpoints", "checkpoint") is MarkdownCheckpoints


def test_create_writes_the_canonical_record(log, example_project):
    rec = log.create(DRAFT, "AI")
    assert rec.id == "2026-01-12-a" and rec.problems == []
    path = example_project / "log" / "2026-01-12-a.md"
    data = path.read_bytes()
    assert b"\r\n" not in data
    assert data.decode("utf-8") == records.serialize(rec)
    assert rec.author == "AI" and rec.date == "2026-01-12"
    assert rec.summary == "Extended the series.\nTwo choices need a decision."
    assert [(d.state, d.by, d.date) for d in rec.decisions] == \
        [("proposed", None, None), ("approved", "AB", "2026-01-12")]
    assert rec.sha == safewrite.read_file(path)[1]
    assert [r.id for r in log.entries()] == ["2026-01-12-a"]
    assert log.get("2026-01-12-a").title == "Onset series extended"
    assert log.check() == []


def test_letter_allocation_skips_existing_files(log, example_project):
    (example_project / "log").mkdir()
    (example_project / "log" / "2026-01-12-a.md").write_text("hand-made\n", encoding="utf-8")
    assert log.create(DRAFT, "AI").id == "2026-01-12-b"
    assert log.create(DRAFT, "AB").id == "2026-01-12-c"
    assert (example_project / "log" / "2026-01-12-a.md").read_text(encoding="utf-8") == \
        "hand-made\n"


def test_letter_allocation_survives_a_race(log, example_project, monkeypatch):
    """The file appears after `new` chose its id but before it writes: it must take the next
    letter and leave the other writer's file alone."""
    real_update = safewrite.update
    raced = []

    def racing_update(path, expect_sha, transform):
        if not raced:
            raced.append(path.name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("the other writer\n", encoding="utf-8")
        return real_update(path, expect_sha, transform)

    monkeypatch.setattr(safewrite, "update", racing_update)
    rec = log.create(DRAFT, "AI")
    assert raced == ["2026-01-12-a.md"] and rec.id == "2026-01-12-b"
    assert (example_project / "log" / "2026-01-12-a.md").read_text(encoding="utf-8") == \
        "the other writer\n"


def test_no_free_letter_is_a_400(log, example_project):
    (example_project / "log").mkdir()
    for letter in "abcdefghijklmnopqrstuvwxyz":
        (example_project / "log" / f"2026-01-12-{letter}.md").write_text("x\n", encoding="utf-8")
    with pytest.raises(BadRequest, match="no free checkpoint id"):
        log.create(DRAFT, "AI")


def test_validation_collects_every_problem(ctx):
    bad = {
        "title": "x" * 121,
        "summary": "one\ntwo\nthree\nfour",
        "done": [{"text": "No refs.", "evidence": []},
                 {"text": "Bad refs.", "evidence": ["missing.txt", "../outside.txt",
                                                    "reviewer/99", "has`tick"]},
                 "not an object"],
        "decisions": [{"text": "Self-approved.", "state": "approved", "by": "AI"},
                      {"text": "Odd state.", "state": "applied"},
                      {"text": "Proposed with a reason.", "reason": "why"},
                      {"text": "Bad reason.", "state": "rejected", "by": "AB",
                       "reason": "has ] bracket"}],
        "owes": [{"who": "ZZ", "what": "nothing"}],
        "touched": ["reviewer/99", "not-an-address"],
        "next": ["two\nlines"],
        "commits": [{"repo": "bad repo", "sha": "xyz", "subject": "s"}],
        "colour": "blue",
    }
    with pytest.raises(BadRequest) as exc:
        validate_draft(ctx, bad, "AI")
    message = str(exc.value)
    expected = ["title: at most 120", "summary: at most 3", "done[0].evidence: required",
                "done[1].evidence[0]", "done[1].evidence[1]",
                "done[1].evidence[2]: no item 'reviewer/99'", "done[1].evidence[3]: may not",
                "done[2]: must be an object", "decisions[0].by", "decisions[1].state",
                "decisions[2]: a proposed decision takes no", "decisions[3].reason",
                "owes[0].who", "touched[0]: no item", "touched[1]: no item",
                "next[0]: must be one line", "commits[0].repo", "commits[0].sha",
                "colour: unknown key"]
    for needle in expected:
        assert needle in message, needle
    assert message.startswith(f"the draft has {len(expected)} problem(s):")


def test_summary_rules(ctx):
    for summary, needle in ((None, "summary: required"), ("   ", "summary: required"),
                            ("fine\n## Heading", "section heading"),
                            ("fine\n---", "front-matter fence")):
        with pytest.raises(BadRequest, match=needle):
            validate_draft(ctx, dict(DRAFT, summary=summary), "AI")
    rec = validate_draft(ctx, dict(DRAFT, summary="\n  one  \n\ntwo\n\n"), "AI")
    assert rec.summary == "  one\n\ntwo"


def test_draft_shape_errors(ctx):
    with pytest.raises(BadRequest, match="draft: must be a JSON object"):
        validate_draft(ctx, ["not", "a", "dict"], "AI")
    with pytest.raises(BadRequest, match="author"):
        validate_draft(ctx, DRAFT, "ZZ")
    with pytest.raises(BadRequest, match="how an empty list is written"):
        validate_draft(ctx, dict(DRAFT, next=["none"]), "AI")


def test_evidence_kinds(ctx):
    assert classify_ref(ctx, "https://example.org/x") == \
        {"ref": "https://example.org/x", "kind": "url", "href": "https://example.org/x"}
    assert classify_ref(ctx, "analysis@3f2a9c1") == \
        {"ref": "analysis@3f2a9c1", "kind": "commit", "href": None}
    assert classify_ref(ctx, "reviewer/02") == \
        {"ref": "reviewer/02", "kind": "address", "href": "#/reviewer/02"}
    assert classify_ref(ctx, "docs/02-methods.md")["href"] == \
        "/files/project/docs/02-methods.md"
    assert classify_ref(ctx, "figures/maps/sites.png")["href"] == \
        "/files/project/figures/maps/sites.png"
    assert classify_ref(ctx, "reviewer/99") == \
        {"ref": "reviewer/99", "kind": "path", "href": None}
    assert classify_ref(ctx, "docs") == {"ref": "docs", "kind": "path", "href": None}
    assert classify_ref(ctx, "../outside.txt")["href"] is None


def test_a_path_under_a_second_root_links_through_the_first_root_containing_it(tmp_path):
    project = tmp_path / "p"
    (project / "data").mkdir(parents=True)
    (project / "data" / "t.csv").write_text("a\n", encoding="utf-8")
    (project / "lectern.toml").write_text(
        '[people.AB]\nname = "A"\nrole = "reviewer"\n\n'
        '[roots]\ndata = "data"\nproject = "."\n', encoding="utf-8")
    ctx = load_context(project)
    assert classify_ref(ctx, "data/t.csv")["href"] == "/files/data/t.csv"


def test_role_rules(log):
    rec = log.create(DRAFT, "AI")
    with pytest.raises(BadRequest, match="role reviewer"):
        log.acknowledge(rec.id, "AI", rec.sha)
    with pytest.raises(BadRequest, match="role reviewer"):
        log.decide(rec.id, 1, "approved", "AI", None, rec.sha)
    with pytest.raises(BadRequest, match="role agent"):
        log.applied(rec.id, 2, "AB", None, rec.sha)
    with pytest.raises(BadRequest, match="not in"):
        log.acknowledge(rec.id, "ZZ", rec.sha)


def test_acknowledge_and_its_no_op(log, example_project):
    rec = log.create(DRAFT, "AI")
    sha = log.acknowledge(rec.id, "AB", rec.sha)
    assert log.get(rec.id).acknowledged == {"by": "AB", "date": "2026-01-12"}
    before = (example_project / "log" / f"{rec.id}.md").read_bytes()
    assert log.acknowledge(rec.id, "AB", "stale") == sha
    assert (example_project / "log" / f"{rec.id}.md").read_bytes() == before


def test_decide_applied_and_the_state_machine(log):
    rec = log.create(DRAFT, "AI")
    with pytest.raises(Conflict):
        log.decide(rec.id, 1, "approved", "AB", None, "stale")
    with pytest.raises(BadRequest, match="sha"):
        log.decide(rec.id, 1, "approved", "AB", None, None)
    sha = log.decide(rec.id, 1, "rejected", "AB", "keep the old period", rec.sha)
    got = log.get(rec.id)
    assert got.decisions[0].state == "rejected" and got.decisions[0].reason == \
        "keep the old period"
    with pytest.raises(BadRequest, match="not proposed"):
        log.decide(rec.id, 1, "approved", "AB", None, sha)
    with pytest.raises(BadRequest, match="not approved"):
        log.applied(rec.id, 1, "AI", None, sha)
    with pytest.raises(BadRequest, match="verdict"):
        log.decide(rec.id, 1, "maybe", "AB", None, sha)
    with pytest.raises(BadRequest, match="reason"):
        log.decide(rec.id, 1, "rejected", "AB", "a ] b", sha)
    with pytest.raises(NotFound):
        log.decide(rec.id, 9, "approved", "AB", None, sha)
    sha = log.applied(rec.id, 2, "AI", "added to the results figure", sha)
    got = log.get(rec.id)
    assert got.decisions[1].state == "applied" and got.decisions[1].note == \
        "added to the results figure"
    assert got.sha == sha
    with pytest.raises(BadRequest, match="already applied"):
        log.applied(rec.id, 2, "AI", None, sha)


def test_get_and_entries(log, example_project):
    with pytest.raises(NotFound):
        log.get("2026-01-12-a")
    for bad in ("latest", "../lectern", "2026-01-12-a-review", None):
        with pytest.raises(NotFound):
            log.get(bad)
    assert log.entries() == [] and log.check() == []
    log.create(DRAFT, "AI")
    (example_project / "log" / "2026-01-12-a-review.md").write_text("## t\n\n**AB:** q\n",
                                                                    encoding="utf-8")
    (example_project / "log" / "notes.md").write_text("# notes\n", encoding="utf-8")
    assert [r.id for r in log.entries()] == ["2026-01-12-a"]


def test_check_reports_grammar_people_and_encoding(log, example_project):
    folder = example_project / "log"
    folder.mkdir()
    (folder / "2026-01-01-a.md").write_text(
        "---\nid: 2026-01-01-a\ndate: 2026-01-01\ntitle: T\nauthor: ZZ\n---\n\n"
        "## Owes\n\n- QQ: something\n", encoding="utf-8")
    (folder / "2026-01-02-a.md").write_bytes(b"---\nid: bad \xff byte\n")
    problems = log.check()
    assert any(p.startswith("log/2026-01-01-a.md: author: 'ZZ'") for p in problems)
    assert any(p.startswith("log/2026-01-01-a.md: Owes: 'QQ'") for p in problems)
    assert any(p.startswith("log/2026-01-02-a.md:") and "UTF-8" in p for p in problems)
    assert [r.id for r in log.entries()] == ["2026-01-01-a"]


def test_dir_option_validation(ctx):
    for options, needle in (({"dir": "/abs"}, "relative"), ({"dir": "../up"}, "relative"),
                            ({"dir": "C:/x"}, "relative"), ({"dir": 3}, "must be str"),
                            ({"colour": 1}, "unknown option")):
        with pytest.raises(ConfigError, match=needle):
            MarkdownCheckpoints(ctx, options, "modules.checkpoints")
    default = MarkdownCheckpoints(ctx, {}, "modules.checkpoints")
    assert default.dir_rel == "checkpoints" and default.writable is True
