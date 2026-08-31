from gi.repository import Adw

from .widgets import make_setter, spin_row, switch_row


def build(doc, on_dirty):
    def num(path, default=0):
        return float(doc.get(path, default) or default)

    def flag(path, default=False):
        return bool(doc.get(path, default))

    page = Adw.PreferencesPage()

    spacing = Adw.PreferencesGroup(title='Spacing and Borders')
    spacing.add(spin_row('Inner gaps', 'Gap between windows', num('general.gaps_in'), 0, 50, 1, 0,
                          make_setter(doc, on_dirty, 'general.gaps_in')))
    spacing.add(spin_row('Outer gaps', 'Gap around screen edges', num('general.gaps_out'), 0, 50, 1, 0,
                          make_setter(doc, on_dirty, 'general.gaps_out')))
    spacing.add(spin_row('Border size', 'Window border thickness', num('general.border_size'), 0, 20, 1, 0,
                          make_setter(doc, on_dirty, 'general.border_size')))
    spacing.add(spin_row('Rounding', 'Corner radius', num('decoration.rounding'), 0, 30, 1, 0,
                          make_setter(doc, on_dirty, 'decoration.rounding')))
    spacing.add(spin_row('Border grab area', 'Extra clickable area around borders',
                          num('general.extend_border_grab_area'), 0, 40, 1, 0,
                          make_setter(doc, on_dirty, 'general.extend_border_grab_area')))
    spacing.add(switch_row('Resize on border', 'Drag window borders to resize',
                            flag('general.resize_on_border'),
                            make_setter(doc, on_dirty, 'general.resize_on_border')))
    page.add(spacing)

    opacity = Adw.PreferencesGroup(title='Opacity and Dimming')
    for path, title in [
        ('decoration.active_opacity', 'Active window opacity'),
        ('decoration.inactive_opacity', 'Inactive window opacity'),
        ('decoration.fullscreen_opacity', 'Fullscreen opacity'),
        ('decoration.dim_special', 'Dim special workspace'),
    ]:
        opacity.add(spin_row(title, None, num(path, 1), 0, 1, 0.05, 2, make_setter(doc, on_dirty, path)))
    page.add(opacity)

    blur = Adw.PreferencesGroup(title='Blur')
    blur.add(spin_row('Blur size', None, num('decoration.blur.size'), 0, 20, 1, 0,
                       make_setter(doc, on_dirty, 'decoration.blur.size')))
    blur.add(spin_row('Blur passes', None, num('decoration.blur.passes'), 0, 10, 1, 0,
                       make_setter(doc, on_dirty, 'decoration.blur.passes')))
    blur.add(switch_row('Blur special workspace', None, flag('decoration.blur.special'),
                         make_setter(doc, on_dirty, 'decoration.blur.special')))
    page.add(blur)

    return page
