## Copyright (C) 2012-2013  Daniel Pavel
## Copyright (C) 2014-2024  Solaar Contributors https://pwr-solaar.github.io/Solaar/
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
from gi.repository import Adw

from solaar.i18n import _
from solaar.ui import common
from . import pair_window


def pair(window, receiver):
    assert receiver
    assert receiver.kind is None

    pair_dialog = pair_window.create(receiver)
    pair_dialog.set_transient_for(window)
    pair_dialog.set_destroy_with_parent(True)
    pair_dialog.set_modal(True)
    pair_dialog.present()


def unpair(window, device):
    assert device
    assert device.kind is not None

    dialog = Adw.AlertDialog(heading=_("Unpair") + " " + device.name + "?")
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("unpair", _("Unpair"))
    dialog.set_default_response("cancel")
    dialog.set_close_response("cancel")
    dialog.set_response_appearance("unpair", Adw.ResponseAppearance.DESTRUCTIVE)

    def respond(_dialog, response):
        if response != "unpair":
            return
        receiver = device.receiver
        assert receiver
        device_number = device.number

        try:
            # force=True ensures the unpair register write is issued even on
            # re_pairs receivers (Lightspeed, Nano); otherwise _unpair_device
            # short-circuits to cache-invalidation only and the slot stays
            # bound on the hardware.
            receiver._unpair_device(device_number, True)
        except Exception:
            common.error_dialog(common.ErrorReason.UNPAIR, device)

    dialog.connect("response", respond)
    dialog.present(window)
