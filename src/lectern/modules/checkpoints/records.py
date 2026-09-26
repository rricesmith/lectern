"""The checkpoint record format: parse, the canonical layout, and targeted line edits.

A record is one markdown file: a front-matter block between `---` lines (`id`, `date`, `title`,
`author`, optional `acknowledged: <person> <date>`), then `## ` sections with fixed names in a
fixed order (SECTIONS). List sections hold `- ` bullets in column 0; a line starting with
whitespace continues the bullet above it (joined with one space); an empty list is `- none`.

parse() never raises: whatever does not follow the grammar is reported in Record.problems and
otherwise skipped, so one bad line never hides a record. Decisions are numbered by their bullet
position, including bullets that fail to parse, so a number always names the same line that
the edits below change.

The edits (acknowledge, decide, applied) change exactly one line and keep every other byte,
including the file's own newline style. Lines are split on "\\n" only (mdstore.split_lines).
"""
from __future__ import annotations

import datetime
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ...address import parse_address
from ...errors import BadRequest, NotFound, check_utf8_encodable
from ...threads.mdstore import newline_of, split_lines

RECORD_ID_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z]$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PERSON = r"[A-Za-z][A-Za-z0-9_-]*"
PERSON_RE = re.compile(rf"^{PERSON}$")
SECTIONS = ("Summary", "Done", "Decisions", "Owes", "Touched", "Next", "Commits")
FRONT_KEYS = ("id", "date", "title", "author", "acknowledged")
STATES = ("proposed", "approved", "applied", "rejected")
SEP = " — "   # the separator before a reason or note: an em dash with a space on each side

FRONT_LINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):[ \t]*(.*?)[ \t]*$")
ACK_RE = re.compile(rf"^({PERSON}) (\d{{4}}-\d{{2}}-\d{{2}})$")
HEADING_RE = re.compile(r"^## (.*)$")
DECISION_RE = re.compile(r"^\[([^\]\n]*)\][ \t]+(\S.*)$")
MARKER_RE = re.compile(
    rf"^(?:(?P<proposed>proposed)"
    rf"|(?P<verdict>approved|rejected) (?P<by>{PERSON}) (?P<date>\d{{4}}-\d{{2}}-\d{{2}})"
    rf"(?:{SEP}(?P<reason>[^\]\n]*?))?"
    rf"(?:; applied (?P<applied_by>{PERSON}) (?P<applied_date>\d{{4}}-\d{{2}}-\d{{2}})"
    rf"(?:{SEP}(?P<note>[^\]\n]*))?)?)$")
OWES_RE = re.compile(rf"^({PERSON}):[ \t]+(\S.*)$")
COMMIT_RE = re.compile(r"^([A-Za-z0-9._-]+) ([0-9a-fA-F]{7,40}) (\S.*)$")
EVIDENCE_WORD = "Evidence:"
EVIDENCE_TAIL_RE = re.compile(r"^\s*`[^`\n]+`(?:\s*,\s*`[^`\n]+`)*\s*$")
REF_RE = re.compile(r"`([^`\n]+)`")
MARKER_START_RE = re.compile(r"^- \[([^\]\n]*)\]")


def today() -> str:
    """The one source of dates for records. Tests patch `records.today`."""
    return datetime.date.today().isoformat()


@dataclass
class Decision:
    n: int
    text: str
    state: str                        # one of STATES
    by: str | None = None
    date: str | None = None
    reason: str | None = None
    applied_by: str | None = None
    applied_date: str | None = None
    note: str | None = None

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class Record:
    id: str
    date: str
    title: str
    author: str
    acknowledged: dict | None = None                       # {"by", "date"}
    summary: str = ""
    done: list = field(default_factory=list)               # [{"text", "evidence": [ref]}]
    decisions: list = field(default_factory=list)          # [Decision]
    owes: list = field(default_factory=list)               # [{"who", "what"}]
    touched: list = field(default_factory=list)            # [address]
    next: list = field(default_factory=list)               # [str]
    commits: list = field(default_factory=list)            # [{"repo", "sha", "subject"}]
    history: bool = False
    source: Path | None = None
    sha: str = ""
    problems: list = field(default_factory=list)


def _content(line: str) -> str:
    if line.endswith("\r\n"):
        return line[:-2]
    if line.endswith("\n"):
        return line[:-1]
    return line


