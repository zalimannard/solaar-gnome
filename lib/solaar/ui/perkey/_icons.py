## Copyright (C) 2026  Solaar Contributors https://pwr-solaar.github.io/Solaar/
##
## This program is free software; you can redistribute it and/or modify
## it under the terms of the GNU General Public License as published by
## the Free Software Foundation; either version 2 of the License, or
## (at your option) any later version.
##
## This program is distributed in the hope that it will be useful,
## but WITHOUT ANY WARRANTY; without even the implied warranty of
## MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
## GNU General Public License for more details.
##
## You should have received a copy of the GNU General Public License along
## with this program; if not, write to the Free Software Foundation, Inc.,
## 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.

"""Load symbolic tool icons with the native GTK icon theme."""

from __future__ import annotations


from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk  # NOQA: E402
from gi.repository import Gtk  # NOQA: E402

ICON_PIXEL_SIZE = 22

_search_path_added = False


def ensure_icon_path() -> None:
    """Register share/solaar/icons with the default GtkIconTheme so our
    custom symbolic tool icons resolve by name. Idempotent."""
    global _search_path_added
    if _search_path_added:
        return
    theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    existing = set(theme.get_search_path() or [])
    # _icons.py: lib/solaar/ui/perkey/_icons.py -> parents[4] = repo root
    candidates = [
        Path(__file__).resolve().parents[4] / "share" / "solaar" / "icons",
    ]
    for c in candidates:
        if c.is_dir() and str(c) not in existing:
            theme.add_search_path(str(c))
    _search_path_added = True


def attach_themed_icon(button, icon_name):
    ensure_icon_path()
    theme = Gtk.IconTheme.get_for_display(button.get_display())
    if not theme.has_icon(icon_name):
        return None
    image = Gtk.Image(icon_name=icon_name, pixel_size=ICON_PIXEL_SIZE)
    button.set_child(image)
    return image
