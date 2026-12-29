#!/usr/bin/python3
"""The app menu (Alt+D), drawn from characters that follow the pointer.

Type to search, Enter to open. What you open often comes first. Once you type, it also finds
open windows, cards, scenes and every shortcut, and works out sums. Every app starts through
ROOT/launch, like from fuzzel, which still takes over where the characters are switched off
or cannot be drawn. A second Alt+D closes the menu.

menu.py --list shows any other list: see awmlib.choose().
"""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess as sp
import sys
import time
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import awmlib as dl
from extra_models import calculate
import lang
import design

WIDTH, WIDTH_SPLIT, ROWS, ROW = 600, 840, 10, 36
MONTH = 30 * 86400

CATEGORIES = (
    ('used',        'Most used',    ('starred-symbolic', 'view-history-symbolic', 'document-open-recent-symbolic')),
    ('all',         'All apps',     ('view-app-grid-symbolic', 'applications-other')),
    ('Network',     'Internet',     ('applications-internet', 'network-wireless')),
    ('Development', 'Development',  ('applications-development', 'utilities-terminal')),
    ('Utility',     'Utilities',    ('applications-utilities', 'accessories-calculator')),
    ('System',      'System',       ('applications-system', 'utilities-system-monitor')),
    ('Office',      'Office',       ('applications-office', 'x-office-document')),
    ('Graphics',    'Graphics',     ('applications-graphics', 'image-x-generic')),
    ('AudioVideo',  'Multimedia',   ('applications-multimedia', 'audio-x-generic')),
    ('Game',        'Games',        ('applications-games', 'input-gaming')),
    ('Settings',    'Settings',     ('preferences-system', 'applications-system')),
    ('Other',       'Other',        ('applications-other', 'application-x-executable')),
)

_CAT_ALIASES = {
    'Audio': 'AudioVideo', 'Video': 'AudioVideo', 'AudioVideo': 'AudioVideo',
    'Network': 'Network', 'WebBrowser': 'Network', 'Email': 'Network', 'InstantMessaging': 'Network',
    'Development': 'Development', 'IDE': 'Development', 'Programming': 'Development',
    'Game': 'Game',
    'Graphics': 'Graphics', '2DGraphics': 'Graphics', '3DGraphics': 'Graphics', 'Photography': 'Graphics',
    'Office': 'Office', 'Education': 'Office', 'Science': 'Office',
    'Settings': 'Settings', 'DesktopSettings': 'Settings', 'HardwareSettings': 'Settings',
    'System': 'System', 'TerminalEmulator': 'System', 'FileManager': 'System', 'Monitor': 'System',
    'Utility': 'Utility', 'Archiving': 'Utility', 'Calculator': 'Utility', 'TextEditor': 'Utility',
}


def classify(categories_str: str) -> str:
    """Map a Freedesktop Categories= string to one primary launcher category."""
    tokens = [t.strip() for t in (categories_str or '').split(';') if t.strip()]
    for preferred in ('Game', 'AudioVideo', 'Audio', 'Video', 'Graphics', 'Development',
                      'Network', 'Office', 'Settings', 'System', 'Utility'):
        if preferred in tokens:
            return _CAT_ALIASES[preferred]
    for tok in tokens:
        if tok in _CAT_ALIASES:
            return _CAT_ALIASES[tok]
    return 'Other'


def plain(text):
    """Lower case without accents, so "cafe" finds "Café"."""
    return ''.join(c for c in unicodedata.normalize('NFKD', text or '') if not unicodedata.combining(c)).casefold()


def rate(word, name, more):
    """How well one typed word fits an app. 0: not at all."""
    if name == word:
        return 100
    if name.startswith(word):
        return 90 - min(9, (len(name) - len(word)) / 4)
    if re.search(r'(?:^|[^a-z0-9])' + re.escape(word), name):
        return 75
    if word in name:
        return 55
    if re.search(r'(?:^|[^a-z0-9])' + re.escape(word), more):
        return 40
    if word in more:
        return 25
    letters = iter(name)
    return 10 if len(word) > 1 and all(c in letters for c in word) else 0


def habit(used, now):
    """How often something was opened. A month halves it."""
    try:
        count, last = used
        return count * .5 ** (max(0, now - last) / MONTH)
    except (TypeError, ValueError):
        return 0


def frequent(apps, used, now):
    """Apps opened before, most used first; until any app is used, all apps."""
    hits = [a for a in apps if habit(used.get(a['id']), now) > 0]
    return sorted(hits, key=lambda a: -habit(used.get(a['id']), now)) if hits else list(apps)