def _terminator(line: str) -> str:
    return line[len(_content(line)):]


@dataclass
class _Layout:
    lines: list                                      # split_lines(text)
    front: dict = field(default_factory=dict)        # key -> (line index, value)
    front_close: int | None = None                   # index of the closing '---'
    sections: dict = field(default_factory=dict)     # name -> [body line indexes]
    problems: list = field(default_factory=list)


def _scan(text: str) -> _Layout:
    lay = _Layout(split_lines(text))
    lines = lay.lines
    body_start = 0
    if lines and _content(lines[0]).lstrip("\ufeff") == "---":
        for j in range(1, len(lines)):
            c = _content(lines[j])
            if c == "---":
                lay.front_close = j
                break
            if not c.strip():
                continue
            m = FRONT_LINE_RE.match(c)
            if not m:
                lay.problems.append(f"line {j + 1}: not a 'key: value' front-matter line")
                continue
            key, value = m.group(1), m.group(2)
            if key not in FRONT_KEYS:
                lay.problems.append(f"front matter: unknown key {key!r} (ignored)")
            elif key in lay.front:
                lay.problems.append(f"front matter: duplicate key {key!r}")
            else:
                lay.front[key] = (j, value)
        if lay.front_close is None:
            lay.problems.append("front matter: no closing '---' line")
            return lay
        body_start = lay.front_close + 1
    else:
        lay.problems.append("no front matter: a record starts with a '---' line")
    current, last = None, -1
    for j in range(body_start, len(lines)):
        c = _content(lines[j])
        m = HEADING_RE.match(c)
        if m:
            name = m.group(1).strip()
            if name not in SECTIONS:
                lay.problems.append(f"line {j + 1}: unknown section {name!r} (ignored)")
                current = "-"
                continue
            if name in lay.sections:
                lay.problems.append(f"line {j + 1}: duplicate section {name!r} (ignored)")
                current = "-"
                continue
            if SECTIONS.index(name) < last:
                lay.problems.append(f"line {j + 1}: section {name!r} is out of order")
            last = max(last, SECTIONS.index(name))
            lay.sections[name] = []
            current = name
            continue
        if current is None:
            if c.strip():
                lay.problems.append(f"line {j + 1}: text before the first section")
            continue
        if current != "-":
            lay.sections[current].append(j)
    return lay


def _bullets(lay: _Layout, name: str, problems: list) -> list:
    """[(first line index, text)] for a list section; `- none` alone means an empty list."""
    items = []
    for j in lay.sections.get(name, []):
        raw = _content(lay.lines[j])
        if not raw.strip():
            continue
        if raw.startswith("- "):
            items.append([j, raw[2:].strip()])
        elif raw[0] in " \t" and items:
            items[-1][1] = (items[-1][1] + " " + raw.strip()).strip()
        else:
            problems.append(f"line {j + 1}: {name} holds '- ' list items only")
    if len(items) == 1 and items[0][1] == "none":
        return []
    return [(j, text) for j, text in items]


def _split_evidence(text: str) -> tuple:
    """(claim, refs): the last 'Evidence:' that is followed only by backticked refs."""
    starts = [m.start() for m in re.finditer(re.escape(EVIDENCE_WORD), text)]
    for pos in reversed(starts):
        tail = text[pos + len(EVIDENCE_WORD):]
        if EVIDENCE_TAIL_RE.match(tail):
            return text[:pos].rstrip(), [r.strip() for r in REF_RE.findall(tail)]
    return text, []


def _decision(n: int, text: str, problems: list):
    m = DECISION_RE.match(text)
    if not m:
        problems.append(f"decision {n}: expected '[marker] text'")
        return None
    mk = MARKER_RE.match(m.group(1))
    if not mk:
        problems.append(f"decision {n}: unknown marker [{m.group(1)}]")
        return None
    if mk.group("proposed"):
        return Decision(n, m.group(2).strip(), "proposed")
    verdict = mk.group("verdict")
    if mk.group("applied_by") and verdict != "approved":
        problems.append(f"decision {n}: only an approved decision can be applied")
        return None
    state = "applied" if mk.group("applied_by") else verdict
    return Decision(n, m.group(2).strip(), state, by=mk.group("by"), date=mk.group("date"),
                    reason=(mk.group("reason") or "").strip() or None,
                    applied_by=mk.group("applied_by"), applied_date=mk.group("applied_date"),
                    note=(mk.group("note") or "").strip() or None)


