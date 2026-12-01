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

from enum import IntEnum

import gi

from gi.repository.GObject import TYPE_PYOBJECT
from logitech_receiver import hidpp10_constants
from logitech_receiver.common import LOGITECH_VENDOR_ID
from logitech_receiver.common import NamedInt

from solaar import NAME
from solaar.i18n import _
from solaar.ui.widgets import margins, pack
from solaar.i18n import ngettext

from . import action
from . import config_panel
from . import diversion_rules
from . import icons
from .about import about
from .common import ui_async

gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gio  # NOQA: E402
from gi.repository import GLib  # NOQA: E402
from gi.repository import Adw  # NOQA: E402
from gi.repository import Gtk  # NOQA: E402
from gi.repository import Pango  # NOQA: E402

logger = logging.getLogger(__name__)

class Column(IntEnum):
    """Columns of tree model."""

    PATH = 0
    NUMBER = 1
    ACTIVE = 2
    NAME = 3
    ICON = 4
    STATUS_TEXT = 5
    STATUS_ICON = 6
    DEVICE = 7


_COLUMN_TYPES = (str, int, bool, str, str, str, str, TYPE_PYOBJECT)
assert len(_COLUMN_TYPES) == len(Column)


def _create_receiver_panel():
    p = Gtk.Box.new(Gtk.Orientation.VERTICAL, 4)

    p._count = Gtk.Label(xalign=0, wrap=True)
    margins(p._count, 16)
    card = Gtk.Box()
    card.add_css_class("solaar-card")
    card.append(p._count)
    pack(p, card)

    p._scanning = Gtk.Label(label=_("Scanning") + "...")
    p._spinner = Gtk.Spinner()

    bp = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
    pack(bp, Gtk.Label(label=" "), True)
    pack(bp, p._scanning)
    pack(bp, p._spinner, end=True)
    pack(p, bp, end=True)

    return p


def _create_device_panel():
    p = Gtk.Box.new(Gtk.Orientation.VERTICAL, 16)
    status = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    status.add_css_class("solaar-card")
    pack(p, status)

    def _status_line(label_text):
        b = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 8)
        b.add_css_class("solaar-row")

        b._label = Gtk.Label(label=label_text, xalign=0)
        pack(b, b._label, True)

        b._icon = Gtk.Image()
        pack(b, b._icon)

        b._text = Gtk.Label(xalign=1, wrap=True)
        pack(b, b._text)

        return b

    p._battery = _status_line(_("Battery"))
    pack(status, p._battery)

    p._secure = _status_line(_("Wireless Link"))
    p._secure._icon.set_from_icon_name("dialog-warning-symbolic")
    pack(status, p._secure)

    p._lux = _status_line(_("Lighting"))
    pack(status, p._lux)

    p.status = status
    p._config = config_panel.create()
    pack(p, p._config, True, end=True)

    return p


def _create_buttons_box():
    bb = Gtk.Box(spacing=8, halign=Gtk.Align.END)

    def _pair_new_device(trigger):
        assert _find_selected_device_id() is not None
        receiver = _find_selected_device()
        assert receiver is not None
        assert bool(receiver)
        assert receiver.kind is None
        action.pair(_window, receiver)

    bb._pair = Gtk.Button(label=_("Pair new device"))
    bb._pair.connect("clicked", _pair_new_device)
    bb._pair.add_css_class("suggested-action")
    bb.append(bb._pair)

    def _unpair_current_device(trigger):
        assert _find_selected_device_id() is not None
        device = _find_selected_device()
        assert device is not None
        assert device.kind is not None
        action.unpair(_window, device)

    bb._unpair = Gtk.Button(label=_("Unpair"))
    bb._unpair.connect("clicked", _unpair_current_device)
    bb.append(bb._unpair)

    return bb


def _create_empty_panel():
    p = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, valign=Gtk.Align.CENTER)
    icon = Gtk.Image.new_from_icon_name("input-mouse-symbolic")
    icon.set_pixel_size(64)
    icon.add_css_class("dim-label")
    label = Gtk.Label(label=_("No supported device found"))
    p.label = label
    label.add_css_class("solaar-title")
    pack(p, icon)
    pack(p, label)
    return p


