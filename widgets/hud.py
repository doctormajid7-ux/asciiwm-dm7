#!/usr/bin/python3
"""A small pinned status widget for the canvas: time, zoom, windows, load."""
import json
import os
import subprocess
import sys
import time
import signal
from pathlib import Path

import gi

gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk, Gio, GLib

ROOT = Path(__file__).resolve().parent.parent
signal.signal(signal.SIGCHLD, signal.SIG_IGN)
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
GLib.set_prgname('asciiwm.hud')
os.environ.setdefault('GSK_RENDERER', 'cairo')
Gtk.init()
sys.path[:0] = [str(ROOT), str(ROOT / 'widgets')]
import awmlib  # noqa: E402
import chars  # noqa: E402
import design  # noqa: E402
import lang  # noqa: E402
ASCII = awmlib.cards_ascii()
design.apply_palette(awmlib.shell_palette(), awmlib.theme_accent() or design.LED)

css = Gtk.CssProvider()
css.load_from_string(f"""
window {{ background: transparent; }}
.card {{ background: {design.rgba(design.SURFACE, .93)}; border: 1px solid {design.BORDER}; border-radius: 2px;
        padding: 10px 14px; color: {design.TEXT}; font-family: {design.FONT_UI};
        box-shadow: 0 14px 36px rgba(0,0,0,.6); }}
.time {{ font-size: 32px; font-weight: 700; letter-spacing: -1px; }}
.date {{ font-size: 10px; color: {design.MUTED}; letter-spacing: 1.2px; }}
.rows {{ margin-top: 4px; }}
.k {{ color: {design.MUTED}; font-size: 11px; }}
.v {{ color: {design.TEXT}; font-size: 11px; font-weight: 600; }}
.zoom {{ color: {design.LED}; }}
""" + ("""
.card { border-color: transparent; border-radius: 0; padding: 16px 18px; }
.time { font-size: 30px; }
""" if ASCII else ''))
Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                          Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

lang.follow()
win = Gtk.Window(title='AsciiWm HUD', decorated=False, resizable=False)
win.connect('close-request', lambda *_: sys.exit(0))
card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=['card'])
card.set_size_request(236, -1)
card.set_cursor(Gdk.Cursor.new_from_name('grab'))
_hud_drag = Gtk.GestureClick(button=1)
def _hud_move(g, _n, x, y):
    surf = win.get_surface()
    dev = g.get_current_event_device()
    ev = g.get_current_event()
    if surf and isinstance(surf, Gdk.Toplevel) and dev and ev:
        surf.begin_move(dev, 1, x, y, ev.get_time())
_hud_drag.connect('pressed', _hud_move)
card.add_controller(_hud_drag)
shown = chars.dressed(card) if ASCII else card
SIDE, (_, _, right, bottom) = awmlib.bar_side(), awmlib.bar_room()
shown.set_margin_end(right)
shown.set_margin_bottom(bottom)
win.set_child(shown)
prefs = Gio.File.new_for_path(str(awmlib.prefs_path())).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
prefs.connect('changed', lambda *_: awmlib.bar_side() != SIDE and os.execv(sys.executable, [sys.executable] + sys.argv))

clock = (chars.Big('00:00', 44, design.TEXT) if ASCII and chars.painter() else
         Gtk.Label(label='--:--', xalign=0, css_classes=['time']))
date = Gtk.Label(label='', xalign=0, css_classes=['date'])
card.append(clock)
card.append(date)
rows = Gtk.Grid(column_spacing=12, row_spacing=2, margin_top=6)
card.append(rows)


def cell(row, key, cls='v'):
    k = Gtk.Label(label=key, xalign=0, css_classes=['k'])
    v = Gtk.Label(label='–', xalign=0, css_classes=[cls])
    rows.attach(k, 0, row, 1, 1)
    rows.attach(v, 1, row, 1, 1)
    return v


zoom_v = cell(0, 'zoom', 'v zoom')
wins_v = cell(1, 'windows')
load_v = cell(2, 'load')

_last = {'cpu': None, 't': None}


def cpu_percent():
    try:
        with open('/proc/stat') as f:
            parts = [float(x) for x in f.readline().split()[1:]]
        idle, total = parts[3] + parts[4], sum(parts)
        prev = _last['cpu']
        _last['cpu'] = (idle, total)
        if not prev:
            return None
        didle, dtotal = idle - prev[0], total - prev[1]
        return 100.0 * (1 - didle / dtotal) if dtotal else None
    except Exception:
        return None


def mem_percent():
    try:
        info = {}
        with open('/proc/meminfo') as f:
            for line in f:
                k, v = line.split(':', 1)
                info[k] = float(v.split()[0])
        return 100.0 * (1 - info['MemAvailable'] / info['MemTotal'])
    except Exception:
        return None


def canvas_state():
    env = dict(os.environ)
    try:
        out = subprocess.run([str(ROOT / 'asciiwm'), 'msg', '--json', 'state'],
                             capture_output=True, text=True, timeout=2, env=env)
        s = json.loads(out.stdout)['Ok']['State']
        return s.get('zoom', 1.0), len(s.get('windows', []))
    except Exception:
        return None, None


def tick():
    now = time.localtime()
    clock.set_text(awmlib.clock_text(now, half=False))
    date.set_text((lang.strftime('%a %d %b', now).upper() + '  ' + awmlib.clock_half(now)).strip())
    z, n = canvas_state()
    zoom_v.set_text(f'{z * 100:.0f}%' if z else '—')
    wins_v.set_text(str(n) if n is not None else '—')
    cpu, mem = cpu_percent(), mem_percent()
    bits = []
    if cpu is not None:
        bits.append(f'cpu {cpu:.0f}%')
    if mem is not None:
        bits.append(f'ram {mem:.0f}%')
    load_v.set_text('  '.join(bits) or '—')
    return True


tick()
GLib.timeout_add(1000, tick)
win.present()
GLib.MainLoop().run()