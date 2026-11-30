from pathlib import Path

import pytest

from wayledger import route, savedvars


def write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "route.toml"
    p.write_text(text, encoding="utf-8")
    return p


def test_render_roundtrip(tmp_path):
    p = write(
        tmp_path,
        """
character = "Testchar Example"

[[step]]
zone = "Durotar"
until_level = 48.5
until_quests = [5, 6]
note = 'say "hi" \\ back'

[[step]]
zone = "The Barrens"
until_level = 49
""",
    )
    lua = route.render_lua(route.load_route(p)).decode()
    assert "untilLevel = 49 }" in lua
    assert savedvars.parse(lua)["WayledgerRoute"] == {
        "version": 1,
        "character": "Testchar Example",
        "steps": [
            {
                "zone": "Durotar",
                "untilLevel": 48.5,
                "untilQuests": [5, 6],
                "note": 'say "hi" \\ back',
            },
            {"zone": "The Barrens", "untilLevel": 49},
        ],
    }


OK_STEP = '[[step]]\nzone = "Durotar"\nuntil_level = 10\n'


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('character = "A"\n', "needs at least one [[step]]"),
        (
            'character = "A"\n[[step]]\nzone = "Durotar"\n',
            "step 1: needs until_level or until_quests",
        ),
        (
            'character = "A"\n[[step]]\nzone = "Durotar"\nuntil_level = 0\n',
            "until_level must be a number from 1 to 100",
        ),
        (
            'character = "A"\n[[step]]\nzone = "Durotar"\nuntil_quests = []\n',
            "until_quests must be a list",
        ),
        ('character = "A"\n[[step]]\nzone = "a|b"\nuntil_level = 10\n', "must not contain '|'"),
        ('character = "A"\ncolour = 1\n' + OK_STEP, "unknown key 'colour'"),
        ('character = "A"\n' + OK_STEP + 'zne = "x"\n', "step 1: unknown key 'zne'"),
    ],
)
def test_validation_errors(tmp_path, text, message):
    with pytest.raises(route.RouteError) as e:
        route.load_route(write(tmp_path, text))
    assert message in str(e.value)


def test_unknown_zones():
    r = route.Route(
        character="A",
        title=None,
        steps=tuple(route.Step(z, 10, (), None) for z in ("Feralas", "Tanaris", "Tanaris")),
    )
    assert route.unknown_zones(r, {"feralas"}) == ["Tanaris"]
