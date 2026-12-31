#!/usr/bin/python3
"""Shared GTK4 card for the AsciiWm canvas widgets.

One visual language: the AWM v2 terminal look. Dark card, accent LED brand line,
JetBrains Mono text and 2 px frames. Every widget is an undecorated toplevel
so asciiwm can treat it as a canvas object.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import gi  # noqa: E402

gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk, GLib, Pango  # noqa: E402

import awmlib as dl  # noqa: E402
import chars  # noqa: E402
import design  # noqa: E402
import lang  # noqa: E402

design.apply_palette(dl.shell_palette(), dl.theme_accent() or design.LED)

ASCII = dl.cards_ascii()

BG = design.SURFACE
BORDER = design.BORDER
TEXT = design.TEXT
MUTED = design.MUTED
TEAL = design.LED
TEAL_DARK = design.LED_DEEP
ORANGE = design.WARN
RED = design.LED
BLUE = '#e7e3d8'


def card_css(scale=1.0):
    return design.card_css(scale)


CSS = card_css(1.0)

_provider = None


def _init_css():
    global _provider
    if _provider is None:
        design.apply_palette(dl.shell_palette(), dl.theme_accent() or design.LED)
        _provider = Gtk.CssProvider()
        _provider.load_from_string(card_css(dl.ui_scale()) + (chars.CARD if ASCII else ''))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), _provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)


def guard(name: str):
    """A widget is only meaningful inside the nested compositor."""
    if os.environ.get('XDG_CURRENT_DESKTOP') != 'asciiwm' and not os.environ.get('AWM_WIDGET_ALLOW_HOST'):
        sys.exit(f'awm-{name}: start this inside AsciiWm (awmw open {name})')


def env_size(default):
    """Card size from WIDGET_SIZE JSON ({"width", "height"} or [w, h])."""
    raw = os.environ.get('WIDGET_SIZE')
    if not raw:
        return default
    try:
        value = json.loads(raw)
    except ValueError:
        return default
    if isinstance(value, dict):
        pair = (value.get('width'), value.get('height'))
    elif isinstance(value, (list, tuple)) and len(value) >= 2:
        pair = (value[0], value[1])
    else:
        return default
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in pair):
        return int(pair[0]), int(pair[1])
    return default


class Card:
    def __init__(self, name: str, brand: str, title: str, size=(320, 320),
                 resizable=False, close_escape=False):
        guard(name)
        self.app_id = os.environ.get('WIDGET_APP_ID') or f'awm-{name}'
        GLib.set_prgname(self.app_id)
        Gtk.init()
        lang.follow()
        _init_css()
        self.name = name
        self.win = Gtk.Window(title=f'AsciiWm · {title}', decorated=False)
        self.win.set_resizable(resizable)
        self.win.set_default_size(*env_size(size))
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=['card'])
        self.win.set_child(chars.dressed(self.card) if ASCII else self.card)

        self.head = Gtk.Box(spacing=8, css_classes=['head'])
        self.card.append(self.head)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        left.set_hexpand(True)
        left.set_cursor(Gdk.Cursor.new_from_name('grab'))
        left.append(Gtk.Label(label=brand, xalign=0, css_classes=['brand']))
        left.append(Gtk.Label(label=title, xalign=0, css_classes=['title']))
        drag = Gtk.GestureClick(button=1)
        drag.connect('pressed', self._begin_move)
        left.add_controller(drag)
        self.head.append(left)
        self.actions = Gtk.Box(spacing=4, valign=Gtk.Align.START)
        self.head.append(self.actions)
        close = Gtk.Button(label='[x]' if ASCII else '×', css_classes=['close'], valign=Gtk.Align.START)
        close.connect('clicked', lambda *_: self.win.close())
        self.head.append(close)

        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=['body'])
        self.card.append(self.body)
        self.win.connect('close-request', lambda *_: self._quit())
        self._loop = None
        if close_escape:
            key = Gtk.EventControllerKey()
            key.connect('key-pressed', self._escape)
            self.win.add_controller(key)

    def _begin_move(self, gesture, _n, x, y):
        surf = self.win.get_surface()
        dev = gesture.get_current_event_device()
        ev = gesture.get_current_event()
        if surf and isinstance(surf, Gdk.Toplevel) and dev and ev:
            surf.begin_move(dev, 1, x, y, ev.get_time())

    def _escape(self, _c, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape:
            self.win.close()
            return True
        return False

    def _quit(self):
        self.remember_position()
        if self._loop:
            self._loop.quit()
        return False

    def remember_position(self):
        """Keep this widget's canvas place for the next open."""
        try:
            own = dl.window_by_app(self.app_id, dl.state() or {})
            pos = own.get('position') if own else None
            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                dl.remember_widget_position(self.name, pos[0], pos[1])
                if self.app_id != f'awm-{self.name}':
                    try:
                        import widget_gallery as wg
                        wg.remember_copy_position(self.app_id, pos[0], pos[1])
                    except Exception:
                        pass
        except Exception:
            pass

    def present(self, loop=None):
        self._loop = loop
        self.win.present()
        if loop:
            loop.run()

    def action(self, button):
        self.actions.append(button)


