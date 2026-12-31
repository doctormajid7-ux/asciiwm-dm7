#!/usr/bin/python3
"""The Ferron-style dock at the bottom centre: pinned apps, running windows and tools.

Pinned applications come first, then running apps with a small state mark under the icon:
a wider mark for the focused window. Clicking a running app minimizes its focused window,
brings a reduced one back or brings another window forward; a middle click opens a new
window; a right click pins or unpins. Pinned apps, their order, the size and auto-hide are
changed in Settings or from the dock. Surfaces and characters are the bar's own
(bar_skin.py), and the accent follows the running background.
"""
import fcntl
import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

LIB = 'libgtk4-layer-shell.so.0'
if 'libgtk4-layer-shell' not in os.environ.get('LD_PRELOAD', ''):
    _env = dict(os.environ)
    _env['LD_PRELOAD'] = LIB + (':' + _env['LD_PRELOAD'] if _env.get('LD_PRELOAD') else '')
    os.execve(sys.executable, [sys.executable] + sys.argv, _env)

if 'LD_PRELOAD' in os.environ:
    rest = ':'.join(p for p in os.environ['LD_PRELOAD'].split(':') if p != LIB)
    if rest:
        os.environ['LD_PRELOAD'] = rest
    else:
        del os.environ['LD_PRELOAD']
lock_path = Path(os.environ['XDG_RUNTIME_DIR']) / ('awm-dock-' + Path(os.environ['WAYLAND_DISPLAY']).name + '.pid')
lock = lock_path.open('a+')
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit(0)
lock.truncate(0)
lock.write(str(os.getpid()))
lock.flush()

import gi

gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import Gtk4LayerShell as LS  # noqa: E402

gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LAUNCH, AWM, AWMW = (str(ROOT / n) for n in ('launch', 'awm', 'awmw'))
SOCK = Path(os.environ['XDG_RUNTIME_DIR']) / 'asciiwm' / f"ipc-{Path(os.environ['WAYLAND_DISPLAY']).name}.sock"
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
GLib.set_prgname('asciiwm.dock')
CHILD_ENV = dict(os.environ)
os.environ.setdefault('GSK_RENDERER', 'cairo')
sys.path[:0] = [str(ROOT), str(ROOT / 'widgets')]
import awmlib as dl  # noqa: E402
import bar_skin as skin  # noqa: E402
import design  # noqa: E402
import dock_model as dm  # noqa: E402
import lang  # noqa: E402

MARGIN = 8
HIDE_DELAY = 650
APPS = (('alt+return', 'terminal', 'TERMINAL', 'Terminal', 'alt+return'),
        ('alt+e', 'folder', 'FILES', 'Files', 'alt+e'),
        ('alt+b', 'public', 'BROWSER', 'Browser', 'alt+b'),
        ('alt+v', 'code', 'CODE', 'Code editor', 'alt+v'),
        ('alt+m', 'description', 'EDITOR', 'Text editor', 'alt+m'))
SHORTCUT_LOOK = {key: (glyph, word) for key, glyph, word, _name, _token in APPS}
TOOLS = (('screenshot_region', 'SNIP', 'Screenshot · drag an area, right-click for the whole view', 'snip'),
         ('widgets', 'WIDGETS', 'All widgets · open or hide one', 'widgets'),
         ('apps', 'LAUNCH', 'Apps · open the app menu', 'alt+d'))


def build_catalog():
    """Installed desktop apps with the names their windows use, and their icons."""
    catalog, infos = [], {}
    try:
        apps = Gio.AppInfo.get_all()
    except Exception:
        apps = []
    for info in sorted(apps, key=lambda a: (a.get_display_name() or '').casefold()):
        ident = info.get_id() or ''
        if not ident or ident in infos:
            continue
        try:
            if not info.should_show() or not info.get_commandline():
                continue
        except Exception:
            continue
        keys = set(dm.app_keys(ident))
        try:
            keys |= dm.app_keys(info.get_executable() or '')
        except Exception:
            pass
        command = info.get_commandline() or ''
        try:
            keys |= dm.app_keys(Path(shlex.split(command)[0]).name)
        except (ValueError, IndexError):
            pass
        try:
            wm_class = info.get_string('StartupWMClass') if hasattr(info, 'get_string') else ''
            if not wm_class:
                desktop = Gio.DesktopAppInfo.new(ident)
                wm_class = desktop.get_string('StartupWMClass') if desktop else ''
            keys |= dm.app_keys(wm_class or '')
        except Exception:
            pass
        catalog.append({'id': ident, 'name': info.get_display_name() or ident.removesuffix('.desktop'),
                        'keys': tuple(sorted(keys))})
        infos[ident] = info
    return catalog, infos


