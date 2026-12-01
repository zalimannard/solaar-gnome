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

import logging

from time import monotonic

import gi

from gi.repository import GLib
try:
    gi.require_version("Dbusmenu", "0.4")
    from gi.repository import Dbusmenu
except (ValueError, ImportError):
    Dbusmenu = None
from gi.repository import Gio

import solaar.gtk as gtk

from solaar import NAME
from solaar.i18n import _

from . import icons
from . import window
from .about import about

logger = logging.getLogger(__name__)

ITEM = "/StatusNotifierItem"
MENU = "/TrayMenu"
INTERFACE = "org.kde.StatusNotifierItem"
WATCHER = "org.kde.StatusNotifierWatcher"
_PROPERTIES = {
    "Category": "s", "Id": "s", "Title": "s", "Status": "s", "IconName": "s",
    "IconPixmap": "a(iiay)", "AttentionIconName": "s", "AttentionIconPixmap": "a(iiay)",
    "OverlayIconName": "s", "OverlayIconPixmap": "a(iiay)", "Menu": "o",
    "ItemIsMenu": "b", "ToolTip": "(sa(iiay)ss)", "WindowId": "u",
}
_XML = '<node><interface name="' + INTERFACE + '">' + "".join(
    f'<property name="{name}" type="{kind}" access="read"/>' for name, kind in _PROPERTIES.items()
) + "".join(
    f'<method name="{name}"><arg type="i" direction="in"/><arg type="{kind}" direction="in"/></method>'
    for name, kind in (("Activate", "i"), ("SecondaryActivate", "i"), ("ContextMenu", "i"), ("Scroll", "s"))
) + '<signal name="NewIcon"/><signal name="NewToolTip"/><signal name="NewStatus"><arg type="s"/></signal></interface></node>'


def _item(label, callback=None, *args):
    item = Dbusmenu.Menuitem.new()
    item.property_set("label", label)
    if callback:
        item.connect("item-activated", lambda sender, _time: callback(sender, *args))
    return item


class Indicator:
    def __init__(self, quit_handler, service_name=None):
        self.root = Dbusmenu.Menuitem.new()
        self.server = Dbusmenu.Server.new(MENU)
        self.server.set_root(self.root)
        self.empty = _item(_("No supported device found"))
        self.empty.property_set_bool("enabled", False)
        self.root.child_append(self.empty)
        separator = Dbusmenu.Menuitem.new()
        separator.property_set("type", "separator")
        self.root.child_append(separator)
        self.root.child_append(_item(_("About %s") % NAME, about.show))
        self.root.child_append(_item(_("Quit %s") % NAME, quit_handler))
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.service_name = service_name or self.bus.get_unique_name()
        self.status = "Passive"
        self.icon_name = icons.TRAY_INIT
        self.description = ""
        self.timeout = 0
        self.info = Gio.DBusNodeInfo.new_for_xml(_XML).interfaces[0]
        self.registration = self.bus.register_object(ITEM, self.info, self.method, self.property, None)
        self.watch = Gio.bus_watch_name_on_connection(self.bus, WATCHER, Gio.BusNameWatcherFlags.NONE, self.register, None)

    def register(self, connection, name, owner):
        connection.call(owner, "/StatusNotifierWatcher", WATCHER, "RegisterStatusNotifierItem",
                        GLib.Variant("(s)", (self.service_name,)), None, Gio.DBusCallFlags.NONE, -1, None, None)

    def property(self, connection, sender, path, interface, name):
        values = {
            "Category": "Hardware", "Id": "indicator-solaar", "Title": NAME, "Status": self.status,
            "IconName": self.icon_name, "IconPixmap": [], "AttentionIconName": icons.TRAY_ATTENTION,
            "AttentionIconPixmap": [], "OverlayIconName": "", "OverlayIconPixmap": [],
            "Menu": MENU, "ItemIsMenu": False, "ToolTip": ("", [], NAME, self.description), "WindowId": 0,
        }
        return GLib.Variant(_PROPERTIES[name], values[name])

    def method(self, connection, sender, path, interface, name, parameters, invocation):
        if name in ("Activate", "SecondaryActivate"):
            window.toggle()
        elif name == "Scroll":
            delta, direction = parameters.unpack()
            if direction == "vertical" and delta:
                _scroll(-1 if delta > 0 else 1)
        invocation.return_value(None)

    def signal(self, name, value=None):
        self.bus.emit_signal(None, ITEM, INTERFACE, name, value)

    def set_status(self, status):
        if status != self.status:
            self.status = status
            self.signal("NewStatus", GLib.Variant("(s)", (status,)))

    def close(self):
        if self.timeout:
            GLib.source_remove(self.timeout)
        self.set_status("Passive")
        Gio.bus_unwatch_name(self.watch)
        self.bus.unregister_object(self.registration)


