#!/usr/bin/python3
"""Render a WebGL background from src/backgrounds.js as the AsciiWm bottom layer.

Launched by eye-start for the shipped web presets (midnight, sahara, diamond).
A GTK3 + WebKitGTK 4.1 window sits on the Wayland BOTTOM layer, shows
background.html through a loopback HTTP server, follows the pointer through the
compositor IPC socket, and watches web-background.json for setting changes.
"""
import ctypes
import fcntl
import json
import os
from pathlib import Path
import signal
import socket
import sys
import threading
import time
import tomllib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd().resolve()
PRESETS = {'midnight': 'awm-web-midnight', 'sahara': 'awm-web-sahara', 'diamond': 'awm-web-diamond'}
TEST = bool(os.environ.get('AWM_WEB_BG_TEST'))
if TEST:
    os.environ.setdefault('WEBKIT_DISABLE_COMPOSITING_MODE', '1')


def state_path() -> Path:
    base = os.environ.get('XDG_STATE_HOME') or str(Path.home() / '.local' / 'state')
    return Path(base) / 'awm' / 'web-background.json'


def selected(preset: str) -> bool:
    """True while config.toml still asks for this preset as a wallpaper."""
    try:
        config = tomllib.loads((ROOT / 'config.toml').read_text())
    except (OSError, ValueError):
        return False
    bg = config.get('background') or {}
    asset = Path(str(bg.get('path') or ''))
    return bg.get('type') == 'wallpaper' and asset.parent == ROOT / 'backgrounds' and asset.stem == preset


