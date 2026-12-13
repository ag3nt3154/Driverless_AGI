"""List and inspect RPA scripts from the shell."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rpa import RpaError
from rpa.api import list_workflows, workflow_detail


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rpa")
    parser.add_argument("--project", help="Project root (default: cwd).")
    commands = parser.add_subparsers(dest="command", metavar="{list,show}", required=True)
    commands.add_parser("list", help="List scripts and their last recorded run.")
    show = commands.add_parser("show", help="Show a script's run signature and state.")
    show.add_argument("name")

    # Accept the retired command long enough to point callers to the script.
    run = commands.add_parser("run", add_help=False)
    run.add_argument("legacy_args", nargs=argparse.REMAINDER)
    return parser



def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args, unknown = parser.parse_known_args(argv)
        if unknown and args.command != "run":
            parser.error(f"unrecognized arguments: {' '.join(unknown)}")
    except SystemExit as exc:
        return 0 if exc.code == 0 else 3

    project = Path(args.project) if args.project else Path.cwd()
    if args.command == "run":
        print("Run the script directly: python .dagi/rpa/<name>/script.py --help (or rpa_run from dagi)", file=sys.stderr)
        return 3
    if args.command == "list":
        summaries = list_workflows(project)
        if not summaries:
            print("(no scripts)")
        for row in summaries:
            when = f"{row.last_run_at:.0f}" if row.last_run_at is not None else "unknown"
            print(f"{row.name} | {row.display_status} | last run: {when}")
        return 0

    try:
        detail = workflow_detail(project, args.name)
    except RpaError as exc:
        print(f"rpa: {exc}", file=sys.stderr)
        return 3
    print(detail.name)
    if detail.goal:
        print(detail.goal)
    print(detail.signature)
    print(f"status: {detail.display_status}")
    if detail.last_run and detail.last_run.get("reason"):
        print(f"reason: {detail.last_run['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
