from gi.repository import Adw

from .widgets import combo_row, make_setter, spin_row, switch_row


def build(doc, on_dirty):
    page = Adw.PreferencesPage()

    pointer = Adw.PreferencesGroup(title='Mouse and Keyboard')
    accel = doc.get('input.accel_profile', 'flat')
    pointer.add(combo_row('Pointer acceleration profile', 'How pointer acceleration is applied',
                           ['flat', 'adaptive'], accel, make_setter(doc, on_dirty, 'input.accel_profile')))
    sensitivity = float(doc.get('input.sensitivity', 0.0) or 0.0)
    pointer.add(spin_row('Sensitivity', 'Pointer sensitivity, -1.0 to 1.0', sensitivity, -1.0, 1.0, 0.05, 2,
                          make_setter(doc, on_dirty, 'input.sensitivity')))
    page.add(pointer)

    touchpad = Adw.PreferencesGroup(title='Touchpad')
    natural_scroll = bool(doc.get('input.touchpad.natural_scroll', False))
    touchpad.add(switch_row('Natural scroll', 'Reverse scroll direction', natural_scroll,
                             make_setter(doc, on_dirty, 'input.touchpad.natural_scroll')))
    page.add(touchpad)

    return page
