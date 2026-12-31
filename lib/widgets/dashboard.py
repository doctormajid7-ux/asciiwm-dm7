#!/usr/bin/python3
"""Caelestia-style dashboard, centered on the screen.

Shows weather, a month calendar, notifications and media controls in one
Material You panel. Opened from the bar clock (Caelestia motif) or with
`awmw toggle dashboard`.
"""
import atexit
import calendar
from datetime import date
import fcntl
import os
from pathlib import Path
import signal
import sys
import threading
import time

LIB = 'libgtk4-layer-shell.so.0'
if __name__ == '__main__' and 'libgtk4-layer-shell' not in os.environ.get('LD_PRELOAD', ''):
    env = dict(os.environ)
    env['LD_PRELOAD'] = LIB + (':' + env['LD_PRELOAD'] if env.get('LD_PRELOAD') else '')
    os.execve(sys.executable, [sys.executable] + sys.argv, env)

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
os.environ.setdefault('GSK_RENDERER', 'cairo')

import gi  # noqa: E402
gi.require_version('Gdk', '4.0')
gi.require_version('Gtk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, Gtk4LayerShell as LS  # noqa: E402

import awmlib as dl  # noqa: E402
import desktop_data as dd  # noqa: E402
import design  # noqa: E402
import dotmatrix  # noqa: E402
from dotmatrix import LedIcon  # noqa: E402
import lang  # noqa: E402

WEATHER = dl.awm_state() / 'weather.json'
WEEKDAYS = ('Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su')


def label(text='', cls='', xalign=0, wrap=False, lines=0, hexpand=False, ellipsize=False):
    lab = Gtk.Label(label=text, xalign=xalign)
    if cls:
        lab.set_css_classes([cls])
    if hexpand:
        lab.set_hexpand(True)
    if wrap:
        lab.set_wrap(True)
        lab.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        if lines:
            lab.set_lines(lines)
            lab.set_ellipsize(Pango.EllipsizeMode.END)
    elif ellipsize:
        lab.set_ellipsize(Pango.EllipsizeMode.END)
    return lab


def clear_box(box):
    while child := box.get_first_child():
        box.remove(child)


def stamp(seconds):
    minutes, seconds = divmod(max(0, int(seconds or 0)), 60)
    return f'{minutes}:{seconds:02d}'


class Dashboard:
    def __init__(self):
        GLib.set_prgname('awm-dashboard')
        Gtk.init()
        if not LS.is_supported():
            sys.exit('AsciiWm dashboard needs gtk4-layer-shell')
        lang.follow(watch=False)
        self.loop = GLib.MainLoop()
        self.accent = dl.theme_accent() or design.LED
        self.colors = dl.shell_palette()
        design.apply_palette(self.colors, self.accent, dl.theme_style(), dl.theme_motif(), dl.theme_fonts())
        self.scale = max(1.0, min(1.5, dl.ui_scale()))
        self.alive = True
        self.focused = False
        self._focus_timer = None
        self.cal_view = date.today()
        self.cal_sel = date.today()
        self.media_player = None
        self.media_options = []
        self.media_sig = None
        self.notif_sig = None
        self.weather_sig = None
        self._weather_busy = False
        self._weather_last = 0.0
        self._tick = 0

        win = self.win = Gtk.Window(title='AsciiWm · Dashboard', decorated=False, resizable=False)
        LS.init_for_window(win)
        LS.set_namespace(win, 'awm-dashboard')
        LS.set_layer(win, LS.Layer.OVERLAY)
        LS.set_exclusive_zone(win, 0)
        LS.set_keyboard_mode(win, LS.KeyboardMode.ON_DEMAND)
        win.connect('close-request', lambda *_: self.quit())
        key = Gtk.EventControllerKey()
        key.connect('key-pressed', self.on_key)
        win.add_controller(key)

        style = Gtk.CssProvider()
        style.load_from_string(self.css())
        Gtk.StyleContext.add_provider_for_display(win.get_display(), style, Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)

        # Transparent full-screen backdrop under the panel: a click outside closes the dashboard.
        backdrop = self.backdrop = Gtk.Window(title='AsciiWm · Dashboard backdrop', decorated=False,
                                              resizable=False)
        LS.init_for_window(backdrop)
        LS.set_namespace(backdrop, 'awm-dashboard-backdrop')
        LS.set_layer(backdrop, LS.Layer.OVERLAY)
        LS.set_exclusive_zone(backdrop, 0)
        LS.set_keyboard_mode(backdrop, LS.KeyboardMode.NONE)
        for edge in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
            LS.set_anchor(backdrop, edge, True)
        backdrop.set_child(Gtk.Box())
        click = Gtk.GestureClick(button=1)
        click.connect('pressed', lambda *_: self.quit())
        backdrop.add_controller(click)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(14 * self.scale), css_classes=['dash'])
        self.head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=round(12 * self.scale))
        left_head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, hexpand=True)
        self.clock_lab = label('', 'dash-clock')
        self.date_lab = label('', 'dash-date')
        left_head.append(self.clock_lab)
        left_head.append(self.date_lab)
        self.head.append(left_head)
        close = Gtk.Button(label='×', css_classes=['dash-close'], tooltip_text='Close · Esc', valign=Gtk.Align.CENTER)
        close.connect('clicked', lambda *_: self.quit())
        self.head.append(close)
        root.append(self.head)

        main = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=round(14 * self.scale), vexpand=True)
        left_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(14 * self.scale))
        left_col.set_size_request(round(380 * self.scale), -1)
        right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(14 * self.scale), hexpand=True)
        main.append(left_col)
        main.append(right_col)
        root.append(main)

        left_col.append(self.build_weather())
        cal = self.build_calendar()
        cal.set_vexpand(True)
        left_col.append(cal)
        right_col.append(self.build_media())
        notif = self.build_notifications()
        notif.set_vexpand(True)
        right_col.append(notif)

        win.set_child(root)
        self.place()
        self.refresh_clock()
        self.refresh_weather()
        self.refresh_notifications(force=True)
        self.render_calendar()
        self.start_weather_if_needed()
        threading.Thread(target=self.media_loop, daemon=True).start()

    def css(self):
        s = self.scale
        px = lambda n: max(1, round(n * s))  # noqa: E731
        surface, surface2 = design.SURFACE, design.SURFACE_2
        raised, hover = design.RAISED, design.RAISED_HOVER
        text, muted, dim = design.TEXT, design.MUTED, design.DIM
        accent, on_accent = design.LED, design.ink_on(design.LED)
        field = design.FIELD
        shadow = '0 12px 32px rgba(0,0,0,.32)' if design._luma(surface) < .48 else '0 10px 26px rgba(90,50,62,.16)'
        return f"""
window {{ background: transparent; }}
.dash {{ font-family: {design.FONT_UI}; color: {text}; background: {design.rgba(surface, .93)};
         border-radius: {px(32)}px; padding: {px(18)}px; box-shadow: {shadow}; }}
.tile {{ background: {surface2}; color: {text}; border: 0; border-radius: {px(28)}px;
         padding: {px(16)}px {px(18)}px; box-shadow: {shadow}; }}
.tile.media {{ background: {raised}; }}
.tile-head {{ color: {muted}; font-family: {design.FONT_UI}; font-size: {px(12)}px; font-weight: 600; }}
.dash-clock {{ color: {text}; font-family: {design.FONT_UI}; font-size: {px(42)}px; font-weight: 500;
               letter-spacing: -1px; }}
.dash-date {{ color: {muted}; font-family: {design.FONT_UI}; font-size: {px(13)}px; font-weight: 500; }}
.tile-title {{ color: {text}; font-family: {design.FONT_UI}; font-size: {px(19)}px; font-weight: 600; }}
.month {{ color: {text}; font-family: {design.FONT_UI}; font-size: {px(18)}px; font-weight: 600; }}
.weather-temp {{ color: {text}; font-family: {design.FONT_UI}; font-size: {px(46)}px; font-weight: 500; }}
.weather-cond {{ color: {text}; font-family: {design.FONT_UI}; font-size: {px(15)}px; font-weight: 600; }}
.media-title {{ color: {text}; font-family: {design.FONT_UI}; font-size: {px(18)}px; font-weight: 600; }}
.media-artist {{ color: {muted}; font-family: {design.FONT_UI}; font-size: {px(13)}px; }}
.dim, .small {{ color: {muted}; font-family: {design.FONT_UI}; font-size: {px(11)}px; }}
.weight {{ color: {text}; font-family: {design.FONT_UI}; font-size: {px(13)}px; font-weight: 600; }}
.dash button {{ background: transparent; color: {text}; border: 0; box-shadow: none; outline: none;
                border-radius: 99px; min-height: {px(30)}px; min-width: {px(30)}px; padding: {px(4)}px {px(9)}px;
                font-family: {design.FONT_UI}; font-size: {px(13)}px; font-weight: 500; }}
.dash button:hover {{ background: {hover}; }}
.dash button.pill {{ background: {raised}; }}
.dash button.pill:hover {{ background: {hover}; }}
.dash button.primary {{ background: {accent}; color: {on_accent}; }}
.dash button.primary:hover {{ background: {design.LED_SOFT}; }}
.dash button.day {{ background: transparent; color: {text}; border-radius: 99px; padding: 0;
                    min-height: {px(30)}px; min-width: 0; font-size: {px(12)}px; font-weight: 500; }}
.dash button.day:hover {{ background: {hover}; }}
.dash button.day.other {{ color: {dim}; }}
.dash button.day.today {{ background: {accent}; color: {on_accent}; font-weight: 700; }}
.dash button.day.today:hover {{ background: {design.LED_SOFT}; }}
.dash button.media-btn {{ background: {hover}; min-width: {px(38)}px; min-height: {px(38)}px; padding: 0;
                          font-size: {px(17)}px; }}
.dash button.media-btn:hover {{ background: {design.RAISED_ACTIVE}; }}
.dash button.media-btn.play {{ background: {accent}; color: {on_accent}; min-width: {px(48)}px;
                               min-height: {px(48)}px; font-size: {px(20)}px; }}
.dash button.media-btn.play:hover {{ background: {design.LED_SOFT}; }}
.dash button.dash-close {{ background: {raised}; min-width: {px(30)}px; min-height: {px(30)}px;
                           padding: 0; font-size: {px(18)}px; color: {muted}; }}
.dash button.dash-close:hover {{ background: {hover}; color: {text}; }}
.dash entry {{ background: {field}; color: {text}; border: 0; border-radius: 99px;
               padding: {px(7)}px {px(13)}px; min-height: {px(30)}px; font-family: {design.FONT_UI};
               font-size: {px(12)}px; }}
.dash entry:focus {{ box-shadow: inset 0 0 0 2px {accent}; }}
.dash progressbar, .dash progressbar trough, .dash progressbar progress,
.dash progressbar slider, .dash scale slider {{ min-width: 0; min-height: 0; }}
.dash progressbar {{ min-height: {px(5)}px; }}
.dash progressbar trough {{ background: {design.BORDER_SOFT}; border: 0; border-radius: 99px;
                            min-height: {px(5)}px; padding: 0; }}
.dash progressbar progress {{ background: {accent}; border: 0; border-radius: 99px; min-height: {px(5)}px; }}
.notice {{ background: {surface}; border: 0; border-radius: {px(18)}px; padding: {px(10)}px {px(12)}px; }}
.notice-title {{ color: {text}; font-family: {design.FONT_UI}; font-size: {px(13)}px; font-weight: 600; }}
.notice-body {{ color: {muted}; font-family: {design.FONT_UI}; font-size: {px(12)}px; }}
.notice-app {{ color: {accent}; font-family: {design.FONT_UI}; font-size: {px(10)}px; font-weight: 600; }}
.notice-time {{ color: {dim}; font-family: {design.FONT_UI}; font-size: {px(10)}px; }}
.notice-close {{ min-width: {px(22)}px; min-height: {px(22)}px; padding: 0; font-size: {px(13)}px;
                 color: {dim}; }}
.notice-close:hover {{ background: {hover}; color: {text}; }}
"""

    def place(self):
        """Center the panel on the active output, below the bar if there is one."""
        st = dl.state() or {}
        vw, vh = dl.viewport(st)
        if not vw or not vh:
            vw, vh = 1920, 1080
        left, top, right, bottom = dl.bar_room()
        w = min(round(940 * self.scale), max(480, round(vw - 32)))
        h = min(round(700 * self.scale), max(420, round(vh - 32)))
        # Layer-shell already offsets the surface by the bar's exclusive zone; remove it
        # so the panel sits in the true middle of the output.
        x = max(12, round((vw - w) / 2) - left)
        y = max(12, round((vh - h) / 2) - top)
        for edge in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
            LS.set_anchor(self.win, edge, False)
        LS.set_anchor(self.win, LS.Edge.TOP, True)
        LS.set_anchor(self.win, LS.Edge.LEFT, True)
        LS.set_margin(self.win, LS.Edge.LEFT, x)
        LS.set_margin(self.win, LS.Edge.TOP, y)
        self.win.set_size_request(w, h)

    # ---- window lifecycle -------------------------------------------------

    def on_key(self, _c, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape:
            self.quit()
            return True
        return False

    def quit(self, *_):
        self.alive = False
        self.loop.quit()
        return True

    # ---- header -----------------------------------------------------------

    def refresh_clock(self):
        now = time.localtime()
        self.clock_lab.set_text(time.strftime('%H:%M', now))
        self.date_lab.set_text(lang.strftime('%A %d %B', now))

    # ---- weather ----------------------------------------------------------

    def build_weather(self):
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(8 * self.scale), css_classes=['tile'])
        head = Gtk.Box(spacing=round(8 * self.scale))
        head.append(label('Weather', 'tile-head', hexpand=True))
        self.weather_city = label('', 'dim')
        head.append(self.weather_city)
        self.weather_change = Gtk.Button(label='Change', css_classes=['pill'])
        self.weather_change.connect('clicked', lambda *_: self.toggle_city())
        head.append(self.weather_change)
        tile.append(head)

        body = Gtk.Box(spacing=round(12 * self.scale), margin_top=round(2 * self.scale))
        self.weather_icon = LedIcon('partly_cloudy_day', round(62 * self.scale), design.LED_SOFT, glow=False)
        body.append(self.weather_icon)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, valign=Gtk.Align.CENTER)
        self.weather_temp = label('', 'weather-temp')
        self.weather_cond = label('', 'weather-cond')
        self.weather_feels = label('', 'small')
        side.append(self.weather_temp)
        side.append(self.weather_cond)
        side.append(self.weather_feels)
        body.append(side)
        tile.append(body)

        self.weather_days = Gtk.Box(spacing=round(8 * self.scale), homogeneous=True, margin_top=round(4 * self.scale))
        self.forecast_icons, self.forecast_days, self.forecast_temps = [], [], []
        for _ in range(5):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(2 * self.scale), valign=Gtk.Align.CENTER)
            day = label('', 'small', xalign=.5)
            icon = LedIcon('cloud', round(22 * self.scale), design.MUTED, glow=False)
            icon.set_halign(Gtk.Align.CENTER)
            temp = label('', 'weight', xalign=.5)
            col.append(day)
            col.append(icon)
            col.append(temp)
            self.weather_days.append(col)
            self.forecast_days.append(day)
            self.forecast_icons.append(icon)
            self.forecast_temps.append(temp)
        tile.append(self.weather_days)

        self.city_row = Gtk.Box(spacing=round(6 * self.scale), margin_top=round(4 * self.scale))
        self.city_entry = Gtk.Entry(placeholder_text='Type your city', hexpand=True, max_length=60)
        self.city_entry.connect('activate', lambda *_: self.set_city())
        self.city_row.append(self.city_entry)
        set_b = Gtk.Button(label='Set', css_classes=['primary'])
        set_b.connect('clicked', lambda *_: self.set_city())
        self.city_row.append(set_b)
        self.city_row.set_visible(False)
        tile.append(self.city_row)
        self.weather_status = label('', 'small')
        self.weather_status.set_visible(False)
        tile.append(self.weather_status)
        return tile

    def toggle_city(self):
        show = not self.city_row.get_visible()
        self.city_row.set_visible(show)
        if show:
            self.city_entry.grab_focus()

    def start_weather_if_needed(self):
        known = dl.read_json(WEATHER, {}) or {}
        if known.get('place') and time.time() - known.get('time', 0) > 1500 and not self._weather_busy:
            self.fetch_weather(known['place'])

    def refresh_weather(self, *_):
        known = dl.read_json(WEATHER, {}) or {}
        data, place, unit = known.get('data'), known.get('place'), known.get('unit', 'C')
        if not place or not data:
            self.weather_icon.set_symbol('cloud')
            self.weather_temp.set_text('—')
            self.weather_cond.set_text('No city yet')
            self.weather_feels.set_text('Type your city to load the forecast')
            self.weather_city.set_text('')
            self.city_row.set_visible(True)
        else:
            now = data['now']
            text, glyph = dd.sky(now['code'], now['day'])
            self.weather_icon.set_symbol(glyph if dotmatrix.has_icon(glyph) else 'cloud')
            self.weather_temp.set_text(dd.degrees(now['temp'], unit))
            self.weather_cond.set_text(text)
            self.weather_feels.set_text(
                f'Feels like {dd.degrees(now["feels"], unit)} · humidity {now["humid"]:.0f}%')
            self.weather_city.set_text(place.get('name', ''))
            self.city_row.set_visible(False)
            for i, col in enumerate(self.weather_days):
                days = data.get('days') or []
                if i >= len(days):
                    col.set_visible(False)
                    continue
                d = days[i]
                col.set_visible(True)
                name = 'Today' if i == 0 else lang.strftime('%a', time.strptime(d['date'], '%Y-%m-%d'))
                self.forecast_days[i].set_text(name)
                _txt, glyph_day = dd.sky(d['code'])
                self.forecast_icons[i].set_symbol(glyph_day if dotmatrix.has_icon(glyph_day) else 'cloud')
                self.forecast_temps[i].set_text(f'{dd.degrees(d["low"], unit)} / {dd.degrees(d["high"], unit)}')
        self.weather_status.set_visible(False)
        self.weather_sig = (place.get('name') if place else None, round(data['now']['temp'], 1) if data else None,
                            unit, len((data or {}).get('days') or []))

    def fetch_weather(self, place):
        if self._weather_busy:
            return
        self._weather_busy = True
        self.weather_status.set_text('Loading…')
        self.weather_status.set_visible(True)

        def work():
            data = dd.forecast(place)
            GLib.idle_add(self.weather_arrived, place, data)

        threading.Thread(target=work, daemon=True).start()

    def weather_arrived(self, place, data):
        self._weather_busy = False
        if not self.alive:
            return False
        if data:
            old = dl.read_json(WEATHER, {}) or {}
            dl.write_json(WEATHER, {**old, 'place': place, 'data': data, 'time': int(time.time())})
            self._weather_last = time.time()
            self.refresh_weather()
            self.weather_status.set_visible(False)
        else:
            self.weather_status.set_text('Could not reach open-meteo.com')
            self.weather_status.set_visible(True)
        return False

    def set_city(self):
        name = ' '.join(self.city_entry.get_text().split())
        if not name or self._weather_busy:
            return
        self._weather_busy = True
        self.weather_status.set_text(f'Looking for {name}…')
        self.weather_status.set_visible(True)

        def work():
            place = dd.find_city(name)
            data = place and dd.forecast(place)
            GLib.idle_add(self.city_found, name, place, data)

        threading.Thread(target=work, daemon=True).start()

    def city_found(self, name, place, data):
        self._weather_busy = False
        if not self.alive:
            return False
        if not place:
            self.weather_status.set_text(f'Could not find {name}')
            self.weather_status.set_visible(True)
            return False
        if not data:
            self.weather_status.set_text('Could not reach open-meteo.com')
            self.weather_status.set_visible(True)
            return False
        dl.write_json(WEATHER, {'place': place, 'data': data, 'time': int(time.time())})
        self.city_entry.set_text('')
        self.city_row.set_visible(False)
        self._weather_last = time.time()
        self.refresh_weather()
        return False

    # ---- calendar ---------------------------------------------------------

    def build_calendar(self):
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(6 * self.scale), css_classes=['tile'])
        head = Gtk.Box(spacing=round(4 * self.scale))
        head.append(label('Calendar', 'tile-head', hexpand=True))
        for text, delta in (('‹', -1), ('Today', 0), ('›', 1)):
            b = Gtk.Button(label=text, css_classes=['pill'])
            b.connect('clicked', lambda _, d=delta: self.cal_move(d))
            head.append(b)
        tile.append(head)
        self.cal_title = label('', 'month')
        self.cal_title.set_margin_top(round(2 * self.scale))
        tile.append(self.cal_title)
        grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, column_spacing=round(2 * self.scale),
                        row_spacing=round(2 * self.scale), vexpand=True, margin_top=round(2 * self.scale))
        tile.append(grid)
        for i, name in enumerate(WEEKDAYS):
            grid.attach(label(name, 'dim', xalign=.5), i, 0, 1, 1)
        self.cal_buttons = []
        for i in range(42):
            b = Gtk.Button(label='', css_classes=['day'])
            b.connect('clicked', lambda _b, n=i: self.cal_pick(n))
            grid.attach(b, i % 7, 1 + i // 7, 1, 1)
            self.cal_buttons.append(b)
        return tile

    def cal_move(self, delta):
        if not delta:
            self.cal_view = self.cal_sel = date.today()
        else:
            year, month = divmod(self.cal_view.year * 12 + self.cal_view.month - 1 + delta, 12)
            if 1 <= year <= 9999:
                self.cal_view = date(year, month + 1, 1)
        self.render_calendar()

    def cal_pick(self, index):
        first = self.cal_view.replace(day=1).weekday()
        day = index - first + 1
        days = calendar.monthrange(self.cal_view.year, self.cal_view.month)[1]
        if 1 <= day <= days:
            self.cal_sel = self.cal_view.replace(day=day)
            self.render_calendar()

    def render_calendar(self):
        self.cal_title.set_text(lang.strftime('%B %Y', self.cal_view))
        weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(self.cal_view.year, self.cal_view.month)
        rows = (weeks + [[0] * 7] * 6)[:6]
        today = date.today()
        for i, b in enumerate(self.cal_buttons):
            row, col = divmod(i, 7)
            day = rows[row][col]
            b.set_visible(True)
            b.set_sensitive(bool(day))
            if day:
                d = date(self.cal_view.year, self.cal_view.month, day)
                b.set_label(str(day))
                classes = ['day']
                if d == today or d == self.cal_sel:
                    classes.append('today')
                elif d.month != self.cal_view.month:
                    classes.append('other')
                b.set_css_classes(classes)
                b.set_opacity(1)
            else:
                b.set_label('')
                b.set_css_classes(['day'])
                b.set_opacity(0)

    # ---- media ------------------------------------------------------------

    def build_media(self):
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(8 * self.scale), css_classes=['tile', 'media'])
        head = Gtk.Box(spacing=round(8 * self.scale))
        head.append(label('Media', 'tile-head', hexpand=True))
        self.media_name = label('', 'dim')
        head.append(self.media_name)
        tile.append(head)

        body = Gtk.Box(spacing=round(12 * self.scale))
        self.media_icon = LedIcon('music_note', round(40 * self.scale), design.LED_SOFT, glow=False)
        body.append(self.media_icon)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(1 * self.scale), hexpand=True,
                       valign=Gtk.Align.CENTER)
        self.media_title = label('Waiting for music', 'media-title', ellipsize=True)
        self.media_artist = label('', 'media-artist', ellipsize=True)
        text.append(self.media_title)
        text.append(self.media_artist)
        body.append(text)
        tile.append(body)

        self.media_bar = Gtk.ProgressBar(hexpand=True, margin_top=round(2 * self.scale))
        tile.append(self.media_bar)
        times = Gtk.Box(spacing=round(6 * self.scale))
        self.media_elapsed = label('0:00', 'small')
        self.media_length = label('0:00', 'small', xalign=1, hexpand=True)
        times.append(self.media_elapsed)
        times.append(self.media_length)
        tile.append(times)

        controls = Gtk.Box(spacing=round(10 * self.scale), homogeneous=True, halign=Gtk.Align.CENTER,
                           margin_top=round(2 * self.scale))
        prev = Gtk.Button(label='⏮', css_classes=['media-btn'], tooltip_text='Previous')
        self.play_btn = Gtk.Button(label='▶', css_classes=['media-btn', 'play'], tooltip_text='Play')
        nxt = Gtk.Button(label='⏭', css_classes=['media-btn'], tooltip_text='Next')
        prev.connect('clicked', lambda *_: self.media_control('previous'))
        self.play_btn.connect('clicked', lambda *_: self.media_control('play-pause'))
        nxt.connect('clicked', lambda *_: self.media_control('next'))
        for w in (prev, self.play_btn, nxt):
            controls.append(w)
        self.media_controls = (prev, self.play_btn, nxt)
        for w in self.media_controls:
            w.set_sensitive(False)
        tile.append(controls)
        return tile

    def media_loop(self):
        while self.alive:
            try:
                options, player, fields = dd.track(self.media_player)
                if options and player:
                    self.media_player = player
                    self.media_options = options
                data = {'options': options, 'player': player, 'fields': fields}
            except Exception:
                data = {'options': [], 'player': None, 'fields': None}
            if not self.alive:
                break
            GLib.idle_add(self.update_media, data)
            time.sleep(1)

    def update_media(self, data):
        if not self.alive:
            return False
        options, player, fields = data.get('options') or [], data.get('player'), data.get('fields')
        if not options or not player or not fields:
            sig = ('none',)
            if sig != self.media_sig:
                self.media_sig = sig
                self.media_name.set_text('')
                self.media_title.set_text('No player detected')
                self.media_artist.set_text('Start music in Spotify or a browser')
                self.media_bar.set_fraction(0)
                self.media_elapsed.set_text('0:00')
                self.media_length.set_text('0:00')
                self.play_btn.set_label('▶')
                self.play_btn.set_tooltip_text('Play')
                for w in self.media_controls:
                    w.set_sensitive(False)
            return False
        status, pos_raw, length_raw, artist, title = fields
        position = int(pos_raw) / 1e6 if pos_raw.isdigit() else 0
        length = dd.duration(length_raw)
        name = player[0]
        many = len(options) > 1
        prefix = f'{options.index(player) + 1}/{len(options)} · ' if many else ''
        sig = (name, title, artist, status, length, round(position, 1), prefix)
        if sig != self.media_sig:
            self.media_sig = sig
            self.media_name.set_text(prefix + name)
            self.media_title.set_text(' '.join(title.split()) or 'No track information')
            self.media_artist.set_text(' '.join(artist.split()) if artist.strip() else status)
            self.play_btn.set_label('⏸' if status == 'Playing' else '▶')
            self.play_btn.set_tooltip_text('Pause' if status == 'Playing' else 'Play')
            for w in self.media_controls:
                w.set_sensitive(True)
            self.media_length.set_text(stamp(length))
        self.media_bar.set_fraction(max(0, min(1, position / length)) if length else 0)
        self.media_elapsed.set_text(stamp(position))
        return False

    def media_control(self, action):
        player = self.media_player
        if not player:
            return

        def work():
            try:
                dd.playback(player, action)
            except Exception:
                pass
            time.sleep(.25)

        threading.Thread(target=work, daemon=True).start()

    # ---- notifications ----------------------------------------------------

    def build_notifications(self):
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(8 * self.scale), css_classes=['tile'])
        head = Gtk.Box(spacing=round(8 * self.scale))
        head.append(label('Notifications', 'tile-head', hexpand=True))
        self.notif_count = label('', 'dim')
        head.append(self.notif_count)
        clear_b = Gtk.Button(label='Clear all', css_classes=['pill'])
        clear_b.connect('clicked', lambda *_: self.clear_notifications())
        head.append(clear_b)
        tile.append(head)
        self.notif_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(7 * self.scale))
        self.notif_scroll = Gtk.ScrolledWindow(child=self.notif_list, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                               vscrollbar_policy=Gtk.PolicyType.AUTOMATIC, vexpand=True,
                                               propagate_natural_height=False, min_content_height=round(120 * self.scale))
        self.notif_scroll.set_overflow(Gtk.Overflow.HIDDEN)
        tile.append(self.notif_scroll)
        return tile

    def refresh_notifications(self, force=False):
        got = dl.read_json(dl.notification_history_path(), [])
        items = [x for x in got if isinstance(x, dict) and (x.get('title') or x.get('body'))] if isinstance(got, list) else []
        sig = tuple((x.get('id'), x.get('app'), x.get('title'), x.get('body'), x.get('at')) for x in items[:30])
        if not force and sig == self.notif_sig:
            return
        self.notif_sig = sig
        clear_box(self.notif_list)
        self.notif_count.set_text(f'{len(items)}' if items else '')
        if not items:
            empty = label('No notifications', 'small', xalign=.5, wrap=True, hexpand=True)
            empty.set_margin_top(round(18 * self.scale))
            empty.set_margin_bottom(round(18 * self.scale))
            self.notif_list.append(empty)
            return
        for item in items[:30]:
            row = Gtk.Box(spacing=round(8 * self.scale), css_classes=['notice'])
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(2 * self.scale), hexpand=True)
            top = Gtk.Box(spacing=round(6 * self.scale))
            top.append(label(str(item.get('app') or 'Notification'), 'notice-app', hexpand=True, ellipsize=True))
            top.append(label(str(item.get('at') or ''), 'notice-time'))
            text.append(top)
            if item.get('title'):
                text.append(label(str(item['title']), 'notice-title', wrap=True, lines=2))
            if item.get('body'):
                text.append(label(str(item['body']), 'notice-body', wrap=True, lines=4))
            row.append(text)
            number = item.get('id')
            if isinstance(number, int):
                close = Gtk.Button(label='×', css_classes=['notice-close'], tooltip_text='Dismiss', valign=Gtk.Align.START)
                close.connect('clicked', lambda _b, n=number: self.close_notification(n))
                row.append(close)
            self.notif_list.append(row)

    def close_notification(self, number):
        def work():
            try:
                bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                bus.call_sync('org.freedesktop.Notifications', '/org/freedesktop/Notifications',
                              'org.freedesktop.Notifications', 'CloseNotification',
                              GLib.Variant('(u)', (int(number),)), None, Gio.DBusCallFlags.NONE, 400, None)
            except Exception:
                try:
                    items = dl.read_json(dl.notification_history_path(), [])
                    dl.write_json(dl.notification_history_path(),
                                  [x for x in items if isinstance(x, dict) and x.get('id') != number])
                except Exception:
                    pass
        threading.Thread(target=work, daemon=True).start()
        GLib.timeout_add(350, lambda: self.refresh_notifications(force=True) and False)

    def clear_notifications(self):
        items = [x for x in (dl.read_json(dl.notification_history_path(), []) or []) if isinstance(x, dict)]
        ids = [x.get('id') for x in items if isinstance(x.get('id'), int)]
        if ids and dl.pid_alive(dl.read_pid('notices')):
            for number in ids:
                self.close_notification(number)
        else:
            try:
                dl.write_json(dl.notification_history_path(), [])
            except Exception:
                pass
            self.refresh_notifications(force=True)

    # ---- periodic refresh and run ----------------------------------------

    def periodic(self):
        if not self.alive:
            return False
        self._tick += 1
        self.refresh_clock()
        self.refresh_notifications()
        today = date.today()
        if self.cal_view == self.cal_sel and self.cal_sel != today:
            self.cal_view = self.cal_sel = today
            self.render_calendar()
        if self._tick % 60 == 0:
            known = dl.read_json(WEATHER, {}) or {}
            if known.get('place') and time.time() - known.get('time', 0) > 1500:
                self.fetch_weather(known['place'])
        return True

    def run(self):
        try:
            from gi.repository import GLibUnix
            watch = GLibUnix.signal_add
        except (ImportError, AttributeError):
            watch = GLib.unix_signal_add
        watch(GLib.PRIORITY_HIGH, signal.SIGTERM, self.quit)
        GLib.timeout_add(1000, self.periodic)
        self.win.connect('map', lambda *_: GLib.idle_add(self.finish_open))
        self.backdrop.present()
        self.win.present()
        self.loop.run()
        self.alive = False
        self.win.set_visible(False)
        self.backdrop.set_visible(False)
        self.win.get_display().flush()

    def finish_open(self):
        self.win.grab_focus()
        return False


def main():
    if os.environ.get('XDG_CURRENT_DESKTOP') != 'asciiwm':
        sys.exit('awm-dashboard: start this inside AsciiWm (awmw toggle dashboard)')
    with dl.widget_pid_path('dashboard').with_suffix('.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        dl.write_pid('dashboard', os.getpid())
        atexit.register(lambda: dl.read_pid('dashboard') == os.getpid() and dl.clear_pid('dashboard'))
        try:
            Dashboard().run()
        finally:
            if dl.read_pid('dashboard') == os.getpid():
                dl.clear_pid('dashboard')
    return 0


if __name__ == '__main__':
    sys.exit(main())