def parse(text: str, stem: str | None = None) -> Record:
    lay = _scan(text)
    problems = list(lay.problems)
    front = {key: value for key, (_j, value) in lay.front.items()}
    for key in ("id", "date", "title", "author"):
        if not front.get(key):
            problems.append(f"front matter: {key!r} is required")
    rec_id = front.get("id") or stem or ""
    if rec_id and not RECORD_ID_RE.match(rec_id):
        problems.append(f"front matter: id {rec_id!r} must look like YYYY-MM-DD-a")
    if stem is not None and rec_id != stem:
        problems.append(f"front matter: id {rec_id!r} does not match the file name {stem!r}")
    date = front.get("date") or rec_id[:10]
    if date and not DATE_RE.match(date):
        problems.append(f"front matter: date {date!r} must be YYYY-MM-DD")
    author = front.get("author", "")
    if author and not PERSON_RE.match(author):
        problems.append(f"front matter: author {author!r} is not a person key")
    acknowledged = None
    if "acknowledged" in front:
        m = ACK_RE.match(front["acknowledged"])
        if m:
            acknowledged = {"by": m.group(1), "date": m.group(2)}
        else:
            problems.append("front matter: acknowledged must read '<person> <YYYY-MM-DD>'")
    rec = Record(id=rec_id, date=date, title=front.get("title") or rec_id, author=author,
                 acknowledged=acknowledged)

    summary = [_content(lay.lines[j]).rstrip() for j in lay.sections.get("Summary", [])]
    while summary and not summary[0].strip():
        summary.pop(0)
    while summary and not summary[-1].strip():
        summary.pop()
    rec.summary = "\n".join(summary)

    for i, (_j, text_) in enumerate(_bullets(lay, "Done", problems), 1):
        claim, refs = _split_evidence(text_)
        if not refs:
            problems.append(f"Done item {i}: no evidence (end it with Evidence: `ref`, ...)")
        if not claim:
            problems.append(f"Done item {i}: no text before Evidence:")
        rec.done.append({"text": claim, "evidence": refs})
    for n, (_j, text_) in enumerate(_bullets(lay, "Decisions", problems), 1):
        d = _decision(n, text_, problems)
        if d is not None:
            rec.decisions.append(d)
    for i, (_j, text_) in enumerate(_bullets(lay, "Owes", problems), 1):
        m = OWES_RE.match(text_)
        if m:
            rec.owes.append({"who": m.group(1), "what": m.group(2).strip()})
        else:
            problems.append(f"Owes item {i}: expected '<person>: <text>'")
    for i, (_j, text_) in enumerate(_bullets(lay, "Touched", problems), 1):
        try:
            rec.touched.append(str(parse_address(text_)))
        except BadRequest:
            problems.append(f"Touched item {i}: {text_!r} is not an address (module/item)")
    rec.next = [text_ for _j, text_ in _bullets(lay, "Next", problems)]
    for i, (_j, text_) in enumerate(_bullets(lay, "Commits", problems), 1):
        m = COMMIT_RE.match(text_)
        if m:
            rec.commits.append({"repo": m.group(1), "sha": m.group(2),
                                "subject": m.group(3).strip()})
        else:
            problems.append(f"Commits item {i}: expected '<repo> <sha> <subject>' "
                            "(sha: 7-40 hex characters)")
    rec.problems = problems
    return rec


def marker(d: Decision) -> str:
    if d.state == "proposed":
        return "proposed"
    verdict = "rejected" if d.state == "rejected" else "approved"
    out = f"{verdict} {d.by} {d.date}" + (f"{SEP}{d.reason}" if d.reason else "")
    if d.state == "applied":
        out += f"; applied {d.applied_by} {d.applied_date}" + (f"{SEP}{d.note}" if d.note else "")
    return out


