"""Map an item to its thread files: live (read/write), archive (read-only), create."""
from __future__ import annotations

import fnmatch
import glob as globlib
import string
from pathlib import Path
from typing import Callable

from ..errors import BadRequest, ConfigError

PLACEHOLDERS = ("item", "stem")
STORE_KEYS = ("live", "archive", "create")


def _has_glob(pattern: str) -> bool:
    return any(c in pattern for c in "*?[")


def _placeholders(pattern: str, where: str) -> set:
    names = set()
    try:
        for _text, field, spec, conv in string.Formatter().parse(pattern):
            if field is None:
                continue
            if spec or conv:
                raise ConfigError(f"{where}: placeholders take no format spec or conversion "
                                  f"(found {{{field}"
                                  f"{':' + spec if spec else ''}"
                                  f"{'!' + conv if conv else ''}}})")
            names.add(field)
    except ValueError as exc:
        raise ConfigError(f"{where}: {exc}") from None
    unknown = names - set(PLACEHOLDERS)
    if unknown:
        raise ConfigError(f"{where}: unknown placeholder(s) "
                          f"{', '.join('{' + n + '}' for n in sorted(unknown))}; "
                          "allowed: {item}, {stem}")
    return names


class ThreadStore:
    def __init__(self, root: Path, live: str, create: str | None = None,
                 archive: str | None = None,
                 stem: Callable[[str], Path | None] | None = None, where: str = "threads"):
        self.root = Path(root)
        self.live = live
        self.create = create
        self.archive = archive
        self.stem = stem or (lambda item_id: None)
        self.where = where
        for key, pattern in (("live", live), ("archive", archive), ("create", create)):
            if pattern is None:
                continue
            here = f"{where}.{key}"
            if not isinstance(pattern, str) or not pattern.strip():
                raise ConfigError(f"{here}: must be a non-empty string")
            if Path(pattern).is_absolute() or pattern.startswith(("/", "\\")) \
                    or ".." in Path(pattern).parts:
                raise ConfigError(f"{here}: must be a relative path inside the project")
            names = _placeholders(pattern, here)
            if not names:
                raise ConfigError(f"{here}: must contain {{item}} or {{stem}}")
        if create is not None and _has_glob(create):
            raise ConfigError(f"{where}.create: must not contain glob characters")
        self._check_create_matches_live_where_cheap()

    def _check_create_matches_live_where_cheap(self) -> None:
        """A file lectern creates must be findable again through `live`, or every later
        lookup for that item silently fails. When neither pattern uses {stem} the check needs
        no project data -- {item} can stand in for itself in both -- so it runs once here
        instead of waiting for a per-item `lectern check` pass (create_matches_live)."""
        if self.create is None or "{stem}" in self.create or "{stem}" in self.live:
            return
        created = self.create.replace("{item}", "X")
        live_pattern = self.live.replace("{item}", "X")
        if not fnmatch.fnmatch(created, live_pattern):
            raise ConfigError(
                f"{self.where}.create ({self.create!r}) would create a file that "
                f"{self.where}.live ({self.live!r}) could never find again")

    @classmethod
    def from_options(cls, root, module_name: str, options, where: str, stem=None):
        options = {} if options is None else options
        if not isinstance(options, dict):
            raise ConfigError(f"{where}: must be a table")
        for key in options:
            if key not in STORE_KEYS:
                raise ConfigError(f"{where}.{key}: unknown key; allowed: live, archive, create")
        live = options.get("live", f"reviews/{module_name}/{{item}}.md")
        create = options.get("create")
        if create is None and isinstance(live, str) and not _has_glob(live):
            create = live
        return cls(root, live, create=create, archive=options.get("archive"), stem=stem,
                   where=where)

    def _expand(self, pattern: str, item_id: str, *, for_glob: bool):
        value = pattern
        if "{stem}" in value:
            source = self.stem(item_id)
            if source is None:
                return None
            stem = Path(source).stem
            value = value.replace("{stem}", globlib.escape(stem) if for_glob else stem)
        return value.replace("{item}", globlib.escape(item_id) if for_glob else item_id)

    def _inside_root(self, path: Path) -> bool:
        try:
            return path.resolve().is_relative_to(self.root.resolve())
        except (OSError, RuntimeError, ValueError):
            return False

    def _one(self, pattern, item_id: str, key: str):
        if pattern is None:
            return None
        expanded = self._expand(pattern, item_id, for_glob=True)
        if expanded is None:
            return None
        matches = sorted(p for p in self.root.glob(expanded) if p.is_file())
        if len(matches) > 1:
            raise ConfigError(f"{self.where}.{key} matches {len(matches)} files for "
                              f"{item_id!r}: {', '.join(m.name for m in matches)}; "
                              "it must match at most one")
        if not matches:
            return None
        if not self._inside_root(matches[0]):
            raise ConfigError(f"{self.where}.{key}: {matches[0]} is outside the project root")
        return matches[0]

    def create_matches_live(self, item_id: str) -> bool:
        """True if the file this store would create for item_id can be found again through
        `live` -- i.e. its expanded path matches the live glob. True whenever create is
        unconfigured, or a {stem} placeholder has no source file (create_path() itself
        refuses that with a 400, so there is nothing new to warn about here). The
        {item}-only case is already caught at construction time; this also covers {stem},
        which depends on project data construction time does not have."""
        if self.create is None:
            return True
        created = self._expand(self.create, item_id, for_glob=False)
        live_pattern = self._expand(self.live, item_id, for_glob=True)
        if created is None or live_pattern is None:
            return True
        return fnmatch.fnmatch(created, live_pattern)

    def live_path(self, item_id: str):
        return self._one(self.live, item_id, "live")

    def archive_path(self, item_id: str):
        return self._one(self.archive, item_id, "archive")

    def create_path(self, item_id: str) -> Path:
        if self.create is None:
            raise BadRequest(f"no thread file exists for {item_id!r} and {self.where}.create "
                             "is not configured")
        expanded = self._expand(self.create, item_id, for_glob=False)
        if expanded is None:
            raise BadRequest(f"cannot create a thread file for {item_id!r}: "
                             f"{self.where}.create uses {{stem}} and this item has no "
                             "source file")
        path = self.root / expanded
        if not self._inside_root(path):
            raise BadRequest(f"{self.where}.create resolves outside the project for {item_id!r}")
        return path
