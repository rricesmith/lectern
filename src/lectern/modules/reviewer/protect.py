"""Protect math and citations from Markdown: pull them out into tokens, restore them after.

Math is extracted first, then \\cite{}: Markdown would otherwise read underscores in cite keys
and in LaTeX as emphasis. Figure captions reuse the same pair so caption math renders exactly
like paragraph math."""
from __future__ import annotations

import html as html_mod
import re

RE_DISPLAY = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
RE_INLINE = re.compile(r"(?<!\$)\$([^$\n]+?)\$(?!\$)")
RE_CITE = re.compile(r"\\cite\{([^}]*)\}")


def protect(text):
    r"""Pull math and cites out into tokens markdown cannot touch.

    Public because figure captions reuse it (figures.caption_html).
    """
    store = []

    def stash(payload):
        store.append(payload)
        return "\x00MTH%d\x00" % (len(store) - 1)

    def on_display(m):
        return stash('<span class="math" data-display="1">%s</span>'
                     % html_mod.escape(m.group(1).strip()))

    def on_inline(m):
        return stash('<span class="math" data-display="0">%s</span>'
                     % html_mod.escape(m.group(1).strip()))

    def on_cite(m):
        key = m.group(1)
        cls = "cite todo" if key.startswith("TODO") else "cite"
        return stash('<span class="%s" data-key="%s">[%s]</span>'
                     % (cls, html_mod.escape(key), html_mod.escape(key)))

    text = RE_DISPLAY.sub(on_display, text)
    text = RE_INLINE.sub(on_inline, text)
    text = RE_CITE.sub(on_cite, text)
    return text, store


def restore(rendered, store):
    for i, payload in enumerate(store):
        rendered = rendered.replace("\x00MTH%d\x00" % i, payload)
    return rendered
