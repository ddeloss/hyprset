"""Loading, staging, and safely writing back the Hyprland Lua config files
this app understands, plus applying changes via hyprctl."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import lua_table as lua

HYPR_DIR = Path(os.path.expanduser('~/.config/hypr'))
CONFIG_DIR = HYPR_DIR / 'config'


class DocBase:
    filename: str

    def __init__(self):
        self.path = CONFIG_DIR / self.filename
        self.text = self.path.read_text()
        self.dirty = False

    def backup(self) -> None:
        bak = self.path.with_name(self.path.name + '.hyprset.bak')
        if not bak.exists():
            shutil.copy2(self.path, bak)

    def save(self) -> None:
        if not self.dirty:
            return
        self.backup()
        self.path.write_text(self.text)
        self.dirty = False

    def discard(self) -> None:
        self.text = self.path.read_text()
        self.dirty = False

    def has_backup(self) -> bool:
        return self.path.with_name(self.path.name + '.hyprset.bak').exists()

    def restore_backup(self) -> bool:
        """Load the pristine `.hyprset.bak` into the in-memory buffer (staged,
        like any other edit — still needs Apply to write back to disk)."""
        bak = self.path.with_name(self.path.name + '.hyprset.bak')
        if not bak.exists():
            return False
        self.text = bak.read_text()
        self.dirty = True
        return True


class ConfigDoc(DocBase):
    """A file whose settings live in a single ``call_name({...})`` call,
    addressed by dotted key path (e.g. ``general.gaps_in``)."""

    def __init__(self, filename: str, call_name: str = 'hl.config'):
        self.filename = filename
        self.call_name = call_name
        super().__init__()

    def _table(self) -> lua.TableNode:
        calls = lua.find_calls(self.text, self.call_name)
        if not calls:
            raise lua.LuaParseError(f'no {self.call_name}(...) call found in {self.path}')
        table = calls[0].first_table
        if table is None:
            raise lua.LuaParseError(f'{self.call_name}(...) in {self.path} has no table argument')
        return table

    def get(self, dotted_path: str, default=None):
        node = self._table().get(dotted_path)
        if not isinstance(node, lua.SCALAR_TYPES):
            return default
        return node.value

    def set(self, dotted_path: str, value) -> None:
        self.text = lua.upsert(self.text, self._table(), dotted_path, value)
        self.dirty = True


class AnimationsDoc(DocBase):
    """animations.lua: a series of ``hl.animation({ leaf = "...", ... })``
    calls, addressed by (leaf, key) instead of a single dotted path."""

    filename = 'animations.lua'

    def _leaf_table(self, leaf: str) -> lua.TableNode:
        for call in lua.find_calls(self.text, 'hl.animation'):
            table = call.first_table
            if table is None:
                continue
            leaf_node = table.get('leaf')
            if leaf_node is not None and leaf_node.value == leaf:
                return table
        raise lua.LuaParseError(f'animation leaf {leaf!r} not found in {self.path}')

    def get(self, leaf: str, key: str, default=None):
        node = self._leaf_table(leaf).get(key)
        if not isinstance(node, lua.SCALAR_TYPES):
            return default
        return node.value

    def set(self, leaf: str, key: str, value) -> None:
        self.text = lua.upsert(self.text, self._leaf_table(leaf), key, value)
        self.dirty = True


class VariablesDoc(DocBase):
    """variables.lua: flat top-level ``NAME = value`` assignments (not a
    table call), so it gets its own tiny line-oriented parser."""

    filename = 'variables.lua'

    def _entries(self) -> dict:
        entries = {}
        for m in re.finditer(r'^(\w+)\s*=\s*', self.text, re.MULTILINE):
            node, _end = lua.parse_value_at(self.text, m.end())
            entries[m.group(1)] = node
        return entries

    def get(self, name: str, default=None, _seen: frozenset = frozenset()):
        node = self._entries().get(name)
        if node is None:
            return default
        if isinstance(node, lua.IdentNode) and node.name not in _seen:
            return self.get(node.name, default, _seen | {name})
        if not isinstance(node, lua.SCALAR_TYPES):
            return default
        return node.value

    def set(self, name: str, value) -> None:
        node = self._entries().get(name)
        if node is None:
            raise lua.LuaParseError(f'{name!r} not found in {self.path}')
        literal = lua.format_value(value)
        self.text = self.text[:node.start] + literal + self.text[node.end:]
        self.dirty = True


class WorkspacesDoc(DocBase):
    """workspaces.lua: a series of ``hl.workspace_rule({...})`` calls, plus
    commented-out template ones the user can enable."""

    filename = 'workspaces.lua'

    def _calls(self):
        return lua.find_calls(self.text, 'hl.workspace_rule')

    def rules(self) -> list:
        rules = []
        for index, call in enumerate(self._calls()):
            table = call.first_table
            if table is None:
                continue
            workspace_node = table.get('workspace')
            monitor_node = table.get('monitor')
            rules.append({
                'index': index,
                'workspace': workspace_node.value if isinstance(workspace_node, lua.SCALAR_TYPES) else None,
                'monitor': monitor_node.name if isinstance(monitor_node, lua.IdentNode) else None,
                'default': bool(table.get('default').value) if isinstance(table.get('default'), lua.BoolNode) else False,
                'persistent': bool(table.get('persistent').value) if isinstance(table.get('persistent'), lua.BoolNode) else False,
            })
        return rules

    def set_flag(self, index: int, key: str, value: bool) -> None:
        calls = self._calls()
        if index >= len(calls):
            raise lua.LuaParseError(f'workspace rule #{index} not found in {self.path}')
        table = calls[index].first_table
        self.text = lua.upsert(self.text, table, key, value)
        self.dirty = True

    def set_monitor(self, index: int, monitor_ident: str) -> None:
        calls = self._calls()
        if index >= len(calls):
            raise lua.LuaParseError(f'workspace rule #{index} not found in {self.path}')
        table = calls[index].first_table
        node = table.get('monitor')
        if not isinstance(node, lua.IdentNode):
            raise lua.LuaParseError('workspace rule has no identifier monitor field')
        self.text = self.text[:node.start] + monitor_ident + self.text[node.end:]
        self.dirty = True

    def commented_templates(self) -> list:
        """Commented-out ``-- hl.workspace_rule(...)`` template lines, parsed
        standalone (the ``-- `` prefix is stripped before parsing) so they can
        be shown disabled with an option to enable them."""
        templates = []
        for m in re.finditer(r'^-- (hl\.workspace_rule\(.*\))\s*$', self.text, re.MULTILINE):
            stripped = m.group(1)
            try:
                paren = stripped.index('(')
                node, _end = lua.parse_value_at(stripped, paren + 1)
            except (ValueError, lua.LuaParseError):
                continue
            if not isinstance(node, lua.TableNode):
                continue
            workspace_node = node.get('workspace')
            monitor_node = node.get('monitor')
            templates.append({
                'line_start': m.start(),
                'line_end': m.end(),
                'workspace': workspace_node.value if isinstance(workspace_node, lua.SCALAR_TYPES) else None,
                'monitor': monitor_node.name if isinstance(monitor_node, lua.IdentNode) else None,
            })
        return templates

    def enable_template(self, line_start: int, line_end: int) -> None:
        line_text = self.text[line_start:line_end]
        uncommented = re.sub(r'^-- ', '', line_text)
        self.text = self.text[:line_start] + uncommented + self.text[line_end:]
        self.dirty = True


_MONITOR_VAR_SLOTS = ('MONITOR1', 'MONITOR2', 'MONITOR3')


class MonitorsDoc(DocBase):
    """monitors.lua: ``hl.monitor({...})`` calls, matched to live monitors by
    resolving their ``output`` field (an identifier from variables.lua, or a
    literal string) — an empty string means "whichever monitor doesn't have
    a more specific block", i.e. a wildcard/catch-all slot.

    Matching every live monitor independently against the blocks would let a
    single wildcard block match *every* connected monitor at once (silently
    aiming edits at the wrong output), so this always resolves the whole set
    of live monitors together: exact identifier/name matches are claimed
    first, then any remaining wildcard blocks are handed to the still-
    unmatched monitors in order, each block used at most once.
    """

    filename = 'monitors.lua'

    def _blocks(self, variables: VariablesDoc):
        blocks = []
        for call in lua.find_calls(self.text, 'hl.monitor'):
            table = call.first_table
            if table is None:
                continue
            output_node = table.get('output')
            if isinstance(output_node, lua.StringNode):
                resolved, ident = output_node.value, None
            elif isinstance(output_node, lua.IdentNode):
                resolved, ident = variables.get(output_node.name, ''), output_node.name
            else:
                continue
            blocks.append((resolved, table, ident))
        return blocks

    def assignment(self, monitor_names: list, variables: VariablesDoc) -> dict:
        """``{monitor_name: TableNode | None}`` — one block per monitor, each
        block claimed by at most one monitor. Recomputed fresh from the
        current text every call, so it's always safe even after an edit."""
        blocks = self._blocks(variables)
        claimed = set()
        result = {}
        for name in monitor_names:
            for i, (resolved, table, _ident) in enumerate(blocks):
                if i not in claimed and resolved == name:
                    result[name] = table
                    claimed.add(i)
                    break
        for name in monitor_names:
            if name in result:
                continue
            for i, (resolved, table, _ident) in enumerate(blocks):
                if i not in claimed and resolved == '':
                    result[name] = table
                    claimed.add(i)
                    break
        for name in monitor_names:
            result.setdefault(name, None)
        return result

    def get_scale(self, monitor_name: str, all_names: list, variables: VariablesDoc, default=None):
        table = self.assignment(all_names, variables).get(monitor_name)
        if table is None:
            return default
        node = table.get('scale')
        return node.value if isinstance(node, lua.StringNode) else default

    def set_scale(self, monitor_name: str, all_names: list, variables: VariablesDoc, scale_str: str) -> None:
        table = self.assignment(all_names, variables).get(monitor_name)
        if table is None:
            raise lua.LuaParseError(f'no hl.monitor block for {monitor_name!r}')
        self.text = lua.upsert(self.text, table, 'scale', scale_str)
        self.dirty = True

    def add_monitor(self, monitor_name: str, variables: VariablesDoc, mode: str, position: str,
                     scale: str) -> str:
        """Wire up a monitor that has no block at all yet: claim a free
        MONITOR1/2/3 slot in variables.lua (pointing it at this monitor's
        real output name) and append a matching hl.monitor({...}) block to
        this file. Returns the variable name claimed, e.g. ``'MONITOR2'``."""
        used_idents = {ident for _resolved, _table, ident in self._blocks(variables) if ident is not None}
        free_var = next((slot for slot in _MONITOR_VAR_SLOTS if slot not in used_idents), None)
        if free_var is None:
            raise lua.LuaParseError('no free MONITOR1/2/3 slot in variables.lua')

        variables.set(free_var, monitor_name)

        block = (
            f'\n\nhl.monitor({{\n'
            f'    output    = {free_var},\n'
            f'    mode      = {lua.format_value(mode)},\n'
            f'    position  = {lua.format_value(position)},\n'
            f'    scale     = {lua.format_value(scale)},\n'
            f'}})\n'
        )
        calls = lua.find_calls(self.text, 'hl.monitor')
        insert_at = calls[-1].end if calls else len(self.text.rstrip())
        self.text = self.text[:insert_at] + block + self.text[insert_at:]
        self.dirty = True
        return free_var


