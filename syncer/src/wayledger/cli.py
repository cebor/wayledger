"""Command-line entry point: a thin wrapper around the wayledger core."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

from wayledger import dashboard, deploy, export, recap, route, savedvars
from wayledger.config import Config, ConfigError, load_config
from wayledger.model import Character, Database, UnsupportedSchemaError, iso, normalize


class CliError(Exception):
    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


def _config(args: argparse.Namespace) -> Config:
    try:
        return load_config(args.config)
    except ConfigError as e:
        raise CliError(str(e), 2) from e


def _load_database(args: argparse.Namespace) -> tuple[Path, Database]:
    path = args.file or _config(args).savedvariables_path
    if not path.is_file():
        raise CliError(f"{path} not found (log in once with the addon and /reload)")
    try:
        return path, normalize(savedvars.load(path))
    except (savedvars.SavedVarsParseError, OSError) as e:
        raise CliError(f"cannot read {path}: {e}") from e
    except UnsupportedSchemaError as e:
        raise CliError(f"{path}: {e}") from e


def _sections_line(char: Character) -> str:
    parts = []
    for name, section in char.snapshot.items():
        if section.get("available") is False:
            parts.append(f"{name} ({section.get('reason', '?')})")
    missing = "none" if not parts else ", ".join(parts)
    return f"{len(char.snapshot)} sections, not available: {missing}"


def format_overview(db: Database, source: Path) -> str:
    c = db.client
    lines = [
        str(source),
        (
            f"schemaVersion {db.schema_version}, addon {db.addon_version or '?'}, "
            f"client {c.get('version', '?')} (build {c.get('build', '?')})"
        ),
    ]
    lines += [f"warning: {w}" for w in db.warnings]
    for char in db.characters:
        s = char.snapshot
        prog, loc = s.get("progress", {}), s.get("location", {})
        ident = s.get("identity", {})
        lines += [
            "",
            f"{char.display_name} [{char.guid}]",
            (
                f"  {ident.get('race', {}).get('name', '?')} {ident.get('class', {}).get('name', '?')}, "
                f"level {prog.get('level', '?')}, XP {prog.get('xp', '?')}/{prog.get('xpMax', '?')}"
            ),
            f"  location: {loc.get('subZone') or '-'}, {loc.get('zone') or loc.get('mapName') or '?'}",
            f"  snapshot: {_sections_line(char)}",
            f"  completed quests: {(char.completed_quests or {}).get('count', '?')}",
            f"  event log: {len(char.events)} entries, {char.events_dropped} dropped by the addon",
        ]
        if char.events:
            lines.append(f"  last event: {iso(char.events[-1]['t'])} {char.events[-1]['type']}")
        lines += [f"  warning: {w}" for w in char.warnings]
    return "\n".join(lines)


def _cmd_inspect(args: argparse.Namespace) -> int:
    path, db = _load_database(args)
    if args.json:
        print(json.dumps(asdict(db), ensure_ascii=False, indent=2))
    else:
        print(format_overview(db, path))
    return 0


def _cmd_sync(args: argparse.Namespace) -> int:
    config = _config(args)
    path, db = _load_database(args)
    output = args.output or config.output_dir
    try:
        export.check_output_dir(output, config.wow_root)
        result = export.sync(db, output)
    except (export.ExportError, OSError) as e:
        raise CliError(str(e)) from e
    print(f"{path} -> {result.output_dir}")
    for w in result.warnings:
        print(f"warning: {w}")
    for c in result.characters:
        print(
            f"  {c.name}: {c.new_events} new events, {c.total_events} in the archive "
            f"-> {c.directory}"
        )
        for w in c.warnings:
            print(f"    warning: {w}")
    if not result.characters:
        print("  no characters in the file")
    return 0


def _parse_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {text!r}") from e


def _cmd_recap(args: argparse.Namespace) -> int:
    data_dir = args.data or _config(args).output_dir
    try:
        text = recap.render_day(data_dir, args.date or date.today())
    except (recap.RecapError, export.ExportError, OSError) as e:
        raise CliError(str(e)) from e
    print(text, end="")
    return 0


def _cmd_dashboard(args: argparse.Namespace) -> int:
    config = None if args.data else _config(args)
    data_dir = args.data or config.output_dir
    try:
        if config is not None:
            export.check_output_dir(data_dir, config.wow_root)
        path = dashboard.write_dashboard(data_dir)
    except (recap.RecapError, export.ExportError, OSError) as e:
        raise CliError(str(e)) from e
    print(f"wrote {path.resolve()} (open it in a browser)")
    return 0


def format_plan(plan: deploy.DeployPlan, *, dry_run: bool) -> str:
    lines = [f"{plan.source} -> {plan.target}"]
    if plan.create_target:
        lines.append(f"  create  {plan.target.name}/")
    lines += [f"  new     {n}" for n in plan.new]
    lines += [f"  update  {n}" for n in plan.changed]
    lines += [f"  delete  {n}" for n in plan.delete]
    if plan.unchanged:
        lines.append(f"  {len(plan.unchanged)} file(s) unchanged")
    lines += [
        f"  note: {n} in the target is not managed by deploy, left alone" for n in plan.ignored
    ]
    lines += [
        f"  warning: {n} is not listed in {deploy.TOC_NAME} and not deployed" for n in plan.unlisted
    ]
    if not plan.has_changes:
        lines.append("Already up to date.")
    elif dry_run:
        lines.append("Dry run: nothing was changed.")
    elif plan.create_target or plan.new:
        lines.append("Done. Restart the game: WoW finds new files only on startup.")
    else:
        lines.append("Done. /reload in game to load it.")
    return "\n".join(lines)


def _route_files(config: Config) -> tuple[dict[str, bytes], list[str]]:
    """Generated Route.lua for deploy plus the lines to print. Raises route.RouteError."""
    path = config.route_file
    if not path.is_file():
        return {}, [f"route: none ({path} not found; the empty Route.lua is deployed)"]
    r = route.load_route(path)
    lines = [f"route: {r.character}, {len(r.steps)} steps from {path}"]
    try:
        _, chars = recap.load_characters(config.output_dir)
    except (recap.RecapError, export.ExportError, OSError):
        chars = None  # no data yet: skip the zone check
    if chars is not None:
        known = {name for c in chars for name in c.archive["mapNames"].values()}
        lines += [
            f"  warning: zone {z!r} does not appear in data/ yet; check the spelling "
            "(the tracker matches the zone name the client shows)"
            for z in route.unknown_zones(r, known)
        ]
    return {route.ROUTE_LUA_NAME: route.render_lua(r)}, lines


def _cmd_deploy(args: argparse.Namespace) -> int:
    config = _config(args)
    source = args.source or config.addon_source
    try:
        generated, route_lines = _route_files(config)
        plan = deploy.plan_deploy(source, config.wow_root, generated)
        if not args.dry_run:
            deploy.apply_deploy(plan)
    except (deploy.DeployError, route.RouteError, OSError) as e:
        raise CliError(str(e)) from e
    for line in route_lines:
        print(line)
    print(format_plan(plan, dry_run=args.dry_run))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wayledger", description="Reads Wayledger SavedVariables for local agents."
    )
    sub = parser.add_subparsers(dest="command")

    sync = sub.add_parser("sync", help="read the SavedVariables and write data/ for agents")
    sync.add_argument("--file", type=Path, help="SavedVariables file (overrides the config)")
    sync.add_argument("--config", type=Path, help="path to wayledger.toml")
    sync.add_argument("--output", type=Path, help="output folder (default: [output] dir)")
    sync.set_defaults(func=_cmd_sync)

    rec = sub.add_parser(
        "recap", help="summarize one day of play from data/ (run sync first; writes nothing)"
    )
    rec.add_argument(
        "--date", type=_parse_date, help="day in local time, YYYY-MM-DD (default: today)"
    )
    rec.add_argument("--config", type=Path, help="path to wayledger.toml")
    rec.add_argument(
        "--data", type=Path, help="data folder written by sync (default: [output] dir)"
    )
    rec.set_defaults(func=_cmd_recap)

    dash = sub.add_parser(
        "dashboard",
        help="write data/dashboard.html with charts over the full history (run sync first)",
    )
    dash.add_argument("--config", type=Path, help="path to wayledger.toml")
    dash.add_argument(
        "--data", type=Path, help="data folder written by sync (default: [output] dir)"
    )
    dash.set_defaults(func=_cmd_dashboard)

    inspect = sub.add_parser(
        "inspect", help="show what the SavedVariables contain (writes nothing)"
    )
    inspect.add_argument("--file", type=Path, help="SavedVariables file (overrides the config)")
    inspect.add_argument("--config", type=Path, help="path to wayledger.toml")
    inspect.add_argument("--json", action="store_true", help="output the normalized data as JSON")
    inspect.set_defaults(func=_cmd_inspect)

    dep = sub.add_parser(
        "deploy",
        help="copy the addon (and route.toml as Route.lua) to Interface/AddOns/Wayledger "
        "(the only write to WoW)",
    )
    dep.add_argument("--config", type=Path, help="path to wayledger.toml")
    dep.add_argument("--source", type=Path, help="addon folder (default: addon/Wayledger)")
    dep.add_argument("--dry-run", action="store_true", help="show what would change")
    dep.set_defaults(func=_cmd_deploy)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    try:
        return args.func(args)
    except CliError as e:
        print(f"error: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
