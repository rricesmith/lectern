"""The run record format: one `run.md` per run, in a directory named after the run's id.

A record is a front-matter block between `---` lines, then `## ` sections:

    ---
    title: Cover sweep, thresholds 0.80-0.95      (required)
    started: 2026-01-12T14:03                     (required: YYYY-MM-DD, optionally THH:MM[:SS])
    finished: 2026-01-12T14:41
    exit: 0
    series: cover-sweep                           (groups the runs of one sweep or campaign)
    status: kept                                  (scratch, the default; kept; key; failed;
                                                   superseded)
    superseded_by: 2026-01-14-a                   (with status superseded: the run that
                                                   replaced it)
    author: AI                                    (a person key: who ran or recorded it)
    ---

Text sections (TEXT) hold paragraphs; list sections (LISTS) hold `- ` bullets in column 0, a line
starting with whitespace continuing the bullet above it; `- none` alone is an empty list. Any
section may be left out, and they may come in any order; the page shows them in SECTIONS order.
A bullet's backticked parts are its references (`root:path`, `repo@sha`, a URL, an address); a
Config or Metrics bullet of the form `name: value` is also a parameter or a metric, so the runs
of one series can be compared side by side.

parse() never raises: whatever does not follow the grammar is reported in Run.problems and
otherwise skipped, so one bad line never hides a run. Lines are split on "\\n" only.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path

from ...threads.mdstore import split_lines
from ..reviewer.documents import html_text
from ..reviewer.figures import caption_html

RECORD_FILE = "run.md"
STATUSES = ("scratch", "kept", "key", "failed", "superseded")
KEPT = ("kept", "key")
TEXT = ("Purpose", "Command", "Notes")
LISTS = ("Code", "Inputs", "Config", "Environment", "Outputs", "Metrics", "Assumptions",
         "Conclusions", "Checks")
SECTIONS = ("Purpose", "Command", "Code", "Inputs", "Config", "Environment", "Outputs",
            "Metrics", "Assumptions", "Conclusions", "Checks", "Notes")
FRONT_KEYS = ("id", "title", "started", "finished", "exit", "series", "status",
              "superseded_by", "author")

FRONT_LINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):[ \t]*(.*?)[ \t]*$")
HEADING_RE = re.compile(r"^## (.*)$")
TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?)?$")
PERSON_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
EXIT_RE = re.compile(r"^-?\d+$")
PAIR_RE = re.compile(r"^([^:`]*[^:`\s]):[ \t]+(\S.*)$")
CODE_RE = re.compile(r"`([^`\n]+)`")


@dataclass
class Run:
    id: str
    title: str = ""
    started: str = ""
    finished: str = ""
    exit: int | None = None
    series: str = ""
    status: str = "scratch"
    superseded_by: str = ""
    author: str = ""
    text: dict = field(default_factory=dict)       # TEXT section -> [paragraph]
    lists: dict = field(default_factory=dict)      # LISTS section -> [bullet text]
    source: Path | None = None
    sha: str = ""
    problems: list = field(default_factory=list)

    @property
    def date(self) -> str:
        return self.started[:10]

    def pairs(self, section: str) -> list:
        """[(name, value)] of a list section's `name: value` bullets."""
        out = []
        for text in self.lists.get(section, []):
            m = PAIR_RE.match(text)
            if m:
                out.append((m.group(1).strip(), m.group(2).strip()))
        return out


def _content(line: str) -> str:
    if line.endswith("\r\n"):
        return line[:-2]
    return line[:-1] if line.endswith("\n") else line


