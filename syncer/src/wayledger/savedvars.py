"""Safe parser for WoW SavedVariables files.

SavedVariables are untrusted input. This module understands only the data subset of Lua that
WoW writes (assignments of literals and table constructors) and never executes anything.

Lua tables become ``list`` when their keys are exactly 1..n, otherwise ``dict``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

MAX_FILE_SIZE = 64 * 1024 * 1024
MAX_DEPTH = 64

_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMBER_RE = re.compile(
    r"0[xX][0-9a-fA-F]+"
    r"|(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
)
_DECIMAL_ESCAPE_RE = re.compile(r"[0-9]{1,3}")
_ASSIGN_RE = re.compile(r"\s*=(?!=)")
_SIMPLE_ESCAPES = {
    "n": b"\n",
    "t": b"\t",
    "r": b"\r",
    "a": b"\a",
    "b": b"\b",
    "f": b"\f",
    "v": b"\v",
    "\\": b"\\",
    '"': b'"',
    "'": b"'",
    "\n": b"\n",
}
_KEYWORDS = {"true": True, "false": False, "nil": None}


class SavedVarsParseError(ValueError):
    """Raised when the input is not valid SavedVariables data."""

    def __init__(self, message: str, line: int, column: int) -> None:
        super().__init__(f"{message} (line {line}, column {column})")
        self.line = line
        self.column = column


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0
        self.depth = 0

    # --- helpers -----------------------------------------------------------------------------

    def error(self, message: str, pos: int | None = None) -> SavedVarsParseError:
        pos = self.pos if pos is None else pos
        line = self.text.count("\n", 0, pos) + 1
        column = pos - (self.text.rfind("\n", 0, pos) + 1) + 1
        return SavedVarsParseError(message, line, column)

    def skip_space(self) -> None:
        text = self.text
        while self.pos < len(text):
            ch = text[self.pos]
            if ch in " \t\r\n\f\v":
                self.pos += 1
            elif text.startswith("--", self.pos):
                if text.startswith("--[[", self.pos):
                    end = text.find("]]", self.pos + 4)
                    if end < 0:
                        raise self.error("unterminated block comment")
                    self.pos = end + 2
                else:
                    end = text.find("\n", self.pos)
                    self.pos = len(text) if end < 0 else end + 1
            else:
                break

    def peek(self) -> str:
        self.skip_space()
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def expect(self, ch: str) -> None:
        if self.peek() != ch:
            found = self.text[self.pos] if self.pos < len(self.text) else "end of input"
            raise self.error(f"expected {ch!r}, found {found!r}")
        self.pos += 1

    def name(self) -> str:
        self.skip_space()
        m = _NAME_RE.match(self.text, self.pos)
        if not m:
            raise self.error("expected a name")
        self.pos = m.end()
        return m.group()

    # --- grammar -----------------------------------------------------------------------------

    def file(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        while self.peek():
            start = self.pos
            name = self.name()
            if name in _KEYWORDS:
                raise self.error(f"unexpected keyword {name!r}", start)
            self.expect("=")
            result[name] = self.value()
            if self.peek() == ";":
                self.pos += 1
        return result

    def value(self) -> Any:
        ch = self.peek()
        if ch == "{":
            return self.table()
        if ch in "\"'":
            return self.string()
        if ch == "-" or ch == "." or ch.isdigit():
            return self.number()
        if ch == "[" and self.text.startswith(("[[", "[="), self.pos):
            raise self.error("long strings are not supported")
        start = self.pos
        m = _NAME_RE.match(self.text, self.pos)
        if m and m.group() in _KEYWORDS:
            self.pos = m.end()
            return _KEYWORDS[m.group()]
        if m and m.group() in ("inf", "nan"):
            raise self.error(f"unsupported value {m.group()!r}", start)
        raise self.error("expected a value (only literals and tables are allowed)", start)

    def number(self) -> int | float:
        start = self.pos
        negative = self.text[self.pos] == "-"
        if negative:
            self.pos += 1
            self.skip_space()
        m = _NUMBER_RE.match(self.text, self.pos)
        if not m:
            raise self.error("malformed number", start)
        self.pos = m.end()
        token = m.group()
        if _NAME_RE.match(self.text, self.pos):
            raise self.error("malformed number", start)
        if token[:2] in ("0x", "0X"):
            number: int | float = int(token, 16)
        elif any(c in token for c in ".eE"):
            number = float(token)
        else:
            number = int(token)
        return -number if negative else number

    def string(self) -> str:
        text = self.text
        start = self.pos
        quote = text[self.pos]
        self.pos += 1
        out = bytearray()
        while True:
            if self.pos >= len(text):
                raise self.error("unterminated string", start)
            ch = text[self.pos]
            if ch == quote:
                self.pos += 1
                break
            if ch == "\n":
                raise self.error("unterminated string", start)
            if ch != "\\":
                out += ch.encode("utf-8", "surrogateescape")
                self.pos += 1
                continue
            self.pos += 1
            esc = text[self.pos] if self.pos < len(text) else ""
            if esc in _SIMPLE_ESCAPES:
                out += _SIMPLE_ESCAPES[esc]
                self.pos += 1
            elif esc == "\r":
                out += b"\n"
                self.pos += 2 if text.startswith("\r\n", self.pos) else 1
            elif esc.isdigit():
                m = _DECIMAL_ESCAPE_RE.match(text, self.pos)
                assert m is not None
                code = int(m.group())
                if code > 255:
                    raise self.error("decimal escape too large", self.pos - 1)
                out.append(code)
                self.pos = m.end()
            else:
                raise self.error(f"invalid escape sequence \\{esc}", self.pos - 1)
        # Lua strings are bytes. WoW text is UTF-8; anything else is replaced, never guessed.
        return out.decode("utf-8", "replace")

    def table(self) -> list[Any] | dict[Any, Any]:
        start = self.pos
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise self.error(f"tables nested deeper than {MAX_DEPTH}", start)
        self.expect("{")
        entries: dict[Any, Any] = {}
        next_index = 1
        while self.peek() != "}":
            if not self.peek():
                raise self.error("unterminated table", start)
            key_pos = self.pos
            if self.peek() == "[":
                self.pos += 1
                key = self.value()
                self.expect("]")
                self.expect("=")
                if key is None:
                    raise self.error("table key is nil", key_pos)
                if isinstance(key, float) and key.is_integer():
                    key = int(key)
                entries[key] = self.value()
            elif self._at_name_assignment():
                key = self.name()
                self.expect("=")
                entries[key] = self.value()
            else:
                entries[next_index] = self.value()
                next_index += 1
            if self.peek() in (",", ";"):
                self.pos += 1
            elif self.peek() != "}":
                raise self.error("expected ',' or '}' in table")
        self.pos += 1
        self.depth -= 1
        return _to_python(entries)

    def _at_name_assignment(self) -> bool:
        self.skip_space()
        m = _NAME_RE.match(self.text, self.pos)
        if not m or m.group() in _KEYWORDS:
            return False
        return _ASSIGN_RE.match(self.text, m.end()) is not None


def _to_python(entries: dict[Any, Any]) -> list[Any] | dict[Any, Any]:
    # Lua drops nil values, so a list only exists if keys are exactly 1..n.
    entries = {k: v for k, v in entries.items() if v is not None}
    n = len(entries)
    if n and all(type(k) is int for k in entries) and set(entries) == set(range(1, n + 1)):
        return [entries[i] for i in range(1, n + 1)]
    if not entries:
        return {}
    return entries


def parse(text: str) -> dict[str, Any]:
    """Parse SavedVariables text into a dict of global name -> value."""
    if len(text) > MAX_FILE_SIZE:
        raise SavedVarsParseError("input too large", 1, 1)
    text = text.removeprefix("\ufeff")
    return _Parser(text).file()


def load(path: str | Path) -> dict[str, Any]:
    """Read and parse a SavedVariables file. Never writes to it."""
    path = Path(path)
    size = path.stat().st_size
    if size > MAX_FILE_SIZE:
        raise SavedVarsParseError(f"file too large ({size} bytes)", 1, 1)
    raw = path.read_bytes()
    # surrogateescape keeps non-UTF-8 bytes intact until string decoding handles them.
    return parse(raw.decode("utf-8", "surrogateescape"))
