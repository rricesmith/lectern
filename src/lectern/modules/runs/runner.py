"""`lectern run`: start a program and write the record of its run.

Lectern records the state of each code root (commit, and a fingerprint of any uncommitted
changes to the tracked paths), fingerprints the inputs and config files, copies the config
files beside the record, runs the program, then fingerprints the outputs: a declared file, or
every file under a declared directory that the run wrote. The program's console output is
shown as it comes and kept as the run's log.

The program is the only thing that writes outside the project; lectern writes only the run's
directory under the runs directory, and its cache. Every code root, input and output is only
read.
"""
from __future__ import annotations

import datetime
import os
import platform
import shlex
import subprocess
import sys
from pathlib import Path, PurePosixPath

from ... import NAME, safewrite
from ...errors import BadRequest, ConfigError
from . import fingerprint as fp
from . import freshness, records
from .module import LOG_FILE

LETTERS = "abcdefghijklmnopqrstuvwxyz"


def _now() -> datetime.datetime:
    return datetime.datetime.now().replace(microsecond=0)


def _merge(series: dict, args) -> dict:
    """The run's declarations: the series' defaults from lectern.toml, then the flags."""
    out = {key: list(series.get(key, [])) for key in
           ("code", "track", "inputs", "config_files", "outputs")}
    for key, extra in (("code", args.code), ("track", args.track), ("inputs", args.input),
                       ("config_files", args.config_file), ("outputs", args.output)):
        for value in extra or []:
            if value not in out[key]:
                out[key].append(value)
    out["cwd"] = args.cwd or series.get("cwd")
    return out


def _rooted(ctx, ref: str, what: str):
    name, sep, rel = ref.partition(":")
    if not sep or name not in ctx.roots:
        raise BadRequest(f"{what} {ref!r}: must be root:path with a root from [roots] "
                         f"({', '.join(ctx.roots) or 'none configured'})")
    return name, rel.strip().strip("/") or "."


def _cwd(ctx, value):
    if not value:
        return Path.cwd()
    name, rel = _rooted(ctx, value, "--cwd")
    path = Path(ctx.roots[name]) / rel
    if not path.is_dir():
        raise BadRequest(f"--cwd {value!r}: not a directory")
    return path


def _claim(runs_dir: Path, day: str) -> str:
    """The next free id of the day, claimed by creating its directory."""
    runs_dir.mkdir(parents=True, exist_ok=True)
    for letter in LETTERS:
        run_id = f"{day}-{letter}"
        try:
            (runs_dir / run_id).mkdir()
        except FileExistsError:
            continue
        return run_id
    for n in range(27, 1000):
        run_id = f"{day}-{n}"
        try:
            (runs_dir / run_id).mkdir()
        except FileExistsError:
            continue
        return run_id
    raise BadRequest(f"no free run id left for {day}")


def _snapshot(directory: Path) -> dict:
    out = {}
    if directory.is_dir():
        for p in directory.rglob("*"):
            if p.is_file():
                try:
                    st = p.stat()
                except OSError:
                    continue
                out[p] = (st.st_size, st.st_mtime_ns)
    return out


