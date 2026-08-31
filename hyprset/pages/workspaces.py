"""Workspaces: the hl.workspace_rule() entries (plus commented-out template
ones you can enable), the number of workspaces per monitor, and a read-only
reference for the loop-generated switch/move keybinds — those aren't discrete
editable lines, they're a formula over 1..NUM_WPM."""
from gi.repository import Adw, Gtk

from ..config_files import VariablesDoc, WorkspacesDoc
from .widgets import escape, make_setter, spin_row, switch_row

_MONITOR_OPTIONS = ['MONITOR1', 'MONITOR2', 'MONITOR3', 'PRIMARY_MONITOR']

_KEYBIND_REFERENCE = [
    ('SUPER + ALT + [0-9]', 'Switch to workspace N'),
    ('SUPER + CONTROL + [0-9]', 'Switch to workspace N, relative to the current monitor'),
    ('SUPER + SHIFT + CONTROL + [0-9]', 'Move the focused window to workspace N'),
    ('SUPER + 1 / 2 / 3', 'Focus monitor 1 / 2 / 3'),
    ('SUPER + SHIFT + 1 / 2 / 3', 'Move the focused window to monitor 1 / 2 / 3'),
]


def build(workspaces_doc: WorkspacesDoc, variables_doc: VariablesDoc, on_dirty, on_rebuild):
    page = Adw.PreferencesPage()

    rules_group = Adw.PreferencesGroup(
        title='Workspace Rules',
        description='Which monitor each workspace opens on, and whether it persists.',
    )
    for rule in workspaces_doc.rules():
        rules_group.add(_build_rule_row(workspaces_doc, rule, on_dirty))
    page.add(rules_group)

    templates = workspaces_doc.commented_templates()
    if templates:
        templates_group = Adw.PreferencesGroup(
            title='Available Templates',
            description='Predefined but disabled — enable one to add it as a workspace rule.',
        )
        for template in templates:
            templates_group.add(_build_template_row(workspaces_doc, template, on_dirty, on_rebuild))
        page.add(templates_group)

    count_group = Adw.PreferencesGroup(title='Layout')
    num_wpm = int(variables_doc.get('NUM_WPM', 1) or 1)
    count_group.add(spin_row('Workspaces per monitor', 'Used to generate the numbered switch/move keybinds',
                              num_wpm, 1, 10, 1, 0, make_setter(variables_doc, on_dirty, 'NUM_WPM')))
    page.add(count_group)

    keybinds_group = Adw.PreferencesGroup(
        title='Workspace Keybinds',
        description='Generated for workspaces 1..N — not editable per-workspace since they come from one formula.',
    )
    for combo, description in _KEYBIND_REFERENCE:
        keybinds_group.add(Adw.ActionRow(title=description, subtitle=combo))
    page.add(keybinds_group)

    return page


def _build_rule_row(workspaces_doc, rule, on_dirty):
    row = Adw.ExpanderRow(title=escape(f'Workspace {rule["workspace"]}'),
                           subtitle=escape(f'Monitor: {rule["monitor"] or "unset"}'))

    monitor_row = Adw.ComboRow(title='Monitor', model=Gtk.StringList.new(_MONITOR_OPTIONS))
    if rule['monitor'] in _MONITOR_OPTIONS:
        monitor_row.set_selected(_MONITOR_OPTIONS.index(rule['monitor']))

    def on_monitor_changed(combo_row, _pspec):
        workspaces_doc.set_monitor(rule['index'], _MONITOR_OPTIONS[combo_row.get_selected()])
        on_dirty()

    monitor_row.connect('notify::selected', on_monitor_changed)
    row.add_row(monitor_row)

    def flag_setter(key):
        def cb(value):
            workspaces_doc.set_flag(rule['index'], key, value)
            on_dirty()
        return cb

    row.add_row(switch_row('Default', 'Opens by default on this monitor', rule['default'], flag_setter('default')))
    row.add_row(switch_row('Persistent', 'Stays open even when empty', rule['persistent'], flag_setter('persistent')))
    return row


def _build_template_row(workspaces_doc, template, on_dirty, on_rebuild):
    row = Adw.ActionRow(title=escape(f'Workspace {template["workspace"]}'),
                         subtitle=escape(f'Monitor: {template["monitor"] or "unset"} (disabled)'))
    button = Gtk.Button(label='Enable', valign=Gtk.Align.CENTER)

    def on_enable(_button):
        workspaces_doc.enable_template(template['line_start'], template['line_end'])
        on_dirty()
        on_rebuild()

    button.connect('clicked', on_enable)
    row.add_suffix(button)
    return row
