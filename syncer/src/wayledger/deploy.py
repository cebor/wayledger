"""Addon deploy: copies ``addon/Wayledger`` into the WoW client.

This is the only code that writes to the WoW folder, and it writes only to
``{wow_root}/Interface/AddOns/Wayledger/`` (see AGENTS.md). It ships the ``.toc`` and the files the
``.toc`` lists, and removes ``.lua``/``.toc`` files there that the repo no longer has. Anything else in
the target folder is left alone. A listed file may be replaced by generated content: ``Route.lua`` is
rendered from ``route.toml`` (docs/route.md); the repo copy is an empty stub.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from wayledger.config import ADDON_NAME

TOC_NAME = f"{ADDON_NAME}.toc"
SHIPPED_SUFFIXES = (".lua",)  # file types the .toc may list
MEDIA_SUFFIXES = (".tga",)  # textures: shipped without a .toc entry
MANAGED_SUFFIXES = (".lua", ".toc", *MEDIA_SUFFIXES)  # file types deploy may delete in the target


class DeployError(Exception):
    """Raised when the source or the target is not safe or not valid to deploy."""


@dataclass
class DeployPlan:
    source: Path
    target: Path
    create_target: bool = False
    new: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    delete: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)  # in the target, not managed by deploy
    unlisted: list[str] = field(default_factory=list)  # in the source, but not in the .toc
    generated: dict[str, bytes] = field(
        default_factory=dict
    )  # name -> content that replaces the source file

    @property
    def has_changes(self) -> bool:
        return bool(self.create_target or self.new or self.changed or self.delete)


def _is_plain_name(name: str) -> bool:
    return (
        name not in ("", ".", "..")
        and "/" not in name
        and "\\" not in name
        and ":" not in name
        and name == name.strip()
    )


def toc_files(toc_text: str) -> list[str]:
    """File names the .toc loads (non-empty lines that are not ``#`` comments or metadata)."""
    names = []
    for line in toc_text.splitlines():
        name = line.strip()
        if not name or name.startswith("#"):
            continue
        if not _is_plain_name(name) or not name.endswith(SHIPPED_SUFFIXES):
            raise DeployError(
                f"{TOC_NAME}: {name!r} is not a plain {'/'.join(SHIPPED_SUFFIXES)} file name"
            )
        if name not in names:
            names.append(name)
    return names


def addons_dir(wow_root: Path) -> Path:
    return wow_root / "Interface" / "AddOns"


def _target_dir(wow_root: Path) -> Path:
    addons = addons_dir(wow_root)
    if not addons.is_dir():
        raise DeployError(f"{addons} not found; is [wow] root the WoW Forever folder?")
    target = addons / ADDON_NAME
    if target.is_symlink():
        raise DeployError(f"{target} is a symlink; refusing to write through it")
    if target.exists() and not target.is_dir():
        raise DeployError(f"{target} exists and is not a folder")
    if target.resolve().parent != addons.resolve():
        raise DeployError(f"{target} resolves outside {addons}")
    return target


def plan_deploy(
    source: Path, wow_root: Path, generated: dict[str, bytes] | None = None
) -> DeployPlan:
    """Compares the source (plus ``generated`` content) with the installed addon. Changes nothing."""
    generated = generated or {}
    toc = source / TOC_NAME
    if not toc.is_file():
        raise DeployError(f"{toc} not found")
    shipped = [TOC_NAME, *toc_files(toc.read_text(encoding="utf-8-sig"))]
    shipped += sorted(
        p.name
        for p in source.iterdir()
        if p.suffix in MEDIA_SUFFIXES and p.is_file() and not p.is_symlink()
    )
    for name in shipped:
        path = source / name
        if not path.is_file() or path.is_symlink():
            raise DeployError(f"{TOC_NAME} lists {name}, but {path} is not a regular file")
    for name in generated:
        if name not in shipped:
            raise DeployError(f"{TOC_NAME} does not list {name}")

    target = _target_dir(wow_root)
    plan = DeployPlan(
        source=source, target=target, create_target=not target.exists(), generated=generated
    )
    for name in shipped:
        installed = target / name
        wanted = generated[name] if name in generated else (source / name).read_bytes()
        if not installed.exists():
            plan.new.append(name)
        elif installed.is_file() and installed.read_bytes() == wanted:
            plan.unchanged.append(name)
        else:
            plan.changed.append(name)

    if target.exists():
        for entry in sorted(target.iterdir(), key=lambda p: p.name):
            if entry.name in shipped:
                continue
            if entry.is_file() and not entry.is_symlink() and entry.suffix in MANAGED_SUFFIXES:
                plan.delete.append(entry.name)
            else:
                plan.ignored.append(entry.name)

    plan.unlisted = sorted(
        p.name
        for p in source.iterdir()
        if p.is_file() and p.suffix in SHIPPED_SUFFIXES and p.name not in shipped
    )
    return plan


def _write_atomic(path: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def apply_deploy(plan: DeployPlan) -> None:
    """Carries out a plan from :func:`plan_deploy`. Writes only inside ``plan.target``."""
    target = plan.target
    if plan.create_target:
        target.mkdir()
    for name in (*plan.new, *plan.changed):
        data = plan.generated[name] if name in plan.generated else (plan.source / name).read_bytes()
        _write_atomic(target / name, data)
    for name in plan.delete:
        (target / name).unlink(missing_ok=True)
