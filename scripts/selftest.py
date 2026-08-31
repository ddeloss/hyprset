#!/usr/bin/env python3
"""Read-only + copy-based sanity checks for the lua_table engine, run before
wiring the app to the user's live Hyprland config."""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hyprset import lua_table as lua  # noqa: E402
from hyprset.binds import BindsDoc  # noqa: E402
from hyprset.config_files import CONFIG_DIR, MonitorsDoc, VariablesDoc, WorkspacesDoc  # noqa: E402

SCRATCH = Path(__file__).resolve().parent.parent / '.scratch' / 'selftest'


def _source_path(filename: str) -> Path:
    """Prefer the pristine `.hyprset.bak` over the live file — once you've
    actually used the app, the live file no longer matches these tests'
    hardcoded original values, but the backup (made on first Apply) still
    does."""
    bak = CONFIG_DIR / f'{filename}.hyprset.bak'
    return bak if bak.exists() else CONFIG_DIR / filename


def check_read(filename, call_name, path, expected):
    text = _source_path(filename).read_text()
    calls = lua.find_calls(text, call_name)
    assert calls, f'{filename}: no {call_name}(...) call found'
    table = calls[0].first_table
    node = table.get(path)
    assert node is not None, f'{filename}: {path} not found'
    assert node.value == expected, f'{filename}: {path} = {node.value!r}, expected {expected!r}'
    print(f'OK read  {filename}:{path} == {node.value!r}')


def check_edit(filename, call_name, path, new_value):
    SCRATCH.mkdir(parents=True, exist_ok=True)
    src = _source_path(filename)
    dst = SCRATCH / filename
    shutil.copy2(src, dst)
    text = dst.read_text()
    calls = lua.find_calls(text, call_name)
    table = calls[0].first_table
    new_text = lua.upsert(text, table, path, new_value)

    calls2 = lua.find_calls(new_text, call_name)
    node = calls2[0].first_table.get(path)
    assert node is not None and node.value == new_value, f'{filename}: edit of {path} did not take'

    before_lines = text.splitlines()
    after_lines = new_text.splitlines()
    changed = sum(1 for a, b in zip(before_lines, after_lines) if a != b)
    added = len(after_lines) - len(before_lines)
    dst.write_text(new_text)
    print(f'OK edit  {filename}:{path} -> {new_value!r}  ({changed} line(s) changed, {added} line(s) added)')


def main():
    check_read('decorations.lua', 'hl.config', 'general.gaps_in', 3.0)
    check_read('decorations.lua', 'hl.config', 'decoration.rounding', 10.0)
    check_read('decorations.lua', 'hl.config', 'decoration.blur.special', True)
    check_read('inputs.lua', 'hl.config', 'input.accel_profile', 'flat')

    check_edit('decorations.lua', 'hl.config', 'general.gaps_in', 6.0)
    check_edit('decorations.lua', 'hl.config', 'decoration.active_opacity', 0.8)
    check_edit('inputs.lua', 'hl.config', 'input.sensitivity', -0.25)
    check_edit('inputs.lua', 'hl.config', 'input.touchpad.natural_scroll', True)
    check_edit('inputs.lua', 'hl.config', 'input.accel_profile', 'adaptive')

    anim_text = (CONFIG_DIR / 'animations.lua').read_text()
    for call in lua.find_calls(anim_text, 'hl.animation'):
        table = call.first_table
        leaf = table.get('leaf').value
        speed_node = table.get('speed')
        print(f'OK read  animations.lua leaf={leaf!r} speed={speed_node.value if speed_node else None!r}')

    check_v2()

    print('\nAll checks passed.')
    print(f'Edited copies written under: {SCRATCH}')


