import re

from helpers import raw_request, running_server
from jsharness import PKG, run_node
from lectern.context import load_context
from lectern.modules.checkpoints.module import build_blocks
from lectern.modules.checkpoints.records import Decision, Record
from test_web_reviewer import FAKE_DOM, tree

STATIC = PKG / "modules" / "checkpoints" / "static"

BLOCK_TEXTS = """
import fs from "node:fs";
""" + FAKE_DOM + """
const { blockText } = await import("./web/text.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
process.stdout.write(JSON.stringify(input.map((json) => blockText(build(json, null)).text)));
"""


def element(block):
    return {"tag": block["tag"], "attrs": {"data-pid": block["pid"]},
            "children": tree(block["html"])}


def test_block_text_equals_the_browsers_block_text(tmp_path, example_project):
    """For checkpoints too: every block's `text` is what blockText() reads from its
    `html` in the browser, so anchors made on either side agree."""
    ctx = load_context(example_project)
    cp = ctx.module("checkpoints")
    blocks = [b for item_id in cp.item_ids() for b in cp.item(item_id)["blocks"]]
    rec = Record(id="2026-02-02-a", date="2026-02-02", title="T", author="AI",
                 summary="Use <b>bold</b> & $x_0$ here, \\cite{smith2020}.\n\nSecond one.",
                 decisions=[Decision(1, "Keep a < b & c > d; see $$E = mc^2$$.", "proposed")],
                 next=["Quote \"this\" and 'that'."])
    blocks += build_blocks(rec)
    assert len(blocks) == 31
    texts = run_node(tmp_path, BLOCK_TEXTS, [element(b) for b in blocks])
    assert texts == [b["text"] for b in blocks]


def test_view_contract():
    view = (STATIC / "view.js").read_text(encoding="utf-8")
    for member in ("async render(", "threadTargets(", "locate(", "orderKey(",
                   "selectionAnchor(", "reveal(", "export default view",
                   "export async function oweActions("):
        assert member in view, member
    record = (STATIC / "record.js").read_text(encoding="utf-8")
    assert "This checkpoint changed on disk — showing the current version." in record
    for needle in ("CONFLICT_TOAST", "e.status === 409", "ctx.refresh()", "cp-approve",
                   "cp-reject-confirm", '"Decide: " + d.text !== owe.what'):
        assert needle in view, needle
    for needle in ("ctx.refresh()", '"../../web/text.js"', '"../../web/anchors.js"',
                   "cp-ack", "cp-approve", "cp-reject", "cp-reject-confirm", "cp-comment",
                   "e.status === 409", "hasTypedDraft()", "openDraft("):
        assert needle in record, needle
    css = (STATIC / "view.css").read_text(encoding="utf-8")
    page = re.search(r"\.cp-page \{([^}]*)\}", css)
    assert page and "overflow-y: auto" in page.group(1)
    assert "@media (max-width: 760px)" in css


def test_view_assets_are_served(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        for name, ctype in (("view.js", "text/javascript"), ("record.js", "text/javascript"),
                            ("view.css", "text/css")):
            status, headers, _ = raw_request(port, "GET", "/modules/checkpoints/" + name)
            assert status == 200 and headers["Content-Type"].startswith(ctype), name