def search(apps, text, used, now):
    """Apps that fit every typed word: the best fit first, then the most used, then by name.
    Settings pages of other desktops go last. What is no app (it has 'less') waits until
    something is typed, has to fit well, and gives way to an app that fits as well."""
    words, found = plain(text).split(), []
    for app in apps:
        less = app.get('less', 0)
        rates = [rate(word, app['plain'], app['more']) for word in words]
        if less and (not words or min(rates) < 40) or not all(rates):
            continue
        found.append((less * len(words) - sum(rates), -habit(used.get(app['id']), now), app.get('foreign', False),
                      app.get('order', 0), app['plain'], app['id'], app))
    real = [hit for hit in found if all(rate(word, hit[-1]['plain'], hit[-1]['more']) > 10 for word in words)]
    return [hit[-1] for hit in sorted(real or found, key=lambda hit: hit[:-1])]


def command(line, name='', icon='', file=''):
    """The arguments of an Exec line. Nothing is opened with it, so the file codes go."""
    try:
        words = shlex.split(line or '')
    except ValueError:
        words = line.split()
    args = []
    for word in words:
        if word == '%i':
            args += ['--icon', icon] if icon else []
        elif not re.fullmatch('%[a-zA-Z]', word) or word in ('%c', '%k'):
            args.append(re.sub('%(.)', lambda m: {'%': '%', 'c': name, 'k': file}.get(m[1], ''), word))
    return args


def installed(infos):
    """Every app with a place in menus, as fuzzel lists them."""
    apps = []
    for info in infos:
        if info.get_nodisplay() or not info.get_commandline():
            continue
        name = info.get_display_name()
        about = info.get_generic_name() or info.get_description() or ''
        more = ' '.join([about, info.get_description() or '', info.get_id() or '', info.get_executable() or '',
                         info.get_categories() or '', *info.get_keywords()])
        apps.append({'id': info.get_id() or name, 'name': name, 'about': ' '.join(about.split()),
                     'plain': plain(name), 'more': plain(more), 'info': info,
                     'cat': classify(info.get_categories() or ''),
                     'foreign': not info.should_show()})
    return apps


def entry(kind, key, name, about='', mark='', more='', **kw):
    said = lang.t(name) if kind in ('card', 'key') else name
    return {'id': f'{kind}:{key}', 'name': name, 'about': about, 'mark': mark, 'plain': plain(said),
            'more': plain(f'{about} {more}' + (f' {name}' if said != name else '')), **kw}


def total(text):
    """The answer, when a sum was typed."""
    if not re.search(r'\d\s*%?\s*[-+*/×÷−%]|\(', text) or not re.search(r'\d', text):
        return []
    try:
        answer = calculate(text.strip().rstrip('='))
    except ValueError:
        return []
    return [entry('sum', '', answer, 'Enter copies it', '=', copy=answer)]


def everything(st):
    """What Alt+D finds besides apps: windows, cards, scenes and the shortcuts, each with its key."""
    import keysheet
    import widget_tools
    session = dl.is_session()
    found, tools, commands = [], str(dl.root()/'awmw'), str(dl.root()/'awm')
    for w in st.get('windows', []):
        app = w.get('app_id') or ''
        if not w.get('is_widget') and not app.startswith('awm-'):
            title = ' '.join((w.get('title') or app or 'Window').split())
            found.append(entry('window', w['id'], title, 'go to window', '[]', app, less=2, window=w['id']))
    for name, title in widget_tools.WIDGET_TITLES.items():
        title, _, about = title.partition(' · ')
        is_open = widget_tools.is_open(name, st)
        found.append(entry('card', name, title, 'card is open' if is_open else 'open card',
                           '[x]' if is_open else '[ ]', f'{name} {about} widget', less=4,
                           action=f'exec {tools} open {name}'))
    for name in dl.BACKDROPS:
        found.append(entry('scene', name, name.capitalize(), 'show scene', '~', 'background', less=6,
                           action=f'exec {commands} bg set {name}'))
    seen = set()
    for key, _scope, action in keysheet.read_bindings().get('keys', []):
        group, text = keysheet.describe(action)
        if group == 'system' and (not session or key.lower().startswith('xf86')):
            continue
        if action in seen or action.endswith('/launch alt+d') or text.startswith('Run: '):
            continue
        seen.add(action)
        name, _, about = text.partition(' · ')
        found.append(entry('key', action, name, keysheet.key_text(key), '>', about, less=8, action=action))
    return found


def listed(rows):
    """The rows of awmlib.choose(), in the order they came."""
    return [entry('row', n, r['name'], r.get('about', ''), r.get('mark', ''), order=n, number=n)
            for n, r in enumerate(rows)]


def history():
    return dl.awm_state() / 'menu.json'


def remember(app):
    used = dl.read_json(history(), {})
    used = used if isinstance(used, dict) else {}
    now = time.time()
    used[app['id']] = [round(habit(used.get(app['id']), now) + 1, 3), int(now)]
    dl.write_json(history(), used)


