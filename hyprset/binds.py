"""binds.lua: parsing, human-readable prettification, and safe editing of a
curated subset of Hyprland keybinds. Loop-generated and mouse-button binds are
listed but never made editable — their key expressions aren't discrete lines."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from . import lua_table as lua
from .config_files import DocBase, VariablesDoc

_LOCAL_STRING_RE = re.compile(r'^local\s+(\w+)\s*=\s*"([^"]*)"', re.MULTILINE)
_SECTION_RE = re.compile(r'^---- (.+?) ----$', re.MULTILINE)

_APP_LABELS = {
    'TERMINAL': 'Launch terminal',
    'BROWSER': 'Launch browser',
    'EDITOR': 'Launch editor',
    'CALCULATOR': 'Launch calculator',
    'FILE_MANAGER': 'Launch file manager',
}

_DISPATCHER_LABELS = {
    'hl.dsp.window.close': 'Close window',
    'hl.dsp.window.cycle_next': 'Cycle to next window',
    'hl.dsp.window.drag': 'Drag window with mouse',
    'hl.dsp.window.resize': 'Resize window with mouse',
    'hl.dsp.workspace.toggle_special': 'Toggle scratchpad workspace',
    'hl.dsp.window.float': 'Toggle floating',
}

# Curated "common" actions get an editable key-combo field; matched against
# the already-prettified action label since that's a stable, readable signal.
_CURATED_MATCHERS = {
    'terminal': lambda a: a == 'Launch terminal',
    'file_manager': lambda a: a == 'Launch file manager',
    'browser': lambda a: a == 'Launch browser',
    'editor': lambda a: a == 'Launch editor',
    'calculator': lambda a: a == 'Launch calculator',
    'close_window': lambda a: a == 'Close window',
    'fullscreen': lambda a: a in ('Toggle fullscreen', 'Maximize window'),
    'toggle_float': lambda a: a == 'Toggle floating',
    'screenshot_region': lambda a: a == 'Run: noctalia msg screenshot-region',
    'screenshot_fullscreen': lambda a: a == 'Run: noctalia msg screenshot-fullscreen',
    'lock_screen': lambda a: a == 'Run: noctalia msg session lock',
    'clipboard': lambda a: a == 'Run: noctalia msg panel-toggle clipboard',
}

_MOD_ORDER = ['SUPER', 'CONTROL', 'ALT', 'SHIFT']


@dataclass
class BindInfo:
    index: int
    section: str
    key_display: str
    action_display: str
    editable: bool
    curated_id: Optional[str]


def _fn_path(call_node: lua.CallNode, text: str) -> str:
    m = re.match(r'[A-Za-z_][\w.]*', text[call_node.start:call_node.end])
    return m.group(0) if m else ''


def _call_arg_node(call_node: lua.CallNode, text: str):
    paren = text.index('(', call_node.start, call_node.end)
    inner_start, inner_end = paren + 1, call_node.end - 1
    if inner_start >= inner_end:
        return None
    node, _end = lua.parse_value_at(text, inner_start)
    return node


def _find_app_ident(node) -> Optional[str]:
    if isinstance(node, lua.IdentNode):
        return node.name if node.name in _APP_LABELS else None
    if isinstance(node, lua.ConcatNode):
        for part in node.parts:
            found = _find_app_ident(part)
            if found:
                return found
    return None


def _describe_action(node, text: str, symbols: dict) -> str:
    if node is None:
        return ''
    if isinstance(node, lua.FunctionNode):
        return text[node.start:node.end]
    if not isinstance(node, lua.CallNode):
        resolved = lua.resolve(node, symbols, text)
        return str(resolved) if resolved is not None else text[node.start:node.end]

    fn_path = _fn_path(node, text)
    arg_node = _call_arg_node(node, text)

    if fn_path == 'hl.dsp.exec_cmd':
        app = _find_app_ident(arg_node)
        if app:
            return _APP_LABELS[app]
        resolved = lua.resolve(arg_node, symbols, text) if arg_node is not None else None
        return f'Run: {resolved}' if resolved is not None else 'Run command'

    if fn_path == 'hl.dsp.window.fullscreen':
        resolved = lua.resolve(arg_node, symbols, text) if arg_node is not None else None
        return 'Maximize window' if resolved == 1.0 else 'Toggle fullscreen'

    if fn_path in _DISPATCHER_LABELS:
        return _DISPATCHER_LABELS[fn_path]

    if arg_node is not None:
        resolved = lua.resolve(arg_node, symbols, text)
        if resolved is not None:
            label = fn_path.replace('hl.dsp.', '').replace('.', ' ').replace('_', ' ').capitalize()
            return f'{label}: {resolved}'
    return text[node.start:node.end]


def _is_simple_key(node) -> bool:
    if isinstance(node, lua.StringNode):
        return True
    if isinstance(node, lua.ConcatNode):
        return not any(isinstance(p, lua.IdentNode) and p.name in ('key', 'i') for p in node.parts)
    return False


def _section_marks(text: str):
    return [(m.start(), m.group(1)) for m in _SECTION_RE.finditer(text)]


def _section_for(pos: int, marks) -> str:
    section = 'Other'
    for mark_pos, title in marks:
        if mark_pos <= pos:
            section = title
        else:
            break
    return section


def format_key_display(mods: list, key: str) -> str:
    """Human display form matching what ``resolve()`` produces for existing
    binds, e.g. ``SUPER + Q`` — used to detect collisions with a new combo."""
    return ' + '.join([m for m in _MOD_ORDER if m in mods] + [key])


def format_key_combo(mods: list, key: str) -> str:
    """Render a new key expression matching the file's existing style: reuse
    the ``mainMod`` local when SUPER is included, else a plain literal."""
    mods_sorted = [m for m in _MOD_ORDER if m in mods]
    if 'SUPER' in mods_sorted:
        rest = mods_sorted[1:] + [key]
        return 'mainMod .. " + ' + ' + '.join(rest) + '"'
    return '"' + ' + '.join(mods_sorted + [key]) + '"'


class BindsDoc(DocBase):
    filename = 'binds.lua'

    def _symbols(self, variables: VariablesDoc) -> dict:
        symbols = dict(_LOCAL_STRING_RE.findall(self.text))
        for name in ('TERMINAL', 'BROWSER', 'EDITOR', 'CALCULATOR', 'FILE_MANAGER',
                     'MONITOR1', 'MONITOR2', 'MONITOR3'):
            value = variables.get(name)
            if value is not None:
                symbols[name] = value
        return symbols

    def list_binds(self, variables: VariablesDoc) -> list:
        symbols = self._symbols(variables)
        marks = _section_marks(self.text)
        infos = []
        for index, call in enumerate(lua.find_calls(self.text, 'hl.bind')):
            key_node = call.args[0] if call.args else None
            dispatcher_node = call.args[1] if len(call.args) > 1 else None
            key_display = lua.resolve(key_node, symbols, self.text) if key_node is not None else '?'
            action_display = _describe_action(dispatcher_node, self.text, symbols)
            curated_id = next((cid for cid, matcher in _CURATED_MATCHERS.items()
                                if matcher(action_display)), None)
            editable = curated_id is not None and key_node is not None and _is_simple_key(key_node)
            infos.append(BindInfo(index, _section_for(call.start, marks),
                                   str(key_display), action_display, editable, curated_id))
        return infos

    def set_key_combo(self, index: int, mods: list, key: str) -> None:
        calls = lua.find_calls(self.text, 'hl.bind')
        if index >= len(calls) or not calls[index].args:
            raise lua.LuaParseError(f'bind #{index} not found in {self.path}')
        key_node = calls[index].args[0]
        literal = format_key_combo(mods, key)
        self.text = self.text[:key_node.start] + literal + self.text[key_node.end:]
        self.dirty = True
