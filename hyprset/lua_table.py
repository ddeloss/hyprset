"""Minimal Lua table-literal parser with source spans.

Parses just enough of the Lua subset used in CachyOS's Hyprland config files
(``hl.config({...})``, ``hl.animation({...})``, etc.) to read and precisely
rewrite individual values while leaving the rest of the source untouched
byte-for-byte. This is not a general Lua parser: it only understands table
constructors, bare-identifier keys, and scalar/identifier/table values.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional, Union


class LuaParseError(Exception):
    pass


@dataclass
class NumberNode:
    value: float
    start: int
    end: int


@dataclass
class StringNode:
    value: str
    start: int
    end: int


@dataclass
class BoolNode:
    value: bool
    start: int
    end: int


@dataclass
class IdentNode:
    name: str
    start: int
    end: int

    value = property(lambda self: self.name)


@dataclass
class ConcatNode:
    """A Lua ``..`` concatenation chain, e.g. ``mainMod .. " + Q"``."""
    parts: list
    start: int
    end: int


@dataclass
class CallNode:
    """An opaque function-call expression, e.g. ``hl.dsp.window.close()``.

    Never parsed further or edited — only ever shown as raw source text via
    :func:`resolve`."""
    start: int
    end: int


@dataclass
class FunctionNode:
    """An opaque ``function(...) ... end`` expression. Never parsed further."""
    start: int
    end: int


@dataclass
class TableNode:
    entries: list = field(default_factory=list)  # list[tuple[Optional[str], ValueNode]]
    start: int = 0
    end: int = 0  # position just past the closing '}'

    def get(self, dotted_path: str) -> Optional["ValueNode"]:
        node: ValueNode = self
        for part in dotted_path.split('.'):
            if not isinstance(node, TableNode):
                return None
            found = None
            for key, value in node.entries:
                if key == part:
                    found = value
                    break
            if found is None:
                return None
            node = found
        return node

    def last_entry_end(self) -> Optional[int]:
        if not self.entries:
            return None
        return self.entries[-1][1].end


ValueNode = Union[NumberNode, StringNode, BoolNode, IdentNode, TableNode,
                  ConcatNode, CallNode, FunctionNode]

SCALAR_TYPES = (NumberNode, StringNode, BoolNode)

_IDENT_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
_NUMBER_RE = re.compile(r'-?\d+\.?\d*')
_BLOCK_OPENERS = {'function', 'if', 'for', 'while'}


class _Parser:
    def __init__(self, text: str):
        self.text = text
        self.n = len(text)

    def skip_trivia(self, pos: int) -> int:
        text = self.text
        while pos < self.n:
            c = text[pos]
            if c.isspace():
                pos += 1
            elif text.startswith('--[[', pos):
                end = text.find(']]', pos + 4)
                pos = self.n if end == -1 else end + 2
            elif text.startswith('--', pos):
                nl = text.find('\n', pos)
                pos = self.n if nl == -1 else nl
            else:
                break
        return pos

    def parse_value(self, pos: int):
        """Parse one value, including a ``..`` concatenation chain if present."""
        node, pos = self.parse_primary(pos)
        parts = [node]
        while True:
            after = self.skip_trivia(pos)
            if not self.text.startswith('..', after):
                break
            pos = self.skip_trivia(after + 2)
            next_node, pos = self.parse_primary(pos)
            parts.append(next_node)
        if len(parts) == 1:
            return parts[0], pos
        return ConcatNode(parts, parts[0].start, parts[-1].end), pos

    def parse_primary(self, pos: int):
        pos = self.skip_trivia(pos)
        if pos >= self.n:
            raise LuaParseError(f'unexpected end of input at {pos}')
        c = self.text[pos]
        if c == '{':
            return self.parse_table(pos)
        if c in ('"', "'"):
            return self.parse_string(pos)
        if c == '-' or c.isdigit():
            m = _NUMBER_RE.match(self.text, pos)
            if m:
                return NumberNode(float(m.group()), pos, m.end()), m.end()
        m = _IDENT_RE.match(self.text, pos)
        if m:
            name = m.group()
            if name == 'true':
                return BoolNode(True, pos, m.end()), m.end()
            if name == 'false':
                return BoolNode(False, pos, m.end()), m.end()
            if name == 'function':
                return self.parse_function(pos)
            end = m.end()
            while self.text[end:end + 1] == '.':
                m2 = _IDENT_RE.match(self.text, end + 1)
                if not m2:
                    break
                end = m2.end()
            after = self.skip_trivia(end)
            if after < self.n and self.text[after] == '(':
                return self.parse_call_expr(pos, after)
            return IdentNode(name, pos, m.end()), m.end()
        raise LuaParseError(f'unexpected character {c!r} at {pos}')

    def parse_call_expr(self, start: int, paren_pos: int):
        """Skip an opaque ``name(...)`` call, balancing parens and strings."""
        pos = paren_pos + 1
        depth = 1
        while pos < self.n and depth > 0:
            c = self.text[pos]
            if c in ('"', "'"):
                _, pos = self.parse_string(pos)
                continue
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
            pos += 1
        if depth != 0:
            raise LuaParseError(f'unterminated call starting at {start}')
        return CallNode(start, pos), pos

    def parse_function(self, start: int):
        """Skip an opaque ``function(...) ... end`` block by counting
        function/if/for/while openers against ``end`` closers."""
        pos = start
        depth = 0
        while pos < self.n:
            c = self.text[pos]
            if c in ('"', "'"):
                _, pos = self.parse_string(pos)
                continue
            if self.text.startswith('--', pos):
                pos = self.skip_trivia(pos)
                continue
            m = _IDENT_RE.match(self.text, pos)
            if m:
                word = m.group()
                pos = m.end()
                if word in _BLOCK_OPENERS:
                    depth += 1
                elif word == 'end':
                    depth -= 1
                    if depth == 0:
                        return FunctionNode(start, pos), pos
                continue
            pos += 1
        raise LuaParseError(f'unterminated function starting at {start}')

    def parse_string(self, pos: int):
        quote = self.text[pos]
        i = pos + 1
        chars = []
        while i < self.n and self.text[i] != quote:
            if self.text[i] == '\\' and i + 1 < self.n:
                chars.append(self.text[i + 1])
                i += 2
            else:
                chars.append(self.text[i])
                i += 1
        if i >= self.n:
            raise LuaParseError(f'unterminated string starting at {pos}')
        end = i + 1
        return StringNode(''.join(chars), pos, end), end

    def parse_table(self, pos: int):
        start = pos
        pos += 1
        entries = []
        pos = self.skip_trivia(pos)
        while pos < self.n and self.text[pos] != '}':
            key = None
            save = pos
            m = _IDENT_RE.match(self.text, pos)
            if m:
                after_ident = self.skip_trivia(m.end())
                if after_ident < self.n and self.text[after_ident] == '=':
                    key = m.group()
                    pos = self.skip_trivia(after_ident + 1)
                else:
                    pos = save
            value, pos = self.parse_value(pos)
            entries.append((key, value))
            pos = self.skip_trivia(pos)
            if pos < self.n and self.text[pos] == ',':
                pos = self.skip_trivia(pos + 1)
        if pos >= self.n:
            raise LuaParseError(f'unterminated table starting at {start}')
        end = pos + 1
        return TableNode(entries, start, end), end

    def parse_arglist(self, pos: int):
        """``pos`` must be at '('. Returns (args, pos_after_closing_paren)."""
        pos = self.skip_trivia(pos + 1)
        args = []
        if pos < self.n and self.text[pos] == ')':
            return args, pos + 1
        while True:
            value, pos = self.parse_value(pos)
            args.append(value)
            pos = self.skip_trivia(pos)
            if pos < self.n and self.text[pos] == ',':
                pos = self.skip_trivia(pos + 1)
                continue
            break
        if pos >= self.n or self.text[pos] != ')':
            raise LuaParseError(f"expected ')' at {pos}")
        return args, pos + 1


@dataclass
class Call:
    fn_name: str
    args: list
    start: int
    end: int

    @property
    def first_table(self) -> Optional[TableNode]:
        for arg in self.args:
            if isinstance(arg, TableNode):
                return arg
        return None


def _is_line_commented(text: str, pos: int) -> bool:
    line_start = text.rfind('\n', 0, pos) + 1
    return text.find('--', line_start, pos) != -1


def find_calls(text: str, fn_name: str) -> list:
    """Find all *uncommented* calls to ``fn_name(...)`` in ``text`` and parse
    their arguments. A match preceded by ``--`` earlier on the same line is
    treated as commented-out source and skipped."""
    pattern = re.compile(re.escape(fn_name) + r'\s*\(')
    parser = _Parser(text)
    calls = []
    for m in pattern.finditer(text):
        if _is_line_commented(text, m.start()):
            continue
        paren_pos = m.end() - 1
        args, end = parser.parse_arglist(paren_pos)
        calls.append(Call(fn_name, args, m.start(), end))
    return calls


def parse_value_at(text: str, pos: int):
    """Parse a single value starting at ``pos`` (skipping leading trivia).
    Returns ``(node, end_pos)``."""
    return _Parser(text).parse_value(pos)


def resolve(node, symbols: dict, text: Optional[str] = None):
    """Best-effort human-readable value for display purposes: resolves
    identifiers through ``symbols``, joins concatenations, and falls back to
    raw source text for opaque call/function nodes (requires ``text``)."""
    if isinstance(node, BoolNode):
        return 'true' if node.value else 'false'
    if isinstance(node, (NumberNode, StringNode)):
        return node.value
    if isinstance(node, IdentNode):
        return symbols.get(node.name, node.name)
    if isinstance(node, ConcatNode):
        return ''.join(str(resolve(part, symbols, text)) for part in node.parts)
    if isinstance(node, TableNode) and len(node.entries) == 1:
        return resolve(node.entries[0][1], symbols, text)
    if isinstance(node, (CallNode, FunctionNode)) and text is not None:
        return text[node.start:node.end]
    return None


def format_value(value) -> str:
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        if float(value).is_integer():
            return str(int(value))
        text = f'{value:.4f}'.rstrip('0').rstrip('.')
        return text
    if isinstance(value, str):
        return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'
    raise TypeError(f'cannot format {value!r} as a Lua literal')


def _line_indent(text: str, pos: int) -> str:
    line_start = text.rfind('\n', 0, pos) + 1
    i = line_start
    while i < len(text) and text[i] in ' \t':
        i += 1
    return text[line_start:i]


def set_scalar(text: str, table: TableNode, dotted_path: str, new_value) -> str:
    """Replace an existing scalar's source span in place."""
    node = table.get(dotted_path)
    if not isinstance(node, SCALAR_TYPES):
        raise LuaParseError(f'path {dotted_path!r} not found or not a scalar')
    literal = format_value(new_value)
    return text[:node.start] + literal + text[node.end:]