class Dock:
    def __init__(self):
        self.accent, self.colors, self.menus = dl.theme_accent() or design.LED, dl.shell_palette(), {}
        self.dot_bright = dl.dot_brightness()
        self.theme_style = dl.theme_style()
        self.dock_scale = dl.dock_scale()
        self.auto_hide = False
        self.hidden = False
        self.inside = False
        self.inside_edge = False
        self.menu_open = False
        self.pop = None
        self.hide_id = 0
        self.entries = []
        self.entry_sig = None
        self.last_state = {}
        self.windows_by_id = {}
        self.state_lock = threading.Lock()
        self.pending = None
        self.hide_mode = None
        self.obstructed = False
        self.buttons = []
        self.mag_sel = None
        self.mag_x = None
        self.hover_key = None
        self.preview = None
        self.preview_key = None
        self.preview_over = False
        self.preview_gen = 0
        self.preview_timer = 0
        self.preview_hide = 0
        self.badge_counts = None
        self.notif_monitor = None
        self.drag_state = None
        self.dragging = False
        self.drag_drop = None
        self.suppress_click = 0.0
        self.catalog, self.infos = build_catalog()
        design.apply_palette(self.colors, self.accent, self.theme_style)
        win = self.win = Gtk.Window(title='AsciiWm Dock', decorated=False, resizable=False)
        win.connect('close-request', lambda *_: sys.exit(0))
        LS.init_for_window(win)
        LS.set_namespace(win, 'asciiwm-dock')
        LS.set_layer(win, LS.Layer.TOP)
        LS.set_exclusive_zone(win, -1)
        LS.set_anchor(win, LS.Edge.BOTTOM, True)
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
        self.symbols = 'Material Symbols Rounded' in {f.get_name() for f in win.get_pango_context().list_families()}
        self.style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(win.get_display(), self.style, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

        row = Gtk.Box(spacing=8)
        self.apps_island = Gtk.Box(spacing=2, css_classes=['island', 'dock-apps'], valign=Gtk.Align.CENTER)
        self.islands = (self.apps_island, self.island(TOOLS), self.island((('close', '[x]', 'Hide the dock', 'close'),)))
        for island in self.islands:
            row.append(island)
        mag = Gtk.EventControllerMotion()
        mag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        mag.connect('motion', lambda _c, x, _y: self.magnify(x))
        mag.connect('leave', lambda *_: self.magnify(None))
        self.apps_island.add_controller(mag)
        lib = skin.load(ROOT / 'bar-strip.so')
        self.skin = skin.Skin(lib, SOCK, lambda area: skin.island_items(self.islands, area)) if lib else None
        if self.skin:
            self.skin.origin = self.corner
            stack = Gtk.Overlay(child=self.skin)
            stack.add_overlay(row)
            stack.set_measure_overlay(row, True)
            press = Gtk.GestureClick(button=0, propagation_phase=Gtk.PropagationPhase.CAPTURE)
            press.connect('pressed', lambda _g, _n, x, y: self.ascii and self.skin.ping(x, y))
            stack.add_controller(press)
            self.content = stack
        else:
            self.content = row
        win.set_child(self.content)
        motion = Gtk.EventControllerMotion()
        motion.connect('enter', lambda *_: self.pointer_enter())
        motion.connect('leave', lambda *_: self.pointer_leave())
        self.content.add_controller(motion)
        self.reveal = self.make_reveal()
        self.prefs_changed()
        self.prefs = Gio.File.new_for_path(str(dl.prefs_path())).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.prefs.connect('changed', self.prefs_changed)
        self.setup_drag()
        self.setup_badges()
        state = skin.ask(SOCK, 'State')
        self.look(state, self.colors)
        self.update_windows(state, force=True)
        threading.Thread(target=self.follow, daemon=True).start()
        win.present()
        if self.auto_hide:
            GLib.timeout_add(160, self.start_hidden)

    def make_reveal(self):
        """A thin strip at the bottom edge that brings the dock back when auto-hide is on."""
        win = Gtk.Window(title='AsciiWm Dock Reveal', decorated=False, resizable=False)
        LS.init_for_window(win)
        LS.set_namespace(win, 'asciiwm-dock-reveal')
        LS.set_layer(win, LS.Layer.TOP)
        LS.set_exclusive_zone(win, -1)
        for edge in (LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
            LS.set_anchor(win, edge, True)
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
        strip = Gtk.Box(css_classes=['dock-reveal'])
        strip.set_size_request(-1, 4)
        strip.set_hexpand(True)
        strip.set_vexpand(True)
        win.set_child(strip)
        reveal_css = Gtk.CssProvider()
        reveal_css.load_from_string('.dock-reveal { background: rgba(0,0,0,0.01); }')
        Gtk.StyleContext.add_provider_for_display(win.get_display(), reveal_css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER)
        motion = Gtk.EventControllerMotion()
        motion.connect('enter', lambda *_: self.edge_enter())
        motion.connect('leave', lambda *_: self.edge_leave())
        strip.add_controller(motion)
        win.connect('map', lambda *_: self.fit_reveal() or False)
        return win

    def fit_reveal(self):
        """Give the reveal strip the full width of its screen (gtk4-layer-shell keeps 1 px otherwise)."""
        win = self.reveal
        display = win.get_display()
        if display is None:
            return False
        try:
            surface = win.get_surface()
            monitor = display.get_monitor_at_surface(surface) if surface else None
        except Exception:
            monitor = None
        if monitor is None:
            monitors = display.get_monitors()
            monitor = monitors.get_item(0) if monitors and monitors.get_n_items() else None
        try:
            geo = monitor.get_geometry() if monitor is not None else None
            width = int(geo.width) if geo else int(dl.viewport()[0])
        except Exception:
            width = 1920
        win.set_default_size(max(1, width), 4)
        return False

    def present_reveal(self):
        self.fit_reveal()
        self.reveal.present()

    def island(self, parts):
        box = Gtk.Box(css_classes=['island'], valign=Gtk.Align.CENTER)
        for glyph, word, tip, token in parts:
            text = Gtk.Label(label=glyph if self.symbols else word, css_classes=['glyph' if self.symbols else 'word'])
            b = Gtk.Button(child=text, css_classes=['tool'], valign=Gtk.Align.CENTER, tooltip_text=tip)
            b.connect('clicked', lambda _b, t=token: self.press(t))
            if token == 'snip':
                whole = Gtk.GestureClick(button=3, propagation_phase=Gtk.PropagationPhase.CAPTURE)
                whole.connect('released', lambda *_: self.start(AWM, 'shot', '--copy'))
                b.add_controller(whole)
            box.append(b)
        return box

    @staticmethod
    def start(*command):
        """In a group of its own, without what this process needed for itself."""
        try:
            proc = subprocess.Popen(command, start_new_session=True, env=dict(CHILD_ENV, ASCIIWM_SOCKET=str(SOCK)),
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return None
        threading.Thread(target=proc.wait, daemon=True).start()
        return proc

    def press(self, token):
        if token == 'close':
            sys.exit(0)
        elif token == 'snip':
            self.start(str(ROOT / 'asciiwm'), 'msg', 'action', 'exec', AWM, 'snip')
        elif token in ('widgets', 'alt+d'):
            old = self.menus.get(token)
            if old and old.poll() is None:
                return
            self.menus[token] = self.start(*((AWMW, 'pick') if token == 'widgets' else (LAUNCH, token)))
        else:
            self.start(LAUNCH, token)

    def corner(self):
        """Where the dock starts on the screen."""
        surface = self.win.get_surface()
        monitor = surface and self.win.get_display().get_monitor_at_surface(surface)
        at = monitor and monitor.get_geometry()
        wide, high = (at.width, at.height) if at else (1920, 1080)
        width = self.skin.get_width() if self.skin else self.win.get_width()
        height = self.skin.get_height() if self.skin else self.win.get_height()
        return (wide - width) / 2, high - height - self.margin

    def prefs_changed(self, *_):
        old_mode = getattr(self, 'hide_mode', None)
        old_scale = getattr(self, 'dock_scale', None)
        self.hide_mode = dl.dock_hide_mode()
        self.auto_hide = self.hide_mode != 'off'
        self.margin = max(MARGIN, dl.bar_room()[3] if dl.bar_side() == 'bottom' else 0)
        if not getattr(self, 'hidden', False):
            LS.set_margin(self.win, LS.Edge.BOTTOM, self.margin)
        self.ascii = bool(self.skin) and dl.bar_ascii()
        self.dock_scale = dl.dock_scale()
        if self.skin:
            self.skin.switch(self.ascii)
        self.restyle()
        if old_mode is not None and old_mode != self.hide_mode:
            self.set_hide_mode(self.hide_mode)
        if hasattr(self, 'last_state'):
            self.update_windows(self.last_state, force=old_scale is not None and old_scale != self.dock_scale)

    def restyle(self):
        c = self.colors
        design.apply_palette(c, self.accent, self.theme_style)
        self.dot_bright = dl.dot_brightness()
        scale = getattr(self, 'dock_scale', 1.0)
        self.style.load_from_string(skin.css(c, self.accent, scale) + (skin.ascii_css(c, self.accent, scale) if self.ascii else ''))
        if self.skin:
            self.skin.colours(self.accent, c['text'], c['dim'], c['line'], c['bg'], c['raised'])
            self.skin.touch()

    def follow(self):
        """Take the windows and camera the canvas pushes; only the newest one waiting is used."""
        def got(state):
            with self.state_lock:
                idle, self.pending = self.pending is None, state
            if idle:
                GLib.idle_add(self.take_state)
        skin.Feed.for_socket(SOCK).on_state(got)

    def take_state(self):
        with self.state_lock:
            st, self.pending = self.pending, None
        if st:
            self.look(st)
            self.update_windows(st)
        return False

    def look(self, st, colors=None):
        colors = colors or dl.shell_palette()
        accent = dl.theme_accent() or design.LED
        style = dl.theme_style()
        if (accent, colors, dl.dot_brightness(), style) != (self.accent, self.colors, self.dot_bright, self.theme_style):
            self.accent, self.colors, self.theme_style = accent, colors, style
            self.restyle()
        return False

    # ---- Ferron dock entries -------------------------------------------------

    def update_windows(self, st, force=False):
        if not isinstance(st, dict):
            st = {}
        self.last_state = st
        saved = dl.minimized_map()
        windows, by_id = [], {}
        for win in dl.all_windows(st):
            if not dl.is_app(win):
                continue
            item = dict(win)
            item['minimized'] = str(win.get('id')) in saved
            try:
                item['in_view'] = bool(dl.in_view(win['position'], win['size'], st)) if win.get('position') and win.get('size') else False
            except Exception:
                item['in_view'] = False
            windows.append(item)
            by_id[str(win.get('id'))] = item
        self.windows_by_id = by_id
        layout = dl.dock_layout()
        entries = dm.build_entries(layout, windows, self.catalog, dl.prefs().get('terminal'))
        sig = dm.signature(entries)
        if force or sig != self.entry_sig:
            self.entries, self.entry_sig = entries, sig
            self.rebuild_apps()
            if self.hidden:
                self.apply_margin()
        else:
            self.refresh_badges()
        self.refresh_smart(st)
        return False

    def rebuild_apps(self):
        island = self.apps_island
        child = island.get_first_child()
        while child:
            island.remove(child)
            child = island.get_first_child()
        self.buttons = []
        layout = dl.dock_layout()
        slots = {}
        for pos, item in enumerate(layout):
            kind = item.get('type')
            if kind == 'sep':
                slots[f'sep:{pos}'] = pos
            elif kind == 'folder':
                slots['folder:' + str(item.get('id') or pos)] = pos
            elif kind == 'app':
                slots[item.get('key')] = pos
        for entry in self.entries:
            button = self.entry_button(entry)
            button.layout_index = slots.get(entry.key)
            self.buttons.append(button)
            island.append(button)
        self.refresh_badges(force=True)
        if self.skin:
            self.skin.touch()
        self.win.queue_resize()
        if getattr(self, 'mag_x', None) is not None:
            self.mag_sel = None
            self.magnify(self.mag_x)

    def entry_button(self, entry):
        base = max(14, round(24 * self.dock_scale))
        if entry.kind == 'separator':
            b = Gtk.Button(valign=Gtk.Align.CENTER, tooltip_text='Separator · right-click to remove',
                           css_classes=['app', 'dock-sep'])
            b.set_child(Gtk.Box(css_classes=['dock-sep-line'], halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER))
            b.connect('clicked', lambda *_: None)
            right = Gtk.GestureClick(button=3)
            right.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            right.connect('pressed', lambda g, *_: (g.set_state(Gtk.EventSequenceState.CLAIMED),
                                                    self.remove_separator(entry)))
            b.add_controller(right)
            b.entry, b.badge, b.icon_image = entry, None, None
            return b
        is_folder = entry.kind == 'folder'
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        info = self.infos.get(entry.desktop_id) if entry.desktop_id and not is_folder else None
        icon = info.get_icon() if info is not None else None
        made = False
        image = None
        if is_folder:
            if self.symbols:
                box.append(Gtk.Label(label='folder', css_classes=['dock-glyph']))
            else:
                box.append(Gtk.Label(label=(entry.name or 'DIR')[:4].upper(), css_classes=['dock-word']))
            made = True
        elif icon is not None:
            try:
                image = Gtk.Image.new_from_gicon(icon)
                image.set_pixel_size(base)
                image.set_css_classes(['dock-icon'])
                box.append(image)
                made = True
            except Exception:
                made = False
        if not made:
            if entry.shortcut in SHORTCUT_LOOK:
                glyph, word = SHORTCUT_LOOK[entry.shortcut]
            else:
                glyph, word = 'apps', (entry.name or 'APP')[:4].upper()
            if self.symbols:
                box.append(Gtk.Label(label=glyph, css_classes=['dock-glyph']))
            else:
                box.append(Gtk.Label(label=word, css_classes=['dock-word']))
        dash = Gtk.Box(css_classes=['dash'], halign=Gtk.Align.CENTER)
        dash.set_size_request(self.dash_width(entry), max(2, round(3 * self.dock_scale)))
        box.append(dash)
        holder = Gtk.Overlay(child=box)
        if len(entry.windows) > 1:
            sheets = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, halign=Gtk.Align.CENTER,
                             valign=Gtk.Align.START, css_classes=['dock-sheets'])
            sheets.append(Gtk.Box(css_classes=['dock-sheet', 'short']))
            sheets.append(Gtk.Box(css_classes=['dock-sheet']))
            holder.add_overlay(sheets)
            holder.set_measure_overlay(sheets, False)
        badge = Gtk.Label(label='', css_classes=['dock-badge'], halign=Gtk.Align.END, valign=Gtk.Align.START,
                          visible=False, can_target=False)
        holder.add_overlay(badge)
        holder.set_measure_overlay(badge, False)
        classes = ['app', 'dock-folder'] if is_folder else ['app']
        b = Gtk.Button(child=holder, css_classes=classes, valign=Gtk.Align.CENTER, tooltip_text=self.tip_for(entry))
        b.icon_image = image
        b.icon_base = base
        b.entry = entry
        b.badge = badge
        if not entry.windows:
            b.add_css_class('idle')
        if entry.windows:
            b.add_css_class('running')
        if any(w.get('is_focused') for w in entry.windows):
            b.add_css_class('focused')
        elif entry.windows and all(w.get('minimized') for w in entry.windows):
            b.add_css_class('asleep')
        if is_folder:
            b.connect('clicked', lambda _b, e=entry: self.toggle_folder(b, e))
        else:
            b.connect('clicked', lambda _b, e=entry: self.activate(e))

        def middle(gesture, _n, _x, _y):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            if not is_folder:
                self.new_instance(entry)

        def right(gesture, _n, _x, _y):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            if is_folder:
                self.show_folder_menu(b, entry)
            else:
                self.show_pin_menu(b, entry)

        for button, handler in (((3, right),) if is_folder else ((2, middle), (3, right))):
            gesture = Gtk.GestureClick(button=button)
            gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            gesture.connect('pressed', handler)
            b.add_controller(gesture)
        drag = Gtk.DropControllerMotion()
        drag.connect('enter', lambda _c, _x, _y, e=entry: self.drag_hover(e))
        drag.connect('leave', lambda _c: self.schedule_hide())
        b.add_controller(drag)
        motion = Gtk.EventControllerMotion()
        motion.connect('enter', lambda _c, _x, _y, e=entry: self.button_enter(e))
        motion.connect('leave', lambda _c, e=entry: self.button_leave(e))
        b.add_controller(motion)
        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect('scroll', lambda _c, _dx, dy, e=entry: self.button_scroll(e, dy))
        b.add_controller(scroll)
        return b

    def dash_width(self, entry):
        n = len(entry.windows)
        if not n:
            return max(3, round(3 * self.dock_scale))
        if any(w.get('is_focused') for w in entry.windows):
            return max(8, round(12 * self.dock_scale))
        return max(4, round((4 + min(n - 1, 2) * 3) * self.dock_scale))

    def tip_for(self, entry):
        if entry.kind == 'folder':
            names = ', '.join(c.name for c in entry.children)
            text = entry.name + (f' · {names}' if names else '')
            if entry.windows:
                text += f' · {len(entry.windows)} windows'
            return text
        if not entry.windows:
            return entry.name
        text = entry.name
        if len(entry.windows) > 1:
            text += f' · {len(entry.windows)} windows'
        titles = []
        for win in entry.windows[:4]:
            title = ' '.join(str(win.get('title') or entry.name).split())[:72]
            titles.append(('▸ ' if win.get('is_focused') else '  ') + title)
        return text + ('\n' + '\n'.join(titles) if titles else '')

    def activate(self, entry):
        if self.click_blocked():
            return
        action, wid = dm.click_action(entry)
        if action == 'launch':
            self.launch_entry(entry)
        elif action in ('minimize', 'restore'):
            self.start(AWM, 'minimize', '--id', str(wid))
        elif action == 'focus':
            win = self.windows_by_id.get(str(wid), {})
            target = str(wid)

            def go():
                if not win.get('in_view'):
                    self.start(AWM, 'fit', '--id', target)
                dl.focus_window(target)

            threading.Thread(target=go, daemon=True).start()

    def drag_hover(self, entry):
        """A file dragged over a running app icon brings that app's window forward."""
        action = dm.hover_switch(entry)
        if not action:
            return
        kind, wid = action
        if kind == 'restore':
            self.show_dock()
            self.start(AWM, 'minimize', '--id', str(wid))
            return
        win = self.windows_by_id.get(str(wid), {})
        target = str(wid)
        self.show_dock()

        def go():
            if kind == 'fit' or not win.get('in_view'):
                self.start(AWM, 'fit', '--id', target)
            dl.focus_window(target)

        threading.Thread(target=go, daemon=True).start()

    def launch_entry(self, entry):
        if entry.shortcut:
            self.start(LAUNCH, entry.shortcut)
        elif entry.desktop_id:
            info = self.infos.get(entry.desktop_id) or Gio.DesktopAppInfo.new(entry.desktop_id)
            if info is not None:
                threading.Thread(target=self.launch_info, args=(info,), daemon=True).start()

    def new_instance(self, entry):
        if entry.shortcut or entry.desktop_id:
            self.launch_entry(entry)

    @staticmethod
    def launch_info(info):
        try:
            info.launch([], None)
        except Exception:
            pass

    def click_blocked(self):
        return time.monotonic() < self.suppress_click or self.dragging

    def make_menu(self, button, name):
        self.close_menu()
        pop = Gtk.Popover(has_arrow=False)
        pop.add_css_class('dock-popover')
        pop.set_parent(button)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, css_classes=['dock-menu'])
        box.append(Gtk.Label(label=name, xalign=0, css_classes=['dock-menu-name']))
        pop.set_child(box)
        pop.connect('closed', self.menu_closed)
        self.pop, self.menu_open = pop, True
        self.cancel_hide()
        return pop, box

    def menu_entry(self, box, text, action):
        item = Gtk.Button(label=text, css_classes=['dock-menu-item'])
        item.connect('clicked', lambda _b: action())
        box.append(item)

    def show_pin_menu(self, button, entry):
        key = entry.pin_key or ('app:' + entry.desktop_id if entry.desktop_id else None)
        if not key or not dl.dock_pin_valid(key):
            return
        pop, box = self.make_menu(button, entry.name)
        text = 'Unpin from dock' if entry.pin_key else 'Pin to dock'
        self.menu_entry(box, text, lambda k=key: self.pin_from_menu(k))
        layout = dl.dock_layout()
        pos = next((i for i, it in enumerate(layout) if it.get('type') == 'app' and it.get('key') == key), None)
        if pos is not None:
            self.menu_entry(box, 'Add separator', lambda p=pos: self.separator_from_menu(p))
        pop.popup()

    def pin_from_menu(self, key):
        self.close_menu()
        dl.toggle_dock_pin(key)
        self.update_windows(self.last_state, force=True)

    def separator_from_menu(self, pos):
        self.close_menu()
        layout = dl.dock_layout()
        new = dm.layout_separator(layout, pos)
        if new == layout and pos > 0:
            new = dm.layout_separator(layout, pos - 1)
        if new != layout:
            dl.set_dock_layout(new)
            self.update_windows(self.last_state, force=True)

    def remove_separator(self, entry):
        self.close_menu()
        try:
            pos = int(entry.key.split(':', 1)[1])
        except (ValueError, IndexError):
            return
        layout = dl.dock_layout()
        if 0 <= pos < len(layout) and layout[pos].get('type') == 'sep':
            layout.pop(pos)
            dl.set_dock_layout(layout)
            self.update_windows(self.last_state, force=True)

    def folder_layout_index(self, entry, layout):
        for pos, item in enumerate(layout):
            if item.get('type') == 'folder' and 'folder:' + str(item.get('id') or pos) == entry.key:
                return pos
        return None

    def show_folder_menu(self, button, entry):
        pop, box = self.make_menu(button, entry.name)
        self.menu_entry(box, 'Ungroup folder', lambda e=entry: self.ungroup_folder(e))
        self.menu_entry(box, 'Remove from dock', lambda e=entry: self.remove_folder(e))
        pop.popup()

    def ungroup_folder(self, entry):
        self.close_menu()
        layout = dl.dock_layout()
        pos = self.folder_layout_index(entry, layout)
        if pos is None:
            return
        apps = [{'type': 'app', 'key': k} for k in layout[pos].get('apps', ())]
        layout = layout[:pos] + apps + layout[pos + 1:]
        dl.set_dock_layout(layout)
        self.update_windows(self.last_state, force=True)

    def remove_folder(self, entry):
        self.close_menu()
        layout = dl.dock_layout()
        pos = self.folder_layout_index(entry, layout)
        if pos is None:
            return
        layout.pop(pos)
        dl.set_dock_layout(layout)
        self.update_windows(self.last_state, force=True)

    def toggle_folder(self, button, entry):
        if self.click_blocked():
            return
        if self.pop is not None and getattr(self, 'folder_pop', None) is entry.key:
            self.close_menu()
            return
        self.close_menu()
        pop, box = self.make_menu(button, entry.name)
        for child in entry.children:
            row = Gtk.Box(spacing=8)
            info = self.infos.get(child.desktop_id) if child.desktop_id else None
            icon = info.get_icon() if info is not None else None
            shown = False
            if icon is not None:
                try:
                    img = Gtk.Image.new_from_gicon(icon)
                    img.set_pixel_size(max(12, round(16 * self.dock_scale)))
                    row.append(img)
                    shown = True
                except Exception:
                    shown = False
            if not shown:
                if self.symbols:
                    row.append(Gtk.Label(label='apps' if not child.shortcut else SHORTCUT_LOOK.get(child.shortcut, ('apps', ''))[0],
                                         css_classes=['dock-folder-glyph']))
                else:
                    row.append(Gtk.Label(label=(child.name or 'APP')[:4].upper(), css_classes=['dock-folder-word']))
            row.append(Gtk.Label(label=child.name, xalign=0, hexpand=True, css_classes=['dock-folder-name']))
            if child.windows:
                row.append(Gtk.Label(label=str(len(child.windows)), css_classes=['dock-folder-count']))
            item = Gtk.Button(css_classes=['dock-menu-item', 'dock-folder-row'], tooltip_text=child.name)
            item.set_child(row)
            item.connect('clicked', lambda _b, c=child: self.folder_activate(c))
            box.append(item)
        self.menu_entry(box, 'Ungroup folder', lambda e=entry: self.ungroup_folder(e))
        self.folder_pop = entry.key
        pop.popup()

    def folder_activate(self, child):
        self.close_menu()
        action, wid = dm.click_action(child)
        if action == 'launch':
            self.launch_entry(child)
            return
        win = self.windows_by_id.get(str(wid)) or next(
            (w for w in child.windows if str(w.get('id')) == str(wid)), None)
        if win is not None:
            self.show_dock()
            self.focus_entry_window(win)

    # ---- Drag to reorder, pin, unpin or group --------------------------------

    def setup_drag(self):
        try:
            drag = Gtk.GestureDrag()
            drag.set_button(1)
            drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            drag.connect('drag-begin', self.drag_begin)
            drag.connect('drag-update', self.drag_update)
            drag.connect('drag-end', self.drag_end)
            self.apps_island.add_controller(drag)
        except Exception:
            pass

    def pin_key_for(self, entry):
        if entry.kind != 'app':
            return None
        if entry.pin_key:
            return entry.pin_key
        key = 'app:' + entry.desktop_id if entry.desktop_id else ''
        return key if key and dl.dock_pin_valid(key) else None

    def button_at(self, x, y):
        for button in self.buttons:
            ok, rect = button.compute_bounds(self.apps_island)
            if not ok:
                continue
            if (rect.origin.x <= x <= rect.origin.x + rect.size.width
                    and rect.origin.y <= y <= rect.origin.y + rect.size.height):
                return button
        return None

    def drag_begin(self, gesture, start_x, start_y):
        if self.dragging:
            return
        button = self.button_at(start_x, start_y)
        if button is None or getattr(button, 'entry', None) is None:
            return
        entry = button.entry
        if entry.kind == 'separator' and getattr(button, 'layout_index', None) is None:
            return
        if getattr(button, 'layout_index', None) is None and self.pin_key_for(entry) is None:
            return
        self.close_menu()
        self.close_preview()
        self.cancel_hide()
        self.magnify(None)
        self.dragging = True
        self.drag_state = {'entry': entry, 'button': button, 'layout_index': getattr(button, 'layout_index', None),
                           'x': start_x, 'y': start_y}
        self.drag_drop = None
        button.add_css_class('dragging')
        self.apps_island.add_css_class('dragging')

    def drag_highlight(self, drop):
        for button in self.buttons:
            for cls in ('drop-before', 'drop-after', 'drop-into'):
                button.remove_css_class(cls)
        if self.drag_drop and self.drag_drop.get('mode') == 'out':
            self.apps_island.add_css_class('drop-out')
        else:
            self.apps_island.remove_css_class('drop-out')
        if drop and drop.get('btn') is not None and drop.get('mode') in ('before', 'after', 'into'):
            drop['btn'].add_css_class('drop-' + drop['mode'])

    def drag_update(self, _gesture, offset_x, offset_y):
        if not self.dragging or not self.drag_state:
            return
        st = self.drag_state
        self.drag_drop = self.compute_drop(st['entry'], st['layout_index'], st['x'] + offset_x, st['y'] + offset_y)
        self.drag_highlight(self.drag_drop)

    def compute_drop(self, entry, src_index, x, y):
        island = self.apps_island
        width = island.get_width()
        if y < -26 or x < -24 or x > width + 24:
            return {'mode': 'out', 'pos': None, 'at': None, 'btn': None}
        layout = dl.dock_layout()
        top_n = min(len(layout), len(self.buttons))
        if top_n <= 0:
            if src_index is None and not layout:
                return {'mode': 'before', 'pos': 0, 'at': 0, 'btn': None}
            return None
        bounds = []
        for i in range(top_n):
            ok, rect = self.buttons[i].compute_bounds(island)
            if ok:
                bounds.append((i, rect.origin.x, rect.origin.x + rect.size.width))
        if not bounds:
            return None
        i, left, right = min(bounds, key=lambda b: abs((b[1] + b[2]) / 2 - x))
        item = layout[i]
        kind = item.get('type')
        bw = max(1.0, right - left)
        rel = (x - left) / bw
        cx = left + bw / 2
        src_kind = entry.kind
        src_is_app = src_kind == 'app'
        target_kind = kind if kind in ('app', 'sep', 'folder') else 'app'
        is_self = src_index == i
        if not is_self:
            if target_kind == 'folder' and src_is_app:
                return {'mode': 'into', 'pos': i, 'at': None, 'btn': self.buttons[i]}
            if target_kind == 'app' and src_is_app and abs(x - cx) <= bw * 0.28 and src_index is not None:
                return {'mode': 'into', 'pos': i, 'at': None, 'btn': self.buttons[i]}
            if target_kind == 'app' and src_index is None and abs(x - cx) <= bw * 0.28:
                return {'mode': 'into', 'pos': i, 'at': None, 'btn': self.buttons[i]}
        elif target_kind != 'app' or src_index is None:
            return None
        if is_self and src_index is not None:
            return None
        if target_kind == 'sep':
            mode = 'before' if rel < 0.5 else 'after'
            return {'mode': mode, 'pos': i, 'at': i if mode == 'before' else i + 1, 'btn': self.buttons[i]}
        mode = 'before' if rel < 0.5 else 'after'
        return {'mode': mode, 'pos': i, 'at': i if mode == 'before' else i + 1, 'btn': self.buttons[i]}

    def drag_end(self, _gesture, offset_x, offset_y):
        if not self.dragging or not self.drag_state:
            return
        st = self.drag_state
        drop = self.compute_drop(st['entry'], st['layout_index'], st['x'] + offset_x, st['y'] + offset_y)
        self.drag_highlight(None)
        button = st['button']
        button.remove_css_class('dragging')
        self.apps_island.remove_css_class('dragging')
        self.apps_island.remove_css_class('drop-out')
        self.dragging = False
        self.drag_state = None
        self.drag_drop = None
        self.suppress_click = time.monotonic() + 0.18
        self.apply_drop(st, drop)
        if not self.inside and not self.inside_edge:
            self.schedule_hide()

    def apply_drop(self, st, drop):
        if not drop:
            return False
        entry = st['entry']
        src = st['layout_index']
        old = dl.dock_layout()
        layout = [dict(i) for i in old]
        if drop['mode'] == 'out':
            if src is None or not (0 <= src < len(layout)):
                return False
            layout.pop(src)
        else:
            pos = drop['pos']
            at = drop['at']
            if src is None:
                key = self.pin_key_for(entry)
                if not key or pos is None:
                    return False
                if drop['mode'] == 'into':
                    item = layout[pos] if 0 <= pos < len(layout) else None
                    if item and item.get('type') == 'folder':
                        layout = dm.layout_pin(layout, key, into=pos)
                    elif item and item.get('type') == 'app' and item.get('key') != key:
                        layout[pos] = {'type': 'folder', 'name': 'Folder', 'apps': [item['key'], key]}
                    else:
                        return False
                else:
                    layout = dm.layout_pin(layout, key, at=at)
            elif drop['mode'] == 'into':
                if entry.kind != 'app' or pos is None or pos == src:
                    return False
                layout = dm.layout_folder(layout, src, pos, 'Folder')
            else:
                layout = dm.layout_move(layout, src, at)
        layout = dl._dock_layout_clean(layout)
        if layout == old:
            return False
        dl.set_dock_layout(layout)
        self.update_windows(self.last_state, force=True)
        return True

    # ---- Notification badges -------------------------------------------------

    def setup_badges(self):
        try:
            path = dl.notification_counts_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                dl.write_json(path, {})
            self.notif_monitor = Gio.File.new_for_path(str(path)).monitor_file(
                Gio.FileMonitorFlags.WATCH_MOVES, None)
            self.notif_monitor.connect('changed', self.notifs_changed)
        except Exception:
            self.notif_monitor = None

    def notifs_changed(self, *_):
        GLib.idle_add(self.refresh_badges, True)
        return False

    def refresh_badges(self, force=False):
        try:
            counts = dl.notification_counts()
        except Exception:
            counts = {}
        if not force and counts == self.badge_counts:
            return False
        self.badge_counts = counts
        for button in self.buttons:
            label = getattr(button, 'badge', None)
            entry = getattr(button, 'entry', None)
            if label is None or entry is None:
                continue
            n = dm.badge_for(entry, counts)
            if n > 0:
                text = str(n) if n < 100 else '99+'
                if label.get_label() != text:
                    label.set_label(text)
                label.set_visible(True)
            else:
                label.set_visible(False)
        return False

    def close_menu(self):
        self.folder_pop = None
        if self.pop is not None:
            pop, self.pop = self.pop, None
            try:
                pop.popdown()
            except Exception:
                pass

    def menu_closed(self, pop):
        try:
            pop.unparent()
        except Exception:
            pass
        if self.pop is pop:
            self.pop = None
        self.menu_open = False
        if not self.inside and not self.inside_edge:
            self.schedule_hide()

    # ---- Hover growth, previews and wheel ------------------------------------

    def magnify(self, x):
        """Grow the key under the pointer and, a little, its two neighbours."""
        self.mag_x = x
        if getattr(self, 'dragging', False):
            return
        sel = None
        if x is not None:
            best = None
            for i, button in enumerate(self.buttons):
                ok, rect = button.compute_bounds(self.apps_island)
                if not ok:
                    continue
                cx = rect.origin.x + rect.size.width / 2
                dist = abs(cx - x)
                if best is None or dist < best[0]:
                    best = (dist, i)
            if best is not None:
                target = best[1]
                near = tuple(i for i in (target - 1, target + 1) if 0 <= i < len(self.buttons))
                sel = (target, near)
        if getattr(self, 'mag_sel', None) == sel:
            return
        self.mag_sel = sel
        target, near = sel if sel else (None, ())
        for i, button in enumerate(self.buttons):
            big, small = i == target, i in near
            if big:
                button.add_css_class('mag')
            else:
                button.remove_css_class('mag')
            if small:
                button.add_css_class('near')
            else:
                button.remove_css_class('near')
            image = getattr(button, 'icon_image', None)
            if image is not None:
                size = round(button.icon_base * (1.38 if big else 1.14 if small else 1.0))
                if image.get_pixel_size() != size:
                    image.set_pixel_size(size)

    def button_enter(self, entry):
        self.cancel_hide()
        self.cancel_preview_hide()
        self.cancel_preview_timer()
        self.hover_key = entry.key
        if not entry.windows:
            if self.preview is not None and not self.preview_over:
                self.close_preview()
                if not self.inside:
                    self.schedule_hide()
            return
        self.preview_timer = GLib.timeout_add(220, self.show_preview_for)

    def button_leave(self, entry):
        if self.hover_key == entry.key:
            self.hover_key = None
            self.cancel_preview_timer()
        if self.preview is not None:
            self.schedule_preview_close()
        elif not self.inside:
            self.schedule_hide()

    def cancel_preview_timer(self):
        if self.preview_timer:
            GLib.source_remove(self.preview_timer)
            self.preview_timer = 0

    def cancel_preview_hide(self):
        if self.preview_hide:
            GLib.source_remove(self.preview_hide)
            self.preview_hide = 0

    def schedule_preview_close(self):
        if self.preview_hide:
            return
        self.preview_hide = GLib.timeout_add(220, self.preview_hide_timer)

    def preview_hide_timer(self):
        self.preview_hide = 0
        if self.hover_key is None and not self.preview_over:
            self.close_preview()
            if not self.inside:
                self.schedule_hide()
        return False

    def preview_motion(self, on):
        self.preview_over = on
        if on:
            self.cancel_preview_hide()
            self.cancel_hide()
        else:
            self.schedule_preview_close()

    def show_preview_for(self):
        self.preview_timer = 0
        key = self.hover_key
        if key is None:
            return False
        entry = next((e for e in self.entries if e.key == key), None)
        if entry and entry.windows:
            self.show_preview(entry)
        return False

    def close_preview(self):
        self.preview_gen += 1
        self.cancel_preview_hide()
        if self.preview is not None:
            win, self.preview = self.preview, None
            win.destroy()
        self.preview_key = None
        self.preview_over = False

    def show_preview(self, entry):
        """A small panel above the dock: one live thumbnail per window of the app."""
        wins = list(entry.windows)
        if not wins:
            return
        was_over = self.preview_over
        self.close_preview()
        count = len(wins)
        if count == 1:
            cols, width = 1, 300
        elif count <= 4:
            cols, width = min(count, 3), 210
        else:
            cols, width = min(count, 4), 160
        height = round(width * 0.62)
        grid = Gtk.Grid(column_spacing=6, row_spacing=6)
        self.preview_gen += 1
        gen = self.preview_gen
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
            tile = Gtk.Button(css_classes=['thumb-tile'], tooltip_text=title_text, child=card)
            tile.connect('clicked', lambda _b, w=win: self.pick_window(w))
            holder = Gtk.Overlay(child=tile)
            close = Gtk.Button(label='×', css_classes=['thumb-close'], valign=Gtk.Align.START,
                               halign=Gtk.Align.END, tooltip_text='Close this window')
            close.connect('clicked', lambda _b, w=win: self.close_win(w))
            holder.add_overlay(close)
            grid.attach(holder, i % cols, i // cols, 1, 1)
            jobs.append((win, picture))
        box = Gtk.Box(css_classes=['dock-preview'])
        box.append(grid)
        win = Gtk.Window(title='Dock window previews', decorated=False, resizable=False)
        LS.init_for_window(win)
        LS.set_namespace(win, 'asciiwm-dock-preview')
        LS.set_layer(win, LS.Layer.TOP)
        LS.set_exclusive_zone(win, -1)
        LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
        win.set_child(box)
        motion = Gtk.EventControllerMotion()
        motion.connect('enter', lambda *_: self.preview_motion(True))
        motion.connect('leave', lambda *_: self.preview_motion(False))
        win.add_controller(motion)
        pw = box.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
        sw, _sh = self.screen_size()
        dh = self.win.get_height() or (self.skin.get_height() if self.skin else round(60 * self.dock_scale))
        x = max(MARGIN, min(sw - pw - MARGIN, round((sw - pw) / 2)))
        LS.set_anchor(win, LS.Edge.BOTTOM, True)
        LS.set_anchor(win, LS.Edge.LEFT, True)
        LS.set_margin(win, LS.Edge.BOTTOM, int(self.margin + dh + 8))
        LS.set_margin(win, LS.Edge.LEFT, int(x))
        self.preview = win
        self.preview_key = entry.key
        self.preview_over = was_over
        win.present()
        if jobs:
            threading.Thread(target=self.load_thumbs, args=(gen, jobs, int(width * 1.5)), daemon=True).start()

    def load_thumbs(self, gen, jobs, longest):
        try:
            from jump import thumbnail
        except ImportError:
            return
        for win, picture in jobs:
            if gen != self.preview_gen:
                break
            data = thumbnail(win, SOCK, longest)
            if data:
                GLib.idle_add(self.show_thumb, gen, picture, data)

    def show_thumb(self, gen, picture, data):
        if gen != self.preview_gen or picture.get_root() is None:
            return False
        try:
            picture.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)))
        except GLib.Error:
            pass
        return False

    def pick_window(self, win):
        self.close_preview()
        self.hover_key = None
        self.focus_entry_window(win)

    def focus_entry_window(self, win):
        wid = win.get('id')
        if wid is None:
            return
        if win.get('minimized'):
            self.start(AWM, 'minimize', '--id', str(wid))
            return
        target = str(wid)

        def go():
            if not win.get('in_view'):
                self.start(AWM, 'fit', '--id', target)
            dl.focus_window(target)

        threading.Thread(target=go, daemon=True).start()

    def close_win(self, win):
        wid = win.get('id')
        if wid is not None:
            threading.Thread(target=dl.close_window, args=(wid,), daemon=True).start()

    def button_scroll(self, entry, dy):
        """The wheel over an app key flips through that app's windows."""
        if not entry.windows or not dy:
            return False
        wid = dm.cycle_target(entry.windows, -1 if dy < 0 else 1)
        if wid is None:
            return False
        win = self.windows_by_id.get(str(wid)) or next(
            (w for w in entry.windows if str(w.get('id')) == str(wid)), None)
        if win is None:
            return False
        self.focus_entry_window(win)
        if self.preview is not None and self.preview_key == entry.key:
            GLib.timeout_add(140, self.refresh_preview)
        return True

    def refresh_preview(self):
        entry = next((e for e in self.entries if e.key == self.preview_key), None)
        if entry and entry.windows:
            self.show_preview(entry)
        return False

    # ---- Hiding --------------------------------------------------------------

    def start_hidden(self):
        if self.hide_mode == 'auto' and not self.hidden:
            self.hide_dock()
        elif self.hide_mode == 'smart' and self.obstructed and not self.hidden:
            self.hide_dock()
        return False

    def hide_dock(self):
        if self.hidden:
            return
        self.hidden = True
        self.close_preview()
        self.apply_margin()
        if not self.reveal.get_visible():
            self.present_reveal()

    def reveal_dock(self):
        if not self.hidden:
            return
        self.hidden = False
        self.apply_margin()

    def set_hide_mode(self, mode):
        self.cancel_hide()
        self.hide_mode = mode
        self.auto_hide = mode != 'off'
        if mode == 'off':
            self.hidden = False
            self.apply_margin()
            self.reveal.set_visible(False)
        elif mode == 'auto':
            self.hide_dock()
        elif self.obstructed and not self.inside and not self.inside_edge:
            self.hide_dock()
        else:
            self.reveal_dock()

    def screen_size(self):
        try:
            surface = self.win.get_surface()
            monitor = self.win.get_display().get_monitor_at_surface(surface) if surface else None
            at = monitor.get_geometry() if monitor is not None else None
            if at:
                return float(at.width), float(at.height)
        except Exception:
            pass
        try:
            return dl.viewport()
        except Exception:
            return 1920.0, 1080.0

    def dock_rect(self, st):
        sw, sh = dl.viewport(st)
        width = self.win.get_width() or (self.skin.get_width() if self.skin else 0)
        height = self.win.get_height() or (self.skin.get_height() if self.skin else 0)
        width = width or round(420 * getattr(self, 'dock_scale', 1.0))
        height = height or round(64 * getattr(self, 'dock_scale', 1.0))
        return (float((sw - width) / 2), float(sh - self.margin - height), float(width), float(height))

    def refresh_smart(self, st):
        """Smart hide: slide away only while a visible window overlaps the dock area."""
        if self.hide_mode != 'smart' or not isinstance(st, dict):
            return False
        sw, sh = dl.viewport(st)
        view = (sw, sh, *dl.camera(st), dl.zoom(st))
        wins = [w for w in self.windows_by_id.values() if not w.get('minimized')]
        obstructed = dm.dock_obstructed(wins, view, self.dock_rect(st))
        changed = obstructed != self.obstructed
        self.obstructed = obstructed
        if not changed:
            return False
        if obstructed and not (self.inside or self.inside_edge or self.menu_open or self.preview is not None):
            self.hide_dock()
        elif not obstructed:
            self.reveal_dock()
        return False

    def apply_margin(self):
        if getattr(self, 'hidden', False):
            high = self.win.get_height() or max(56, round(78 * getattr(self, 'dock_scale', 1.0)))
            margin = -(high + 24)
        else:
            margin = self.margin
        LS.set_margin(self.win, LS.Edge.BOTTOM, int(margin))

    def edge_enter(self):
        self.inside_edge = True
        self.cancel_hide()
        if self.auto_hide:
            self.show_dock()

    def edge_leave(self):
        self.inside_edge = False
        self.schedule_hide()

    def pointer_enter(self):
        self.inside = True
        self.cancel_hide()

    def pointer_leave(self):
        self.inside = False
        self.schedule_hide()

    def show_dock(self):
        self.cancel_hide()
        self.reveal_dock()
        if self.auto_hide and not self.reveal.get_visible():
            self.present_reveal()

    def schedule_hide(self):
        if (not self.auto_hide or self.inside or self.inside_edge or self.menu_open or self.hidden
                or self.preview is not None or self.dragging):
            return
        self.cancel_hide()
        self.hide_id = GLib.timeout_add(HIDE_DELAY, self.hide_timer)

    def hide_timer(self):
        self.hide_id = 0
        if not (self.auto_hide and not self.inside and not self.inside_edge and not self.menu_open
                and self.preview is None and not self.dragging):
            return False
        if self.hide_mode == 'auto' or (self.hide_mode == 'smart' and self.obstructed):
            self.hide_dock()
        return False

    def cancel_hide(self):
        if self.hide_id:
            GLib.source_remove(self.hide_id)
            self.hide_id = 0


if __name__ == '__main__':
    Gtk.init()
    if not LS.is_supported():
        sys.exit('AsciiWm dock needs gtk4-layer-shell')
    lang.follow(mirror=False)
    dock = Dock()
    GLib.MainLoop().run()