def _front(lines: list, run: Run) -> int:
    """Reads the front matter into `run`; returns the index of the first body line."""
    if not lines or _content(lines[0]).lstrip("\ufeff") != "---":
        run.problems.append("no front matter: a run record starts with a '---' line")
        return 0
    seen = {}
    for j in range(1, len(lines)):
        c = _content(lines[j])
        if c == "---":
            break
        if not c.strip():
            continue
        m = FRONT_LINE_RE.match(c)
        if not m:
            run.problems.append(f"line {j + 1}: not a 'key: value' front-matter line")
            continue
        key, value = m.group(1), m.group(2)
        if key not in FRONT_KEYS:
            run.problems.append(f"front matter: unknown key {key!r} (ignored)")
        elif key in seen:
            run.problems.append(f"front matter: duplicate key {key!r}")
        else:
            seen[key] = value
    else:
        run.problems.append("front matter: no closing '---' line")
        return len(lines)
    if seen.get("id") and seen["id"] != run.id:
        run.problems.append(f"front matter: id {seen['id']!r} does not match the directory "
                            f"name {run.id!r}")
    run.title = seen.get("title") or run.id
    if not seen.get("title"):
        run.problems.append("front matter: 'title' is required")
    for key in ("started", "finished"):
        value = seen.get(key, "")
        if value and not TIME_RE.match(value):
            run.problems.append(f"front matter: {key} {value!r} must be YYYY-MM-DD, "
                                "optionally followed by THH:MM")
            value = ""
        setattr(run, key, value)
    if "started" not in seen:
        run.problems.append("front matter: 'started' is required")
    if seen.get("exit"):
        if EXIT_RE.match(seen["exit"]):
            run.exit = int(seen["exit"])
        else:
            run.problems.append(f"front matter: exit {seen['exit']!r} must be a whole number")
    run.series = seen.get("series", "")
    if run.series and not NAME_RE.match(run.series):
        run.problems.append(f"front matter: series {run.series!r} may hold only letters, "
                            "digits, '.', '_' and '-'")
        run.series = ""
    status = seen.get("status") or "scratch"
    if status not in STATUSES:
        run.problems.append(f"front matter: status {status!r} must be one of "
                            f"{', '.join(STATUSES)}")
        status = "scratch"
    run.status = status
    run.superseded_by = seen.get("superseded_by", "")
    if run.superseded_by and status != "superseded":
        run.problems.append("front matter: superseded_by is set but the status is not "
                            "'superseded'")
    run.author = seen.get("author", "")
    if run.author and not PERSON_RE.match(run.author):
        run.problems.append(f"front matter: author {run.author!r} is not a person key")
    return j + 1


def _paragraphs(lines: list) -> list:
    out, current = [], []
    for line in lines:
        if line.strip():
            current.append(line.strip())
        elif current:
            out.append(" ".join(current))
            current = []
    if current:
        out.append(" ".join(current))
    return out


def _bullets(name: str, lines: list, first: int, problems: list) -> list:
    items = []
    for k, raw in enumerate(lines):
        if not raw.strip():
            continue
        if raw.startswith("- "):
            items.append(raw[2:].strip())
        elif raw[0] in " \t" and items:
            items[-1] = (items[-1] + " " + raw.strip()).strip()
        else:
            problems.append(f"line {first + k + 1}: {name} holds '- ' list items only")
    return [] if items == ["none"] else [t for t in items if t]


def parse(text: str, run_id: str) -> Run:
    run = Run(id=run_id)
    lines = split_lines(text)
    start = _front(lines, run)
    current, body, first = None, {}, {}
    for j in range(start, len(lines)):
        c = _content(lines[j])
        m = HEADING_RE.match(c)
        if m:
            name = m.group(1).strip()
            if name not in SECTIONS:
                run.problems.append(f"line {j + 1}: unknown section {name!r} (ignored)")
                current = "-"
            elif name in body:
                run.problems.append(f"line {j + 1}: duplicate section {name!r} (ignored)")
                current = "-"
            else:
                body[name], first[name], current = [], j + 1, name
            continue
        if current is None:
            if c.strip():
                run.problems.append(f"line {j + 1}: text before the first section")
            continue
        if current != "-":
            body[current].append(c)
    for name, section in body.items():
        if name in TEXT:
            run.text[name] = _paragraphs(section)
        else:
            run.lists[name] = _bullets(name, section, first[name], run.problems)
    return run


def refs(text: str) -> list:
    """The backticked parts of a bullet, in order."""
    return [r.strip() for r in CODE_RE.findall(text) if r.strip()]


def inline_html(text: str) -> str:
    """A line of a record as inline HTML: backticked parts as <code>, the rest escaped with
    math and citations protected, as a checkpoint line is."""
    out, pos = [], 0
    for m in CODE_RE.finditer(text):
        out.append(caption_html(text[pos:m.start()]))
        out.append("<code>" + html.escape(m.group(1)) + "</code>")
        pos = m.end()
    out.append(caption_html(text[pos:]))
    return "".join(out)


def build_blocks(run: Run) -> list:
    """Every paragraph and bullet of the record as a commentable block, in SECTIONS order:
    {pid, tag, html, text, section, index}; `text` is what the browser's text layer reads."""
    out = []
    for name in SECTIONS:
        entries = run.text.get(name) if name in TEXT else run.lists.get(name)
        for i, entry in enumerate(entries or []):
            block_html = inline_html(entry)
            out.append({"pid": f"{run.id}-p{len(out) + 1}",
                        "tag": "p" if name in TEXT else "span", "html": block_html,
                        "text": html_text(block_html), "section": name, "index": i})
    return out


