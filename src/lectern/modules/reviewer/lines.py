"""Source lines for markdown blocks.

Python-Markdown reports no source positions, so the reader works them out:

- `Tracked` carries, for every character of the text the reader renders, the line of the file it
  came from, through every step that removes text (front matter, comments, the title, the figure
  list, dropped sections).
- `chunks` splits that text at blank lines, never inside display math.
- `align` matches the blocks each chunk renders to, in order, against the blocks of the whole
  render, merging chunks where one block spans a blank line (a loose list, code with a blank line
  in it, a list item's continuation paragraph).

The whole render stays the only one shown: chunk renders only find where its blocks start and end.
A block that cannot be placed gets no lines, never a guess.

Lines are 1-based and counted as `Path.read_text` reads the file (universal newlines): a CRLF pair
is one line end.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# A run of chunks merged forward to agree with the whole render is cut off here: past it, the
# chunks are taken to be beyond help and the blocks after them get no lines.
MAX_MERGE = 50

RE_ATX = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")
RE_SETEXT = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")
RE_RULE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")


class Tracked:
    """A text and, for each of its characters, the 1-based line of the file it came from."""
    __slots__ = ("text", "lines")

    def __init__(self, text: str, lines: list):
        self.text = text
        self.lines = lines

    @classmethod
    def of(cls, text: str) -> "Tracked":
        lines = []
        parts = text.split("\n")
        for n, part in enumerate(parts, 1):
            lines.extend([n] * (len(part) + (1 if n < len(parts) else 0)))
        return cls(text, lines)

    def pick(self, spans) -> "Tracked":
        """The concatenation of the [start, end) `spans`, in the order given."""
        lines = []
        for a, b in spans:
            lines.extend(self.lines[a:b])
        return Tracked("".join(self.text[a:b] for a, b in spans), lines)

    def without(self, spans) -> "Tracked":
        """The text with the sorted, non-overlapping [start, end) `spans` removed."""
        keep, pos = [], 0
        for a, b in spans:
            keep.append((pos, a))
            pos = b
        keep.append((pos, len(self.text)))
        return self.pick(keep)

    def sub(self, pattern: re.Pattern, count: int = 0) -> "Tracked":
        """The text with `pattern`'s matches removed, as pattern.sub("", text, count) would."""
        spans = []
        for m in pattern.finditer(self.text):
            spans.append(m.span())
            if count and len(spans) == count:
                break
        return self.without(spans)

    def span_lines(self, start: int, end: int):
        """(first, last) file lines of the non-blank characters in [start, end), or None.
        Removing text never reorders what is left, so lines never decrease along the text and
        the first and last non-blank characters give the span."""
        seg = self.text[start:end]
        a, b = len(seg) - len(seg.lstrip()), len(seg.rstrip())
        if b <= a:
            return None
        return self.lines[start + a], self.lines[start + b - 1]


@dataclass
class Chunk:
    start: int        # [start, end) in the tracked text
    end: int
    text: str


def chunks(tracked: Tracked, keep_whole=()) -> list:
    """The runs of non-blank lines of `tracked`, never split inside one of the [start, end)
    spans of `keep_whole` (display math, which may hold a blank line)."""
    text = tracked.text
    out, start, pos = [], None, 0
    whole = sorted(keep_whole)
    for line in text.split("\n"):
        end = pos + len(line)
        blank = not line.strip()
        inside = any(a < pos < b for a, b in whole)
        if blank and not inside:
            if start is not None:
                out.append(Chunk(start, last_end, text[start:last_end]))
                start = None
        else:
            if start is None:
                start = pos
            last_end = end
        pos = end + 1
    if start is not None:
        out.append(Chunk(start, last_end, text[start:last_end]))
    return out


def align(doc_tags: list, chunk_tags: list, render_tags) -> list:
    """[(lo, hi, first, n)]: chunks[lo:hi] render the whole render's blocks [first, first + n).

    `chunk_tags[j]` is the tags chunk j renders on its own; `render_tags(lo, hi)` renders the
    chunks lo..hi-1 together. A chunk whose tags disagree with the next blocks is first merged
    into the group before it (which must still give that group's tags: a loose list's next item,
    a list item's continuation paragraph), else merged with the chunks after it until they agree
    (a block of raw HTML spanning blank lines). Where nothing agrees, the groups stop."""
    groups, i, j = [], 0, 0
    while j < len(chunk_tags):
        tags = chunk_tags[j]
        if doc_tags[i:i + len(tags)] == tags:
            groups.append([j, j + 1, i, len(tags)])
            i += len(tags)
            j += 1
            continue
        if groups:
            lo, _hi, first, n = groups[-1]
            if render_tags(lo, j + 1) == doc_tags[first:first + n]:
                groups[-1][1] = j + 1
                j += 1
                continue
        for k in range(j + 2, min(len(chunk_tags), j + MAX_MERGE) + 1):
            tags = render_tags(j, k)
            if tags and doc_tags[i:i + len(tags)] == tags:
                groups.append([j, k, i, len(tags)])
                i += len(tags)
                j = k
                break
        else:
            break
    return [tuple(g) for g in groups]


def split_group(text: str, n: int) -> list | None:
    """[(start, end)] offsets in `text` of the `n` blocks one run of lines renders, when its
    headings and rules divide it into exactly `n` parts; else None (the blocks share the run).
    An ATX heading or a rule is a part of its own; a setext heading is its underline and the line
    above it."""
    lines, pos = [], 0
    for line in text.split("\n"):
        lines.append((pos, pos + len(line), line))
        pos += len(line) + 1
    cuts = set()
    for k, (_a, _b, line) in enumerate(lines):
        if RE_ATX.match(line) or (RE_RULE.match(line) and not _underline(lines, k)):
            cuts.update((k, k + 1))
        elif _underline(lines, k):
            cuts.update((k - 1, k + 1))
    bounds = sorted(c for c in cuts if 0 < c < len(lines))
    parts, prev = [], 0
    for c in bounds + [len(lines)]:
        if c > prev:
            parts.append((lines[prev][0], lines[c - 1][1]))
        prev = c
    return parts if len(parts) == n else None


def _underline(lines, k) -> bool:
    """True if line k underlines the line above it as a setext heading."""
    return k > 0 and bool(RE_SETEXT.match(lines[k][2])) and bool(lines[k - 1][2].strip()) \
        and not RE_ATX.match(lines[k - 1][2])


def widen(span, comments) -> tuple:
    """`span` (first, last), grown until it cuts through none of the (first, last) line spans of
    `comments`: a block's lines never hold half a comment."""
    a, b = span
    grown = True
    while grown:
        grown = False
        for c1, c2 in comments:
            if c1 <= b and c2 >= a and (c1 < a or c2 > b):
                a, b, grown = min(a, c1), max(b, c2), True
    return a, b
