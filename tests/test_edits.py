"""Editing a block's source from the page: the span found by its text, the write that changes
nothing else, the edit log, revert, and the threads that follow an edited block."""
import json

import pytest

from lectern.context import load_context
from lectern.errors import BadEncoding, BadRequest, ConfigError, Conflict, LecternError, NotFound
from lectern.modules.checkpoints import records
from lectern.modules.reviewer import documents
from lectern.modules.reviewer.edits import find_span, parse_edit_id, write_span
from lectern.threads import mdstore
from lectern.threads.anchors import resolve
from test_figures_module import make_junction

TODAY = "2026-11-02"
BOM = chr(0xFEFF).encode("utf-8")


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(records, "today", lambda: TODAY)


def configure(root, under="editing = true\n", tail=""):
    """`under` added below [modules.reviewer] in the project's config, `tail` at its end."""
    config = root / "lectern.toml"
    text = config.read_text(encoding="utf-8").replace("editing = false\n", "", 1)
    text = text.replace("[modules.reviewer]\n", "[modules.reviewer]\n" + under, 1)
    config.write_text(text + ("\n" + tail if tail else ""), encoding="utf-8", newline="\n")
    return root


@pytest.fixture
def md(example_project):
    return configure(example_project)


@pytest.fixture
def tex(example_latex_project):
    return configure(example_latex_project)


def reviewer(root):
    return load_context(root).module("reviewer")


def block(module, item_id, start):
    """The block of `item_id` whose pid is `start`, or whose text starts with it."""
    return next(b for b in module.item(item_id)["blocks"]
                if b["pid"] == start or b["text"].startswith(start))


def source_text(root, src):
    lines = (root / src["path"]).read_text(encoding="utf-8-sig").split("\n")
    return "\n".join(lines[src["line_start"] - 1:src["line_end"]])


def save_args(module, item_id, start, after, author="AB"):
    b = block(module, item_id, start)
    src = b["source"]
    return dict(item=item_id, pid=b["pid"], path=src["path"], line_start=src["line_start"],
                line_end=src["line_end"], before=source_text(module.ctx.root, src), after=after,
                author=author)


def save(module, item_id, start, after, author="AB", **over):
    args = save_args(module, item_id, start, after, author)
    args.update(over)
    return module.edits.save(**args)


def log_of(root, item_id):
    return json.loads((root / "reviews" / "edits" / f"{item_id}.json").read_text("utf-8"))


PHOTOS = "Photographs are taken"
PHOTOS_LINE = ("Photographs are taken on the hour from the first of October to the end of January. "
               "The camera stores each image locally and sends a reduced copy over a cellular link "
               "once a day, which is the copy we classify.")


# -- config ----------------------------------------------------------------------------------

def test_editing_is_on_by_default_and_the_log_has_a_default_place(example_project):
    config = example_project / "lectern.toml"
    config.write_text(config.read_text("utf-8").replace("editing = false\n", ""), "utf-8")
    module = reviewer(example_project)
    assert module.editing is True
    assert module.edits.log_path("02") == example_project / "reviews" / "edits" / "02.json"


def test_the_log_path_takes_item_and_stem(example_project):
    configure(example_project, tail='[modules.reviewer.edits]\nlog = "notes/{stem}.{item}.json"\n')
    module = reviewer(example_project)
    assert module.editing is True
    assert module.edits.log_path("02") == example_project / "notes" / "02-methods.02.json"


@pytest.mark.parametrize("under, tail", [
    ('editing = "yes"\n', ""),
    ('edits = "reviews/edits"\n', ""),
    ("", '[modules.reviewer.edits]\ncolour = "red"\n'),
    ("", "[modules.reviewer.edits]\nlog = 3\n"),
    ("", '[modules.reviewer.edits]\nlog = "/abs/{item}.json"\n'),
    ("", '[modules.reviewer.edits]\nlog = "../up/{item}.json"\n'),
    ("", '[modules.reviewer.edits]\nlog = "edits/all.json"\n'),
    ("", '[modules.reviewer.edits]\nlog = "edits/{nope}.json"\n'),
    ("", '[modules.reviewer.edits]\nlog = "edits/{item!r}.json"\n'),
    ("", '[modules.reviewer.edits]\nlog = "edits/*/{item}.json"\n'),
])
def test_bad_edit_options_are_config_errors(example_project, under, tail):
    configure(example_project, under=under, tail=tail)
    with pytest.raises(ConfigError):
        load_context(example_project)


