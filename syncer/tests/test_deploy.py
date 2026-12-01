from pathlib import Path

import pytest

from wayledger.cli import main
from wayledger.deploy import DeployError, apply_deploy, plan_deploy, toc_files

TOC = "## Interface: 16001\n## Title: Wayledger\n## Version: 9.9.9\n\nCore.lua\nEvents.lua\n"


@pytest.fixture
def source(tmp_path: Path) -> Path:
    src = tmp_path / "repo" / "addon" / "Wayledger"
    src.mkdir(parents=True)
    (src / "Wayledger.toc").write_text(TOC)
    (src / "Core.lua").write_text("-- core\n")
    (src / "Events.lua").write_text("-- events\n")
    return src


@pytest.fixture
def wow(tmp_path: Path) -> Path:
    root = tmp_path / "wow"
    (root / "Interface" / "AddOns" / "OtherAddon").mkdir(parents=True)
    (root / "Interface" / "AddOns" / "OtherAddon" / "Other.lua").write_text("-- other\n")
    (root / "WTF").mkdir()
    return root


def target(wow: Path) -> Path:
    return wow / "Interface" / "AddOns" / "Wayledger"


def test_fresh_deploy(source, wow):
    plan = plan_deploy(source, wow)
    assert plan.create_target
    assert plan.new == ["Wayledger.toc", "Core.lua", "Events.lua"]
    apply_deploy(plan)
    assert sorted(p.name for p in target(wow).iterdir()) == [
        "Core.lua",
        "Events.lua",
        "Wayledger.toc",
    ]
    assert (target(wow) / "Core.lua").read_text() == "-- core\n"
    again = plan_deploy(source, wow)
    assert not again.has_changes
    assert len(again.unchanged) == 3


def test_update_delete_and_ignore(source, wow):
    apply_deploy(plan_deploy(source, wow))
    (source / "Core.lua").write_text("-- core v2\n")
    (target(wow) / "Probe.lua").write_text("-- old\n")
    (target(wow) / "readme.txt").write_text("keep me\n")
    (target(wow) / "media").mkdir()
    (target(wow) / "media" / "x.blp").write_bytes(b"BLP")

    plan = plan_deploy(source, wow)
    assert plan.changed == ["Core.lua"]
    assert plan.delete == ["Probe.lua"]
    assert plan.ignored == ["media/x.blp", "readme.txt"]
    apply_deploy(plan)
    assert (target(wow) / "Core.lua").read_text() == "-- core v2\n"
    assert not (target(wow) / "Probe.lua").exists()
    assert (target(wow) / "readme.txt").exists()
    assert (target(wow) / "media").is_dir()
    # only the addon folder is touched
    assert (wow / "Interface" / "AddOns" / "OtherAddon" / "Other.lua").read_text() == "-- other\n"
    assert list((wow / "WTF").iterdir()) == []
    assert not list(target(wow).glob(".*.tmp"))


def test_unlisted_source_file_is_not_deployed(source, wow):
    (source / "Scratch.lua").write_text("-- not in toc\n")
    plan = plan_deploy(source, wow)
    assert plan.unlisted == ["Scratch.lua"]
    apply_deploy(plan)
    assert not (target(wow) / "Scratch.lua").exists()


def test_textures_ship_without_toc_entry(source, wow):
    (source / "Logo.tga").write_bytes(b"TGA")
    (source / "Notes.png").write_bytes(b"PNG")
    apply_deploy(plan_deploy(source, wow))
    assert (target(wow) / "Logo.tga").read_bytes() == b"TGA"
    assert not (target(wow) / "Notes.png").exists()

    (source / "Logo.tga").unlink()
    plan = plan_deploy(source, wow)
    assert plan.delete == ["Logo.tga"]
    apply_deploy(plan)
    assert not (target(wow) / "Logo.tga").exists()


@pytest.mark.parametrize(
    "line",
    [
        "../Evil.lua",
        "Libs\\..\\Evil.lua",
        "\\Core.lua",
        "Libs\\\\Core.lua",
        "C:\\x.lua",
        "Core.xml",
        "..",
    ],
)
def test_toc_rejects_unsafe_names(line):
    with pytest.raises(DeployError, match="relative"):
        toc_files(f"## Title: x\n{line}\n")


def test_toc_accepts_subfolder_paths():
    assert toc_files("## T: x\nLibs\\LibStub\\LibStub.lua\nLibs/A/B.lua\n") == [
        "Libs/LibStub/LibStub.lua",
        "Libs/A/B.lua",
    ]