def _create_info_panel():
    p = Gtk.Box.new(Gtk.Orientation.VERTICAL, 16)

    p._title = Gtk.Label(xalign=0, wrap=True)
    p._title.add_css_class("solaar-title")
    p._icon = Gtk.Image(pixel_size=32)

    heading = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    pack(heading, p._icon)
    pack(heading, p._title, True)
    p.details = Gtk.Button(icon_name="document-properties-symbolic", valign=Gtk.Align.CENTER)
    p.details.add_css_class("flat")
    p.details.set_tooltip_text(_("Technical details"))
    p.details.update_property([Gtk.AccessibleProperty.LABEL], [_("Technical details")])
    p.details.connect("clicked", _show_details)
    heading.append(p.details)
    pack(p, heading)

    p._receiver = _create_receiver_panel()
    pack(p, p._receiver, True)

    p._device = _create_device_panel()
    pack(p, p._device, True)

    p._buttons = _create_buttons_box()
    pack(p, p._buttons, end=True)

    return p


class DeviceSidebar(Gtk.ListBox):
    def __init__(self):
        super().__init__(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=True)
        self.add_css_class("navigation-sidebar")
        self.rows = {}

    def sync(self, model):
        present = set()

        def update_row(store, path, item):
            key = store.get_value(item, Column.PATH), store.get_value(item, Column.NUMBER)
            present.add(key)
            row = self.rows.get(key)
            if row is None:
                row = Gtk.ListBoxRow()
                row.key = key
                row.icon = Gtk.Image()
                row.label = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
                row.status = Gtk.Label()
                row.status.add_css_class("caption")
                row.battery = Gtk.Image()
                line = Gtk.Box(spacing=8, margin_start=12 if path.get_depth() > 1 else 0)
                for child in (row.icon, row.label, row.status, row.battery):
                    line.append(child)
                row.set_child(line)
                self.insert(row, len(present) - 1)
                self.rows[key] = row
            row.device = store.get_value(item, Column.DEVICE)
            row.label.set_label(store.get_value(item, Column.NAME) or "")
            row.icon.set_from_icon_name(store.get_value(item, Column.ICON))
            row.status.set_label(store.get_value(item, Column.STATUS_TEXT) or "")
            icon = store.get_value(item, Column.STATUS_ICON)
            row.battery.set_from_icon_name(icon)
            row.battery.set_visible(bool(icon))
            line = row.get_child()
            if store.get_value(item, Column.ACTIVE):
                line.remove_css_class("dim-label")
            else:
                line.add_css_class("dim-label")
            return False

        model.foreach(update_row)
        for key in self.rows.keys() - present:
            self.remove(self.rows.pop(key))


def _create(delete_action):
    _tree.connect("row-selected", _device_selected)
    tree_scroll = Gtk.ScrolledWindow(vexpand=True, child=_tree, hscrollbar_policy=Gtk.PolicyType.NEVER)
    sidebar = Adw.ToolbarView()
    sidebar.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title=_("Devices"))))
    sidebar.set_content(tree_scroll)
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    content.add_css_class("solaar-content")
    content.append(_info)
    content.append(_empty)
    _info.set_vexpand(True)
    _empty.set_vexpand(True)
    _info.hide()

    split = Adw.NavigationSplitView()
    split.set_sidebar(Adw.NavigationPage.new(sidebar, _("Devices")))
    toolbar = Adw.ToolbarView()
    header = Adw.HeaderBar(title_widget=Adw.WindowTitle(title=NAME))
    rules = Gtk.Button(label=_("Rule Editor"))
    rules.connect("clicked", lambda *_: diversion_rules.show_window(_model))
    header.pack_start(rules)
    menu = Gio.Menu()
    window = Adw.Window(title=NAME, default_width=920, default_height=650)
    group = Gio.SimpleActionGroup()
    for name, label, callback in [("about", _("About %s") % NAME, about.show), ("quit", _("Quit %s") % NAME, destroy)]:
        item = Gio.SimpleAction.new(name, None)
        item.connect("activate", lambda _action, _param, cb: cb())
        group.add_action(item)
        menu.append(label, "solaar." + name)
    window.insert_action_group("solaar", group)
    header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, tooltip_text=_("Application menu")))
    toolbar.add_top_bar(header)
    toolbar.set_content(Adw.Clamp(child=content, maximum_size=860, tightening_threshold=630))
    split.set_content(Adw.NavigationPage.new(toolbar, NAME))
    _tree.connect("row-activated", lambda *_: split.set_show_content(True))
    window.set_content(split)
    window.set_size_request(320, 300)
    breakpoint = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 660sp"))
    breakpoint.add_setter(split, "collapsed", True)
    window.add_breakpoint(breakpoint)
    window.connect("close-request", delete_action)
    return window


