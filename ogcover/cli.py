"""Command line entry point: ``ogcover``."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__
from .build import build
from .config import load
from .render import Renderer, RtlUnavailable


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ogcover", description="Generate 1200x630 social covers from Markdown frontmatter.")
    p.add_argument("--version", action="version", version=f"ogcover {__version__}")
    p.add_argument("-c", "--config", help="path to og.toml (default: built-in defaults)")
    p.add_argument("--force", action="store_true", help="redraw every cover")
    p.add_argument("--dry-run", action="store_true", help="list covers that would be drawn, write nothing")
    p.add_argument("--title", help="draw a single cover for this title instead of walking content_dir")
    p.add_argument("--lang", default=None, help="language for --title (default: config default_lang)")
    p.add_argument("-o", "--out", help="output file for --title")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(message)s")

    cfg = load(args.config)
    if args.title:
        out = Path(args.out or "cover.png")
        try:
            Renderer(cfg).render(args.title, args.lang or cfg.default_lang, out)
        except RtlUnavailable as err:
            print(f"ogcover: {err}", file=sys.stderr)
            return 2
        print(out)
        return 0

    try:
        report = build(cfg, force=args.force, dry_run=args.dry_run)
    except FileNotFoundError as err:
        print(f"ogcover: {err}", file=sys.stderr)
        return 2
    if args.verbose or args.dry_run:
        for key in report.made:
            print(("would draw " if args.dry_run else "drew ") + key)
    for key, why in report.failed.items():
        print(f"failed {key}: {why}", file=sys.stderr)
    print(report.summary())
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
