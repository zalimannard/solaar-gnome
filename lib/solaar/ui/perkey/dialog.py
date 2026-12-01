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

"""Per-device dialogs hosting a PerKeyEditor.

One dialog instance is kept per device key (firmware unit-id, falling
back to other stable identifiers — see ``get_dialog``). The same
physical device on different transports (receiver vs direct USB) shares
a key so it doesn't open two windows.
"""

from __future__ import annotations

from typing import Hashable

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Adw
from gi.repository import Gtk  # NOQA: E402

from solaar.i18n import _  # NOQA: E402
from solaar.ui.widgets import margins, pack

from .editor import PerKeyEditor  # NOQA: E402
from .layout import Layout  # NOQA: E402
from .protocol import PerKeyColorSink  # NOQA: E402


_dialogs: dict[Hashable, "PerKeyEditorDialog"] = {}


class PerKeyEditorDialog:
    def __init__(self, key: Hashable) -> None:
        self._key = key
        self._window: Gtk.Window | None = None
        self._wrapper: Gtk.Box | None = None
        self._editor: PerKeyEditor | None = None
        self._sink: PerKeyColorSink | None = None

    def _on_delete(self, _w) -> bool:
        self._destroy()
        _dialogs.pop(self._key, None)
        return True

    def _destroy(self) -> None:
        if self._editor is not None:
            self._editor.shutdown()
            self._editor = None
        if self._window is not None:
            self._window.destroy()
            self._window = None
            self._wrapper = None
        self._sink = None

    def present(self, sink: PerKeyColorSink, layout: Layout | None) -> None:
        # Re-opening for the same sink while the window is already open:
        # just raise it (no rebuild flicker, preserves any in-progress
        # interaction state).
        if self._window is not None and self._sink is sink:
            self._window.present()
            return
        self._destroy()
        self._sink = sink
        self._window = Adw.Window()
        self._window.set_title(_("Per-key Lighting") + " — " + sink.title)
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar(title_widget=Adw.WindowTitle(title=_("Per-key Lighting"), subtitle=sink.title))
        toolbar.add_top_bar(header)
        self._window.set_content(toolbar)
        self._window.connect("close-request", self._on_delete)
        self._wrapper = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        margins(self._wrapper, 16)
        toolbar.set_content(self._wrapper)
        self._editor = PerKeyEditor(sink, layout)
        pack(self._wrapper, self._editor, True)
        self._window.present()


def get_dialog(key: Hashable) -> PerKeyEditorDialog:
    """Return the dialog for `key`, creating one if none is open.

    `key` should be a stable per-device identifier. The caller (control.py)
    builds it from `device.unitId` first — that's read from the device
    firmware via the DeviceInformation feature and is the same regardless
    of whether the device is on a receiver or plugged directly via USB,
    so the same physical device doesn't open two windows when its
    transport changes.
    """
    d = _dialogs.get(key)
    if d is None:
        d = PerKeyEditorDialog(key)
        _dialogs[key] = d
    return d
