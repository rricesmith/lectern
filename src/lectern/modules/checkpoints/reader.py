"""The built-in `markdown-checkpoints` reader: one record file per checkpoint, in one directory.

Only files whose stem matches RECORD_ID_RE are records, so thread files may share the
directory. It is the only writable checkpoint reader: `create` writes a new record in the
canonical layout, and acknowledge/decide/applied are targeted one-line edits. Every write goes
through safewrite.update, so a stale sha is a 409 and nothing is written.

`create` validates the whole draft first and refuses with every problem at once, so an agent
can fix them all in one pass. Evidence paths must exist when a record is written (a claim cites
a file that exists); `check` validates only the grammar, because a file an old record cites may
legitimately move later.
"""
from __future__ import annotations

import re
from pathlib import Path, PureWindowsPath

from ... import safewrite
from ...address import parse_address
from ...errors import BadRequest, ConfigError, LecternError, NotFound, check_utf8_encodable
from ...files import file_url, relative_to_root, resolve_in_root
from ...plugins import read_options, reader
from . import records
from .records import Decision, Record

LETTERS = "abcdefghijklmnopqrstuvwxyz"
URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)
COMMIT_REF_RE = re.compile(r"^[A-Za-z0-9._-]+@[0-9a-fA-F]{7,40}$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]+$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
DRAFT_KEYS = ("title", "summary", "done", "decisions", "owes", "touched", "next", "commits")
TITLE_MAX = 120


def _module_item(ctx, text):
    try:
        addr = parse_address(text)
    except BadRequest:
        return None
    module = ctx.modules.get(addr.module)
    return (module, addr.item) if module is not None else None


def address_exists(ctx, text) -> bool:
    found = _module_item(ctx, text)
    return found is not None and found[0].has_item(found[1])


def path_in_root(ctx, ref: str):
    """(root name, path relative to that root, resolved Path) for the first configured root
    that contains `ref` (relative to the project root) and where it exists; else None."""
    pure = PureWindowsPath(ref)
    if not ref or "\x00" in ref or pure.drive or pure.root or ref.startswith(("/", "\\")):
        return None
    try:
        target = (Path(ctx.root) / ref).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    for name, root in ctx.roots.items():
        try:
            rel = target.relative_to(Path(root).resolve()).as_posix()
        except (OSError, RuntimeError, ValueError):
            continue
        found = resolve_in_root(root, rel)
        if found is not None:
            return name, rel, found
    return None


def classify_ref(ctx, ref: str) -> dict:
    if URL_RE.match(ref):
        return {"ref": ref, "kind": "url", "href": ref}
    if COMMIT_REF_RE.match(ref):
        return {"ref": ref, "kind": "commit", "href": None}
    if address_exists(ctx, ref):
        return {"ref": ref, "kind": "address", "href": "#/" + ref}
    found = path_in_root(ctx, ref)
    href = file_url(found[0], found[1]) if found is not None and found[2].is_file() else None
    return {"ref": ref, "kind": "path", "href": href}


def ref_problem(ctx, ref: str):
    if URL_RE.match(ref) or COMMIT_REF_RE.match(ref) or address_exists(ctx, ref):
        return None
    if path_in_root(ctx, ref) is not None:
        return None
    if _module_item(ctx, ref) is not None:
        return f"no item {ref!r} (and no file of that name)"
    return (f"{ref!r} is not a URL, a commit (repo@sha), an address (module/item) or a file "
            "that exists inside a configured root")


def _summary(value, problems: list) -> str:
    if not isinstance(value, str) or not value.strip():
        problems.append("summary: required, a string of 1-3 lines")
        return ""
    try:
        check_utf8_encodable(value, "summary")
    except BadRequest as exc:
        problems.append(str(exc))
        return ""
    lines = [line.rstrip() for line in
             value.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    count = sum(1 for line in lines if line.strip())
    if count > 3:
        problems.append(f"summary: at most 3 non-empty lines (found {count})")
    for line in lines:
        if line.startswith("## ") or line.strip() == "---":
            problems.append(f"summary: the line {line!r} would read as a section heading or "
                            "a front-matter fence")
    return "\n".join(lines)


def validate_draft(ctx, draft, author) -> Record:
    """The record a draft describes (its id still empty), or BadRequest listing every problem."""
    if not isinstance(draft, dict):
        raise BadRequest("draft: must be a JSON object")
    problems = []
    for key in draft:
        if key not in DRAFT_KEYS:
            problems.append(f"{key}: unknown key; allowed: {', '.join(DRAFT_KEYS)}")
    if not isinstance(author, str) or author not in ctx.people:
        problems.append(f"author: {author!r} is not in [people]")

    def line(value, where):
        if value is None or (isinstance(value, str) and not value.strip()):
            problems.append(f"{where}: required")
            return None
        if not isinstance(value, str):
            problems.append(f"{where}: must be a string")
            return None
        try:
            check_utf8_encodable(value, where)
        except BadRequest as exc:
            problems.append(str(exc))
            return None
        if "\n" in value or "\r" in value:
            problems.append(f"{where}: must be one line (no newline)")
            return None
        return value.strip()

    def entries(key):
        value = draft.get(key, [])
        if not isinstance(value, list):
            problems.append(f"{key}: must be a list")
            return []
        return list(enumerate(value))

    def obj(value, where, fields):
        if not isinstance(value, dict):
            problems.append(f"{where}: must be an object with {', '.join(fields)}")
            return None
        for key in value:
            if key not in fields:
                problems.append(f"{where}.{key}: unknown key; allowed: {', '.join(fields)}")
        return value

    date = records.today()
    title = line(draft.get("title"), "title")
    if title is not None and len(title) > TITLE_MAX:
        problems.append(f"title: at most {TITLE_MAX} characters (found {len(title)})")
    summary = _summary(draft.get("summary"), problems)

    done = []
    for i, entry in entries("done"):
        where = f"done[{i}]"
        entry = obj(entry, where, ("text", "evidence"))
        if entry is None:
            continue
        text = line(entry.get("text"), f"{where}.text")
        refs = entry.get("evidence")
        if not isinstance(refs, list) or not refs:
            problems.append(f"{where}.evidence: required, a list of at least one ref")
            refs = []
        good = []
        for k, value in enumerate(refs):
            ref = line(value, f"{where}.evidence[{k}]")
            if ref is None:
                continue
            if "`" in ref:
                problems.append(f"{where}.evidence[{k}]: may not contain a backtick")
                continue
            why = ref_problem(ctx, ref)
            if why:
                problems.append(f"{where}.evidence[{k}]: {why}")
                continue
            good.append(ref)
        if text is not None:
            done.append({"text": text, "evidence": good})

    decisions = []
    for i, entry in entries("decisions"):
        where = f"decisions[{i}]"
        entry = obj(entry, where, ("text", "state", "by", "reason"))
        if entry is None:
            continue
        text = line(entry.get("text"), f"{where}.text")
        state = entry.get("state", "proposed")
        if state not in ("proposed", "approved", "rejected"):
            problems.append(f"{where}.state: must be proposed, approved or rejected")
            continue
        n = len(decisions) + 1
        if state == "proposed":
            if entry.get("by") is not None or entry.get("reason") is not None:
                problems.append(f"{where}: a proposed decision takes no 'by' or 'reason'")
            if text is not None:
                decisions.append(Decision(n, text, "proposed"))
            continue
        by = entry.get("by")
        person = ctx.people.get(by) if isinstance(by, str) else None
        if person is None or person.role != "reviewer":
            problems.append(f"{where}.by: a decision given as {state} must name the reviewer "
                            f"who {state} it in this session")
        try:
            reason = records.clean_note(entry.get("reason"), f"{where}.reason")
        except BadRequest as exc:
            problems.append(str(exc))
            reason = None
        if text is not None:
            decisions.append(Decision(n, text, state, by=by, date=date, reason=reason))

    owes = []
    for i, entry in entries("owes"):
        where = f"owes[{i}]"
        entry = obj(entry, where, ("who", "what"))
        if entry is None:
            continue
        who = entry.get("who")
        if not isinstance(who, str) or who not in ctx.people:
            problems.append(f"{where}.who: {who!r} is not in [people]")
            who = None
        what = line(entry.get("what"), f"{where}.what")
        if who and what:
            owes.append({"who": who, "what": what})

    touched = []
    for i, value in entries("touched"):
        address = line(value, f"touched[{i}]")
        if address is None:
            continue
        if not address_exists(ctx, address):
            problems.append(f"touched[{i}]: no item {address!r}")
            continue
        touched.append(address)

    next_items = []
    for i, value in entries("next"):
        text = line(value, f"next[{i}]")
        if text is not None:
            next_items.append(text)
    if next_items == ["none"]:
        problems.append("next[0]: a lone 'none' is how an empty list is written; leave the "
                        "list empty instead")

    commits = []
    for i, entry in entries("commits"):
        where = f"commits[{i}]"
        entry = obj(entry, where, ("repo", "sha", "subject"))
        if entry is None:
            continue
        repo = line(entry.get("repo"), f"{where}.repo")
        sha = line(entry.get("sha"), f"{where}.sha")
        subject = line(entry.get("subject"), f"{where}.subject")
        if repo is not None and not REPO_RE.match(repo):
            problems.append(f"{where}.repo: must match [A-Za-z0-9._-]+")
            repo = None
        if sha is not None and not SHA_RE.match(sha):
            problems.append(f"{where}.sha: must be 7-40 hex characters")
            sha = None
        if repo and sha and subject:
            commits.append({"repo": repo, "sha": sha, "subject": subject})

    if problems:
        raise BadRequest(f"the draft has {len(problems)} problem(s):\n"
                         + "\n".join(f"- {p}" for p in problems))
    return Record(id="", date=date, title=title, author=author, summary=summary, done=done,
                  decisions=decisions, owes=owes, touched=touched, next=next_items,
                  commits=commits)


@reader("markdown-checkpoints", shape="checkpoint")
class MarkdownCheckpoints:
    writable = True
    OPTIONS = {"dir": (str, "checkpoints")}

    def __init__(self, ctx, options: dict, where: str):
        opts = read_options(options, self.OPTIONS, where)
        rel = opts["dir"].strip()
        if (not rel or Path(rel).is_absolute() or rel.startswith(("/", "\\"))
                or PureWindowsPath(rel).drive or ".." in Path(rel).parts):
            raise ConfigError(f"{where}.dir: must be a relative path inside the project")
        self.ctx = ctx
        self.where = where
        self.dir_rel = Path(rel).as_posix()
        self.dir = Path(ctx.root) / rel

    # -- reading ---------------------------------------------------------------------------
    def _files(self) -> list:
        if not self.dir.is_dir():
            return []
        return [p for p in sorted(self.dir.glob("*.md"))
                if p.is_file() and records.RECORD_ID_RE.match(p.stem)]

    def _load(self, path: Path) -> Record:
        text, sha = safewrite.read_file(path)
        rec = records.parse(text, stem=path.stem)
        rec.source, rec.sha = path, sha
        return rec

    def entries(self) -> list:
        out = []
        for path in self._files():
            try:
                out.append(self._load(path))
            except LecternError:
                continue  # an unreadable file is reported by check()
        return out

    def _path(self, item_id) -> Path:
        if not isinstance(item_id, str) or not records.RECORD_ID_RE.match(item_id):
            raise NotFound(f"no checkpoint {item_id!r}")
        path = self.dir / f"{item_id}.md"
        if not path.is_file():
            raise NotFound(f"no checkpoint {item_id!r}")
        return path

    def get(self, item_id) -> Record:
        return self._load(self._path(item_id))

    def check(self) -> list:
        problems = []
        for path in self._files():
            label = relative_to_root(path, self.ctx.root)
            try:
                rec = self._load(path)
            except LecternError as exc:
                problems.append(f"{label}: {exc}")
                continue
            problems.extend(f"{label}: {p}" for p in
                            rec.problems + records.person_problems(rec, self.ctx.people))
        return problems

    # -- writing ---------------------------------------------------------------------------
    def create(self, draft, author) -> Record:
        rec = validate_draft(self.ctx, draft, author)
        for letter in LETTERS:
            rec.id = f"{rec.date}-{letter}"
            path = self.dir / f"{rec.id}.md"
            if path.exists():
                continue
            text = records.serialize(rec)
            try:
                safewrite.update(path, "", lambda _current, text=text: text)
            except safewrite.StaleError:
                continue  # the file appeared after the check above: take the next letter
            return self.get(rec.id)
        raise BadRequest(f"no free checkpoint id on {rec.date}: {rec.date}-a to "
                         f"{rec.date}-z all exist")

    def _role(self, person, role: str, action: str) -> None:
        found = self.ctx.people.get(person) if isinstance(person, str) else None
        if found is None:
            raise BadRequest(f"author: {person!r} is not in [people]")
        if found.role != role:
            raise BadRequest(f"author: only a person with role {role} may {action}; "
                             f"{person} has role {found.role}")

    @staticmethod
    def _sha(sha) -> str:
        if not isinstance(sha, str):
            raise BadRequest("sha: required (the record's sha as you last read it)")
        return sha

    def acknowledge(self, item_id, person, sha) -> str:
        self._role(person, "reviewer", "acknowledge a checkpoint")
        rec = self.get(item_id)
        if rec.acknowledged:
            return rec.sha  # acknowledging again is a no-op
        return safewrite.update(
            rec.source, self._sha(sha),
            lambda current: records.acknowledge(current, person, records.today()))

    def decide(self, item_id, n, verdict, person, reason, sha) -> str:
        self._role(person, "reviewer", "decide")
        if verdict not in ("approved", "rejected"):
            raise BadRequest("verdict: must be 'approved' or 'rejected'")
        reason = records.clean_note(reason, "reason")
        path = self._path(item_id)
        return safewrite.update(
            path, self._sha(sha),
            lambda current: records.decide(current, n, verdict, person, records.today(),
                                           reason))

    def applied(self, item_id, n, person, note, sha) -> str:
        self._role(person, "agent", "mark a decision applied")
        note = records.clean_note(note, "note")
        path = self._path(item_id)
        return safewrite.update(
            path, self._sha(sha),
            lambda current: records.applied(current, n, person, records.today(), note))
