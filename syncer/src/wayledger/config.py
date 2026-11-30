"""Local configuration (``wayledger.toml``). Only reads; never touches the WoW folder."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_NAME = "wayledger.toml"
ADDON_NAME = "Wayledger"
PLACEHOLDER_ACCOUNT = "YOUR_ACCOUNT"


class ConfigError(Exception):
    """Raised when the config is missing or incomplete."""


@dataclass(frozen=True)
class Config:
    wow_root: Path
    account: str
    output_dir: Path
    addon_source: Path  # addon/Wayledger in the repo (next to wayledger.toml)
    route_file: Path  # agent-written route next to wayledger.toml (docs/route.md)

    @property
    def savedvariables_path(self) -> Path:
        """Account-wide SavedVariables file (the .toc uses ``SavedVariables``, not per character)."""
        return (
            self.wow_root
            / "WTF"
            / "Account"
            / self.account
            / "SavedVariables"
            / f"{ADDON_NAME}.lua"
        )


def find_config(start: Path | None = None) -> Path | None:
    """Look for wayledger.toml in ``start`` (default: CWD) and its parents."""
    start = (start or Path.cwd()).resolve()
    for directory in (start, *start.parents):
        candidate = directory / CONFIG_NAME
        if candidate.is_file():
            return candidate
    return None


def load_config(path: Path | None = None) -> Config:
    if path is None:
        path = find_config()
        if path is None:
            raise ConfigError(
                f"{CONFIG_NAME} not found. Copy wayledger.example.toml to {CONFIG_NAME} and adjust it."
            )
    path = path.resolve()
    try:
        with path.open("rb") as f:
            raw = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(f"cannot read {path}: {e}") from e

    wow = raw.get("wow", {})
    root = wow.get("root")
    account = wow.get("account")
    if not isinstance(root, str) or not root:
        raise ConfigError(f"{path}: [wow] root is missing")
    if not isinstance(account, str) or not account or account == PLACEHOLDER_ACCOUNT:
        raise ConfigError(f"{path}: [wow] account is missing or still the placeholder")

    output = raw.get("output", {}).get("dir", "data")
    output_dir = Path(output)
    if not output_dir.is_absolute():
        output_dir = path.parent / output_dir
    return Config(
        wow_root=Path(root),
        account=account,
        output_dir=output_dir,
        addon_source=path.parent / "addon" / ADDON_NAME,
        route_file=path.parent / "route.toml",
    )