def check_v2():
    # Regression: find_calls must skip commented-out template calls.
    ws_text = (CONFIG_DIR / 'workspaces.lua').read_text()
    calls = lua.find_calls(ws_text, 'hl.workspace_rule')
    assert len(calls) == 4, f'expected 4 active workspace_rule calls, got {len(calls)} (comment-skip regression)'
    print(f'OK read  workspaces.lua: {len(calls)} active hl.workspace_rule calls (comment-skip fix holds)')

    doc = WorkspacesDoc()
    templates = doc.commented_templates()
    assert len(templates) == 4, f'expected 4 commented templates, got {len(templates)}'
    print(f'OK read  workspaces.lua: {len(templates)} commented-out templates found')

    variables = VariablesDoc()
    assert variables.get('NUM_WPM') == 3.0
    assert variables.get('PRIMARY_MONITOR') == ''  # resolves through the MONITOR1 alias
    print('OK read  variables.lua: NUM_WPM=3, PRIMARY_MONITOR resolves via MONITOR1 alias')

    binds_doc = BindsDoc()
    infos = binds_doc.list_binds(variables)
    assert len(infos) == 75, f'expected 75 hl.bind calls, got {len(infos)}'
    by_key = {b.key_display: b.action_display for b in infos}
    assert by_key['SUPER + Q'] == 'Close window'
    assert by_key['SUPER + Return'] == 'Launch terminal'
    assert by_key['SUPER + D'] == 'Maximize window'
    assert by_key['SUPER + F'] == 'Toggle fullscreen'
    editable_ids = {b.curated_id for b in infos if b.editable}
    assert editable_ids == {
        'terminal', 'file_manager', 'editor', 'calculator', 'browser', 'close_window',
        'fullscreen', 'toggle_float', 'screenshot_region', 'screenshot_fullscreen',
        'lock_screen', 'clipboard',
    }
    print(f'OK read  binds.lua: {len(infos)} binds parsed, {len(editable_ids)} curated actions editable')

    # Copy-based edit: remap Calculator to a harmless unused combo and confirm it re-parses.
    SCRATCH.mkdir(parents=True, exist_ok=True)
    src = CONFIG_DIR / 'binds.lua'
    dst = SCRATCH / 'binds.lua'
    shutil.copy2(src, dst)
    scratch_binds = BindsDoc()
    scratch_binds.path = dst
    scratch_binds.text = dst.read_text()
    calc_index = next(b.index for b in scratch_binds.list_binds(variables) if b.curated_id == 'calculator'
                       and b.key_display == 'SUPER + C')
    scratch_binds.set_key_combo(calc_index, ['SUPER', 'SHIFT'], 'K')
    dst.write_text(scratch_binds.text)
    reloaded = BindsDoc()
    reloaded.path = dst
    reloaded.text = dst.read_text()
    new_infos = reloaded.list_binds(variables)
    assert any(b.key_display == 'SUPER + SHIFT + K' and b.action_display == 'Launch calculator'
               for b in new_infos), 'set_key_combo edit did not take effect correctly'
    print('OK edit  binds.lua: remapped SUPER+C -> SUPER+SHIFT+K for calculator, re-parses correctly')

    check_multi_monitor()


def _scratch_doc(cls, filename):
    """A doc instance pointed at a fresh scratch copy of `filename`, so tests
    can mutate freely without touching the real config."""
    SCRATCH.mkdir(parents=True, exist_ok=True)
    dst = SCRATCH / filename
    shutil.copy2(_source_path(filename), dst)
    doc = cls()
    doc.path = dst
    doc.text = dst.read_text()
    return doc


def check_multi_monitor():
    """SYNTHETIC — this dev machine only has one monitor (eDP-1), so this
    simulates a second one (fake name, never touches real hardware or hyprctl)
    to exercise the multi-monitor matching and add-monitor logic. Real
    multi-monitor behavior (actually plugging in a second display and using
    the Display page against it) is UNTESTED — see README."""
    variables = _scratch_doc(VariablesDoc, 'variables.lua')
    monitors = _scratch_doc(MonitorsDoc, 'monitors.lua')

    live_names = ['eDP-1', 'FAKE-HDMI-1']

    # Before: one wildcard block (output = MONITOR1, MONITOR1 = "") must claim
    # only the first monitor, not both — this was the actual bug being fixed.
    assignment = monitors.assignment(live_names, variables)
    assert assignment['eDP-1'] is not None, 'wildcard block should match the first monitor'
    assert assignment['FAKE-HDMI-1'] is None, \
        'a single wildcard block must not also match a second monitor (would silently edit the wrong output)'
    print('OK read  monitors.lua (synthetic 2-monitor): wildcard claims eDP-1 only, FAKE-HDMI-1 unmatched')

    # Add the second monitor: should claim MONITOR2 (MONITOR1 already used).
    claimed_var = monitors.add_monitor('FAKE-HDMI-1', variables, '1920x1080@60', '1920x0', '1.0')
    assert claimed_var == 'MONITOR2', f'expected MONITOR2, got {claimed_var!r}'
    assert variables.get('MONITOR2') == 'FAKE-HDMI-1'
    print('OK edit  monitors.lua (synthetic): add_monitor claimed MONITOR2 for FAKE-HDMI-1')

    # After: each monitor now resolves to its own distinct block.
    assignment = monitors.assignment(live_names, variables)
    assert assignment['eDP-1'] is not None and assignment['FAKE-HDMI-1'] is not None
    assert assignment['eDP-1'] is not assignment['FAKE-HDMI-1'], 'the two monitors must not share a block'
    print('OK read  monitors.lua (synthetic): eDP-1 and FAKE-HDMI-1 now resolve to distinct blocks')

    # Editing one monitor's scale must not touch the other's.
    monitors.set_scale('FAKE-HDMI-1', live_names, variables, '1.25')
    assert monitors.get_scale('FAKE-HDMI-1', live_names, variables) == '1.25'
    assert monitors.get_scale('eDP-1', live_names, variables) == 'auto', \
        'editing the second monitor incorrectly changed the first'
    print('OK edit  monitors.lua (synthetic): scale edits are isolated per monitor')


if __name__ == '__main__':
    main()
