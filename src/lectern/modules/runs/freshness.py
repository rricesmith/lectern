"""Whether a run's result still stands: its basis (records.basis_of) against the trees now.

States, worst first: `missing` (an input the run read is gone), `stale` (tracked code, an input,
a config file or a probe changed), `unknown` (something could not be compared: git missing, a
commit not found, a root not configured), `current`, and `unchecked` (the record pins nothing
down, so it cannot go stale). Outputs are reported separately: an output overwritten since the
run does not make the result stale, but the file no longer is the run's.
"""
from __future__ import annotations

from pathlib import Path

from ...files import resolve_in_root
from . import fingerprint as fp
from . import records

ORDER = ("missing", "stale", "unknown", "current")
SHOWN_FILES = 5


def root_path(ctx, ref: str):
    """(root name, Path or None, error or None) of a `root:path` reference."""
    name, sep, rel = ref.partition(":")
    if not sep or name not in ctx.roots:
        return name, None, f"unknown root {name!r}"
    rel = rel.strip().rstrip("/")
    if not rel or rel == ".":
        base = Path(ctx.roots[name])
        return name, (base.resolve() if base.exists() else None), None
    return name, resolve_in_root(ctx.roots[name], rel), None


def current_hash(ctx, hashes, ref: str):
    """(full sha256 or None, file count or None, error or None)."""
    _name, path, error = root_path(ctx, ref)
    if error:
        return None, None, error
    if path is None:
        return None, None, "missing"
    try:
        digest, count = hashes.any(path)
    except OSError as exc:
        return None, None, f"unreadable ({exc.strerror or exc})"
    return digest, count, None


def code_state(ctx, root: str, paths):
    """(commit, diff digest) of a code root now, or raises fp.GitError."""
    base = Path(ctx.roots[root])
    commit = fp.head(base)
    return commit, fp.diff_digest(base, commit, paths)


def _code_reason(ctx, root, commit, digest, paths):
    if root not in ctx.roots:
        return {"kind": "code", "ref": f"{root}@{commit}", "state": "unknown",
                "detail": f"{root!r} is not a root of this project"}
    base = Path(ctx.roots[root])
    try:
        full = fp.resolve_commit(base, commit)
        now = fp.diff_digest(base, full, paths)
    except fp.GitError as exc:
        return {"kind": "code", "ref": f"{root}@{commit}", "state": "unknown",
                "detail": str(exc)}
    if (now == "" and digest == "") or (now and digest and fp.matches(digest, now)):
        return None
    try:
        files = fp.changed_files(base, full, paths)
        commits = fp.commits_since(base, full, paths)
    except fp.GitError:
        files, commits = [], 0
    parts = []
    if commits:
        parts.append(f"{commits} {'commit' if commits == 1 else 'commits'} since")
    if files:
        shown = ", ".join(files[:SHOWN_FILES])
        more = f" and {len(files) - SHOWN_FILES} more" if len(files) > SHOWN_FILES else ""
        parts.append(f"changed: {shown}{more}")
    elif digest and not now:
        parts.append("the run's uncommitted changes are gone")
    where = ", ".join(paths) if paths else "the root"
    return {"kind": "code", "ref": f"{root}@{commit[:12]}", "state": "stale",
            "detail": f"{where}: " + ("; ".join(parts) or "changed")}


def assess(module, run) -> dict:
    """{state, reasons: [{kind, ref, state, detail}], outputs: [{ref, state}], pending}."""
    ctx = module.ctx
    basis = records.basis_of(run)
    reasons = []
    for root, (commit, digest) in basis.code.items():
        reason = _code_reason(ctx, root, commit, digest, basis.tracked.get(root, []))
        if reason:
            reasons.append(reason)
    for ref, recorded in basis.files.items():
        digest, _count, error = current_hash(ctx, module.hashes, ref)
        if error == "missing":
            reasons.append({"kind": "file", "ref": ref, "state": "missing",
                            "detail": "no longer there"})
        elif error:
            reasons.append({"kind": "file", "ref": ref, "state": "unknown", "detail": error})
        elif not fp.matches(recorded, digest):
            reasons.append({"kind": "file", "ref": ref, "state": "stale",
                            "detail": "changed since the run"})
    for command, recorded in basis.probes.items():
        now = module.probe_cache.value(command)
        if now is not None and now != recorded:
            reasons.append({"kind": "probe", "ref": command, "state": "stale",
                            "detail": f"was {recorded}, now {now}"})
    outputs = []
    for ref, recorded in records.outputs_of(run):
        if ":" not in ref:
            continue
        digest, _count, error = current_hash(ctx, module.hashes, ref)
        if error == "missing":
            state = "missing"
        elif error:
            state = "unknown"
        elif not recorded:
            state = "unrecorded"
        else:
            state = "same" if fp.matches(recorded, digest) else "changed"
        outputs.append({"ref": ref, "state": state})
    if basis.empty():
        state = "unchecked"
    else:
        state = next((s for s in ORDER if any(r["state"] == s for r in reasons)), "current")
    pending = None
    found = records.checks(run)
    if found and found[-1]["verdict"] is None:
        last = found[-1]
        pending = {"n": last["n"], "by": last["by"], "date": last["date"],
                   "text": last["text"]}
    return {"state": state, "reasons": reasons, "outputs": outputs, "pending": pending}


def basis_now(module, run, reasons) -> str:
    """The basis text a check records: the current fingerprint of everything that moved."""
    ctx = module.ctx
    basis = records.basis_of(run)
    parts = []
    for reason in reasons:
        if reason["state"] != "stale":
            continue
        if reason["kind"] == "code":
            root = reason["ref"].split("@", 1)[0]
            try:
                commit, digest = code_state(ctx, root, basis.tracked.get(root, []))
            except fp.GitError:
                continue
            state = f"(dirty, diff sha256 {fp.short(digest)})" if digest else "(clean)"
            parts.append(f"`{root}@{commit[:12]}` {state}")
        elif reason["kind"] == "file":
            digest, _count, error = current_hash(ctx, module.hashes, reason["ref"])
            if digest:
                parts.append(f"`{reason['ref']}` sha256 {fp.short(digest)}")
        elif reason["kind"] == "probe":
            now = module.probe_cache.value(reason["ref"])
            if now is not None:
                parts.append(f"probe `{reason['ref']}`: {now}")
    return "; ".join(parts)
