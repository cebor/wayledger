"""Command-line entry point: a thin wrapper around the wayledger core."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from wayledger import savedvars
from wayledger.config import ConfigError, load_config
from wayledger.probe import CharacterProbe, ProbeReport, build_report

SAMPLE_WIDTH = 70


def _compact(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    return text if len(text) <= SAMPLE_WIDTH else text[: SAMPLE_WIDTH - 3] + "..."


def _format_time(ts: int | None) -> str:
    if ts is None:
        return "unknown time"
    return datetime.fromtimestamp(ts).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")


def _char_label(char: CharacterProbe) -> str:
    name = " ".join(n for n in (char.first_name, char.last_name) if n)
    return f"{name} [{char.key}]" if name else char.key


def format_report(report: ProbeReport, source: Path) -> str:
    c = report.client
    lines = [
        f"{source}",
        (
            f"schemaVersion {report.schema_version}, addon {report.addon_version}, "
            f"client {c.get('version', '?')} (build {c.get('build', '?')}, "
            f"toc {c.get('tocVersion', '?')})"
        ),
    ]
    lines += [f"warning: {w}" for w in report.warnings]
    for char in report.characters:
        ok = sum(1 for a in char.apis if a.available)
        lines += [
            "",
            f"{_char_label(char)} (probe {_format_time(char.captured_at)})",
            f"  C_* namespaces: {len(char.namespaces)} (full list with --json)",
            f"  APIs: {ok} available, {len(char.apis) - ok} not",
        ]
        width = max((len(a.api) for a in char.apis), default=0)
        for a in char.apis:
            if a.available and a.members is not None:
                status, detail = "ok", f"{len(a.members)} functions (list with --json)"
            elif a.available:
                status, detail = "ok", "nil" if a.returned_nil else _compact(a.sample)
            else:
                status, detail = a.reason or "unknown", a.error or ""
            lines.append(f"    {status:<8} {a.api:<{width}}  {detail}".rstrip())
        lines.append("  Events:")
        width = max((len(e.event) for e in char.events), default=0)
        for e in char.events:
            if e.registered:
                lines.append(f"    {'ok':<8} {e.event:<{width}}  fired {e.fired}")
            else:
                lines.append(f"    {'error':<8} {e.event:<{width}}  {e.error or ''}".rstrip())
    return "\n".join(lines)


def _cmd_inspect(args: argparse.Namespace) -> int:
    if args.file:
        path = args.file
    else:
        try:
            path = load_config(args.config).savedvariables_path
        except ConfigError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
    if not path.is_file():
        print(f"error: {path} not found (log in once with the addon and /reload)", file=sys.stderr)
        return 1
    try:
        report = build_report(savedvars.load(path))
    except (savedvars.SavedVarsParseError, OSError) as e:
        print(f"error: cannot read {path}: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2, default=str))
    else:
        print(format_report(report, path))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wayledger", description="Reads Wayledger SavedVariables for local agents."
    )
    sub = parser.add_subparsers(dest="command")

    inspect = sub.add_parser("inspect", help="show the probe results from WayledgerDB")
    inspect.add_argument("--file", type=Path, help="SavedVariables file (overrides the config)")
    inspect.add_argument("--config", type=Path, help="path to wayledger.toml")
    inspect.add_argument("--json", action="store_true", help="output JSON instead of text")
    inspect.set_defaults(func=_cmd_inspect)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