def serialize(rec: Record) -> str:
    out = ["---", f"id: {rec.id}", f"date: {rec.date}", f"title: {rec.title}",
           f"author: {rec.author}"]
    if rec.acknowledged:
        out.append(f"acknowledged: {rec.acknowledged['by']} {rec.acknowledged['date']}")
    out.append("---")

    def section(name: str, body: list, empty: list) -> None:
        out.extend(["", f"## {name}", ""])
        out.extend(body or empty)

    section("Summary", rec.summary.split("\n") if rec.summary else [], [])
    section("Done", [f"- {d['text']} {EVIDENCE_WORD} "
                     + ", ".join(f"`{ref}`" for ref in d["evidence"]) for d in rec.done],
            ["- none"])
    section("Decisions", [f"- [{marker(d)}] {d.text}" for d in rec.decisions], ["- none"])
    section("Owes", [f"- {o['who']}: {o['what']}" for o in rec.owes], ["- none"])
    section("Touched", [f"- {a}" for a in rec.touched], ["- none"])
    section("Next", [f"- {t}" for t in rec.next], ["- none"])
    section("Commits", [f"- {c['repo']} {c['sha']} {c['subject']}" for c in rec.commits],
            ["- none"])
    return "\n".join(out) + "\n"


def summary_paragraphs(summary: str) -> list:
    paragraphs, current = [], []
    for line in summary.split("\n"):
        if line.strip():
            current.append(line.strip())
        elif current:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def person_problems(rec: Record, people) -> list:
    named = [("author", rec.author)]
    if rec.acknowledged:
        named.append(("acknowledged", rec.acknowledged["by"]))
    for d in rec.decisions:
        if d.by:
            named.append((f"decision {d.n}", d.by))
        if d.applied_by:
            named.append((f"decision {d.n}", d.applied_by))
    named.extend(("Owes", o["who"]) for o in rec.owes)
    return [f"{where}: {who!r} is not in [people]" for where, who in named
            if who and who not in people]


def clean_note(value, field: str):
    """A decision's reason or an applied note: optional, one line, no ']'."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise BadRequest(f"{field}: must be a string")
    check_utf8_encodable(value, field)
    value = value.strip()
    if "]" in value or "\n" in value or "\r" in value:
        raise BadRequest(f"{field}: may not contain ']' or a newline")
    return value or None


# --- targeted edits: one line changes, every other byte stays -----------------------------


def acknowledge(text: str, person: str, date: str) -> str:
    lay = _scan(text)
    if lay.front_close is None:
        raise BadRequest("the record has no front matter to acknowledge in")
    lines = list(lay.lines)
    line = f"acknowledged: {person} {date}"
    if "acknowledged" in lay.front:
        j = lay.front["acknowledged"][0]
        lines[j] = line + _terminator(lines[j])
    else:
        lines.insert(lay.front_close, line + newline_of(text))
    return "".join(lines)


def _decision_line(lay: _Layout, n: int) -> int:
    bullets = [j for j in lay.sections.get("Decisions", [])
               if _content(lay.lines[j]).startswith("- ")]
    if len(bullets) == 1 and _content(lay.lines[bullets[0]]).strip() == "- none":
        bullets = []
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(bullets):
        raise NotFound(f"no decision {n} (this record has {len(bullets)})")
    return bullets[n - 1]


def _replace_line(lay: _Layout, j: int, content: str) -> str:
    lines = list(lay.lines)
    lines[j] = content + _terminator(lines[j])
    return "".join(lines)


def decide(text: str, n: int, verdict: str, person: str, date: str, reason=None) -> str:
    if verdict not in ("approved", "rejected"):
        raise BadRequest("verdict: must be 'approved' or 'rejected'")
    lay = _scan(text)
    j = _decision_line(lay, n)
    content = _content(lay.lines[j])
    head = "- [proposed]"
    if not content.startswith(head + " ") and not content.startswith(head + "\t"):
        raise BadRequest(f"decision {n} is not proposed")
    new_marker = f"{verdict} {person} {date}" + (f"{SEP}{reason}" if reason else "")
    return _replace_line(lay, j, f"- [{new_marker}]" + content[len(head):])


def applied(text: str, n: int, person: str, date: str, note=None) -> str:
    lay = _scan(text)
    j = _decision_line(lay, n)
    content = _content(lay.lines[j])
    m = MARKER_START_RE.match(content)
    mk = MARKER_RE.match(m.group(1)) if m else None
    if mk is None or mk.group("verdict") != "approved":
        raise BadRequest(f"decision {n} is not approved")
    if mk.group("applied_by"):
        raise BadRequest(f"decision {n} is already applied")
    new_marker = (m.group(1) + f"; applied {person} {date}" + (f"{SEP}{note}" if note else ""))
    return _replace_line(lay, j, f"- [{new_marker}]" + content[m.end():])