def _find_selected_device():
    row = _tree.get_selected_row()
    return row.device if row else None


def _find_selected_device_id():
    row = _tree.get_selected_row()
    return row.key if row else None


def _device_selected(_sidebar, row):
    _update_info_panel(row.device if row else None, full=True)


def _receiver_row(receiver_path, receiver=None):
    assert receiver_path
    item = _model.get_iter_first()
    while item:
        # first row matching the path must be the receiver one
        if _model.get_value(item, Column.PATH) == receiver_path:
            return item
        item = _model.iter_next(item)

    if not item and receiver:
        icon_name = icons.device_icon_name(receiver.name)
        status_text = None
        status_icon = None
        row_data = (receiver_path, 0, True, receiver.name, icon_name, status_text, status_icon, receiver)
        assert len(row_data) == len(_COLUMN_TYPES)
        logger.debug("new receiver row %s", row_data)
        item = _model.append(None, row_data)

    return item or None


def _device_row(receiver_path, device_number, device=None):
    assert device_number is not None
    if receiver_path is None:
        return None

    receiver_row = _receiver_row(receiver_path, None if device is None else device.receiver)
    if device_number == 0xFF or device_number == 0x0:  # direct-connected device, receiver row is device row
        if receiver_row:
            return receiver_row
        item = None
        new_child_index = 0
    else:
        item = _model.iter_children(receiver_row)
        new_child_index = 0
        while item:
            if _model.get_value(item, Column.PATH) != receiver_path:
                logger.warning(
                    "path for device row %s different from path for receiver %s",
                    _model.get_value(item, Column.PATH),
                    receiver_path,
                )
            item_number = _model.get_value(item, Column.NUMBER)
            if item_number == device_number:
                return item
            if item_number > device_number:
                item = None
                break
            new_child_index += 1
            item = _model.iter_next(item)

    if not item and device:
        icon_name = icons.device_icon_name(device.name, device.kind)
        status_text = None
        status_icon = None
        row_data = (
            receiver_path,
            device_number,
            bool(device.online),
            device.codename,
            icon_name,
            status_text,
            status_icon,
            device,
        )
        assert len(row_data) == len(_COLUMN_TYPES)
        logger.debug("new device row %s at index %d", row_data, new_child_index)
        item = _model.insert(receiver_row, new_child_index, row_data)

    return item or None


def select(receiver_path, device_number=None):
    assert _window
    assert receiver_path is not None
    if device_number is None:
        item = _receiver_row(receiver_path)
    else:
        item = _device_row(receiver_path, device_number)
    if item:
        _tree.sync(_model)
        key = receiver_path, _model.get_value(item, Column.NUMBER)
        _tree.select_row(_tree.rows[key])
    else:
        logger.warning("select(%s, %s) failed to find an item", receiver_path, device_number)


def _hide(w, _ignore=None):
    assert w == _window
    w.hide()
    return True


def popup(trigger=None, receiver_path=None, device_id=None):
    if receiver_path:
        select(receiver_path, device_id)
    _window.present()
    return True


def toggle(trigger=None):
    if _window.get_visible():
        _hide(_window)
    else:
        _window.present()


