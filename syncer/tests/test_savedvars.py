import pytest

from wayledger import savedvars
from wayledger.savedvars import SavedVarsParseError, parse


def test_scalars():
    result = parse('A = 1\nB = -2.5\nC = "x"\nD = true\nE = false\nF = nil\nG = 0x1F\nH = 1e3')
    assert result == {
        "A": 1,
        "B": -2.5,
        "C": "x",
        "D": True,
        "E": False,
        "F": None,
        "G": 31,
        "H": 1000.0,
    }


def test_string_escapes_and_utf8():
    result = parse(r'S = "a\"b\\c\nd\t\65\195\164" T = ' + "'it\\'s' U = \"Grün\"")
    assert result["S"] == 'a"b\\c\nd\tAä'
    assert result["T"] == "it's"
    assert result["U"] == "Grün"


def test_invalid_utf8_is_replaced_not_guessed():
    assert parse(r'S = "\255"')["S"] == "�"


def test_wow_style_list_with_comments():
    text = 'L = {\n\t"a", -- [1]\n\t"b", -- [2]\n}\n'
    assert parse(text) == {"L": ["a", "b"]}


def test_explicit_numeric_keys_become_list():
    assert parse('L = { [1] = "a", [2] = "b" }')["L"] == ["a", "b"]


def test_sparse_or_mixed_keys_become_dict():
    assert parse('T = { [1] = "a", [3] = "c" }')["T"] == {1: "a", 3: "c"}
    assert parse('T = { "a", x = 1 }')["T"] == {1: "a", "x": 1}


def test_nested_tables_and_separators():
    result = parse('T = { a = { b = { 1; 2 } }, ["c d"] = {}, }')
    assert result == {"T": {"a": {"b": [1, 2]}, "c d": {}}}


def test_nil_values_are_dropped_like_lua():
    assert parse("T = { a = nil, b = 1 }")["T"] == {"b": 1}


def test_bom_and_block_comment():
    assert parse("﻿--[[ header ]]\nA = 1") == {"A": 1}


@pytest.mark.parametrize(
    "text",
    [
        'os.execute("rm -rf /")',
        'A = os.execute("x")',
        "A = print",
        "A = function() end",
        "A = 1 + 2",
        "A = {",
        'A = "unterminated',
        "A = [[long]]",
        'A = "\\q"',
        "A = 1x",
        "true = 1",
    ],
)
def test_rejects_non_data(text):
    with pytest.raises(SavedVarsParseError):
        parse(text)


def test_error_has_position():
    with pytest.raises(SavedVarsParseError) as info:
        parse("A = 1\nB = oops")
    assert info.value.line == 2
    assert info.value.column == 5


def test_depth_limit(monkeypatch):
    monkeypatch.setattr(savedvars, "MAX_DEPTH", 3)
    assert parse("A = {{{}}}") == {"A": [[{}]]}
    with pytest.raises(SavedVarsParseError):
        parse("A = {{{{}}}}")


def test_load_reads_file(tmp_path):
    path = tmp_path / "Wayledger.lua"
    path.write_bytes('\nWayledgerDB = {\n\t["x"] = "\xc3\xa4",\n}\n'.encode("latin-1"))
    assert savedvars.load(path) == {"WayledgerDB": {"x": "ä"}}
