#!/usr/bin/env python3
"""Window that receives text over Bluetooth (SPP) and saves it unchanged."""
import codecs
import os

import dbus
import dbus.mainloop.glib
import dbus.service
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

SPP_UUID = "00001101-0000-1000-8000-00805f9b34fb"
PROFILE_PATH = "/org/example/btreceive"
OUTPUT = os.path.expanduser("~/bluetooth_text.txt")


class Profile(dbus.service.Object):
    def __init__(self, bus, window):
        super().__init__(bus, PROFILE_PATH)
        self.window = window

    @dbus.service.method("org.bluez.Profile1", in_signature="oha{sv}", out_signature="")
    def NewConnection(self, device, fd, properties):
        fd = fd.take()
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.window.status.set_text("الهاتف متصل")
        GLib.io_add_watch(fd, GLib.PRIORITY_DEFAULT,
                          GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR,
                          self.on_data, decoder)

    def on_data(self, fd, condition, decoder):
        try:
            data = os.read(fd, 4096)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:
            os.close(fd)
            self.window.status.set_text("انقطع الاتصال، في انتظار الهاتف...")
            return False
        self.window.add_data(data, decoder.decode(data))
        return True

    @dbus.service.method("org.bluez.Profile1", in_signature="o", out_signature="")
    def RequestDisconnection(self, device):
        pass

    @dbus.service.method("org.bluez.Profile1", in_signature="", out_signature="")
    def Release(self):
        pass


class Window(Gtk.Window):
    def __init__(self):
        super().__init__(title="مستقبل النص")
        self.set_default_size(600, 450)
        self.set_border_width(10)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.add(box)

        self.status = Gtk.Label(label="في انتظار الهاتف...")
        box.pack_start(self.status, False, False, 0)

        self.view = Gtk.TextView()
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.buffer = self.view.get_buffer()
        scroll = Gtk.ScrolledWindow()
        scroll.add(self.view)
        box.pack_start(scroll, True, True, 0)

        row = Gtk.Box(spacing=8, homogeneous=True)
        box.pack_start(row, False, False, 0)
        for text, action in (("نسخ الكل", self.copy_all), ("مسح الشاشة", self.clear)):
            button = Gtk.Button(label=text)
            button.connect("clicked", action)
            row.pack_start(button, True, True, 0)

    def add_data(self, data, text):
        self.buffer.insert(self.buffer.get_end_iter(), text)
        mark = self.buffer.create_mark(None, self.buffer.get_end_iter(), False)
        self.view.scroll_mark_onscreen(mark)
        self.buffer.delete_mark(mark)
        try:
            with open(OUTPUT, "ab") as f:
                f.write(data)
        except OSError as e:
            self.status.set_text(f"تعذر الحفظ: {e}")

    def copy_all(self, button):
        start, end = self.buffer.get_bounds()
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(self.buffer.get_text(start, end, True), -1)
        clipboard.store()
        self.status.set_text("تم النسخ")

    def clear(self, button):
        self.buffer.set_text("")


def main():
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    window = Window()
    window.connect("destroy", Gtk.main_quit)
    try:
        bus = dbus.SystemBus()
        profile = Profile(bus, window)
        manager = dbus.Interface(bus.get_object("org.bluez", "/org/bluez"),
                                 "org.bluez.ProfileManager1")
        manager.RegisterProfile(PROFILE_PATH, SPP_UUID, {
            "Name": "Text Receiver",
            "Role": "server",
            "Channel": dbus.UInt16(22),
        })
    except dbus.DBusException as e:
        window.status.set_text("تعذر التشغيل. أغلق bt-z.py وتأكد من البلوتوث\n"
                               + e.get_dbus_message())
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
