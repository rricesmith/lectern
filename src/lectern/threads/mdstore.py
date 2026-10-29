"""The markdown thread format: parse, serialize and append, losslessly.

    ## ¶12 · "quoted text"
    <!-- anchor: {"pid": "...", "quote": "...", "prefix": "...", "suffix": "..."} -->

    **AB:** a comment

    **AI:** a reply

A thread is a `## ` header line plus `**<speaker>:**` entries (the `**<speaker>**:` spelling also
parses); speakers are the keys of [people]. Text before the first header is a free-form preamble.
Header and entry scans are fence-aware: lines inside ``` or ~~~ fences never count, so a fenced
example of the format (common in a file's preamble) is not mistaken for real threads.

A thread is resolved when its last entry begins -- at the very start -- with a verdict
(APPROVE, APPROVED, REJECT, REJECTED, optionally bold) or a closing note (RESOLVED ...), written by
one of the `closers` the caller names (the reviewers); the same words from anyone
else are ordinary text. A verdict word in the middle of an entry does not count: "I would not have
APPROVED that" is not a verdict.

Thread.raw is a verbatim slice of the file and serialize() concatenates the slices, so an
untouched file round-trips byte for byte, CRLF included. Lines are split on "\\n" only.
"""
from __future__ import annotations

import json
import re

from ..errors import BadRequest, NotFound
from .model import Entry, Thread, ThreadFile

HEADER_RE = re.compile(r"^##\s+(.*)$")
ANCHOR_RE = re.compile(r"<!--\s*anchor:\s*(\{.*?\})\s*-->", re.DOTALL)
ANCHOR_MARK_RE = re.compile(r"<!--\s*anchor:", re.IGNORECASE)
# "APPROVE"/"APPROVED" and "REJECT"/"REJECTED" (a bare "REJECT" included). Case-sensitive: a
# verdict is written in caps, so a
# lowercase or sentence-case echo of the word ("Resolved in the new draft, please check.") is
# an ordinary reply, not a verdict, and must not resolve the thread.
VERDICT_RE = re.compile(r"^\s*(?:\*\*)?(APPROVED?|REJECT(?:ED)?)\b")
RESOLVED_NOTE_RE = re.compile(r"^\s*RESOLVED\b")
RULE_LINE_RE = re.compile(r"^-{3,}$")
TRAILING_RULE_RE = re.compile(r"(?:\r?\n)+-{3,}[ \t]*(?:\r?\n)*\Z")
ENTRY_TRAILING_RULE_RE = re.compile(r"(?:\n[ \t]*-{3,}[ \t]*)+\Z")
FENCES = ("```", "~~~")
VERDICT_WORDS = {"approved": "APPROVED", "rejected": "REJECTED"}


def entry_re(speakers) -> re.Pattern:
    names = sorted(speakers, key=len, reverse=True)
    if not names:
        return re.compile(r"(?!)")
    alternatives = "|".join(re.escape(s) for s in names)
    return re.compile(r"^\*\*(%s)(?::\*\*|\*\*:)[ \t]?(.*)$" % alternatives)


