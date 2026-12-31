#!/usr/bin/python3
"""Widget runtime and quick tools for the AsciiWm canvas.

Used by ``awmw``. Deliberately separate from ``awm`` so the widget suite
can grow without touching the core CLI: spawn, singleton, placement, map,
notes, todo, window picker, zoom, palette.
"""
from __future__ import annotations

import json
import math
import os
import shlex
import shutil
import signal
import subprocess as sp
import sys
import time
from pathlib import Path

HOME = Path.home()
ROOT = Path(os.environ.get('AWM_ROOT', HOME / '.local/share/asciiwm-hypr'))
for _p in (ROOT, Path(__file__).resolve().parent):
    if (_p / 'awmlib.py').is_file():
        sys.path.insert(0, str(_p))
        break
import awmlib as dl  # noqa: E402
import widget_catalog as wc  # noqa: E402
import widget_gallery as wg  # noqa: E402

PY = '/usr/bin/python3'
DIM = '\033[2m' if sys.stdout.isatty() else ''
OFF = '\033[0m' if sys.stdout.isatty() else ''


def _run(*cmd, timeout=8, env=None):
    """Never raises: a program that is not installed reads as exit 127, one that takes too long as 124."""
    try:
        return sp.run([str(c) for c in cmd], capture_output=True, text=True,
                      timeout=timeout, env=env, check=False)
    except sp.TimeoutExpired as exc:
        return sp.CompletedProcess(cmd, 124, '', str(exc))
    except OSError as exc:
        return sp.CompletedProcess(cmd, 127, '', str(exc))


def in_canvas() -> bool:
    return (os.environ.get('XDG_CURRENT_DESKTOP') == 'asciiwm' and
            os.environ.get('WAYLAND_DISPLAY') == dl.display_name())


