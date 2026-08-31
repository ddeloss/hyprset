from gi.repository import Adw, Gtk

from .binds import BindsDoc
from .config_files import AnimationsDoc, ConfigDoc, MonitorsDoc, VariablesDoc, WorkspacesDoc, reload_hyprland
from .pages import animations as animations_page
from .pages import display as display_page
from .pages import input as input_page
from .pages import keybinds as keybinds_page
from .pages import look_feel
from .pages import workspaces as workspaces_page


class HypersetWindow(Adw.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title('hyprset')
        self.set_default_size(760, 560)

        self.decor_doc = ConfigDoc('decorations.lua')
        self.input_doc = ConfigDoc('inputs.lua')
        self.anim_doc = AnimationsDoc()
        self.variables_doc = VariablesDoc()
        self.monitors_doc = MonitorsDoc()
        self.binds_doc = BindsDoc()
        self.workspaces_doc = WorkspacesDoc()
        self.docs = [self.decor_doc, self.input_doc, self.anim_doc, self.variables_doc,
                     self.monitors_doc, self.binds_doc, self.workspaces_doc]

        self._section_defs = [
            ('look_feel', 'Look & Feel', lambda: look_feel.build(self.decor_doc, self._on_dirty)),
            ('animations', 'Animations', lambda: animations_page.build(self.anim_doc, self._on_dirty)),
            ('input', 'Input', lambda: input_page.build(self.input_doc, self._on_dirty)),
            ('display', 'Display', lambda: display_page.build(
                self.monitors_doc, self.variables_doc, self._on_dirty, self._build_pages, self)),
            ('keybinds', 'Keybinds', lambda: keybinds_page.build(
                self.binds_doc, self.variables_doc, self._on_dirty, self._build_pages, self)),
            ('workspaces', 'Workspaces', lambda: workspaces_page.build(
                self.workspaces_doc, self.variables_doc, self._on_dirty, self._build_pages)),
        ]

        self.toast_overlay = Adw.ToastOverlay()
        self.stack = Gtk.Stack()

        content_page = self._build_content()
        self._build_pages()

        split_view = Adw.NavigationSplitView()
        split_view.set_sidebar(self._build_sidebar())
        split_view.set_content(content_page)

        self.toast_overlay.set_child(split_view)
        self.set_content(self.toast_overlay)

    def _build_sidebar(self) -> Adw.NavigationPage:
        sidebar_list = Gtk.ListBox(css_classes=['navigation-sidebar'])
        sidebar_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        for key, label, _builder in self._section_defs:
            row = Gtk.ListBoxRow()
            row.set_child(Gtk.Label(label=label, xalign=0, margin_top=8, margin_bottom=8,
                                     margin_start=12, margin_end=12))
            row.hyprset_key = key
            sidebar_list.append(row)
        sidebar_list.connect('row-selected', self._on_row_selected)
        sidebar_list.select_row(sidebar_list.get_row_at_index(0))

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar(show_end_title_buttons=False))
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(sidebar_list)
        toolbar.set_content(scroller)
        return Adw.NavigationPage(title='hyprset', child=toolbar)

    def _build_content(self) -> Adw.NavigationPage:
        header = Adw.HeaderBar()
        self.discard_button = Gtk.Button(label='Discard', sensitive=False)
        self.discard_button.connect('clicked', self._on_discard)
        self.apply_button = Gtk.Button(label='Apply', css_classes=['suggested-action'], sensitive=False)
        self.apply_button.connect('clicked', self._on_apply)
        header.pack_end(self.apply_button)
        header.pack_end(self.discard_button)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)
        toolbar.set_content(self.stack)
        return Adw.NavigationPage(title='Settings', child=toolbar)

    def _build_pages(self) -> None:
        child = self.stack.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.stack.remove(child)
            child = next_child
        for key, label, builder in self._section_defs:
            self.stack.add_titled(builder(), key, label)

    def _on_row_selected(self, _listbox, row):
        if row is not None:
            self.stack.set_visible_child_name(row.hyprset_key)

    def _on_dirty(self) -> None:
        dirty = any(doc.dirty for doc in self.docs)
        self.apply_button.set_sensitive(dirty)
        self.discard_button.set_sensitive(dirty)

    def _on_apply(self, _button) -> None:
        try:
            for doc in self.docs:
                doc.save()
        except OSError as exc:
            self._toast(f'Failed to save: {exc}')
            return
        ok, output = reload_hyprland()
        self._toast('Applied and reloaded Hyprland.' if ok else f'Saved, but reload failed: {output}')
        self._on_dirty()

    def _on_discard(self, _button) -> None:
        for doc in self.docs:
            doc.discard()
        self._build_pages()
        self._on_dirty()

    def _toast(self, message: str) -> None:
        self.toast_overlay.add_toast(Adw.Toast(title=message, timeout=4))