def open_app(app, env):
    if 'copy' in app:
        sp.run(['wl-copy', '--', app['copy']], env=env, stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=4)
        return
    if 'window' in app:
        dl.focus_window(app['window'])
        return
    if 'action' in app:
        time.sleep(.12)
        dl.canvas_msg('action', *app['action'].split(' '))
        return
    info = app['info']
    icon = info.get_string('Icon') or ''
    args = command(info.get_commandline(), app['name'], icon, info.get_filename() or '')
    if not args:
        return
    if info.get_boolean('Terminal'):
        args = ['foot', '-e', *args]
    where = info.get_string('Path')
    sp.Popen([str(dl.root()/'launch'), *args], env=env, start_new_session=True, stdin=sp.DEVNULL,
             stdout=sp.DEVNULL, stderr=sp.DEVNULL, cwd=where if where and Path(where).is_dir() else Path.home())


def css(p, accent, scale=1.0, split=False):
    """Ferron x dotmatrix launcher: dark glass panel, Doto titles, red LED selection."""
    px = lambda n: design.px(n, scale)  # noqa: E731
    accent = accent or design.LED
    rows = f"""
.app-row .name {{ font-family: {design.FONT_UI}; font-size: {px(13)}px; font-weight: 500; color: {design.TEXT}; }}
.app-row .about {{ font-family: {design.FONT_UI}; font-size: {px(12)}px; color: {design.MUTED}; }}
.app-row.lit .name {{ color: {design.TEXT}; font-weight: 700; }}
"""
    if split:
        return f"""
window {{ background: transparent; }}
.panel {{ background-color: {design.rgba(design.SURFACE, .985)}; {design.SCANLINE}color: {design.TEXT};
          border: {px(design.CARD_BORDER)}px solid {design.BORDER}; border-radius: {px(design.RADIUS_PANEL)}px;
          box-shadow: {design.SHADOW_PANEL}; }}
.sidebar {{ background: {design.rgba(design.SURFACE_2, .72)}; border-right: 1px solid {design.BORDER_SOFT};
            padding: {px(14)}px {px(10)}px; }}
.content-head {{ padding: {px(12)}px {px(14)}px {px(10)}px {px(20)}px; border-bottom: 1px solid {design.BORDER_SOFT}; }}
.panel label {{ color: {design.TEXT}; font-family: {design.FONT_UI}; font-size: {px(13)}px; }}
.panel .brand {{ color: {design.dot_ink(accent)}; font-family: {design.FONT_BRAND}; font-size: {px(9)}px; font-weight: {design.BRAND_WEIGHT};
                letter-spacing: {px(1.6)}px; }}
.panel .title {{ color: {design.dot_ink(design.TEXT)}; font-family: {design.FONT_DOT}; font-size: {px(21)}px; font-weight: {design.TITLE_WEIGHT};
                letter-spacing: .3px; }}
.panel .dim, .panel .about {{ color: {design.MUTED}; font-size: {px(12)}px; }}
.panel .counter {{ color: {design.dot_ink(design.DIM)}; font-family: {design.FONT_DOT}; font-weight: {design.DISPLAY_WEIGHT}; font-size: {px(12)}px;
                  letter-spacing: .4px; }}
.panel .mark {{ color: {accent}; font-weight: 700; font-family: {design.FONT_MONO}; }}
.panel entry.search {{ background: {design.FIELD}; color: {design.TEXT}; border: {px(design.BUTTON_BORDER)}px solid {design.BORDER};
                      border-radius: {px(design.RADIUS_FIELD)}px; padding: {px(5)}px {px(10)}px;
                      font-family: {design.FONT_UI}; font-size: {px(13)}px; min-height: {px(30)}px;
                      caret-color: {accent}; }}
.panel entry.search:focus {{ border-color: {accent}; }}
.panel entry.search placeholder {{ color: {design.DIM}; }}
.panel entry.search selection {{ background: {design.rgba(accent, .35)}; }}
.panel button {{ background: transparent; border: {px(design.BUTTON_BORDER)}px solid transparent; box-shadow: none; outline: none;
                border-radius: {px(design.RADIUS_ITEM)}px; padding: {px(4)}px {px(9)}px;
                min-height: {px(32)}px; color: {design.TEXT}; transition: background 120ms ease, border-color 120ms ease; }}
.panel button:hover {{ background: {design.rgba(design.TEXT, .06)}; border-color: {design.rgba(design.TEXT, .08)}; }}
.panel button.quiet {{ min-height: {px(28)}px; min-width: {px(28)}px; padding: 0; border-radius: {px(design.RADIUS_PILL)}px;
                      color: {design.MUTED}; font-family: {design.FONT_UI}; font-size: {px(15)}px; }}
.panel button.quiet:hover {{ background: {design.rgba(design.TEXT, .08)}; color: {design.TEXT}; }}
.panel button.nav {{ padding: {px(5)}px {px(8)}px; }}
.panel button.nav image {{ color: {design.MUTED}; opacity: .85; }}
.panel button.nav.lit {{ background: {design.rgba(accent, .16)}; border-color: {design.rgba(accent, .42)}; }}
.panel button.nav.lit image {{ color: {accent}; opacity: 1; }}
.panel .cat-name {{ color: {design.TEXT}; font-family: {design.FONT_UI}; font-size: {px(13)}px; font-weight: 500; }}
.panel button.nav.lit .cat-name {{ color: {design.LED_SOFT}; font-weight: 700; }}
.panel .cat-count {{ color: {design.dot_ink(design.DIM)}; font-family: {design.FONT_DOT}; font-size: {px(11)}px; font-weight: {design.DISPLAY_WEIGHT}; }}
.panel button.app-row {{ min-height: {px(ROW)}px; padding: 0 {px(12)}px; }}
.panel button.app-row:hover {{ background: {design.rgba(design.TEXT, .06)}; border-color: transparent; }}
.panel button.app-row.lit {{ background: {design.rgba(accent, .13)}; border-color: {design.rgba(accent, .34)};
                             box-shadow: inset 2px 0 0 {accent}; }}
{rows}
.panel .app-list {{ padding: {px(8)}px {px(10)}px; }}
.panel .foot {{ padding: {px(6)}px {px(12)}px {px(8)}px {px(16)}px; border-top: 1px solid {design.BORDER_SOFT}; }}
.panel .foot .dim {{ color: {design.MUTED}; font-size: {px(11)}px; }}
.panel .grip {{ color: {design.DIM}; font-size: {px(13)}px; padding: 0 {px(4)}px; }}
.panel .grip:hover {{ color: {accent}; }}
scrollbar slider {{ background: {design.BORDER_HOVER}; border-radius: {px(design.RADIUS_PILL)}px; min-width: 4px; min-height: 4px; }}
"""
    return f"""
window {{ background: transparent; }}
.menu {{ background-color: {design.rgba(design.SURFACE, .985)}; {design.SCANLINE}color: {design.TEXT};
         border: {px(design.CARD_BORDER)}px solid {design.BORDER}; border-radius: {px(design.RADIUS_PANEL)}px;
         padding: {px(14)}px {px(16)}px {px(10)}px; box-shadow: {design.SHADOW_PANEL}; }}
.menu label {{ color: {design.TEXT}; font-family: {design.FONT_UI}; font-size: {px(13)}px; }}
.menu .brand {{ color: {design.dot_ink(accent)}; font-family: {design.FONT_BRAND}; font-size: {px(9)}px; font-weight: {design.BRAND_WEIGHT};
               letter-spacing: {px(1.6)}px; }}
.menu .title {{ color: {design.dot_ink(design.TEXT)}; font-family: {design.FONT_DOT}; font-size: {px(22)}px; font-weight: {design.TITLE_WEIGHT};
               letter-spacing: .3px; }}
.menu .dim, .menu .about {{ color: {design.MUTED}; font-size: {px(12)}px; }}
.menu .counter {{ color: {design.dot_ink(design.DIM)}; font-family: {design.FONT_DOT}; font-weight: {design.DISPLAY_WEIGHT}; font-size: {px(12)}px;
                 letter-spacing: .4px; }}
.menu .mark {{ color: {accent}; font-weight: 700; font-family: {design.FONT_MONO}; }}
.menu .line {{ background: {design.FIELD}; border: {px(design.BUTTON_BORDER)}px solid {design.BORDER}; border-radius: {px(design.RADIUS_FIELD)}px; }}
.menu .line:focus-within {{ border-color: {accent}; }}
.menu .prompt {{ color: {design.dot_ink(accent)}; font-family: {design.FONT_DOT}; font-size: {px(14)}px; font-weight: {design.DISPLAY_WEIGHT}; }}
.menu entry, .menu entry:focus-within {{ background: transparent; color: {design.TEXT}; border: 0; box-shadow: none;
    outline: none; min-height: {px(32)}px; padding: 0; caret-color: {accent}; font-family: {design.FONT_UI};
    font-size: {px(14)}px; }}
.menu entry placeholder {{ color: {design.DIM}; }}
.menu entry selection {{ background: {design.rgba(accent, .35)}; }}
.menu button {{ background: transparent; border: {px(design.BUTTON_BORDER)}px solid transparent; box-shadow: none; outline: none;
    border-radius: {px(design.RADIUS_ITEM)}px; min-height: {px(ROW)}px; padding: 0 {px(10)}px;
    transition: background 120ms ease, border-color 120ms ease; }}
.menu button:hover {{ background: {design.rgba(design.TEXT, .06)}; border-color: transparent; }}
.menu button.app-row {{ padding: 0 {px(10)}px; }}
.menu button.app-row.lit {{ background: {design.rgba(accent, .13)}; border-color: {design.rgba(accent, .34)};
                            box-shadow: inset 2px 0 0 {accent}; }}
.menu .hint {{ color: {design.DIM}; font-size: {px(11)}px; }}
{rows}
"""