# -- fingerprints, code state, probes and checks inside a record ---------------------------
#
# A bullet's backticked references each own the text after them, up to the next reference or a
# ';'. In that text `sha256 <hex>` is the reference's fingerprint; after a `repo@commit` (a Code
# bullet) "clean" or "dirty, diff sha256 <hex>" is the state of the work tree; a reference
# preceded by the word "probe" is a probe command, and the text after its ':' is its value:
#
#   - `analysis@3f2a9c1e8b04` (clean)
#   - tracked: `analysis:scripts/sweep.py`, `analysis:src/classify/`
#   - `data:stations.csv` sha256 51c0a7d29be1f00e
#   - probe `python --version`: Python 3.12.4
#
# A check (the Checks section) is a bullet `[<who> <date>] <text>`, optionally ending in the
# reviewer's verdict `[approved <who> <date>]` or `[rejected <who> <date>: <reason>]`. Its text
# may carry a basis in the same notation; an approved check's basis replaces the record's own
# fingerprints for those references.

FP_RE = re.compile(r"\bsha256[ :]([0-9a-fA-F]{8,64})\b")
COMMIT_REF_RE = re.compile(r"^([A-Za-z0-9._-]+)@([0-9a-fA-F]{7,40})$")
CHECK_RE = re.compile(r"^\[([A-Za-z][A-Za-z0-9_-]*) (\d{4}-\d{2}-\d{2})\]\s*(.*)$")
VERDICT_RE = re.compile(r"\s*\[(approved|rejected) ([A-Za-z][A-Za-z0-9_-]*) "
                        r"(\d{4}-\d{2}-\d{2})(?::\s*([^\]]*))?\]\s*$")
FINGERPRINTED = ("Inputs", "Config", "Environment", "Outputs")


def segments(text: str) -> list:
    """[(ref, before, after)] for each backticked reference of a line: `before` is the text
    since the previous reference, `after` the text up to the next one, cut at the first ';'."""
    found = list(CODE_RE.finditer(text))
    out = []
    for i, m in enumerate(found):
        start = found[i - 1].end() if i else 0
        end = found[i + 1].start() if i + 1 < len(found) else len(text)
        after = text[m.end():end].split(";", 1)[0]
        out.append((m.group(1).strip(), text[start:m.start()], after))
    return out


def fingerprint_of(after: str) -> str:
    m = FP_RE.search(after)
    return m.group(1).lower() if m else ""


@dataclass
class Basis:
    """What a run's result rests on: {root: (commit, diff digest or "")} for code, the tracked
    paths of each code root, {ref: fingerprint} for files, {command: value} for probes."""
    code: dict = field(default_factory=dict)
    tracked: dict = field(default_factory=dict)
    files: dict = field(default_factory=dict)
    probes: dict = field(default_factory=dict)

    def empty(self) -> bool:
        return not (self.code or self.files or self.probes)


def read_line(text: str, basis: Basis, sections=None) -> None:
    """Adds what one line pins down to `basis`."""
    for ref, before, after in segments(text):
        if before.rstrip().lower().endswith("probe"):
            value = after.lstrip().lstrip(":").strip().rstrip(".,")
            if value:
                basis.probes[ref] = value
            continue
        m = COMMIT_REF_RE.match(ref)
        if m:
            state = after.lower()
            digest = fingerprint_of(after) if "dirty" in state else ""
            basis.code[m.group(1)] = (m.group(2).lower(), digest)
            continue
        fp = fingerprint_of(after)
        if fp:
            basis.files[ref] = fp


def basis_of(run: Run, include_checks: bool = True) -> Basis:
    """The record's own basis, with every approved check's basis laid over it in order."""
    basis = Basis()
    for text in run.lists.get("Code", []):
        if text.lower().startswith("tracked:"):
            continue
        read_line(text, basis)
    for section in ("Inputs", "Config", "Environment"):
        for text in run.lists.get(section, []):
            read_line(text, basis)
    for text in run.lists.get("Code", []):
        if not text.lower().startswith("tracked:"):
            continue
        for ref in refs(text):
            root, sep, rel = ref.partition(":")
            if sep and root in basis.code:
                basis.tracked.setdefault(root, []).append(rel.strip() or ".")
            elif not sep and basis.code:
                basis.tracked.setdefault(next(iter(basis.code)), []).append(ref)
    if include_checks:
        for check in checks(run):
            if check["verdict"] == "approved":
                read_line(check["text"], basis)
    return basis