def _detail_items(device, read_all=False):
    # If read_all is False, only return stuff that is ~100% already
    # cached, and involves no HID++ calls.

    yield _("Path"), device.path
    if device.kind is None:
        yield _("USB ID"), f"{LOGITECH_VENDOR_ID:04x}:" + device.product_id

        if read_all:
            yield _("Serial"), device.serial
        else:
            yield _("Serial"), "..."

    else:
        # yield ('Codename', device.codename)
        yield _("Index"), device.number
        if device.wpid:
            yield _("Wireless PID"), device.wpid
        if device.product_id:
            yield _("Product ID"), f"{LOGITECH_VENDOR_ID:04x}:" + device.product_id
        hid_version = device.protocol
        cent_proto = getattr(device, "_centurion_protocol", None)
        if cent_proto:
            yield _("Protocol"), f"Centurion {cent_proto[0]}.{cent_proto[1]}"
        elif hid_version:
            yield _("Protocol"), f"HID++ {hid_version:1.1f}"
        else:
            yield _("Protocol"), _("Unknown")
        if read_all and device.polling_rate:
            yield _("Polling rate"), device.polling_rate

        if read_all or not device.online:
            yield _("Serial"), device.serial
        else:
            yield _("Serial"), "..."
        if read_all and device.unitId and device.unitId != device.serial:
            yield _("Unit ID"), device.unitId

    if read_all:
        if device.firmware:
            for fw in list(device.firmware):
                yield "  " + _(str(fw.kind)), (fw.name + " " + fw.version).strip()
    elif device.kind is None or device.online:
        yield f"  {_('Firmware')}", "..."

    flag_bits = device.notification_flags
    if flag_bits is not None:
        flag_names = hidpp10_constants.flags_to_str(flag_bits, fallback=f"({_('none')})")
        yield _("Notifications"), flag_names


def _show_details(button):
    device = _find_selected_device()
    if not device:
        return
    dialog = Adw.Dialog(title=_("Technical details"), content_width=460, content_height=380)
    view = Adw.ToolbarView()
    view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title=_("Technical details"), subtitle=device.name)))
    group = Adw.PreferencesGroup(margin_start=16, margin_end=16, margin_top=12, margin_bottom=16)
    scroll = Gtk.ScrolledWindow(child=group, hscrollbar_policy=Gtk.PolicyType.NEVER)
    view.set_content(scroll)
    dialog.set_child(view)
    rows = []

    def render(items):
        for row in rows:
            group.remove(row)
        rows.clear()
        for name, value in items:
            text = str(value).replace("\x00", "").strip() if value is not None else ""
            if text:
                row = Adw.ActionRow(title=name.strip(), subtitle=text, subtitle_selectable=True, use_markup=False)
                group.add(row)
                rows.append(row)
        return GLib.SOURCE_REMOVE

    def complete(items):
        if dialog.get_parent() is not None:
            render(items)
        return GLib.SOURCE_REMOVE

    def read():
        GLib.idle_add(complete, list(_detail_items(device, True)))

    cached_only = device.kind is None or device.online
    render(_detail_items(device, not cached_only))
    dialog.present(button)
    if cached_only:
        ui_async(read)


def _update_receiver_panel(receiver, panel, buttons, full=False):
    assert receiver

    devices_count = len(receiver)

    paired_text = (
        _(_("No device paired."))
        if devices_count == 0
        else ngettext("%(count)s paired device.", "%(count)s paired devices.", devices_count) % {"count": devices_count}
    )

    if receiver.max_devices > 0:
        paired_text += (
            "\n\n<small>%s</small>"
            % ngettext(
                "Up to %(max_count)s device can be paired to this receiver.",
                "Up to %(max_count)s devices can be paired to this receiver.",
                receiver.max_devices,
            )
            % {"max_count": receiver.max_devices}
        )
    elif devices_count > 0:
        paired_text += f"\n\n<small>{_('Only one device can be paired to this receiver.')}</small>"
    pairings = receiver.remaining_pairings()
    if pairings is not None and pairings >= 0:
        paired_text += "\n<small>%s</small>" % (
            ngettext("This receiver has %d pairing remaining.", "This receiver has %d pairings remaining.", pairings)
            % pairings
        )

    panel._count.set_markup(paired_text)

    is_pairing = receiver.pairing.lock_open
    if is_pairing:
        panel._scanning.set_visible(True)
        if not panel._spinner.get_visible():
            panel._spinner.start()
        panel._spinner.set_visible(True)
    else:
        panel._scanning.set_visible(False)
        if panel._spinner.get_visible():
            panel._spinner.stop()
        panel._spinner.set_visible(False)

    panel.set_visible(True)

    # b._insecure.set_visible(False)
    buttons._unpair.set_visible(False)

    if (
        not is_pairing
        and (receiver.remaining_pairings() is None or receiver.remaining_pairings() != 0)
        and (receiver.re_pairs or devices_count < receiver.max_devices)
    ):
        buttons._pair.set_sensitive(True)
    else:
        buttons._pair.set_sensitive(False)

    buttons._pair.set_visible(True)
    buttons.show()