def hypr_env() -> dict:
    e = dict(os.environ)
    e.setdefault('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
    if not e.get('HYPRLAND_INSTANCE_SIGNATURE'):
        r = _run('hyprctl', '-j', 'instances')
        try:
            inst = json.loads(r.stdout or '[]')
        except ValueError:
            inst = []
        if len(inst) == 1:
            e['HYPRLAND_INSTANCE_SIGNATURE'] = inst[0]['instance']
            e['WAYLAND_DISPLAY'] = inst[0]['wl_socket']
    return e


def canvas_shown() -> bool:
    r = _run('hyprctl', '-j', 'monitors', env=hypr_env())
    try:
        mons = json.loads(r.stdout)
    except ValueError:
        return False
    return any((m.get('specialWorkspace') or {}).get('name') == 'special:asciiwm-canvas'
               for m in mons)


def ensure_canvas(timeout: float = 8.0) -> bool:
    """Show the canvas if needed; inside the canvas this is a no-op (never toggles off)."""
    if (ROOT / '.standalone').is_file():
        return bool(dl.ipc_socket())
    if in_canvas() and dl.ipc_socket():
        return True
    if canvas_shown() and dl.ipc_socket():
        return True
    if not canvas_shown():
        if not (ROOT / 'toggle').is_file():
            return False
        _run(ROOT / 'toggle')
    end = time.time() + timeout
    while time.time() < end:
        if dl.ipc_socket() and (in_canvas() or canvas_shown()):
            return True
        time.sleep(0.15)
    return False


def _log(name: str) -> Path:
    d = dl.awm_state() / 'widgets'
    d.mkdir(parents=True, exist_ok=True)
    return d / f'{name}.log'


def _spawn(name: str, *, app_id=None, size=None, settings=None) -> int:
    """Start the widget process (call only inside the canvas). Returns its pid."""
    script = ROOT / 'widgets' / widget_script(name)
    if not widget_script(name) or not script.is_file():
        return 0
    log_name = app_id if app_id and app_id != f'awm-{name}' else name
    log = _log(log_name).open('a')
    log.write(f'\n--- {time.strftime("%Y-%m-%d %H:%M:%S")} start {log_name}\n')
    log.flush()
    env = dict(os.environ)
    env.setdefault('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
    env['NO_AT_BRIDGE'] = '1'
    if app_id:
        env['WIDGET_APP_ID'] = app_id
        env['AWM_WIDGET_COPY_ID'] = app_id
    if size is not None:
        env['WIDGET_SIZE'] = json.dumps(size, sort_keys=True)
    if settings is not None:
        env['WIDGET_SETTINGS'] = json.dumps(settings, sort_keys=True)
    if name == 'settings' and 'libgtk4-layer-shell' not in env.get('LD_PRELOAD', ''):
        env['LD_PRELOAD'] = ':'.join(p for p in ('libgtk4-layer-shell.so.0', env.get('LD_PRELOAD')) if p)
    if dl.cards_ascii():
        env.setdefault('GSK_RENDERER', 'cairo')
    p = sp.Popen([PY, str(script)] + (['--mission'] if name == 'mission' else []), start_new_session=True, env=env,
                 stdin=sp.DEVNULL, stdout=log, stderr=log, close_fds=True)
    if name == 'map':
        dl.write_pid(name, p.pid)
    return p.pid


def _wait_window(name: str, timeout: float = 6.0) -> dict | None:
    end = time.time() + timeout
    while time.time() < end:
        w = dl.widget_running(name)
        if w:
            return w
        if name in LAYERS:
            return None
        time.sleep(0.1)
    return None


def _settled_window(name: str, w: dict, timeout: float = 1.0) -> dict:
    """Wait for a new widget to finish sizing, so an anchored card hangs from its real height."""
    last = tuple(w.get('size') or ())
    stable = 0
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(0.05)
        cur = dl.widget_running(name)
        if not cur:
            return w
        size = tuple(cur.get('size') or ())
        if size and size == last:
            stable += 1
            if stable >= 2:
                return cur
        else:
            last, stable = size, 0
        w = cur
    return w


def _place(name: str, wid: int, st: dict, anchor=None, size=None) -> None:
    """Put a widget under its bar button, or where Settings says: last place, middle or beside a window."""
    live = {**st, 'windows': [w for w in st.get('windows', []) if w.get('id') != wid]}
    if size is None:
        own = next((w for w in st.get('windows', []) if w.get('id') == wid), None)
        size = own.get('size') if own else None
    if anchor:
        side, ax, ay = anchor
        x, y = dl.widget_anchor_target(name, st, side, ax, ay, size)
    else:
        mode = dl.widget_placement()
        saved = dl.widget_saved_position(name) if mode == 'previous' else None
        if saved:
            x, y = saved
        elif mode == 'center':
            x, y = dl.widget_center_target(name, st)
        elif mode == 'beside':
            x, y = dl.widget_beside_target(name, live)
        elif name in ('clock', 'sessions', 'sysmon'):
            x, y = dl.widget_target(name, st)
        else:
            x, y = dl.widget_target(name, live)
    dl.canvas_msg('move', '--id', str(wid), str(int(x)), str(int(y)))
    dl.remember_widget_position(name, x, y)


OVERLAYS = {'hud': 'Small clock · pinned HUD', 'dock': 'Dock · app shortcuts'}
LAYERS = ('map', 'jump', 'mission', 'settings', 'gallery', 'dashboard')
LAYER_SCRIPTS = {'gallery': 'gallery.py', 'dashboard': 'dashboard.py'}
ALL_NAMES = (*dl.WIDGET_NAMES, *OVERLAYS, 'gallery', 'dashboard')


def widget_script(name: str) -> str | None:
    return LAYER_SCRIPTS.get(name) or dl.WIDGET_SCRIPTS.get(name)


def _overlay(name, action):
    return sp.run([str(ROOT / 'awm'), 'widgets', action, name], timeout=12).returncode


def wait_layer(name):
    for _ in range(100):
        if is_open(name, dl.state() or {}):
            print(f'{name} on')
            return 0
        time.sleep(.06)
    print(f'{name} did not map — see {_log(name)}', file=sys.stderr)
    return 1


def _raise_widget(wid: int) -> None:
    """Bring a placed widget in front, without moving the camera away from the view."""
    st = dl.state() or {}
    cur = next((q for q in st.get('windows', []) if q.get('id') == wid), None)
    if not cur:
        return
    x, y = cur['position']
    ww, wh = cur['size']
    cx, cy = dl.camera(st)
    vw, vh = dl.viewport(st)
    z = max(dl.zoom(st), .01)
    hw, hh = vw / (2 * z), vh / (2 * z)
    if (x - ww / 2 >= cx - hw - .5 and x + ww / 2 <= cx + hw + .5 and
            y - wh / 2 >= cy - hh - .5 and y + wh / 2 <= cy + hh + .5):
        dl.focus_window(cur)


def open_widget(name: str, anchor=None) -> int:
    if name in OVERLAYS:
        return _overlay(name, 'on')
    if name not in LAYERS and name not in dl.WIDGET_NAMES:
        print(f'unknown widget: {name} (try: {", ".join(ALL_NAMES)})', file=sys.stderr)
        return 2
    st = dl.state() or {}
    if name in LAYERS:
        pid = dl.read_pid(name)
        if pid and dl.pid_alive(pid) and is_open(name, st):
            print(f'{name} is already on (pid {pid})')
            return 0
    else:
        w = dl.widget_running(name, st)
        if w:
            if anchor:
                _place(name, w['id'], st, anchor=anchor, size=w.get('size'))
                _raise_widget(w['id'])
            if name in dl.INTERACTIVE:
                dl.focus_window(w)
                print(f'{name} is already open — focused #{w["id"]}')
            else:
                print(f'{name} is already open #{w["id"]}')
            return 0
    if in_canvas():
        if not dl.ipc_socket():
            print('canvas IPC unavailable', file=sys.stderr)
            return 1
        pid = _spawn(name)
        if not pid:
            print(f'widget script missing: {name}', file=sys.stderr)
            return 1
        if name in LAYERS:
            return wait_layer(name)
        w = _wait_window(name)
        if not w:
            print(f'{name} did not map — see {_log(name)}', file=sys.stderr)
            return 1
        if anchor:
            w = _settled_window(name, w)
        _place(name, w['id'], dl.state() or st, anchor=anchor, size=w.get('size'))
        _raise_widget(w['id'])
        print(f'{name} open #{w["id"]}')
        return 0
    if not ensure_canvas():
        print('canvas is not available', file=sys.stderr)
        return 1
    forward = [name]
    if anchor:
        forward += ['--anchor', anchor[0], f'{anchor[1]:g}', f'{anchor[2]:g}']
    dl.canvas_msg('action', 'exec', str(ROOT / 'awmw'), 'open', *forward)
    if name in LAYERS:
        return wait_layer(name)
    w = _wait_window(name)
    if w:
        print(f'{name} open #{w["id"]}')
        return 0
    print(f'{name} did not map — see {_log(name)}', file=sys.stderr)
    return 1


def close_widget(name: str) -> int:
    if name in OVERLAYS:
        return _overlay(name, 'off')
    if name in LAYERS:
        return layer_cmd(name, ['off'])
    st = dl.state() or {}
    closed = 0
    for w in st.get('windows', []) + st.get('pinned', []):
        if dl.widget_copy_match(w.get('app_id') or '', name):
            pos = w.get('position')
            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                dl.remember_widget_position(name, pos[0], pos[1])
            closed += dl.close_window(w)
    dl.clear_pid(name)
    print(f'closed {name}' if closed else f'{name} is not running')
    return 0


# ---- widget gallery copies: add, apply, remove and persistence --------------

def _manifest_for(type_id: str) -> dict | None:
    if type_id in dl.WIDGET_NAMES:
        try:
            return wc.builtin_manifest(type_id)
        except Exception:
            return None
    folder = wc.user_widgets_dir() / type_id
    if not folder.is_dir():
        return None
    entry = wc.load_user_widget(folder)
    return entry.get('manifest') if not entry.get('error') else None


def _wait_app(app_id: str, timeout: float = 6.0) -> dict | None:
    end = time.time() + timeout
    while time.time() < end:
        w = dl.window_by_app(app_id, dl.state() or {})
        if w:
            return w
        time.sleep(0.1)
    return None


def _wait_gone(app_id: str, timeout: float = 2.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        if not dl.window_by_app(app_id, dl.state() or {}):
            return
        time.sleep(0.1)


def _free_spot(type_id: str, st: dict, dimensions) -> tuple[int, int]:
    """Place a new copy where it covers the fewest windows, starting near target."""
    width, height = dimensions or dl.WIDGET_SIZES.get(type_id, (320, 320))
    if dl.widget_placement() == 'center':
        base_x, base_y = dl.widget_center_target(type_id, st)
    else:
        base_x, base_y = dl.widget_target(type_id, st)
    live = [w for w in (st or {}).get('windows', []) + (st or {}).get('pinned', [])
            if isinstance(w, dict) and w.get('position') and w.get('size')]

    def overlap(x, y):
        total = 0.0
        for w in live:
            ox, oy = w['position'][0], w['position'][1]
            ow, oh = w['size'][0], w['size'][1]
            dx = max(0.0, min(x + width / 2, ox + ow / 2) - max(x - width / 2, ox - ow / 2))
            dy = max(0.0, min(y + height / 2, oy + oh / 2) - max(y - height / 2, oy - oh / 2))
            total += dx * dy
        return total

    step_x, step_y = width + 18, height + 18
    offsets = [(0, 0), (step_x, 0), (-step_x, 0), (0, step_y), (0, -step_y),
               (step_x, step_y), (step_x, -step_y), (-step_x, step_y), (-step_x, -step_y),
               (2 * step_x, 0), (-2 * step_x, 0)]
    best = None
    for dx, dy in offsets:
        x, y = base_x + dx, base_y + dy
        area = overlap(x, y)
        if area <= 0:
            return round(x), round(y)
        if best is None or area < best[0]:
            best = (area, x, y)
    return round(best[1]), round(best[2])


def _size_env(manifest: dict | None, size_name: str):
    dimensions = wg.intrinsic_size(manifest, size_name)
    if not dimensions:
        return None, None
    return {'name': size_name, 'width': dimensions[0], 'height': dimensions[1]}, dimensions


def _launch_copy(copy: dict, manifest: dict, *, relaunch: bool):
    """Start (or restart) one built-in copy with its saved size, settings and place."""
    type_id, app_id = copy['type'], copy['id']
    if type_id not in dl.WIDGET_NAMES or type_id in wg.NON_COPY:
        return False, f'{type_id} cannot be copied'
    if not (ROOT / 'widgets' / widget_script(type_id)).is_file():
        return False, f'widget script missing: {type_id}'
    if not dl.ipc_socket():
        return False, 'canvas IPC unavailable'
    if relaunch:
        old = dl.window_by_app(app_id, dl.state() or {})
        if old:
            dl.close_window(old)
            _wait_gone(app_id)
    size_name = copy.get('size') or wg.DEFAULT_SIZE
    size_json, dimensions = _size_env(manifest, size_name)
    pid = _spawn(type_id, app_id=app_id, size=size_json, settings=copy.get('settings') or {})
    if not pid:
        return False, f'widget script missing: {type_id}'
    window = _wait_app(app_id)
    if not window:
        log_name = app_id if app_id != f'awm-{type_id}' else type_id
        return False, f'{type_id} did not map — see {_log(log_name)}'
    st = dl.state() or {}
    if dimensions:
        dl.canvas_msg('resize', '--id', str(window['id']), str(dimensions[0]), str(dimensions[1]))
    position = copy.get('position') or _free_spot(type_id, st, dimensions or window.get('size'))
    dl.canvas_msg('move', '--id', str(window['id']), str(int(position[0])), str(int(position[1])))
    copy['position'] = [int(position[0]), int(position[1])]
    dl.remember_widget_position(type_id, position[0], position[1])
    fresh = dl.window_by_app(app_id, dl.state() or st)
    if fresh:
        _raise_widget(fresh['id'])
    return True, (f'{type_id} copy {app_id.rsplit("-", 1)[-1]} '
                 f'{"relaunched" if relaunch else "added"}')


def gallery_sync():
    """Load widgets.json, adopt live widget windows and refresh copy positions."""
    store = wg.load_store()
    st = dl.state() or {}
    changed = wg.adopt_live(store, st)
    changed = wg.sync_store_positions(store, st) or changed
    if changed:
        wg.save_store(store)
    return store


def gallery_add(type_id: str, size=None, settings=None):
    """Add a new copy; returns (ok, message, copy id)."""
    if type_id in wg.NON_COPY:
        return False, f'{type_id} is an overlay and cannot be copied', None
    manifest = _manifest_for(type_id)
    if not manifest:
        return False, f'unknown widget: {type_id}', None
    store = wg.load_store()
    st = dl.state() or {}
    wg.adopt_live(store, st)
    wg.sync_store_positions(store, st)
    copy = wg.add_copy(store, type_id, size, settings, manifest=manifest)
    wg.save_store(store)
    if type_id not in dl.WIDGET_NAMES:
        return True, f'Added copy {copy["id"]} (saved; user widgets need approval to start)', copy['id']
    ok, message = _launch_copy(copy, manifest, relaunch=False)
    wg.save_store(store)
    return ok, message, copy['id']


def gallery_apply(copy_id: str, size=None, settings=None):
    """Save one copy's size/settings and relaunch only that copy."""
    store = wg.load_store()
    st = dl.state() or {}
    wg.sync_store_positions(store, st)
    copy = wg.copy_by_id(store, copy_id)
    if copy is None:
        return False, f'copy not found: {copy_id}', None
    manifest = _manifest_for(copy['type'])
    if not manifest:
        return False, f'unknown widget: {copy["type"]}', copy_id
    if wg.update_copy(store, copy_id, size=size, settings=settings, manifest=manifest) is None:
        return False, f'size not available: {size}', copy_id
    copy = wg.copy_by_id(store, copy_id)
    wg.save_store(store)
    if copy['type'] not in dl.WIDGET_NAMES:
        return True, f'Saved settings for {copy_id} (user widgets need approval to start)', copy_id
    ok, message = _launch_copy(copy, manifest, relaunch=True)
    wg.save_store(store)
    return ok, message, copy_id


def gallery_move_apply():
    """Lock Move widgets: save widgets.json and move every running copy on the canvas."""
    store = wg.load_store()
    st = dl.state() or {}
    moved = 0
    failed = 0
    for copy in store.get('copies', []):
        pos = copy.get('position')
        if not pos:
            continue
        window = dl.window_by_app(copy['id'], st)
        if window:
            ok = dl.canvas_msg('move', '--id', str(window['id']),
                               str(int(pos[0])), str(int(pos[1]))) is not None
            moved += int(ok)
            failed += int(not ok)
            if ok and copy.get('type') in dl.WIDGET_NAMES:
                dl.remember_widget_position(copy['type'], pos[0], pos[1])
    store['moving'] = False
    wg.save_store(store)
    parts = ['Positions saved']
    if moved:
        parts.append(f'{moved} window moved' if moved == 1 else f'{moved} windows moved')
    if failed:
        parts.append(f'{failed} failed')
    return True, ' · '.join(parts), None


def gallery_remove(copy_id: str):
    """Close one copy window and remove it from widgets.json."""
    store = wg.load_store()
    copy = wg.copy_by_id(store, copy_id)
    if copy is None:
        return False, f'copy not found: {copy_id}', None
    closed = False
    if copy['type'] in dl.WIDGET_NAMES:
        st = dl.state() or {}
        window = dl.window_by_app(copy_id, st)
        if window:
            closed = bool(dl.close_window(window))
            _wait_gone(copy_id)
    wg.remove_copy(store, copy_id)
    wg.save_store(store)
    return True, f'Removed {copy_id}' + (' (closed)' if closed else ''), copy_id


WIDGET_TITLES = {
    'procs': 'Processes · what is using CPU and memory',
    'layouts': 'Places and layouts · save a view or your windows',
    'watch': 'Watch · your own status commands',
    'colors': 'Colours · pick from the screen',
    'updates': 'Updates · pending packages',
    'wifi': 'Wi-Fi · networks nearby',
    'bluetooth': 'Bluetooth · headphones and other devices',
    'weather': 'Weather · now and the next five days',
    'cat': 'Cat · Ink, the goo cat from goo-shell',
    'risk': 'Risk calculator · lot size from your stop',
    'power': 'Power · lock, log out, sleep, restart, shut down',
    'clipboard': 'Clipboard · history and favorites',
    'ocr': 'OCR · copy text from screen',
    'pin': 'Pin screenshot · floating reference',
    'shelf': 'File shelf · drag and drop',
    'network': 'Network · ping and packet loss',
    'mixer': 'Mixer · per-app audio',
    'services': 'Services · systemd and Docker',
    'quick': 'Quick controls · volume, mic, brightness',
    'media': 'Media · Spotify and playback',
    'jump': 'Window Jump · overview and previews',
    'mission': 'Mission Control · all windows with previews',
    'settings': 'Settings · canvas, widgets and scratchpads',
    'radar': 'Window radar · search and jump',
    'thermal': 'Thermals · GPU, VRAM, CPU, battery',
    'calendar': 'Calendar · days until a date', 'calc': 'Calculator · arithmetic and percentages',
    'stopwatch': 'Stopwatch · lap splits', 'world': 'World clocks · compare times',
    'clock': 'Clock and date · canvas card', 'sessions': 'Market sessions', 'sysmon': 'System monitor',
    'focus': 'Focus timer', 'notes': 'Notes', 'todo': 'Todo', 'map': 'Minimap',
}


def is_open(name, st):
    if name in LAYERS:
        return 'awm-' + name in st.get('layers', [])
    if name == 'dock' and 'asciiwm-dock' in st.get('layers', []):
        return True
    if name in OVERLAYS:
        return any(w.get('app_id') == 'asciiwm.' + name for w in st.get('pinned', []))
    return bool(dl.widget_running(name, st))


def picker_rows(st):
    titles = {'gallery': 'Widget gallery · browse and preview widgets',
              'dashboard': 'Dashboard · weather, calendar, notifications and media', **OVERLAYS, **WIDGET_TITLES}
    active = {n for n in titles if is_open(n, st)}
    names = sorted(titles, key=lambda n: n not in active)
    rows = []
    for n in names:
        name, _, about = titles[n].partition(' · ')
        rows.append({'name': name, 'about': about, 'mark': '[x]' if n in active else '[ ]'})
    return names, rows


ANCHOR_SIDES = ('top', 'bottom', 'left', 'right')


def widget_args(args):
    """Read NAME and optional `--anchor SIDE X Y` from open/toggle/restart arguments."""
    name, anchor, i = None, None, 0
    while i < len(args):
        if args[i] == '--anchor':
            if i + 3 >= len(args) or args[i + 1] not in ANCHOR_SIDES:
                raise ValueError('bad anchor')
            try:
                x, y = float(args[i + 2]), float(args[i + 3])
            except ValueError:
                raise ValueError('bad anchor') from None
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError('bad anchor')
            anchor = (args[i + 1], x, y)
            i += 4
        elif name is None:
            name = args[i]
            i += 1
        else:
            raise ValueError('unexpected argument')
    if not name:
        raise ValueError('missing name')
    return name, anchor


def toggle_widget(name, anchor=None):
    if name not in ALL_NAMES:
        print('unknown widget:', name, file=sys.stderr)
        return 2
    if name in OVERLAYS:
        return _overlay(name, 'toggle')
    if name in LAYERS:
        return layer_cmd(name, ['toggle'])
    return close_widget(name) if dl.widget_running(name) else open_widget(name, anchor)


def widget_menu():
    """Pick an index in a fixed list, never interpret free-form picker input."""
    if not in_canvas():
        if not ensure_canvas():
            return 1
        return int(dl.canvas_msg('action', 'exec', str(ROOT/'awmw'), 'pick') is None)
    st = dl.state()
    if not st:
        return 1
    names, rows = picker_rows(st)
    try:
        index = dl.choose('CARDS', rows, 'Open or close a card')
    except (OSError, sp.TimeoutExpired) as exc:
        print('Widget picker:', exc, file=sys.stderr)
        return 1
    return 0 if index is None else toggle_widget(names[index])


def list_widgets() -> int:
    st = dl.state() or {}
    running = {w.get('app_id'): w for w in st.get('windows', []) + st.get('pinned', [])}
    print(f'{"widget":<10} {"state":<16} {"size":<10} note')
    for name in ALL_NAMES:
        app = ('asciiwm.' if name in OVERLAYS else 'awm-') + name
        win = running.get(app, {})
        size = win.get('size') or dl.WIDGET_SIZES.get(name)
        dims = f'{size[0]}x{size[1]}' if size else '—'
        status = '—'
        if is_open(name, st):
            status = 'OPEN'
            if 'id' in win:
                status += f' #{win["id"]}'
            elif name in LAYERS and (pid := dl.read_pid(name)):
                status += f' pid {pid}'
        note = ('layer-shell' if name in (*LAYERS, 'dock') else
                'interactive' if name in dl.INTERACTIVE else 'display')
        print(f'{name:<10} {status:<16} {dims:<10} {OVERLAYS.get(name, note)}')
    return 0


def map_cmd(argv) -> int:
    return layer_cmd('map', argv)


def gallery_cmd(argv) -> int:
    return layer_cmd('gallery', argv)


def layer_cmd(name, argv) -> int:
    sub = argv[0] if argv else 'toggle'
    pid = dl.read_pid(name)
    alive = pid and dl.pid_alive(pid)
    if alive and name in ('jump', 'gallery') and not is_open(name, dl.state() or {}):
        alive = False
    if sub == 'status':
        print(f'{name} running (pid {pid})' if alive else f'{name} off')
        return 0
    if sub in ('off', 'close') or (alive and sub == 'toggle'):
        if not alive:
            print(f'{name} is not running')
            return 0
        try:
            fd = os.pidfd_open(pid)
            try:
                args = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
                if os.fsencode(ROOT/'widgets'/widget_script(name)) not in args[1:3]:
                    print(f'Not our {name} process; refusing to signal it', file=sys.stderr)
                    return 1
                signal.pidfd_send_signal(fd, signal.SIGTERM)
            finally:
                os.close(fd)
        except ProcessLookupError:
            pass
        if dl.read_pid(name) == pid:
            dl.clear_pid(name)
        print(f'{name} off')
        return 0
    if alive:
        print(f'{name} is already on')
        return 0
    return open_widget(name)


def switch(argv) -> int:
    st = dl.state()
    if not st:
        print('canvas is not running', file=sys.stderr)
        return 1
    if argv:
        w = dl.pick_window(' '.join(argv), st)
        if not w:
            print('no matching window', file=sys.stderr)
            return 1
        dl.focus_window(w)
        print(f'focused #{w["id"]} {w.get("app_id")}')
        return 0
    ws = st.get('windows', [])
    if not ws:
        print('no windows to switch to')
        return 1
    if not ensure_canvas():
        print('canvas is not available', file=sys.stderr)
        return 1
    rows = []
    for w in sorted(ws, key=lambda q: ((q.get('app_id') or '').lower(), q.get('title') or '')):
        title = (w.get('title') or '').replace('\t', ' ').replace('\n', ' ')
        rows.append(f'{w["id"]}\t{w.get("app_id") or "?"}   {title[:90]}')
    pick = dl.runtime() / 'awm' / 'picker-windows.txt'
    pick.parent.mkdir(parents=True, exist_ok=True)
    pick.write_text('\n'.join(rows) + '\n')
    dl.canvas_msg('action', 'exec', str(ROOT / 'picker.py'), 'windows')
    return 0


def zoom(argv) -> int:
    st = dl.state()
    if not st:
        print('canvas is not running', file=sys.stderr)
        return 1
    cur = dl.zoom(st)
    if not argv:
        print(f'{cur * 100:.0f}%  ({cur:.4f})')
        return 0
    a = argv[0].lower()
    if a == 'fit':
        ws = [w for w in st.get('windows', []) if not w.get('is_widget')]
        cam, z = dl.fit_view(ws or st.get('windows', []), dl.viewport(st), padding=60)
        dl.canvas_msg('camera', str(int(cam[0])), str(int(cam[1])))
        dl.canvas_msg('zoom', f'{z:.4f}')
        print(f'fit {z * 100:.0f}% at {int(cam[0])},{int(cam[1])}')
        return 0
    presets = {'overview': 0.25, 'map': 0.10, 'reset': 1.0}
    if a in presets:
        target = presets[a]
    elif a == 'in':
        target = min(4.0, cur * 1.3)
    elif a == 'out':
        target = max(0.001, cur / 1.3)
    else:
        target = dl.parse_zoom(a, cur)
        if target is None:
            print('usage: awmw zoom [LEVEL|in|out|fit|overview|map|reset]', file=sys.stderr)
            return 2
    dl.canvas_msg('zoom', f'{target:.4f}')
    time.sleep(0.2)
    print(f'{cur * 100:.0f}% -> {target * 100:.0f}%')
    return 0


def palette_theme_rows(awm: str) -> list[tuple[str, str]]:
    """Theme commands for the command palette: the current theme first, then the rest."""
    themes = dl.themes()
    names = [name for name, spec in themes.items() if isinstance(spec, dict)]
    cur = dl.current_theme_name()
    ordered = ([cur] if cur in names else []) + [name for name in names if name != cur]
    rows = []
    for name in ordered:
        spec = themes[name]
        title = spec.get('name') or name
        bits = [f'{dl.theme_mode(spec)} theme', 'terminal']
        if name == cur:
            bits.append('current')
        rows.append((f'{awm} theme {shlex.quote(name)}', f"Theme   {title} · {' · '.join(bits)}"))
    if cur:
        rows.append((f'{awm} theme default', 'Theme   Cyber Noir · default · standard terminal look'))
    else:
        rows.insert(0, (f'{awm} theme default', 'Theme   Cyber Noir · default · terminal · current'))
    rows.append((f'{awm} theme next', 'Theme   Next theme · cycle through the themes'))
    rows.append((f'{awm} theme prev', 'Theme   Previous theme · cycle through the themes'))
    return rows


def palette_layout_rows(awm: str) -> list[tuple[str, str]]:
    """Bar layout commands for the command palette, with the active one marked."""
    cur = dl.bar_layout()
    rows = []
    for key, name in dl.BAR_LAYOUTS.items():
        state = ' · current' if key == cur else ''
        rows.append((f'{awm} bar {key}', f'Bar      {name}{state}'))
    rows.append((f'{awm} bar next', 'Bar      Next layout · cycle the bar layouts'))
    return rows


def palette_rows(awmw: str, awm: str) -> list[tuple[str, str]]:
    """Every row of the command palette: themes first, then bar layouts, widgets, canvas actions and layouts."""
    rows = palette_theme_rows(awm) + palette_layout_rows(awm)
    rows += [
        *((f'{awmw} open {name}', 'Widget   ' + WIDGET_TITLES[name])
          for name in WIDGET_TITLES if name in dl.INTERACTIVE and name not in ('notes', 'todo', 'focus')),
        (f'{awmw} open clock', 'Widget   Clock and date'),
        (f'{awmw} open sessions', 'Widget   Market sessions'),
        (f'{awmw} open sysmon', 'Widget   System monitor'),
        (f'{awmw} open focus', 'Widget   Focus timer'),
        (f'{awmw} open notes', 'Widget   Notes'),
        (f'{awmw} open todo', 'Widget   Todo'),
        (f'{awmw} toggle dashboard', 'Widget   Dashboard · weather, calendar, notifications and media'),
        (f'{awmw} toggle jump', 'Canvas   Window Jump'),
        (f'{awmw} map toggle', 'Canvas   Minimap'),
        (f'{awmw} gallery', 'Widgets  Widget gallery'),
        (f'{awmw} zoom overview', 'Canvas   Overview 25%'),
        (f'{awmw} zoom fit', 'Canvas   Fit every window'),
        (f'{awmw} zoom reset', 'Canvas   Zoom 100%'),
        (f'{awmw} switch', 'Canvas   Switch window'),
    ]
    for s in dl.list_scenes():
        name = Path(s['_path']).stem
        rows.append((f'{awmw} scene {shlex.quote(name)}', f'Layout   Load {name}'))
    return rows


def palette(argv) -> int:
    if not ensure_canvas():
        print('canvas is not available', file=sys.stderr)
        return 1
    rows = palette_rows(str(ROOT / 'awmw'), str(ROOT / 'awm'))
    pick = dl.runtime() / 'awm' / 'picker-palette.txt'
    pick.parent.mkdir(parents=True, exist_ok=True)
    pick.write_text('\n'.join(f'{cmd}\t{label}' for cmd, label in rows) + '\n')
    dl.canvas_msg('action', 'exec', str(ROOT / 'picker.py'), 'palette')
    return 0


def scene(argv) -> int:
    name = argv[0] if argv else ''
    if not name:
        print('usage: awmw scene NAME  (loads a saved layout)')
        return 2
    awm = ROOT / 'awm'
    if not awm.is_file():
        print('awm CLI not installed', file=sys.stderr)
        return 1
    return sp.run([str(awm), 'layout', 'load', name]).returncode


def note(argv) -> int:
    if not argv or argv[0] in ('open', 'show'):
        return open_widget('notes')
    if argv[0] == '--list':
        notes = dl.load_notes()
        if not notes:
            print('no notes yet — awmw note "text"')
            return 0
        for i, n in enumerate(notes, 1):
            when = time.strftime('%m-%d %H:%M', time.localtime(n.get('updated', 0)))
            print(f'{i:>3}  {when}  {n.get("title") or "Untitled"}')
        return 0
    if argv[0] in ('--delete', 'rm') and len(argv) > 1:
        notes = dl.load_notes()
        try:
            idx = int(argv[1]) - 1
        except ValueError:
            print('usage: awmw note --delete N', file=sys.stderr)
            return 2
        if not 0 <= idx < len(notes):
            print('no such note', file=sys.stderr)
            return 1
        gone = notes.pop(idx)
        dl.save_notes(notes)
        print(f'deleted {gone.get("title") or "note"}')
        return 0
    text = ' '.join(argv).strip()
    if not text:
        print('usage: awmw note "text" | awmw note --list', file=sys.stderr)
        return 2
    n = dl.add_note(text)
    print(f'note saved: {n["title"]}')
    st = dl.state() or {}
    w = dl.widget_running('notes', st)
    if w:
        dl.focus_window(w)
    else:
        open_widget('notes')
    return 0


def todo(argv) -> int:
    if not argv:
        return open_widget('todo')
    sub = argv[0]
    items = dl.load_todo()
    if sub in ('open', 'show'):
        return open_widget('todo')
    if sub == 'list':
        if not items:
            print('nothing on the list — awmw todo add "text"')
            return 0
        for i, it in enumerate(items, 1):
            mark = 'x' if it.get('done') else ' '
            print(f'[{mark}] {i:>3}  {it.get("text")}')
        done = sum(1 for it in items if it.get('done'))
        print(f'{done}/{len(items)} done')
        return 0
    if sub == 'add':
        text = ' '.join(argv[1:]).strip()
        if not text:
            print('usage: awmw todo add "text"', file=sys.stderr)
            return 2
        dl.add_todo(text)
        print(f'added: {text}')
        return 0
    if sub in ('done', 'undone', 'rm') and len(argv) > 1:
        try:
            idx = int(argv[1]) - 1
        except ValueError:
            print(f'usage: awmw todo {sub} N', file=sys.stderr)
            return 2
        if not 0 <= idx < len(items):
            print('no such item', file=sys.stderr)
            return 1
        if sub == 'rm':
            gone = items.pop(idx)
            print(f'removed: {gone.get("text")}')
        else:
            items[idx]['done'] = sub == 'done'
            print(('done: ' if sub == 'done' else 'reopened: ') + str(items[idx].get('text')))
        dl.save_todo(items)
        return 0
    if sub == 'clear':
        keep = [it for it in items if not it.get('done')]
        dl.save_todo(keep)
        print(f'cleared {len(items) - len(keep)} completed items')
        return 0
    print('usage: awmw todo [list|add TEXT|done N|undone N|rm N|clear|open]', file=sys.stderr)
    return 2


def windows(argv) -> int:
    st = dl.state()
    if not st:
        print('canvas is not running', file=sys.stderr)
        return 1
    if '--json' in argv:
        print(json.dumps(st.get('windows', []), indent=1))
        return 0
    ws = st.get('windows', [])
    if not ws:
        print('no windows on the canvas')
        return 0
    print(f'{"id":>3}  {"app":<26} {"size":>11}  {"pos":>15}  flags')
    for w in ws:
        flags = []
        if w.get('is_focused'):
            flags.append('focused')
        if w.get('is_widget'):
            flags.append('widget')
        if w.get('suspended'):
            flags.append('suspended')
        x, y = w.get('position', [0, 0])
        cw, ch = w.get('size', [0, 0])
        print(f'{w["id"]:>3}  {(w.get("app_id") or "")[:26]:<26} {cw:>5.0f}x{ch:<5.0f}  '
              f'{x:>7.0f},{y:<7.0f}  {", ".join(flags)}')
        if w.get('title'):
            print(f'     {DIM}{w["title"][:72]}{OFF}')
    return 0


def completions(argv) -> int:
    shell = argv[0] if argv else 'bash'
    cmds = ('open close restart toggle pick list map gallery note todo switch zoom palette scene windows completions')
    names = ' '.join(ALL_NAMES)
    if shell == 'bash':
        print(f'''_awmw() {{
    local cur prev
    cur="${{COMP_WORDS[COMP_CWORD]}}"
    prev="${{COMP_WORDS[COMP_CWORD-1]}}"
    case "$prev" in
        open|close|restart|toggle) COMPREPLY=($(compgen -W "{names}" -- "$cur")); return ;;
        map|gallery) COMPREPLY=($(compgen -W "on off toggle status" -- "$cur")); return ;;
        todo) COMPREPLY=($(compgen -W "list add done undone rm clear open" -- "$cur")); return ;;
        zoom) COMPREPLY=($(compgen -W "in out fit overview map reset 25% 10% 50% 100%" -- "$cur")); return ;;
    esac
    COMPREPLY=($(compgen -W "{cmds}" -- "$cur"))
}}
complete -F _awmw awmw''')
        return 0
    if shell == 'zsh':
        print(f'''#compdef awmw
_awmw() {{
    local -a cmds
    cmds=({cmds})
    _arguments '1:command:({cmds})' '*::arg:->args'
    case $words[2] in
        open|close|restart|toggle) _values widget {names} ;;
        map|gallery) _values action on off toggle status ;;
    esac
}}
_awmw "$@"''')
        return 0
    if shell == 'fish':
        for c in cmds.split():
            print(f'complete -c awmw -n "__fish_use_subcommand" -a {c}')
        for w in names.split():
            print(f'complete -c awmw -n "__fish_seen_subcommand_from open close restart toggle" -a {w}')
        return 0
    print('usage: awmw completions bash|zsh|fish', file=sys.stderr)
    return 2


HELP = '''awmw — canvas widgets and quick tools

  list                     deployed widgets and whether they run
  pick                     open the widget picker
  toggle NAME [--anchor top|bottom|left|right X Y]   open under a bar button or close one
  open NAME [--anchor top|bottom|left|right X Y]     start or focus a widget on the canvas
  close NAME               close one
  restart NAME             close, then start again
  map [on|off|toggle|status]   layer-shell minimap overlay
  gallery [on|off|toggle|status]   widget gallery overlay
  note ["text"|--list]     save a note (no text: open the notes widget)
  todo [list|add TEXT|done N|undone N|rm N|clear]
  switch [QUERY]           window picker (or focus directly)
  zoom [LEVEL|in|out|fit|overview|map|reset]
  palette                  command palette on the canvas (themes, widgets, actions)
  scene NAME               load a layout saved by `awm layout save`
  windows [--json]         every window with its frame
  completions bash|zsh|fish

widgets: ''' + ', '.join(ALL_NAMES) + '''
'''


def main(argv) -> int:
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(HELP)
        return 0 if argv else 2
    cmd, args = argv[0], argv[1:]
    if cmd == 'pick':
        return widget_menu()
    if cmd == 'toggle':
        try:
            name, anchor = widget_args(args)
        except ValueError:
            print('usage: awmw toggle NAME [--anchor top|bottom|left|right X Y]', file=sys.stderr)
            return 2
        return toggle_widget(name, anchor)
    if cmd == 'open':
        try:
            name, anchor = widget_args(args)
        except ValueError:
            print('usage: awmw open NAME [--anchor top|bottom|left|right X Y]', file=sys.stderr)
            return 2
        return open_widget(name, anchor)
    if cmd == 'close':
        return close_widget(args[0]) if args else 2
    if cmd == 'restart':
        try:
            name, anchor = widget_args(args)
        except ValueError:
            return 2
        close_widget(name)
        time.sleep(0.4)
        return open_widget(name, anchor)
    if cmd == 'list':
        return list_widgets()
    if cmd == 'map':
        return map_cmd(args)
    if cmd == 'gallery':
        return gallery_cmd(args)
    if cmd == 'note':
        return note(args)
    if cmd == 'todo':
        return todo(args)
    if cmd == 'switch':
        return switch(args)
    if cmd == 'zoom':
        return zoom(args)
    if cmd == 'palette':
        return palette(args)
    if cmd == 'scene':
        return scene(args)
    if cmd == 'windows':
        return windows(args)
    if cmd == 'completions':
        return completions(args)
    print(HELP)
    return 2
