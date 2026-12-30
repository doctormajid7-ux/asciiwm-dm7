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
from gi.repository import Gtk, Gio, GLib  # noqa: E402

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
        self.apps_island = Gtk.Box(spacing=2, css_classes=['island'], valign=Gtk.Align.CENTER)
        self.islands = (self.apps_island, self.island(TOOLS), self.island((('close', '[x]', 'Hide the dock', 'close'),)))
        for island in self.islands:
            row.append(island)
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
        old_auto = getattr(self, 'auto_hide', None)
        old_scale = getattr(self, 'dock_scale', None)
        self.auto_hide = dl.dock_auto_hide()
        self.margin = max(MARGIN, dl.bar_room()[3] if dl.bar_side() == 'bottom' else 0)
        if not getattr(self, 'hidden', False):
            LS.set_margin(self.win, LS.Edge.BOTTOM, self.margin)
        self.ascii = bool(self.skin) and dl.bar_ascii()
        self.dock_scale = dl.dock_scale()
        if self.skin:
            self.skin.switch(self.ascii)
        self.restyle()
        if old_auto is not None and old_auto != self.auto_hide:
            self.set_auto_hide(self.auto_hide)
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
        for win in st.get('windows', []) or []:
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
        entries = dm.build_entries(dl.dock_pins(), windows, self.catalog, dl.prefs().get('terminal'))
        sig = dm.signature(entries)
        if force or sig != self.entry_sig:
            self.entries, self.entry_sig = entries, sig
            self.rebuild_apps()
            if self.hidden:
                self.apply_margin()
        return False

    def rebuild_apps(self):
        island = self.apps_island
        child = island.get_first_child()
        while child:
            island.remove(child)
            child = island.get_first_child()
        for entry in self.entries:
            island.append(self.entry_button(entry))
        if self.skin:
            self.skin.touch()
        self.win.queue_resize()

    def entry_button(self, entry):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        info = self.infos.get(entry.desktop_id) if entry.desktop_id else None
        icon = info.get_icon() if info is not None else None
        made = False
        if icon is not None:
            try:
                image = Gtk.Image.new_from_gicon(icon)
                image.set_pixel_size(max(14, round(24 * self.dock_scale)))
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
        b = Gtk.Button(child=box, css_classes=['app'], valign=Gtk.Align.CENTER, tooltip_text=self.tip_for(entry))
        if entry.windows:
            b.add_css_class('running')
        if any(w.get('is_focused') for w in entry.windows):
            b.add_css_class('focused')
        b.connect('clicked', lambda _b, e=entry: self.activate(e))

        def middle(gesture, _n, _x, _y):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.new_instance(entry)

        def right(gesture, _n, _x, _y):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.show_pin_menu(b, entry)

        for button, handler in ((2, middle), (3, right)):
            gesture = Gtk.GestureClick(button=button)
            gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            gesture.connect('pressed', handler)
            b.add_controller(gesture)
        drag = Gtk.DropControllerMotion()
        drag.connect('enter', lambda _c, _x, _y, e=entry: self.drag_hover(e))
        drag.connect('leave', lambda _c: self.schedule_hide())
        b.add_controller(drag)
        return b

    def dash_width(self, entry):
        n = len(entry.windows)
        if not n:
            return max(3, round(3 * self.dock_scale))
        if any(w.get('is_focused') for w in entry.windows):
            return max(8, round(12 * self.dock_scale))
        return max(4, round((4 + min(n - 1, 2) * 3) * self.dock_scale))

    def tip_for(self, entry):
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

    def show_pin_menu(self, button, entry):
        self.close_menu()
        key = entry.pin_key or ('app:' + entry.desktop_id if entry.desktop_id else None)
        if not key or not dl.dock_pin_valid(key):
            return
        text = 'Unpin from dock' if entry.pin_key else 'Pin to dock'
        pop = Gtk.Popover(has_arrow=False)
        pop.add_css_class('dock-popover')
        pop.set_parent(button)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, css_classes=['dock-menu'])
        box.append(Gtk.Label(label=entry.name, xalign=0, css_classes=['dock-menu-name']))
        item = Gtk.Button(label=text, css_classes=['dock-menu-item'])
        item.connect('clicked', lambda _b, k=key: self.pin_from_menu(k))
        box.append(item)
        pop.set_child(box)
        pop.connect('closed', self.menu_closed)
        self.pop, self.menu_open = pop, True
        self.cancel_hide()
        pop.popup()

    def pin_from_menu(self, key):
        self.close_menu()
        dl.toggle_dock_pin(key)
        self.update_windows(self.last_state, force=True)

    def close_menu(self):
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

    # ---- Auto-hide -----------------------------------------------------------

    def start_hidden(self):
        if self.auto_hide and not self.hidden:
            self.hidden = True
            self.apply_margin()
            self.present_reveal()
        return False

    def set_auto_hide(self, on):
        self.cancel_hide()
        if on:
            self.hidden = True
            self.apply_margin()
            self.present_reveal()
        else:
            self.hidden = False
            self.apply_margin()
            self.reveal.set_visible(False)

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
        if self.hidden:
            self.hidden = False
            self.apply_margin()
        if self.auto_hide and not self.reveal.get_visible():
            self.present_reveal()

    def schedule_hide(self):
        if not self.auto_hide or self.inside or self.inside_edge or self.menu_open or self.hidden:
            return
        self.cancel_hide()
        self.hide_id = GLib.timeout_add(HIDE_DELAY, self.hide_timer)

    def hide_timer(self):
        self.hide_id = 0
        if self.auto_hide and not self.inside and not self.inside_edge and not self.menu_open:
            self.hidden = True
            self.apply_margin()
            if not self.reveal.get_visible():
                self.present_reveal()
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
