"""Edits the reviewer makes to a block's source from the page, and the log the agent reviews.

With `editing = true` the reviewer replaces the source lines of one block (the whole span, when
several blocks share lines) with new text:

- The write is matched by content, never by the whole file's sha. Under the document's lock the
  lines the page read must still hold the text it read (`before`): at their lines, or else
  exactly once anywhere in the file. An agent's edit elsewhere in the same file never blocks the
  reviewer; a change to these lines always does (409).
- Only the span's bytes change. A BOM, every other line's newline and a missing final newline
  are kept; the new lines take the span's own newline.
- Lines are counted with "\\n" and "\\r\\n" as line ends, as both readers count them. A file that
  holds a carriage return ending no line is refused: the readers would disagree on its lines.

The edit is then logged, one JSON file per item ({"edits": [entry, ...]}), for the agent to
review. The document is the record that matters, so it is written first: a log that cannot be
written leaves the edit in place and says so. Last, the open threads on the edited block follow
it. The server knows which lines the new text sits on, so the block there now is the edited
block, found by its source lines rather than by its text.

The reviewer may revert an edit nobody has reviewed yet: its new text is found as `before` was,
and replaced by the old.
"""
from __future__ import annotations

import html as html_mod
import json
import re
from pathlib import Path

from ... import safewrite
from ...address import parse_address, valid_item_id
from ...errors import (BadRequest, ConfigError, Conflict, LecternError, NotFound,
                       check_utf8_encodable)
from ...files import relative_to_root, resolve_in_roots
from ...http.server import json_response
from ...threads.anchors import block_label, features, make_anchor, resolve, similarity
from ...threads.mdstore import newline_of, split_lines
from ...threads.store import _placeholders
from ..base import Route
from ..checkpoints import records

DEFAULT_LOG = "reviews/edits/{item}.json"
LOG_KEYS = ("log",)
STATES = ("unreviewed", "accepted", "flagged", "reverted")
LISTED = ("unreviewed", "flagged", "all")
EDIT_ID_RE = re.compile(r"reviewer/([^/]+)~e([1-9][0-9]*)")
LONE_CR_RE = re.compile(r"\r(?!\n)")
CHANGED = "this block's source changed since the page loaded; reload to edit the current text"
GONE = "the text changed since this edit; edit it back by hand"
# Each field of a log entry and the types it may hold.
FIELDS = {"n": int, "author": str, "date": str, "pid": str, "path": str, "line_start": int,
          "line_end": int, "before": str, "after": str, "before_text": str, "after_text": str,
          "before_math": list, "state": str, "note": (str, type(None)),
          "thread": (dict, type(None)), "noted": bool}
# The TeX of a block's math, as the page receives it (the text layer leaves math out).
MATH_RE = re.compile(r'<span class="math" data-display="[01]">(.*?)</span>', re.DOTALL)


def edit_id(item_id: str, n: int) -> str:
    return f"reviewer/{item_id}~e{n}"


def parse_edit_id(text) -> tuple:
    """(item id, n) of an edit id, `reviewer/<item>~e<n>`."""
    m = EDIT_ID_RE.fullmatch(text) if isinstance(text, str) else None
    if m is None or not valid_item_id(m.group(1)):
        raise BadRequest(f"invalid edit id {text!r}: expected reviewer/<item>~e<n>")
    return m.group(1), int(m.group(2))


def _log_pattern(options, where: str) -> str:
    """The `log` path pattern of a [modules.reviewer.edits] table, checked."""
    options = {} if options is None else options
    if not isinstance(options, dict):
        raise ConfigError(f"{where}: must be a table")
    for key in options:
        if key not in LOG_KEYS:
            raise ConfigError(f"{where}.{key}: unknown key; allowed: log")
    pattern = options.get("log", DEFAULT_LOG)
    here = f"{where}.log"
    if not isinstance(pattern, str) or not pattern.strip():
        raise ConfigError(f"{here}: must be a non-empty string")
    if Path(pattern).is_absolute() or pattern.startswith(("/", "\\")) \
            or ".." in Path(pattern).parts:
        raise ConfigError(f"{here}: must be a relative path inside the project")
    if not _placeholders(pattern, here):
        raise ConfigError(f"{here}: must contain {{item}} or {{stem}}")
    if any(c in pattern for c in "*?["):
        raise ConfigError(f"{here}: must not contain glob characters")
    return pattern