_last_scroll = 0


def _scroll(step):
    global _last_scroll, _picked_device
    devices = [info for info in _devices_info if info[1] is not None]
    now = monotonic()
    if len(devices) < 2 or now - _last_scroll < 0.33:
        return
    _last_scroll = now
    if _picked_device in devices:
        index = (devices.index(_picked_device) + step) % len(devices)
        _picked_device = devices[index]
    else:
        _picked_device = devices[0]
    _update_tray_icon()


def _update_tray_icon():
    name = icons.TRAY_OKAY if _devices_info else icons.TRAY_INIT
    if _picked_device and gtk.battery_icons_style != "solaar":
        battery = _picked_device[-1].battery_info
        name = icons.battery(battery.level, battery.charging()) if battery else icons.battery()
    path = (icons.icon_file(name, gtk.tray_icon_size) if gtk.tray_icon_size else None) or name
    if path != _icon.icon_name:
        _icon.icon_name = path
        _icon.signal("NewIcon")
    description = "\n".join(_generate_description_lines())
    if description != _icon.description:
        _icon.description = description
        _icon.signal("NewToolTip")


def attention(reason=None):
    if _icon is None:
        return
    if _icon.timeout:
        GLib.source_remove(_icon.timeout)
    _icon.set_status("NeedsAttention")

    def restore():
        _icon.timeout = 0
        _icon.set_status("Active" if _devices_info else "Passive")
        return GLib.SOURCE_REMOVE

    _icon.timeout = GLib.timeout_add_seconds(10, restore)


def _generate_description_lines():
    if not _devices_info:
        yield _("no receiver")
        return

    for _ignore, number, name, device in _devices_info:
        if number is None:  # receiver
            continue

        name = GLib.markup_escape_text(name)
        p = GLib.markup_escape_text(device.status_string() or "")
        if p:  # does it have any properties to print?
            yield f"<b>{name}</b>"
            if device.online:
                yield f"\t{p}"
            else:
                yield f"\t{p} <small>(" + _("offline") + ")</small>"
        else:
            if device.online:
                yield f"<b>{name}</b> <small>(" + _("no status") + ")</small>"
            else:
                yield f"<b>{name}</b> <small>(" + _("offline") + ")</small>"


def _pick_device_with_lowest_battery():
    if not _devices_info:
        return None

    picked = None
    picked_level = 1000

    for info in _devices_info:
        if info[1] is None:  # is receiver
            continue
        level = info[-1].battery_info.level if info[-1].battery_info is not None else None
        if level is not None and picked_level > level:
            picked = info
            picked_level = level or 0

    logger.debug("picked device with lowest battery: %s", picked)

    return picked


def _add_device(device):
    assert device

    index = 0
    receiver_path = device.receiver.path if device.receiver is not None else device.path
    if device.receiver is not None:  # if receiver insert into devices for the receiver in device number order
        for idx, (path, _ignore, _ignore, _ignore) in enumerate(_devices_info):
            if path and path == receiver_path:
                index = idx + 1  # the first entry matching the receiver serial should be for the receiver itself
                break
        while index < len(_devices_info):
            path, number, _ignore, _ignore = _devices_info[index]
            if not path == receiver_path:
                break
            assert number != device.number
            if number > device.number:
                break
            index = index + 1

    new_device_info = (receiver_path, device.number, device.name, device)
    _devices_info.insert(index, new_device_info)

    label = ("   " if device.number else "") + device.name
    new_menu_item = _item(label, window.popup, receiver_path, device.number)
    _menu.child_add_position(new_menu_item, index)

    return index


