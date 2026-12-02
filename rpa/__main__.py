"""List, inspect and migrate RPA scripts from the shell."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rpa import RPA_HOME_DIRNAME, RpaError
from rpa.api import list_workflows, workflow_detail


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rpa")
    parser.add_argument("--project", help="Project root (default: cwd).")
    commands = parser.add_subparsers(dest="command", metavar="{list,show,migrate}", required=True)
    commands.add_parser("list", help="List scripts and their last recorded run.")
    show = commands.add_parser("show", help="Show a script's run signature and state.")
    show.add_argument("name")

    migrate = commands.add_parser("migrate", help="Convert workflow.yaml to script.py (keeps workflow.yaml.bak).")
    migrate.add_argument("name", nargs="?")
    migrate.add_argument("--all", action="store_true", help="Migrate every workflow in the project.")
    migrate.add_argument("--force", action="store_true", help="Replace an existing script.py.")
    migrate.add_argument("--project", default=argparse.SUPPRESS, help="Project root (default: cwd).")

    # Accept the retired command long enough to point callers to the script.
    run = commands.add_parser("run", add_help=False)
    run.add_argument("legacy_args", nargs=argparse.REMAINDER)
    return parser



def _migrate_cmd(args, rpa_root: Path) -> int:
    """One line per workflow. 0 = every workflow migrated or already had a script; 1 = some
    workflow was refused (the line says why); 3 = usage (no target, or an unknown name)."""
    from rpa.scriptgen.migrate import migrate_project

    if bool(args.name) == bool(args.all):
        print("rpa: migrate needs a workflow name or --all (not both)", file=sys.stderr)
        return 3
    if args.name is not None:
        directory = rpa_root / args.name
        if not ((directory / "workflow.yaml").is_file() or (directory / "workflow.yaml.bak").is_file()):
            print(f"rpa: unknown workflow {args.name!r}", file=sys.stderr)
            return 3
    results = migrate_project(rpa_root, [args.name] if args.name else None, force=args.force)
    if not results:
        print("(no workflows)")
    refused = False
    for migrated, line in results:
        print(line)
        refused = refused or (not migrated and "script.py already exists" not in line)
    return 1 if refused else 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args, unknown = parser.parse_known_args(argv)
        if unknown and args.command != "run":
            parser.error(f"unrecognized arguments: {' '.join(unknown)}")
    except SystemExit as exc:
        return 0 if exc.code == 0 else 3

    project = Path(args.project) if args.project else Path.cwd()
    if args.command == "migrate":
        return _migrate_cmd(args, project / RPA_HOME_DIRNAME)
    if args.command == "run":
        print("Run the script directly: python .dagi/rpa/<name>/script.py --help", file=sys.stderr)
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
