"""Manifest paths -> resolved images (P3 spec §3.3).

A resolved image is `{root, path, note, note_html, name, src, svg_src, svg_path, error}`. An
unresolved path still yields one image, with `src: None` and an `error`, so a view can show a tile
naming the missing file instead of dropping it.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath

from ...files import file_url, resolve_in_root
from ..reviewer.figures import caption_html

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".svg")


def images_in(directory: Path) -> list:
    """(image, svg sibling or None) for the images directly in `directory`, by name. An SVG and a
    raster with the same stem are one image (the raster, with the SVG as its sibling)."""
    by_stem = {}
    for p in sorted(directory.iterdir()):
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
            by_stem.setdefault(p.stem, []).append(p)
    out = []
    for stem in sorted(by_stem):
        files = by_stem[stem]
        svg = next((p for p in files if p.suffix.lower() == ".svg"), None)
        rasters = [p for p in files if p.suffix.lower() != ".svg"]
        if rasters:
            out.extend((r, svg) for r in rasters)
        else:
            out.append((svg, None))
    return out


def image(root: str, rel: str, note: str, svg_rel: str | None = None) -> dict:
    return {"root": root, "path": rel, "note": note, "note_html": caption_html(note),
            "name": PurePosixPath(rel).name, "src": file_url(root, rel),
            "svg_src": file_url(root, svg_rel) if svg_rel else None, "svg_path": svg_rel,
            "error": None}


def _error(fp, message: str) -> dict:
    return {"root": fp.root, "path": fp.path, "note": fp.note,
            "note_html": caption_html(fp.note), "name": PurePosixPath(fp.path).name or fp.token,
            "src": None, "svg_src": None, "svg_path": None, "error": message}


def _locate(roots: dict, fp):
    """The resolved Path, or an error message."""
    if fp.root is None:
        return f"`{fp.path}` has no root: prefix"
    root = roots.get(fp.root)
    if root is None:
        return f"unknown root {fp.root!r}"
    rel = fp.path.strip()
    if rel in ("", "."):
        base = Path(root)
        return base.resolve() if base.is_dir() else f"root {fp.root!r} is not a directory"
    found = resolve_in_root(root, rel)
    return found if found is not None else f"not found: {fp.token}"


def resolve(roots: dict, fp) -> list:
    found = _locate(roots, fp)
    if isinstance(found, str):
        return [_error(fp, found)]
    if found.is_file():
        if found.suffix.lower() not in IMAGE_EXTS:
            return [_error(fp, f"not an image (.png .jpg .jpeg .svg): {fp.token}")]
        rel = PurePosixPath(fp.path.strip()).as_posix()
        svg = found.with_suffix(".svg")
        svg_rel = (PurePosixPath(rel).with_suffix(".svg").as_posix()
                   if found.suffix.lower() != ".svg" and svg.is_file() else None)
        return [image(fp.root, rel, fp.note, svg_rel)]
    pairs = images_in(found)
    if not pairs:
        return [_error(fp, f"no images in {fp.token}")]
    rel_dir = fp.path.strip().strip("/")
    base = PurePosixPath(rel_dir) if rel_dir not in ("", ".") else PurePosixPath()
    return [image(fp.root, (base / main.name).as_posix(), fp.note,
                  (base / svg.name).as_posix() if svg else None)
            for main, svg in pairs]
