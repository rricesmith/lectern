"""Command-line interface."""
from __future__ import annotations

import argparse

from . import NAME, __version__


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog=NAME)
    parser.add_argument("--version", action="version", version=f"{NAME} {__version__}")
    parser.parse_args(argv)
    parser.print_help()
    return 0
