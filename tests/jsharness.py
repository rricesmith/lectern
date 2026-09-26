"""Run the browser's ES modules under Node for tests.

The JS is copied into a temp tree that mirrors the server's URL layout (web/...,
modules/<name>/...) with a package.json marking .js files as ES modules, so the modules'
own relative imports resolve exactly as they do in the browser. A missing `node` FAILS the test
(it never skips), so a run that could not execute the JS never looks like a pass."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import lectern

PKG = Path(lectern.__file__).resolve().parent
WEB = PKG / "web"
REVIEWER_STATIC = PKG / "modules" / "reviewer" / "static"


def require_node() -> str:
    node = shutil.which("node")
    if node is None:
        pytest.fail("`node` is not on PATH: the JavaScript checks did not run. "
                    "Install Node.js 22+ to restore this coverage.")
    return node


def stage(tmp: Path) -> Path:
    (tmp / "web").mkdir(parents=True, exist_ok=True)
    for f in WEB.glob("*.js"):
        shutil.copy(f, tmp / "web" / f.name)
    for static in sorted((PKG / "modules").glob("*/static")):
        dest = tmp / "modules" / static.parent.name
        dest.mkdir(parents=True, exist_ok=True)
        for f in static.glob("*.js"):
            shutil.copy(f, dest / f.name)
    katex = WEB / "katex" / "katex.min.js"
    if katex.is_file():
        shutil.copy(katex, tmp / "katex.cjs")  # UMD bundle: load it with require()
    (tmp / "package.json").write_text('{"type": "module"}\n', encoding="utf-8")
    return tmp


def run_node(tmp: Path, script: str, payload=None):
    node = require_node()
    stage(tmp)
    (tmp / "driver.js").write_text(script, encoding="utf-8")
    (tmp / "input.json").write_text(json.dumps({} if payload is None else payload),
                                    encoding="utf-8")
    result = subprocess.run([node, str(tmp / "driver.js"), str(tmp / "input.json")],
                            capture_output=True, text=True, encoding="utf-8", timeout=60,
                            cwd=str(tmp))
    if result.returncode != 0:
        raise AssertionError(f"node failed (exit {result.returncode}):\n{result.stderr}")
    return json.loads(result.stdout)