# -- finding the span ------------------------------------------------------------------------

LINES = ["one", "two", "three", "two", "four"]


def test_the_span_is_found_at_its_lines():
    assert find_span(LINES, 2, 3, "two\nthree") == (2, 3)
    assert find_span(LINES, 4, 4, "two") == (4, 4)       # a repeat elsewhere does not matter


def test_the_span_is_found_where_it_moved_when_it_is_unique():
    assert find_span(LINES, 1, 2, "three\ntwo") == (3, 4)
    assert find_span(LINES, 9, 9, "four") == (5, 5)


def test_a_span_found_twice_or_nowhere_is_a_conflict():
    with pytest.raises(Conflict):
        find_span(LINES, 1, 1, "two")
    with pytest.raises(Conflict):
        find_span(LINES, 1, 1, "five")


# -- the write -------------------------------------------------------------------------------

def put(tmp_path, data: bytes):
    path = tmp_path / "doc.md"
    path.write_bytes(data)
    return path


def test_the_write_keeps_crlf_a_bom_and_a_missing_final_newline(tmp_path):
    path = put(tmp_path, BOM + b"# T\r\n\r\nfirst\r\n\r\nsecond line\r\nthird")
    assert write_span(path, 5, 6, "second line\nthird", "2nd\nand 3rd\nand 4th") == ((5, 6), (5, 7))
    assert path.read_bytes() == BOM + b"# T\r\n\r\nfirst\r\n\r\n2nd\r\nand 3rd\r\nand 4th"
    write_span(path, 1, 1, "# T", "# Title")
    assert path.read_bytes().startswith(BOM + b"# Title\r\n\r\nfirst\r\n")


def test_the_write_changes_no_byte_outside_the_span(tmp_path):
    path = put(tmp_path, b"alpha  \n\nbeta\n\ngamma\r\ndelta\t\n")
    write_span(path, 3, 3, "beta", "BETA\nmore")
    assert path.read_bytes() == b"alpha  \n\nBETA\nmore\n\ngamma\r\ndelta\t\n"


def test_an_empty_after_removes_the_span_and_one_blank_line(tmp_path):
    path = put(tmp_path, b"a\n\nb\n\nc\n")
    assert write_span(path, 3, 3, "b", "") == ((3, 3), (3, 2))
    assert path.read_bytes() == b"a\n\nc\n"
    path = put(tmp_path, b"a\n\nb")
    write_span(path, 3, 3, "b", "")
    assert path.read_bytes() == b"a"
    path = put(tmp_path, b"a\n\nb\n")
    write_span(path, 1, 1, "a", "")
    assert path.read_bytes() == b"b\n"
    path = put(tmp_path, b"a\nb\nc\n")
    write_span(path, 2, 2, "b", "")
    assert path.read_bytes() == b"a\nc\n"


def test_a_lone_carriage_return_is_refused(tmp_path):
    path = put(tmp_path, b"a\rb\n\nc\n")
    with pytest.raises(BadRequest):
        write_span(path, 3, 3, "c", "C")
    assert path.read_bytes() == b"a\rb\n\nc\n"
    path = put(tmp_path, b"a\n\nc\n")
    with pytest.raises(BadRequest):
        write_span(path, 3, 3, "c", "C\rD")
    assert path.read_bytes() == b"a\n\nc\n"


def test_a_file_that_is_not_utf8_is_refused(tmp_path):
    path = put(tmp_path, b"caf\xe9\n")
    with pytest.raises(BadEncoding):
        write_span(path, 1, 1, "caf", "x")
    assert path.read_bytes() == b"caf\xe9\n"


# -- saving through the module ---------------------------------------------------------------

