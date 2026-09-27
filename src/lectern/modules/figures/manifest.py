"""The built-in `figure-manifest` reader: one markdown file, one `### <id>: <title>` entry per
figure (P3 spec §2).

An entry runs until the next `#`, `##` or `###` heading. Its fields are top-level bullets
`- **Field:** value`; the path fields (Reference, Candidates, Final) take backticked `root:path`
tokens, inline or one per nested bullet. HTML comments are skipped. This reader checks syntax
only: whether a root exists or a path resolves is the module's check, because the module knows
the file roots.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ...errors import NotFound
from ...plugins import REQUIRED, read_options, reader
from ...threads.mdstore import split_lines

FIGURE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
STATUSES = ("to-make", "candidate", "final")
PATH_FIELDS = ("reference", "candidates", "final")
TEXT_FIELDS = {"made by": "made_by", "to make": "to_make", "notes": "notes"}
KNOWN_FIELDS = ("status", "key") + PATH_FIELDS + tuple(TEXT_FIELDS)
NONE_VALUES = {"", "—", "–", "-", "none"}

RE_ENTRY = re.compile(r"^###\s+(.*?)\s*$")
RE_OTHER_HEADING = re.compile(r"^#{1,2}\s")
RE_FIELD = re.compile(r"^-\s+\*\*([^*]+?):\*\*\s*(.*?)\s*$")
RE_NESTED = re.compile(r"^\s+[-*]\s+(.*?)\s*$")
RE_TOKEN = re.compile(r"`([^`]+)`")
RE_ROOTED = re.compile(r"^([A-Za-z0-9_-]+):(.*)$")
RE_LEADING_DASH = re.compile(r"^[—–-]\s*")


@dataclass(frozen=True)
class FigurePath:
    root: str | None      # None when the token has no `root:` prefix (a check problem)
    path: str
    note: str = ""

    @property
    def token(self) -> str:
        return self.path if self.root is None else f"{self.root}:{self.path}"


@dataclass
class FigureEntry:
    id: str
    title: str
    line: int
    status: str | None = None
    key: bool = False
    reference: list = field(default_factory=list)
    candidates: list = field(default_factory=list)
    final: list = field(default_factory=list)
    made_by: str | None = None
    to_make: str | None = None
    notes: str | None = None
    problems: list = field(default_factory=list)


def _note(text: str) -> str:
    """The text of a path value that is not a path: separators and a leading dash stripped."""
    text = RE_TOKEN.sub("", text).strip().strip(",;").strip()
    return RE_LEADING_DASH.sub("", text).strip()


def _paths(value: str) -> list:
    note = _note(value)
    out = []
    for token in RE_TOKEN.findall(value):
        token = token.strip()
        m = RE_ROOTED.match(token)
        if m:
            out.append(FigurePath(m.group(1), m.group(2).strip().lstrip("/"), note))
        else:
            out.append(FigurePath(None, token, note))
    return out


class _Parser:
    def __init__(self, label: str):
        self.label = label
        self.entries, self.problems = [], []
        self.current = None       # the FigureEntry being filled, or None between entries
        self.field = None         # canonical name of the current entry's last field
        self.seen = {}            # id -> line of its first entry
        self.has_status = set()   # ids whose entry has a Status line

    def feed(self, text: str) -> tuple:
        in_comment = False
        for n, raw in enumerate(split_lines(text), 1):
            line = raw.rstrip("\r\n")
            if in_comment:
                if "-->" in line:
                    in_comment = False
                continue
            if line.lstrip().startswith("<!--"):
                if "-->" not in line:
                    in_comment = True
                continue
            self.line(n, line)
        for entry in self.entries:
            _rules(entry, entry.id in self.has_status)
        return self.entries, self.problems

    def line(self, n: int, line: str) -> None:
        m = RE_ENTRY.match(line)
        if m:
            self.start(n, m.group(1))
            return
        if RE_OTHER_HEADING.match(line):
            self.current, self.field = None, None
            return
        if self.current is None or not line.strip():
            return
        m = RE_FIELD.match(line)
        if m:
            self.set_field(n, m.group(1).strip().lower(), m.group(2))
            return
        m = RE_NESTED.match(line)
        if m and self.field in PATH_FIELDS:
            found = _paths(m.group(1))
            if not found:
                self.current.problems.append(
                    f"line {n}: {self.field}: a nested bullet with no backticked path")
            getattr(self.current, self.field).extend(found)
            return
        if line[:1].isspace() and self.field:
            self.continue_field(line.strip())
            return
        self.current.problems.append(f"line {n}: not a `- **Field:** value` line; ignored")

    def start(self, n: int, heading: str) -> None:
        fid, sep, title = heading.partition(":")
        fid, title = fid.strip(), title.strip() if sep else ""
        self.field = None
        if not FIGURE_ID_RE.match(fid):
            self.problems.append(f"{self.label}:{n}: entry id {fid!r} must match "
                                 f"{FIGURE_ID_RE.pattern}; skipped")
            self.current = None
            return
        if fid in self.seen:
            self.problems.append(f"{self.label}:{n}: duplicate id {fid!r} (first at line "
                                 f"{self.seen[fid]}); skipped")
            self.current = None
            return
        self.seen[fid] = n
        self.current = FigureEntry(fid, title or fid, n)
        self.entries.append(self.current)

    def set_field(self, n: int, name: str, value: str) -> None:
        entry = self.current
        if name not in KNOWN_FIELDS:
            entry.problems.append(f"line {n}: unknown field {name!r}; ignored")
            self.field = None
            return
        self.field = name
        if name == "status":
            self.has_status.add(entry.id)
            status = value.strip().lower()
            if status in STATUSES:
                entry.status = status
            else:
                entry.problems.append(f"line {n}: status {value.strip()!r} must be one of "
                                      f"{', '.join(STATUSES)}")
        elif name == "key":
            flag = value.strip().lower()
            if flag in ("yes", "no"):
                entry.key = flag == "yes"
            else:
                entry.problems.append(f"line {n}: key {value.strip()!r} must be yes or no")
        elif name in PATH_FIELDS:
            if value.strip().lower() in NONE_VALUES:
                return
            found = _paths(value)
            if not found:
                entry.problems.append(f"line {n}: {name}: no backticked path")
            getattr(entry, name).extend(found)
        else:
            text = value.strip()
            setattr(entry, TEXT_FIELDS[name], None if text.lower() in NONE_VALUES else text)

    def continue_field(self, text: str) -> None:
        entry, name = self.current, self.field
        if name in TEXT_FIELDS:
            attr = TEXT_FIELDS[name]
            old = getattr(entry, attr)
            setattr(entry, attr, f"{old} {text}" if old else text)
        elif name in PATH_FIELDS:
            items = getattr(entry, name)
            found = _paths(text)
            if found:
                items.extend(found)
            elif items:
                last = items[-1]
                items[-1] = FigurePath(last.root, last.path, f"{last.note} {text}".strip())


def _rules(entry: FigureEntry, has_status: bool) -> None:
    """The consistency rules of spec §2.2 that need no file roots."""
    if not has_status:
        entry.problems.append("Status: missing (one of to-make, candidate, final)")
    if entry.status == "final" and not entry.final:
        entry.problems.append("Status is final but Final is empty")
    if entry.status == "candidate" and not entry.candidates:
        entry.problems.append("Status is candidate but Candidates is empty")
    if entry.status == "to-make" and not entry.to_make:
        entry.problems.append("Status is to-make but To make is empty")
    if len(entry.final) > 1:
        entry.problems.append(f"Final names {len(entry.final)} paths; it takes one")
    for fp in entry.reference + entry.candidates + entry.final:
        if fp.root is None:
            entry.problems.append(f"`{fp.path}` has no root: prefix")


def parse_manifest(text: str, label: str) -> tuple:
    """(entries in file order, file-level problems). Entry-level problems stay on the entry."""
    return _Parser(label).feed(text)


@reader("figure-manifest", shape="figure")
class FigureManifest:
    writable = False
    OPTIONS = {"manifest": (str, REQUIRED)}

    def __init__(self, ctx, options: dict, where: str):
        opts = read_options(options, self.OPTIONS, where)
        self.manifest = opts["manifest"]
        self.path = Path(ctx.root) / self.manifest
        self._cache = None  # (stat signature, (entries, problems)); F2: avoid re-parsing per call

    def _parse(self) -> tuple:
        if not self.path.is_file():
            return [], [f"{self.manifest}: file not found; no figures"]
        st = self.path.stat()
        sig = (st.st_mtime_ns, st.st_size)
        if self._cache is not None and self._cache[0] == sig:
            return self._cache[1]
        result = parse_manifest(self.path.read_text(encoding="utf-8-sig"), self.manifest)
        self._cache = (sig, result)
        return result

    def entries(self) -> list:
        return self._parse()[0]

    def get(self, figure_id: str) -> FigureEntry:
        for entry in self.entries():
            if entry.id == figure_id:
                return entry
        raise NotFound(f"no figure {figure_id!r} in {self.manifest}")

    def check(self) -> list:
        entries, problems = self._parse()
        return problems + [f"{self.manifest}:{e.line}: {e.id}: {p}"
                           for e in entries for p in e.problems]