def test_nested_files(source, wow):
    (source / "Wayledger.toc").write_text(TOC + "Libs\\L\\L.lua\n")
    (source / "Libs" / "L").mkdir(parents=True)
    (source / "Libs" / "L" / "L.lua").write_text("-- lib\n")
    apply_deploy(plan_deploy(source, wow))
    assert (target(wow) / "Libs" / "L" / "L.lua").read_text() == "-- lib\n"

    (source / "Wayledger.toc").write_text(TOC)
    (source / "Libs" / "L" / "L.lua").unlink()
    plan = plan_deploy(source, wow)
    assert plan.delete == ["Libs/L/L.lua"]
    apply_deploy(plan)
    assert not (target(wow) / "Libs").exists()


def test_symlinked_subfolder_is_refused(source, wow, tmp_path):
    (source / "Wayledger.toc").write_text(TOC + "Libs\\L\\L.lua\n")
    (source / "Libs" / "L").mkdir(parents=True)
    (source / "Libs" / "L" / "L.lua").write_text("-- lib\n")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    target(wow).mkdir()
    (target(wow) / "Libs").symlink_to(elsewhere, target_is_directory=True)
    with pytest.raises(DeployError, match="symlink"):
        plan_deploy(source, wow)
    assert list(elsewhere.iterdir()) == []


def test_toc_ignores_comments_and_metadata():
    assert toc_files("## Interface: 1\n# comment\n\n Core.lua \nCore.lua\n") == ["Core.lua"]


def test_missing_listed_file(source, wow):
    (source / "Events.lua").unlink()
    with pytest.raises(DeployError, match="Events.lua"):
        plan_deploy(source, wow)


def test_not_a_wow_folder(source, tmp_path):
    with pytest.raises(DeployError, match="AddOns"):
        plan_deploy(source, tmp_path / "nowhere")


def test_symlinked_target_is_refused(source, wow, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    target(wow).symlink_to(elsewhere, target_is_directory=True)
    with pytest.raises(DeployError, match="symlink"):
        plan_deploy(source, wow)
    assert list(elsewhere.iterdir()) == []


def write_config(tmp_path: Path, wow: Path) -> Path:
    config = tmp_path / "repo" / "wayledger.toml"
    config.write_text(f'[wow]\nroot = "{wow}"\naccount = "TESTACCOUNT"\n')
    return config


def test_cli_dry_run_changes_nothing(source, wow, tmp_path, capsys):
    config = write_config(tmp_path, wow)
    assert main(["deploy", "--config", str(config), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "new     Core.lua" in out
    assert "Dry run" in out
    assert not target(wow).exists()


def test_cli_deploy(source, wow, tmp_path, capsys):
    config = write_config(tmp_path, wow)
    assert main(["deploy", "--config", str(config)]) == 0
    assert "Restart the game" in capsys.readouterr().out
    (source / "Core.lua").write_text("-- core v2\n")
    assert main(["deploy", "--config", str(config)]) == 0
    assert "/reload in game" in capsys.readouterr().out
    assert main(["deploy", "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "route: none" in out
    assert "Already up to date." in out


def test_cli_error(source, tmp_path, capsys):
    config = write_config(tmp_path, tmp_path / "nowhere")
    assert main(["deploy", "--config", str(config)]) == 1
    assert "error:" in capsys.readouterr().err


def add_route_stub(source: Path) -> None:
    (source / "Wayledger.toc").write_text(TOC + "Route.lua\n")
    (source / "Route.lua").write_text("-- stub\n")


def test_generated_file_replaces_source(source, wow):
    add_route_stub(source)
    apply_deploy(plan_deploy(source, wow, {"Route.lua": b"X"}))
    assert (target(wow) / "Route.lua").read_bytes() == b"X"
    assert not plan_deploy(source, wow, {"Route.lua": b"X"}).has_changes
    assert plan_deploy(source, wow).changed == ["Route.lua"]


def test_generated_file_must_be_listed(source, wow):
    with pytest.raises(DeployError, match="does not list Route.lua"):
        plan_deploy(source, wow, {"Route.lua": b"X"})


def test_cli_deploy_route(source, wow, tmp_path, capsys):
    add_route_stub(source)
    config = write_config(tmp_path, wow)
    (tmp_path / "repo" / "route.toml").write_text(
        'character = "Testchar Example"\n[[step]]\nzone = "Durotar"\nuntil_level = 10\n'
    )
    assert main(["deploy", "--config", str(config)]) == 0
    assert "route: Testchar Example, 1 steps" in capsys.readouterr().out
    assert (target(wow) / "Route.lua").read_text().startswith("-- Generated by")


def test_cli_deploy_invalid_route(source, wow, tmp_path, capsys):
    add_route_stub(source)
    config = write_config(tmp_path, wow)
    (tmp_path / "repo" / "route.toml").write_text('character = "Testchar Example"\n')
    assert main(["deploy", "--config", str(config)]) == 1
    assert "needs at least one [[step]]" in capsys.readouterr().err
    assert not target(wow).exists()
