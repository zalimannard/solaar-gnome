"""Small GTK 4 layout helpers shared by setting and rule editors."""

from gi.repository import Gtk


def children(widget):
    child = widget.get_first_child()
    while child is not None:
        following = child.get_next_sibling()
        yield child
        child = following


def pack(box, child, expand=False, *, end=False):
    """Place a control before the trailing action group in a box."""
    if expand:
        if box.get_orientation() == Gtk.Orientation.VERTICAL:
            child.set_vexpand(True)
        else:
            child.set_hexpand(True)
    following = next((c for c in children(box) if getattr(c, "_trailing", False)), None)
    if following:
        box.insert_child_after(child, following.get_prev_sibling())
    else:
        box.append(child)
    child._trailing = end


def margins(widget, size):
    widget.set_margin_start(size)
    widget.set_margin_end(size)
    widget.set_margin_top(size)
    widget.set_margin_bottom(size)


def check_group(first, label):
    button = Gtk.CheckButton(label=label)
    if first is not None:
        button.set_group(first)
    return button