def upsert(text: str, table: TableNode, dotted_path: str, new_value) -> str:
    """Set an existing scalar, or insert a new key (creating intermediate
    tables as needed) just before the closing brace of its deepest existing
    parent table."""
    parts = dotted_path.split('.')
    node: ValueNode = table
    for i, part in enumerate(parts):
        found = None
        if isinstance(node, TableNode):
            for key, value in node.entries:
                if key == part:
                    found = value
                    break
        if found is None:
            if not isinstance(node, TableNode):
                raise LuaParseError(f'{".".join(parts[:i])!r} is not a table')
            remaining = parts[i:]
            literal = format_value(new_value)
            for part_name in reversed(remaining[1:]):
                literal = f'{part_name} = {literal}'
                literal = '{ ' + literal + ' }'
            new_entry = f'{remaining[0]} = {literal}'
            indent = _line_indent(text, node.start) + '    '
            last_end = node.last_entry_end()
            if last_end is not None:
                insert_at = last_end
                insertion = f',\n{indent}{new_entry}'
            else:
                insert_at = node.start + 1
                insertion = f'\n{indent}{new_entry},'
            return text[:insert_at] + insertion + text[insert_at:]
        if i == len(parts) - 1:
            return set_scalar(text, table, dotted_path, new_value)
        node = found
    raise LuaParseError(f'unreachable: {dotted_path}')