def test_a_save_writes_the_span_and_logs_the_edit(md):
    module = reviewer(md)
    path = md / "docs" / "02-methods.md"
    old = path.read_bytes()
    b = block(module, "02", PHOTOS)
    after = PHOTOS_LINE.replace("once a day", "twice a day")
    out = save(module, "02", PHOTOS, after)
    assert out == {"edit_id": "reviewer/02~e1", "path": "docs/02-methods.md",
                   "line_start": 5, "line_end": 5}
    assert path.read_bytes() == old.replace(b"once a day", b"twice a day")
    now = block(reviewer(md), "02", b["pid"])["text"]
    log = log_of(md, "02")
    assert log == {"edits": [{
        "n": 1, "author": "AB", "date": TODAY, "pid": b["pid"], "path": "docs/02-methods.md",
        "line_start": 5, "line_end": 5, "before": PHOTOS_LINE, "after": after,
        "before_text": b["text"], "after_text": now, "before_math": [], "state": "unreviewed",
        "note": None, "thread": None, "noted": False}]}
    raw = (md / "reviews" / "edits" / "02.json").read_bytes()
    assert raw == (json.dumps(log, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    assert module.edits.entries("02") == log["edits"]


def test_a_save_finds_lines_that_moved_above_it(md):
    module = reviewer(md)
    args = save_args(module, "02", PHOTOS, PHOTOS_LINE.replace("hour", "half hour"))
    path = md / "docs" / "02-methods.md"
    path.write_bytes(path.read_bytes().replace(b"# Methods\n", b"# Methods\n\nAn agent's note.\n",
                                               1))
    out = module.edits.save(**args)
    assert (out["line_start"], out["line_end"]) == (7, 7)
    assert b"on the half hour" in path.read_bytes()
    assert b"An agent's note." in path.read_bytes()


def test_a_save_whose_text_changed_writes_nothing(md):
    module = reviewer(md)
    args = save_args(module, "02", PHOTOS, "Replaced.")
    path = md / "docs" / "02-methods.md"
    path.write_bytes(path.read_bytes().replace(b"on the hour", b"each hour"))
    changed = path.read_bytes()
    with pytest.raises(Conflict):
        module.edits.save(**args)
    assert path.read_bytes() == changed
    assert not (md / "reviews" / "edits" / "02.json").exists()


def test_a_save_whose_text_is_now_twice_in_the_file_writes_nothing(md):
    module = reviewer(md)
    args = save_args(module, "02", PHOTOS, "Replaced.")
    path = md / "docs" / "02-methods.md"
    copy = PHOTOS_LINE.encode("utf-8")
    path.write_bytes(path.read_bytes().replace(b"# Methods\n", b"# Methods\n\n" + copy + b"\n", 1))
    doubled = path.read_bytes()
    with pytest.raises(Conflict):
        module.edits.save(**args)
    assert path.read_bytes() == doubled


def test_a_save_keeps_a_bom_crlf_and_a_missing_final_newline(md):
    doc = md / "docs" / "05-notes.md"
    doc.write_bytes(BOM + b"# Notes\r\n\r\nFirst paragraph.\r\n\r\nLast paragraph.")
    module = reviewer(md)
    out = save(module, "05", "Last paragraph", "Last paragraph,\nnow on two lines.")
    assert (out["line_start"], out["line_end"]) == (5, 6)
    assert doc.read_bytes() == (BOM + b"# Notes\r\n\r\nFirst paragraph.\r\n\r\n"
                                b"Last paragraph,\r\nnow on two lines.")
    assert log_of(md, "05")["edits"][0]["after_text"] == "Last paragraph,\nnow on two lines."


def test_a_caption_and_a_heading_are_edited_in_their_own_lines(md):
    module = reviewer(md)
    path = md / "docs" / "02-methods.md"
    caption = block(module, "02", "02-fig1")
    out = save(module, "02", "02-fig1", source_text(md, caption["source"]).replace(
        "Map of the camera sites", "Map of the six camera sites"))
    assert b"Map of the six camera sites" in path.read_bytes()
    entry = log_of(md, "02")["edits"][0]
    assert entry["pid"] == "02-fig1" and "six camera sites" in entry["after_text"]
    assert entry["before_math"] == ["x_0"]           # the page's math, which text leaves out
    assert out["line_start"] == caption["source"]["line_start"]
    module = reviewer(md)
    results = md / "docs" / "03-results.md"
    heading = next(b for b in module.item("03")["blocks"] if b["tag"].startswith("h"))
    save(module, "03", heading["pid"], source_text(md, heading["source"]) + " and more")
    assert log_of(md, "03")["edits"][0]["after_text"] == heading["text"] + " and more"
    assert (heading["text"] + " and more").encode("utf-8") in results.read_bytes()


def test_a_shared_span_is_edited_whole_for_the_block_the_page_named(md, monkeypatch):
    doc = md / "docs" / "01-overview.md"
    doc.write_text(doc.read_text(encoding="utf-8") + "\n## Tail\nUnder the tail heading.\n",
                   encoding="utf-8", newline="\n")
    monkeypatch.setattr(documents, "split_group", lambda text, n: None)
    module = reviewer(md)
    para = block(module, "01", "Under the tail")
    assert para["shared"] and source_text(md, para["source"]) == "## Tail\nUnder the tail heading."
    on = comment(module, para["pid"], "tail heading", item_id="01")
    save(module, "01", para["pid"], "## Tail\nUnder the tail heading, revised.")
    assert doc.read_text(encoding="utf-8").endswith("\n## Tail\nUnder the tail heading, revised.\n")
    entry = log_of(md, "01")["edits"][0]
    assert (entry["pid"], entry["before_text"]) == (para["pid"], "Under the tail heading.")
    assert entry["after_text"] == "Under the tail heading, revised."
    assert threads_of(md, "01")[on]["anchor"]["seen"] == "Under the tail heading, revised."


def test_emptying_a_block_removes_it(md):
    module = reviewer(md)
    path = md / "docs" / "02-methods.md"
    old = path.read_bytes()
    out = save(module, "02", PHOTOS, "")
    assert path.read_bytes() == old.replace(PHOTOS_LINE.encode("utf-8") + b"\n\n", b"")
    assert (out["line_start"], out["line_end"]) == (5, 4)
    assert log_of(md, "02")["edits"][0]["after_text"] == ""


def test_latex_an_equation_and_a_heading(tex):
    module = reviewer(tex)
    path = tex / "chapters" / "method.tex"
    old = path.read_bytes()
    equation = block(module, "method", "method-p6")
    before = source_text(tex, equation["source"])
    assert before.startswith("\\begin{equation}")
    save(module, "method", "method-p6", before.replace("visible", "seen"))
    assert path.read_bytes() == old.replace(b"A_{\\mathrm{visible}}", b"A_{\\mathrm{seen}}")
    entry = log_of(tex, "method")["edits"][0]
    assert entry["before_text"] == entry["after_text"] == ""
    # The math as the page has it, macros expanded: never the source.
    assert entry["before_math"] == [r"s_{\mathrm{ice}} = \frac{A_{\mathrm{ice}}}"
                                    r"{A_{\mathrm{visible}}}, \tag{2.1}"]
    module = reviewer(tex)
    save(module, "method", "method-p4", "\\section{The ice score, defined}")
    assert log_of(tex, "method")["edits"][1]["after_text"] == "2.1 The ice score, defined"
    assert b"\\section{The ice score, defined}\n\\label{sec:score}\n" in path.read_bytes()


def test_latex_a_file_that_is_not_utf8_is_refused(tex):
    module = reviewer(tex)
    args = save_args(module, "method", "method-p1", "Replaced.")
    path = tex / "chapters" / "method.tex"
    path.write_bytes(path.read_bytes() + b"% caf\xe9\n")
    broken = path.read_bytes()
    with pytest.raises(BadEncoding):
        module.edits.save(**args)
    assert path.read_bytes() == broken


# -- refusals --------------------------------------------------------------------------------

def test_a_save_is_refused_while_editing_is_off(example_project):
    module = reviewer(example_project)
    path = example_project / "docs" / "02-methods.md"
    old = path.read_bytes()
    with pytest.raises(BadRequest, match="editing"):
        save(module, "02", PHOTOS, "Replaced.")
    assert path.read_bytes() == old


def test_only_a_reviewer_edits(md):
    module = reviewer(md)
    path = md / "docs" / "02-methods.md"
    old = path.read_bytes()
    with pytest.raises(BadRequest, match="reviewer"):
        save(module, "02", PHOTOS, "Replaced.", author="AI")
    with pytest.raises(BadRequest):
        save(module, "02", PHOTOS, "Replaced.", author="ZZ")
    assert path.read_bytes() == old


@pytest.mark.parametrize("path", ["docs/01-overview.md", "lectern.toml", "../outside.md",
                                  "C:/Windows/win.ini", "docs\\02-methods.md", ""])
def test_a_path_that_is_not_a_source_of_the_item_is_refused(md, path):
    module = reviewer(md)
    doc = md / "docs" / "02-methods.md"
    old = doc.read_bytes()
    with pytest.raises(BadRequest):
        save(module, "02", PHOTOS, "Replaced.", path=path)
    assert doc.read_bytes() == old


@pytest.mark.parametrize("over", [{"line_start": 0}, {"line_start": 6, "line_end": 5},
                                  {"line_start": "5"}, {"before": ""}, {"before": 3},
                                  {"after": None}, {"after": PHOTOS_LINE}, {"pid": 7},
                                  {"item": "nope"}])
def test_malformed_saves_are_refused(md, over):
    module = reviewer(md)
    args = dict(save_args(module, "02", PHOTOS, "Replaced."), **over)
    with pytest.raises((BadRequest, NotFound)):
        module.edits.save(**args)


def test_unknown_items_are_not_found(md):
    module = reviewer(md)
    with pytest.raises(NotFound):
        save(module, "02", PHOTOS, "Replaced.", item="99")


def outside_document(project, tmp_path):
    """A document reached through a junction (a symlink elsewhere) to a directory outside the
    project, which is then the only documents directory."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "07-extra.md").write_bytes(b"# Extra\n\nA paragraph out of the project.\n")
    make_junction(project / "linked", outside)
    config = project / "lectern.toml"
    config.write_text(config.read_text(encoding="utf-8").replace(
        'documents = "docs/*.md"', 'documents = "linked/*.md"'), encoding="utf-8", newline="\n")
    return outside / "07-extra.md"


def test_a_document_through_a_link_out_of_every_root_is_refused(md, tmp_path):
    doc = outside_document(md, tmp_path)
    module = reviewer(md)
    with pytest.raises(BadRequest, match="root"):
        save(module, "07", "A paragraph", "Changed.")
    assert doc.read_bytes() == b"# Extra\n\nA paragraph out of the project.\n"


def test_a_document_inside_a_root_that_links_elsewhere_is_edited(md, tmp_path):
    doc = outside_document(md, tmp_path)
    config = md / "lectern.toml"
    config.write_text(config.read_text(encoding="utf-8").replace(
        'figures = "figures"', 'figures = "figures"\nlinked = "linked"'),
        encoding="utf-8", newline="\n")
    save(reviewer(md), "07", "A paragraph", "Changed.")
    assert doc.read_bytes() == b"# Extra\n\nChanged.\n"


# -- the log ---------------------------------------------------------------------------------

def test_edits_are_numbered_per_item(md):
    assert save(reviewer(md), "02", PHOTOS, "One.")["edit_id"] == "reviewer/02~e1"
    assert save(reviewer(md), "02", "One.", "Two.")["edit_id"] == "reviewer/02~e2"
    assert save(reviewer(md), "01", "01-p2", "Other.")["edit_id"] == "reviewer/01~e1"
    assert [e["n"] for e in log_of(md, "02")["edits"]] == [1, 2]
    assert [(e["before"], e["after"]) for e in log_of(md, "02")["edits"]][1] == ("One.", "Two.")


def test_numbering_continues_after_entries_cleared_by_hand(md):
    save(reviewer(md), "02", PHOTOS, "One.")
    save(reviewer(md), "02", "One.", "Two.")
    log = md / "reviews" / "edits" / "02.json"
    data = json.loads(log.read_text("utf-8"))
    data["edits"] = data["edits"][1:]
    log.write_text(json.dumps(data), encoding="utf-8")
    assert save(reviewer(md), "02", "Two.", "Three.")["edit_id"] == "reviewer/02~e3"


@pytest.mark.parametrize("text", ["{not json", "[]", '{"edits": {}}', '{"edits": [1]}',
                                  '{"edits": [{"n": "one"}]}'])
def test_a_malformed_log_reads_as_empty_and_check_reports_it(md, text):
    log = md / "reviews" / "edits" / "02.json"
    log.parent.mkdir(parents=True)
    log.write_text(text, encoding="utf-8")
    module = reviewer(md)
    assert module.edits.entries("02") == []
    assert any("reviews/edits/02.json" in p for p in module.check())


def test_a_log_with_two_entries_of_one_number_is_malformed(md):
    save(reviewer(md), "02", PHOTOS, "One.")
    log = md / "reviews" / "edits" / "02.json"
    data = json.loads(log.read_text("utf-8"))
    data["edits"].append(dict(data["edits"][0]))
    log.write_text(json.dumps(data), encoding="utf-8")
    module = reviewer(md)
    assert module.edits.entries("02") == []
    assert any("reviews/edits/02.json" in p for p in module.check())


def test_a_save_into_a_malformed_log_keeps_the_edit_and_says_it_was_not_logged(md):
    log = md / "reviews" / "edits" / "02.json"
    log.parent.mkdir(parents=True)
    log.write_text("{not json", encoding="utf-8")
    path = md / "docs" / "02-methods.md"
    with pytest.raises(LecternError, match="not logged") as caught:
        save(reviewer(md), "02", PHOTOS, "Replaced.")
    assert caught.value.status == 500
    assert b"\nReplaced.\n" in path.read_bytes()
    assert log.read_text("utf-8") == "{not json"


def test_edit_ids():
    assert parse_edit_id("reviewer/02~e3") == ("02", 3)
    assert parse_edit_id("reviewer/method-table~e12") == ("method-table", 12)
    for bad in ("reviewer/02~e0", "reviewer/02#3", "figures/x~e1", "reviewer/..~e1",
                "reviewer/02~e", "reviewer/a/b~e1", 7, None):
        with pytest.raises(BadRequest):
            parse_edit_id(bad)


# -- revert ----------------------------------------------------------------------------------

def test_revert_puts_the_old_text_back(md):
    path = md / "docs" / "02-methods.md"
    old = path.read_bytes()
    out = save(reviewer(md), "02", PHOTOS, "Replaced,\non two lines.")
    reviewer(md).edits.revert(out["edit_id"], "AB")
    assert path.read_bytes() == old
    assert log_of(md, "02")["edits"][0]["state"] == "reverted"
    with pytest.raises(BadRequest):
        reviewer(md).edits.revert(out["edit_id"], "AB")


def test_revert_finds_the_new_text_where_it_moved(md):
    path = md / "docs" / "02-methods.md"
    out = save(reviewer(md), "02", PHOTOS, "Replaced.")
    path.write_bytes(path.read_bytes().replace(b"# Methods\n", b"# Methods\n\nA note.\n", 1))
    reviewer(md).edits.revert(out["edit_id"], "AB")
    assert PHOTOS_LINE.encode("utf-8") in path.read_bytes()
    assert b"A note." in path.read_bytes()


def test_revert_refuses_when_the_new_text_is_gone(md):
    path = md / "docs" / "02-methods.md"
    out = save(reviewer(md), "02", PHOTOS, "Replaced.")
    path.write_bytes(path.read_bytes().replace(b"Replaced.", b"Replaced again."))
    changed = path.read_bytes()
    with pytest.raises(Conflict):
        reviewer(md).edits.revert(out["edit_id"], "AB")
    assert path.read_bytes() == changed
    assert log_of(md, "02")["edits"][0]["state"] == "unreviewed"


def test_a_removed_block_cannot_be_put_back(md):
    out = save(reviewer(md), "02", PHOTOS, "")
    with pytest.raises(Conflict):
        reviewer(md).edits.revert(out["edit_id"], "AB")


def test_revert_refuses_a_reviewed_edit_an_agent_and_editing_off(md):
    out = save(reviewer(md), "02", PHOTOS, "Replaced.")
    with pytest.raises(BadRequest, match="reviewer"):
        reviewer(md).edits.revert(out["edit_id"], "AI")
    log = md / "reviews" / "edits" / "02.json"
    data = json.loads(log.read_text("utf-8"))
    data["edits"][0]["state"] = "accepted"
    log.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(BadRequest):
        reviewer(md).edits.revert(out["edit_id"], "AB")
    config = md / "lectern.toml"
    config.write_text(config.read_text("utf-8").replace("editing = true", "editing = false"),
                      encoding="utf-8", newline="\n")
    data["edits"][0]["state"] = "unreviewed"
    log.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(BadRequest, match="editing"):
        reviewer(md).edits.revert(out["edit_id"], "AB")


def test_revert_of_an_unknown_edit(md):
    with pytest.raises(NotFound):
        reviewer(md).edits.revert("reviewer/02~e9", "AB")
    with pytest.raises(NotFound):
        reviewer(md).edits.revert("reviewer/99~e1", "AB")
    with pytest.raises(BadRequest):
        reviewer(md).edits.revert("nonsense", "AB")


# -- the threads on an edited block ----------------------------------------------------------

def comment(module, pid, quote="", item_id="02"):
    ctx = module.ctx
    text = block(module, item_id, pid)["text"]
    anchor = {"pid": pid, "quote": quote}
    if quote:
        start = text.index(quote)
        anchor.update(prefix=text[max(0, start - 32):start],
                      suffix=text[start + len(quote):start + len(quote) + 32])
    address = f"reviewer/{item_id}"
    return ctx.threads.create(address, text="A comment.", author="AB",
                              sha=ctx.threads.target(address)["sha"], anchor=anchor)["thread_id"]


def threads_of(md, item_id="02"):
    ctx = load_context(md)
    return {t["thread_id"]: t
            for t in ctx.threads.list_threads([f"reviewer/{item_id}"])["threads"]}


def thread_file(md):
    return md / "reviews" / "02-methods-review.md"


def test_threads_on_the_edited_block_follow_it_and_others_keep_every_byte(md):
    module = reviewer(md)
    photos = block(module, "02", PHOTOS)["pid"]
    classifier = block(module, "02", "A classifier labels")["pid"]
    on = comment(module, photos, "cellular link")
    off = comment(module, classifier, "partial ice")
    raw_off = mdstore.parse(thread_file(md).read_text("utf-8"), ["AB", "AI"]).threads[1].raw
    save(module, "02", PHOTOS, PHOTOS_LINE.replace("once a day", "twice a day"))
    now = block(reviewer(md), "02", photos)["text"]
    threads = threads_of(md)
    assert threads[on]["anchor"]["seen"] == now
    assert threads[on]["anchor"]["pid"] == photos
    assert mdstore.parse(thread_file(md).read_text("utf-8"),
                         ["AB", "AI"]).threads[1].raw == raw_off
    assert threads[off]["anchor"].get("seen") is None


def test_a_paragraph_added_above_moves_the_threads_pid(md):
    module = reviewer(md)
    b = block(module, "02", PHOTOS)
    on = comment(module, b["pid"], "cellular link")
    out = save(module, "02", PHOTOS, "A new paragraph first.\n\n" + PHOTOS_LINE)
    assert (out["line_start"], out["line_end"]) == (5, 7)
    entry = log_of(md, "02")["edits"][0]
    assert entry["after_text"] == b["text"]
    anchor = threads_of(md)[on]["anchor"]
    number = int(b["pid"].rsplit("p", 1)[1])
    assert anchor["pid"] == entry["pid"] == f"02-p{number + 1}"     # the block's pid after it
    assert "seen" not in anchor             # the text is its snapshot again


def test_threads_follow_a_heavy_rewrite(md):
    module = reviewer(md)
    pid = block(module, "02", PHOTOS)["pid"]
    whole = comment(module, pid)
    rewrite = "Entirely different words now stand here, about something else altogether."
    save(module, "02", PHOTOS, rewrite)
    anchor = threads_of(md)[whole]["anchor"]
    assert anchor["seen"] == rewrite and anchor["pid"] == pid
    blocks = [(b["pid"], b["text"]) for b in reviewer(md).item("02")["blocks"]]
    res = resolve(anchor, blocks)
    assert (res.pid, res.status) == (pid, "block")


def test_a_removed_block_leaves_its_threads_as_they_were(md):
    module = reviewer(md)
    on = comment(module, block(module, "02", PHOTOS)["pid"], "cellular link")
    before = threads_of(md)[on]["anchor"]
    save(module, "02", PHOTOS, "")
    assert threads_of(md)[on]["anchor"] == before


def test_a_revert_brings_the_threads_back(md):
    module = reviewer(md)
    pid = block(module, "02", PHOTOS)["pid"]
    on = comment(module, pid, "cellular link")
    out = save(module, "02", PHOTOS, PHOTOS_LINE.replace("once a day", "twice a day"))
    reviewer(md).edits.revert(out["edit_id"], "AB")
    anchor = threads_of(md)[on]["anchor"]
    assert anchor["pid"] == pid and "seen" not in anchor
