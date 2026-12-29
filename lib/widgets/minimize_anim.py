#!/usr/bin/python3
"""Short overlay: shrink a snapshot of a window into its taskbar icon.

Started in the background by awmlib.minimize_window() with a JSON spec:
{"png": path, "rect": [x, y, w, h], "target": [x, y], "speed": 0.5, "screen": [w, h]}
It exits by itself when the animation ends, and removes the snapshot.
"""
import json
import math
import os
import sys
import time
from pathlib import Path

LIB = 'libgtk4-layer-shell.so.0'
if 'libgtk4-layer-shell' not in os.environ.get('LD_PRELOAD', ''):
    env = dict(os.environ)
    env['LD_PRELOAD'] = LIB + (':' + env['LD_PRELOAD'] if env.get('LD_PRELOAD') else '')
    os.execve(sys.executable, [sys.executable] + sys.argv, env)
rest = ':'.join(p for p in os.environ.pop('LD_PRELOAD', '').split(':') if p and 'libgtk4-layer-shell' not in p)
if rest:
    os.environ['LD_PRELOAD'] = rest

os.environ.setdefault('GTK_A11Y', 'none')
os.environ.setdefault('GSK_RENDERER', 'cairo')

import cairo  # noqa: E402
import gi  # noqa: E402
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import Gtk4LayerShell as LS  # noqa: E402
gi.require_version('Gtk', '4.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gtk, Gdk, GLib, GdkPixbuf  # noqa: E402


def cleanup(path):
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


def main():
    try:
        spec = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
        png = spec['png']
        sx, sy, sw, sh = (float(v) for v in spec['rect'])
        tx, ty = (float(v) for v in spec['target'])
        scr_w, scr_h = (float(v) for v in spec.get('screen') or [0, 0])
        speed = float(spec.get('speed', 0.5))
        ready = spec.get('ready')
        pix = GdkPixbuf.Pixbuf.new_from_file(png)
    except Exception:
        if len(sys.argv) > 1:
            try:
                cleanup(json.loads(sys.argv[1]).get('png', ''))
            except Exception:
                pass
        return 1
    if pix is None or pix.get_width() <= 0:
        cleanup(png)
        return 1
    duration = max(0.12, min(0.60, 0.10 + 0.42 * (1.0 - max(0.0, min(1.0, speed)))))
    end_size = 34.0

    win = Gtk.Window(title='awm-minimize', decorated=False, resizable=False)
    LS.init_for_window(win)
    LS.set_namespace(win, 'awm-minimize')
    LS.set_layer(win, LS.Layer.OVERLAY)
    LS.set_exclusive_zone(win, -1)
    LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
    for edge in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
        LS.set_anchor(win, edge, True)
        LS.set_margin(win, edge, 0)
    win.set_default_size(int(scr_w) or 1920, int(scr_h) or 1080)
    css = Gtk.CssProvider()
    css.load_from_string('window { background: transparent; }')
    Gtk.StyleContext.add_provider_for_display(win.get_display(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    area = Gtk.DrawingArea(hexpand=True, vexpand=True)
    win.set_child(area)
    win.set_can_target(False)
    loop = GLib.MainLoop()
    started = time.monotonic()

    def frame(_area, cr, w, h):
        t = max(0.0, min(1.0, (time.monotonic() - started) / duration))
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        k = 1.0 - (1.0 - t) ** 3
        # The window screenshot includes its shadow: spread the start rect by that margin.
        pad_x = max(0.0, (pix.get_width() - sw) / 2.0)
        pad_y = max(0.0, (pix.get_height() - sh) / 2.0)
        x0, y0 = sx - pad_x, sy - pad_y
        w0, h0 = sw + 2 * pad_x, sh + 2 * pad_y
        x = x0 + ((tx - end_size / 2) - x0) * k
        y = y0 + ((ty - end_size / 2) - y0) * k
        rw = w0 + (end_size - w0) * k
        rh = h0 + (end_size - h0) * k
        if rw <= 1 or rh <= 1:
            return
        alpha = 1.0 if t < .72 else max(0.0, 1.0 - (t - .72) / .28)
        cr.save()
        cr.translate(x, y)
        cr.scale(rw / max(1, pix.get_width()), rh / max(1, pix.get_height()))
        pw, ph = max(1, pix.get_width()), max(1, pix.get_height())
        radius = min(12.0 * (1.0 - k), pw / 2, ph / 2)
        cr.new_sub_path()
        cr.arc(pw - radius, radius, radius, -math.pi / 2, 0)
        cr.arc(pw - radius, ph - radius, radius, 0, math.pi / 2)
        cr.arc(radius, ph - radius, radius, math.pi / 2, math.pi)
        cr.arc(radius, radius, radius, math.pi, 3 * math.pi / 2)
        cr.close_path()
        cr.clip()
        Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
        cr.paint_with_alpha(alpha)
        cr.restore()

    area.set_draw_func(frame)
    tick_state = {'id': None}

    def tick():
        t = (time.monotonic() - started) / duration
        if t >= 1.0:
            loop.quit()
            return False
        area.queue_draw()
        return True

    def stop(*_):
        cleanup(png)
        loop.quit()
        return False

    win.connect('close-request', lambda *_: stop() or True)
    win.present()

    def mark_ready():
        if ready:
            try:
                Path(ready).write_text('1')
            except OSError:
                pass
        return False

    GLib.timeout_add(25, mark_ready)
    tick_state['id'] = GLib.timeout_add(16, tick)
    GLib.timeout_add(int((duration + 0.6) * 1000), stop)
    loop.run()
    cleanup(png)
    return 0


if __name__ == '__main__':
    sys.exit(main())
