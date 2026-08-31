"""Keybinds: read-only listing of every bind in binds.lua, grouped by the
file's own section banners, with press-to-record remapping for a curated set
of common actions. Loop-generated and mouse-button binds stay read-only since
they aren't discrete editable lines."""
from gi.repository import Adw, Gdk, Gtk

from ..binds import BindsDoc, format_key_display
from .widgets import escape

_MOD_KEYVALS = {
    Gdk.KEY_Control_L: 'CONTROL', Gdk.KEY_Control_R: 'CONTROL',
    Gdk.KEY_Alt_L: 'ALT', Gdk.KEY_Alt_R: 'ALT',
    Gdk.KEY_Shift_L: 'SHIFT', Gdk.KEY_Shift_R: 'SHIFT',
    Gdk.KEY_Super_L: 'SUPER', Gdk.KEY_Super_R: 'SUPER',
    Gdk.KEY_Meta_L: 'SUPER', Gdk.KEY_Meta_R: 'SUPER',
}
_MOD_ORDER = ['SUPER', 'CONTROL', 'ALT', 'SHIFT']


def _canonical_key_name(keyval):
    name = Gdk.keyval_name(keyval)
    if name is None:
        return None
    if len(name) == 1 and name.isalpha():
        return name.upper()
    return name


def build(binds_doc: BindsDoc, variables_doc, on_dirty, on_rebuild, parent_window):
    page = Adw.PreferencesPage()
    infos = binds_doc.list_binds(variables_doc)

    restore_group = Adw.PreferencesGroup()
    restore_row = Adw.ActionRow(
        title='Restore default keybinds',
        subtitle='Reverts binds.lua to its backup, made the first time you applied a change here.',
    )
    restore_button = Gtk.Button(label='Restore', valign=Gtk.Align.CENTER,
                                 sensitive=binds_doc.has_backup())
    restore_button.connect('clicked', lambda _b: _on_restore(binds_doc, on_dirty, on_rebuild, parent_window))
    restore_row.add_suffix(restore_button)
    restore_group.add(restore_row)
    page.add(restore_group)

    sections = {}
    for info in infos:
        sections.setdefault(info.section, []).append(info)

    for section, rows in sections.items():
        group = Adw.PreferencesGroup(title=section.title().replace('&', 'and'))
        for info in rows:
            row = Adw.ActionRow(title=escape(info.action_display) or '(no action)',
                                 subtitle=escape(info.key_display))
            if info.editable:
                button = Gtk.Button(label='Set Shortcut', valign=Gtk.Align.CENTER)
                button.connect('clicked', lambda _b, info=info, row=row: _open_capture(
                    parent_window, binds_doc, variables_doc, info, row, on_dirty, on_rebuild))
                row.add_suffix(button)
            group.add(row)
        page.add(group)

    return page


def _on_restore(binds_doc, on_dirty, on_rebuild, parent_window):
    if binds_doc.restore_backup():
        on_dirty()
        on_rebuild()
        parent_window.toast_overlay.add_toast(
            Adw.Toast(title='Keybinds restored from backup — click Apply to save.', timeout=4))


def _open_capture(parent_window, binds_doc, variables_doc, info, row, on_dirty, on_rebuild):
    other_combos = {
        format_key_display(_parse_display_mods(other.key_display), _parse_display_key(other.key_display)):
            other.action_display
        for other in binds_doc.list_binds(variables_doc) if other.index != info.index
    }

    def on_confirm(mods, key):
        display = format_key_display(mods, key)
        colliding = other_combos.get(display)
        binds_doc.set_key_combo(info.index, mods, key)
        on_dirty()
        on_rebuild()
        message = f'Bound {display} to {info.action_display}.'
        if colliding:
            message += f' Note: also used by {colliding}.'
        parent_window.toast_overlay.add_toast(Adw.Toast(title=message, timeout=4))

    _CaptureDialog(parent_window, info.action_display, on_confirm)


def _parse_display_mods(display: str) -> list:
    return [tok for tok in display.split(' + ')[:-1] if tok in _MOD_ORDER]


def _parse_display_key(display: str) -> str:
    return display.split(' + ')[-1]


class _CaptureDialog:
    def __init__(self, parent, action_label, on_confirm):
        self.on_confirm = on_confirm
        self.mods = set()
        self.pending_key = None

        self.label = Gtk.Label(label='Press a key combination…')
        self.label.add_css_class('title-2')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                       margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        box.append(self.label)

        self.dialog = Adw.AlertDialog(heading='Set Shortcut', body=f'New shortcut for: {action_label}')
        self.dialog.set_extra_child(box)
        self.dialog.add_response('cancel', 'Cancel')
        self.dialog.add_response('confirm', 'Confirm')
        self.dialog.set_response_enabled('confirm', False)
        self.dialog.set_response_appearance('confirm', Adw.ResponseAppearance.SUGGESTED)
        self.dialog.set_default_response('cancel')
        self.dialog.set_close_response('cancel')
        self.dialog.connect('response', self._on_response)

        controller = Gtk.EventControllerKey()
        controller.connect('key-pressed', self._on_key_pressed)
        controller.connect('key-released', self._on_key_released)
        self.dialog.add_controller(controller)

        self.dialog.present(parent)

    def _on_key_pressed(self, _controller, keyval, _keycode, _state):
        mod = _MOD_KEYVALS.get(keyval)
        if mod:
            self.mods.add(mod)
            self._update_label()
            return True
        if keyval == Gdk.KEY_Escape and not self.mods:
            self.dialog.close()
            return True
        name = _canonical_key_name(keyval)
        if name is None:
            return True
        self.pending_key = name
        self._update_label()
        return True

    def _on_key_released(self, _controller, keyval, _keycode, _state):
        mod = _MOD_KEYVALS.get(keyval)
        if mod and self.pending_key is None:
            self.mods.discard(mod)
            self._update_label()
        return True

    def _update_label(self):
        parts = [m for m in _MOD_ORDER if m in self.mods]
        if self.pending_key:
            parts.append(self.pending_key)
        self.label.set_label(' + '.join(parts) if parts else 'Press a key combination…')
        self.dialog.set_response_enabled('confirm', bool(self.mods) and self.pending_key is not None)

    def _on_response(self, _dlg, response):
        if response == 'confirm' and self.pending_key and self.mods:
            ordered = [m for m in _MOD_ORDER if m in self.mods]
            self.on_confirm(ordered, self.pending_key)
