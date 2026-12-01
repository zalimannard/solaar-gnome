from types import SimpleNamespace
from unittest.mock import Mock

import gi
import pytest

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk
from logitech_receiver import settings
from solaar.ui import config_panel
from solaar.ui import window

pytestmark = pytest.mark.skipif(not Gtk.init_check(), reason="requires Gtk")


@pytest.fixture
def device_window(monkeypatch):
    # Execute reads and writes synchronously against in-memory devices.
    monkeypatch.setattr(config_panel, "ui_async", lambda method, *args: method(*args))
    window.init(True, False)
    yield window._window
    window.destroy()


def make_device(name, path):
    device = SimpleNamespace(
        name=name, codename=name, path=path, number=255, receiver=None, online=True,
        kind="mouse", serial=None, unitId=None, persister=None, link_encrypted=True,
        battery_info=SimpleNamespace(level=80, voltage=None, next_level=None, light_level=None, charging=lambda: False),
    )
    device.settings = []
    for key, label in [("dpi", "Pointer speed"), ("smooth-scroll", "Smooth scrolling")]:
        device.settings.append(SimpleNamespace(
            _device=device, name=key, label=label, description="", display=True, kind=settings.Kind.TOGGLE,
            read=Mock(return_value=False), write=Mock(side_effect=lambda value: value),
        ))
    return device


def test_filter_and_switch_device(device_window):
    first = make_device("Mouse A", "/mock/first")
    second = make_device("Mouse B", "/mock/second")
    window.update(first)
    window.update(second)
    box = config_panel._box
    box.search.set_text("DPI")
    box.search.emit("search-changed")
    assert [row.setting.name for row in config_panel._items.values() if row.get_visible()] == ["dpi"]
    box.search.set_text("missing")
    box.search.emit("search-changed")
    assert box.empty.get_visible()
    window.select(second.path, second.number)
    assert not box.search.get_text()
    assert not box.empty.get_visible()
    assert all(row.setting._device is second for row in config_panel._items.values() if row.get_visible())
    control = config_panel._items[(second.path, second.number, "smooth-scroll")]._control
    while GLib.MainContext.default().pending():
        GLib.MainContext.default().iteration(False)
    assert control.get_sensitive()
    control.set_active(True)
    second.settings[1].write.assert_called_once_with(True)
    first.settings[1].write.assert_not_called()


def test_empty_status_and_direct_device_actions(device_window):
    device = make_device("Mouse", "/mock/direct")
    device.link_encrypted = None
    device.battery_info.level = None
    device.read_battery = Mock()
    device.settings = []
    window.update(device)
    assert not window._info._device.status.get_visible()
    assert not window._info._buttons._unpair.get_visible()
    assert config_panel._box.empty.get_visible()


def test_rule_menu_save_reload_and_discard(device_window, tmp_path, monkeypatch):
    from logitech_receiver import diversion
    from solaar.ui import diversion_rules

    path = str(tmp_path / "device-settings" / "rules.yaml")
    save = diversion._save_config_rule_file
    monkeypatch.setattr(diversion, "_file_path", path)
    monkeypatch.setattr(diversion, "_save_config_rule_file", lambda: save(path))
    monkeypatch.setattr(diversion, "rules", diversion.rules)
    diversion.load_config_rule_file()
    editor = diversion_rules.DiversionDialog(diversion_rules.ActionMenu)
    try:
        menu = editor._action_menu.selection_menu()
        menu[0].activate()
        assert editor.dirty
        editor.save_btn.emit("clicked")
        assert not editor.dirty
        editor._reload_yaml_file()
        assert len(diversion.rules.components[0].components) == 1
        editor.view.set_cursor(Gtk.TreePath.new_first())
        menu = editor._action_menu.selection_menu()
        menu[0].activate()
        assert len(diversion.rules.components[0].components) == 2
        editor.discard_btn.emit("clicked")
        assert not editor.dirty
        assert len(diversion.rules.components[0].components) == 1
    finally:
        editor.window.destroy()


def test_technical_details_leave_scrolled_settings_in_place(device_window, monkeypatch):
    from copy import copy
    from gi.repository import Adw

    device = make_device("Mouse", "/mock/scroll")
    for number in range(24):
        setting = copy(device.settings[1])
        setting.name = f"setting-{number}"
        device.settings.append(setting)
    monkeypatch.setattr(window, "_detail_items", lambda *_: [("Protocol", "HID++ 4.5")])
    monkeypatch.setattr(window, "ui_async", lambda fn: fn())
    window.update(device)
    scroll = config_panel._box.get_ancestor(Gtk.ScrolledWindow)
    adjustment = scroll.get_vadjustment()

    def settle():
        loop = GLib.MainLoop()
        GLib.timeout_add(200, lambda: loop.quit() or GLib.SOURCE_REMOVE)
        loop.run()

    settle()
    adjustment.set_value(120)
    assert adjustment.get_value() == 120
    before = scroll.get_height(), adjustment.get_value()
    window._info.details.emit("clicked")
    settle()
    dialog = device_window.get_visible_dialog()
    assert isinstance(dialog, Adw.Dialog)
    assert (scroll.get_height(), adjustment.get_value()) == before
    dialog.close()
    settle()
    assert (scroll.get_height(), adjustment.get_value()) == before
