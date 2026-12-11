"""web/inline.js, the inline markup of thread entries (links, bare URLs, bold, code), under Node."""
from pathlib import Path

from jsharness import run_node

DRIVER = """
import fs from "node:fs";
import { segments } from "./web/inline.js";
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
process.stdout.write(JSON.stringify(input.map((t) => segments(t))));
"""

CASES = {
    # A markdown link, with text on both sides.
    "See [22 CFR 120.50](https://www.law.cornell.edu/cfr/text/22/120.50): export.": [
        {"type": "text", "text": "See "},
        {"type": "link", "text": "22 CFR 120.50",
         "href": "https://www.law.cornell.edu/cfr/text/22/120.50"},
        {"type": "text", "text": ": export."},
    ],
    # A bare URL ending a sentence: the full stop is not part of it.
    "Release: https://www.ecfr.gov/current/title-22/section-120.56.": [
        {"type": "text", "text": "Release: "},
        {"type": "link", "text": "https://www.ecfr.gov/current/title-22/section-120.56",
         "href": "https://www.ecfr.gov/current/title-22/section-120.56"},
        {"type": "text", "text": "."},
    ],
    # A bare URL inside parentheses, and one whose own parentheses are balanced.
    "(see https://x.org/a) and https://en.wikipedia.org/wiki/A_(b)": [
        {"type": "text", "text": "(see "},
        {"type": "link", "text": "https://x.org/a", "href": "https://x.org/a"},
        {"type": "text", "text": ") and "},
        {"type": "link", "text": "https://en.wikipedia.org/wiki/A_(b)",
         "href": "https://en.wikipedia.org/wiki/A_(b)"},
    ],
    # Bold and code; a markdown link whose url has balanced parentheses.
    "**Judge:** run `tables.py` on [the page](https://e.org/A_(b)).": [
        {"type": "bold", "text": "Judge:"},
        {"type": "text", "text": " run "},
        {"type": "code", "text": "tables.py"},
        {"type": "text", "text": " on "},
        {"type": "link", "text": "the page", "href": "https://e.org/A_(b)"},
        {"type": "text", "text": "."},
    ],
    # Only http(s) becomes a link; other schemes and unclosed markup stay text.
    "[x](javascript:alert(1)) **open and ftp://a.b/c\nnext line": [
        {"type": "text", "text": "[x](javascript:alert(1)) **open and ftp://a.b/c\nnext line"},
    ],
    "": [],
}


def test_inline_segments(tmp_path: Path):
    texts = list(CASES)
    got = run_node(tmp_path, DRIVER, texts)
    for text, segs in zip(texts, got):
        assert segs == CASES[text], text
