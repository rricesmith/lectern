"""Reference patterns for markdown documents (P5 spec §8.2): plain-text cross-references
("§3", "Section 3", "Table cuts") that become links behaving like LaTeX references.

The reader marks each match with a placeholder, `<a class="ref" data-ref="item:3">§3</a>`,
because only the module knows every item and which document shows which figure; the module
resolves the placeholders into links (`#/reviewer/<item>`, with `data-target-fid` for a figure)
or back into plain text. A link wraps the matched text and adds none, so a block's text, and
every anchor on it, is the same with or without links.
"""
from __future__ import annotations

import html as html_mod
import re
from html.parser import HTMLParser
from urllib.parse import quote

from ...errors import ConfigError

GROUPS = ("item", "figure")
SKIP_TAGS = {"a", "code", "pre", "script", "style"}
SKIP_CLASSES = {"math", "cite"}
VOID = {"br", "hr", "img", "input", "meta", "link", "wbr", "col", "area", "source"}
PLACEHOLDER = re.compile(r'<a class="ref" data-ref="(item|figure):([^"]*)">(.*?)</a>',
                         re.DOTALL)


def compile_patterns(value, where: str) -> list:
    """[(regex, group)] from a `references` option, in order; a ConfigError names a bad entry."""
    if not isinstance(value, list):
        raise ConfigError(f"{where}: must be a list of tables, each with a 'pattern'")
    out = []
    for i, entry in enumerate(value):
        here = f"{where}[{i}]"
        if not isinstance(entry, dict):
            raise ConfigError(f"{here}: must be a table with a 'pattern'")
        unknown = sorted(set(entry) - {"pattern"})
        if unknown:
            raise ConfigError(f"{here}: unknown key(s) {', '.join(unknown)}; allowed: pattern")
        pattern = entry.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            raise ConfigError(f"{here}.pattern: must be a non-empty string")
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise ConfigError(f"{here}.pattern: {exc}") from None
        groups = [g for g in GROUPS if g in regex.groupindex]
        if len(groups) != 1:
            raise ConfigError(f"{here}.pattern: needs exactly one of the named groups "
                              "(?P<item>…) or (?P<figure>…)")
        out.append((regex, groups[0]))
    return out


def link_text(text: str, patterns) -> str:
    """`text` (HTML text between tags) with every match wrapped in a placeholder. Patterns are
    tried in order; a match overlapping an earlier one is dropped."""
    spans = []
    for regex, group in patterns:
        for m in regex.finditer(text):
            if m.end() > m.start() and not any(m.start() < e and s < m.end()
                                               for s, e, _g, _v in spans):
                spans.append((m.start(), m.end(), group, m.group(group) or ""))
    if not spans:
        return text
    out, at = [], 0
    for start, end, group, value in sorted(spans):
        out.append(text[at:start])
        out.append('<a class="ref" data-ref="%s:%s">%s</a>'
                   % (group, html_mod.escape(value, quote=True), text[start:end]))
        at = end
    out.append(text[at:])
    return "".join(out)


class _Linker(HTMLParser):
    """Copies HTML through, linking text outside code, math, citations and links."""

    def __init__(self, patterns):
        super().__init__(convert_charrefs=False)
        self.patterns = patterns
        self.out = []
        self.skip = []           # per open element: is its text out of bounds?

    def skipping(self) -> bool:
        return bool(self.skip) and self.skip[-1]

    def handle_starttag(self, tag, attrs):
        self.out.append(self.get_starttag_text())
        if tag in VOID:
            return
        classes = set((dict(attrs).get("class") or "").split())
        self.skip.append(self.skipping() or tag in SKIP_TAGS or bool(classes & SKIP_CLASSES))

    def handle_startendtag(self, tag, attrs):
        self.out.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        self.out.append("</%s>" % tag)
        if tag not in VOID and self.skip:
            self.skip.pop()

    def handle_data(self, data):
        self.out.append(data if self.skipping() else link_text(data, self.patterns))

    def handle_entityref(self, name):
        self.out.append("&%s;" % name)

    def handle_charref(self, name):
        self.out.append("&#%s;" % name)

    def handle_comment(self, data):
        self.out.append("<!--%s-->" % data)


def link_references(html: str, patterns) -> str:
    """`html` with every pattern match in its running text marked by a placeholder."""
    if not patterns:
        return html
    linker = _Linker(patterns)
    linker.feed(html)
    linker.close()
    return "".join(linker.out)


def resolve_references(html: str, find_item, find_figure, unresolved=None) -> str:
    """The placeholders in `html` as links, or as plain text where `find_item(value)` (an item
    id) or `find_figure(value)` (an (item id, fid) pair) finds nothing; each of those is
    appended to `unresolved` as (kind, value, text) when a list is given."""
    if 'data-ref="' not in html:
        return html

    def sub(m):
        kind, value, text = m.group(1), html_mod.unescape(m.group(2)), m.group(3)
        if kind == "item":
            item = find_item(value)
            if item is not None:
                return '<a class="ref" href="#/reviewer/%s">%s</a>' % (quote(item, safe=""),
                                                                     text)
        else:
            found = find_figure(value)
            if found is not None:
                item, fid = found
                return ('<a class="ref" href="#/reviewer/%s" data-target-fid="%s">%s</a>'
                        % (quote(item, safe=""), html_mod.escape(fid, quote=True), text))
        if unresolved is not None:
            unresolved.append((kind, value, html_mod.unescape(text)))
        return text

    return PLACEHOLDER.sub(sub, html)
