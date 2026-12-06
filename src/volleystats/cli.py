"""Command-line entry points."""

from __future__ import annotations

import argparse
from pathlib import Path

from volleystats.io.index import build_index, load_config


def main(argv: list[str] | None = None) -> int:
    """Entry point: ``python -m volleystats.cli index``."""
    parser = argparse.ArgumentParser(prog="volleystats")
    sub = parser.add_subparsers(dest="command", required=True)
    idx = sub.add_parser("index", help="build data/clips.csv from data/raw/matchNN/")
    idx.add_argument("--raw", type=Path, default=Path("data/raw"))
    idx.add_argument("--out", type=Path, default=Path("data/clips.csv"))
    idx.add_argument("--config", type=Path, default=Path("configs/clips.yaml"))
    args = parser.parse_args(argv)
    if args.command == "index":
        clips = build_index(args.raw, Path.cwd(), args.out, load_config(args.config))
        print(f"indexed {len(clips)} clips -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
