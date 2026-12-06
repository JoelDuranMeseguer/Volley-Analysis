"""Command-line entry points."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import yaml

from volleystats.clips import read_clip_index
from volleystats.io.index import build_index, load_config
from volleystats.io.labeller_ui import run
from volleystats.io.labels import label_paths, load_session, read_labels
from volleystats.labels import assign_rows_to_clips
from volleystats.session import LabellerConfig, Session, check_session


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="volleystats")
    sub = parser.add_subparsers(dest="command", required=True)
    idx = sub.add_parser("index", help="build data/clips.csv from data/raw/matchNN/")
    idx.add_argument("--raw", type=Path, default=Path("data/raw"))
    idx.add_argument("--out", type=Path, default=Path("data/clips.csv"))
    idx.add_argument("--config", type=Path, default=Path("configs/clips.yaml"))
    for name, text in (("label", "open the labelling tool"), ("check-labels", "report problems")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--match", required=True)
        p.add_argument("--clips", type=Path, default=Path("data/clips.csv"))
        p.add_argument("--labels-dir", type=Path, default=Path("data/labels"))
        p.add_argument("--config", type=Path, default=Path("configs/labeller.yaml"))
        if name == "label":
            p.add_argument("--partido", help="needed on the first launch of a match")
            p.add_argument("--fecha", help="dd/mm/yyyy, needed on the first launch")
            p.add_argument("--import-app", type=Path, help="app CSV to import as a draft")
    return parser


def _session(args: argparse.Namespace) -> tuple[LabellerConfig, Session]:
    cfg = LabellerConfig.model_validate(yaml.safe_load(args.config.read_text(encoding="utf-8")))
    clips = [
        c for c in read_clip_index(args.clips.read_text(encoding="utf-8")) if c.match == args.match
    ]
    clips.sort(key=lambda c: c.order)
    new = (args.partido, args.fecha) if getattr(args, "partido", None) else None
    return cfg, load_session(args.match, args.labels_dir, clips, cfg, new)


def main(argv: list[str] | None = None) -> int:
    """Entry point: ``python -m volleystats.cli <index|label|check-labels>``."""
    args = _parser().parse_args(argv)
    if args.command == "index":
        clips = build_index(args.raw, Path.cwd(), args.out, load_config(args.config))
        print(f"indexed {len(clips)} clips -> {args.out}")
        return 0
    cfg, session = _session(args)
    if args.command == "check-labels":
        problems = check_session(session)
        for p in problems:
            print(p)
        print(f"{len(session.rows)} rows, {len(problems)} problems")
        return 1 if problems else 0
    csv_path, _ = label_paths(args.labels_dir, args.match)
    if args.import_app and not csv_path.exists():
        ok, bad = assign_rows_to_clips(
            read_labels(args.import_app),
            session.clips,
            cfg.clock_offset_s,
            cfg.timezone,
            cfg.align_max_gap_s,
        )
        session = replace(session, rows=tuple(ok))
        for row, why in bad:
            print(f"not assigned ({why}): {row.fecha} {row.hora}")
    run(session, cfg, args.labels_dir, Path.cwd())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
