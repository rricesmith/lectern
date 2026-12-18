"""The agent's review of the reviewer's edits: accepting, flagging, the `edits` commands, who
owes the review, `check`, and the guide."""
import json
import tomllib

import pytest

from helpers import get_json, post_json, running_server
from lectern.check import check_project
from lectern.cli import main
from lectern.cli_edits import format_edit
from lectern.context import load_context
from lectern.errors import BadRequest
from lectern.guide import render_agent_guide, render_config
from lectern.modules.checkpoints import records
from lectern.status import home, status
from test_edits import PHOTOS, PHOTOS_LINE, TODAY, block, configure, log_of, reviewer, save

HALF = PHOTOS_LINE.replace("on the hour", "on the half hour")


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(records, "today", lambda: TODAY)


@pytest.fixture
def md(example_project):
    return configure(example_project)


def listing(root, item_id="02"):
    return {e["edit_id"]: e for e in reviewer(root).edits.listing(item_id)}


def threads(root, item_id="02"):
    ctx = load_context(root)
    return {t["thread_id"]: t
            for t in ctx.threads.list_threads([f"reviewer/{item_id}"])["threads"]}


def drop_thread(root, index, item_id="02"):
    """Remove one thread from the item's live thread file by hand, as archiving does: every
    later thread's id shifts down by one."""
    path = next((root / "reviews").glob(f"{item_id}-*-review.md"))
    text = path.read_text("utf-8")
    parts = text.split("\n## ")
    del parts[index + 1]
    path.write_text("\n## ".join(parts), encoding="utf-8", newline="")


# -- accept ----------------------------------------------------------------------------------

def test_an_agent_accepts_an_edit_with_or_without_a_note(md):
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    two = save(reviewer(md), "02", "02-p3", "A classifier labels each image.")["edit_id"]
    assert reviewer(md).edits.accept(one, "AI") == {"edit_id": one, "state": "accepted",
                                                    "note": None}
    reviewer(md).edits.accept(two, "AI", note="  Fixed a typo in it.  ")
    entries = log_of(md, "02")["edits"]
    assert [(e["state"], e["note"], e["noted"]) for e in entries] == [
        ("accepted", None, False), ("accepted", "Fixed a typo in it.", False)]
    assert {e["effective"] for e in listing(md).values()} == {"accepted"}


def test_an_edit_is_accepted_or_flagged_once(md):
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    reviewer(md).edits.accept(one, "AI")
    with pytest.raises(BadRequest, match="once"):
        reviewer(md).edits.accept(one, "AI")
    with pytest.raises(BadRequest, match="once"):
        reviewer(md).edits.flag(one, "AI", "Hm.")
    two = save(reviewer(md), "02", "02-p3", "Reverted soon.")["edit_id"]
    reviewer(md).edits.revert(two, "AB")
    with pytest.raises(BadRequest):
        reviewer(md).edits.accept(two, "AI")
    three = save(reviewer(md), "02", "02-p4", "Flagged soon.")["edit_id"]
    reviewer(md).edits.flag(three, "AI", "Why?")
    with pytest.raises(BadRequest, match="once"):
        reviewer(md).edits.accept(three, "AI")


def test_only_an_agent_accepts_or_flags(md):
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    with pytest.raises(BadRequest, match="agent"):
        reviewer(md).edits.accept(one, "AB")
    with pytest.raises(BadRequest, match="agent"):
        reviewer(md).edits.flag(one, "AB", "Why?")
    with pytest.raises(BadRequest):
        reviewer(md).edits.accept(one, "ZZ")
    assert log_of(md, "02")["edits"][0]["state"] == "unreviewed"


# -- flag ------------------------------------------------------------------------------------

def test_a_flag_opens_a_thread_on_the_edited_block_waiting_on_the_reviewer(md):
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    out = reviewer(md).edits.flag(one, "AI", "Half hour? The cameras log hourly.",
                                  quote="half hour")
    thread = threads(md)[out["thread_id"]]
    assert out["state"] == "flagged" and out["thread_id"] == "reviewer/02#0"
    assert thread["header"] == "Edit 1 · ¶2"
    assert thread["waiting_on"] == ["AB"]
    assert thread["entries"][0]["speaker"] == "AI"
    anchor = thread["anchor"]
    assert (anchor["pid"], anchor["quote"]) == ("02-p2", "half hour")
    assert anchor["snapshot"] == block(reviewer(md), "02", "02-p2")["text"]
    entry = log_of(md, "02")["edits"][0]
    assert (entry["state"], entry["thread"]) == (
        "flagged", {"id": "reviewer/02#0", "header": "Edit 1 · ¶2"})
    edit = listing(md)[one]
    assert edit["effective"] == "flagged"
    assert edit["thread_now"] == {"thread_id": "reviewer/02#0", "state": "open"}


