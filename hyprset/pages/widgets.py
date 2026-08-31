"""Small Adwaita row factories shared by the settings pages."""
from gi.repository import Adw, Gtk


def escape(text) -> str:
    """Adwaita row titles/subtitles are Pango markup — escape text pulled
    from config files or live system data before using it as one."""
    return str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def spin_row(title, subtitle, value, minimum, maximum, step, digits, on_change):
    adjustment = Gtk.Adjustment(lower=minimum, upper=maximum, step_increment=step)
    row = Adw.SpinRow(title=title, subtitle=subtitle or '', adjustment=adjustment, digits=digits)
    row.set_value(value)
    row.connect('notify::value', lambda r, _p: on_change(r.get_value()))
    return row


def switch_row(title, subtitle, value, on_change):
    row = Adw.SwitchRow(title=title, subtitle=subtitle or '', active=value)
    row.connect('notify::active', lambda r, _p: on_change(r.get_active()))
    return row


def combo_row(title, subtitle, options, value, on_change):
    """options: list[str]; value: current string value (falls back to first option)."""
    model = Gtk.StringList.new(options)
    row = Adw.ComboRow(title=title, subtitle=subtitle or '', model=model)
    try:
        row.set_selected(options.index(value))
    except ValueError:
        row.set_selected(0)
    row.connect('notify::selected', lambda r, _p: on_change(options[r.get_selected()]))
    return row


def make_setter(doc, on_dirty, path):
    def cb(value):
        doc.set(path, value)
        on_dirty()
    return cb
