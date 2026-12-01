"""Application-scoped presentation for Solaar's GTK windows."""

from pathlib import Path

from gi.repository import Gdk
from gi.repository import Gio
from gi.repository import GLib
from gi.repository import Gtk

_DESKTOP_SCHEMA = "org.gnome.desktop.interface"
_desktop = None
_accessibility = None

_CSS = b"""
.solaar-sidebar {
    padding: 8px;
    background-color: mix(@theme_bg_color, @theme_fg_color, 0.045);
    border-right: 1px solid alpha(@theme_fg_color, 0.09);
}
.solaar-rules-list {
    -GtkTreeView-vertical-separator: 8;
}
.solaar-device-list {
    -GtkTreeView-vertical-separator: 12;
    -GtkTreeView-horizontal-separator: 8;
    background-color: transparent;
}
.solaar-device-list:selected {
    background-color: alpha(@theme_selected_bg_color, 0.20);
    color: @theme_fg_color;
}
.solaar-content {
    padding: 20px;
}
.solaar-section-title {
    font-weight: bold;
}
.solaar-title {
    font-size: 1.5em;
    font-weight: bold;
}
.solaar-card {
    border-radius: 12px;
    background-color: @theme_base_color;
    border: 1px solid alpha(@theme_fg_color, 0.12);
}
.solaar-row {
    padding: 10px 12px;
}
.solaar-row + .solaar-row {
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
}
.solaar-setting {
    padding: 8px 12px;
    min-height: 32px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
}
.solaar-setting:last-child {
    border-bottom: none;
}
.solaar-settings {
    background-color: @theme_base_color;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    border-radius: 12px;
}
"""


def init():
    global _accessibility, _desktop

    source_icons = Path(__file__).resolve().parents[3] / "share" / "solaar" / "icons"
    if source_icons.is_dir():
        Gtk.IconTheme.get_default().append_search_path(str(source_icons))

    css = Gtk.CssProvider()
    css.load_from_data(_CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    source = Gio.SettingsSchemaSource.get_default()
    schema = source.lookup(_DESKTOP_SCHEMA, True) if source else None
    data_dirs = [GLib.get_user_data_dir(), *GLib.get_system_data_dirs()]
    if not schema or not schema.has_key("color-scheme"):
        return
    if not all(
        any((Path(data_dir) / "themes" / theme / "gtk-3.0" / "gtk.css").is_file() for data_dir in data_dirs)
        for theme in ("adw-gtk3", "adw-gtk3-dark")
    ):
        return

    def update(*_args):
        dark = _desktop.get_string("color-scheme") == "prefer-dark"
        if _accessibility and _accessibility.get_boolean("high-contrast"):
            theme = "HighContrastInverse" if dark else "HighContrast"
        else:
            theme = "adw-gtk3-dark" if dark else "adw-gtk3"
        Gtk.Settings.get_default().set_property("gtk-theme-name", theme)

    _desktop = Gio.Settings.new_full(schema, None, None)
    _desktop.connect("changed::color-scheme", update)
    accessibility = source.lookup("org.gnome.desktop.a11y.interface", True)
    if accessibility and accessibility.has_key("high-contrast"):
        _accessibility = Gio.Settings.new_full(accessibility, None, None)
        _accessibility.connect("changed::high-contrast", update)
    update()
