#!/usr/bin/env python3
"""Throwaway preview: show one page's widget standalone for screenshotting.
Usage: python3 scripts/preview_page.py <display|keybinds|workspaces>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import gi  # noqa: E402

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, Gio  # noqa: E402

from hyprset.binds import BindsDoc  # noqa: E402
from hyprset.config_files import MonitorsDoc, VariablesDoc, WorkspacesDoc  # noqa: E402
from hyprset.pages import display as display_page  # noqa: E402
from hyprset.pages import keybinds as keybinds_page  # noqa: E402
from hyprset.pages import workspaces as workspaces_page  # noqa: E402

which = sys.argv[1] if len(sys.argv) > 1 else 'display'


class PreviewApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id='org.hyprset.Preview', flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_activate(self):
        win = Adw.ApplicationWindow(application=self, title=f'preview: {which}')
        win.set_default_size(760, 700)
        win.toast_overlay = Adw.ToastOverlay()

        def noop():
            pass

        variables = VariablesDoc()
        if which == 'display':
            page = display_page.build(MonitorsDoc(), variables, noop, noop, win)
        elif which == 'keybinds':
            page = keybinds_page.build(BindsDoc(), variables, noop, noop, win)
        elif which == 'workspaces':
            page = workspaces_page.build(WorkspacesDoc(), variables, noop, noop)
        else:
            raise SystemExit(f'unknown page {which!r}')

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar())
        toolbar.set_content(page)
        win.toast_overlay.set_child(toolbar)
        win.set_content(win.toast_overlay)
        win.present()


PreviewApp().run([])