# -- lines, the span and the write ------------------------------------------------------------

def _content(line: str) -> str:
    """A line without its line end ("\\n" or "\\r\\n")."""
    if line.endswith("\r\n"):
        return line[:-2]
    return line[:-1] if line.endswith("\n") else line


def _ending(line: str) -> str:
    return line[len(_content(line)):]


def find_span(lines, start: int, end: int, before: str, conflict: str = CHANGED) -> tuple:
    """(first, last), 1-based, of the lines of `lines` (their texts, without line ends) that hold
    `before` ("\\n"-joined): lines `start`..`end` when they hold it, else its one occurrence as
    whole lines anywhere. Conflict when it occurs nowhere, or more than once and not at its
    lines."""
    want = before.split("\n")
    n = len(want)
    if 1 <= start <= end <= len(lines) and lines[start - 1:end] == want:
        return start, end
    hits = [i for i in range(len(lines) - n + 1)
            if lines[i] == want[0] and lines[i:i + n] == want]
    if len(hits) != 1:
        raise Conflict(conflict)
    return hits[0] + 1, hits[0] + n


def _replace(lines, first: int, last: int, after: str) -> tuple:
    """`lines` (with their line ends) with lines `first`..`last` replaced by `after`: (the new
    lines, (first, last) where `after` now sits, last = first - 1 for an empty `after`)."""
    old = lines[first - 1:last]
    if after == "":
        a, b = first - 1, last
        if b < len(lines) and not _content(lines[b]).strip():
            b += 1
        elif a > 0 and not _content(lines[a - 1]).strip():
            a -= 1
        out = lines[:a] + lines[b:]
        if b == len(lines) and not _ending(lines[-1]) and out:
            out[-1] = _content(out[-1])       # the file had no final newline, and still has none
        return out, (a + 1, a)
    newline = next((e for e in map(_ending, old) if e), None) or newline_of("".join(lines))
    new = after.split("\n")
    span = [line + newline for line in new[:-1]] + [new[-1] + _ending(old[-1])]
    return lines[:first - 1] + span + lines[last:], (first, first + len(new) - 1)


def _update(path: Path, transform) -> str:
    """safewrite.update with the sha read just before; a file changed between that read and
    the lock is read once more."""
    try:
        return safewrite.update(path, safewrite.read_file(path)[1], transform)
    except safewrite.StaleError:
        return safewrite.update(path, safewrite.read_file(path)[1], transform)


def write_span(path, start: int, end: int, before: str, after: str,
               conflict: str = CHANGED) -> tuple:
    """Replace the lines that hold `before` (find_span) with `after`, both "\\n"-joined, in one
    atomic write under the document's lock: ((first, last) found, (first, last) where `after`
    now sits). An empty `after` takes one blank line next to the span with it, so no double
    blank line is left behind. Conflict, with nothing written, when `before` is not found;
    BadRequest for a carriage return that ends no line, in the file or in `after`; BadEncoding
    for a file that is not UTF-8."""
    path = Path(path)
    if LONE_CR_RE.search(after):
        raise BadRequest("after: holds a carriage return that ends no line")
    result = {}

    def transform(current: str) -> str:
        if LONE_CR_RE.search(current):
            raise BadRequest(f"{path.name} holds a carriage return that ends no line, so its "
                             "lines are ambiguous; edit it in a text editor")
        bom = "\N{BYTE ORDER MARK}" if current.startswith("\N{BYTE ORDER MARK}") else ""
        lines = split_lines(current[len(bom):])
        first, last = find_span([_content(line) for line in lines], start, end, before,
                                conflict)
        out, placed = _replace(lines, first, last, after)
        result.update(found=(first, last), placed=placed)
        return bom + "".join(out)

    _update(path, transform)
    return result["found"], result["placed"]


