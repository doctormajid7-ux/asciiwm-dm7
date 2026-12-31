#!/usr/bin/python3
"""AsciiWm status bar: five floating islands over the canvas.

Everything is drawn from characters that follow the pointer (bar_skin.py); Settings can switch that off.

  left    zoom ring and a live radar of the whole canvas (click to fly there)
  tools   apps, widgets, screenshot, record, clipboard, read text, colours, notes, calculator, focus mode
  middle  the focused window, then every open window as its own icon
  links   system tray, weather, network speed, Wi-Fi, Bluetooth, keep awake, updates
  right   media, CPU, memory, GPU, volume, mic, brightness, battery, background, clock, settings, power

It hangs from any edge of the screen. At the left or right the same islands stand on top of each other,
without the words that need room. Settings writes the choice; the bar then starts itself again.

State is pushed by the canvas event stream, so the radar moves with the camera
and an idle canvas costs nothing. The accent follows the running background and
the surfaces follow the illogical-impulse palette when that shell is installed.
"""
import fcntl
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time

LIB = 'libgtk4-layer-shell.so.0'
if 'libgtk4-layer-shell' not in os.environ.get('LD_PRELOAD', ''):
    _env = dict(os.environ)
    _env['LD_PRELOAD'] = LIB + (':' + _env['LD_PRELOAD'] if _env.get('LD_PRELOAD') else '')
    os.execve(sys.executable, [sys.executable] + sys.argv, _env)
_rest = ':'.join(p for p in os.environ.pop('LD_PRELOAD', '').split(':') if p and 'libgtk4-layer-shell' not in p)
if _rest:
    os.environ['LD_PRELOAD'] = _rest

WL = Path(os.environ['WAYLAND_DISPLAY']).name
RUNTIME = Path(os.environ['XDG_RUNTIME_DIR'])
lock = (RUNTIME / f'awm-bar-{WL}.pid').open('a+')
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit(0)
lock.truncate(0)
lock.write(str(os.getpid()))
lock.flush()

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

CHILD_ENV = dict(os.environ)
os.environ.setdefault('GTK_A11Y', 'none')
os.environ.setdefault('GSK_RENDERER', 'cairo')

import gi  # noqa: E402
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import Gtk4LayerShell as LS  # noqa: E402
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk, Gio, GLib, Pango  # noqa: E402

import awmlib as dl  # noqa: E402
import desktop_data as dd  # noqa: E402
import gadgets  # noqa: E402
import bar_date  # noqa: E402
from pulse_view import Pulse  # noqa: E402
import tray  # noqa: E402
import bar_skin as skin  # noqa: E402
from bar_skin import WARN, ascii_css, css, layout_gap  # noqa: E402
import design  # noqa: E402
import dotmatrix  # noqa: E402
from dotmatrix import LedIcon  # noqa: E402
import lang  # noqa: E402
from kit import cairo_rgba, rounded_rect  # noqa: E402

NAME = 'asciiwm.bar'
SOCK = str(RUNTIME / 'asciiwm' / f'ipc-{WL}.sock')
ASCIIWM, AWM, AWMW = (str(ROOT / n) for n in ('asciiwm', 'awm', 'awmw'))
LAUNCH = str(ROOT / 'launch')

SCENES = {layer: (name, accent) for name, (layer, accent) in dl.BACKDROPS.items()}
STILL = ('still', dl.STILL_ACCENT)
SHELL_COLORS = dl.shell_colors()
SIDE = dl.bar_side()
MODE = dl.bar_mode()
SCALE = dl.bar_scale()
TALL = SIDE in ('left', 'right')
MARGIN = 8
ICONS = 6 if TALL else 9
MOST_ICONS = 40
ZEN_MARK = 'awm-zen.json'
CAN_UPDATE = bool(shutil.which('checkupdates'))
# On a narrow screen the first of these go first. 'wide date' is the date in characters: after it comes the plain one.
DROP_ORDER = ('title', 'speed', 'ocr', 'colors', 'calc', 'brightness', 'compact media', 'notes', 'zen', 'weather', 'stats',
              'gpu', 'mic', 'background', 'updates', 'mini media', 'clipboard', 'wide date', 'media', 'date', 'radar', 'record', 'awake', 'bluetooth',
              'picker')
LAST_RESORT = ('battery', 'volume', 'wifi', 'snip')
# For the Caelestia motif: the complete bar keeps these even when the saved bar profile hides them.
CAELESTIA_FORCE = {'launcher', 'favorites', 'apps', 'title', 'tray', 'weather', 'media', 'stats', 'speed',
                   'wifi', 'bluetooth', 'volume', 'brightness', 'battery', 'date', 'power'}

FAVORITE_EXES = {
    'alt+e': ('dolphin', 'nautilus', 'thunar', 'nemo', 'pcmanfm-qt', 'pcmanfm', 'caja', 'cosmic-files'),
    'alt+b': ('firefox', 'firefox-esr', 'librewolf', 'zen-browser', 'chromium', 'chromium-browser',
              'google-chrome-stable', 'google-chrome', 'brave', 'brave-browser', 'vivaldi-stable', 'epiphany', 'falkon'),
    'alt+m': ('gnome-text-editor', 'kate', 'mousepad', 'gedit', 'xed', 'pluma', 'featherpad'),
    'alt+v': ('visual-studio-code-electron', 'code', 'code-oss', 'codium', 'zed', 'zeditor'),
}


def desktop_args(line):
    """Arguments of a desktop Exec line, without the file field codes."""
    try:
        words = shlex.split(line or '')
    except ValueError:
        words = (line or '').split()
    args = []
    for word in words:
        if word == '%i':
            continue
        word = re.sub(r'%[fFuUdDnNivm]', '', word)
        if word:
            args.append(word)
    return args