def read_config_file() -> dict:
    try:
        data = json.loads(state_path().read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def payload(preset: str) -> dict:
    data = read_config_file()
    raw = data.get('options')
    options = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                options[str(key)] = float(value)
    return {'background': preset, 'options': options, 'paused': bool(data.get('paused', False))}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        if TEST:
            print('AWM_WEB_BG_TEST http ' + str(self.path), flush=True)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()


def start_server() -> tuple[ThreadingHTTPServer, int]:
    handler = lambda *a, **kw: QuietHandler(*a, directory=str(HERE), **kw)  # noqa: E731
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


def lock_file() -> Path:
    base = Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')
    if TEST:
        base = Path(os.environ.get('TMPDIR') or '/tmp')
    display = Path(os.environ.get('WAYLAND_DISPLAY') or 'wayland').name
    return base / f'awm-web-bg-{display}.lock'


def lock_instance(preset: str):
    handle = lock_file().open('a+')
    deadline = time.monotonic() + 3.0
    while True:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if not selected(preset) or time.monotonic() > deadline:
                handle.close()
                return None
            time.sleep(0.05)
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


def load_clickthrough():
    path = HERE / 'clickthrough.so'
    if not path.is_file():
        return None
    try:
        lib = ctypes.CDLL(str(path))
        lib.awm_clickthrough.argtypes = [ctypes.c_void_p]
        lib.awm_clickthrough.restype = ctypes.c_int
        return lib
    except OSError:
        return None


def check(preset: str) -> int:
    missing = []
    for rel in ('background.html', 'src/backgrounds.js', 'shaders/midnightDrive.js',
                'shaders/sahara.js', 'shaders/greedyDiamond.js'):
        if not (HERE / rel).is_file():
            missing.append(rel)
    try:
        import gi
        gi.require_version('Gtk', '3.0')
        gi.require_version('WebKit2', '4.1')
        if not TEST:
            gi.require_version('GtkLayerShell', '0.1')
        from gi.repository import WebKit2  # noqa: F401
        if not TEST:
            from gi.repository import GtkLayerShell  # noqa: F401
    except Exception as exc:
        missing.append('python gi modules: ' + str(exc))
    helper = HERE / 'clickthrough.so'
    if not helper.is_file():
        build = HERE / 'build.sh'
        missing.append('clickthrough.so (run ' + str(build) + ')')
    if missing:
        for item in missing:
            print('web background host: missing ' + item, file=sys.stderr)
        return 1
    print('web background host ready: %s, selected=%s' % (preset, selected(preset)))
    return 0


class Host:
    def __init__(self, preset: str):
        self.preset = preset
        self.window = None
        self.view = None
        self.loaded = False
        self.applied = False
        self.lib = None
        self.state_mtime = None
        self.config_mtime = None
        self.pointer = None

    def build(self):
        import gi
        gi.require_version('Gtk', '3.0')
        gi.require_version('WebKit2', '4.1')
        if not TEST:
            gi.require_version('GtkLayerShell', '0.1')
        from gi.repository import Gtk, GLib, WebKit2
        self.Gtk, self.GLib, self.WebKit2 = Gtk, GLib, WebKit2
        if not TEST:
            from gi.repository import GtkLayerShell as LS
        self.lib = load_clickthrough()
        self.server, port = start_server()

        win = self.window = Gtk.Window(title='awm-web-bg')
        win.set_decorated(False)
        win.set_skip_taskbar_hint(True)
        win.set_skip_pager_hint(True)
        win.set_accept_focus(False)
        if TEST:
            win.set_default_size(960, 540)
        else:
            if self.lib is None:
                print('web background host: clickthrough.so missing; refusing to cover input', file=sys.stderr)
                raise SystemExit(1)
            LS.init_for_window(win)
            LS.set_namespace(win, PRESETS[self.preset])
            LS.set_layer(win, LS.Layer.BOTTOM)
            LS.set_exclusive_zone(win, -1)
            LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
            for edge in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
                LS.set_anchor(win, edge, True)

        settings = WebKit2.Settings()
        for key, value in (
            ('enable-webgl', True),
            ('enable-accelerated-2d-canvas', True),
            ('hardware-acceleration-policy', WebKit2.HardwareAccelerationPolicy.ALWAYS),
        ):
            try:
                settings.set_property(key, value)
            except (TypeError, ValueError):
                pass
        view = self.view = WebKit2.WebView(settings=settings)
        win.add(view)
        view.connect('load-changed', self.on_load)
        view.connect('load-failed', self.on_load_failed)
        view.connect('web-process-terminated', lambda _v, reason: TEST and print('AWM_TEST terminated %s' % reason, flush=True))
        win.connect('delete-event', lambda *_: self.quit() and False)
        win.show_all()

        self.pointer = Pointer(self.move_pointer, self.size)
        self.GLib.timeout_add(250, self.tick)
        try:
            from gi.repository import GLibUnix
            watch = GLibUnix.signal_add
        except (ImportError, AttributeError):
            watch = self.GLib.unix_signal_add
        for sig in (signal.SIGTERM, signal.SIGINT):
            watch(self.GLib.PRIORITY_HIGH, sig, self.quit)
        if TEST:
            self.GLib.timeout_add(1000, self.report)

        self.config_mtime = self.stamp(ROOT / 'config.toml')
        url = 'http://127.0.0.1:%d/background.html?bg=%s' % (port, self.preset)
        if TEST:
            print('AWM_WEB_BG_TEST load ' + url, flush=True)
        view.load_uri(url)
        if TEST:
            print('AWM_WEB_BG_TEST load requested', flush=True)

    @staticmethod
    def stamp(path: Path) -> int:
        try:
            return path.stat().st_mtime_ns
        except OSError:
            return 0

    def run_js(self, script: str, on_done=None):
        if not self.view:
            return
        try:
            self.view.evaluate_javascript(script, -1, None, None, None, on_done, None)
        except Exception as exc:
            print('web background host: javascript error: %s' % exc, file=sys.stderr, flush=True)

    def apply_config(self, force: bool = False):
        if not self.loaded:
            return
        mtime = self.stamp(state_path())
        if not force and mtime == self.state_mtime:
            return
        self.state_mtime = mtime
        script = ("window.AWM ? (window.AWM.apply(%s), 'ok') : 'not ready'"
                  % json.dumps(payload(self.preset)))
        self.run_js(script, self.applied_done)

    def applied_done(self, view, result, _data=None):
        try:
            value = view.evaluate_javascript_finish(result)
            if value is not None and value.to_string() == 'ok':
                self.applied = True
        except Exception:
            pass

    def on_load(self, _view, event):
        if TEST:
            print('AWM_WEB_BG_TEST event %s' % event, flush=True)
        if event == self.WebKit2.LoadEvent.FINISHED:
            self.loaded = True
            self.apply_config(force=True)
            self.GLib.timeout_add(50, self.clear_input)
            self.GLib.timeout_add(800, self.clear_input)
            self.GLib.timeout_add(2500, self.clear_input)

    def on_load_failed(self, _view, _event, uri, error):
        print('web background host: load failed %s: %s' % (uri, error), file=sys.stderr, flush=True)

    def clear_input(self):
        if TEST or not self.lib or not self.window:
            return False
        try:
            self.lib.awm_clickthrough(hash(self.window))
        except Exception:
            pass
        return False

    def size(self) -> tuple[int, int]:
        if not self.window:
            return 0, 0
        try:
            width, height = self.window.get_size()
            return int(width), int(height)
        except Exception:
            return 0, 0

    def move_pointer(self, nx: float, ny: float):
        if not self.loaded:
            return
        self.run_js('window.AWM && window.AWM.setPointer(%.6f, %.6f);' % (nx, ny))

    def tick(self):
        now = self.stamp(ROOT / 'config.toml')
        if now != self.config_mtime:
            self.config_mtime = now
            if not selected(self.preset):
                self.quit()
                return False
        if self.loaded and not self.applied:
            self.apply_config(force=True)
        else:
            self.apply_config()
        return True

    def report(self):
        if not self.loaded:
            print('AWM_WEB_BG_TEST loading', flush=True)
            return True
        script = ("JSON.stringify({"
                  "bg: window.AWM && window.AWM.backgroundId(),"
                  "rain: window.AWM && window.AWM.getOption('rain'),"
                  "brightness: window.AWM && window.AWM.getOption('brightness'),"
                  "paused: window.backgroundFX && window.backgroundFX.paused,"
                  "px: window.backgroundFX && window.backgroundFX.pointer.x,"
                  "py: window.backgroundFX && window.backgroundFX.pointer.y,"
                  "err: document.getElementById('error').textContent})")
        self.view.evaluate_javascript(script, -1, None, None, None, self.report_done, None)
        return True

    def report_done(self, view, result, _data=None):
        try:
            value = view.evaluate_javascript_finish(result)
            text = value.to_string() if value is not None else 'null'
        except Exception as exc:
            text = 'error: %s' % exc
        print('AWM_WEB_BG_TEST ' + text, flush=True)

    def quit(self, *_):
        try:
            self.server.shutdown()
        except Exception:
            pass
        self.Gtk.main_quit()
        return False


class Pointer:
    """Follow the compositor pointer from the IPC socket, as eye-render does."""

    def __init__(self, on_move, size):
        self.on_move = on_move
        self.size = size
        self.sock = None
        self.buffer = b''
        self.pending = False
        self.timer = None
        self.connect()

    def connect(self):
        if TEST and not os.environ.get('ASCIIWM_SOCKET'):
            return
        path = os.environ.get('ASCIIWM_SOCKET')
        if not path:
            return
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.setblocking(False)
            sock.connect(path)
        except OSError:
            self.reconnect()
            return
        self.sock = sock
        from gi.repository import GLib
        self.GLib = GLib
        GLib.io_add_watch(sock.fileno(), GLib.PRIORITY_DEFAULT,
                          GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.on_read)
        self.timer = GLib.timeout_add(33, self.ask)

    def reconnect(self):
        if self.timer:
            from gi.repository import GLib
            GLib.source_remove(self.timer)
            self.timer = None
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        if not hasattr(self, 'GLib'):
            from gi.repository import GLib
            self.GLib = GLib
        self.GLib.timeout_add(1000, self.retry)

    def retry(self):
        if not self.sock:
            self.connect()
        return False

    def ask(self):
        if self.sock and not self.pending:
            try:
                self.sock.send(b'"Cursor"\n')
                self.pending = True
            except (BlockingIOError, OSError):
                self.reconnect()
                return False
        return True

    def on_read(self, _fd, _condition):
        if not self.sock:
            return False
        try:
            chunk = self.sock.recv(4096)
        except BlockingIOError:
            return True
        except OSError:
            chunk = b''
        if not chunk:
            self.reconnect()
            return False
        self.buffer += chunk
        while b'\n' in self.buffer:
            line, self.buffer = self.buffer.split(b'\n', 1)
            self.pending = False
            try:
                reply = json.loads(line)
            except ValueError:
                continue
            cursor = (reply.get('Ok') or {}).get('Cursor') or {}
            x, y = cursor.get('x'), cursor.get('y')
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                continue
            width, height = self.size()
            if width <= 0 or height <= 0:
                continue
            nx = max(0.0, min(1.0, x / width))
            ny = max(0.0, min(1.0, 1.0 - y / height))
            self.on_move(nx, ny)
        return True


def main(argv) -> int:
    if len(argv) < 2 or argv[1] not in PRESETS:
        print('usage: host.py midnight|sahara|diamond', file=sys.stderr)
        return 2
    preset = argv[1]
    if '--check' in argv:
        return check(preset)
    if not selected(preset):
        return 0
    os.environ.setdefault('GTK_A11Y', 'none')
    if not TEST:
        os.environ.setdefault('GDK_BACKEND', 'wayland')
    lock = lock_instance(preset)
    if lock is None:
        return 0
    if not selected(preset):
        return 0
    host = Host(preset)
    try:
        host.build()
    except SystemExit as exc:
        return int(exc.code or 0)
    host.Gtk.main()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