def test_a_flag_finds_the_block_where_it_is_now(md):
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    path = md / "docs" / "02-methods.md"         # the agent adds a paragraph above it
    path.write_bytes(path.read_bytes().replace(b"# Methods\n", b"# Methods\n\nA new start.\n", 1))
    out = reviewer(md).edits.flag(one, "AI", "Half hour?", quote="half hour")
    thread = threads(md)[out["thread_id"]]
    assert thread["header"] == "Edit 1 · ¶3" and thread["anchor"]["pid"] == "02-p3"


def test_a_whole_block_flag(md):
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    out = reviewer(md).edits.flag(one, "AI", "This needs a source.")
    anchor = threads(md)[out["thread_id"]]["anchor"]
    assert (anchor["pid"], anchor["quote"]) == ("02-p2", "")
    assert anchor["snapshot"] == HALF


def test_a_flagged_edit_is_reviewed_once_its_thread_is_resolved_even_after_ids_shift(md):
    ctx = load_context(md)
    ctx.threads.create("reviewer/02", text="An older comment.", author="AB", sha="",
                       anchor={"pid": "02-p1", "quote": ""})
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    assert reviewer(md).edits.flag(one, "AI", "Why?")["thread_id"] == "reviewer/02#1"
    drop_thread(md, 0)                        # archived by hand: the flag thread is #0 now
    edit = listing(md)[one]
    assert edit["effective"] == "flagged"
    assert edit["thread_now"] == {"thread_id": "reviewer/02#0", "state": "open"}
    ctx = load_context(md)
    ctx.threads.reply("reviewer/02#0", author="AB", verdict="approved",
                      sha=ctx.threads.target("reviewer/02")["sha"])
    edit = listing(md)[one]
    assert edit["effective"] == "reviewed"
    assert edit["thread_now"]["state"] == "resolved"
    assert edit["state"] == "flagged"


def test_flag_refusals(md):
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    edits = reviewer(md).edits
    with pytest.raises(BadRequest, match="quote"):
        edits.flag(one, "AI", "Why?", quote="not in the paragraph")
    with pytest.raises(BadRequest, match="quote"):
        edits.flag(one, "AI", "Why?", quote="the")
    with pytest.raises(BadRequest):
        edits.flag(one, "AI", "   ")
    with pytest.raises(BadRequest, match="reviewer closes"):
        edits.flag(one, "AI", "APPROVED by me.")
    assert log_of(md, "02")["edits"][0]["state"] == "unreviewed"
    assert threads(md) == {}


def test_a_removed_block_is_flagged_on_the_item(md):
    one = save(reviewer(md), "02", PHOTOS, "")["edit_id"]
    out = reviewer(md).edits.flag(one, "AI", "Was this paragraph meant to go?")
    thread = threads(md)[out["thread_id"]]
    assert thread["anchor"] is None and thread["header"] == "Edit 1 · ¶2"


def test_accept_and_flag_through_the_routes(md):
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    two = save(reviewer(md), "02", "02-p3", "Classifier.")["edit_id"]
    with running_server(load_context(md)) as port:
        status, got = post_json(port, "/api/reviewer/edits/accept", {"edit_id": one})
        assert status == 400 and "agent" in got["error"]          # the default author is AB
        status, got = post_json(port, "/api/reviewer/edits/accept",
                                {"edit_id": one, "author": "AI", "note": "Fine."})
        assert status == 200 and got == {"edit_id": one, "state": "accepted", "note": "Fine."}
        status, got = post_json(port, "/api/reviewer/edits/flag",
                                {"edit_id": two, "author": "AI", "text": "Why?"})
        assert status == 200 and got["thread_id"] == "reviewer/02#0"
        assert post_json(port, "/api/reviewer/edits/flag",
                         {"edit_id": two, "author": "AI", "text": "Again?"})[0] == 400
        states = [e["effective"] for e in get_json(port, "/api/reviewer/items/02")[1]["edits"]]
    assert states == ["accepted", "flagged"]


# -- the commands ----------------------------------------------------------------------------

