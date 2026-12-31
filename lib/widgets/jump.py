#!/usr/bin/python3
"""An on-demand, keyboard-driven layer. Opening it never focuses a canvas window.

Two modes share this file:
  jump    (Alt+J)      letter or click to fit; Tab toggles thumbnails
  mission (Alt+Shift+J) full-screen overview with live thumbnails, click to fit

The previews are drawn with characters too, and clear into the real picture under the mouse.
"""
import fcntl
import io
import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import awmlib as dl
import design
import lang

KEYS = 'asdfghjklqwe'
MODE = 'mission' if '--mission' in sys.argv else 'jump'


def targets(st):
    cards = {'awm-' + name for name in dl.WIDGET_NAMES}
    return sorted((w for w in st.get('windows', []) if w.get('id') is not None
                   and not w.get('is_widget') and not w.get('suspended')
                   and w.get('app_id') not in cards), key=lambda w: w['id'])


def grid_size(width, height, dense):
    cols = min(4 if dense else 3, max(1, int((width - 40) // 240)))
    rows = min(3, max(1, int((height - 135) // 181)))
    return cols, rows


def mission_cols(count, limit, width, height):
    """Columns that make the pictures as large as possible for this many windows."""
    count = max(1, count)

    def scale(cols):
        rows = -(-count // cols)
        return min((width / cols - 40) / 16, (height / rows - 110) / 10)
    return max(range(1, min(limit, count) + 1), key=scale)


def thumbnail(w, sock, longest=300):
    scale = min(1, longest / max(1, *(w.get('size') or (300, 160))))
    try:
        result = sp.run([dl.root()/'asciiwm', 'msg', 'screenshot', '--scale', str(scale),
                         '-o', '-', 'window', '--id', str(w['id'])],
                        env=dict(dl.canvas_env(), ASCIIWM_SOCKET=sock), timeout=2,
                        stdout=sp.PIPE, stderr=sp.DEVNULL)
        if not result.returncode and result.stdout.startswith(b'\x89PNG'):
            return result.stdout
    except (OSError, sp.TimeoutExpired):
        pass
    return None


def jump_css(scale=1.0):
    px = lambda n: max(1, round(n * scale))  # noqa: E731
    return f"""
window {{ background: transparent; }}
@keyframes arrive {{ from {{ opacity: 0; transform: translateY(10px) scale(.985); }} to {{ opacity: 1; transform: none; }} }}
.panel {{ animation: arrive 170ms cubic-bezier(.2,.8,.2,1); }}
.tile {{ animation: arrive 260ms cubic-bezier(.2,.8,.2,1) both; }}
.panel {{ background: {design.SURFACE}; border-radius: {design.RADIUS_PANEL}px; border: 1px solid {design.BORDER};
         padding: {px(14)}px; color: {design.TEXT}; font-family: {design.FONT_UI}; font-size: {px(12)}px; }}
.heading {{ color: {design.TEXT}; font-weight: 700; font-size: {px(16)}px; }}
.dim {{ color: {design.MUTED}; font-size: {px(11)}px; }}
button {{ background: {design.RAISED}; color: {design.TEXT}; border-radius: {design.RADIUS_ITEM}px;
         border: 1px solid {design.BORDER}; box-shadow: none; padding: {px(8)}px {px(10)}px; }}
button:hover {{ background: {design.RAISED_HOVER}; border-color: {design.LED}; color: {design.LED}; }}
button:focus {{ outline: none; }}
.key {{ color: {design.INK}; background: {design.LED}; border-radius: 2px;
       padding: {px(3)}px {px(9)}px; font-weight: bold; font-size: {px(13)}px; }}
.name {{ font-weight: bold; font-size: {px(15)}px; }}
.current {{ color: {design.LED}; font-size: {px(11)}px; font-weight: 700; }}
.tile-close {{ background: {design.SURFACE}; color: {design.TEXT}; border-radius: 2px; min-width: {px(22)}px; min-height: {px(22)}px;
               padding: 0; margin: {px(4)}px; font-weight: 700; border: 1px solid {design.BORDER}; font-size: {px(11)}px; }}
.tile-close:hover {{ background: {design.DANGER}; border-color: {design.DANGER}; color: {design.TEXT}; }}
"""


CSS = jump_css(1.0)


def label(text, style, expand=False):
    node = Gtk.Label(label=text, xalign=0, hexpand=expand)
    node.add_css_class(style)
    if expand:
        node.set_ellipsize(Pango.EllipsizeMode.END)
        node.set_width_chars(1)
    return node


class Jump:
    def __init__(self, st, sock, mode):
        self.sock = sock
        self.mode = mode
        self.items = targets(st)
        self.page = self.generation = 0
        self.previews = mode == 'mission'
        self.chosen = None
        self.loop = GLib.MainLoop()
        width, height = dl.viewport(st)
        self.width, self.height = width, height
        self.cols, rows = grid_size(width, height, mode == 'mission')
        self.limit = self.cols * rows
        self.pages = max(1, (len(self.items) + self.limit - 1) // self.limit)
        self.most, self.space = self.cols, (width - 70, height - 140)
        self.cols = min(self.cols, max(1, len(self.items)))
        lang.follow()
        title = 'Mission Control' if mode == 'mission' else 'Window Jump'
        self.win = Gtk.Window(title=title, decorated=False, resizable=False)
        LS.init_for_window(self.win)
        LS.set_namespace(self.win, 'awm-' + mode)
        LS.set_layer(self.win, LS.Layer.OVERLAY)
        LS.set_exclusive_zone(self.win, -1)
        LS.set_keyboard_mode(self.win, LS.KeyboardMode.EXCLUSIVE)
        css = Gtk.CssProvider()
        import chars
        fancy = dl.cards_ascii()
        self.lib = lib = chars.painter() if fancy else None
        css.load_from_string(jump_css(dl.ui_scale()) + (chars.PANEL if fancy else ''))
        Gtk.StyleContext.add_provider_for_display(self.win.get_display(), css, 810)
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        panel.add_css_class('panel')
        self.panel = panel
        top = Gtk.Box(spacing=10)
        word = None
        if lib:
            word = chars.heading(mode.upper(), lib), mode.upper()
            top.append(word[0])
            top.append(Gtk.Box(hexpand=True))
        else:
            top.append(label(title, 'heading', True))
        self.counter = label('', 'dim')
        top.append(self.counter)
        if self.pages > 1:
            for text, step in [('←', -1), ('→', 1)]:
                btn = Gtk.Button(label=text)
                btn.connect('clicked', lambda _, n=step: self.turn(n))
                top.append(btn)
        close = Gtk.Button(label='[x]' if lib else 'Esc  ×', css_classes=['close'] if lib else [])
        close.connect('clicked', lambda *_: self.quit())
        top.append(close)
        panel.append(top)
        self.grid = Gtk.Grid(column_spacing=9, row_spacing=9, column_homogeneous=True, row_homogeneous=True)
        self.grid.set_halign(Gtk.Align.CENTER)
        panel.append(self.grid)
        self.hint = label('', 'dim', True)
        panel.append(self.hint)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', self.key)
        self.win.add_controller(keys)
        self.win.connect('close-request', lambda *_: self.quit())
        if lib:
            stack = chars.dressed(panel, word=word, sock=sock, lib=lib)
            stack.skin.origin = lambda: ((width - stack.get_width()) / 2, (height - stack.get_height()) / 2)
            self.win.set_child(stack)
        else:
            self.win.set_child(chars.framed(panel) if fancy else panel)
        self.draw()

    def quit(self):
        self.generation += 1
        self.loop.quit()
        return False

    def select(self, i):
        if i < len(self.visible):
            self.chosen = self.visible[i]
            self.quit()

    def turn(self, step):
        if self.pages > 1:
            self.page = (self.page + step) % self.pages
            self.previews = self.mode == 'mission'
            self.draw()

    def key(self, _, val, code, state):
        if val == Gdk.KEY_Escape:
            self.quit()
        elif state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK):
            if val in (Gdk.KEY_j, Gdk.KEY_J) and state & Gdk.ModifierType.ALT_MASK:
                self.quit()
        elif val == Gdk.KEY_Tab:
            self.previews = not self.previews
            self.draw()
        elif val in (Gdk.KEY_Left, Gdk.KEY_Right):
            self.turn(1 if val == Gdk.KEY_Right else -1)
        else:
            letter = chr(Gdk.keyval_to_unicode(val)).lower()
            if letter in KEYS:
                self.select(KEYS.index(letter))
        return True

    def tile_size(self, count):
        """Thumbnail size that fits the number of windows and the screen; one window stays small."""
        if self.mode == 'mission':
            avail = (self.width - 90 - 9 * (self.cols - 1)) / self.cols
            cap = 420 if count == 1 else 300 if count <= 4 else 220
            width = max(150, min(cap, int(avail)))
        else:
            width = 300 if count == 1 else 210 if count <= 4 else 160
        return width, round(width * 0.62)

    def close_item(self, i):
        """Close one window from its tile cross, then redraw what is left."""
        if i >= len(self.visible):
            return
        win = self.visible[i]
        self.items = [w for w in self.items if w.get('id') != win.get('id')]
        self.pages = max(1, (len(self.items) + self.limit - 1) // self.limit)
        self.page = min(self.page, self.pages - 1)
        threading.Thread(target=lambda: dl.close_window(win), daemon=True).start()
        self.draw()

    def draw(self):
        self.generation += 1
        start = self.page * self.limit
        self.visible = self.items[start:start+self.limit]
        self.counter.set_text(f'{len(self.items)} apps   ·   {self.page+1} / {self.pages}')
        while self.grid.get_first_child():
            self.grid.remove(self.grid.get_first_child())
        if not self.visible:
            self.hint.set_text('No running apps to jump to. Press Esc to close.')
            return
        if self.mode == 'mission':
            self.hint.set_text('Letter or click to fit   ·   Esc to close' +
                               ('   ·   ← → pages' if self.pages > 1 else ''))
        else:
            self.hint.set_text('Letter or click to fit   ·   Tab to ' + ('hide' if self.previews else 'show') +
                               ' previews' + ('   ·   ← → pages' if self.pages > 1 else ''))
        if self.mode == 'mission':
            self.cols = mission_cols(len(self.visible), self.most, self.width - 40, self.height - 120)
        else:
            self.cols = min(self.most, max(1, len(self.visible)))
        tile_w, tile_h = self.tile_size(len(self.visible)) if self.previews else (0, 0)
        jobs = []
        for i, w in enumerate(self.visible):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            row = Gtk.Box(spacing=9)
            row.append(label(f'[{KEYS[i].upper()}]' if self.lib else KEYS[i].upper(), 'key'))
            row.append(label(lang.own(w.get('app_id')) or 'Window', 'name', True))
            row.append(label(('●  ' if w.get('is_focused') else '') + '#' + str(w['id']),
                             'current' if w.get('is_focused') else 'dim'))
            card.append(row)
            if self.previews:
                picture = self.picture() if self.lib else Gtk.Picture(can_shrink=True, alternative_text='Window preview')
                frame = Gtk.Overlay()
                frame.set_size_request(tile_w, tile_h)
                frame.add_overlay(picture)
                frame.set_clip_overlay(picture, True)
                card.append(frame)
                jobs.append((w, picture))
            card.append(label(lang.own(' '.join((w.get('title') or '').split())) or 'Untitled', 'dim', True))
            btn = Gtk.Button(child=card, css_classes=['tile', 'primary'] if self.lib and w.get('is_focused') else ['tile'])
            btn.connect('clicked', lambda _, n=i: self.select(n))
            holder = Gtk.Overlay(child=btn)
            close = Gtk.Button(label='×' if not self.lib else '[x]', css_classes=['tile-close'],
                               valign=Gtk.Align.START, halign=Gtk.Align.END, tooltip_text='Close this window')
            close.connect('clicked', lambda _b, n=i: self.close_item(n))
            holder.add_overlay(close)
            self.grid.attach(holder, i % self.cols, i // self.cols, 1, 1)
        if jobs:
            threading.Thread(target=self.load, args=(jobs, self.generation, max(160, tile_w * 2)), daemon=True).start()

    def picture(self):
        import bar_skin
        import chars
        return bar_skin.Picture(self.lib, chars.COLOURS[4])

    def load(self, jobs, generation, longest):
        for w, picture in jobs:
            if generation != self.generation:
                break
            data = thumbnail(w, self.sock, longest)
            if data and self.lib:
                import cairo
                data = cairo.ImageSurface.create_from_png(io.BytesIO(data))
            GLib.idle_add(self.show_preview, generation, picture, data)

    def show_preview(self, generation, picture, data):
        if generation != self.generation:
            return False
        if data and self.lib:
            picture.put(data)
            return False
        if data:
            try:
                picture.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(data)))
                return False
            except GLib.Error:
                pass
        self.hint.set_text('Some previews unavailable   ·   Click to fit   ·   Esc to close')
        return False

    def run(self):
        try:
            from gi.repository import GLibUnix
            add_signal = GLibUnix.signal_add
        except (ImportError, AttributeError):
            add_signal = GLib.unix_signal_add
        add_signal(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self.quit)
        self.win.present()
        self.loop.run()
        self.win.destroy()
        Gdk.Display.get_default().flush()
        return self.chosen


if __name__ == '__main__':
    lib = 'libgtk4-layer-shell.so.0'
    preload = os.environ.get('LD_PRELOAD', '')
    if 'libgtk4-layer-shell' not in preload:
        os.execve(sys.executable, [sys.executable, *sys.argv],
                  dict(os.environ, LD_PRELOAD=lib + (':' + preload if preload else '')))
    import gi
    gi.require_version('Gtk', '4.0')
    gi.require_version('Gtk4LayerShell', '1.0')
    from gi.repository import Gtk, Gdk, GLib, Pango, Gtk4LayerShell as LS
    sock = dl.ipc_socket()
    if not sock or dl.display_name() != os.environ.get('WAYLAND_DISPLAY'):
        sys.exit('Start Window Jump inside AsciiWm')
    with dl.widget_pid_path('jump').with_suffix('.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit(0)
        dl.write_pid(MODE, os.getpid())
        try:
            GLib.set_prgname('awm-' + MODE)
            Gtk.init()
            chosen = Jump(dl.state() or {}, sock, MODE).run()
        finally:
            if dl.read_pid(MODE) == os.getpid():
                dl.clear_pid(MODE)
    if chosen is not None:
        now = targets(dl.state() or {})
        if any(all(w.get(k) == chosen.get(k) for k in ('id', 'pid', 'app_id')) for w in now):
            os.execl(dl.root()/'awm', 'awm', 'fit', '--id', str(chosen['id']))