def making_room(idle=(), caelestia=False):
    """What gives way, step by step: the name of a part, or how many icons are left."""
    if caelestia:
        # Drop the extra tools first; the complete Caelestia bar keeps its status widgets.
        return (*idle, 'picker', 'gallery', 'record', 'clipboard', 'ocr', 'colors', 'notes', 'calc', 'zen',
                'background', 'updates', 'awake', 'gpu', 'mic', 'snip', 'title', 'speed', 'bluetooth', 'stats',
                'compact media', 'mini media', ICONS*2//3, 'wide date', ICONS//3, 1, 0)
    early = DROP_ORDER.index('updates')
    return (*idle, *DROP_ORDER[:early], ICONS*2//3, *DROP_ORDER[early:], ICONS//3, *LAST_RESORT, 1, 0)


def tall_css(scale=1.0):
    """On top of the others: a bar at the left or right."""
    px = design.px
    return f"""
.island {{ padding: {px(4, scale)}px; min-width: {px(42, scale)}px; min-height: 0; border-radius: {px(16, scale)}px; }}
.island button {{ padding: 0; min-height: {px(30, scale)}px; min-width: {px(30, scale)}px; }}
.island button.tool {{ padding: 0; min-height: {px(28, scale)}px; }}
.island .main {{ font-size: {px(12, scale)}px; }}
.island .weather {{ font-size: {px(12, scale)}px; }}
"""


def popover_css(p, accent, scale=1.0):
    """Thumbnail previews and the power menu, in the same Ferron x dotmatrix glass."""
    px = design.px
    accent = accent or design.LED
    return f"""
popover.power-pop {{ background: transparent; }}
popover.power-pop > contents, .thumb-preview {{
    background: {design.rgba(design.SURFACE, .985)}; color: {design.TEXT};
    border: 1px solid {design.BORDER}; border-radius: {px(18, scale)}px;
    padding: {px(8, scale)}px; box-shadow: 0 12px 34px rgba(0, 0, 0, .46); }}
.thumb-tile {{ background: transparent; border: 1px solid transparent; box-shadow: none; padding: 0;
               border-radius: {px(12, scale)}px; min-height: 0; }}
.thumb-tile:hover {{ background: {design.RAISED}; border-color: transparent; }}
.thumb-card {{ background: {design.SURFACE_2}; border: 1px solid {design.BORDER};
               border-radius: {px(12, scale)}px; padding: {px(5, scale)}px; }}
.thumb-tile:hover .thumb-card {{ border-color: {accent}; }}
.thumb-picture {{ background: {design.INK}; border-radius: {px(8, scale)}px; }}
.thumb-title {{ color: {design.TEXT}; font-size: {px(12, scale)}px;
                font-family: {design.FONT_UI}; }}
.thumb-close {{ background: {design.rgba(design.SURFACE_2, .92)}; color: {design.TEXT};
                border: 1px solid {design.BORDER}; border-radius: 99px;
                min-width: {px(22, scale)}px; min-height: {px(22, scale)}px; padding: 0; margin: {px(4, scale)}px;
                font-size: {px(12, scale)}px; font-weight: 700; box-shadow: none; }}
.thumb-close:hover {{ background: {accent}; border-color: {accent}; }}
.power-menu {{ min-width: {px(210, scale)}px; }}
.power-pop .power-menu .power-title {{ color: {design.dot_ink(accent)}; font-family: {design.FONT_DOT}; font-size: {px(11, scale)}px;
                font-weight: 900; letter-spacing: 1.4px; padding: {px(2, scale)}px {px(6, scale)}px {px(6, scale)}px; }}
.power-pop .power-menu .power-item {{ background: transparent; border: 1px solid transparent; box-shadow: none;
               padding: {px(7, scale)}px {px(9, scale)}px; border-radius: {px(10, scale)}px;
               min-height: 0; min-width: 0; color: {design.TEXT}; }}
.power-pop .power-menu .power-item:focus {{ background: transparent; border-color: transparent; box-shadow: none; outline: none; }}
.power-pop .power-menu .power-item:hover {{ background: {design.rgba(design.TEXT, .07)}; border-color: {design.rgba(design.TEXT, .09)}; }}
.power-pop .power-menu.guard .power-item:hover {{ background: transparent; border-color: transparent; }}
.power-pop .power-menu .power-item.armed {{ background: {design.rgba(accent, .18)}; border-color: {design.rgba(accent, .50)}; }}
.power-pop .power-menu .power-item.armed label {{ color: {design.LED_SOFT}; }}
.power-pop .power-menu .power-item label {{ color: {design.TEXT}; font-size: {px(13, scale)}px;
                     font-family: {design.FONT_UI}; font-weight: 500; }}
.power-pop .power-menu .power-note {{ color: {design.MUTED}; font-size: {px(11, scale)}px; margin-top: {px(4, scale)}px;
               padding: 0 {px(6, scale)}px; font-family: {design.FONT_UI}; }}
"""


def run(*cmd):
    """Fire and forget, off the main loop; waits so no zombies are left."""
    env = dict(CHILD_ENV, ASCIIWM_SOCKET=SOCK)

    def work():
        try:
            subprocess.run([str(c) for c in cmd], env=env, timeout=30, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass
    threading.Thread(target=work, daemon=True).start()


def start(*cmd):
    """Like run(), for things that stay open. Returns the process, in a group of its own."""
    try:
        proc = subprocess.Popen([str(c) for c in cmd], env=dict(CHILD_ENV, ASCIIWM_SOCKET=SOCK), start_new_session=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    threading.Thread(target=proc.wait, daemon=True).start()
    return proc


def lit(widget, on, cls='lit'):
    on = bool(on)
    if widget.has_css_class(cls) != on:
        (widget.add_css_class if on else widget.remove_css_class)(cls)


def put_text(widget, text):
    if widget.get_text() == text:
        return False
    widget.set_text(text)
    return True


def put_tip(widget, text):
    if widget.get_tooltip_text() != text:
        widget.set_tooltip_text(text)


def line(spacing=0, **kw):
    """Things along the bar: beside each other, or below each other where it stands."""
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if TALL else Gtk.Orientation.HORIZONTAL, spacing=spacing, **kw)


def label(cls, text='', chars=0):
    lab = Gtk.Label(label=text, xalign=.5 if TALL else 0, css_classes=cls.split())
    if TALL:
        lab.set_justify(Gtk.Justification.CENTER)
    if chars:
        lab.set_ellipsize(Pango.EllipsizeMode.END)
        lab.set_width_chars(chars)
        lab.set_max_width_chars(chars)
    return lab


def button(child, tip, action, cls=''):
    b = Gtk.Button(child=child, css_classes=cls.split(), valign=Gtk.Align.CENTER, tooltip_text=tip)
    b.connect('clicked', lambda *_: action())
    return b


def on_press(widget, number, action):
    g = Gtk.GestureClick(button=number, propagation_phase=Gtk.PropagationPhase.CAPTURE)
    g.connect('released', lambda _g, _n, x, y: action(x, y))
    widget.add_controller(g)


def on_scroll(widget, action):
    c = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL |
                                  Gtk.EventControllerScrollFlags.DISCRETE)
    c.connect('scroll', lambda _c, _dx, dy: bool(dy) and (action(dy < 0) or True))
    widget.add_controller(c)


class Pairs(Gtk.Grid):
    """Buttons two by two, without gaps where one is hidden."""
    def __init__(self, buttons):
        super().__init__(column_homogeneous=True)
        self.buttons, self.shown = buttons, []

    def arrange(self):
        shown = [b for b in self.buttons if b.get_visible()]
        if shown != self.shown:
            for b in self.shown:
                self.remove(b)
            for n, b in enumerate(shown):
                self.attach(b, n % 2, n // 2, 1, 1)
            self.shown = shown


class Ring(Gtk.Overlay):
    """A gauge with a symbol, or a short word when the symbol font is missing."""
    def __init__(self, bar, glyph='', word='', size=28):
        super().__init__(valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.base_size = size
        px = max(20, round(size * bar.scale))
        self.bar, self.value, self.warn = bar, 0.0, False
        bar.rings.append(self)
        self.area = Gtk.DrawingArea(content_width=px, content_height=px)
        self.area.set_draw_func(self.draw)
        self.set_child(self.area)
        self.text = label('glyph' if bar.symbols else 'word')
        self.text.set_halign(Gtk.Align.CENTER)
        self.text.set_valign(Gtk.Align.CENTER)
        self.add_overlay(self.text)
        self.icon = None
        self.shown = None
        if not bar.ascii and dotmatrix.has_icon(glyph):
            self.icon = LedIcon(glyph, max(12, round(px * .64)), color=design.TEXT, glow=False)
            self.add_overlay(self.icon)
        self.symbol(glyph, word)

    def resize(self, px):
        self.area.set_content_width(px)
        self.area.set_content_height(px)
        if self.icon is not None:
            self.icon.set_pixel_size(max(12, round(px * .64)))

    def symbol(self, glyph, word):
        if self.shown == (glyph, word):
            return
        self.shown = (glyph, word)
        if not self.bar.ascii and self.icon is None and dotmatrix.has_icon(glyph):
            px = max(20, round(self.base_size * self.bar.scale))
            self.icon = LedIcon(glyph, max(12, round(px * .64)), color=design.TEXT, glow=False)
            self.add_overlay(self.icon)
        if self.icon is not None and dotmatrix.has_icon(glyph):
            self.icon.set_symbol(glyph)
            self.icon.set_visible(True)
            self.text.set_visible(False)
        else:
            if self.icon is not None:
                self.icon.set_visible(False)
            self.text.set_css_classes(['glyph' if self.bar.symbols else 'word'])
            self.text.set_text(glyph if self.bar.symbols else word)
            self.text.set_visible(True)

    def dot_text(self, text, cls='ring-word'):
        self.shown = None
        if self.icon is not None:
            self.icon.set_visible(False)
        if self.text.get_css_classes() != [cls]:
            self.text.set_css_classes([cls])
        text = str(text)
        if self.text.get_text() != text:
            self.text.set_text(text)
        if not self.text.get_visible():
            self.text.set_visible(True)

    def number(self, text):
        self.dot_text(text, 'num')

    def update(self, value, warn=False):
        value = max(0.0, min(1.0, value))
        if abs(value - self.value) > .004 or warn != self.warn:
            self.value, self.warn = value, warn
            self.area.queue_draw()
            self.bar.touch()

    def draw(self, _a, cr, w, h):
        if self.bar.ascii:
            return
        dotmatrix.draw_dot_ring(cr, w, h, self.value, self.bar.accent, design.DIM, self.warn)


class Radar(Gtk.DrawingArea):
    """Every window to scale, plus the frame you are looking through."""
    BASE = (44, 52) if TALL else (150, 32)

    def __init__(self, bar):
        super().__init__(content_width=round(self.BASE[0] * bar.scale),
                         content_height=round(self.BASE[1] * bar.scale), valign=Gtk.Align.CENTER,
                         tooltip_text='Radar · click to fly there, scroll to zoom, right-click for the map')
        self.bar, self.hits, self.view = bar, [], (1, 0, 0)
        self.set_cursor(Gdk.Cursor.new_from_name('pointer'))
        self.set_draw_func(self.draw)
        on_press(self, 1, self.fly)
        on_press(self, 3, lambda *_: run(AWMW, 'toggle', 'map'))
        on_scroll(self, bar.zoom_step)

    def place(self, w, h):
        """Where everything goes: ([x, y, w, h, window], ...) and the viewport's frame."""
        st, wins = self.bar.st, self.bar.windows
        self.hits = []
        if not st:
            return [], None
        box = dl.view_box(st)
        world = box
        if wins:
            b = dl.bbox(wins)
            world = (min(b[0], box[0]), min(b[1], box[1]), max(b[2], box[2]), max(b[3], box[3]))
        t = self.view = dl.map_transform((0, 0, w, h), world, pad=4)
        boxes = []
        for win in sorted(wins, key=lambda q: bool(q.get('is_focused'))):
            ww, wh = win['size']
            x, y = dl.world_to_map(win['position'][0] - ww/2, win['position'][1] + wh/2, t)
            sw, sh = max(3, ww*t[0]), max(3, wh*t[0])
            self.hits.append((win['id'], x, y, sw, sh))
            boxes.append((x, y, sw, sh, win))
        x, y = dl.world_to_map(box[0], box[3], t)
        return boxes, (x, y, (box[2]-box[0])*t[0], (box[3]-box[1])*t[0])

    def draw(self, _a, cr, w, h):
        boxes, frame = self.place(w, h)
        if self.bar.ascii:
            return
        rounded_rect(cr, .5, .5, w-1, h-1, 10)
        cr.set_source_rgba(*cairo_rgba(design.SURFACE_2, .90))
        cr.fill_preserve()
        cr.save()
        cr.clip()
        dotmatrix.draw_dots(cr, 4, 4, max(2, int((w - 8) // 7)), max(2, int((h - 8) // 6)), 6,
                            design.TEXT, .10)
        cr.restore()
        if not frame:
            return
        for x, y, sw, sh, win in boxes:
            rounded_rect(cr, x, y, sw, sh, min(2, sw/3, sh/3))
            if win.get('is_focused'):
                cr.set_source_rgba(*cairo_rgba(self.bar.accent, .95))
            else:
                cr.set_source_rgba(*cairo_rgba(design.MUTED, .25 if win.get('suspended') else .62))
            cr.fill()
        rounded_rect(cr, *frame, 3)
        cr.set_source_rgba(*cairo_rgba(design.TEXT, .08))
        cr.fill_preserve()
        cr.set_source_rgba(*cairo_rgba(design.TEXT, .9))
        cr.set_line_width(1.2)
        cr.stroke()

    def fly(self, x, y):
        for wid, wx, wy, w, h in reversed(self.hits):
            if wx-1 <= x <= wx+w+1 and wy-1 <= y <= wy+h+1:
                self.bar.go(wid)
                return
        cx, cy = dl.map_to_world(x, y, self.view)
        run(ASCIIWM, 'msg', 'camera', str(round(cx)), str(round(cy)))


class App(Gtk.Button):
    """One app: a trait when active, a point when open, a grey icon asleep, a count for several windows.

    Hovering shows one compact thumbnail per window, each with its own close cross. One click on
    the icon switches to the app at once, and one click on a thumbnail switches to that window.
    """
    def __init__(self, bar, windows):
        super().__init__(css_classes=['app'], valign=Gtk.Align.CENTER)
        self.bar = bar
        self.windows = list(windows)
        self.win_id = self.windows[0]['id']
        self.count, self.active = len(self.windows), False
        self.pop = None
        self.hover_id = self.hide_id = None
        self.gen = 0
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        self.mark = None
        self.image = None
        win = self.windows[0]
        if bar.ascii:
            top = Gtk.Box(spacing=1, halign=Gtk.Align.CENTER)
            name = (win.get('app_id') or 'APP').rsplit('.', 1)[-1]
            tag = ''.join(c for c in name if c.isascii() and c.isalnum())[:3].upper()
            top.append(label('word', tag or 'APP'))
            self.badge = label('count')
            self.badge.set_xalign(.5)
            self.badge.set_visible(False)
            top.append(self.badge)
            box.append(top)
            self.mark = label('word mark', ' . ')
            box.append(self.mark)
        else:
            holder = Gtk.Overlay(valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
            self.image = Gtk.Image.new_from_gicon(bar.icon(win.get('app_id') or ''))
            self.image.set_pixel_size(max(16, round(20 * bar.scale)))
            holder.set_child(self.image)
            self.badge = label('count')
            self.badge.set_xalign(.5)
            self.badge.set_halign(Gtk.Align.END)
            self.badge.set_valign(Gtk.Align.START)
            self.badge.set_visible(False)
            holder.add_overlay(self.badge)
            box.append(holder)
            box.append(Gtk.Box(css_classes=['dash'], halign=Gtk.Align.CENTER))
        self.set_child(box)
        self.connect('clicked', lambda *_: self.activate())
        on_press(self, 3, lambda *_: run(AWM, 'minimize', '--id', str(self.win_id)))
        motion = Gtk.EventControllerMotion()
        motion.connect('enter', lambda *_: self.hover(True))
        motion.connect('leave', lambda *_: self.hover(False))
        self.add_controller(motion)

    def activate(self):
        """One click shows the app; clicking the active app again minimizes it."""
        self.close_pop()
        if self.active and self.win_id is not None:
            run(AWM, 'minimize', '--id', str(self.win_id))
            return
        self.bar.go(self.win_id)

    def hover(self, on):
        if on:
            self.cancel_hide()
            if self.pop is None and self.hover_id is None:
                self.hover_id = GLib.timeout_add(240, self.show_pop)
        else:
            if self.hover_id:
                GLib.source_remove(self.hover_id)
                self.hover_id = None
            self.later_hide()

    def cancel_hide(self):
        if self.hide_id:
            GLib.source_remove(self.hide_id)
            self.hide_id = None

    def later_hide(self):
        if self.pop is not None and self.hide_id is None:
            self.hide_id = GLib.timeout_add(220, self.hide_pop)

    def hide_pop(self):
        self.hide_id = None
        self.close_pop()
        return False

    def close_pop(self):
        self.gen += 1
        if self.hover_id:
            GLib.source_remove(self.hover_id)
            self.hover_id = None
        self.cancel_hide()
        if self.pop is not None:
            win, self.pop = self.pop, None
            win.destroy()

    def show_pop(self):
        """Show previews in a separate, non-grabbing surface: a click on the bar icon still goes through."""
        self.hover_id = None
        if not self.get_mapped() or not self.windows:
            return False
        self.close_pop()
        wins = list(self.windows)
        count = len(wins)
        if count == 1:
            cols, width = 1, 300
        elif count <= 4:
            cols, width = min(count, 3), 210
        else:
            cols, width = min(count, 4), 160
        height = round(width * 0.62)
        grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        self.gen += 1
        gen = self.gen
        jobs = []
        for i, win in enumerate(wins):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=['thumb-card'])
            card.set_size_request(width, -1)
            picture = Gtk.Picture(can_shrink=True, content_fit=Gtk.ContentFit.CONTAIN,
                                  alternative_text='Window preview', css_classes=['thumb-picture'])
            picture.set_size_request(width, height)
            card.append(picture)
            title_text = ' '.join((win.get('title') or win.get('app_id') or 'Window').split()) or 'Window'
            title = Gtk.Label(label=title_text, xalign=0, css_classes=['thumb-title'])
            title.set_ellipsize(Pango.EllipsizeMode.END)
            title.set_width_chars(max(8, width // 9))
            title.set_max_width_chars(max(8, width // 9))
            card.append(title)
            tile = Gtk.Button(css_classes=['thumb-tile'], tooltip_text=title_text,
                              child=card)
            tile.connect('clicked', lambda _b, w=win: self.pick(w))
            holder = Gtk.Overlay(child=tile)
            close = Gtk.Button(child=LedIcon('close', 10, color=design.TEXT, glow=False),
                               css_classes=['thumb-close'], valign=Gtk.Align.START,
                               halign=Gtk.Align.END, tooltip_text='Close this window')
            close.connect('clicked', lambda _b, w=win: self.close_win(w))
            holder.add_overlay(close)
            grid.attach(holder, i % cols, i // cols, 1, 1)
            jobs.append((win, picture))
        box = Gtk.Box(css_classes=['thumb-preview'])
        box.append(grid)
        win = Gtk.Window(title='Window previews', decorated=False, resizable=False)
        LS.init_for_window(win)
        LS.set_namespace(win, 'asciiwm-bar-preview')
        LS.set_layer(win, LS.Layer.TOP)
        LS.set_exclusive_zone(win, -1)
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
        win.set_child(box)
        motion = Gtk.EventControllerMotion()
        motion.connect('enter', lambda *_: self.cancel_hide())
        motion.connect('leave', lambda *_: self.later_hide())
        win.add_controller(motion)
        pw = box.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
        ph = box.measure(Gtk.Orientation.VERTICAL, -1)[1]
        sw, sh = self.bar.screen()
        bw, bh = self.bar.win.get_width(), self.bar.win.get_height()
        ok, at = self.compute_bounds(self.bar.win)
        ix, iy, iw, ih = (at.get_x(), at.get_y(), at.get_width(), at.get_height()) if ok else (0, 0, 0, 0)
        if SIDE in ('top', 'bottom'):
            x = round((sw - bw) / 2 + ix + iw / 2 - pw / 2)
            x = max(MARGIN, min(sw - pw - MARGIN, x))
            LS.set_anchor(win, LS.Edge.LEFT, True)
            LS.set_margin(win, LS.Edge.LEFT, x)
            edge = LS.Edge.TOP if SIDE == 'top' else LS.Edge.BOTTOM
            LS.set_anchor(win, edge, True)
            LS.set_margin(win, edge, MARGIN + bh + 6)
        else:
            y = round((sh - bh) / 2 + iy + ih / 2 - ph / 2)
            y = max(MARGIN, min(sh - ph - MARGIN, y))
            LS.set_anchor(win, LS.Edge.TOP, True)
            LS.set_margin(win, LS.Edge.TOP, y)
            edge = LS.Edge.LEFT if SIDE == 'left' else LS.Edge.RIGHT
            LS.set_anchor(win, edge, True)
            LS.set_margin(win, edge, MARGIN + bw + 6)
        self.pop = win
        win.present()
        if jobs:
            threading.Thread(target=self.load_thumbs, args=(gen, jobs, int(width * 1.5)), daemon=True).start()
        return False

    def load_thumbs(self, gen, jobs, longest):
        try:
            from jump import thumbnail
        except ImportError:
            return
        for win, picture in jobs:
            if gen != self.gen:
                break
            data = thumbnail(win, SOCK, longest)
            if data:
                GLib.idle_add(self.show_thumb, gen, picture, data)

    def show_thumb(self, gen, picture, data):
        if gen != self.gen or picture.get_root() is None:
            return False
        try:
            picture.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)))
        except GLib.Error:
            pass
        return False

    def pick(self, win):
        self.close_pop()
        self.bar.focus_window(win)

    def close_win(self, win):
        self.close_pop()
        self.bar.close_window(win)

    def update(self, windows, minimized, st):
        self.windows = list(windows)
        states = [(w, bool(w.get('suspended')), dl.is_minimized(w, st, minimized)) for w in self.windows]
        focused = next((s for s in states if s[0].get('is_focused') and not s[1] and not s[2]), None)
        visible = [s for s in states if not s[1] and not s[2]]
        rep, rep_suspended, rep_minimized = focused if focused else (visible[0] if visible else states[0])
        self.win_id = rep['id']
        self.active = focused is not None
        self.count = count = len(states)
        put_text(self.badge, str(count) if count > 1 else '')
        if self.badge.get_visible() != (count > 1):
            self.badge.set_visible(count > 1)
        if self.mark:
            put_text(self.mark, '===' if self.active else ' . ')
        classes = ['app'] + ['focused'] * self.active + ['asleep'] * (not visible)
        if self.get_css_classes() != classes:
            self.set_css_classes(classes)
        title = ' '.join((rep.get('title') or rep.get('app_id') or 'Window').split())
        if count > 1:
            title += f' · {count} windows'
        if rep_suspended:
            tip = title[:90] + ' · suspended, click to relaunch'
        elif rep_minimized:
            tip = title[:90] + ' · minimized, click to restore'
        else:
            tip = lang.own(title[:90])
        put_tip(self, tip)


class Favorite(Gtk.Button):
    """One favourite app in the bar: its icon, one click to open it."""
    def __init__(self, bar, key, name, gicon):
        super().__init__(css_classes=['tool', 'fav'], valign=Gtk.Align.CENTER, tooltip_text=name)
        if bar.ascii:
            tag = ''.join(c for c in name if c.isascii() and c.isalnum())[:2].upper()
            self.set_child(label('word', tag or 'APP'))
        else:
            image = Gtk.Image.new_from_gicon(gicon)
            image.set_pixel_size(max(16, round(20 * bar.scale)))
            self.set_child(image)
        self.connect('clicked', lambda *_: bar.run_favorite(key))


class Bar:
    def __init__(self):
        self.loop = GLib.MainLoop()
        self.st, self.windows, self.apps = {}, [], {}
        self.queued, self.lock = None, threading.Lock()
        self.icons, self.player, self.cpu = {}, None, None
        self.accent, self.scene = dl.theme_accent() or design.LED, STILL[0]
        self.colors, self.palette_mtime = dl.shell_palette(), self.mtime()
        self.dot_bright = dl.dot_brightness()
        self.theme_style = dl.theme_style()
        self.layout = dl.bar_layout()
        self.scene_accent = None
        self._icon_targets = None
        design.apply_palette(self.colors, self.accent, self.theme_style)
        self.wake, self.link_wake = threading.Event(), threading.Event()
        self.audio_changed, self.audio_watch_alive = threading.Event(), False
        self.stream = None
        self.caelestia = design.MOTIF == 'caelestia'
        self.motif = dl.theme_motif()
        self.hidden, self.half_days = dl.bar_hidden(), dl.clock_12()
        if self.caelestia:
            self.hidden = {n for n in self.hidden if n not in CAELESTIA_FORCE}
        self.scale = SCALE
        self.prefs_mtime = self._prefs_mtime()
        self.rings, self.cards, self.card_buttons, self.menus = [], {}, {}, {}
        self.pop_position = {'top': Gtk.PositionType.BOTTOM, 'bottom': Gtk.PositionType.TOP,
                             'left': Gtk.PositionType.RIGHT, 'right': Gtk.PositionType.LEFT}[SIDE]
        self.power_pop, self.power_armed, self.power_buttons = None, None, {}
        self.gear_button = None

        win = self.win = Gtk.Window(title='AsciiWm Bar', decorated=False, resizable=False)
        families = {f.get_name() for f in win.get_pango_context().list_families()}
        self.symbols = not dl.bar_ascii() and 'Material Symbols Rounded' in families
        self.theme = Gtk.IconTheme.get_for_display(win.get_display())
        LS.init_for_window(win)
        LS.set_namespace(win, NAME.replace('.', '-'))
        if MODE == 'behind':
            LS.set_layer(win, LS.Layer.BOTTOM)
            LS.set_exclusive_zone(win, -1)
        elif MODE == 'float':
            LS.set_layer(win, LS.Layer.TOP)
            LS.set_exclusive_zone(win, -1)
        else:
            LS.set_layer(win, LS.Layer.TOP)
            LS.auto_exclusive_zone_enable(win)
        edge = getattr(LS.Edge, SIDE.upper())
        LS.set_anchor(win, edge, True)
        LS.set_margin(win, edge, MARGIN)
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
        win.connect('close-request', lambda *_: self.loop.quit())
        self.style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(win.get_display(), self.style,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.wanted, self.fitted, self.drawn_date = {}, None, ()
        self.icons_shown, self.wide_date = ICONS, True
        self.monitor = self.monitor_watch = None
        win.connect('realize', self.shown_on)
        self.idle = ()
        row = self.row = line(layout_gap(self.layout, SCALE))
        row.add_css_class('bar-' + self.layout)
        if TALL:
            row.add_css_class('bar-vertical')
        lib = skin.load(ROOT / 'bar-strip.so')
        self.ascii = bool(lib) and dl.bar_ascii()
        self.skin = bar_date.Skin(lib, SOCK, self.layout_items) if lib else None
        if self.skin:
            self.skin.origin = self.corner
            stack = Gtk.Overlay(child=self.skin)
            stack.add_overlay(row)
            stack.set_measure_overlay(row, True)
            win.set_child(stack)
            press = Gtk.GestureClick(button=0, propagation_phase=Gtk.PropagationPhase.CAPTURE)
            press.connect('pressed', lambda _g, _n, x, y: self.ascii and self.skin.ping(x, y))
            stack.add_controller(press)
        else:
            win.set_child(row)
        self.restyle()
        self.favorites_box = Gtk.Grid(column_homogeneous=True, column_spacing=0, row_spacing=0, valign=Gtk.Align.CENTER)
        self.favs, self.fav_keys = [], []
        self.fill_favorites()
        self.centre = self.middle()
        self.links = self.connections()
        self.tools = self.toolbox()
        self.islands = (self.left(), self.tools, self.centre, self.links, self.right())
        for name, island in zip(('left', 'tools', 'centre', 'links', 'right'), self.islands):
            island.add_css_class('island-' + name)
            row.append(island)
        self.parts = {'radar': self.radar, 'title': self.focus_button, 'apps': self.strip, 'favorites': self.favorites_box, 'media': self.media,
                      'stats': self.stats, 'gpu': self.gpu, 'speed': self.speed, 'volume': self.volume, 'battery': self.battery,
                      'weather': self.weather, 'wifi': self.wifi, 'bluetooth': self.bluetooth, 'awake': self.awake,
                      'updates': self.updates, 'background': self.swatch, 'date': self.date, 'mic': self.mic,
                      'brightness': self.light, 'power': self.power, **self.kit}
        self.parts['tray'] = self.tray.box
        self.want(power=True, **dict.fromkeys(self.kit, True))
        self.dress()

    def corner(self):
        """Where the bar starts on the screen."""
        (wide, high), w, h = self.screen(), self.skin.get_width(), self.skin.get_height()
        return ({'left': MARGIN, 'right': wide - w - MARGIN}.get(SIDE, (wide - w) / 2),
                {'top': MARGIN, 'bottom': high - h - MARGIN}.get(SIDE, (high - h) / 2))

    @staticmethod
    def island(*children, spacing=4):
        box = line(spacing, css_classes=['island'], valign=Gtk.Align.CENTER)
        for child in children:
            box.append(child)
        return box

    def left(self):
        self.zoom_ring = Ring(self, size=30)
        self.zoom_button = button(self.zoom_ring, 'Zoom · click for everything / back, scroll to zoom',
                                  lambda: run(ASCIIWM, 'msg', 'action', 'zoom-to-fit'))
        on_scroll(self.zoom_button, self.zoom_step)
        self.radar = Radar(self)
        return self.island(self.zoom_button, self.radar)

    def toolbox(self):
        self.kit = {}
        for name, glyph, word, tip, action in (
                ('launcher', 'apps', 'APPS', 'Apps · open the app menu', lambda: self.menu('launcher', ROOT / 'launch', 'alt+d')),
                ('picker', 'widgets', 'ADD', 'All widgets · open or hide one', lambda: self.menu('picker', AWMW, 'pick')),
                ('gallery', 'gallery', 'GAL', 'Widget gallery · browse and preview widgets',
                 lambda: run(AWMW, 'gallery')),
                ('snip', 'screenshot_region', 'SNIP', 'Screenshot · drag an area, right-click for the whole view',
                 lambda: start(AWM, 'snip')),
                ('record', 'videocam', 'REC', '', self.film),
                ('clipboard', 'content_paste', 'CLIP', 'Clipboard history', None),
                ('ocr', 'document_scanner', 'TEXT', 'Read text from the screen', None),
                ('colors', 'colorize', 'HUE', 'Pick colours from the screen', None),
                ('notes', 'edit_note', 'NOTE', 'Notes', None),
                ('calc', 'calculate', 'CALC', 'Calculator', None),
                ('zen', 'filter_center_focus', 'ZEN', 'Focus mode · dim every other window',
                 lambda: self.act(lambda: subprocess.run([AWM, 'zen'], env=dict(CHILD_ENV, ASCIIWM_SOCKET=SOCK), timeout=15,
                                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))):
            if self.ascii:
                child = label('word', word)
            elif dotmatrix.has_icon(glyph):
                child = LedIcon(glyph, max(14, round(17 * self.scale)), color=design.TEXT,
                                css_classes=['tool-icon'])
            else:
                child = label('glyph' if self.symbols else 'word', glyph if self.symbols else word)
            self.kit[name] = button(child, tip, action or self.card(name), 'tool')
            if action is None:
                self.cards[name] = self.kit[name]
                self.card_buttons[name] = self.kit[name]
        on_press(self.kit['snip'], 3, lambda *_: run(AWM, 'shot', '--copy'))
        if TALL:
            self.pairs = Pairs(list(self.kit.values()))
            return self.island(self.favorites_box, self.pairs, spacing=0)
        self.pairs = None
        kit = list(self.kit.values())
        return self.island(kit[0], self.favorites_box, *kit[1:], spacing=0)

    def favorite_look(self, key):
        """Name and icon of a favourite: a launch key or an installed desktop app."""
        if key.startswith('app:'):
            app = Gio.DesktopAppInfo.new(key[4:])
            if app:
                icon = app.get_icon() or Gio.ThemedIcon.new_from_names([
                    key[4:].removesuffix('.desktop'), 'application-x-executable'])
                return app.get_display_name() or key[4:].removesuffix('.desktop'), icon
            ident = key[4:].removesuffix('.desktop')
            return ident, Gio.ThemedIcon.new_from_names([ident, 'application-x-executable'])
        label_text, icons = dl.FAVORITE_SHORTCUTS.get(key, (key, ('application-x-executable',)))
        wants = (dl.terminal_choice(),) if key == 'alt+return' else FAVORITE_EXES.get(key, ())
        for app in Gio.AppInfo.get_all():
            gicon = app.get_icon()
            if not gicon or not self.theme.has_gicon(gicon):
                continue
            if os.path.basename(app.get_executable() or '').lower() in wants:
                return label_text, gicon
        for name in icons:
            if self.theme.has_icon(name):
                return label_text, Gio.ThemedIcon.new_from_names([name, 'application-x-executable'])
        return label_text, Gio.ThemedIcon.new_from_names([*icons, 'application-x-executable'])

    def fill_favorites(self):
        while child := self.favorites_box.get_first_child():
            self.favorites_box.remove(child)
        self.favs, self.fav_keys = [], dl.bar_favorites()
        for n, key in enumerate(self.fav_keys):
            name, gicon = self.favorite_look(key)
            b = Favorite(self, key, name, gicon)
            self.favs.append((key, b))
            if TALL:
                self.favorites_box.attach(b, n % 2, n // 2, 1, 1)
            else:
                self.favorites_box.attach(b, n, 0, 1, 1)
        self.favorites_box.set_visible(bool(self.favs))

    def run_favorite(self, key):
        if key in dl.FAVORITE_SHORTCUTS:
            start(LAUNCH, key)
            return
        if not key.startswith('app:'):
            return
        app = Gio.DesktopAppInfo.new(key[4:])
        if not app:
            return
        args = desktop_args(app.get_commandline() or '')
        if not args:
            return
        if app.get_boolean('Terminal'):
            args = dl.terminal_command(args)
        start(LAUNCH, *args)

    def anchor(self, button):
        """Screen point of a bar button and the bar edge its card hangs from."""
        if button is None or not button.get_mapped() or not self.win.get_mapped():
            return None
        ok, at = button.compute_bounds(self.win)
        if not ok:
            return None
        sw, sh = self.screen()
        bw, bh = self.win.get_width(), self.win.get_height()
        if bw <= 0 or bh <= 0:
            return None
        if SIDE in ('top', 'bottom'):
            bx = round((sw - bw) / 2)
            by = MARGIN if SIDE == 'top' else sh - bh - MARGIN
            pos = bx + at.get_x() + at.get_width() / 2
            edge = by + bh if SIDE == 'top' else by
        else:
            bx = MARGIN if SIDE == 'left' else sw - bw - MARGIN
            by = round((sh - bh) / 2)
            pos = by + at.get_y() + at.get_height() / 2
            edge = bx + bw if SIDE == 'left' else bx
        return SIDE, round(pos), round(edge)

    def open_card(self, name, button=None):
        """Toggle the card: show it, or close it when its button is clicked again."""
        button = self.card_buttons.get(name) if button is None else button
        at = self.anchor(button)
        if at:
            run(AWMW, 'toggle', name, '--anchor', at[0], str(at[1]), str(at[2]))
        else:
            run(AWMW, 'toggle', name)

    def card(self, name):
        return lambda: self.open_card(name)

    def open_dashboard(self):
        """Caelestia dashboard: one centered panel with weather, calendar, media and notifications."""
        run(AWMW, 'toggle', 'dashboard')

    def open_day(self):
        if self.caelestia:
            self.open_dashboard()
        else:
            self.open_card('calendar', self.day_button)

    def open_weather(self):
        if self.caelestia:
            self.open_dashboard()
        else:
            self.open_card('weather', self.weather)

    def menu(self, name, *cmd):
        """A list that stays open when its button is clicked again."""
        old = self.menus.get(name)
        if old and old.poll() is None:
            return
        self.menus[name] = start(*cmd)

    def film(self):
        start(AWM, 'record')
        GLib.timeout_add(900, lambda: self.wake.set() or False)

    def middle(self):
        self.app_name, self.app_title = label('sub', chars=20), label('main', chars=20)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        text.append(self.app_name)
        text.append(self.app_title)
        self.focus_button = button(text, 'Fit the focused window', lambda: run(AWM, 'fit'))
        self.strip = line(2)
        self.more = button(label('main'), 'Every window · Mission Control',
                           lambda: run(AWMW, 'open', 'mission'))
        return self.island(self.focus_button, self.strip, self.more)

    def connections(self):
        toggle = self.card
        if self.ascii:
            self.sky_glyph = label('word')
        else:
            self.sky_glyph = LedIcon('partly_cloudy_day', max(14, round(17 * self.scale)),
                                     color=design.LED_SOFT, glow=False)
        self.sky_text = label('weather')
        sky = line(0 if TALL else 4)
        sky.append(self.sky_glyph)
        sky.append(self.sky_text)
        self.weather = button(sky, 'Dashboard · weather, calendar, media, notifications'
                              if self.caelestia else 'Weather', self.open_weather)
        self.down, self.up = label('num'), label('num')
        speed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        for lab in (self.down, self.up):
            lab.set_width_chars(6)
            speed.append(lab)
        self.speed = button(speed, '', toggle('network'))
        self.wifi_ring = Ring(self, 'wifi', 'WIFI')
        self.wifi = button(self.wifi_ring, '', toggle('wifi'))
        self.bt_ring = Ring(self, 'bluetooth', 'BT')
        self.bluetooth = button(self.bt_ring, '', toggle('bluetooth'))
        self.awake_ring = Ring(self, 'coffee', 'WAKE')
        self.awake = button(self.awake_ring, '', lambda: self.act(self.flip_awake))
        self.up_ring = Ring(self)
        self.updates = button(self.up_ring, '', toggle('updates'))
        self.cards.update(weather=self.weather, network=self.speed, wifi=self.wifi, bluetooth=self.bluetooth,
                          updates=self.updates)
        self.card_buttons.update(weather=self.weather, network=self.speed, wifi=self.wifi,
                                 bluetooth=self.bluetooth, updates=self.updates)
        self.tray = tray.Tray(self, line(1), SIDE)
        self.link_parts = (self.tray.box, self.weather, self.speed, self.wifi, self.bluetooth, self.awake, self.updates)
        for w in self.link_parts:
            w.set_visible(False)
        return self.island(*self.link_parts, spacing=2)

    @staticmethod
    def canvas_pid():
        try:
            return dl._peer_pid(Path(SOCK))
        except OSError:
            return None

    def flip_awake(self):
        dd.keep_awake(not dd.awake_pid(), self.canvas_pid())

    def right(self):
        self.media_ring = Ring(self, 'music_note', 'PLAY')
        self.pulse = Pulse(self, TALL)
        media = line(6)
        media.append(self.media_ring)
        media.append(self.pulse)
        self.media = button(media, '', lambda: self.play('play-pause'))
        on_press(self.media, 3, lambda *_: self.play('next'))
        on_press(self.media, 2, lambda *_: self.open_card('media', self.media))
        motion = Gtk.EventControllerMotion()
        motion.connect('enter', lambda *_: self.pulse.hover(True))
        motion.connect('leave', lambda *_: self.pulse.hover(False))
        self.media.add_controller(motion)
        self.media.set_visible(False)

        self.cpu_ring = Ring(self, 'memory', 'CPU')
        self.ram_ring = Ring(self, 'memory_alt', 'RAM')
        self.cpu_ring.dot_text('CPU')
        self.ram_ring.dot_text('RAM')
        stats = line(2 if TALL else 5)
        stats.append(self.cpu_ring)
        stats.append(self.ram_ring)
        self.stats = button(stats, '', lambda: self.open_card('sysmon', self.stats))
        self.gpu_ring = Ring(self, 'developer_board', 'GPU')
        self.gpu_ring.dot_text('GPU')
        self.gpu = button(self.gpu_ring, '', lambda: self.open_card('thermal', self.gpu))
        self.gpu.set_visible(False)
        self.vol_ring = Ring(self, 'volume_up', 'VOL')
        self.volume = button(self.vol_ring, '', self.mute)
        on_scroll(self.volume, lambda up: self.act(lambda: dd.change('louder' if up else 'quieter')))
        self.volume.set_visible(False)
        self.mic_ring = Ring(self, 'mic', 'MIC')
        self.mic = button(self.mic_ring, '', self.mute_mic)
        self.light_ring = Ring(self, 'brightness_6', 'LUX')
        self.light = button(self.light_ring, '', self.card('quick'))
        on_scroll(self.light, lambda up: self.act(lambda: dd.change('brighter' if up else 'dimmer')))
        self.bat_ring = Ring(self, 'battery_full', 'BAT')
        self.battery = button(self.bat_ring, '', lambda: self.open_card('thermal', self.battery))
        self.battery.set_visible(False)
        self.swatch = button(label('word', 'BG') if self.ascii else Gtk.Box(css_classes=['swatch'], valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER),
                             '', lambda: run(AWM, 'bg', 'cycle'))
        for w in (self.mic, self.light):
            w.set_visible(False)
        power_child = (label('word', 'OFF') if self.ascii else
                       LedIcon('power', max(14, round(17 * self.scale)), color=design.TEXT,
                               css_classes=['power-icon']))
        self.power = button(power_child, 'Lock, log out, sleep, restart, shut down', self.toggle_power)
        self.time, self.date = label('clock'), label('sub clock-date')
        clock = line(2 if TALL else 7)
        clock.append(self.time)
        clock.append(self.date)
        day = self.day_button = button(clock, 'Dashboard · weather, calendar, media, notifications'
                                       if self.caelestia else 'Calendar', self.open_day)
        gear_child = (label('main', 'SET') if self.ascii else
                      LedIcon('settings', max(14, round(17 * self.scale)), color=design.TEXT))
        gear = self.gear_button = button(gear_child, 'Settings', self.card('settings'))
        self.cards.update(sysmon=self.stats, quick=self.light, thermal=self.battery, power=self.power,
                          calendar=day, dashboard=day, settings=gear)
        self.card_buttons.update(media=self.media, sysmon=self.stats, quick=self.light, thermal=self.battery,
                                 calendar=day, settings=gear)
        return self.island(self.media, self.stats, self.gpu, self.volume, self.mic, self.light, self.battery, self.swatch,
                           day, gear, self.power, spacing=2)

    def focus_window(self, win):
        """One click on a thumbnail: go to that exact window."""
        wid = win['id']
        if win.get('suspended'):
            run(ASCIIWM, 'msg', 'relaunch', '--id', wid)
        elif dl.is_minimized(win, self.st):
            run(AWM, 'minimize', '--id', str(wid))
        else:
            run(ASCIIWM, 'msg', 'focus', '--id', wid)

    def close_window(self, win):
        """The close cross of a thumbnail: close that window directly."""
        wid = win['id']
        self.act(lambda: dl.close_window(wid))

    def toggle_power(self):
        if self.power_pop is not None:
            self.power_pop.popdown()
            return
        pop = self.power_pop = Gtk.Popover(position=self.pop_position, has_arrow=False)
        pop.add_css_class('power-pop')
        pop.set_parent(self.power)
        pop.connect('closed', self.on_power_closed)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, css_classes=['power-menu', 'guard'])
        motion = Gtk.EventControllerMotion()
        motion.connect('motion', lambda *_: box.remove_css_class('guard'))
        box.add_controller(motion)
        box.append(Gtk.Label(label='POWER', xalign=0, css_classes=['power-title']))
        self.power_buttons = {}
        self.power_armed = None
        icons = {'lock': 'lock', 'logout': 'logout', 'sleep': 'sleep', 'restart': 'restart', 'off': 'power'}
        for key, text in (('lock', 'Lock the screen'), ('logout', 'Log out'), ('sleep', 'Sleep'),
                          ('restart', 'Restart the PC'), ('off', 'Shut down')):
            row = Gtk.Box(spacing=10)
            icon = LedIcon(icons[key], max(12, round(15 * self.scale)), color=design.MUTED, glow=False)
            row.append(icon)
            lab = Gtk.Label(label=text, xalign=0, hexpand=True)
            row.append(lab)
            b = Gtk.Button(css_classes=['power-item'], child=row, focusable=False, focus_on_click=False)
            b.power_icon = icon
            b.connect('clicked', lambda _b, k=key: self.power_press(k))
            box.append(b)
            self.power_buttons[key] = (b, lab, text)
        self.power_note = Gtk.Label(label='', xalign=0, css_classes=['power-note'], wrap=True,
                                    max_width_chars=26)
        box.append(self.power_note)
        pop.set_child(box)
        self.power_refresh()
        self.power_check_mt5()
        pop.popup()

    def on_power_closed(self, pop):
        if pop is self.power_pop:
            self.power_pop = None
        pop.unparent()

    def power_check_mt5(self):
        def work():
            try:
                running = dd.terminal_running(dl.prefs().get('mt5_prefix'))
            except (OSError, ValueError):
                running = False
            GLib.idle_add(self.power_note_running, running)
        threading.Thread(target=work, daemon=True).start()

    def power_note_running(self, running):
        if self.power_pop is None:
            return False
        if running:
            text = 'MT5 is running. Log out, sleep, restart and shut down all stop your EA.'
        elif dl.is_session():
            text = 'Save your work first.'
        else:
            text = 'Applies to the whole PC, not only AsciiWm. Log out closes every app.'
        self.power_note.set_text(text)
        return False

    def power_refresh(self):
        now = time.monotonic()
        for key, (b, lab, text) in self.power_buttons.items():
            sure = bool(self.power_armed and self.power_armed[0] == key and now < self.power_armed[1])
            lab.set_text(f'Click again: {text}' if sure else text)
            (b.add_css_class if sure else b.remove_css_class)('armed')
            icon = getattr(b, 'power_icon', None)
            if icon is not None:
                icon.set_color(design.LED if sure else design.MUTED)
        if self.power_pop is not None and not self.power_note.get_text():
            self.power_note.set_text('Save your work first.' if dl.is_session()
                                     else 'Applies to the whole PC, not only AsciiWm. Log out closes every app.')

    def power_disarm(self, key):
        if self.power_armed and self.power_armed[0] == key and time.monotonic() >= self.power_armed[1]:
            self.power_armed = None
            if self.power_pop is not None:
                self.power_refresh()
        return False

    def power_press(self, key):
        now = time.monotonic()
        armed = self.power_armed
        if key != 'lock' and not (armed and armed[0] == key and now < armed[1]):
            self.power_armed = (key, now + 5)
            self.power_refresh()
            GLib.timeout_add(5000, self.power_disarm, key)
            return
        self.power_armed = None
        self.power_refresh()
        if self.power_pop is not None:
            self.power_pop.popdown()
        self.act(lambda: dd.leave(key))

    def go(self, wid):
        win = next((w for w in self.windows if w['id'] == wid), None)
        if not win:
            return
        wid_s = str(wid)
        if win.get('suspended'):
            run(ASCIIWM, 'msg', 'relaunch', '--id', wid)
        elif dl.is_minimized(win, self.st):
            run(AWM, 'minimize', '--id', wid_s)
        else:
            run(ASCIIWM, 'msg', 'focus', '--id', wid)

    def zoom_step(self, closer):
        run(ASCIIWM, 'msg', 'action', 'zoom-in' if closer else 'zoom-out')

    def act(self, change):
        def work():
            change()
            self.wake.set()
            self.link_wake.set()
        threading.Thread(target=work, daemon=True).start()

    def play(self, action):
        self.act(lambda: dd.playback(self.player, action))

    def mute_mic(self):
        def flip():
            now = dd.audio(dd.MIC)
            if now:
                dd.change('mic', not now[1])
        self.act(flip)

    def mute(self):
        def flip():
            now = dd.audio(dd.SINK)
            if now:
                dd.change('speaker', not now[1])
        self.act(flip)

    @staticmethod
    def mtime():
        stamps = []
        for path in (SHELL_COLORS, dl.prefs_path(), dl.themes_file(), dl.root() / 'config.toml'):
            try:
                stamps.append(path.stat().st_mtime_ns)
            except OSError:
                stamps.append(0)
        return tuple(stamps)

    def restyle(self):
        design.apply_palette(self.colors, self.accent, self.theme_style)
        self.caelestia = design.MOTIF == 'caelestia'
        self.dot_bright = dl.dot_brightness()
        for name in dl.BAR_LAYOUTS:
            self.row.remove_css_class('bar-' + name)
        self.row.add_css_class('bar-' + self.layout)
        self.style.load_from_string(css(self.colors, self.accent, self.scale, self.layout, TALL) +
                                    (ascii_css(self.colors, self.accent, self.scale) if self.ascii else '') +
                                    popover_css(self.colors, self.accent, self.scale) +
                                    (tall_css(self.scale) if TALL else ''))
        if self.skin:
            c = self.colors
            self.skin.colours(self.accent, c['text'], c['dim'], c['line'], c['bg'], c['raised'])
            self.skin.touch()
        if hasattr(self, 'time'):
            for area in (self.radar, *(r.area for r in self.rings)):
                area.queue_draw()

    def set_layout(self, layout):
        """Switch between the four bar arrangements without restarting the bar."""
        self.layout = layout
        self.row.set_spacing(layout_gap(layout, self.scale))
        self.fitted = None
        self.restyle()
        self.fit()

    def apply_scale(self, scale):
        self.scale = scale
        self.row.set_spacing(layout_gap(self.layout, scale))
        for ring in self.rings:
            px = max(20, round(ring.base_size * scale))
            ring.resize(px)
        self.radar.set_content_width(round(Radar.BASE[0] * scale))
        self.radar.set_content_height(round(Radar.BASE[1] * scale))
        for app in self.apps.values():
            if app.image:
                app.image.set_pixel_size(max(16, round(20 * scale)))
        for _key, b in self.favs:
            child = b.get_child()
            if isinstance(child, Gtk.Image):
                child.set_pixel_size(max(16, round(20 * scale)))
        for b in [*self.kit.values(), self.power, getattr(self, 'gear_button', None)]:
            if b is None:
                continue
            child = b.get_child()
            if isinstance(child, LedIcon):
                child.set_pixel_size(max(14, round(17 * scale)))
        self.fitted = None
        self.restyle()
        self.win.set_default_size(-1, -1)
        self.fit()

    def dress(self):
        """Characters or the plain look, as chosen in Settings."""
        if self.skin:
            self.skin.switch(self.ascii)
        self.time.set_opacity(0 if self.ascii else 1)
        self.tell_time()
        self.restyle()

    def touch(self):
        if self.ascii:
            self.skin.touch()

    def layout_items(self, area):
        """Everything the character painter has to know, in its own coordinates."""
        Item, c = skin.Item, self.colors

        def bounds(w):
            ok, b = w.compute_bounds(area)
            return (b.get_x(), b.get_y(), b.get_width(), b.get_height()) if ok and w.get_mapped() else None

        found = skin.island_items(self.islands, area, lambda w: .12 if w is self.time or w is self.date and self.drawn_date else .20)
        for ring in self.rings:
            b = bounds(ring.area)
            if b:
                found.append(Item(skin.QUIET, 0, *b, .16))
                found.append(Item(skin.GAUGE, 0, *b, ring.value, skin.rgb(WARN if ring.warn else self.accent)))
        b = bounds(self.pulse)
        if b:
            if not TALL:
                # Only the caption owns a spectrum, never the transport or the island rim.
                pad = self.pulse.padding(b[2])
                found.append(Item(skin.LYRICS, 0, *b, pad))
                b = (b[0]+pad, b[1], b[2]-2*pad, b[3])
            found.append(Item(skin.QUIET, 0, *b, .06))
        b = self.radar.get_visible() and bounds(self.radar)
        if b:
            found.append(Item(skin.QUIET, 0, *b, .45))
            boxes, frame = self.radar.place(b[2], b[3])
            for x, y, w, h, win in boxes:
                on, asleep = bool(win.get('is_focused')), bool(win.get('suspended'))
                found.append(Item(skin.BOX, on + 2*asleep, b[0]+x, b[1]+y, w, h, 0,
                                  skin.rgb(self.accent if on else c['dim'])))
            if frame:
                found.append(Item(skin.FRAME, 0, b[0]+frame[0], b[1]+frame[1], *frame[2:]))
        b = bounds(self.time)
        if b:
            lines = self.time.get_text().split('\n')
            for n, text in enumerate(lines):
                high = b[3] / len(lines)
                left = b[0] + (max(0, (b[2] - self.skin.lib.strip_clock_width(text.encode())) / 2 - 1) if TALL else 0)
                found.append(Item(skin.CLOCK, 0, left, b[1] + n*high, b[2], high, 0, skin.rgb(c['text']), text.encode()))
        b = self.drawn_date and bounds(self.date)
        found.extend(area.date_items(self.drawn_date, b, c['text'], self.accent))
        return found

    def icon(self, app_id):
        """The launcher's icon for a window: by desktop id, then WM class, then name."""
        key = app_id.lower()
        if key not in self.icons:
            found, best = None, 9
            for app in Gio.AppInfo.get_all():
                gicon, ident = app.get_icon(), (app.get_id() or '').lower().removesuffix('.desktop')
                if not gicon or not self.theme.has_gicon(gicon):
                    continue
                exe = os.path.basename(app.get_executable() or '').lower()
                line = (app.get_commandline() or '').lower()
                rank = (0 if ident == key else 1 if (app.get_startup_wm_class() or '').lower() == key else
                        2 if ident.rsplit('.', 1)[-1] == key else 3 if exe == key else
                        4 if key == 'terminal64.exe' and 'mt5.lnk' in line else
                        4 if key == 'metaeditor64.exe' and 'metaeditor.lnk' in line else 9)
                if rank < best:
                    found, best = gicon, rank
            self.icons[key] = found or Gio.ThemedIcon.new_from_names([key, 'application-x-executable'])
        return self.icons[key]

    def follow(self):
        """Read pushed snapshots. Only the newest one waiting gets drawn."""
        def got(st):
            with self.lock:
                idle, self.queued = self.queued is None, st
            if idle:
                GLib.idle_add(self.newest)
        skin.Feed.for_socket(SOCK).on_state(got)

    def newest(self):
        with self.lock:
            st, self.queued = self.queued, None
        if st:
            self.show(st)
        return False

    def show(self, st):
        self.st = st
        self.windows = sorted((w for w in st.get('windows', []) if not w.get('is_widget') and w.get('size')
                               and not (w.get('app_id') or '').startswith('awm-')), key=lambda w: w['id'])
        zoom = dl.zoom(st)
        self.zoom_ring.update(math.log(max(zoom, .03)/.03) / math.log(1/.03))
        self.zoom_ring.number(f'{zoom*100:.0f}')
        self.radar.queue_draw()
        self.scene, scene_accent = next((SCENES[n] for n in st.get('layers', []) if n in SCENES), STILL)
        self.scene_accent = scene_accent
        accent = dl.theme_accent() or design.LED
        if dl.current_theme_name() == '' and scene_accent:
            accent = scene_accent
        colors = dl.shell_palette()
        style = dl.theme_style()
        if accent != self.accent or colors != self.colors or style != self.theme_style:
            self.accent, self.colors, self.theme_style = accent, colors, style
            self.restyle()
        put_tip(self.swatch, f'Background · {self.scene} · click for the next one')

        open_now = {w.get('app_id') for w in st.get('windows', [])} | set(st.get('layers', []))
        for card, b in self.cards.items():
            lit(b, 'awm-' + card in open_now)
        lit(self.gpu, 'awm-thermal' in open_now)
        self.want(radar=True, title=not TALL, stats=True, apps=True, favorites=True, background=True, date=True)
        focused = next((w for w in self.windows if w.get('is_focused')), None)
        name = (focused.get('app_id') or 'Window') if focused else 'AsciiWm'
        put_text(self.app_name, lang.own(name.removesuffix('.exe').rsplit('.', 1)[-1]))
        put_text(self.app_title, lang.own(' '.join((focused.get('title') or name).split())) if focused else 'Canvas')

        groups = {}
        for w in self.windows:
            groups.setdefault(w.get('app_id') or f'win-{w["id"]}', []).append(w)
        focused_key = next((k for k, ws in groups.items() if any(w.get('is_focused') for w in ws)), None)
        keys = list(groups)[:MOST_ICONS]
        if focused_key and focused_key not in keys:
            keys[-1] = focused_key
        if keys != list(self.apps):
            for b in self.apps.values():
                self.strip.remove(b)
            self.apps = {k: self.apps.get(k) or App(self, groups[k]) for k in keys}
            for b in self.apps.values():
                self.strip.append(b)
        minimized = dl.minimized_map()
        for k in keys:
            self.apps[k].update(groups[k], minimized, st)
        self.show_icons(self.icons_shown)
        self.touch()
        self.fit()

    def want(self, **parts):
        self.wanted.update((name, bool(on)) for name, on in parts.items())

    def write_icon_targets(self):
        """Tell the minimising animation where each app icon sits on screen."""
        try:
            if not self.win.get_mapped() or not self.apps:
                return False
            sw, sh = self.screen()
            bw, bh = self.win.get_width(), self.win.get_height()
            if bw <= 0 or bh <= 0:
                return False
            if SIDE in ('top', 'bottom'):
                bx, by = round((sw - bw) / 2), (MARGIN if SIDE == 'top' else sh - bh - MARGIN)
            else:
                bx, by = (MARGIN if SIDE == 'left' else sw - bw - MARGIN), round((sh - bh) / 2)
            by_win, by_app = {}, {}
            for key, b in self.apps.items():
                if not b.get_visible() or not b.get_mapped():
                    continue
                ok, at = b.compute_bounds(self.win)
                if not ok:
                    continue
                x = round(bx + at.get_x() + at.get_width() / 2)
                y = round(by + at.get_y() + at.get_height() / 2)
                for w in b.windows:
                    by_win[str(w.get('id'))] = [x, y]
                    if w.get('app_id'):
                        by_app.setdefault(w['app_id'], [x, y])
            data = {'by_win': by_win, 'by_app': by_app, 'side': SIDE, 'margin': MARGIN,
                    'height': bh, 'width': bw}
            if data != self._icon_targets:
                self._icon_targets = data
                dl.write_json(dl.bar_icons_path(), data)
        except Exception:
            pass
        return False

    def show_icons(self, count):
        """The first apps, always with the active one among them; the rest is a number."""
        self.icons_shown = count
        keys = list(self.apps)[:count]
        focused = next((k for k, b in self.apps.items() if b.active), None)
        if keys and focused in self.apps and focused not in keys:
            keys[-1] = focused
        for key, b in self.apps.items():
            b.set_visible(key in keys)
        extra = len(self.windows) - sum(b.count for k, b in self.apps.items() if k in keys)
        self.more.get_child().set_text(f'+{extra}')
        self.more.set_visible(extra > 0 and 'apps' not in self.hidden)

    def screen(self):
        """Size of the screen the bar hangs on. That need not be the one in use, and the canvas does not
        tell when it changes, so the monitor is asked."""
        if self.monitor and self.monitor.is_valid():
            at = self.monitor.get_geometry()
            if at.width > 0 and at.height > 0:
                return at.width, at.height
        return dl.viewport(self.st)

    def on_monitor(self, _surface, monitor):
        if self.monitor:
            self.monitor.disconnect(self.monitor_watch)
        self.monitor = monitor
        self.monitor_watch = monitor.connect('notify::geometry', lambda *_: self.fit())
        self.fit()

    def shown_on(self, *_):
        self.win.get_surface().connect('enter-monitor', self.on_monitor)

    def fit(self):
        """Show what is wanted, let the least important parts give way until the bar fits its screen,
        then fill what is left over with the best of those."""
        room = self.screen()[1 if TALL else 0] - 2*MARGIN
        wanted = {name for name, on in self.wanted.items() if on and name not in self.hidden}
        key = (room, frozenset(wanted), tuple((k, b.count) for k, b in self.apps.items()),
               self.time.get_text(), self.date.get_text(), self.sky_text.get_text(), self.ascii, self.idle)
        if key == self.fitted:
            return
        self.fitted = key
        self.touch()
        GLib.idle_add(self.write_icon_targets)
        fits = lambda: self.row.measure(self.row.get_orientation(), -1)[1] <= room  # noqa: E731
        gone, most = [], min(len(self.apps), MOST_ICONS)
        self.arrange(wanted, gone)
        for step in making_room(self.idle, self.caelestia):
            if fits():
                break
            if step not in gone and (step == 'wide date' or step in wanted or
                                     'media' in wanted and step in ('compact media', 'mini media') or isinstance(step, int) and step < most):
                gone.append(step)
                self.arrange(wanted, gone)
        if gone and fits():
            for step in gone[-2::-1]:
                trial = [g for g in gone if g != step]
                self.arrange(wanted, trial)
                if fits():
                    gone = trial
            self.arrange(wanted, gone)
        if 'apps' in wanted and self.icons_shown < most and not any(isinstance(g, int) for g in gone):
            while self.icons_shown < most and fits():
                self.show_icons(self.icons_shown + 1)
            if not fits():
                self.show_icons(self.icons_shown - 1)

    def arrange(self, wanted, gone):
        shown = wanted.difference(gone)
        self.pulse.compact(2 if 'mini media' in gone else int('compact media' in gone))
        self.draw_date(room='wide date' not in gone)
        self.show_icons(min([ICONS, *(g for g in gone if isinstance(g, int))]))
        for name, w in self.parts.items():
            w.set_visible(name in shown)
        self.strip.set_visible('apps' in shown and self.icons_shown > 0 and bool(self.apps))
        if self.pairs:
            self.pairs.arrange()
        self.links.set_visible(any(w.get_visible() for w in self.link_parts))
        self.tools.set_visible(any(w.get_visible() for w in self.kit.values()) or self.favorites_box.get_visible())
        self.centre.set_visible(any(w.get_visible() for w in (self.focus_button, self.strip, self.more)))

    def refresh_stores(self):
        """Keep weather and the update count current, but only once their card has been used."""
        folder, now = dl.awm_state(), time.time()
        known = dl.read_json(folder / 'weather.json', {}) or {}
        if known.get('place') and 'weather' not in self.hidden and now - known.get('time', 0) > 1800:
            data = dd.forecast(known['place'])
            fresh = dl.read_json(folder / 'weather.json', {}) or {}
            if data and fresh.get('place') == known['place']:
                dl.write_json(folder / 'weather.json', {**fresh, 'data': data, 'time': int(now)})
        known = dl.read_json(folder / 'updates.json', {}) or {}
        if known.get('time') and 'updates' not in self.hidden and now - known['time'] > 6*3600:
            rows = gadgets.updates()
            if rows is not None:
                dl.write_json(folder / 'updates.json', {'time': int(now), 'rows': rows})

    def outside(self):
        """Slow, sometimes offline lookups, away from the three second poll."""
        while True:
            try:
                self.refresh_stores()
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass
            time.sleep(300)

    def link_poll(self):
        turn, last, wifi, bt, cable, due = 0, None, None, None, False, True
        while True:
            hidden = self.hidden
            if due or turn % 10 == 0:
                wifi = None if 'wifi' in hidden else dd.wifi()
                bt = None if 'bluetooth' in hidden else dd.bluetooth()
                cable = dd.wired()
                try:
                    dd.awake_again(self.canvas_pid())
                except OSError:
                    pass
            now, total = time.monotonic(), dd.traffic()
            speed = tuple(max(0, a-b)/(now-last[0]) for a, b in zip(total, last[1])) if last else (0, 0)
            last = now, total
            known = dl.read_json(dl.awm_state() / 'weather.json', {}) or {}
            pending = dl.read_json(dl.awm_state() / 'updates.json', {}) or {}
            waiting = (pending.get('rows') or []) if pending.get('time') else None
            GLib.idle_add(self.link_show, wifi, bt, cable, speed, known, waiting, bool(dd.awake_pid()))
            turn += 1
            due = self.link_wake.wait(3)
            self.link_wake.clear()

    def link_show(self, wifi, bt, cable, speed, known, waiting, awake):
        active = next((n for n in (wifi or {}).get('networks', []) if n['active']), None)
        changed = False
        self.want(wifi=wifi is not None or cable, bluetooth=bt is not None, speed=speed, weather=True,
                  awake=True, updates=CAN_UPDATE)
        if active and not cable:
            self.wifi_ring.symbol('wifi', 'WIFI')
            self.wifi_ring.update(active['signal']/100, active['signal'] < 25)
            put_tip(self.wifi, f'{active["ssid"]} · signal {active["signal"]}%')
        else:
            on = bool(wifi and wifi['on'])
            self.wifi_ring.symbol('lan' if cable else 'wifi_find' if on else 'wifi_off', 'LAN' if cable else 'OFF')
            self.wifi_ring.update(1 if cable else 0)
            put_tip(self.wifi, 'Wired network' if cable else 'Wi-Fi · not connected' if on else 'Wi-Fi is off')
        if bt is not None:
            live = [d for d in bt['devices'] if d['connected']]
            level = next((d['battery'] for d in live if d['battery'] is not None), None)
            self.bt_ring.symbol('bluetooth_connected' if live else 'bluetooth' if bt['on'] else 'bluetooth_disabled',
                                'BT' if bt['on'] else 'OFF')
            self.bt_ring.update(0 if not live else 1 if level is None else level/100, level is not None and level <= 20)
            put_tip(self.bluetooth, lang.own(' · '.join(
                d['name'] + (f' {d["battery"]}%' if d['battery'] is not None else '') for d in live)) or
                ('Bluetooth · nothing connected' if bt['on'] else 'Bluetooth is off'))
        if speed:
            changed |= put_text(self.down, 'v ' + dd.rate(speed[0]))
            changed |= put_text(self.up, '^ ' + dd.rate(speed[1]))
            put_tip(self.speed, 'Download and upload per second · click for the stability test')
        data = known.get('data')
        if data:
            now = data['now']
            text, glyph = dd.sky(now['code'], now['day'])
            self.set_sky(glyph)
            changed |= put_text(self.sky_text, dd.degrees(now['temp'], known.get('unit', 'C')))
            put_tip(self.weather, f'{text} · {known["place"]["name"]}')
        else:
            self.set_sky('partly_cloudy_day')
            changed |= put_text(self.sky_text, '…' if known.get('place') else 'city?')
            put_tip(self.weather, 'Weather · waiting for the forecast' if known.get('place') else
                    'Weather · click and type your city')
        self.idle = (() if data else ('weather',)) + (() if waiting else ('updates',))
        self.awake_ring.update(1 if awake else 0)
        put_tip(self.awake, 'Staying awake · click to allow sleep again' if awake else
                'Keep awake · click to hold off lock, screen-off and sleep')
        if waiting:
            self.up_ring.number(str(len(waiting)) if len(waiting) < 1000 else '1k')
            put_tip(self.updates, f'{len(waiting)} updates waiting')
        else:
            cls = 'glyph' if self.symbols else 'word'
            if self.up_ring.text.get_css_classes() != [cls]:
                self.up_ring.text.set_css_classes([cls])
            self.up_ring.symbol('update' if waiting is None else 'check', 'NEW?' if waiting is None else 'OK')
            put_tip(self.updates, 'Updates · click to check for the first time' if waiting is None else
                    'Everything is up to date')
        self.fit()
        if changed:
            self.touch()
        return False

    def audio_watch(self):
        """Ask the sound server for changes, so volume is read only when it changes."""
        while True:
            try:
                proc = subprocess.Popen(['pactl', 'subscribe'], stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True)
            except OSError:
                return
            self.audio_watch_alive, started = True, time.monotonic()
            for line in proc.stdout:
                if re.match(r"^Event '[a-z]+' on (sink|source|server)( #\d+)?$", line.strip()):
                    self.audio_changed.set()
                    self.wake.set()
            proc.wait()
            self.audio_watch_alive = False
            if time.monotonic() - started < 5:
                return
            time.sleep(1)

    def poll(self):
        light, turn, card, audio = None, 0, dd.Graphics(), (None, None)
        while True:
            hidden = self.hidden
            woken = self.wake.is_set()
            if turn % 2 == 0 or woken:
                light = None if 'brightness' in hidden else dd.backlight()
            if turn % (10 if self.audio_watch_alive else 1) == 0 or woken or self.audio_changed.is_set():
                self.audio_changed.clear()
                audio = (None if 'volume' in hidden else dd.audio(dd.SINK),
                         None if 'mic' in hidden else dd.audio(dd.MIC))
            self.wake.clear()
            GLib.idle_add(self.system, dd.cpu_times(), dd.memory(), dd.battery(),
                          audio[0], audio[1], light,
                          False if 'record' in hidden else dd.recording(), (RUNTIME / ZEN_MARK).exists(),
                          None if 'gpu' in hidden else card.look(time.monotonic()))
            turn += 1
            self.wake.wait(3)

    def system(self, cpu, ram, battery, audio, mic, light, filming, zen, gpu):
        self.want(mic=mic, brightness=light is not None)
        if mic:
            self.mic_ring.symbol('mic_off' if mic[1] else 'mic', 'OFF' if mic[1] else 'MIC')
            self.mic_ring.update(1 if mic[1] else mic[0]/100, mic[1])
            put_tip(self.mic, 'Microphone is muted · click to unmute' if mic[1] else
                    f'Microphone is on, {mic[0]}% · click to mute')
        if light is not None:
            self.light_ring.update(light/100)
            put_tip(self.light, f'Brightness {light}% · scroll to change, click for more')
        lit(self.kit['record'], filming, 'hot')
        put_tip(self.kit['record'], 'Recording · click to stop and save' if filming else
                'Record the canvas · saved in Videos/AsciiWm, no sound')
        lit(self.kit['zen'], zen)
        if self.cpu and cpu and cpu[1] > self.cpu[1]:
            busy = 1 - (cpu[0]-self.cpu[0]) / (cpu[1]-self.cpu[1])
            self.cpu_ring.update(busy, busy > .9)
            put_tip(self.stats, f'CPU {busy*100:.0f}% · memory {(ram or 0)*100:.0f}%')
        self.cpu = cpu
        self.ram_ring.update(ram or 0, (ram or 0) > .9)
        self.want(gpu=gpu)
        if gpu:
            self.gpu_ring.update(max(card['busy'] or 0 for card in gpu), any((card['heat'] or 0) >= 87 for card in gpu))
            put_tip(self.gpu, '\n'.join(map(dd.gpu_text, gpu)))
        self.want(volume=audio)
        if audio:
            level, muted = audio
            self.vol_ring.symbol('volume_off' if muted else 'volume_down' if level < 40 else 'volume_up',
                                 'MUTE' if muted else 'VOL')
            self.vol_ring.update(0 if muted else level/100)
            put_tip(self.volume, f'Volume {level}%' + (' · muted' if muted else '') + ' · scroll, click to mute')
        self.want(battery=battery)
        if battery:
            pct, plugged = battery
            self.bat_ring.dot_text(f'{pct}%', 'ring-pct')
            self.bat_ring.update(pct/100, pct <= 20 and not plugged)
            put_tip(self.battery, f'Battery {pct}%' + (' · plugged in' if plugged else ''))
        self.fit()
        if self.mtime() != self.palette_mtime:
            self.colors, self.palette_mtime = dl.shell_palette(), self.mtime()
            self.restyle()
        self.prefs_changed()
        return False

    def move(self):
        """Another edge needs another shape. Same process, so whoever started the bar still knows it."""
        if self.stream and self.stream.poll() is None:
            self.stream.terminate()
        self.pulse.stop()
        os.execve(sys.executable, [sys.executable] + sys.argv, CHILD_ENV)

    @staticmethod
    def _prefs_mtime():
        try:
            return dl.prefs_path().stat().st_mtime_ns
        except OSError:
            return 0

    def set_sky(self, glyph):
        if getattr(self, '_sky', None) == glyph:
            return
        self._sky = glyph
        if isinstance(self.sky_glyph, LedIcon):
            self.sky_glyph.set_visible(True)
            self.sky_glyph.set_symbol(glyph)
        else:
            self.sky_glyph.set_visible(self.symbols)
            self.sky_glyph.set_text(glyph)

    def prefs_changed(self, *_):
        mt = self._prefs_mtime()
        if mt == self.prefs_mtime:
            return
        self.prefs_mtime = mt
        colors, accent = dl.shell_palette(), dl.theme_accent() or design.LED
        if dl.current_theme_name() == '' and self.scene_accent:
            accent = self.scene_accent
        style, motif = dl.theme_style(), dl.theme_motif()
        if (colors != self.colors or accent != self.accent or dl.dot_brightness() != self.dot_bright
                or style != self.theme_style or motif != self.motif):
            self.colors, self.accent, self.theme_style, self.motif = colors, accent, style, motif
            self.restyle()
        if dl.bar_side() != SIDE or dl.bar_mode() != MODE:
            self.move()
        layout = dl.bar_layout()
        if layout != self.layout:
            self.set_layout(layout)
        scale = dl.bar_scale()
        if scale != self.scale:
            self.apply_scale(scale)
        hidden, chosen = dl.bar_hidden(), bool(self.skin) and dl.bar_ascii()
        if self.caelestia:
            hidden = {n for n in hidden if n not in CAELESTIA_FORCE}
        if chosen != self.ascii:
            # The plain and ASCII controls are built with different labels.
            self.move()
        if dl.bar_favorites() != self.fav_keys:
            self.fill_favorites()
            self.show(self.st)
            self.wake.set()
            self.link_wake.set()
        if dl.clock_12() != self.half_days:
            self.half_days = dl.clock_12()
            self.tell_time()
            self.fit()
        if hidden != self.hidden:
            self.hidden = hidden
            self.show(self.st)
            self.wake.set()
            self.link_wake.set()

        self.pulse.configure()

    def spoken(self):
        """Another language: other widths, and texts made from parts."""
        self.fitted = None
        self.tell_time()
        self.show(self.st)
        self.wake.set()
        self.link_wake.set()

    def remember(self):
        """After AsciiWm restarts, bring widgets and the Alt+1-4 places back; then keep both on record."""
        try:
            marker = RUNTIME / 'awm' / f'session-{dl._peer_pid(Path(SOCK))}'
        except OSError:
            return
        saved = dl.read_json(dl.session_path(), {})
        saved = saved if isinstance(saved, dict) else {}
        if not marker.exists():
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
            if dl.prefs().get('reopen', True):
                self.reopen(saved)
        last = None
        while Path(SOCK).is_socket():
            if self.st:
                dl.remember_widget_positions(self.st)
            marks = skin.ask_reply(SOCK, {'Bookmark': {}}, 'Bookmarks')
            if marks is not None:
                now = {'widgets': dl.session_widgets(self.st), 'places': marks}
                if now == last and now != saved:
                    dl.write_json(dl.session_path(), now)
                    saved = now
                last = now
            time.sleep(4)

    def reopen(self, saved):
        env = dict(CHILD_ENV, ASCIIWM_SOCKET=SOCK)
        for name, at in (saved.get('places') or {}).items():
            if isinstance(at, list) and len(at) == 2:
                dl.canvas_msg('bookmark', str(name), str(at[0]), str(at[1]))
        for name, at in (saved.get('widgets') or {}).items():
            if name != 'hud' and name not in dl.WIDGET_NAMES:
                continue
            try:
                subprocess.run([AWMW, 'open', name], env=env, timeout=15, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                continue
            win = dl.widget_running(name)
            if win and at:
                dl.canvas_msg('move', '--id', str(win['id']), str(at[0]), str(at[1]))
                dl.remember_widget_position(name, at[0], at[1])

    def tell_time(self):
        now = dl.clock_text()
        if TALL:
            now = now.replace(':', '\n').replace(' ', '\n')
        put_text(self.time, now)
        lines = now.split('\n')
        wide = max(self.skin.lib.strip_clock_width(part.encode()) for part in lines) if self.ascii else 0
        self.time.set_size_request(round(wide) + 3 if wide else -1, 29*len(lines) if self.ascii and TALL else -1)
        put_text(self.date, lang.strftime('%a\n%d\n%b' if TALL else '%a %d %b'))
        self.draw_date()
        self.touch()

    def draw_date(self, room=None):
        """Characters for the date too, unless the bar is short of room or its letters are not among them."""
        room = self.wide_date = self.wide_date if room is None else room
        wide, self.drawn_date = 0, ()
        if self.ascii and room and not TALL:
            wide, self.drawn_date = bar_date.layout(self.skin.lib, self.date.get_text(), lang.now,
                                                    self.date.get_scale_factor())
        self.date.set_opacity(0 if wide else 1)
        self.date.set_size_request(round(wide) + 3 if wide else -1, -1)

    def tick(self):
        self.tell_time()
        self.fit()
        GLib.timeout_add(int((60 - time.time() % 60) * 1000) + 40, self.tick)
        return False

    def run(self):
        try:
            from gi.repository import GLibUnix
            watch = GLibUnix.signal_add
        except (ImportError, AttributeError):
            watch = GLib.unix_signal_add
        watch(GLib.PRIORITY_HIGH, signal.SIGTERM, self.loop.quit)
        lang.changed(self.spoken)
        self.show(dl.state() or {})
        self.tick()
        self.win.present()
        self.pulse.start()
        self.prefs_dir = Gio.File.new_for_path(str(dl.prefs_path().parent)).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.prefs_dir.connect('changed', self.prefs_changed)
        self.prefs_file = Gio.File.new_for_path(str(dl.prefs_path())).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.prefs_file.connect('changed', self.prefs_changed)
        for work in (self.follow, self.poll, self.remember, self.link_poll, self.outside, self.audio_watch):
            threading.Thread(target=work, daemon=True).start()
        self.loop.run()
        self.pulse.stop()
        if self.stream and self.stream.poll() is None:
            self.stream.terminate()


if __name__ == '__main__':
    GLib.set_prgname(NAME)
    Gtk.init()
    if not LS.is_supported():
        sys.exit('AsciiWm bar needs gtk4-layer-shell')
    lang.follow(mirror=False)
    Bar().run()