def label(text='', cls=None, xalign=0, wrap=False, markup=False):
    lab = Gtk.Label(xalign=xalign, css_classes=[cls] if cls else [])
    if markup:
        lab.set_markup(text)
    else:
        lab.set_text(text)
    if wrap:
        lab.set_wrap(True)
        lab.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    return lab


def figure(text='', size=58):
    """The one big number of a card."""
    if ASCII and chars.painter():
        return chars.Big(text, size, TEXT)
    return label(text, 'big')


def clipped(text='', style=None):
    lab = label(text, style)
    lab.set_ellipsize(Pango.EllipsizeMode.END)
    lab.set_hexpand(True)
    lab.set_max_width_chars(24)
    return lab


def buttons(*pairs):
    box = row(6)
    box.set_homogeneous(True)
    items = []
    for text, fn in pairs:
        b = Gtk.Button(label=text)
        b.connect('clicked', lambda _, call=fn: call())
        box.append(b)
        items.append(b)
    return box, items


class Poll:
    """Keep subprocesses off GTK. Serialize button actions with refreshes."""
    def __init__(self, seconds, read, draw):
        from concurrent.futures import ThreadPoolExecutor
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.read, self.draw, self.pending = read, draw, 0
        self.tick()
        GLib.timeout_add_seconds(seconds, self.tick)

    def tick(self, action=None):
        if self.pending and not action or self.pending >= 5:
            return True
        self.pending += 1
        def run():
            ok = action() if action else None
            return self.read(), ok
        self.pool.submit(run).add_done_callback(lambda f: GLib.idle_add(self.done, f))
        return True

    def done(self, f):
        self.pending -= 1
        self.draw(*f.result())
        return False


def row(spacing=8, cls=None):
    return Gtk.Box(spacing=spacing, css_classes=[cls] if cls else [])


def rounded_rect(cr, x, y, w, h, r):
    if r <= 0:
        cr.rectangle(x, y, w, h)
        return
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5708, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
    cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
    cr.arc(x + r, y + r, r, 3.1416, 4.7124)
    cr.close_path()


def cairo_rgba(hex_color: str, alpha: float = 1.0):
    h = hex_color.lstrip('#')
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, alpha)


def scrolling(card):
    panel = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
    items = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    panel.set_child(items)
    card.body.append(panel)
    return items


def empty(box):
    while (child := box.get_first_child()) is not None:
        box.remove(child)


def task(work, finish):
    import threading
    import subprocess
    def run():
        try:
            result = work()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            result = None
        GLib.idle_add(finish, result)
    threading.Thread(target=run, daemon=True).start()


def region_image(card, finish):
    import snip
    import tempfile
    from pathlib import Path
    import subprocess as sp
    def select():
        state = dl.state() or {}
        own = dl.window_by_app(card.app_id, state)
        if not own or own.get('pid') != os.getpid():
            return None
        wid = str(own['id'])
        already = own in state.get('pinned', [])
        if not already and not dl.msg_ok('pin', '--id', wid, 'true'):
            return None
        data = b''
        try:
            with tempfile.TemporaryDirectory(dir=dl.runtime(), prefix='awm-region-') as tmp:
                path = Path(tmp)/'selection.png'
                sp.run([ROOT/'awm', 'snip', '--no-copy', '--quiet', path],
                       check=True, timeout=110, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
                data = snip.read_png(path) if path.exists() else b''
                return data
        finally:
            if not already and (card.name != 'pin' or not data):
                dl.msg_ok('pin', '--id', wid, 'false')
    task(select, finish)