def _remove_device(index):
    assert index is not None

    menu_items = _menu.get_children()
    _menu.child_delete(menu_items[index])

    removed_device = _devices_info.pop(index)
    global _picked_device
    if _picked_device and _picked_device[0:2] == removed_device[0:2]:
        # the current pick was unpaired
        _picked_device = None


def _add_receiver(receiver):
    index = len(_devices_info)
    new_receiver_info = (receiver.path, None, receiver.name, None)
    _devices_info.insert(index, new_receiver_info)
    icon_name = icons.device_icon_name(receiver.name, receiver.kind)
    new_menu_item = _item(receiver.name, window.popup, receiver.path)
    new_menu_item.property_set("icon-name", icon_name or "")
    _menu.child_add_position(new_menu_item, index)
    return 0


def _remove_receiver(receiver):
    index = 0
    # remove all entries in devices_info that match this receiver
    while index < len(_devices_info):
        path, _ignore, _ignore, _ignore = _devices_info[index]
        if path == receiver.path:
            _remove_device(index)
        else:
            index += 1


def _update_menu_item(index, device):
    if device is None:
        logger.warning("updating an inactive device %s, assuming disconnected", device)
        return None
    menu_items = _menu.get_children()
    menu_item = menu_items[index]
    level = device.battery_info.level if device.battery_info is not None else None
    charging = device.battery_info.charging() if device.battery_info is not None else None
    icon_name = icons.battery(level, charging)
    menu_item.property_set("label", ("  " if 0 < device.number <= 6 else "") + device.name + ": " + device.status_string())
    menu_item.property_set("icon-name", icon_name)


# for which device to show the battery info in systray, if more than one
# it's actually an entry in _devices_info
_picked_device = None

# cached list of devices and some of their properties
# contains tuples of (receiver path, device number, name, device)
_devices_info = []

_menu = None
_icon = None


def init(_quit_handler, *, service_name=None):
    global _menu, _icon
    assert _menu is None
    if Dbusmenu is None:
        logger.warning("The tray menu requires the Dbusmenu introspection bindings")
        return False
    _icon = Indicator(_quit_handler, service_name)
    _menu = _icon.root
    update()
    return True


def destroy():
    global _icon, _menu, _picked_device, _last_scroll
    if _icon:
        _icon.close()
    _icon = _menu = _picked_device = None
    _last_scroll = 0
    _devices_info.clear()


def update(device=None):
    if _icon is None:
        return

    if device is not None:
        if device.kind is None:
            # receiver
            is_alive = bool(device)
            receiver_path = device.path
            if is_alive:
                index = None
                for idx, (path, _ignore, _ignore, _ignore) in enumerate(_devices_info):
                    if path == receiver_path:
                        index = idx
                        break

                if index is None:
                    _add_receiver(device)
            else:
                _remove_receiver(device)

        else:
            # peripheral
            is_paired = bool(device)
            receiver_path = device.receiver.path if device.receiver is not None else device.path
            index = None
            for idx, (path, number, _ignore, _ignore) in enumerate(_devices_info):
                if path == receiver_path and number == device.number:
                    index = idx

            if is_paired:
                if index is None:
                    index = _add_device(device)
                _update_menu_item(index, device)
            else:  # was just unpaired or unplugged
                if index is not None:
                    _remove_device(index)

        _icon.empty.property_set_bool("visible", not _devices_info)

    global _picked_device
    if (not _picked_device or _last_scroll == 0) and device is not None and device.kind is not None:
        # if it's just a receiver update, it's unlikely the picked device would change
        _picked_device = _pick_device_with_lowest_battery()

    _update_tray_icon()

    if not _icon.timeout:
        _icon.set_status("Active" if _devices_info else "Passive")
