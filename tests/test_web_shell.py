import re
from pathlib import Path

from helpers import raw_request, running_server
from jsharness import PKG, WEB, run_node
from lectern.context import load_context


def all_js():
    return list(WEB.glob("*.js")) + list((PKG / "modules").glob("*/static/*.js"))


def rule(css, selector):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return m.group(1) if m else ""


def test_index_page_contract():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for needle in ('<script type="module" src="/web/shell.js">',
                   '<script defer src="/web/katex/katex.min.js">',
                   'href="/web/katex/katex.min.css"', 'href="/web/theme.css"',
                   'id="app" class="app"', 'id="view" class="view"',
                   'id="thread-panel" class="thread-panel" data-scroll-key="panel"',
                   '<div id="comment-button" hidden>'):
        assert needle in html, needle
    assert "http://" not in html and "https://" not in html  # no CDN
    # The name lives in one place (lectern/__init__.py): the static page's title/brand are a
    # neutral placeholder, immediately overwritten by shell.js with the project's own title.
    assert "lectern" not in html.lower()


def test_theme_layout_contract():
    css = (WEB / "theme.css").read_text(encoding="utf-8")
    app = rule(css, ".app")
    assert "height: 100vh" in app and "overflow: hidden" in app
    assert "overflow-y: auto" in rule(css, ".thread-panel")
    assert "position: fixed" in rule(css, "#comment-button")
    assert "@media (prefers-color-scheme: dark)" in css
    assert ':root[data-theme="dark"]' in css
    assert "@media (max-width: 1100px)" in css
    assert ".thread.in-view::before" in css and "@keyframes flash-ring" in css
    assert "lectern" not in css.lower()


def test_no_script_calls_scroll_into_view():
    for path in all_js():
        assert "scrollIntoView" not in path.read_text(encoding="utf-8"), path.name


RENDER_MATH = """
import fs from "node:fs";
import { renderMath } from "./web/math.js";
const calls = [];
const katex = { render(text, el, opts) { calls.push({ text, opts }); } };
const el = (text, display) => ({ textContent: text, dataset: { display } });
const root = { querySelectorAll(sel) { return sel === "span.math" ? [el("m_{x}", "0"), el("E = mc^2", "1")] : []; } };
renderMath(root, katex);
globalThis.katex = katex;
renderMath(root);
process.stdout.write(JSON.stringify(calls));
"""


def test_render_math_asks_katex_for_html_only(tmp_path):
    calls = run_node(tmp_path, RENDER_MATH)
    assert len(calls) == 4
    for c in calls:
        assert c["opts"]["output"] == "html"
        assert c["opts"]["throwOnError"] is False
    by = {c["text"]: c["opts"] for c in calls}
    assert by["m_{x}"]["displayMode"] is False and by["E = mc^2"]["displayMode"] is True


def test_shell_assets_are_served_with_the_right_types(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        for path, ctype in (("/web/shell.js", "text/javascript"),
                            ("/web/api.js", "text/javascript"),
                            ("/web/theme.css", "text/css"),
                            ("/web/katex/katex.min.js", "text/javascript"),
                            ("/web/katex/fonts/KaTeX_Main-Regular.woff2", "font/woff2")):
            status, headers, _ = raw_request(port, "GET", path)
            assert status == 200, path
            assert headers["Content-Type"].startswith(ctype), path