def _tee(argv, cwd: Path, log_path, echo) -> int:
    log = open(log_path, "wb") if log_path else None
    try:
        proc = subprocess.Popen(argv, cwd=str(cwd), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
    except OSError as exc:
        if log:
            log.write(f"{NAME}: could not start the program: {exc}\n".encode("utf-8"))
            log.close()
        raise BadRequest(f"could not start {argv[0]!r}: {exc}") from None
    try:
        try:
            for chunk in iter(lambda: proc.stdout.read1(65536), b""):
                if log:
                    log.write(chunk)
                    log.flush()
                if echo:
                    echo.write(chunk)
                    echo.flush()
        except KeyboardInterrupt:
            proc.wait()
            return proc.returncode if proc.returncode not in (None, 0) else 130
        return proc.wait()
    finally:
        if log:
            log.close()


def record_run(ctx, args, echo=None, out=None) -> int:
    """Runs `args.command` and writes its record; returns the program's exit code."""
    out = out or sys.stderr
    module = ctx.modules.get("runs")
    if module is None:
        raise ConfigError("the runs module is not enabled ([modules.runs] enabled = true)")
    runs_dir = getattr(module.reader, "dir", None)
    if runs_dir is None:
        raise ConfigError("the runs reader does not keep its records in a directory")
    if not args.command:
        raise BadRequest("no program to run: put it after `--`")
    if args.series and not records.NAME_RE.match(args.series):
        raise BadRequest(f"--series {args.series!r}: letters, digits, '.', '_' and '-' only")
    if args.author and args.author not in ctx.people:
        raise BadRequest(f"--as {args.author!r} is not in [people]")
    series = module.series_defaults.get(args.series or "", {})
    decl = _merge(series, args)
    cwd = _cwd(ctx, decl["cwd"])
    hashes = module.hashes

    # Before: the code, the inputs, the config files, the probes.
    code_lines = []
    tracked = {}
    for ref in decl["track"]:
        name, rel = _rooted(ctx, ref, "--track")
        tracked.setdefault(name, []).append(rel)
    for name in decl["code"]:
        if name not in ctx.roots:
            raise BadRequest(f"--code {name!r} is not a root")
    for name in tracked:
        if name not in decl["code"]:
            decl["code"].append(name)
    for name in decl["code"]:
        try:
            commit, digest = freshness.code_state(ctx, name, tracked.get(name, []))
        except fp.GitError as exc:
            print(f"{NAME}: code root {name!r}: {exc}; not recorded", file=out)
            continue
        state = f"(dirty, diff sha256 {fp.short(digest)})" if digest else "(clean)"
        code_lines.append(f"`{name}@{commit[:12]}` {state}")
    if tracked:
        code_lines.append("tracked: " + ", ".join(f"`{name}:{rel}`" for name, paths
                                                  in tracked.items() for rel in paths))

    def fingerprint_lines(refs, what):
        lines = []
        for ref in refs:
            _rooted(ctx, ref, what)
            digest, count, error = freshness.current_hash(ctx, hashes, ref)
            if error:
                raise BadRequest(f"{what} {ref!r}: {error}")
            files = f" ({count} {'file' if count == 1 else 'files'})" if count is not None else ""
            lines.append(f"`{ref}` sha256 {fp.short(digest)}{files}")
        return lines
    input_lines = fingerprint_lines(decl["inputs"], "--input")
    config_lines = fingerprint_lines(decl["config_files"], "--config-file")
    for pair in args.param or []:
        name, sep, value = pair.partition("=")
        if not sep or not name.strip() or not value.strip() or ":" in name or "`" in name:
            raise BadRequest(f"--param {pair!r}: must be name=value")
        config_lines.append(f"{name.strip()}: {value.strip()}")
    env_lines = [f"platform: {platform.system()} {platform.release()}".strip()]
    if module.probes:
        values = module.probe_cache.refresh(module.probes, Path(ctx.root),
                                            _now().date().isoformat())
        env_lines.extend(f"probe `{command}`: {value}" for command, value in values.items())
    env_lines.extend(fingerprint_lines(module.probe_files, "probe_files"))
    outputs = [(ref, *_rooted(ctx, ref, "--output")) for ref in decl["outputs"]]
    before = {}
    for _ref, name, rel in outputs:
        path = Path(ctx.roots[name]) / rel
        if path.is_dir():
            before[(name, rel)] = _snapshot(path)

    # The run.
    started = _now()
    run_id = _claim(Path(runs_dir), started.date().isoformat())
    run_dir = Path(runs_dir) / run_id
    copies = []
    for ref in decl["config_files"]:
        name, rel = _rooted(ctx, ref, "--config-file")
        source = Path(ctx.roots[name]) / rel
        if source.is_file():
            target = run_dir / "config" / PurePosixPath(rel).name
            n = 2
            while target.exists():
                target = run_dir / "config" / f"{n}-{PurePosixPath(rel).name}"
                n += 1
            safewrite.atomic_write_bytes(target, source.read_bytes())
            copies.append(target.relative_to(run_dir).as_posix())
    print(f"{NAME}: run {run_id} started", file=out)
    log_path = None if args.no_log else run_dir / LOG_FILE
    exit_code = _tee(list(args.command), cwd, log_path, echo)
    finished = _now()

    # After: the outputs.
    output_lines = []
    start_ns = started.timestamp() * 1e9
    for ref, name, rel in outputs:
        path = Path(ctx.roots[name]) / rel
        if (name, rel) in before or path.is_dir():
            old = before.get((name, rel), {})
            written = [p for p, st in sorted(_snapshot(path).items()) if old.get(p) != st]
            for p in written:
                sub = (PurePosixPath(rel) / p.relative_to(path).as_posix()).as_posix() \
                    if rel != "." else p.relative_to(path).as_posix()
                output_lines.append(f"`{name}:{sub}` sha256 {fp.short(hashes.file(p))}")
            if not written:
                output_lines.append(f"`{ref}` (nothing written)")
        elif path.is_file():
            note = "" if path.stat().st_mtime_ns >= start_ns - 2e9 else \
                " (not written by this run)"
            output_lines.append(f"`{ref}` sha256 {fp.short(hashes.file(path))}{note}")
        else:
            output_lines.append(f"`{ref}` (missing)")
    hashes.save()

    status = args.status or ("failed" if exit_code != 0 else "scratch")
    title = args.title or (f"{args.series}: " if args.series else "") + \
        " ".join(args.command)[:60]
    front = ["---", f"title: {_one_line(title)}",
             f"started: {started.isoformat(timespec='seconds')}",
             f"finished: {finished.isoformat(timespec='seconds')}", f"exit: {exit_code}"]
    if args.series:
        front.append(f"series: {args.series}")
    front.append(f"status: {status}")
    if args.author:
        front.append(f"author: {args.author}")
    front.append("---")
    body = []

    def section(name, lines, text=False):
        if not lines:
            return
        body.extend(["", f"## {name}", ""])
        if text:
            body.append("\n\n".join(lines))
        else:
            body.extend(f"- {line}" for line in lines)
    section("Purpose", [_one_line(args.purpose)] if args.purpose else [], text=True)
    command = [f"`{_command_text(args.command)}`"]
    command.append(f"In {_where(ctx, cwd)}.")
    section("Command", command, text=True)
    section("Code", code_lines)
    section("Inputs", input_lines)
    section("Config", config_lines)
    section("Environment", env_lines)
    section("Outputs", output_lines)
    if copies:
        section("Notes", ["Config files copied beside this record: " +
                          ", ".join(f"`{c}`" for c in copies) + "."], text=True)
    text = "\n".join(front + body) + "\n"
    safewrite.update(run_dir / records.RECORD_FILE, "", lambda _current: text)
    rel_dir = Path(module.records_dir or "") / run_id
    print(f"{NAME}: run {run_id} {'finished' if exit_code == 0 else f'exited {exit_code}'}; "
          f"record: {rel_dir.as_posix()}/{records.RECORD_FILE}", file=out)
    return exit_code


def _command_text(argv) -> str:
    text = subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)
    return text.replace("`", "'")


def _one_line(text: str) -> str:
    return " ".join(str(text).split())


def _where(ctx, cwd: Path) -> str:
    """The working directory as `root:path` when a root holds it, else its path."""
    target = cwd.resolve()
    best = None
    for name, root in ctx.roots.items():
        base = Path(root).resolve()
        if (target == base or target.is_relative_to(base)) and \
                (best is None or len(base.parts) > len(best[1].parts)):
            best = (name, base)
    if best is None:
        return f"`{target.as_posix()}`"
    rel = target.relative_to(best[1]).as_posix()
    return f"`{best[0]}:{rel}`"
