"""File roots: contained resolution and /files/ URLs.

Containment is checked per root after resolving symlinks and junctions on both sides. A root
may itself be a junction to a directory outside the project; checking against the project root
alone would refuse every file under it."""
from __future__ import annotations

import urllib.parse
from pathlib import Path, PureWindowsPath


def resolve_in_root(root: Path, rel: str):
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        return None
    # Reject absolute, UNC and drive-qualified paths before any filesystem/network call --
    # `(Path(root) / rel).resolve()` on a UNC-shaped `rel` (e.g. "\\host\share\x") makes
    # Windows open an SMB connection to `host` even though containment would reject the
    # result afterwards, and a drive letter or a leading slash can switch off `root` entirely.
    pure = PureWindowsPath(rel)
    if pure.drive or pure.root or rel.startswith("/") or rel.startswith("\\"):
        return None
    try:
        base = Path(root).resolve()
        target = (Path(root) / rel).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if target != base and not target.is_relative_to(base):
        return None
    if not target.exists():
        return None
    return target


def resolve_in_roots(project: Path, roots, rel: str):
    """The existing file `rel` (relative to the `project` directory) names, resolved, when it
    lies inside one of `roots` (each resolved as well, so a root that is a junction to a
    directory elsewhere still contains its own files); else None. An absolute, drive or UNC
    `rel` is None before any filesystem call."""
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        return None
    pure = PureWindowsPath(rel)
    if pure.drive or pure.root or rel.startswith(("/", "\\")):
        return None
    try:
        target = (Path(project) / rel).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if not target.is_file():
        return None
    for root in roots:
        try:
            base = Path(root).resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        if target.is_relative_to(base):
            return target
    return None


def relative_to_root(path, root) -> str:
    """`path` relative to `root`, for display (project file lists, the agent guide, a
    thread's `file` field). Tried in order: the unresolved paths (so a root that is itself a
    junction/symlink *inside* the project -- e.g. `roots.figures = "figures"` where `figures`
    links elsewhere -- renders as its own name, "figures", not as wherever the link points);
    then both resolved (for a path only nested once symlinks/junctions are followed); then the
    resolved absolute path, posix-separated, as a last resort. "." for `path == root`."""
    path, root = Path(path), Path(root)
    try:
        return path.relative_to(root).as_posix() or "."
    except ValueError:
        pass
    try:
        return path.resolve().relative_to(root.resolve()).as_posix() or "."
    except ValueError:
        return path.resolve().as_posix()


def file_url(root_name: str, rel_posix: str) -> str:
    return ("/files/" + urllib.parse.quote(root_name, safe="") + "/"
            + urllib.parse.quote(rel_posix, safe="/"))


def resolve_file_url(ctx, href: str):
    path = urllib.parse.urlsplit(href).path
    if not path.startswith("/files/"):
        return None
    name, _, rel = path[len("/files/"):].partition("/")
    root = ctx.roots.get(urllib.parse.unquote(name))
    if root is None:
        return None
    found = resolve_in_root(root, urllib.parse.unquote(rel))
    return found if found is not None and found.is_file() else None