def outputs_of(run: Run) -> list:
    """[(ref, fingerprint or "")] of the Outputs bullets."""
    out = []
    for text in run.lists.get("Outputs", []):
        for ref, before, after in segments(text):
            if not COMMIT_REF_RE.match(ref) and not URL_LIKE.match(ref):
                out.append((ref, fingerprint_of(after)))
    return out


URL_LIKE = re.compile(r"^[a-z][a-z0-9+.-]*://", re.I)


def checks(run: Run) -> list:
    """The Checks bullets that follow the check grammar, numbered from 1:
    [{n, by, date, text, verdict, decided_by, decided_date, reason, index}]; `index` is the
    bullet's position in the section."""
    out = []
    for index, text in enumerate(run.lists.get("Checks", [])):
        m = CHECK_RE.match(text)
        if not m:
            continue
        body = m.group(3)
        verdict = VERDICT_RE.search(body)
        entry = {"n": len(out) + 1, "by": m.group(1), "date": m.group(2), "index": index,
                 "verdict": None, "decided_by": None, "decided_date": None, "reason": None}
        if verdict:
            body = body[:verdict.start()]
            entry.update(verdict=verdict.group(1), decided_by=verdict.group(2),
                         decided_date=verdict.group(3),
                         reason=(verdict.group(4) or "").strip() or None)
        entry["text"] = body.strip()
        out.append(entry)
    return out


# -- edits lectern makes to a record: each changes the lines it names and nothing else ------
def _newline(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _section_span(lines: list, name: str):
    """(heading index, end index) of a `## name` section, or None."""
    start = None
    for i, line in enumerate(lines):
        c = _content(line)
        if start is None:
            if c.strip() == f"## {name}":
                start = i
        elif HEADING_RE.match(c):
            return start, i
    return (start, len(lines)) if start is not None else None


def append_bullet(text: str, section: str, bullet: str) -> str:
    """`- bullet` as the last item of `section`, which is added at the end when missing."""
    nl = _newline(text)
    lines = split_lines(text)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += nl
    span = _section_span(lines, section)
    if span is None:
        if lines and _content(lines[-1]).strip():
            lines.append(nl)
        lines.extend([f"## {section}{nl}", nl, f"- {bullet}{nl}"])
        return "".join(lines)
    start, end = span
    last = start
    for i in range(start + 1, end):
        if _content(lines[i]).strip():
            last = i
    if last == start:
        lines[start + 1:start + 1] = [nl, f"- {bullet}{nl}"]
    else:
        lines.insert(last + 1, f"- {bullet}{nl}")
    return "".join(lines)


def append_to_check(text: str, n: int, suffix: str) -> str:
    """`suffix` added to the last line of check `n` (as checks() numbers them)."""
    run = parse(text, "x")
    found = [c for c in checks(run) if c["n"] == n]
    if not found:
        raise ValueError(f"no check {n}")
    index = found[0]["index"]
    lines = split_lines(text)
    start, end = _section_span(lines, "Checks")
    bullet, last = -1, None
    for i in range(start + 1, end):
        raw = _content(lines[i])
        if raw.startswith("- "):
            bullet += 1
            if bullet > index:
                break
            if bullet == index:
                last = i
        elif raw.strip() and raw[0] in " \t" and bullet == index:
            last = i
    if last is None:
        raise ValueError(f"no check {n}")
    line = lines[last]
    ending = line[len(_content(line)):]
    lines[last] = _content(line).rstrip() + " " + suffix + ending
    return "".join(lines)


def set_front(text: str, key: str, value) -> str:
    """The front-matter line `key: value` set (added before the closing '---' when missing),
    or removed when `value` is None."""
    nl = _newline(text)
    lines = split_lines(text)
    if not lines or _content(lines[0]).lstrip("\ufeff") != "---":
        raise ValueError("no front matter")
    for j in range(1, len(lines)):
        c = _content(lines[j])
        if c == "---":
            if value is not None:
                lines.insert(j, f"{key}: {value}{nl}")
            return "".join(lines)
        m = FRONT_LINE_RE.match(c)
        if m and m.group(1) == key:
            if value is None:
                del lines[j]
            else:
                lines[j] = f"{key}: {value}" + lines[j][len(c):]
            return "".join(lines)
    raise ValueError("front matter: no closing '---' line")
