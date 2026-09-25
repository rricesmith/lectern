import json

import pytest

from helpers import get_json, raw_request, running_server
from lectern.check import check_project
from lectern.cli import main
from lectern.context import load_context
from lectern.errors import BadRequest, ConfigError, NotFound


@pytest.fixture
def ctx(example_project):
    return load_context(example_project)


def test_items_follow_the_meta_order_with_stubs_and_badges(ctx):
    rv = ctx.module("reviewer")
    assert rv.item_ids() == ["01", "02", "03", "04", "05"]
    items = {i["id"]: i for i in rv.items()}
    assert items["02"]["title"] == "Methods" and items["02"]["status"] == "review"
    assert items["04"]["stub"] and items["05"]["stub"] and not items["03"]["stub"]
    assert items["01"]["badges"] == [{"kind": "open-threads", "count": 3}]
    assert items["03"]["badges"] == [{"kind": "open-threads", "count": 4}]
    assert items["02"]["badges"] == []
    assert items["01"]["date"] == "2026-09-01"


def test_item_body_meta_and_figures(ctx):
    rv = ctx.module("reviewer")
    two = rv.item("02")
    assert two["source"] == "docs/02-methods.md" and not two["stub"]
    assert two["blocks"][0]["pid"] == "02-p1"
    assert [f["kind"] for f in two["figures"]] == ["file", "gallery", "placeholder"]
    cam = two["figures"][0]
    assert cam["fid"] == "camera-map" and cam["src"] == "/files/figures/maps/sites.png"
    assert cam["after_pid"] == "02-p1"
    assert '<span class="math" data-display="0">x_0</span>' in cam["caption_html"]
    assert [im["name"] for im in two["figures"][1]["images"]] == ["a-cover.png",
                                                                 "b-cover.png"]
    three = rv.item("03")
    assert "a few days earlier than the long-term mean" in three["blocks"][1]["text"]
    assert three["blocks"][4]["tag"] == "table" and three["blocks"][4]["pid"] == "03-p5"
    assert [l["label"] for l in three["meta"]["links"]] == ["Q-2", "Q-3"]
    assert three["meta"]["links"][0]["href"] == "/files/project/questions.md#q-2"
    four = rv.item("04")
    assert four["stub"] and four["blocks"] == [] and four["figures"] == []
    assert four["meta"]["status"] == "planned" and four["meta"]["touched"] is None
    with pytest.raises(NotFound):
        rv.item("99")


def test_threads_live_archive_and_stubs(ctx):
    data = ctx.threads.list_threads(targets=["reviewer/03", "reviewer/04"])
    ids = [t["thread_id"] for t in data["threads"]]
    assert ids[:4] == ["reviewer/03#0", "reviewer/03#1", "reviewer/03#2", "reviewer/03#3"]
    assert ids[4:8] == ["reviewer/03#a0", "reviewer/03#a1", "reviewer/03#a2", "reviewer/03#a3"]
    assert ids[8] == "reviewer/04#0"
    by = {t["thread_id"]: t for t in data["threads"]}
    assert by["reviewer/03#0"]["waiting_on"] == ["AI"]
    assert by["reviewer/03#1"]["waiting_on"] == ["AB"]
    assert by["reviewer/03#1"]["entries"][0]["speaker"] == "AB"   # the **AB**: spelling
    assert by["reviewer/03#3"]["waiting_on"] == ["AB"]            # AB's own placeholder
    archived = [t for t in data["threads"] if t["archived"]]
    assert all(t["state"] == "resolved" for t in archived)
    one = ctx.threads.list_threads(targets=["reviewer/01"])["threads"]
    assert [t["header"] for t in one] == ['¶2 · "replaced twice"', "¶3, last sentence",
                                          "General comment"]


def test_create_uses_the_document_stem_and_refuses_sourceless_stubs(ctx, example_project):
    out = ctx.threads.create("reviewer/02", text="First comment.", author="AB", sha="")
    assert out["file"] == "reviews/02-methods-review.md"
    assert (example_project / "reviews" / "02-methods-review.md").is_file()
    assert ctx.threads.target("reviewer/02")["file"] == "reviews/02-methods-review.md"
    with pytest.raises(BadRequest, match="no source file"):
        ctx.threads.create("reviewer/05", text="x", author="AB", sha="")


def test_check_is_clean_and_reports_a_missing_link_target(ctx, example_project):
    assert check_project(ctx) == []
    (example_project / "questions.md").unlink()
    problems = check_project(ctx)
    assert any("Q-1" in p for p in problems) and any("Q-2" in p for p in problems)


def test_check_reports_an_invalid_utf8_thread_file_by_name(ctx, example_project):
    assert check_project(ctx) == []
    path = example_project / "reviews" / "01-overview-review.md"
    path.write_bytes(path.read_bytes() + b"\n**AB:** bad byte \xff here\n")
    problems = check_project(ctx)
    assert any("01-overview-review.md" in p for p in problems)


def test_check_reports_a_create_that_live_could_never_find(example_project):
    cfg = example_project / "lectern.toml"
    text = cfg.read_text(encoding="utf-8")
    assert 'create = "reviews/{stem}-review.md"' in text
    cfg.write_text(text.replace('create = "reviews/{stem}-review.md"',
                                'create = "reviews/{stem}.md"'), encoding="utf-8")
    ctx = load_context(example_project)
    problems = check_project(ctx)
    assert any("threads.create" in p and "threads.live" in p for p in problems)


def test_bad_reviewer_options(example_project):
    cfg = example_project / "lectern.toml"
    text = cfg.read_text(encoding="utf-8")
    cfg.write_text(text.replace('drop_headings = ["Notes to self"]',
                                'drop_headings = ["Notes to self"]\nfigure_roots = ["nope"]'),
                   encoding="utf-8")
    with pytest.raises(ConfigError, match="figure_roots"):
        load_context(example_project)
    cfg.write_text(text.replace('reader = "status-table"', 'reader = "markdown-documents"'),
                   encoding="utf-8")
    with pytest.raises(ConfigError, match="shape"):
        load_context(example_project)


def test_cli_comment_with_pid_and_quote(capsys, example_project):
    code = main(["--root", str(example_project), "comment", "reviewer/03", "--as", "AI",
                 "--pid", "03-p2", "--quote", "earlier than the long-term mean",
                 "--text", "Worth a number?", "--json"])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    ctx = load_context(example_project)
    thread = [t for t in ctx.threads.list_threads(targets=["reviewer/03"])["threads"]
              if t["thread_id"] == out["thread_id"]][0]
    assert thread["header"] == "¶2 · “earlier than the long-term mean”"
    assert thread["anchor"]["pid"] == "03-p2"
    assert thread["anchor"]["prefix"].endswith("a few days ")


def test_reviewer_over_http(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        status, items = get_json(port, "/api/reviewer/items")
        assert status == 200 and [i["id"] for i in items] == ["01", "02", "03", "04", "05"]
        status, item = get_json(port, "/api/reviewer/items/02")
        assert status == 200 and item["figures"][0]["kind"] == "file"
        for src in [item["figures"][0]["src"]] + [im["src"] for im in item["figures"][1]["images"]]:
            status, headers, body = raw_request(port, "GET", src)
            assert status == 200 and headers["Content-Type"] == "image/png"
            assert body.startswith(b"\x89PNG")
        assert raw_request(port, "GET", "/files/figures/../lectern.toml")[0] == 404
