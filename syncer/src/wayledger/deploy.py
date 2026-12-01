"""Addon deploy: copies ``addon/Wayledger`` into the WoW client.

This is the only code that writes to the WoW folder, and it writes only to
``{wow_root}/Interface/AddOns/Wayledger/`` (see AGENTS.md). It ships the ``.toc``, the files it
lists (also in subfolders such as ``Libs\\...``) and the top-level textures (``.tga``), and removes
managed files there (``.lua``/``.toc``/``.tga``) that the repo no longer has. Anything else in
the target folder is left alone. A listed file may be replaced by generated content: ``Route.lua`` is
rendered from ``route.toml`` (docs/route.md); the repo copy is an empty stub.
"""

from __future__ import annotations

import os
import re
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
    """Paths the .toc loads (non-empty lines that are not ``#`` comments or metadata), POSIX-joined."""
    names = []
    for line in toc_text.splitlines():
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        parts = re.split(r"[\\/]", entry)
        if not all(_is_plain_name(p) for p in parts) or not parts[-1].endswith(SHIPPED_SUFFIXES):
            raise DeployError(
                f"{TOC_NAME}: {entry!r} is not a relative {'/'.join(SHIPPED_SUFFIXES)} file path"
            )
        name = "/".join(parts)
        if name not in names:
            names.append(name)
    return names


def _check_parents(target: Path, name: str) -> None:
    """Refuses to write ``name`` through a symlinked or non-folder parent below ``target``."""
    p = target
    for part in name.split("/")[:-1]:
        p = p / part
        if p.is_symlink():
            raise DeployError(f"{p} is a symlink; refusing to write through it")
        if p.exists() and not p.is_dir():
            raise DeployError(f"{p} exists and is not a folder")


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
        _check_parents(target, name)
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
        found = []
        for dirpath, dirnames, filenames in os.walk(target):
            base = Path(dirpath).relative_to(target)
            for d in dirnames:
                if (Path(dirpath) / d).is_symlink():
                    plan.ignored.append((base / d).as_posix())
            for f in filenames:
                found.append(((base / f).as_posix(), Path(dirpath) / f))
        for name, entry in found:
            if name in shipped:
                continue
            if entry.is_file() and not entry.is_symlink() and entry.suffix in MANAGED_SUFFIXES:
                plan.delete.append(name)
            else:
                plan.ignored.append(name)
        plan.delete.sort()
        plan.ignored.sort()

    plan.unlisted = sorted(
        name
        for p in source.rglob("*")
        if p.is_file()
        and p.suffix in SHIPPED_SUFFIXES
        and (name := p.relative_to(source).as_posix()) not in shipped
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
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(target / name, data)
    for name in plan.delete:
        (target / name).unlink(missing_ok=True)
        p = (target / name).parent
        while p != target and not any(p.iterdir()):
            p.rmdir()
            p = p.parent
