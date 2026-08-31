"""Display settings: live monitor scale with a keep/revert safety flow, since
a bad scale can make the screen unreadable before it's ever written to disk."""
from gi.repository import Adw, GLib, Gtk

from ..config_files import apply_monitor_live, list_live_monitors
from .widgets import escape

_SCALE_MIN = 0.5
_SCALE_MAX = 3.0
_SCALE_STEP = 0.05
_REVERT_SECONDS = 15


def _format_scale(value: float) -> str:
    if float(value).is_integer():
        return f'{value:.1f}'
    return f'{value:.4f}'.rstrip('0')


def _format_mode(monitor: dict) -> str:
    refresh = f"{monitor['refreshRate']:.2f}".rstrip('0').rstrip('.')
    return f"{monitor['width']}x{monitor['height']}@{refresh}"


def _format_position(monitor: dict) -> str:
    return f"{monitor['x']}x{monitor['y']}"


def build(monitors_doc, variables_doc, on_dirty, on_rebuild, parent_window):
    page = Adw.PreferencesPage()
    live_monitors = list_live_monitors()

    if not live_monitors:
        group = Adw.PreferencesGroup(title='Displays')
        group.add(Adw.ActionRow(title='No monitors detected',
                                 subtitle='hyprctl monitors returned nothing.'))
        page.add(group)
        return page

    all_names = [m['name'] for m in live_monitors]
    assignment = monitors_doc.assignment(all_names, variables_doc)
    for monitor in live_monitors:
        page.add(_build_monitor_group(monitor, assignment[monitor['name']], all_names,
                                       monitors_doc, variables_doc, on_dirty, on_rebuild, parent_window))

    return page


def _build_monitor_group(monitor, table, all_names, monitors_doc, variables_doc, on_dirty, on_rebuild,
                          parent_window):
    name = monitor['name']
    mode = _format_mode(monitor)
    position = _format_position(monitor)
    current_scale = _format_scale(monitor['scale'])

    group = Adw.PreferencesGroup(title=escape(monitor.get('description') or name),
                                  description=escape(f'{name} — {mode}'))
    group.add(Adw.ActionRow(title='Resolution', subtitle=mode))

    if table is None:
        row = Adw.ActionRow(
            title='Not in monitors.lua yet',
            subtitle='Add it using its current settings, then set a scale below.',
        )
        add_button = Gtk.Button(label='Add to Config', valign=Gtk.Align.CENTER)

        def on_add(_button):
            try:
                var = monitors_doc.add_monitor(name, variables_doc, mode, position, current_scale)
            except Exception as exc:  # noqa: BLE001 - surfaced to the user, not swallowed
                parent_window.toast_overlay.add_toast(
                    Adw.Toast(title=f'Could not add monitor: {exc}', timeout=4))
                return
            on_dirty()
            on_rebuild()
            parent_window.toast_overlay.add_toast(
                Adw.Toast(title=f'Added {name} as {var} — click Apply to save.', timeout=4))

        add_button.connect('clicked', on_add)
        row.add_suffix(add_button)
        group.add(row)
        return group

    state = {'current': current_scale}
    adjustment = Gtk.Adjustment(value=float(current_scale), lower=_SCALE_MIN, upper=_SCALE_MAX,
                                 step_increment=_SCALE_STEP, page_increment=0.25)
    scale_row = Adw.SpinRow(title='Scale', subtitle='Any value — type one directly or use the arrows',
                             adjustment=adjustment, digits=2)
    try_button = Gtk.Button(label='Try', valign=Gtk.Align.CENTER, css_classes=['suggested-action'])

    def on_try(_button):
        new_scale = _format_scale(scale_row.get_value())
        old_scale = state['current']
        if new_scale == old_scale:
            return

        ok, output = apply_monitor_live(name, mode, position, new_scale)
        if not ok:
            scale_row.set_value(float(old_scale))
            parent_window.toast_overlay.add_toast(
                Adw.Toast(title=f'Could not apply scale: {output}', timeout=4))
            return

        def do_keep():
            state['current'] = new_scale
            monitors_doc.set_scale(name, all_names, variables_doc, new_scale)
            on_dirty()

        def do_revert():
            apply_monitor_live(name, mode, position, old_scale)
            scale_row.set_value(float(old_scale))

        _show_confirm_dialog(parent_window, name, new_scale, do_keep, do_revert)

    try_button.connect('clicked', on_try)
    scale_row.add_suffix(try_button)
    group.add(scale_row)
    return group


def _show_confirm_dialog(parent, monitor_name, new_scale, on_keep, on_revert):
    state = {'resolved': False}
    dialog = Adw.AlertDialog(
        heading='Keep this display configuration?',
        body=(f'{monitor_name} scale changed to {new_scale}. '
              f'Reverting automatically in {_REVERT_SECONDS}s if you do nothing.'),
    )
    dialog.add_response('revert', 'Revert')
    dialog.add_response('keep', 'Keep')
    dialog.set_response_appearance('keep', Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response('keep')
    dialog.set_close_response('revert')

    def resolve(choice):
        if state['resolved']:
            return
        state['resolved'] = True
        (on_keep if choice == 'keep' else on_revert)()

    dialog.connect('response', lambda _dlg, response: resolve(response))

    def on_timeout():
        if not state['resolved']:
            dialog.close()
            resolve('revert')
        return False

    GLib.timeout_add_seconds(_REVERT_SECONDS, on_timeout)
    dialog.present(parent)