def _update_device_panel(device, panel, buttons, full=False):
    assert device
    is_online = bool(device.online)
    panel._config.set_sensitive(is_online)

    if device.battery_info is None or device.battery_info.level is None:
        device.read_battery()

    battery_level = device.battery_info.level if device.battery_info is not None else None
    battery_voltage = device.battery_info.voltage if device.battery_info is not None else None
    if battery_level is None and battery_voltage is None:
        panel._battery.set_visible(False)
    else:
        panel._battery.set_visible(True)
        battery_next_level = device.battery_info.next_level
        charging = device.battery_info.charging() if device.battery_info is not None else None
        icon_name = icons.battery_symbolic(battery_level, charging)
        panel._battery._icon.set_from_icon_name(icon_name)
        panel._battery._icon.set_sensitive(True)
        panel._battery._text.set_sensitive(is_online)

        if battery_voltage is not None:
            panel._battery._label.set_text(_("Battery Voltage"))
            text = f"{int(battery_voltage)}mV"
            tooltip_text = _("Voltage reported by battery")
        else:
            panel._battery._label.set_text(_("Battery Level"))
            text = ""
            tooltip_text = _("Approximate level reported by battery")
        if battery_voltage is not None and battery_level is not None:
            text += ", "
        if battery_level is not None:
            text += _(str(battery_level)) if isinstance(battery_level, NamedInt) else f"{int(battery_level)}%"
        if battery_next_level is not None and not charging:
            if isinstance(battery_next_level, NamedInt):
                text += "<small> (" + _("next reported ") + _(str(battery_next_level)) + ")</small>"
            else:
                text += "<small> (" + _("next reported ") + f"{int(battery_next_level)}%" + ")</small>"
            tooltip_text = tooltip_text + _(" and next level to be reported.")
        if is_online:
            if charging:
                text += f" <small>({_('charging')})</small>"
        else:
            text += f" <small>({_('last known')})</small>"

        panel._battery._text.set_markup(text)
        panel._battery.set_tooltip_text(tooltip_text)

    if device.link_encrypted is None:
        panel._secure.set_visible(False)
    elif is_online:
        panel._secure.set_visible(True)
        panel._secure._icon.set_visible(True)
        if device.link_encrypted is True:
            panel._secure._text.set_text(_("encrypted"))
            panel._secure._icon.set_from_icon_name("security-high-symbolic")
            panel._secure.set_tooltip_text(_("The wireless link between this device and its receiver is encrypted."))
        else:
            panel._secure._text.set_text(_("not encrypted"))
            panel._secure._icon.set_from_icon_name("security-low-symbolic")
            panel._secure.set_tooltip_text(
                _(
                    "The wireless link between this device and its receiver is not encrypted.\n"
                    "This is a security issue for pointing devices, and a major security issue for text-input devices."
                )
            )
    else:
        panel._secure.set_visible(True)
        panel._secure._icon.set_visible(False)
        panel._secure._text.set_markup(f"<small>{_('offline')}</small>")
        panel._secure.set_tooltip_text("")

    if is_online:
        light_level = device.battery_info.light_level if device.battery_info is not None else None
        if light_level is None:
            panel._lux.set_visible(False)
        else:
            panel._lux._icon.set_from_icon_name("display-brightness-symbolic")
            panel._lux._text.set_text(_("%(light_level)d lux") % {"light_level": light_level})
            panel._lux.set_visible(True)
    else:
        panel._lux.set_visible(False)

    panel.status.set_visible(any(row.get_visible() for row in panel.status))
    buttons._pair.set_visible(False)
    buttons._unpair.set_sensitive(device.receiver.may_unpair if device.receiver else False)
    buttons._unpair.set_visible(device.receiver is not None)
    buttons.set_visible(device.receiver is not None)

    panel.set_visible(True)

    if full:
        config_panel.update(device, is_online)


