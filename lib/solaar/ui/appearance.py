"""App-specific spacing. Libadwaita manages the palette and contrast."""
from pathlib import Path

from gi.repository import Gdk
from gi.repository import Gtk

_CSS = """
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
    background-color: var(--card-bg-color);
    border: 1px solid var(--border-color);
}
.solaar-row {
    padding: 10px 12px;
}
.solaar-row + .solaar-row {
    border-top: 1px solid var(--border-color);
}
.solaar-setting {
    padding: 8px 12px;
    min-height: 32px;
    border-bottom: 1px solid var(--border-color);
}
.solaar-setting:last-child {
    border-bottom: none;
}
.solaar-settings {
    background-color: var(--card-bg-color);
    border: 1px solid var(--border-color);
    border-radius: 12px;
}
"""


def init():
    display = Gdk.Display.get_default()
    theme = Gtk.IconTheme.get_for_display(display)
    source_icons = Path(__file__).resolve().parents[3] / "share" / "solaar" / "icons"
    if source_icons.is_dir():
        theme.add_search_path(str(source_icons))
    css = Gtk.CssProvider()
    css.load_from_string(_CSS)
    Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