def label(text='', cls='', **kw):
    return Gtk.Label(label=text, xalign=kw.pop('xalign', 0), css_classes=cls.split(), **kw)


class Menu:
    def __init__(self, sock, spec=None):
        self.loop, self.chosen = GLib.MainLoop(), None
        self.spec, self.others = spec, []
        self.name = (spec or {}).get('title', 'APPS')
        self.asks = bool(spec) and not spec.get('rows')
        self.used = dl.read_json(history(), {})
        self.used = self.used if isinstance(self.used, dict) else {}
        self.apps, self.found, self.at, self.top, self.mouse = [], [], 0, 0, None
        st = self.state = dl.state() or {}
        wide, high = dl.viewport(st)
        self.accent = dl.theme_accent() or design.LED
        scale = dl.ui_scale()
        self.scale = scale
        self.view_size = (wide, high)
        self.split = (not spec) and dl.menu_style() == 'split'
        self.cat = 'used'
        self.cat_buttons = {}
        self.cat_order = []
        self.cat_titles = {k: t for k, t, _ in CATEGORIES}
        self.win_w, self.win_h = dl.menu_size()
        self.win_w = min(self.win_w, max(520, int(wide - 32)))
        self.win_h = min(self.win_h, max(340, int(high - 48)))
        self.row_h = design.px(ROW, scale) + 2
        if self.split:
            self.count = max(4, int((self.win_h - round(110 * scale)) // (self.row_h + 2)))
        else:
            self.count = max(3, min(ROWS, int((high - 170) // (self.row_h + 2))))
        if spec:
            self.count = min(self.count, len(spec.get('rows') or []))

        win = self.win = Gtk.Window(title=self.name.capitalize(), decorated=False, resizable=False)
        Gtk.Settings.get_default().set_property('gtk-cursor-blink', False)
        LS.init_for_window(win)
        LS.set_namespace(win, 'launcher')
        LS.set_layer(win, LS.Layer.OVERLAY)
        LS.set_exclusive_zone(win, -1)
        # On demand, not exclusive: a click on any window or the canvas takes the keyboard away,
        # which closes this menu through focus_changed, as the settings panel does.
        LS.set_keyboard_mode(win, LS.KeyboardMode.ON_DEMAND)
        style = Gtk.CssProvider()
        design.apply_palette(dl.shell_palette(), self.accent)
        style.load_from_string(css(dl.shell_palette(), self.accent, scale, split=self.split))
        Gtk.StyleContext.add_provider_for_display(win.get_display(), style, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

        if self.split:
            self.box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0, css_classes=['panel'])
            self.box.set_overflow(Gtk.Overflow.HIDDEN)
            self.box.set_size_request(self.win_w, self.win_h)
            sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=['sidebar'])
            sidebar.set_size_request(round(205 * max(1.0, scale)), -1)
            sidebar.append(label('AWM   /   LAUNCH', 'brand', margin_bottom=2, margin_start=2))
            self.title = label('Apps', 'title', margin_bottom=6, margin_start=2)
            sidebar.append(self.title)
            self.entry = Gtk.Entry(placeholder_text='Search…', css_classes=['search'], margin_bottom=6)
            self.entry.connect('changed', self.typed)
            sidebar.append(self.entry)
            self.line = self.entry
            cat_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
            self.cat_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            cat_scroll.set_child(self.cat_box)
            sidebar.append(cat_scroll)
            self.box.append(sidebar)

            right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, hexpand=True)
            rhead = Gtk.Box(spacing=8, css_classes=['content-head'])
            self.cat_heading = label('Most used', 'title', hexpand=True)
            rhead.append(self.cat_heading)
            self.counter = label('', 'dim counter', xalign=1)
            rhead.append(self.counter)
            close_b = Gtk.Button(child=label('✕', xalign=.5), css_classes=['quiet'],
                                 focusable=False, focus_on_click=False, tooltip_text='Close · Esc')
            close_b.connect('clicked', lambda *_: self.quit())
            rhead.append(close_b)
            right.append(rhead)

            self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, css_classes=['app-list'],
                                    hexpand=True, vexpand=True)
            right.append(self.list_box)

            foot = Gtk.Box(spacing=8, css_classes=['foot'])
            self.hint = label('← → categories   ↑ ↓ choose   Enter open   Esc close', 'dim', hexpand=True)
            foot.append(self.hint)
            grip = label('◢', 'grip', xalign=1, tooltip_text='Drag to resize')
            grip.set_cursor(Gdk.Cursor.new_from_name('se-resize'))
            drag = Gtk.GestureDrag()
            self._drag_start = (self.win_w, self.win_h)
            drag.connect('drag-begin', self._resize_begin)
            drag.connect('drag-update', self._resize_update)
            drag.connect('drag-end', self._resize_end)
            grip.add_controller(drag)
            foot.append(grip)
            right.append(foot)
            self.box.append(right)
            self.rows = [self.row(n) for n in range(self.count)]
            win.set_child(self.box)
            target_widget = self.box
        else:
            self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, css_classes=['menu'])
            self.box.set_size_request(min(round(WIDTH * max(1.0, scale)), int(wide - 24)), -1)
            head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_bottom=10)
            head.append(label('AWM   /   LIST', 'brand'))
            title_row = Gtk.Box(spacing=8)
            self.title = label(self.name.upper(), 'title', hexpand=True)
            title_row.append(self.title)
            self.counter = label('', 'dim counter', xalign=1)
            title_row.append(self.counter)
            head.append(title_row)
            self.box.append(head)
            self.line = Gtk.Box(spacing=9, margin_bottom=10, css_classes=['line'])
            self.line.append(label('>', 'prompt', margin_start=12))
            self.entry = Gtk.Entry(placeholder_text=spec['prompt'] if spec else 'Apps, windows, cards, scenes, shortcuts, sums', hexpand=True, has_frame=False, margin_end=10)
            self.entry.connect('changed', self.typed)
            self.line.append(self.entry)
            self.box.append(self.line)
            self.cat_box = None
            self.cat_heading = None
            self.list_box = self.box
            self.rows = [self.row(n) for n in range(self.count)]
            self.hint = label('Enter save   Esc close' if self.asks else '↑ ↓ choose   Enter open   Esc close', 'hint', margin_top=8, xalign=.5)
            self.box.append(self.hint)
            win.set_child(self.box)
            target_widget = self.box

        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', self.key)
        win.add_controller(keys)
        motion = Gtk.EventControllerMotion(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        motion.connect('enter', self.moved)
        motion.connect('motion', self.moved)
        target_widget.add_controller(motion)
        wheel = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL |
                                          Gtk.EventControllerScrollFlags.DISCRETE)
        wheel.connect('scroll', lambda _c, _x, y: self.scroll(round(y)) or True)
        target_widget.add_controller(wheel)
        win.connect('close-request', lambda *_: self.quit())
        win.connect('notify::is-active', self.focus_changed)
        self.focused = False

    def row(self, n):
        icon = Gtk.Stack(hhomogeneous=True)
        icon.set_size_request(26, -1)
        icon.add_named(Gtk.Image(pixel_size=24), 'picture')
        icon.add_named(label('', 'mark', xalign=.5), 'mark')
        name = label('', 'name', ellipsize=Pango.EllipsizeMode.END)
        about = label('', 'about', xalign=1, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        line = Gtk.Box(spacing=12)
        for part in (icon, name, about):
            line.append(part)
        b = Gtk.Button(child=line, css_classes=['app-row'], focusable=False, focus_on_click=False)
        b.connect('clicked', lambda *_: self.open(self.top + n))
        b.parts = icon, name, about
        self.list_box.append(b)
        return b

    def _resize_begin(self, *_):
        self._drag_start = (self.win_w, self.win_h)

    def _resize_update(self, _g, dx, dy):
        max_w = max(560, int(self.view_size[0] - 32))
        max_h = max(360, int(self.view_size[1] - 48))
        w = max(520, min(max_w, round(self._drag_start[0] + dx)))
        h = max(340, min(max_h, round(self._drag_start[1] + dy)))
        if (w, h) == (self.win_w, self.win_h):
            return
        self.win_w, self.win_h = w, h
        self.box.set_size_request(w, h)
        self.win.set_default_size(w, h)
        want = max(4, int((h - round(110 * self.scale)) // (self.row_h + 2)))
        if want != self.count:
            while len(self.rows) > want:
                self.list_box.remove(self.rows.pop())
            while len(self.rows) < want:
                self.rows.append(self.row(len(self.rows)))
            self.count = want
            self.top = max(0, min(self.top, max(0, len(self.found) - self.count)))
            self.show()

    def _resize_end(self, *_):
        dl.set_pref('menu_size', [self.win_w, self.win_h])

    def build_categories(self):
        if not self.split:
            return
        while child := self.cat_box.get_first_child():
            self.cat_box.remove(child)
        self.cat_buttons = {}
        self.cat_order = []
        counts = {}
        for app in self.apps:
            c = app.get('cat', 'Other')
            counts[c] = counts.get(c, 0) + 1
        px = max(18, round(20 * self.scale))
        for key, title, icons in CATEGORIES:
            if key == 'all':
                cnt = len(self.apps)
            elif key == 'used':
                cnt = len(frequent(self.apps, self.used, time.time()))
            else:
                cnt = counts.get(key, 0)
            if key != 'all' and cnt == 0:
                continue
            img = Gtk.Image.new_from_gicon(Gio.ThemedIcon.new_from_names(list(icons)))
            img.set_pixel_size(px)
            name_lbl = label(title, 'cat-name', hexpand=True, ellipsize=Pango.EllipsizeMode.END)
            cnt_lbl = label(str(cnt), 'cat-count', xalign=1)
            row = Gtk.Box(spacing=9)
            row.append(img)
            row.append(name_lbl)
            row.append(cnt_lbl)
            b = Gtk.Button(child=row, css_classes=['nav'], focusable=False, focus_on_click=False)
            b.connect('clicked', lambda *_, k=key: self.select_category(k))
            self.cat_box.append(b)
            self.cat_buttons[key] = b
            self.cat_order.append(key)
        self.mark_categories()

    def select_category(self, key):
        if key not in self.cat_buttons:
            return
        self.cat = key
        if self.cat_heading:
            self.cat_heading.set_text(self.cat_titles.get(key, key))
        self.mark_categories()
        self.typed()

    def step_category(self, delta):
        if not self.cat_order:
            return
        idx = self.cat_order.index(self.cat) if self.cat in self.cat_order else 0
        self.select_category(self.cat_order[(idx + delta) % len(self.cat_order)])

    def mark_categories(self):
        for key, b in self.cat_buttons.items():
            (b.add_css_class if key == self.cat else b.remove_css_class)('lit')

    def fill(self, apps):
        self.apps = apps
        self.build_categories()
        self.typed()

    def more(self, future):
        """The rest is found while the apps already show."""
        try:
            self.others = future.result()
        except Exception as error:
            print('App menu:', error, file=sys.stderr)
        if self.entry.get_text().strip() and not self.at:
            self.typed()

    def typed(self, *_):
        text = self.entry.get_text()
        now = time.time()
        if self.split and not text.strip() and self.cat != 'all':
            if self.cat == 'used':
                pool = frequent(self.apps, self.used, now)
            else:
                pool = [a for a in self.apps if a.get('cat') == self.cat]
        else:
            pool = self.apps + self.others
        self.found = search(pool, text, self.used, now)
        if not self.spec:
            self.found = total(text) + self.found
        self.at = self.top = 0
        self.show()

    def mark(self):
        for n, b in enumerate(self.rows):
            here = self.top + n == self.at and self.at < len(self.found)
            (b.add_css_class if here else b.remove_css_class)('lit')
        if self.apps or self.spec and not self.asks:
            self.counter.set_text(f'{self.at + 1} / {len(self.found)}' if self.found else 'nothing found')

    def show(self):
        for n, b in enumerate(self.rows):
            app = self.found[self.top + n] if self.top + n < len(self.found) else None
            b.set_opacity(1 if app else 0)
            b.set_sensitive(bool(app))
            icon, name, about = b.parts
            if app:
                gicon = app['info'].get_icon() if 'info' in app else None
                icon.set_visible('info' in app or bool(app['mark']))
                icon.set_visible_child_name('picture' if 'info' in app else 'mark')
                if gicon:
                    icon.get_child_by_name('picture').set_from_gicon(gicon)
                elif 'info' in app:
                    icon.get_child_by_name('picture').set_from_icon_name('application-x-executable')
                else:
                    icon.get_child_by_name('mark').set_text(app['mark'])
                mine = 'info' in app or 'window' in app or self.name == 'WINDOWS'
                name.set_text(lang.own(app['name']) if mine else app['name'])
                about.set_text(app['about'] if plain(app['about']) != app['plain'] else '')
        self.mark()

    def choose(self, at):
        if not self.found:
            return
        self.at = max(0, min(len(self.found) - 1, at))
        top, self.top = self.top, max(self.at - self.count + 1, min(self.top, self.at))
        (self.mark if top == self.top else self.show)()

    def scroll(self, step):
        top = max(0, min(len(self.found) - self.count, self.top + step))
        if top != self.top:
            self.at += top - self.top
            self.top = top
            self.show()

    def moved(self, _c, x, y):
        """The row under the mouse, but only once it moves: it may just happen to lie there."""
        before, self.mouse = self.mouse, (x, y)
        if before is None or before == (x, y):
            return
        for n, b in enumerate(self.rows):
            ref = self.box
            ok, box = b.compute_bounds(ref)
            if (ok and box.get_x() <= x < box.get_x() + box.get_width()
                    and box.get_y() <= y < box.get_y() + box.get_height()
                    and self.top + n < len(self.found)):
                if self.top + n != self.at:
                    self.choose(self.top + n)
                return

    def key(self, _c, val, _code, state):
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if val == Gdk.KEY_Escape or ctrl and val in (Gdk.KEY_g, Gdk.KEY_c, Gdk.KEY_bracketleft):
            self.quit()
        elif val in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) or ctrl and val == Gdk.KEY_y:
            self.open(self.at)
        elif val in (Gdk.KEY_Down, Gdk.KEY_Tab) or ctrl and val == Gdk.KEY_n:
            self.choose(self.at + 1)
        elif val in (Gdk.KEY_Up, Gdk.KEY_ISO_Left_Tab) or ctrl and val == Gdk.KEY_p:
            self.choose(self.at - 1)
        elif val == Gdk.KEY_Page_Down:
            self.choose(self.at + self.count)
        elif val == Gdk.KEY_Page_Up:
            self.choose(self.at - self.count)
        elif self.split and val == Gdk.KEY_Left and (ctrl or not self.entry.get_text()):
            self.step_category(-1)
        elif self.split and val == Gdk.KEY_Right and (ctrl or not self.entry.get_text()):
            self.step_category(1)
        else:
            return False
        return True

    def open(self, at):
        if self.asks:
            self.chosen = self.entry.get_text().strip() or None
            self.quit()
        elif at < len(self.found):
            self.chosen = self.found[at]
            self.quit()

    def focus_changed(self, *_):
        if self.win.is_active():
            self.focused = True
        elif self.focused:
            self.quit()

    def quit(self):
        self.loop.quit()
        return True

    def run(self, infos=None, pool=None):
        try:
            from gi.repository import GLibUnix
            watch = GLibUnix.signal_add
        except (ImportError, AttributeError):
            watch = GLib.unix_signal_add
        watch(GLib.PRIORITY_HIGH, signal.SIGTERM, self.quit)
        if self.spec:
            self.fill(listed(self.spec.get('rows') or []))
        else:
            self.fill(installed(infos.result()))
            pool.submit(everything, self.state).add_done_callback(lambda f: GLib.idle_add(lambda: self.more(f)))
        self.win.present()
        self.entry.grab_focus()
        self.loop.run()
        self.win.destroy()
        self.win.get_display().sync()
        return self.chosen


def fuzzel(env):
    os.execvpe('fuzzel', ['fuzzel', '--config=' + str(dl.root()/'fuzzel.ini')], env)


def take_turn(lock, title):
    """Only one menu at a time. The same key again closes it, another one takes its place."""
    mode = dl.widget_pid_path('menu').with_suffix('.mode')
    for tries in range(60):
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if tries == 0:
                old = dl.read_pid('menu')
                same = mode.is_file() and mode.read_text() == title
                if dl.pid_alive(old):
                    os.kill(old, signal.SIGTERM)
                if same:
                    return False
            time.sleep(.03)
            continue
        mode.write_text(title)
        dl.write_pid('menu', os.getpid())
        return True
    return False


if __name__ == '__main__':
    LIB = 'libgtk4-layer-shell.so.0'
    preload = os.environ.get('LD_PRELOAD', '')
    asked = sys.argv[1:] == ['--list']
    if (asked or dl.menu_ascii()) and 'libgtk4-layer-shell' not in preload:
        os.execve(sys.executable, [sys.executable, *sys.argv],
                  dict(os.environ, LD_PRELOAD=LIB + (':' + preload if preload else '')))
    for name in ('AWM_NO_CASCADE', 'LD_PRELOAD'):
        os.environ.pop(name, None)
    rest = ':'.join(p for p in preload.split(':') if p and 'libgtk4-layer-shell' not in p)
    if rest:
        os.environ['LD_PRELOAD'] = rest
    spec = json.load(sys.stdin) if asked else None
    if not asked and not dl.menu_ascii():
        fuzzel(os.environ)
    CHILD_ENV = dict(os.environ)
    os.environ.setdefault('GTK_A11Y', 'none')
    os.environ.setdefault('GSK_RENDERER', 'cairo')

    picked, ready = None, False
    with dl.widget_pid_path('menu').with_suffix('.lock').open('a') as lock:
        if not take_turn(lock, spec['title'] if spec else 'APPS'):
            sys.exit(2)
        try:
            sock = dl.ipc_socket()
            pool = ThreadPoolExecutor(1)
            try:
                import gi
                gi.require_version('Gtk', '4.0')
                gi.require_version('Gtk4LayerShell', '1.0')
                from gi.repository import Gio
                infos = None if spec else pool.submit(Gio.AppInfo.get_all)
                from gi.repository import Gtk4LayerShell as LS, Gtk, Gdk, GLib, Pango
                GLib.set_prgname('awm-menu')
                ready = bool(sock and Gtk.init_check() and LS.is_supported())
            except (ImportError, ValueError):
                pass
            if ready:
                lang.follow()
                picked = Menu(sock, spec).run(infos, pool)
        finally:
            if dl.read_pid('menu') == os.getpid():
                dl.clear_pid('menu')
    if asked:
        if picked:
            print(picked if isinstance(picked, str) else picked['number'])
        sys.exit(0 if picked else 2 if ready else 3)
    if not ready:
        fuzzel(CHILD_ENV)
    if picked:
        if 'copy' not in picked and 'window' not in picked:
            remember(picked)
        open_app(picked, CHILD_ENV)