def _update_info_panel(device, full=False):
    if device is None:
        # no selected device, show the 'empty' panel
        _info.set_visible(False)
        _empty.set_visible(True)
        return

    # a receiver must be valid
    # a device must be paired
    assert device

    _info._title.set_text(device.name)
    icon_name = icons.device_icon_name(device.name, device.kind)
    _info._icon.set_from_icon_name(icon_name)

    if device.kind is None:
        _info._device.set_visible(False)
        _info._icon.set_sensitive(True)
        _info._title.set_sensitive(True)
        _update_receiver_panel(device, _info._receiver, _info._buttons, full)
    else:
        _info._receiver.set_visible(False)
        is_online = bool(device.online)
        _info._icon.set_sensitive(is_online)
        _info._title.set_sensitive(is_online)
        _update_device_panel(device, _info._device, _info._buttons, full)

    _empty.set_visible(False)
    _info.set_visible(True)



_model = None
_tree = None
_info = None
_empty = None
_window = None


def init(show_window, hide_on_close):
    Adw.init()
    Gtk.Window.set_default_icon_name("solaar-gnome")

    global _model, _tree, _info, _empty, _window
    _model = Gtk.TreeStore(*_COLUMN_TYPES)
    _tree = DeviceSidebar()
    _info = _create_info_panel()
    _empty = _create_empty_panel()
    _window = _create(_hide if hide_on_close else destroy)
    if show_window:
        _window.present()


def destroy(_ignore1=None, _ignore2=None):
    global _model, _tree, _info, _empty, _window
    w, _window = _window, None
    w.destroy()
    w = None
    config_panel.destroy()

    _empty = None
    _info = None
    _tree = None
    _model = None


def update(device, need_popup=False, refresh=False):
    if _window is None:
        return

    assert device is not None

    if need_popup:
        popup()

    selected_device_id = _find_selected_device_id()

    if device.kind is None:  # receiver
        # receiver
        is_alive = bool(device)
        item = _receiver_row(device.path, device if is_alive else None)

        if is_alive and item:
            was_pairing = bool(_model.get_value(item, Column.STATUS_ICON))
            is_pairing = (not device.isDevice) and bool(device.pairing.lock_open)
            _model.set_value(item, Column.STATUS_ICON, "network-wireless-symbolic" if is_pairing else None)

            if selected_device_id == (device.path, 0):
                full_update = need_popup or was_pairing != is_pairing
                _update_info_panel(device, full=full_update)

        elif item:
            _model.remove(item)

    else:
        path = device.receiver.path if device.receiver is not None else device.path
        assert device.number is not None and device.number >= 0, f"invalid device number{str(device.number)}"
        item = _device_row(path, device.number, device if bool(device) else None)

        if bool(device) and item:
            update_device(device, item, selected_device_id, need_popup, full=refresh)
        elif item:
            _model.remove(item)
            config_panel.clean(device)

    _tree.sync(_model)
    _empty.label.set_text(_("Select a device") if len(_model) else _("No supported device found"))


def update_device(device, item, selected_device_id, need_popup, full=False):
    was_online = _model.get_value(item, Column.ACTIVE)
    is_online = bool(device.online)
    _model.set_value(item, Column.ACTIVE, is_online)

    battery_level = device.battery_info.level if device.battery_info is not None else None
    battery_voltage = device.battery_info.voltage if device.battery_info is not None else None
    if battery_level is None:
        _model.set_value(item, Column.STATUS_TEXT, None)
        _model.set_value(item, Column.STATUS_ICON, None)
    else:
        if battery_voltage is not None and False:  # Use levels instead of voltage here
            status_text = f"{int(battery_voltage)}mV"
        elif isinstance(battery_level, NamedInt):
            status_text = _(str(battery_level))
        else:
            status_text = f"{int(battery_level)}%"
        _model.set_value(item, Column.STATUS_TEXT, status_text)

        charging = device.battery_info.charging() if device.battery_info is not None else None
        icon_name = icons.battery_symbolic(battery_level, charging)
        _model.set_value(item, Column.STATUS_ICON, icon_name)

    _model.set_value(item, Column.NAME, device.codename)

    if selected_device_id is None or need_popup:
        select(device.receiver.path if device.receiver else device.path, device.number)
    elif selected_device_id == (device.receiver.path if device.receiver else device.path, device.number):
        full_update = full or was_online != is_online
        _update_info_panel(device, full=full_update)


def find_device(serial):
    assert serial, "need serial number or unit ID to find a device"
    result = None

    def check(_store, _treepath, row):
        nonlocal result
        device = _model.get_value(row, Column.DEVICE)
        if device and device.kind and (device.unitId == serial or device.serial == serial):
            result = device
            return True

    _model.foreach(check)
    return result