def list_live_monitors() -> list:
    try:
        result = subprocess.run(
            ['hyprctl', 'monitors', '-j'], capture_output=True, text=True, timeout=5, check=False
        )
        if result.returncode != 0:
            return []
        return json.loads(result.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return []


def apply_monitor_live(name: str, mode: str, position: str, scale: str) -> tuple[bool, str]:
    """Apply a monitor config immediately via ``hyprctl eval`` (this Lua config
    engine no longer accepts ``hyprctl keyword`` for monitors). Not persisted
    to disk — purely for the live change-then-confirm-or-revert flow."""
    code = (
        f'hl.monitor({{ output = {lua.format_value(name)}, mode = {lua.format_value(mode)}, '
        f'position = {lua.format_value(position)}, scale = {lua.format_value(scale)} }})'
    )
    try:
        result = subprocess.run(
            ['hyprctl', 'eval', code], capture_output=True, text=True, timeout=5, check=False
        )
        ok = result.returncode == 0
        return ok, (result.stdout + result.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)


def reload_hyprland() -> tuple[bool, str]:
    try:
        result = subprocess.run(
            ['hyprctl', 'reload'], capture_output=True, text=True, timeout=10, check=False
        )
        ok = result.returncode == 0
        return ok, (result.stdout + result.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
