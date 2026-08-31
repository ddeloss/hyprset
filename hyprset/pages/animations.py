from gi.repository import Adw

from .widgets import spin_row, switch_row

LEAVES = [
    ('global', 'Global', 'Overall animation speed multiplier'),
    ('windows', 'Windows', 'Opening and closing windows'),
    ('workspaces', 'Workspaces', 'Switching workspaces'),
    ('specialWorkspaceIn', 'Special workspace (in)', 'Opening the special workspace'),
    ('specialWorkspaceOut', 'Special workspace (out)', 'Closing the special workspace'),
]


def build(doc, on_dirty):
    page = Adw.PreferencesPage()
    group = Adw.PreferencesGroup(
        title='Animations',
        description='Curves and styles are left as configured; only enabled state and speed are editable here.',
    )

    def leaf_setter(leaf, key):
        def cb(value):
            doc.set(leaf, key, value)
            on_dirty()
        return cb

    for leaf, title, subtitle in LEAVES:
        enabled = bool(doc.get(leaf, 'enabled', True))
        speed = float(doc.get(leaf, 'speed', 1) or 1)
        group.add(switch_row(title, subtitle, enabled, leaf_setter(leaf, 'enabled')))
        group.add(spin_row(f'{title} speed', None, speed, 0.5, 10, 0.5, 1, leaf_setter(leaf, 'speed')))

    page.add(group)
    return page
