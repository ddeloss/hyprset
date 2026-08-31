import sys

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, Gio  # noqa: E402

from .window import HypersetWindow  # noqa: E402


class HypersetApplication(Adw.Application):
    def __init__(self):
        super().__init__(application_id='org.hyprset.Hyprset',
                          flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = self.props.active_window
        if not win:
            win = HypersetWindow(application=self)
        win.present()


def main():
    app = HypersetApplication()
    return app.run(sys.argv)


if __name__ == '__main__':
    sys.exit(main())