def split_lines(text: str) -> list:
    """Lines with their terminators. Only "\\n" ends a line (str.splitlines would also split
    on \\x0c, \\x1c-\\x1e, \\x85, \\u2028 and \\u2029, which markdown does not)."""
    parts = text.split("\n")
    lines = [p + "\n" for p in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def _content(line: str) -> str:
    if line.endswith("\r\n"):
        return line[:-2]
    if line.endswith("\n"):
        return line[:-1]
    return line


def newline_of(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _unfenced(lines):
    """(index, line) for lines outside ``` / ~~~ fences; fence lines themselves are skipped.
    Assumes fences do not nest."""
    in_fence = False
    for i, line in enumerate(lines):
        if _content(line).strip().startswith(FENCES):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield i, line


def _iter_entries(lines, ere):
    """(speaker, text, start_index) per entry, fence-aware. An entry runs from its marker line
    to the next marker line, so multi-paragraph entries stay whole. start_index is the marker
    line's index in `lines`. The one scan that both parsing and placeholder removal use."""
    current = None
    for i, line in _unfenced(lines):
        m = ere.match(_content(line))
        if m:
            if current:
                yield _finish(current)
            current = (m.group(1), [m.group(2) + "\n"], i)
        elif current:
            current[1].append(line)
    if current:
        yield _finish(current)


def _finish(current):
    """An entry runs to the next marker or header, so the separator rule that closes a thread
    lands at the end of its last entry; it is dropped from the displayed text (raw is kept)."""
    speaker, parts, start = current
    text = "".join(parts).replace("\r\n", "\n").strip()
    return speaker, ENTRY_TRAILING_RULE_RE.sub("", text).strip(), start


def closes(text: str) -> bool:
    """True if `text` begins with a closing word: a verdict or a RESOLVED note."""
    return bool(VERDICT_RE.match(text or "") or RESOLVED_NOTE_RE.match(text or ""))


def verdict_of(text: str):
    m = VERDICT_RE.match(text)
    if not m:
        return None
    return "approved" if m.group(1).upper().startswith("APPROVE") else "rejected"


def _anchor(raw: str):
    m = ANCHOR_RE.search(raw)
    if not m:
        return None
    try:
        value = json.loads(m.group(1))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _header_content(index: int, line: str) -> str:
    """`_content(line)`, tolerating a leading BOM on the file's very first line: a thread file
    read as plain UTF-8 (not utf-8-sig, to keep parse->serialize byte-exact) carries a literal
    U+FEFF there, which must not hide a header that starts on line 1."""
    content = _content(line)
    if index == 0 and content.startswith("\ufeff"):
        return content[1:]
    return content


def parse(text: str, speakers, archived: bool = False, closers=None) -> ThreadFile:
    """The threads of `text`. `closers` names the speakers whose closing entries close a thread
    (and carry a verdict); None counts anyone's, which only a round-trip check may rely on."""
    ere = entry_re(speakers)
    lines = split_lines(text)
    newline = newline_of(text)
    starts = [i for i, line in _unfenced(lines) if HEADER_RE.match(_header_content(i, line))]
    if not starts:
        return ThreadFile(preamble=text, threads=[], newline=newline)
    preamble = "".join(lines[:starts[0]])
    bounds = starts + [len(lines)]
    threads = []
    for a, b in zip(bounds, bounds[1:]):
        raw = "".join(lines[a:b])
        header = HEADER_RE.match(_header_content(a, lines[a])).group(1).strip()
        entries = [Entry(s, t, verdict_of(t) if closers is None or s in closers else None)
                   for s, t, _ in _iter_entries(split_lines(raw), ere)]
        last = entries[-1] if entries else None
        resolved = last is not None and closes(last.text) and (
            closers is None or last.speaker in closers)
        threads.append(Thread(header=header, raw=raw, anchor=_anchor(raw), entries=entries,
                              resolved=resolved, archived=archived))
    return ThreadFile(preamble=preamble, threads=threads, newline=newline)


# --- write path -------------------------------------------------------------------------


def check_header(header) -> None:
    if not isinstance(header, str) or not header.strip():
        raise BadRequest("header: must be a non-empty string")
    if "\n" in header or "\r" in header:
        raise BadRequest("header: may not contain a newline")


def check_comment_text(text, speakers) -> None:
    """Refuse text that would change the file's structure when parsed back: a line that is a
    '## ' header or an entry marker (checked with the parser's own regexes), an anchor comment,
    or an unclosed fence (which would hide every later thread). Markers in mid-line are fine."""
    if not isinstance(text, str):
        raise BadRequest("text: must be a string")
    ere = entry_re(speakers)
    fences = 0
    for line in text.replace("\r\n", "\n").split("\n"):
        if HEADER_RE.match(line):
            raise BadRequest("text: a line looks like a '## ' thread header and would be "
                             f"misparsed as one: {line[:60]!r}")
        if ere.match(line):
            raise BadRequest("text: a line looks like an entry marker and would be misparsed "
                             f"as a new entry: {line[:60]!r}")
        if line.strip().startswith(FENCES):
            fences += 1
    if ANCHOR_MARK_RE.search(text):
        raise BadRequest("text: contains an '<!-- anchor:' comment")
    if fences % 2:
        raise BadRequest("text: opens a code fence without closing it; that would hide every "
                         "later thread in the file")


def ends_with_rule(text: str) -> bool:
    """True if `text`, ignoring trailing blank lines, ends in a thematic break of 3+ dashes."""
    trimmed = text.rstrip()
    if not trimmed:
        return False
    return bool(RULE_LINE_RE.match(trimmed.split("\n")[-1].strip()))


def anchor_comment(anchor: dict) -> str:
    body = json.dumps(anchor, ensure_ascii=False).replace("-->", "--\\u003e")
    return f"<!-- anchor: {body} -->"


def set_anchor(text: str, index: int, anchor: dict) -> str:
    """`text` with thread `index`'s anchor comment replaced by `anchor`'s; every other byte of
    the file is kept. A thread without an anchor comment is refused: there is nothing to
    replace."""
    tf = parse(text, [])
    if not 0 <= index < len(tf.threads):
        raise NotFound(f"no thread at index {index}")
    thread = tf.threads[index]
    m = ANCHOR_RE.search(thread.raw)
    if m is None:
        raise BadRequest(f"thread {index} has no anchor to replace")
    thread.raw = thread.raw[:m.start()] + anchor_comment(anchor) + thread.raw[m.end():]
    return tf.serialize()


def _with_newlines(text: str, newline: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", newline)


def _check_author(author, speakers) -> None:
    if author not in speakers:
        raise BadRequest(f"author: {author!r} is not in [people]")


def append_thread(text: str, *, header: str, anchor, body: str, author: str, speakers) -> str:
    check_header(header)
    check_comment_text(body, speakers)
    _check_author(author, speakers)
    if not body.strip():
        raise BadRequest("text: must not be empty")
    tf = parse(text, speakers)
    nl = tf.newline
    out = tf.serialize()
    if out and not out.endswith("\n"):
        out += nl
    if tf.threads and not ends_with_rule(out):
        out += nl + "---" + nl
    out += nl + "## " + header.strip() + nl
    if anchor:
        out += anchor_comment(anchor) + nl
    out += nl + f"**{author}:** " + _with_newlines(body.strip(), nl) + nl
    return out


def _strip_last_entry(raw: str, speakers) -> str:
    lines = split_lines(raw)
    last = None
    for _speaker, _text, start in _iter_entries(lines, entry_re(speakers)):
        last = start
    return raw if last is None else "".join(lines[:last])


def append_entry(text: str, index: int, *, body: str, author: str, speakers,
                 verdict: str | None = None) -> str:
    """Append an entry to thread `index`. A trailing '[pending' placeholder written by the
    same author is replaced, not stacked under. A separator rule closing the thread is kept."""
    body = body or ""
    check_comment_text(body, speakers)
    _check_author(author, speakers)
    if verdict is not None and verdict not in VERDICT_WORDS:
        raise BadRequest("verdict: must be 'approved' or 'rejected'")
    tf = parse(text, speakers)
    if not 0 <= index < len(tf.threads):
        raise NotFound(f"no thread at index {index}")
    payload = body.strip()
    if verdict:
        payload = VERDICT_WORDS[verdict] + (" — " + payload if payload else "")
    if not payload:
        raise BadRequest("text: required unless a verdict is given")
    nl = tf.newline
    thread = tf.threads[index]
    raw = thread.raw
    trailing = ""
    m = TRAILING_RULE_RE.search(raw)
    if m:
        trailing = m.group(0)
        raw = raw[:m.start()]
    if thread.entries and thread.entries[-1].placeholder \
            and thread.entries[-1].speaker == author:
        raw = _strip_last_entry(raw, speakers)
    thread.raw = (raw.rstrip("\r\n") + nl + nl + f"**{author}:** "
                  + _with_newlines(payload, nl) + (trailing if trailing else nl))
    return tf.serialize()
