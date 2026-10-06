"""\\includegraphics paths -> files a browser can show, served from a figure root (P4 spec §5.1).

Resolution happens per request, not at parse time, so an image made after the last edit to the
sources still shows (the parse cache is keyed on the sources only)."""
from __future__ import annotations

from pathlib import Path, PureWindowsPath

from ....files import file_url

SEARCH_EXTS = (".png", ".jpg", ".jpeg", ".svg", ".pdf", ".eps")
VIEWABLE = (".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp")
SIBLINGS = (".svg", ".png", ".jpg")


def find(raw: str, dirs) -> Path | None:
    """The file `\\includegraphics{raw}` names: tried in each directory of `dirs` (the main
    file's, then each \\graphicspath entry), with the extensions LaTeX would try when none is
    given. None for an absolute, drive or UNC path (never touched on disk)."""
    raw = (raw or "").strip()
    pure = PureWindowsPath(raw)
    if not raw or "\x00" in raw or pure.drive or pure.root or raw.startswith(("/", "\\")):
        return None
    has_ext = Path(raw).suffix.lower() in SEARCH_EXTS
    for d in dirs:
        base = Path(d) / raw
        if has_ext:
            if base.is_file():
                return base
            continue
        for ext in SEARCH_EXTS:
            candidate = Path(d) / (raw + ext)
            if candidate.is_file():
                return candidate
        if base.is_file():
            return base
    return None


def viewable(path: Path) -> Path | None:
    """`path` itself when a browser shows it, else a same-stem SVG, PNG or JPG beside it."""
    if path.suffix.lower() in VIEWABLE:
        return path
    for ext in SIBLINGS:
        sibling = path.with_suffix(ext)
        if sibling.is_file():
            return sibling
    return None


def in_roots(path: Path, roots) -> tuple | None:
    """(root name, root-relative posix path) of the first root holding `path`, both sides
    resolved (a root may be a junction to a directory outside the project)."""
    try:
        target = path.resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    for name, root in roots:
        try:
            base = Path(root).resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        if target == base or target.is_relative_to(base):
            return name, target.relative_to(base).as_posix()
    return None


def resolve_panel(raw: str | None, dirs, roots) -> dict:
    """{src, name, error, href, path} for one image of a figure; `path` (the file found, or
    None) is for checks and never sent to the browser."""
    if not raw:
        return {"src": None, "name": "", "error": "no \\includegraphics here", "href": None,
                "path": None}
    found = find(raw, dirs)
    if found is None:
        return {"src": None, "name": raw, "error": f"missing: {raw}", "href": None,
                "path": None}
    shown = viewable(found)
    if shown is None:
        located = in_roots(found, roots)
        return {"src": None, "name": found.name,
                "error": f"{found.suffix.lstrip('.').upper()} with no browser-viewable SVG, PNG "
                         "or JPG beside it",
                "href": file_url(*located) if located else None, "path": found}
    located = in_roots(shown, roots)
    if located is None:
        return {"src": None, "name": shown.name,
                "error": f"{raw} is outside every figure root", "href": None, "path": found}
    return {"src": file_url(*located), "name": shown.name, "error": None, "href": None,
            "path": found}