# -- the log ----------------------------------------------------------------------------------

def _entry_problem(entry) -> str | None:
    if not isinstance(entry, dict):
        return "must be an object"
    for key, kinds in FIELDS.items():
        if key not in entry:
            return f"has no {key!r}"
        value = entry[key]
        if not isinstance(value, kinds) or (kinds is int and isinstance(value, bool)):
            return f"{key!r} has the wrong type"
    if entry["n"] < 1 or entry["line_start"] < 1:
        return "'n' and 'line_start' must be 1 or more"
    if entry["state"] not in STATES:
        return f"'state' must be one of {', '.join(STATES)}"
    if not all(isinstance(tex, str) for tex in entry["before_math"]):
        return "'before_math' must hold strings"
    thread = entry["thread"]
    if thread is not None and not (isinstance(thread.get("id"), str)
                                   and isinstance(thread.get("header"), str)):
        return "'thread' must be null or hold an 'id' and a 'header'"
    return None


def parse_log(text: str) -> tuple:
    """(entries, None), or ([], why) for a text that is not an edit log."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        return [], f"not valid JSON ({exc})"
    if not isinstance(data, dict) or not isinstance(data.get("edits"), list):
        return [], 'must be an object holding an "edits" list'
    seen = set()
    for k, entry in enumerate(data["edits"]):
        why = _entry_problem(entry)
        if why is None and entry["n"] in seen:
            why = f"number {entry['n']} is used twice"
        if why is not None:
            return [], f"edit {k + 1} {why}"
        seen.add(entry["n"])
    return data["edits"], None


def dump_log(entries) -> str:
    return json.dumps({"edits": entries}, indent=2, ensure_ascii=False) + "\n"


class EditLog:
    """One item's edit log, read and written whole. A file that is not a log reads as empty,
    and is never written over: a hand edit gone wrong is fixed by hand."""

    def __init__(self, path: Path, rel: str):
        self.path = Path(path)
        self.rel = rel

    def read(self) -> tuple:
        """(entries, problem): problem is None, or why the file is read as empty."""
        try:
            text, _sha = safewrite.read_file(self.path)
        except LecternError as exc:
            return [], str(exc)
        return parse_log(text) if text else ([], None)

    def update(self, fn) -> None:
        """Write fn(entries) in place of the entries."""
        def transform(current: str) -> str:
            entries, problem = parse_log(current) if current else ([], None)
            if problem is not None:
                raise LecternError(f"{self.rel} is not an edit log ({problem}); fix it by hand")
            return dump_log(fn(entries))
        _update(self.path, transform)


# -- blocks on lines --------------------------------------------------------------------------

def _lines_of(block):
    source = getattr(block, "source", None)
    if source and isinstance(source.get("line_start"), int) \
            and isinstance(source.get("line_end"), int):
        return source
    return None


def _on(blocks, path: str, span) -> list:
    """The blocks of `path` whose lines meet the (first, last) `span`."""
    first, last = span
    return [b for b in blocks if (s := _lines_of(b)) is not None and s["path"] == path
            and s["line_start"] <= last and s["line_end"] >= first]


def _closest(blocks, text: str):
    """The first of `blocks` whose text is most like `text`, or None."""
    best, score, ref = None, None, features(text)
    for b in blocks:
        s = similarity(ref, features(b.text))
        if score is None or s[0] * score[1] > score[0] * s[1]:
            best, score = b, s
    return best


def _span(blocks, block) -> tuple:
    """(first, last, others): the lines of `block` grown over every block of its file whose
    lines meet them, until none does (the span a shared block opens whole), and those other
    blocks in document order."""
    source = _lines_of(block)
    first, last, members = source["line_start"], source["line_end"], {id(block)}
    grown = True
    while grown:
        grown = False
        for b in _on(blocks, source["path"], (first, last)):
            if id(b) not in members:
                s = _lines_of(b)
                members.add(id(b))
                first, last, grown = min(first, s["line_start"]), max(last, s["line_end"]), True
    return first, last, [b for b in blocks if id(b) in members and b is not block]


def _effective(entry, thread) -> str:
    """An edit's state as the page and the agent see it: a flagged edit whose thread is resolved
    has been reviewed."""
    if entry["state"] == "flagged" and thread is not None and thread["state"] == "resolved":
        return "reviewed"
    return entry["state"]


# -- the edits of the reviewer module ---------------------------------------------------------

def _string(value, field: str, empty: bool = True) -> str:
    if not isinstance(value, str) or (not empty and not value):
        raise BadRequest(f"{field}: must be a{'' if empty else ' non-empty'} string")
    return check_utf8_encodable(value, field).replace("\r\n", "\n")


def _line(value, field: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise BadRequest(f"{field}: must be a line number (1 or more)")
    return value


class Edits:
    """The reviewer module's edits: where each item's log lives, and the writes."""

    def __init__(self, module, options, where: str):
        self.module = module
        self.ctx = module.ctx
        self.pattern = _log_pattern(options, where)

    # -- the logs
    def log_path(self, item_id: str):
        """The item's log file, or None when the pattern's {stem} finds no source file."""
        value = self.pattern
        if "{stem}" in value:
            source = self.module.item_source(item_id)
            if source is None:
                return None
            value = value.replace("{stem}", Path(source).stem)
        return self.ctx.root / value.replace("{item}", item_id)

    def log(self, item_id: str):
        path = self.log_path(item_id)
        return None if path is None else EditLog(path, relative_to_root(path, self.ctx.root))

    def entries(self, item_id: str) -> list:
        log = self.log(item_id)
        return log.read()[0] if log is not None else []

    def problems(self) -> list:
        """While editing is on: logs that are not edit logs, flagged edits whose thread is
        gone, and logs left behind by an item that no longer exists (a `{stem}` pattern cannot
        be reversed, so then they are not looked for)."""
        if not self.module.editing:
            return []
        out, owned = [], set()
        item_ids = self.module.item_ids()
        for item_id in item_ids:
            log = self.log(item_id)
            if log is None:
                continue
            owned.add(log.path.resolve())
            entries, problem = log.read()
            if problem is not None:
                out.append(f"{log.rel}: {problem}; its edits are not shown")
            if any(e["thread"] for e in entries):
                threads = self._flag_threads(item_id)
                out.extend(f"{log.rel}: edit {e['n']} is flagged, but its thread "
                           f"\"{e['thread']['header']}\" is gone"
                           for e in entries if e["thread"] and self._thread_of(e, threads) is None)
        if "{stem}" not in self.pattern:
            for path in sorted(self.ctx.root.glob(self.pattern.replace("{item}", "*"))):
                if path.is_file() and path.resolve() not in owned:
                    out.append(f"{relative_to_root(path, self.ctx.root)} is an edit log for no "
                               "reviewer item; its edits are not shown")
        return out

    # -- reads
    def source(self, item_id, pid) -> dict:
        """The source lines a block opens in the editor: {path, line_start, line_end, text,
        shared_with}, `text` with "\\n" line ends whatever the file uses. A block that shares
        lines opens the whole span, and `shared_with` names the other blocks in it."""
        self._check_on()
        if not valid_item_id(item_id):
            raise BadRequest(f"item: invalid item id {item_id!r}")
        if not isinstance(pid, str) or not pid:
            raise BadRequest("pid: required")
        blocks = self.module.source_blocks(item_id)
        block = next((b for b in blocks if b.pid == pid), None)
        if block is None:
            raise NotFound(f"reviewer/{item_id} has no block {pid!r}")
        if _lines_of(block) is None:
            raise BadRequest(f"block {pid} has no source lines, so it cannot be edited here")
        first, last, others = _span(blocks, block)
        path = block.source["path"]
        target = self._file(blocks, item_id, path)
        text, _sha = safewrite.read_file(target)
        if LONE_CR_RE.search(text):
            raise BadRequest(f"{path} holds a carriage return that ends no line, so its lines "
                             "are ambiguous; edit it in a text editor")
        lines = split_lines(text.removeprefix("\N{BYTE ORDER MARK}"))
        if last > len(lines):
            raise Conflict(CHANGED)
        return {"path": path, "line_start": first, "line_end": last,
                "text": "\n".join(_content(line) for line in lines[first - 1:last]),
                "shared_with": [b.pid for b in others]}

    def _flag_threads(self, item_id: str) -> list:
        return self.ctx.threads.list_threads([f"reviewer/{item_id}"],
                                             with_sources=False)["threads"]

    @staticmethod
    def _thread_of(entry, threads):
        """A flagged edit's thread, found by its header: the one with the id the edit recorded
        when two share the header, else the newest live one, else the newest archived. Archiving
        by hand renumbers thread ids, so the id alone cannot decide."""
        if entry["thread"] is None:
            return None
        same = [t for t in threads if t["header"] == entry["thread"]["header"]]
        exact = [t for t in same if t["thread_id"] == entry["thread"]["id"]]
        live = [t for t in same if not t["archived"]]
        return (exact or live or same or [None])[-1]

    def _now(self, entry, blocks) -> dict | None:
        """Where an edit's block is now: {pid, status, path, line_start, line_end} by the anchor
        {pid, quote: "", snapshot: after_text}, resolved as a thread's is; None when it is found
        nowhere, or the edit removed it."""
        if entry["after"] == "":
            return None
        anchor = {"pid": entry["pid"], "quote": "", "snapshot": entry["after_text"]}
        res = resolve(anchor, [(b.pid, b.text) for b in blocks])
        if res.pid is None:
            return None
        source = next((_lines_of(b) for b in blocks if b.pid == res.pid), None) or {}
        return {"pid": res.pid, "status": res.status, "path": source.get("path"),
                "line_start": source.get("line_start"), "line_end": source.get("line_end")}

    def listing(self, item_id: str, blocks=None) -> list:
        """Every edit of an item, in its log's order: the entry with its `edit_id`, its
        `effective` state (_effective), `now` (_now) and `thread_now` ({thread_id, state} of a
        flagged edit's thread as found now, or None). `blocks` are the item's reader blocks
        when the caller has them."""
        entries = self.entries(item_id)
        if not entries:
            return []
        blocks = self.module.source_blocks(item_id) if blocks is None else blocks
        threads = self._flag_threads(item_id) if any(e["thread"] for e in entries) else []
        out = []
        for entry in entries:
            thread = self._thread_of(entry, threads)
            out.append(dict(entry, edit_id=edit_id(item_id, entry["n"]),
                            effective=_effective(entry, thread), now=self._now(entry, blocks),
                            thread_now=None if thread is None else
                            {"thread_id": thread["thread_id"], "state": thread["state"]}))
        return out

    def edits(self, targets=None, state: str = "all") -> list:
        """The edits of the reviewer items `targets` names (addresses; default: every item),
        filtered by effective state: `unreviewed`, `flagged` or `all`."""
        self._check_on()
        if state not in LISTED:
            raise BadRequest(f"state: must be {', '.join(LISTED)}")
        item_ids = []
        for address in targets or [f"reviewer/{i}" for i in self.module.item_ids()]:
            addr = parse_address(address)
            if addr.module != "reviewer":
                raise BadRequest(f"target: {address} is not a reviewer item")
            if not self.module.has_item(addr.item):
                raise NotFound(f"no item {address}")
            item_ids.append(addr.item)
        out = []
        for item_id in item_ids:
            out.extend(e for e in self.listing(item_id)
                       if state == "all" or e["effective"] == state)
        return out

    # -- checks
    def _check_on(self) -> None:
        if not self.module.editing:
            raise BadRequest("editing is off for this project (set editing = true under "
                             "[modules.reviewer] to turn it on)")

    def _check_author(self, author, role: str, what: str) -> None:
        person = self.ctx.people.get(author) if isinstance(author, str) else None
        if person is None:
            raise BadRequest(f"author: {author!r} is not in [people]")
        if person.role != role:
            raise BadRequest(f"author: {what}")

    def _entry(self, item_id: str, n: int) -> tuple:
        """(log, entry) of edit n of an item; NotFound when there is none."""
        log = self.log(item_id)
        for entry in (log.read()[0] if log is not None else []):
            if entry["n"] == n:
                return log, entry
        raise NotFound(f"no edit {edit_id(item_id, n)}")

    def _file(self, blocks, item_id: str, path) -> Path:
        """The document `path` names: a source file of the item's blocks, inside a file root."""
        sources = {s["path"] for b in blocks if (s := _lines_of(b)) is not None}
        if not isinstance(path, str) or path not in sources:
            raise BadRequest(f"path: {path!r} is not a source file of reviewer/{item_id}")
        target = resolve_in_roots(self.ctx.root, self.ctx.roots.values(), path)
        if target is None:
            raise BadRequest(f"path: {path} is not inside any of the project's file roots")
        return target

    # -- the writes
    def _apply(self, item_id: str, blocks, target: Path, path: str, start: int, end: int,
               old: str, new: str, conflict: str, pid=None, hint: str = "") -> dict:
        """Write `new` in place of `old` at lines start..end (or where `old` moved), then move
        the open threads of the block that held `old` to the block that holds `new`: {placed,
        pid, before_text, before_math, after_text}. The block that held it is the one with pid
        `pid` among those on the lines found, else the one most like `hint`; the block that
        holds it is the one on the new lines most like the old block's text."""
        found, placed = write_span(target, start, end, old, new, conflict)
        held = _on(blocks, path, found)
        was = next((b for b in held if b.pid == pid), None) or _closest(held, hint)
        now = _closest(_on(self.module.source_blocks(item_id), path, placed),
                       was.text if was is not None else hint)
        if was is not None and now is not None:
            try:
                self.ctx.threads.follow(f"reviewer/{item_id}", [(b.pid, b.text) for b in blocks],
                                        was.pid, now.pid, now.text)
            except LecternError:
                pass        # the edit stands; the threads find the block as anchors resolve
        return {"placed": placed,
                "pid": now.pid if now is not None else was.pid if was is not None else pid,
                "before_text": was.text if was is not None else "",
                "before_math": [html_mod.unescape(tex) for tex in MATH_RE.findall(was.html)]
                if was is not None else [],
                "after_text": now.text if now is not None else ""}

    def save(self, *, item, pid, path, line_start, line_end, before, after, author) -> dict:
        """The reviewer's edit of a block's source (module docstring): {edit_id, path,
        line_start, line_end}, the lines `after` now sits on (line_end = line_start - 1 when it
        is empty)."""
        self._check_on()
        self._check_author(author, "reviewer", "only a reviewer edits a document from the page; "
                                               "an agent edits the files with its own tools")
        if not valid_item_id(item):
            raise BadRequest(f"item: invalid item id {item!r}")
        pid = _string(pid, "pid")
        before = _string(before, "before", empty=False)
        after = _string(after, "after")
        start, end = _line(line_start, "line_start"), _line(line_end, "line_end")
        if end < start:
            raise BadRequest("line_end: must not be before line_start")
        if after == before:
            raise BadRequest("after: the same as before; there is nothing to save")
        blocks = self.module.source_blocks(item)
        target = self._file(blocks, item, path)
        log = self.log(item)
        if log is None:
            raise BadRequest(f"reviewer/{item} has no source file to name its edit log after")
        change = self._apply(item, blocks, target, path, start, end, before, after, CHANGED,
                             pid=pid)
        placed, made = change["placed"], {}

        def add(entries):
            made["n"] = max((e["n"] for e in entries), default=0) + 1
            entries.append({
                "n": made["n"], "author": author, "date": records.today(), "pid": change["pid"],
                "path": path, "line_start": placed[0], "line_end": placed[1],
                "before": before, "after": after, "before_text": change["before_text"],
                "after_text": change["after_text"], "before_math": change["before_math"],
                "state": "unreviewed", "note": None,
                "thread": None, "noted": False})
            return entries
        try:
            log.update(add)
        except (LecternError, OSError) as exc:
            raise LecternError(f"the edit was saved in {path} but not logged ({exc}); mention "
                               "it in a thread so that it is reviewed") from None
        return {"edit_id": edit_id(item, made["n"]), "path": path, "line_start": placed[0],
                "line_end": placed[1]}

    def revert(self, edit, author) -> dict:
        """Put an unreviewed edit's old text back: {edit_id, path, line_start, line_end}."""
        self._check_on()
        self._check_author(author, "reviewer", "only a reviewer reverts an edit")
        item_id, n = parse_edit_id(edit)
        blocks = self.module.source_blocks(item_id)
        log, entry = self._entry(item_id, n)
        if entry["state"] != "unreviewed":
            raise BadRequest(f"{edit} is {entry['state']}: only an edit nobody has reviewed "
                             "yet is reverted")
        if entry["after"] == "":
            raise Conflict("a removed block cannot be put back from here; its old text is in "
                           "the edit's card")
        target = resolve_in_roots(self.ctx.root, self.ctx.roots.values(), entry["path"])
        if target is None:
            raise BadRequest(f"{entry['path']} is not a file inside the project's file roots")
        start = entry["line_start"]
        change = self._apply(item_id, blocks, target, entry["path"], start,
                             start + entry["after"].count("\n"), entry["after"],
                             entry["before"], GONE, hint=entry["after_text"])

        def mark(entries):
            for e in entries:
                if e["n"] == n:
                    e["state"] = "reverted"
            return entries
        log.update(mark)
        placed = change["placed"]
        return {"edit_id": edit, "path": entry["path"], "line_start": placed[0],
                "line_end": placed[1]}

    def _set(self, edit, fn) -> dict:
        """Apply fn(entry) to one edit's entry, in one write of its log; the entry after it."""
        item_id, n = parse_edit_id(edit)
        self.module.source_blocks(item_id)            # NotFound for an unknown item
        log, _entry = self._entry(item_id, n)
        done = {}

        def change(entries):
            for e in entries:
                if e["n"] == n:
                    fn(e)
                    done.update(e)
            if not done:
                raise NotFound(f"no edit {edit}")
            return entries
        log.update(change)
        return done

    def noted(self, edit, author) -> dict:
        """The reviewer has read the note the agent accepted an edit with."""
        self._check_on()
        self._check_author(author, "reviewer", "only a reviewer marks an agent's note as seen")

        def mark(entry):
            if entry["state"] != "accepted" or entry["note"] is None:
                raise BadRequest(f"{edit} was not accepted with a note")
            entry["noted"] = True
        self._set(edit, mark)
        return {"edit_id": edit, "noted": True}

    @staticmethod
    def _once(edit, entry) -> None:
        if entry["state"] != "unreviewed":
            raise BadRequest(f"{edit} is {entry['state']}: an edit is accepted or flagged once")

    def accept(self, edit, author, note=None) -> dict:
        """An agent accepts an edit, with a note when it fixed a slip in it."""
        self._check_on()
        self._check_author(author, "agent", "only an agent accepts an edit")
        if note is not None:
            note = _string(note, "note").strip() or None

        def mark(entry):
            self._once(edit, entry)
            entry["state"], entry["note"] = "accepted", note
        self._set(edit, mark)
        return {"edit_id": edit, "state": "accepted", "note": note}

    def flag(self, edit, author, text, quote=None) -> dict:
        """An agent flags an edit that needs the reviewer: a thread from the agent on the edited
        block as it is now (on `quote` in it, when given), headed `Edit <n> · <block>`, waits
        on the reviewer. The edit becomes `flagged` and records the thread's id and header."""
        self._check_on()
        self._check_author(author, "agent", "only an agent flags an edit")
        item_id, n = parse_edit_id(edit)
        blocks = self.module.source_blocks(item_id)
        _log, entry = self._entry(item_id, n)
        self._once(edit, entry)
        text = _string(text, "text")
        if not text.strip():
            raise BadRequest("text: required")
        if quote is not None:
            quote = _string(quote, "quote") or None
        now = self._now(entry, blocks)
        anchor, pid = None, entry["pid"]
        if now is not None:
            pid = now["pid"]
            current = next(b.text for b in blocks if b.pid == pid)
            anchor = {"pid": pid, "quote": "", "prefix": "", "suffix": ""}
            if quote:
                count = current.count(quote)
                if count != 1:
                    raise BadRequest(f"quote: found {count} times in {block_label(pid)}; quote "
                                     "a passage that occurs once")
                start = current.index(quote)
                anchor = make_anchor(pid, current, start, start + len(quote))
        elif quote:
            raise BadRequest("quote: the edited block is not in the document now")
        header = f"Edit {n} · {block_label(pid)}"
        address = f"reviewer/{item_id}"
        made = self.ctx.threads.create(address, text=text, author=author, anchor=anchor,
                                       header=header, sha=self.ctx.threads.target(address)["sha"])

        def mark(e):
            self._once(edit, e)
            e["state"], e["thread"] = "flagged", {"id": made["thread_id"], "header": header}
        self._set(edit, mark)
        return {"edit_id": edit, "state": "flagged", "thread_id": made["thread_id"],
                "file": made["file"]}

    def unreviewed(self, item_id: str) -> int:
        return sum(1 for e in self.entries(item_id) if e["state"] == "unreviewed")

    # -- HTTP
    def routes(self) -> list:
        base = "/api/reviewer"
        return [Route("GET", base + "/source", self._get_source),
                Route("GET", base + "/edits", self._get_edits),
                Route("POST", base + "/edits", self._post_save),
                Route("POST", base + "/edits/revert", self._post_revert),
                Route("POST", base + "/edits/noted", self._post_noted),
                Route("POST", base + "/edits/accept", self._post_accept),
                Route("POST", base + "/edits/flag", self._post_flag)]

    def _author(self, body: dict):
        author = body.get("author")
        return self.ctx.config.reviewer.key if author is None else author

    @staticmethod
    def _one(query: dict, key: str):
        values = query.get(key)
        return values[-1] if values else None

    def _get_source(self, req, _m):
        return json_response(self.source(self._one(req.query, "item"),
                                         self._one(req.query, "pid")))

    def _get_edits(self, req, _m):
        return json_response({"edits": self.edits(req.query.get("target") or None,
                                                  self._one(req.query, "state") or "all")})

    def _post_save(self, req, _m):
        body = req.body
        return json_response(self.save(
            item=body.get("item"), pid=body.get("pid"), path=body.get("path"),
            line_start=body.get("line_start"), line_end=body.get("line_end"),
            before=body.get("before"), after=body.get("after"), author=self._author(body)))

    def _post_revert(self, req, _m):
        return json_response(self.revert(req.body.get("edit_id"), self._author(req.body)))

    def _post_noted(self, req, _m):
        return json_response(self.noted(req.body.get("edit_id"), self._author(req.body)))

    def _post_accept(self, req, _m):
        body = req.body
        return json_response(self.accept(body.get("edit_id"), self._author(body),
                                         body.get("note")))

    def _post_flag(self, req, _m):
        body = req.body
        return json_response(self.flag(body.get("edit_id"), self._author(body),
                                       body.get("text"), body.get("quote")))