def test_edits_lists_each_edit_with_where_it_is_and_a_diff(md, capsys):
    save(reviewer(md), "02", PHOTOS, HALF)
    assert main(["--root", str(md), "edits"]) == 0
    out = capsys.readouterr().out
    assert "reviewer/02~e1  unreviewed  AB  2026-11-02" in out
    assert "    at docs/02-methods.md:5\n" in out
    assert "    @@ -5 +5 @@\n" in out
    assert "    -" + PHOTOS_LINE + "\n" in out and "    +" + HALF + "\n" in out
    assert main(["--root", str(md), "edits", "--state", "flagged"]) == 0
    assert capsys.readouterr().out == "no edits\n"
    assert main(["--root", str(md), "edits", "--target", "reviewer/02", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [e["edit_id"] for e in data["edits"]] == ["reviewer/02~e1"]


def test_an_edit_says_when_its_place_is_not_certain():
    edit = {"edit_id": "reviewer/02~e3", "effective": "unreviewed", "author": "AB",
            "date": "2026-11-02", "path": "docs/02-methods.md", "line_start": 5, "line_end": 6,
            "before": "a\nb", "after": "a\nc", "note": None, "thread_now": None,
            "now": {"pid": "02-p4", "status": "approximate", "path": "docs/02-methods.md",
                    "line_start": 9, "line_end": 10}}
    text = format_edit(edit)
    assert "    at docs/02-methods.md:9-10  (best guess)" in text
    assert "    @@ -5,2 +5,2 @@" in text and "     a" in text
    removed = format_edit(dict(edit, after="", now=None))
    assert "    removed from docs/02-methods.md at line 5" in removed
    assert "    @@ -5,2 +4,0 @@" in removed
    lost = format_edit(dict(edit, now=None, note="Fixed a typo.", effective="accepted",
                            thread_now={"thread_id": "reviewer/02#4", "state": "open"}))
    assert "    at docs/02-methods.md  (text not found)" in lost
    assert "    note: Fixed a typo." in lost and "    thread: reviewer/02#4 (open)" in lost


def test_edits_accept_takes_several_ids_and_flag_opens_a_thread(md, capsys):
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    two = save(reviewer(md), "02", "02-p3", "Classifier.")["edit_id"]
    three = save(reviewer(md), "02", "02-p4", "Onset.")["edit_id"]
    root = ["--root", str(md)]
    assert main(root + ["edits", "accept", one, two, "--as", "AI", "--note", "Fixed."]) == 0
    assert capsys.readouterr().out == f"accepted {one}\naccepted {two}\n"
    assert main(root + ["edits", "flag", three, "--as", "AI", "--text", "Why?",
                        "--quote", "Onset"]) == 0
    assert capsys.readouterr().out.startswith(f"flagged {three}: thread reviewer/02#0")
    assert [e["state"] for e in log_of(md, "02")["edits"]] == ["accepted", "accepted",
                                                               "flagged"]
    assert main(root + ["edits", "accept", one, "--as", "AI"]) == 1
    assert "once" in capsys.readouterr().err
    assert main(root + ["edits", "accept", one, "--as", "AI", "--json"]) == 1
    assert "error" in json.loads(capsys.readouterr().out)


# -- who owes the review ---------------------------------------------------------------------

def test_agents_owe_unreviewed_edits_and_items_carry_a_badge(md):
    save(reviewer(md), "02", PHOTOS, HALF)
    accepted = save(reviewer(md), "02", "02-p3", "Classifier.")["edit_id"]
    reviewer(md).edits.accept(accepted, "AI")
    save(reviewer(md), "01", "01-p2", "Six winters.")
    save(reviewer(md), "01", "01-p3", "Freeze-up.")
    ctx = load_context(md)
    titles = {i["id"]: i["title"] for i in ctx.module("reviewer").items()}
    people = {p["key"]: p for p in status(ctx)["people"]}
    owed = [o for o in people["AI"]["owes"] if o["kind"] == "edits"]
    assert owed == [
        {"kind": "edits", "what": f"2 unreviewed edits on {titles['01']}",
         "address": "reviewer/01", "count": 2},
        {"kind": "edits", "what": f"1 unreviewed edit on {titles['02']}",
         "address": "reviewer/02", "count": 1}]
    assert not [o for o in people["AB"]["owes"] if o["kind"] == "edits"]
    badges = {i["id"]: i["badges"] for i in ctx.module("reviewer").items()}
    assert {"kind": "unreviewed-edits", "count": 1} in badges["02"]
    assert {"kind": "unreviewed-edits", "count": 2} in badges["01"]
    card = next(c for c in home(ctx)["cards"] if c["module"] == "reviewer")
    row = next(r for r in card["rows"] if r["address"] == "reviewer/02")
    assert {"kind": "unreviewed-edits", "count": 1} in row["badges"]
    assert card["tile"]["detail"].endswith("3 unreviewed edits")


def test_edits_are_activity_one_entry_per_item_day_and_author(md):
    save(reviewer(md), "02", PHOTOS, HALF)
    save(reviewer(md), "02", "02-p3", "Classifier.")
    save(reviewer(md), "01", "01-p2", "Six winters.")
    ctx = load_context(md)
    titles = {i["id"]: i["title"] for i in ctx.module("reviewer").items()}
    assert sorted(ctx.module("reviewer").activity(), key=lambda e: e["address"]) == [
        {"date": TODAY, "kind": "edit", "title": titles["01"], "address": "reviewer/01",
         "by": "AB", "detail": "1 edit"},
        {"date": TODAY, "kind": "edit", "title": titles["02"], "address": "reviewer/02",
         "by": "AB", "detail": "2 edits"}]
    entries = home(ctx)["activity"]
    assert {e["address"] for e in entries if e["kind"] == "edit"} == {"reviewer/01",
                                                                      "reviewer/02"}


def test_no_edit_activity_while_editing_is_off(example_project):
    assert load_context(example_project).module("reviewer").activity() == []


def test_status_passes_every_owes_key_but_who(example_project):
    ctx = load_context(example_project)
    ctx.modules["reviewer"].owes = lambda: [{"who": "AI", "kind": "x", "what": "w",
                                             "address": "reviewer/02", "extra": [1]}]
    people = {p["key"]: p for p in status(ctx)["people"]}
    assert {"kind": "x", "what": "w", "address": "reviewer/02", "extra": [1]} in \
        people["AI"]["owes"]


def test_nothing_is_owed_while_editing_is_off(md):
    save(reviewer(md), "02", PHOTOS, HALF)
    config = md / "lectern.toml"
    config.write_text(config.read_text("utf-8").replace("editing = true", "editing = false"),
                      encoding="utf-8", newline="\n")
    ctx = load_context(md)
    assert ctx.module("reviewer").owes() == []
    assert not [b for i in ctx.module("reviewer").items() for b in i["badges"]
                if b["kind"] == "unreviewed-edits"]


def test_status_prints_the_edits_owed(md, capsys):
    save(reviewer(md), "02", PHOTOS, HALF)
    assert main(["--root", str(md), "status"]) == 0
    out = capsys.readouterr().out
    assert "1 unreviewed edit on " in out and "(reviewer/02)" in out
    assert "decision" not in out.split("unreviewed edit")[1].split("\n")[0]


# -- check -----------------------------------------------------------------------------------

def test_check_reports_a_log_for_no_item_and_a_flag_whose_thread_is_gone(md):
    one = save(reviewer(md), "02", PHOTOS, HALF)["edit_id"]
    reviewer(md).edits.flag(one, "AI", "Why?")
    drop_thread(md, 0)
    (md / "reviews" / "edits" / "99.json").write_text('{"edits": []}\n', encoding="utf-8")
    problems = check_project(load_context(md))
    assert any("reviews/edits/99.json" in p and "no reviewer item" in p for p in problems)
    assert any("reviews/edits/02.json" in p and "Edit 1 · ¶2" in p for p in problems)


def test_check_is_clean_with_editing_on(md, example_latex_project):
    assert check_project(load_context(md)) == []
    tex = configure(example_latex_project)
    before = check_project(load_context(example_latex_project))
    save(reviewer(tex), "method", "method-p3", "Photographs are taken hourly.")
    assert check_project(load_context(tex)) == before


# -- the guide and the starter config --------------------------------------------------------

def test_the_guide_has_the_edit_review_only_while_editing_is_on(example_project):
    off = render_agent_guide(load_context(example_project))
    for text in ("Review the reviewer's edits", "edits --state unreviewed", "edits accept",
                 "edits flag", "*.lock` file"):
        assert text not in off
    assert "never edits documents" in off
    configure(example_project)
    on = render_agent_guide(load_context(example_project))
    assert "### Review the reviewer's edits" in on
    assert on.count("python -m lectern edits --state unreviewed") >= 3     # trigger, start, table
    assert "edits accept <id>" in on and "edits flag <id>" in on
    assert "never edits documents" not in on
    assert "re-read" in on.lower() and "`*.lock`" in on
    assert "references and labels" not in on
    session = on.split("### Session start")[1].split("###")[0]
    assert [line[:3] for line in session.split("\n") if line[:1].isdigit()] == [
        "1. ", "2. ", "3. ", "4. ", "5. "]


def test_the_latex_guide_checks_references_and_labels(example_latex_project):
    on = render_agent_guide(load_context(configure(example_latex_project)))
    assert "references and labels still resolve" in on


@pytest.mark.parametrize("fmt", ["markdown", "latex"])
def test_the_starter_config_writes_editing_on(fmt):
    text = render_config("A project", fmt, "main.tex")
    assert "\nediting = true" in text
    assert tomllib.loads(text)["modules"]["reviewer"]["editing"] is True
