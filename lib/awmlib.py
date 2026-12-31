#!/usr/bin/python3
"""Shared plumbing for the AsciiWm canvas: IPC, geometry, scenes, notes, todo.

Imported by ``awm`` (the CLI) and by every canvas widget. Standard library
only at import time so layout code stays unit-testable without GTK; GTK lives
in ``widgets/kit.py``.
"""
from __future__ import annotations

import json
import math
import os
import re
import socket as pysocket
import struct
import subprocess as sp
import sys
import tempfile
import time
import tomllib
from pathlib import Path

HOME = Path.home()
UNIT = 'asciiwm.service'
SCENE_VERSION = 1
WIDGET_NAMES = ('clock', 'sessions', 'sysmon', 'focus', 'notes', 'todo', 'map', 'jump', 'mission', 'settings', 'clipboard', 'ocr', 'pin', 'shelf', 'network', 'mixer', 'services', 'quick', 'media', 'radar', 'thermal', 'calendar', 'calc', 'stopwatch', 'world', 'procs', 'layouts', 'watch', 'colors', 'updates', 'wifi', 'bluetooth', 'weather', 'risk', 'power', 'cat')
WIDGET_SCRIPTS = {n: ('month.py' if n == 'calendar' else 'jump.py' if n == 'mission' else f'{n}.py') for n in WIDGET_NAMES}
INTERACTIVE = ('focus', 'notes', 'todo', 'clipboard', 'ocr', 'pin', 'shelf', 'network', 'mixer', 'services', 'quick', 'media', 'radar', 'thermal', 'calendar', 'calc', 'stopwatch', 'world', 'procs', 'layouts', 'watch', 'colors', 'updates', 'wifi', 'bluetooth', 'weather', 'risk', 'power', 'cat')
CARDS = tuple(n for n in INTERACTIVE if n not in ('focus', 'notes', 'todo'))

WIDGET_SIZES = {
    'clock': (286, 214),
    'sessions': (330, 300),
    'sysmon': (320, 312),
    'focus': (320, 360),
    'notes': (640, 430),
    'todo': (350, 420),
    'map': (340, 236),
    'jump': (880, 580),
    'mission': (1200, 700),
    'settings': (300, 420),
    'calendar': (374, 388),
    'calc': (314, 400),
    'stopwatch': (348, 360),
    'world': (334, 350),
    'clipboard': (384, 560), 'ocr': (380, 340), 'pin': (390, 328),
    'shelf': (380, 374), 'network': (378, 324),
    'mixer': (386, 376), 'services': (390, 410),
    'quick': (344, 320), 'media': (414, 416),
    'radar': (370, 392), 'thermal': (358, 374),
    'procs': (392, 440), 'layouts': (360, 420), 'watch': (600, 400),
    'colors': (340, 372), 'updates': (408, 440),
    'wifi': (372, 440), 'bluetooth': (352, 372), 'weather': (408, 432), 'risk': (352, 440),
    'power': (300, 292), 'cat': (500, 416),
}


def root() -> Path:
    here = Path(__file__).resolve().parent
    if (here / '.standalone').is_file():
        return here
    return Path(os.environ.get('AWM_ROOT', HOME / '.local/share/asciiwm-hypr'))


def runtime() -> Path:
    p = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))
    return p


def state_home() -> Path:
    return Path(os.environ.get('XDG_STATE_HOME', HOME / '.local/state'))


def awm_state() -> Path:
    p = state_home() / 'awm'
    p.mkdir(parents=True, exist_ok=True)
    return p


def pictures_dir() -> Path:
    """Respect XDG_PICTURES_DIR; fall back to ~/Pictures."""
    cfg = HOME / '.config/user-dirs.dirs'
    try:
        for line in cfg.read_text().splitlines():
            m = re.match(r'\s*XDG_PICTURES_DIR="(.*)"', line)
            if m:
                return Path(os.path.expandvars(m.group(1)))
    except OSError:
        pass
    return HOME / 'Pictures'


def _run(*cmd, timeout=6, env=None):
    """Never raises: a program that is not installed reads as exit 127, one that takes too long as 124."""
    try:
        return sp.run([str(c) for c in cmd], capture_output=True, text=True,
                      timeout=timeout, env=env, check=False)
    except sp.TimeoutExpired as exc:
        return sp.CompletedProcess(cmd, 124, '', str(exc))
    except OSError as exc:
        return sp.CompletedProcess(cmd, 127, '', str(exc))


def unit_prop(prop: str) -> str:
    if (root()/'.standalone').is_file():
        sock = ipc_socket()
        return {'ActiveState': 'active' if sock else 'inactive', 'MainPID': str(_peer_pid(Path(sock))) if sock else '0'}.get(prop, '')
    return _run('systemctl', '--user', 'show', UNIT, '-p', prop, '--value').stdout.strip()


def unit_active() -> bool:
    return unit_prop('ActiveState') == 'active'


def unit_pid() -> int:
    pid = unit_prop('MainPID')
    return int(pid) if pid.isdigit() else 0


def _peer_pid(path: Path) -> int:
    with pysocket.socket(pysocket.AF_UNIX, pysocket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        s.connect(str(path))
        return struct.unpack('3i', s.getsockopt(pysocket.SOL_SOCKET,
                                                pysocket.SO_PEERCRED, 12))[0]


def _exe(pid: int) -> Path | None:
    """Executable of a live process; an upgraded binary reads as '... (deleted)'."""
    try:
        exe = os.readlink(f'/proc/{pid}/exe')
    except OSError:
        return None
    if exe.endswith(' (deleted)'):
        exe = exe[:-10]
    return Path(exe).resolve()


_socket_cache = None


def ipc_socket(refresh: bool = False) -> str | None:
    """The canvas IPC socket, matched to the service MainPID (not guessed)."""
    global _socket_cache
    if _socket_cache and not refresh and Path(_socket_cache).is_socket():
        return _socket_cache
    d = runtime() / 'asciiwm'
    if not d.is_dir():
        return None
    cands = [s for s in d.glob('ipc-*.sock') if s.is_socket()]
    if (root()/'.standalone').is_file():
        matches = []
        for candidate in cands:
            try:
                pid = _peer_pid(candidate)
                if (candidate.stat().st_uid == os.getuid()
                        and _exe(pid) == (root()/'asciiwm').resolve()):
                    matches.append(candidate)
            except OSError:
                continue
        return str(matches[0]) if len(matches) == 1 else None
    pid = unit_pid()
    if pid:
        for s in cands:
            try:
                if _peer_pid(s) == pid:
                    _socket_cache = str(s)
                    return _socket_cache
            except OSError:
                continue
        return None
    ours = [s for s in cands if s.stat().st_uid == os.getuid()]
    if len(ours) == 1:
        _socket_cache = str(ours[0])
        return _socket_cache
    return None


def display_name() -> str | None:
    s = ipc_socket()
    if not s:
        return None
    m = re.search(r'ipc-(wayland-[^.]+)\.sock$', s)
    return m.group(1) if m else None


def canvas_env() -> dict:
    e = dict(os.environ)
    e.setdefault('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
    return e


def is_session(pid: int | None = None) -> bool:
    """Is AsciiWm the window manager of this login, not a window on another desktop?"""
    try:
        sock = ipc_socket() if pid is None else None
        pid = pid or (_peer_pid(Path(sock)) if sock else 0)
        return bool(pid) and b'--backend\0udev\0' in Path(f'/proc/{pid}/cmdline').read_bytes()
    except OSError:
        return False


_mod_cache = None


def mod_name() -> str:
    """The key that starts every shortcut, asked from the running compositor: Alt or Super."""
    global _mod_cache
    if _mod_cache:
        return _mod_cache
    reply = (canvas_json('bindings') or {}).get('Ok') or {}
    key = (reply.get('Bindings') or {}).get('mod_key')
    if key:
        _mod_cache = key.capitalize()
        return _mod_cache
    try:
        key = tomllib.loads((root()/'config.toml').read_text()).get('mod_key')
    except (OSError, ValueError):
        key = None
    return str(key or 'alt').capitalize()


def keys(text: str) -> str:
    """Shortcuts in a text are written with Alt; say the key that works here."""
    return re.sub(r'\bAlt\b', mod_name(), text)


def canvas_msg(*args, timeout=5) -> str | None:
    """Send one IPC command; returns stdout on success, None on failure."""
    sock = ipc_socket()
    if not sock or not (root() / 'asciiwm').is_file():
        return None
    e = canvas_env()
    e['ASCIIWM_SOCKET'] = sock
    r = _run(root() / 'asciiwm', 'msg', *args, timeout=timeout, env=e)
    return r.stdout if r.returncode == 0 else None


def canvas_json(*args, timeout=5):
    out = canvas_msg('--json', *args, timeout=timeout)
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def state() -> dict | None:
    """Ask the canvas for its state on the socket, without starting a program."""
    sock = ipc_socket()
    if sock:
        try:
            with pysocket.socket(pysocket.AF_UNIX, pysocket.SOCK_STREAM) as s:
                s.settimeout(2)
                s.connect(sock)
                s.sendall(b'"State"\n')
                with s.makefile('rb') as lines:
                    reply = json.loads(lines.readline())
            if isinstance(reply, dict) and 'Ok' in reply:
                return reply['Ok'].get('State')
            return None
        except (OSError, ValueError, TypeError):
            pass
    reply = canvas_json('state')
    if not reply or 'Ok' not in reply:
        return None
    return reply['Ok'].get('State')


def windows(st: dict | None = None) -> list[dict]:
    st = st or state() or {}
    return [w for w in st.get('windows', []) if w.get('position') and w.get('size')]


def all_windows(st: dict | None = None) -> list[dict]:
    """Canvas windows plus fullscreen windows, in the same shape."""
    st = st or state() or {}
    out = list(st.get('windows', []) or [])
    seen = {str(w.get('id')) for w in out if w.get('id') is not None}
    for f in st.get('fullscreen', []) or []:
        if not isinstance(f, dict) or f.get('id') is None or str(f.get('id')) in seen:
            continue
        if 'position' not in f or 'size' not in f:
            continue
        item = dict(f)
        item['is_fullscreen'] = True
        item['is_widget'] = False
        item['suspended'] = False
        item['mode'] = 'Normal'
        out.append(item)
    return out


def viewport(st: dict | None = None) -> tuple[float, float]:
    st = st or state() or {}
    outs = st.get('outputs') or []
    active = next((o for o in outs if o.get('active')), outs[0] if outs else {})
    size = active.get('size') or [1920, 1036]
    return float(size[0]), float(size[1])


def camera(st: dict | None = None) -> tuple[float, float]:
    st = st or state() or {}
    c = st.get('camera') or [0.0, 0.0]
    return float(c[0]), float(c[1])


def zoom(st: dict | None = None) -> float:
    st = st or state() or {}
    try:
        return float(st.get('zoom') or 1.0)
    except (TypeError, ValueError):
        return 1.0


def parse_zoom(arg: str, cur: float = 1.0) -> float | None:
    """Parse a zoom level the user typed: 25%, 0.25, 25 -> 0.25.

    Returns None when it is not a number. Clamped to the compositor's range so
    a typo like 5000 cannot wedge the view at an unusable scale.
    """
    a = str(arg).strip().lower()
    if a.endswith('%'):
        a = a[:-1]
    try:
        v = float(a)
    except (TypeError, ValueError):
        return None
    if v > 1.0:
        v /= 100.0
    return min(4.0, max(0.001, v))


def msg_ok(*args) -> bool:
    return canvas_msg(*args) is not None


def focus_window(w) -> bool:
    if isinstance(w, dict):
        return msg_ok('focus', '--id', str(w['id']))
    return msg_ok('focus', '--id', str(w))


def _ipc_reply(payload: dict, timeout: float = 0.5):
    sock = ipc_socket()
    if not sock:
        return None
    try:
        with pysocket.socket(pysocket.AF_UNIX, pysocket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(sock)
            s.sendall((json.dumps(payload) + '\n').encode())
            with s.makefile('rb') as lines:
                reply = json.loads(lines.readline())
        return reply if isinstance(reply, dict) and 'Ok' in reply else None
    except (OSError, ValueError, TypeError):
        return None


def _ipc_request(payload: dict, timeout: float = 0.5) -> bool:
    return _ipc_reply(payload, timeout) is not None


def restore_animation(w, to, animate: bool = True):
    """Move a minimized window back, focus it and play its kept picture on the way."""
    wid = w.get('id') if isinstance(w, dict) else w
    try:
        wid = int(wid)
        point = [round(float(to[0])), round(float(to[1]))]
    except (TypeError, ValueError, IndexError):
        return None
    return _ipc_reply({'RestoreAnimation': {
        'window': wid, 'to': point, 'animate': bool(animate)}})


def minimize_animation(w, to=None) -> bool:
    """Ask the canvas to play the close style, and to move the window to `to`."""
    wid = w.get('id') if isinstance(w, dict) else w
    try:
        wid = int(wid)
        payload = {'window': wid}
        if to is not None:
            payload['to'] = [round(float(to[0])), round(float(to[1]))]
    except (TypeError, ValueError, IndexError):
        return False
    return _ipc_request({'MinimizeAnimation': payload}, timeout=1.0)


def close_window(w) -> bool:
    if isinstance(w, dict):
        return msg_ok('close', '--id', str(w['id']))
    return msg_ok('close', '--id', str(w))


def _score(pattern: str, w: dict) -> int:
    p = pattern.lower().strip()
    app = (w.get('app_id') or '').lower()
    title = (w.get('title') or '').lower()
    if p == str(w.get('id')):
        return 1000
    if p == app:
        return 900
    if p and p in app:
        return 700 - app.index(p)
    if p and p in title:
        return 500 - title.index(p)
    it = iter(app)
    if p and all(ch in it for ch in p):
        return 300
    return 0


def pick_window(pattern: str, st: dict | None = None) -> dict | None:
    ws = windows(st)
    ranked = sorted((( _score(pattern, w), w) for w in ws), key=lambda x: -x[0])
    return ranked[0][1] if ranked and ranked[0][0] > 0 else None


def bbox(ws: list[dict]) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) in canvas coords (Y-up) for window frames."""
    xs, ys = [], []
    for w in ws:
        x, y = w['position']
        cw, ch = w['size']
        xs += [x - cw / 2, x + cw / 2]
        ys += [y - ch / 2, y + ch / 2]
    if not xs:
        return (0.0, 0.0, 0.0, 0.0)
    return (min(xs), min(ys), max(xs), max(ys))


def fit_view(ws: list[dict], viewport_size: tuple[float, float],
             padding: float = 80.0, max_zoom: float = 1.0,
             min_zoom: float = 0.03) -> tuple[tuple[float, float], float]:
    """Camera and zoom that frame every window, keeping a margin."""
    x0, y0, x1, y1 = bbox(ws)
    bw, bh = max(1.0, x1 - x0), max(1.0, y1 - y0)
    vw, vh = viewport_size
    z = min(max_zoom, (vw - 2 * padding) / bw, (vh - 2 * padding) / bh)
    z = max(min_zoom, z)
    return ((x0 + x1) / 2, (y0 + y1) / 2), z


def _sort_key(w: dict, mode: str):
    if mode == 'app':
        return ((w.get('app_id') or '').lower(), w.get('title') or '')
    if mode == 'title':
        return ((w.get('title') or '').lower(), w.get('app_id') or '')
    x, y = w['position']
    return (-round(y / 10), round(x / 10), w.get('app_id') or '')


def arrange(ws: list[dict], mode: str = 'grid', gap: float = 48.0,
            center: tuple[float, float] = (0.0, 0.0),
            sort: str = 'position') -> tuple[list[tuple[dict, float, float]],
                                             tuple[float, float, float, float]]:
    """Lay windows out without overlap; returns [(window, x, y)] and the bbox.

    Positions are frame centers in canvas coords (Y-up). ``grid`` uses a
    near-square matrix, ``row`` one horizontal line, ``column`` one vertical.
    Column widths and row heights come from the largest frame, so mixed window
    sizes never overlap.
    """
    if mode not in ('grid', 'row', 'column'):
        raise ValueError(f'unknown arrange mode: {mode}')
    items = [w for w in ws if w.get('position') and w.get('size')]
    items.sort(key=lambda w: _sort_key(w, sort))
    n = len(items)
    if not n:
        return [], (0.0, 0.0, 0.0, 0.0)
    if mode == 'row':
        cols, rows = n, 1
    elif mode == 'column':
        cols, rows = 1, n
    else:
        cols = math.ceil(math.sqrt(n))
        rows = math.ceil(n / cols)

    col_w = [0.0] * cols
    row_h = [0.0] * rows
    for i, w in enumerate(items):
        r, c = divmod(i, cols)
        col_w[c] = max(col_w[c], float(w['size'][0]))
        row_h[r] = max(row_h[r], float(w['size'][1]))

    total_w = sum(col_w) + gap * (cols - 1)
    total_h = sum(row_h) + gap * (rows - 1)
    left = center[0] - total_w / 2
    top = center[1] + total_h / 2
    placed = []
    for i, w in enumerate(items):
        r, c = divmod(i, cols)
        cx = left + sum(col_w[:c]) + gap * c + col_w[c] / 2
        cy = top - (sum(row_h[:r]) + gap * r + row_h[r] / 2)
        placed.append((w, cx, cy))
    return placed, (left, top - total_h, left + total_w, top)


def map_transform(rect: tuple[float, float, float, float],
                  world: tuple[float, float, float, float],
                  pad: float = 8.0) -> tuple[float, float, float]:
    """Return (scale, off_x, off_y) mapping world (Y-up) into rect (Y-down)."""
    rx, ry, rw, rh = rect
    x0, y0, x1, y1 = world
    ww, wh = max(1.0, x1 - x0), max(1.0, y1 - y0)
    s = min((rw - 2 * pad) / ww, (rh - 2 * pad) / wh)
    s = max(s, 1e-9)
    ox = rx + rw / 2 - (x0 + x1) / 2 * s
    oy = ry + rh / 2 + (y0 + y1) / 2 * s
    return s, ox, oy


def world_to_map(x: float, y: float, t: tuple[float, float, float]) -> tuple[float, float]:
    s, ox, oy = t
    return ox + x * s, oy - y * s


def map_to_world(mx: float, my: float, t: tuple[float, float, float]) -> tuple[float, float]:
    s, ox, oy = t
    return (mx - ox) / s, (oy - my) / s


TERMINALS = ('foot', 'kitty', 'konsole', 'alacritty', 'wezterm', 'ghostty',
             'gnome-terminal', 'xfce4-terminal', 'xterm')


def installed_terminals() -> list[str]:
    import shutil
    return [name for name in TERMINALS if shutil.which(name)]


def terminal_choice() -> str:
    """The terminal for Super+Enter: the chosen one when installed, else foot, else any."""
    avail = installed_terminals()
    pick = prefs().get('terminal')
    if isinstance(pick, str) and pick in avail:
        return pick
    if 'foot' in avail:
        return 'foot'
    return avail[0] if avail else 'foot'


def terminal_font_size() -> int:
    """Text size for foot, the original terminal (points)."""
    try:
        n = int(prefs().get('terminal_font_size', 12))
    except (TypeError, ValueError):
        n = 12
    return min(32, max(6, n))


def terminal_command(argv: list[str]) -> list[str]:
    """Run argv in the chosen terminal, with the text size for foot."""
    term = terminal_choice()
    if term == 'foot':
        return [term, f'--font=monospace:size={terminal_font_size()}', '-e', *argv]
    if term in ('gnome-terminal',):
        return [term, '--', *argv]
    if term in ('xfce4-terminal',):
        return [term, '-x', *argv]
    if term in ('wezterm',):
        return [term, 'start', '--', *argv]
    return [term, '-e', *argv]


FAVORITE_SHORTCUTS = {
    'alt+return': ('Terminal', ('utilities-terminal', 'org.kde.konsole', 'foot')),
    'alt+e': ('Files', ('system-file-manager', 'org.gnome.Nautilus', 'org.kde.dolphin')),
    'alt+b': ('Browser', ('web-browser', 'firefox')),
    'alt+m': ('Editor', ('accessories-text-editor', 'org.kde.kate')),
    'alt+v': ('Code', ('text-editor', 'visual-studio-code')),
}
BAR_FAVORITES_MAX = 8
DEFAULT_FAVORITES = ('alt+return', 'alt+e', 'alt+b', 'alt+m')
DOCK_PINS_MAX = 24
DEFAULT_DOCK_PINS = ('alt+return', 'alt+e', 'alt+b', 'alt+v', 'alt+m')


def favorite_key_valid(key) -> bool:
    return key in FAVORITE_SHORTCUTS or (isinstance(key, str) and key.startswith('app:') and len(key) > 4)


def dock_pin_valid(key) -> bool:
    """A dock pin is a quick-launch key or a safe desktop application id."""
    if key in FAVORITE_SHORTCUTS:
        return True
    if not isinstance(key, str) or not key.startswith('app:'):
        return False
    ident = key[4:]
    return (ident.endswith('.desktop') and len(ident) <= 255 and not ident.startswith(('.', '-'))
            and '/' not in ident and '\\' not in ident
            and not any(ord(c) < 32 for c in ident))


DOCK_LAYOUT_MAX = 48
DOCK_FOLDER_MAX = 12
DOCK_LAYOUTS_MAX = 20


def _dock_layout_clean(items) -> list:
    """Validate one dock row: pinned apps, folders of apps and separators."""
    out, seen, used_ids = [], set(), set()
    if not isinstance(items, (list, tuple)):
        return out
    for item in items:
        if len(out) >= DOCK_LAYOUT_MAX:
            break
        if isinstance(item, str):
            item = {'type': 'app', 'key': item}
        if not isinstance(item, dict):
            continue
        kind = item.get('type') or item.get('kind') or 'app'
        if kind in ('sep', 'separator'):
            if out and out[-1].get('type') != 'sep':
                out.append({'type': 'sep'})
            continue
        if kind == 'folder':
            raw_name = item.get('name')
            name = raw_name.strip()[:32] if isinstance(raw_name, str) and raw_name.strip() else 'Folder'
            room = DOCK_PINS_MAX - len(seen)
            apps = []
            source = item.get('apps') if isinstance(item.get('apps'), (list, tuple)) else ()
            for key in source:
                if (isinstance(key, str) and dock_pin_valid(key) and key not in seen
                        and key not in apps and len(apps) < min(DOCK_FOLDER_MAX, room)):
                    apps.append(key)
            if len(apps) == 1:
                out.append({'type': 'app', 'key': apps[0]})
                seen.add(apps[0])
            elif len(apps) > 1:
                fid = item.get('id')
                fid = fid.strip()[:24] if isinstance(fid, str) and fid.strip() else ''
                if not fid or fid in used_ids or not re.fullmatch(r'[a-z0-9][a-z0-9-]*', fid):
                    n = 1
                    while f'f{n}' in used_ids:
                        n += 1
                    fid = f'f{n}'
                used_ids.add(fid)
                out.append({'type': 'folder', 'id': fid, 'name': name, 'apps': apps})
                seen.update(apps)
            continue
        key = item.get('key')
        if isinstance(key, str) and dock_pin_valid(key) and key not in seen and len(seen) < DOCK_PINS_MAX:
            out.append({'type': 'app', 'key': key})
            seen.add(key)
    while out and out[0].get('type') == 'sep':
        out.pop(0)
    while out and out[-1].get('type') == 'sep':
        out.pop()
    return out


def dock_layout() -> list[dict]:
    """The dock row in order: pinned apps, folders and separators."""
    raw = prefs().get('dock_layout')
    if not isinstance(raw, list):
        got = prefs().get('dock_pins')
        if not isinstance(got, list):
            got = list(DEFAULT_DOCK_PINS)
        raw = [{'type': 'app', 'key': key} for key in got]
    return _dock_layout_clean(raw)


def set_dock_layout(items) -> list[dict]:
    clean = _dock_layout_clean(items)
    set_pref('dock_layout', clean)
    return clean


def dock_pins() -> list[str]:
    """Application pin keys of the dock, in order (folder apps included)."""
    out = []
    for item in dock_layout():
        if item['type'] == 'app':
            out.append(item['key'])
        elif item['type'] == 'folder':
            out.extend(item['apps'])
    return out[:DOCK_PINS_MAX]


def set_dock_pins(pins) -> list[str]:
    items = []
    seen = set()
    for key in pins if isinstance(pins, (list, tuple)) else ():
        if isinstance(key, str) and dock_pin_valid(key) and key not in seen:
            seen.add(key)
            items.append({'type': 'app', 'key': key})
        if len(items) >= DOCK_PINS_MAX:
            break
    set_dock_layout(items)
    return dock_pins()


def _layout_remove_key(items, key):
    out = []
    for item in items:
        if item['type'] == 'app':
            if item['key'] != key:
                out.append(item)
        elif item['type'] == 'folder':
            apps = [k for k in item['apps'] if k != key]
            if len(apps) == len(item['apps']):
                out.append(item)
            elif len(apps) == 1:
                out.append({'type': 'app', 'key': apps[0]})
            elif apps:
                out.append(dict(item, apps=apps))
    return out


def toggle_dock_pin(key: str) -> list[str]:
    layout = dock_layout()
    if key in dock_pins():
        layout = _layout_remove_key(layout, key)
    elif dock_pin_valid(key) and len(dock_pins()) < DOCK_PINS_MAX:
        layout.append({'type': 'app', 'key': key})
    set_dock_layout(layout)
    return dock_pins()


def move_dock_pin(key: str, delta: int) -> list[str]:
    layout = dock_layout()
    at = next((i for i, item in enumerate(layout) if item['type'] == 'app' and item['key'] == key), None)
    if at is not None:
        step = -1 if int(delta) < 0 else 1
        other = None
        i = at + step
        while 0 <= i < len(layout):
            if layout[i]['type'] == 'app':
                other = i
                break
            i += step
        if other is not None:
            layout[at], layout[other] = layout[other], layout[at]
            set_dock_layout(layout)
    return dock_pins()


def dock_layouts() -> dict:
    """Named dock arrangements saved by the user."""
    got = prefs().get('dock_layouts')
    out = {}
    if not isinstance(got, dict):
        return out
    for name, items in got.items():
        if isinstance(name, str) and name.strip() and isinstance(items, list):
            clean = _dock_layout_clean(items)
            if clean:
                out[name.strip()[:32]] = clean
        if len(out) >= DOCK_LAYOUTS_MAX:
            break
    return out


def save_dock_layout(name: str) -> dict:
    name = name.strip()[:32] if isinstance(name, str) else ''
    data = dock_layouts()
    if name:
        data[name] = dock_layout()
        while len(data) > DOCK_LAYOUTS_MAX:
            data.pop(next(iter(data)))
        set_pref('dock_layouts', data)
    return data


def load_dock_layout(name: str) -> bool:
    data = dock_layouts()
    if not isinstance(name, str) or name not in data:
        return False
    set_dock_layout(data[name])
    return True


def delete_dock_layout(name: str) -> dict:
    data = dock_layouts()
    if isinstance(name, str) and name in data:
        data.pop(name)
        set_pref('dock_layouts', data)
    return data


def notification_counts_path() -> Path:
    return awm_state() / 'notifications.json'


def notification_history_path() -> Path:
    """The dashboard's notification centre, kept apart from the per-app dock counts."""
    return awm_state() / 'notification_history.json'


def notification_counts() -> dict:
    """Waiting notifications per application name, as notices.py last wrote them."""
    got = read_json(notification_counts_path(), {})
    out = {}
    if isinstance(got, dict):
        for name, count in got.items():
            if (isinstance(name, str) and name.strip() and isinstance(count, int)
                    and not isinstance(count, bool) and count > 0):
                out[name.strip().lower()[:64]] = min(count, 999)
    return out


DOCK_HIDE_MODES = ('off', 'auto', 'smart')


def dock_hide_mode() -> str:
    """How the dock hides: 'off', 'auto' (until the pointer reaches the edge) or
    'smart' (only while a window overlaps it)."""
    got = prefs().get('dock_hide_mode')
    if isinstance(got, str) and got in DOCK_HIDE_MODES:
        return got
    return 'auto' if prefs().get('dock_auto_hide', False) is True else 'off'


def set_dock_hide_mode(mode: str) -> str:
    mode = mode if isinstance(mode, str) and mode in DOCK_HIDE_MODES else 'off'
    set_pref('dock_hide_mode', mode)
    set_pref('dock_auto_hide', mode != 'off')
    return mode


def dock_auto_hide() -> bool:
    return dock_hide_mode() != 'off'


def bar_favorites() -> list[str]:
    """Favourite apps on the bar: quick launch keys or desktop app ids."""
    got = prefs().get('favorites')
    if not isinstance(got, list):
        got = list(DEFAULT_FAVORITES)
    out = []
    for key in got:
        if isinstance(key, str) and favorite_key_valid(key) and key not in out:
            out.append(key)
        if len(out) >= BAR_FAVORITES_MAX:
            break
    return out


def toggle_bar_favorite(key: str) -> list[str]:
    """Add or remove one favourite app; keep the chosen order."""
    current = bar_favorites()
    if key in current:
        current.remove(key)
    elif favorite_key_valid(key) and len(current) < BAR_FAVORITES_MAX:
        current.append(key)
    set_pref('favorites', current)
    return current


SCRATCHPADS = {
    'terminal': {'apps': ('foot',), 'cmd': ('foot',)},
    'calc': {'apps': ('gnome-calculator', 'org.gnome.calculator'), 'cmd': ('gnome-calculator',)},
    'files': {'apps': ('dolphin', 'org.kde.dolphin'), 'cmd': ('dolphin',)},
    'notes': {'apps': ('gnome-text-editor', 'org.gnome.texteditor'),
              'cmd': ('gnome-text-editor', '--new-window')},
}


def scratch_path() -> Path:
    return runtime() / 'awm' / 'scratchpads.json'


def scratch_window(name: str, st: dict) -> dict | None:
    """The window this scratchpad opened, never another window of the same app.

    Ids restart with the compositor, so the pid has to match as well."""
    rec = (read_json(scratch_path(), {}) or {}).get(name) or {}
    return next((w for w in st.get('windows', []) if rec.get('pid')
                 and w.get('id') == rec.get('id') and w.get('pid') == rec['pid']), None)


def scratch_save(name: str, w: dict, home=None) -> None:
    data = read_json(scratch_path(), {}) or {}
    data[name] = {'id': w['id'], 'pid': w.get('pid'), 'home': home}
    write_json(scratch_path(), data)


def view_box(st: dict) -> tuple[float, float, float, float]:
    (cx, cy), (vw, vh), z = camera(st), viewport(st), zoom(st)
    return cx - vw / (2 * z), cy - vh / (2 * z), cx + vw / (2 * z), cy + vh / (2 * z)


def in_view(pos, size, st: dict) -> bool:
    """Any part of the frame is on screen."""
    x0, y0, x1, y1 = view_box(st)
    return (pos[0] + size[0] / 2 > x0 and pos[0] - size[0] / 2 < x1 and
            pos[1] + size[1] / 2 > y0 and pos[1] - size[1] / 2 < y1)


def scratch_status(name: str, st: dict) -> str:
    w = scratch_window(name, st)
    return 'closed' if not w else 'open' if in_view(w['position'], w['size'], st) else 'hidden'


def tuck_spot(w: dict, st: dict, home=None) -> tuple[float, float]:
    """Where a scratchpad goes when hidden: its old place if that is off screen,
    else just below everything else, so zoom-to-fit stays meaningful."""
    if home and not in_view(home, w['size'], st):
        return float(home[0]), float(home[1])
    others = [q for q in st.get('windows', []) if q['id'] != w['id'] and not q.get('is_widget')]
    x0, y0, _, _ = bbox(others) if others else view_box(st)
    y0 = min(y0, view_box(st)[1])
    return x0 + w['size'][0] / 2, y0 - 80 - w['size'][1] / 2


def minimized_path() -> Path:
    return awm_state() / 'minimized.json'


def bar_icons_path() -> Path:
    return awm_state() / 'bar-icons.json'


_ANIMATION_SPEED_CACHE: tuple[str, int | None, float] | None = None


def animation_speed() -> float:
    """The compositor's window animation speed: 0 is slowest, 1 turns animations off."""
    global _ANIMATION_SPEED_CACHE
    path = root() / 'config.toml'
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        stamp = None
    name = str(path)
    if _ANIMATION_SPEED_CACHE is not None and _ANIMATION_SPEED_CACHE[:2] == (name, stamp):
        return _ANIMATION_SPEED_CACHE[2]
    try:
        data = tomllib.loads(path.read_text())
        value = float(data.get('effects', {}).get('animation_speed', 0.5))
    except (OSError, ValueError, TypeError):
        value = 0.5
    value = min(1.0, max(0.0, value))
    _ANIMATION_SPEED_CACHE = (name, stamp, value)
    return value


def _minimize_animation_enabled() -> bool:
    return os.environ.get('AWM_MINIMIZE_ANIM', '1') != '0' and animation_speed() < 0.999


def dot_brightness() -> float:
    """Dot-matrix text and icon brightness as a factor (0.4 to 1.4)."""
    try:
        value = float(prefs().get('dot_brightness', 100)) / 100.0
    except (TypeError, ValueError, ZeroDivisionError):
        value = 1.0
    return min(1.4, max(0.4, value))


def screen_rect(win: dict, st: dict) -> tuple[float, float, float, float] | None:
    """A window frame's bounds as screen pixels (X, Y, W, H), top-left origin."""
    if not win.get('position') or not win.get('size'):
        return None
    vw, vh = viewport(st)
    cx, cy = camera(st)
    z = zoom(st)
    x = (win['position'][0] - cx) * z + vw / 2
    y = (cy - win['position'][1]) * z + vh / 2
    w, h = win['size'][0] * z, win['size'][1] * z
    return x - w / 2, y - h / 2, w, h


def bar_icon_target(win: dict, st: dict | None = None) -> tuple[float, float] | None:
    """Where the bar icon of a window is on screen, if the bar wrote its layout."""
    got = read_json(bar_icons_path(), {}) or {}
    if not isinstance(got, dict):
        return None
    by_win = got.get('by_win') if isinstance(got.get('by_win'), dict) else {}
    by_app = got.get('by_app') if isinstance(got.get('by_app'), dict) else {}
    at = by_win.get(str(win.get('id')))
    if not (isinstance(at, list) and len(at) == 2):
        at = by_app.get(win.get('app_id') or '')
    if isinstance(at, list) and len(at) == 2 and all(isinstance(v, (int, float)) for v in at):
        return float(at[0]), float(at[1])
    # A bar without that app icon: aim at the middle of its edge.
    vw, vh = viewport(st)
    side = got.get('side') if isinstance(got.get('side'), str) else bar_side()
    edge = got.get('margin') if isinstance(got.get('margin'), (int, float)) else 8
    size = got.get('height') if isinstance(got.get('height'), (int, float)) else 40
    if side == 'bottom':
        return vw / 2, vh - edge - size / 2
    if side == 'left':
        return edge + size / 2, vh / 2
    if side == 'right':
        return vw - edge - size / 2, vh / 2
    return vw / 2, edge + size / 2


_caches = {}


def _cached_read(name, path, load):
    """Reuse a file read until the file's stat changes."""
    try:
        info = path.stat()
        key = (str(path), info.st_mtime_ns, info.st_ctime_ns, info.st_size, info.st_ino)
    except OSError:
        key = (str(path),)
    hit = _caches.get(name)
    if hit and hit[0] == key:
        return hit[1]
    value = load(path)
    _caches[name] = (key, value)
    return value


def _json_dict(path):
    got = read_json(path, {})
    return got if isinstance(got, dict) else {}


def minimized_map() -> dict:
    return dict(_cached_read('minimized', minimized_path(), _json_dict))


def prune_minimized(st: dict | None = None) -> dict:
    """Drop closed or already-visible windows from minimized.json."""
    st = st or state() or {}
    by_id = {str(w['id']): w for w in all_windows(st) if w.get('id') is not None}
    cur = minimized_map()
    clean = {}
    for k, v in cur.items():
        w = by_id.get(k)
        if not w:
            continue
        # Support both legacy [x, y] and dict {'pos': [x, y], 'maximized': bool}
        pos = v['pos'] if isinstance(v, dict) and isinstance(v.get('pos'), list) else v
        if not (isinstance(pos, list) and len(pos) == 2):
            continue
        if w.get('position') and w.get('size') and in_view(w['position'], w['size'], st):
            continue
        clean[k] = v if isinstance(v, dict) else {'pos': pos, 'maximized': False}
    if clean != cur:
        write_json(minimized_path(), clean)
    return clean


def is_minimized(win: dict, st: dict, saved: dict | None = None) -> bool:
    """True only if win is recorded as minimized AND actually off-screen."""
    saved = minimized_map() if saved is None else saved
    wid_s = str(win.get('id'))
    if wid_s not in saved:
        return False
    if win.get('position') and win.get('size') and in_view(win['position'], win['size'], st):
        return False
    return True


def minimize_window(wid, st: dict | None = None) -> bool:
    """Hide a window off-screen (even if maximized/fullscreen) and remember its position for restore."""
    st = st or state() or {}
    wid_s = str(wid)
    win = next((w for w in all_windows(st) if str(w.get('id')) == wid_s
                and w.get('position') and w.get('size')
                and w['size'][0] > 0 and w['size'][1] > 0), None)
    if not win:
        return False
    saved = prune_minimized(st)
    was_fs = bool(win.get('is_fullscreen'))
    was_max = not was_fs and str(win.get('mode') or '').lower() in ('fit', 'fill', 'maximized')
    saved[wid_s] = {'pos': [round(win['position'][0]), round(win['position'][1])],
                    'maximized': was_max, 'fullscreen': was_fs}
    tx, ty = tuck_spot(win, st)
    ty = min(ty, view_box(st)[1] - win['size'][1] - 6000)
    to = (round(tx), round(ty))
    animate = _minimize_animation_enabled()
    # One request captures the picture, leaves a maximized or fullscreen mode
    # without animating, moves the window off-screen and hides its live window.
    reply = _ipc_reply({'MinimizeWindow': {
        'window': int(wid_s), 'to': [to[0], to[1]], 'animate': bool(animate)}}, timeout=1.0)
    if reply is not None:
        moved = True
    elif was_fs or was_max:
        # Older compositor: leave the mode and move with separate requests.
        if animate:
            minimize_animation(wid_s)
        if not win.get('is_focused'):
            _ipc_request({'Focus': int(wid_s)})
        _ipc_request({'Action': 'toggle-fullscreen' if was_fs else 'maximize-window'})
        moved = _ipc_request({'Move': {'window': int(wid_s), 'to': [to[0], to[1]]}})
        if not moved:
            moved = msg_ok('move', '--id', wid_s, str(to[0]), str(to[1]))
    else:
        # Older compositor, normal window: play the close style and move.
        if animate and minimize_animation(wid_s, to):
            moved = True
        else:
            moved = msg_ok('move', '--id', wid_s, str(to[0]), str(to[1]))
    write_json(minimized_path(), saved)
    return moved


def _window_moved(wid_s: str, pos) -> bool:
    """Check the compositor's state: is the window back at its saved spot? None is unknown."""
    now = state()
    if not isinstance(now, dict):
        return True
    win = next((w for w in now.get('windows', []) if str(w.get('id')) == wid_s), None)
    if not win or not win.get('position'):
        return False
    return abs(win['position'][0] - pos[0]) <= 3 and abs(win['position'][1] - pos[1]) <= 3


def _move_window_back(wid_s: str, pos) -> bool:
    """Move a minimized window to its saved canvas position; retry once on lag."""
    moved = msg_ok('move', '--id', wid_s, str(round(pos[0])), str(round(pos[1])))
    if not moved:
        return False
    if not _window_moved(wid_s, pos):
        time.sleep(0.05)
        moved = msg_ok('move', '--id', wid_s, str(round(pos[0])), str(round(pos[1])))
    return moved


def _restore_modes(wid_s: str, was_max: bool, was_fs: bool, focus: bool = True) -> bool:
    """Focus and restore the fullscreen or maximized mode of a restored window."""
    ok = focus_window(wid_s) if focus else True
    if was_fs:
        msg_ok('action', 'toggle-fullscreen')
    elif was_max:
        msg_ok('action', 'maximize-window')
    return ok


def restore_window(wid=None, st: dict | None = None) -> bool:
    """Bring a minimized window (or the most recently minimized one) back to its saved spot."""
    st = st or state() or {}
    saved = prune_minimized(st)
    if not saved:
        return False
    wid_s = str(wid) if wid is not None else list(saved)[-1]
    entry = saved.get(wid_s)
    if not entry:
        return False
    pos = entry['pos'] if isinstance(entry, dict) else entry
    was_max = bool(entry.get('maximized')) if isinstance(entry, dict) else False
    was_fs = bool(entry.get('fullscreen')) if isinstance(entry, dict) else False
    reply = restore_animation(wid_s, pos, not was_max and not was_fs)
    if reply is not None:
        focused = isinstance(reply.get('Ok'), dict) and 'Focused' in reply['Ok']
        saved.pop(wid_s, None)
        write_json(minimized_path(), saved)
        return _restore_modes(wid_s, was_max, was_fs, focus=not focused)
    # Older compositor: move the window back on its own.
    if not _move_window_back(wid_s, pos):
        return False
    saved.pop(wid_s, None)
    write_json(minimized_path(), saved)
    return _restore_modes(wid_s, was_max, was_fs)



BACKDROPS = {
    'eye': ('awm-vermilion', '#ff8a7a'), 'skull': ('awm-skull', '#ffa45c'), 'ink': ('awm-ink', '#ff7d8f'),
    'matrix': ('awm-matrix', '#6fe88a'), 'torii': ('awm-torii', '#ff7a55'),
    'peaks': ('awm-peaks', '#9fc0ff'), 'knot': ('awm-knot', '#d59bff'),
    'blackhole': ('awm-blackhole', '#ffa060'), 'whale': ('awm-whale', '#7fc4ff'),
    'wheat': ('awm-wheat', '#f2b84b'), 'forest': ('awm-forest', '#ffbe5c'),
    'swarm': ('awm-swarm', '#ff9468'), 'city': ('awm-city', '#b9a1ff'),
    'dragon': ('awm-dragon', '#4fe0a8'), 'kraken': ('awm-kraken', '#ff6f8c'),
    'spider': ('awm-spider', '#ff9f4a'), 'dungeon': ('awm-dungeon', '#e39a62'),
    'lighthouse': ('awm-lighthouse', '#ffe0a0'), 'gears': ('awm-gears', '#e2b04a'),
    'harp': ('awm-harp', '#c98bff'), 'letters': ('awm-letters', '#5fd8d0'),
    'ufo': ('awm-ufo', '#6df0a4'), 'sakura': ('awm-sakura', '#ff9fc4'),
    'owl': ('awm-owl', '#f0a848'), 'astronaut': ('awm-astronaut', '#7fbaff'),
    'tornado': ('awm-tornado', '#b7c98a'), 'fireworks': ('awm-fireworks', '#ff7fd0'),
    'silk': ('awm-silk', '#ff5f78'), 'train': ('awm-train', '#ffc46a'),
    'kaiju': ('awm-kaiju', '#7fe0ff'),
    'bamboo': ('awm-bamboo', '#7fdc6a'),
    'puppet': ('awm-puppet', '#ff6670'),
    'snowglobe': ('awm-snowglobe', '#a9d4ff'),
    'pyramids': ('awm-pyramids', '#f0b860'),
    'dandelion': ('awm-dandelion', '#e8dcc0'),
    'carousel': ('awm-carousel', '#ff7a80'),
    'koi': ('awm-koi', '#ff8f4a'),
    'plasma': ('awm-plasma', '#bd79ff'),
    'frost': ('awm-frost', '#a1ddff'),
    'fox': ('awm-fox', '#ff742a'),
    'pinball': ('awm-pinball', '#ff51ad'),
    'vinyl': ('awm-vinyl', '#ff8a5c'),
    'jelly': ('awm-jelly', '#b385ff'),
    'kaleido': ('awm-kaleido', '#e2af48'),
    'highway': ('awm-highway', '#ff439d'),
    'bloom': ('awm-bloom', '#ff78b0'),
    'castle': ('awm-castle', '#ff8a33'),
    'shrine': ('awm-shrine', '#ff3a26'),
    'titan': ('awm-titan', '#ff7a4a'),
    'wave': ('awm-wave', '#7fb4d8'),
    'phoenix': ('awm-phoenix', '#ffa030'),
    'hourglass': ('awm-hourglass', '#e0a050'),
    'hollow': ('awm-hollow', '#a56bff'),
    'thunder': ('awm-thunder', '#ffd23a'),
    'clash': ('awm-clash', '#5fc8ff'),
    'angler': ('awm-angler', '#5ce6e0'),
    'shark': ('awm-shark', '#7fc4e8'),
    'python': ('awm-python', '#d9a441'),
    'scorpion': ('awm-scorpion', '#f0a860'),
    'crocodile': ('awm-crocodile', '#9fc46a'),
    'eagle': ('awm-eagle', '#ffcf87'),
    'manta': ('awm-manta', '#5fe0e8'),
    'tiger': ('awm-tiger', '#ff8a3a'),
    'terminator': ('awm-terminator', '#ff3b2f'),
    'gengar': ('awm-gengar', '#b388ff'),
    'psyduck': ('awm-psyduck', '#f7c948'),
    'gengar-psyduck': ('awm-gengar-psyduck', '#e0b64a'),
}
STILL_ACCENT = '#86e0d1'

# WebGL backgrounds (lib/backgrounds-web). Their posters live in config/web-backgrounds
# and install as backgrounds/<name>.jpg so the normal wallpaper config drives them.
WEB_PRESETS = {
    'midnight': {'name': 'Midnight Drive', 'accent': '#ff7a85'},
    'sahara': {'name': 'Sahara', 'accent': '#f2b84b'},
    'diamond': {'name': 'Greedy Diamond', 'accent': '#8fd3ff'},
    'starters': {'name': 'Pokemon Starters', 'accent': '#f7c948'},
}


def _web_slider(key, label, default, low, high, step, digits=2, unit='', scale=1, tip=''):
    return {'key': key, 'label': label, 'kind': 'slider', 'default': default, 'min': low,
            'max': high, 'step': step, 'digits': digits, 'unit': unit, 'scale': scale, 'tip': tip}


def _web_select(key, label, default, choices, tip=''):
    return {'key': key, 'label': label, 'kind': 'select', 'default': default,
            'choices': choices, 'tip': tip}


WEB_COMMON_OPTIONS = [
    _web_slider('speed', 'Speed', 1, 0, 2, 0.05, tip='Animation speed'),
    _web_slider('mouseStrength', 'Mouse follow', 1, 0, 1.5, 0.05, tip='How much the scene turns with the pointer'),
    _web_slider('mouseSmoothing', 'Mouse smoothing', 0.14, 0, 0.6, 0.01, 0, 'ms',
                tip='Pointer latency: 0 is instant'),
    _web_slider('resolutionScale', 'Render scale', 0.7, 0.35, 1, 0.05, 0, '%', 100,
                tip='Internal resolution: lower is faster'),
    _web_slider('brightness', 'Brightness', 1, 0.4, 2, 0.05, tip='Post-processing brightness'),
    _web_slider('saturation', 'Saturation', 1, 0, 2, 0.05, tip='Post-processing colour saturation'),
    _web_slider('hue', 'Hue', 0, -180, 180, 5, 0, '°', tip='Rotate colours'),
    _web_slider('vignette', 'Vignette', 0.25, 0, 1, 0.05, tip='Darken the edges'),
]
WEB_BACKGROUND_OPTIONS = {
    'midnight': [
        _web_select('sceneQuality', 'Scene detail', 2,
                    [[1, 'Performance'], [2, 'Balanced'], [3, 'Cinematic']],
                    tip='Rebuilds the scene shader when changed'),
        _web_slider('rain', 'Rain', 1, 0, 1, 0.05, tip='Rain and wet road reflections'),
    ],
    'sahara': [
        _web_slider('walk', 'Camel walk', 0.55, 0, 1, 0.05, tip='Dromedary gait'),
        _web_slider('mist', 'Sand mist', 1, 0, 2, 0.05, tip='Haze over the dunes'),
        _web_slider('galaxy', 'Milky Way', 1, 0, 2.5, 0.05, tip='Night sky brightness'),
        _web_slider('parallax', 'Mouse parallax', 120, 0, 300, 10, 0, tip='Depth shift with the pointer'),
    ],
    'diamond': [
        _web_select('gemBounces', 'Inner bounces', 6, [[2, 'Fast (2)'], [4, 'Medium (4)'], [6, 'Maximum (6)']],
                    tip='Rebuilds the gem shader when changed'),
        _web_select('gemBundles', 'Spectral quality', 2, [[1, 'Standard'], [2, 'High']],
                    tip='Rebuilds the gem shader when changed'),
        _web_slider('gemFire', 'Dispersion fire', 3.5, 1, 6, 0.1, 1, tip='Colour fire inside the gems'),
        _web_slider('gemCaustics', 'Caustics', 1.35, 0, 3, 0.05, tip='Light patterns on the marble'),
        _web_slider('gemGlow', 'Afterglow', 0.1, 0, 0.4, 0.01, tip='Residual glow of the gems'),
    ],
    'starters': [
        _web_slider('activity', 'Wander', 1, 0, 2, 0.05, tip='How often the Pokemon walk around'),
        _web_slider('attackRate', 'Attack rate', 1, 0, 2.5, 0.05, tip='How often they attack the pointer'),
    ],
}
WEB_OPTION_SPECS = {opt['key']: opt for opts in WEB_BACKGROUND_OPTIONS.values() for opt in opts}
WEB_OPTION_SPECS.update({opt['key']: opt for opt in WEB_COMMON_OPTIONS})


def web_bg_config_path() -> Path:
    return awm_state() / 'web-background.json'


def web_bg_config() -> dict:
    got = read_json(web_bg_config_path(), {})
    return got if isinstance(got, dict) else {}


def web_bg_validate(spec: dict, raw):
    default = spec['default']
    if not isinstance(raw, (int, float)) or isinstance(raw, bool):
        return default
    if spec['kind'] == 'select':
        return raw if any(choice == raw for choice, _ in spec['choices']) else default
    value = float(raw)
    if value != value:
        return default
    return min(spec['max'], max(spec['min'], value))


def web_bg_value(key: str):
    """Effective value of one WebGL background option (stored value or shipped default)."""
    spec = WEB_OPTION_SPECS.get(key)
    if not spec:
        return None
    options = web_bg_config().get('options')
    raw = options.get(key) if isinstance(options, dict) else None
    return web_bg_validate(spec, raw)


def web_bg_defaults(preset: str | None = None) -> dict:
    keys = list(WEB_COMMON_OPTIONS) + (list(WEB_BACKGROUND_OPTIONS.get(preset, [])) if preset in WEB_BACKGROUND_OPTIONS
                                       else [o for opts in WEB_BACKGROUND_OPTIONS.values() for o in opts])
    return {opt['key']: opt['default'] for opt in keys}


def web_bg_format(spec: dict, value) -> str:
    if spec['kind'] == 'select':
        return next((label for choice, label in spec['choices'] if choice == value), str(value))
    if spec.get('unit') == 'ms':
        return 'instant' if value <= 0 else f'{round(value * 1000)} ms'
    v = value * spec.get('scale', 1)
    digits = spec.get('digits', 2)
    text = f'{v:.{digits}f}' if digits else f'{round(v)}'
    return text + spec.get('unit', '')


def web_bg_set(key: str, value, preset: str | None = None) -> None:
    spec = WEB_OPTION_SPECS.get(key)
    if not spec:
        return
    cfg = web_bg_config()
    options = cfg.get('options') if isinstance(cfg.get('options'), dict) else {}
    options = dict(options)
    options[key] = web_bg_validate(spec, value)
    cfg['options'] = options
    if preset in WEB_PRESETS:
        cfg['background'] = preset
    write_json(web_bg_config_path(), cfg)


def web_bg_paused() -> bool:
    return bool(web_bg_config().get('paused', False))


def web_bg_set_paused(paused: bool, preset: str | None = None) -> None:
    cfg = web_bg_config()
    cfg['paused'] = bool(paused)
    if preset in WEB_PRESETS:
        cfg['background'] = preset
    write_json(web_bg_config_path(), cfg)


def web_bg_reset(preset: str) -> None:
    cfg = web_bg_config()
    options = cfg.get('options') if isinstance(cfg.get('options'), dict) else {}
    options = dict(options)
    options.update(web_bg_defaults(preset))
    cfg['options'] = options
    cfg['paused'] = False
    if preset in WEB_PRESETS:
        cfg['background'] = preset
    write_json(web_bg_config_path(), cfg)


def web_bg_host_ready() -> bool:
    web = root() / 'backgrounds-web'
    return (web / 'host.py').is_file() and (web / 'clickthrough.so').is_file()


# --- Scène native « starters » : décor + 3 Pokémon (starters.cfg) -----------
STARTERS_DEFAULT_BACKDROP = 'night'
STARTERS_DEFAULT_POKEMON = (1, 4, 7)
STARTERS_DEFAULT_REALSIZE = False
STARTERS_DEFAULT_ATTACK = 70   # fréquence des attaques en % (25..200)
STARTERS_BACKDROPS = [
    ('night', 'Nuit étoilée'),
    ('forest', 'Forêt sombre'),
    ('cave', 'Caverne'),
    ('shore', 'Plage de nuit'),
    ('meadow', 'Prairie (jour)'),
    ('volcano', 'Volcan nocturne'),
    ('bamboo', 'Bambouseraie'),
    ('ruins', 'Ruines lunaires'),
    ('swamp', 'Marais brumeux'),
    ('snowpeak', 'Montagne enneigée'),
    ('rooftop', 'Toits de ville'),
    ('ocean', 'Fond sous-marin'),
]
_starter_names_cache = None


def starters_config_path() -> Path:
    return root() / 'starters.cfg'


def starters_pokemon_names() -> dict[int, str]:
    global _starter_names_cache
    if _starter_names_cache is None:
        names = {}
        try:
            path = root() / 'assets' / 'pokemon' / 'kanto.json'
            for entry in json.loads(path.read_text()):
                names[int(entry['dex'])] = str(entry.get('fr') or entry['dex'])
        except (OSError, ValueError, KeyError, TypeError):
            names = {}
        _starter_names_cache = names
    return _starter_names_cache


def starters_prefs() -> dict:
    """All options of starters.cfg: backdrop, pokemon, realsize, attack (%)."""
    opts = {
        'backdrop': STARTERS_DEFAULT_BACKDROP,
        'pokemon': list(STARTERS_DEFAULT_POKEMON),
        'realsize': STARTERS_DEFAULT_REALSIZE,
        'attack': STARTERS_DEFAULT_ATTACK,
    }
    try:
        text = starters_config_path().read_text()
    except OSError:
        return opts
    ids = {key for key, _ in STARTERS_BACKDROPS}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('backdrop='):
            name = line[9:].strip()
            if name in ids:
                opts['backdrop'] = name
        elif line.startswith('pokemon='):
            vals = []
            for part in line[8:].split(','):
                part = part.strip()
                if part.isdigit() and 1 <= int(part) <= 251:
                    vals.append(int(part))
                else:
                    vals.append(0)
                if len(vals) == 3:
                    break
            if vals:
                opts['pokemon'] = (vals + [0, 0, 0])[:3]
        elif line.startswith('realsize='):
            opts['realsize'] = line[9:].strip().lower() in ('1', 'true', 'on', 'yes', 'oui')
        elif line.startswith('attack='):
            raw = line[7:].strip().rstrip('%').strip()
            if raw.isdigit() and 25 <= int(raw) <= 200:
                opts['attack'] = int(raw)
    return opts


def starters_config() -> tuple[str, list[int]]:
    """Backdrop id and the three dex numbers (0 = empty slot) read from starters.cfg."""
    opts = starters_prefs()
    return opts['backdrop'], opts['pokemon']


def starters_write(backdrop: str | None = None, pokemon: list[int] | None = None,
                   realsize: bool | None = None, attack: int | None = None) -> None:
    cur = starters_prefs()
    ids = {key for key, _ in STARTERS_BACKDROPS}
    bg = backdrop if backdrop in ids else cur['backdrop']
    if pokemon is None:
        pk = cur['pokemon']
    else:
        pk = [int(v) if isinstance(v, int) and 1 <= v <= 251 else 0 for v in pokemon][:3]
        pk = (pk + [0, 0, 0])[:3]
    rs = cur['realsize'] if realsize is None else bool(realsize)
    atk = cur['attack'] if attack is None else max(25, min(200, int(round(attack))))
    path = starters_config_path()
    tmp = path.with_name('.starters.cfg.tmp')
    tmp.write_text(f'backdrop={bg}\npokemon={pk[0]},{pk[1]},{pk[2]}\n'
                   f'realsize={1 if rs else 0}\nattack={atk}\n')
    os.replace(tmp, path)


def hidden_backgrounds() -> set[str]:
    """Background names removed from the list in Settings."""
    got = prefs().get('hidden_backgrounds')
    if not isinstance(got, list):
        return set()
    return {name for name in got if isinstance(name, str) and name}


def set_hidden_backgrounds(names) -> None:
    set_pref('hidden_backgrounds', sorted({name for name in names if isinstance(name, str) and name}))


def hide_background(name: str) -> None:
    if name:
        set_hidden_backgrounds(hidden_backgrounds() | {name})


def background_accent(name: str) -> str:
    if name in WEB_PRESETS:
        return WEB_PRESETS[name]['accent']
    return BACKDROPS.get(name, (None, STILL_ACCENT))[1]


def scene_accent(text: str) -> str:
    """The colour of the background a config shows."""
    try:
        path = tomllib.loads(text)['background']['path']
    except (KeyError, TypeError, ValueError):
        return STILL_ACCENT
    return background_accent(Path(path).stem)


def tint_titles(text: str) -> str:
    """A config whose title bars glow in the colour of its background, if they glow."""
    try:
        glow = tomllib.loads(text)['decorations']['title_bar_glow']
    except (KeyError, TypeError, ValueError):
        return text
    return text if glow == 'none' else set_config_value(text, 'decorations', 'title_bar_glow', scene_accent(text))


def follow_titles(on: bool) -> bool:
    """Title bars that glow where the mouse is, or keep still."""
    try:
        accent = scene_accent((root() / 'config.toml').read_text())
    except OSError:
        return False
    return tune({('decorations', 'title_bar_glow'): accent if on else 'none'})


DETAILS = ('auto', 'full', 'light')


def scene_detail() -> str:
    """How finely moving backgrounds are drawn; "auto" is as fine as this PC manages."""
    try:
        word = (root() / 'scene-detail').read_text().strip()
    except OSError:
        return 'auto'
    return word if word in DETAILS else 'auto'


def set_scene_detail(word: str) -> bool:
    """The renderer watches this folder and follows at once."""
    if word not in DETAILS:
        return False
    fresh = root() / '.scene-detail.new'
    fresh.write_text(word + '\n')
    fresh.replace(root() / 'scene-detail')
    return True


def shell_colors() -> Path:
    return state_home() / 'quickshell/user/generated/colors.json'


ANIMATION_STYLES = (('pop', 'Pop'), ('fade', 'Fade'), ('fold', 'Paper fold'), ('burn', 'Fire'),
                    ('genie', 'Genie'), ('drop', 'Water drop'), ('shatter', 'Shattered glass'))
DEFAULT_WINDOWS = {'bg_color': '#202638', 'fg_color': '#e5e9f7', 'corner_radius': 16,
                   'title_bar_style': 'ascii', 'title_bar_motif': '', 'border_width': 0,
                   'border_color': '#33415a', 'border_color_focused': '#86e0d1', 'shadow': True}


THEME_STYLES = ('dotmatrix', 'paper', 'slate', 'phosphor', 'brutal')
THEME_MOTIFS = ('caribbean', 'hud', 'neon', 'print', 'deco', 'observatory', 'cathedral', 'abyss',
                'wasteland', 'wabi-sabi', 'devaloka', 'siege', 'sekiro', 'grimoire', 'still',
                'astral', 'cave-abode', 'caelestia')
TITLE_BAR_MOTIFS = ('caribbean', 'hud', 'neon', 'print', 'deco', 'observatory', 'cusp', 'lume',
                    'plate', 'pebble', 'zari', 'crenel', 'posture', 'thorn', 'soft', 'pill', 'seal')
THEME_FONT_KEYS = ('display', 'brand', 'title', 'ui', 'mono')


def themes_file() -> Path:
    return root() / 'themes.json'


def themes() -> dict:
    """The named looks for the bar, the widgets and the windows."""
    return dict(_cached_read('themes', themes_file(), _json_dict))


def theme_names() -> list:
    return [name for name, spec in themes().items() if isinstance(spec, dict)]


def theme_mode(spec) -> str:
    """'light' or 'dark' for a theme: its own mode, else the brightness of its panel colour."""
    if not isinstance(spec, dict):
        return 'dark'
    mode = str(spec.get('mode') or '').lower()
    if mode in ('light', 'dark'):
        return mode
    bar = spec.get('bar') if isinstance(spec.get('bar'), dict) else {}
    windows = spec.get('windows') if isinstance(spec.get('windows'), dict) else {}
    colour = _color(bar.get('bg'), '') or _color(windows.get('bg_color'), '#0f1522')
    r, g, b = _hex(colour)
    return 'light' if (r * 299 + g * 587 + b * 114) / 1000 >= 128 else 'dark'


def current_theme_name() -> str:
    name = prefs().get('theme')
    if name == 'custom':
        return 'custom' if custom_theme() else ''
    return name if isinstance(name, str) and name in theme_names() else ''


def current_theme() -> dict | None:
    name = current_theme_name()
    if name == 'custom':
        return custom_theme_spec()
    return themes().get(name) if name else None


def theme_style(name=None) -> str:
    """The drawing family of a theme, the chosen one by default. Unknown styles fall back to dotmatrix."""
    if name is None:
        spec = current_theme()
    elif name == 'custom':
        return 'dotmatrix'
    else:
        spec = themes().get(name) if name else None
    style = spec.get('style') if isinstance(spec, dict) else None
    return style if style in THEME_STYLES else 'dotmatrix'


def _theme_spec(name=None):
    """A theme entry by name, or the chosen one when name is None."""
    if name is None:
        spec = current_theme()
    elif name == 'custom':
        spec = custom_theme_spec()
    else:
        spec = themes().get(name) if name else None
    return spec if isinstance(spec, dict) else None


def theme_motif(name=None) -> str:
    """The optional art-direction motif of a theme; '' means the family look."""
    spec = _theme_spec(name)
    motif = spec.get('motif') if spec else None
    return motif if isinstance(motif, str) and motif in THEME_MOTIFS else ''


def theme_icon_pack(name=None) -> str:
    """The optional SVG icon pack name of a theme; '' keeps the family icons."""
    spec = _theme_spec(name)
    pack = spec.get('icon_pack') if spec else None
    if isinstance(pack, str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,31}', pack):
        return pack
    return ''


def theme_title_bar_motif(name=None) -> str:
    """The optional title-bar motif written to [decorations]; '' uses plain or ascii."""
    spec = _theme_spec(name)
    motif = spec.get('title_bar_motif') if spec else None
    return motif if isinstance(motif, str) and motif in TITLE_BAR_MOTIFS else ''


def theme_fonts(name=None) -> dict:
    """Optional display, brand, title, UI and mono font families for a theme."""
    spec = _theme_spec(name)
    raw = spec.get('fonts') if spec else None
    out = {}
    if isinstance(raw, dict):
        for key in THEME_FONT_KEYS:
            value = raw.get(key)
            if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}', value.strip()):
                out[key] = value.strip()
    return out


def theme_accent2() -> str | None:
    """The chosen theme's secondary accent, else its main accent."""
    theme = current_theme()
    value = theme.get('accent2') if isinstance(theme, dict) else None
    if isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        return value
    return theme_accent()


def theme_accent() -> str | None:
    """The chosen theme's accent, else the wallpaper's accent (the default look)."""
    theme = current_theme()
    accent = theme.get('accent') if isinstance(theme, dict) else None
    if isinstance(accent, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', accent):
        return accent
    if current_theme_name() == '':
        return auto_theme()['accent']
    return None


def _color(value, default):
    return value if isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value) else default


def _hex(colour: str) -> tuple[int, int, int]:
    h = colour.lstrip('#')
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _mix(a: str, b: str, t: float) -> str:
    ar, ag, ab = _hex(a)
    br, bg_, bb = _hex(b)
    return '#%02x%02x%02x' % (round(ar + (br - ar) * t), round(ag + (bg_ - ag) * t), round(ab + (bb - ab) * t))


def _luma(colour: str) -> float:
    r, g, b = (v / 255 for v in _hex(colour))
    return .2126 * r + .7152 * g + .0722 * b


def _background_path() -> str:
    def load(path):
        try:
            data = tomllib.loads(path.read_text())
            back = data.get('background', {})
            if isinstance(back, dict) and isinstance(back.get('path'), str):
                return back['path']
        except (OSError, ValueError):
            pass
        return ''
    return _cached_read('background', root() / 'config.toml', load)


def _wallpaper_colours(path: str) -> tuple[str, str] | None:
    """Pick a bright accent from the wallpaper and its average tone."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            im = im.convert('RGB')
            im.thumbnail((64, 64))
            pixels = list(im.getdata())
    except Exception:
        return None
    if not pixels:
        return None
    import colorsys
    total = [0, 0, 0]
    best, best_score = None, -1.0
    for r, g, b in pixels:
        total[0] += r; total[1] += g; total[2] += b
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        score = s * v * (1 - abs(v - .72))
        if score > best_score:
            best, best_score = (r, g, b), score
    n = len(pixels)
    avg = '#%02x%02x%02x' % tuple(round(c / n) for c in total)
    if best is None or best_score < .06:
        accent = None
    else:
        accent = '#%02x%02x%02x' % best
    return accent or '', avg


_auto_cache: tuple[tuple, dict] | None = None


def auto_theme() -> dict:
    """The default look: a dark shell tinted by the wallpaper and its brightest accent."""
    global _auto_cache
    path = _background_path()
    try:
        mtime = Path(path).stat().st_mtime_ns if path else 0
    except OSError:
        mtime = 0
    key = (path, mtime, prefs().get('theme', ''))
    if _auto_cache and _auto_cache[0] == key:
        return dict(_auto_cache[1])
    cache_file = awm_state() / 'auto-theme.json'
    if path:
        try:
            got = read_json(cache_file, {}) or {}
            spec = got.get('spec') if isinstance(got, dict) else None
            if (isinstance(got, dict) and got.get('key') == list(key) and isinstance(spec, dict)
                    and isinstance(spec.get('accent'), str) and isinstance(spec.get('bar'), dict)):
                _auto_cache = (key, spec)
                return dict(spec)
        except (OSError, ValueError, TypeError):
            pass
    if not path:
        pal = {'bg': '#0f1522', 'raised': '#212c40', 'text': '#edf2ff', 'dim': '#9aa8c1', 'line': '#33415a'}
        accent = STILL_ACCENT
        if shell_colors().is_file():
            got = read_json(shell_colors(), {}) or {}
            def pick(k, d):
                v = got.get(k)
                return v if isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', v) else d
            pal = {'bg': pick('surface_container_low', pal['bg']), 'raised': pick('surface_container_high', pal['raised']),
                   'text': pick('on_surface', pal['text']), 'dim': pick('on_surface_variant', pal['dim']),
                   'line': pick('outline_variant', pal['line'])}
            accent = pick('primary', accent)
        spec = {'accent': accent, 'bar': pal}
        _auto_cache = (key, spec)
        return dict(spec)
    stem = Path(path).stem if path else ''
    fallback_accent = (WEB_PRESETS.get(stem) or {}).get('accent') or (BACKDROPS.get(stem) or (None, None))[1] or STILL_ACCENT
    if path and Path(path).is_file():
        got = _wallpaper_colours(path)
    else:
        got = None
    known_scene = stem in BACKDROPS or stem in WEB_PRESETS
    if got:
        found, avg = got
        accent = fallback_accent if known_scene else (found or fallback_accent)
    else:
        avg, accent = '#2a3550', fallback_accent
    # Make the accent bright enough to read on a dark panel.
    if _luma(accent) < .50:
        accent = _mix(accent, '#ffffff', .30)
    dark = '#080b12'
    bg = _mix(_mix(dark, avg, .34), '#0f1522', .22)
    if _luma(bg) > .22:
        bg = _mix(bg, dark, .45)
    raised = _mix(bg, _mix(avg, accent, .45), .20)
    if _luma(raised) - _luma(bg) < .035:
        raised = _mix(bg, '#ffffff', .09)
    line = _mix(bg, accent, .30)
    text = _mix('#f5f4ef', accent, .06)
    dim = _mix(text, bg, .48)
    spec = {'accent': accent, 'bar': {'bg': bg, 'raised': raised, 'text': text, 'dim': dim, 'line': line}}
    _auto_cache = (key, spec)
    if path:
        try:
            write_json(cache_file, {'key': list(key), 'spec': spec})
        except (OSError, TypeError, ValueError):
            pass
    return dict(spec)


CUSTOM_DEFAULT = {'accent': '#86e0d1', 'bg': '#0f1522', 'raised': '#212c40', 'text': '#edf2ff',
                  'dim': '#9aa8c1', 'line': '#33415a'}


def custom_theme() -> dict | None:
    """The user's own colours, or None while they are absent or invalid."""
    got = prefs().get('custom_theme')
    if not isinstance(got, dict):
        return None
    out = {}
    for key, default in CUSTOM_DEFAULT.items():
        value = got.get(key, default)
        if not (isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value)):
            value = default
        out[key] = value.lower()
    return out


def custom_theme_spec() -> dict | None:
    colors = custom_theme()
    if not colors:
        return None
    windows = {'bg_color': _mix(colors['bg'], colors['raised'], .45), 'fg_color': colors['text'],
               'border_color': colors['line'], 'border_color_focused': colors['accent']}
    return {'name': 'Custom', 'accent': colors['accent'], 'bar': {k: colors[k] for k in ('bg', 'raised', 'text', 'dim', 'line')},
            'windows': windows}


def save_custom_theme(colors: dict, apply_windows: bool = True) -> bool:
    """Store the custom colours and choose the Custom theme."""
    merged = {**(custom_theme() or CUSTOM_DEFAULT)}
    for key in CUSTOM_DEFAULT:
        value = colors.get(key)
        if isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value):
            merged[key] = value.lower()
    if apply_windows:
        changes = {('decorations', 'bg_color'): _mix(merged['bg'], merged['raised'], .45),
                   ('decorations', 'fg_color'): merged['text'],
                   ('decorations', 'border_color'): merged['line'],
                   ('decorations', 'border_color_focused'): merged['accent'],
                   ('decorations', 'title_bar_motif'): ''}
        if not tune(changes):
            return False
    write_json(prefs_path(), {**prefs(), 'theme': 'custom', 'custom_theme': merged})
    return True


def apply_theme(name: str) -> bool:
    """Apply a named theme to the bar, the widgets and the windows. '' follows the wallpaper."""
    if name == 'custom':
        return save_custom_theme(custom_theme() or CUSTOM_DEFAULT)
    theme = themes().get(name) if name else None
    if name and not isinstance(theme, dict):
        return False
    changes = {}
    windows = theme.get('windows') if isinstance(theme, dict) else DEFAULT_WINDOWS
    if isinstance(windows, dict):
        kinds = {'bg_color': str, 'fg_color': str, 'corner_radius': int, 'title_bar_style': str,
                 'border_width': int, 'border_color': str, 'border_color_focused': str, 'shadow': bool}
        for key, kind in kinds.items():
            value = windows.get(key)
            if isinstance(value, kind) and not (kind is int and isinstance(value, bool)):
                changes[('decorations', key)] = value
    if name != 'custom':
        changes[('decorations', 'title_bar_motif')] = theme_title_bar_motif(name) if isinstance(theme, dict) else ''
    if changes and not tune(changes):
        return False
    set_pref('theme', name)
    return True


def shell_palette() -> dict:
    """The chosen theme's colours; by default, the colours taken from the wallpaper."""
    theme = current_theme()
    bar = theme.get('bar') if isinstance(theme, dict) else None
    if isinstance(bar, dict):
        return {'bg': _color(bar.get('bg'), '#0f1522'), 'raised': _color(bar.get('raised'), '#212c40'),
                'text': _color(bar.get('text'), '#edf2ff'), 'dim': _color(bar.get('dim'), '#9aa8c1'),
                'line': _color(bar.get('line'), '#33415a')}
    return dict(auto_theme()['bar'])


def _write_validated_config(text: str, original: str, path: Path) -> bool:
    if text == original:
        return True
    try:
        with tempfile.TemporaryDirectory(dir=root()) as tmp:
            candidate = Path(tmp) / 'config.toml'
            candidate.write_text(text)
            candidate.chmod(path.stat().st_mode & 0o777)
            check = sp.run([str(root() / 'asciiwm'), '--config', str(candidate), '--check-config'],
                           capture_output=True, timeout=8)
            if check.returncode or path.read_text() != original:
                return False
            candidate.replace(path)
    except (OSError, sp.SubprocessError):
        return False
    canvas_msg('action', 'reload-config')
    return True


def set_output_scale(name: str, scale: float) -> bool:
    """Set `scale` for monitor `name` in `[[outputs]]` of config.toml and reload."""
    if not name or not (0.5 <= float(scale) <= 4.0):
        return False
    path = root() / 'config.toml'
    try:
        original = path.read_text()
    except OSError:
        return False
    val = f'{float(scale):g}'
    lines = original.splitlines(keepends=True)
    # Locate an existing [[outputs]] block matching name = "<name>"
    in_out, match_start, match_end = False, None, None
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith('['):
            if match_start is not None and match_end is None:
                match_end = i
            in_out = s == '[[outputs]]'
            if in_out:
                block_start = i
        elif in_out and re.match(rf'^name\s*=\s*"{re.escape(name)}"', s):
            match_start = block_start
    if match_start is not None:
        end = match_end if match_end is not None else len(lines)
        replaced = False
        for i in range(match_start + 1, end):
            if re.match(r'^\s*scale\s*=', lines[i]):
                lines[i] = f'scale = {val}\n'
                replaced = True
                break
        if not replaced:
            lines.insert(match_start + 2, f'scale = {val}\n')
        text = ''.join(lines)
    else:
        sep = '' if original.endswith('\n\n') else '\n' if original.endswith('\n') else '\n\n'
        text = original + f'{sep}[[outputs]]\nname = "{name}"\nscale = {val}\n'
    return _write_validated_config(text, original, path)


def set_keybinding(old_key: str, new_key: str, action: str) -> bool:
    """Rebind `old_key` -> `new_key` in `[keybindings]` of config.toml and reload."""
    new_key = new_key.strip()
    if not old_key or not new_key or '"' in new_key or '\n' in new_key:
        return False
    path = root() / 'config.toml'
    try:
        original = path.read_text()
    except OSError:
        return False
    lines = original.splitlines(keepends=True)
    in_kb, changed = False, False
    pat = re.compile(rf'^(\s*)"{re.escape(old_key)}"(\s*=\s*".*")')
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith('['):
            in_kb = s == '[keybindings]'
        elif in_kb and pat.match(line):
            lines[i] = f'"{new_key}" = {json.dumps(action)}\n'
            changed = True
            break
    if not changed:
        return False
    return _write_validated_config(''.join(lines), original, path)


def tune(changes: dict, wait: bool = False) -> bool:
    """Write {(table, key): value} to the live config and reload it.

    The compositor checks the result first; an invalid or concurrently edited
    config is left alone. Table '' means the top of the file. With `wait`, a key
    the running compositor does not know yet is kept behind '#next ' (see
    upgrade.wake_settings) until the staged compositor starts."""
    path = root() / 'config.toml'
    try:
        original = path.read_text()
        text = original
        for (table, key), value in changes.items():
            text = set_config_value(text, table, key, value)
        if text == original:
            return True
        with tempfile.TemporaryDirectory(dir=root()) as tmp:
            candidate = Path(tmp) / 'config.toml'
            candidate.write_text(text)
            candidate.chmod(path.stat().st_mode & 0o777)
            check = sp.run([str(root() / 'asciiwm'), '--config', str(candidate), '--check-config'],
                                   capture_output=True, timeout=8)
            waiting = False
            if check.returncode and wait:
                pending = original
                for (table, key), value in changes.items():
                    pending = set_pending_value(pending, table, key, value)
                candidate.write_text(pending)
                check = sp.run([str(root() / 'asciiwm'), '--config', str(candidate), '--check-config'],
                                       capture_output=True, timeout=8)
                waiting = check.returncode == 0
            if check.returncode or path.read_text() != original:
                return False
            candidate.replace(path)
    except (OSError, sp.SubprocessError):
        return False
    if not waiting:
        canvas_msg('action', 'reload-config')
    return True


SEE_THROUGH = 35


def solid() -> float:
    """How opaque the app windows are, from the live config."""
    try:
        return float(tomllib.loads((root() / 'config.toml').read_text())['decorations']['opacity'])
    except (OSError, ValueError, KeyError, TypeError):
        return 1.0


def see_through(percent: float) -> bool:
    """Let the background show through every window; 0 makes them solid again.

    The first time it also blurs what is behind them, so text stays readable."""
    old, new = solid(), round(1 - min(90, max(0, percent)) / 100, 2)
    changes = {('decorations', 'opacity'): new, ('decorations', 'opacity_focused'): new}
    try:
        if new < 1 and 'blur' not in tomllib.loads((root() / 'config.toml').read_text()).get('decorations', {}):
            changes['decorations', 'blur'] = True
    except (OSError, ValueError):
        return False
    if not tune(changes):
        return False
    if new < 1:
        set_pref('see_through', round(percent))
    for w in (state() or {}).get('windows', []) if new != old else []:
        got = canvas_json('opacity', '--id', str(w['id'])) or {}
        if abs(((got.get('Ok') or {}).get('Opacity') or 0) - old) < .005:
            canvas_msg('opacity', '--id', str(w['id']), str(new))
    return True


def one_screen(st: dict | None = None) -> list[str]:
    """What to tell grim: with several monitors only the one in use, or it joins them all."""
    outputs = (st or state() or {}).get('outputs', [])
    name = next((o.get('name') for o in outputs if o.get('active')), None)
    return ['-o', name] if name and len(outputs) > 1 else []


def set_aside(path: Path) -> None:
    """Before saving over a file that cannot be read, such as one edited by hand: keep it."""
    try:
        json.loads(path.read_text())
    except ValueError:
        os.replace(path, path.with_name(path.name + time.strftime('.broken-%Y%m%d-%H%M%S')))
    except OSError:
        pass


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def write_json(path: Path, obj) -> None:
    global _prefs_cache
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + '.', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(obj, f, indent=1, sort_keys=True)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        if path == prefs_path():
            _prefs_cache = None
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def set_config_value(text: str, table: str, key: str, value) -> str:
    """Rewrite one key inside a TOML ``[table]``, keeping comments and order.

    Only the matched key line changes (its trailing comment is kept); the key is
    inserted at the end of the table when it is missing, and a missing table is
    appended. Values are written as TOML scalars - a float keeps its decimal
    point, so ``1.0`` never becomes the integer ``1``. Used by the settings
    panel to tune the live config and by render_config to carry that tuning
    across installs.
    """
    if isinstance(value, bool):
        scalar = 'true' if value else 'false'
    elif isinstance(value, float):
        scalar = repr(value)
    elif isinstance(value, int):
        scalar = str(value)
    else:
        scalar = '"%s"' % str(value).replace('\\', '\\\\').replace('"', '\\"')
    lines = text.splitlines()
    header = '[%s]' % table
    start = -1 if not table else next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        body = text if not text or text.endswith('\n') else text + '\n'
        return body + '%s\n%s = %s\n' % (header, key, scalar)
    end = len(lines)
    for j in range(start + 1, len(lines)):
        s = lines[j].strip()
        if s.startswith('[') and s.endswith(']'):
            end = j
            break
    key_re = re.compile(r'^(\s*)%s(\s*=\s*)("(?:[^"\\]|\\.)*"|\'[^\']*\'|[^#\n]*?)(\s*#.*)?$' % re.escape(key))
    for j in range(start + 1, end):
        m = key_re.match(lines[j])
        if m:
            lines[j] = '%s%s%s%s%s' % (m.group(1), key, m.group(2), scalar, m.group(4) or '')
            return '\n'.join(lines) + ('\n' if text.endswith('\n') else '')
    at = start + 1
    for j in range(end - 1, start, -1):
        if lines[j].strip():
            at = j + 1
            break
    lines.insert(at, '%s = %s' % (key, scalar))
    return '\n'.join(lines) + ('\n' if text.endswith('\n') else '')


def _toml_scalar(value) -> str:
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, int):
        return str(value)
    return '"%s"' % str(value).replace('\\', '\\\\').replace('"', '\\"')


def set_pending_value(text: str, table: str, key: str, value) -> str:
    """Store one key behind '#next ' in its table, for a compositor that knows it later."""
    scalar = _toml_scalar(value)
    lines = text.splitlines()
    header = '[%s]' % table
    start = -1 if not table else next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        body = text if not text or text.endswith('\n') else text + '\n'
        return body + '%s\n#next %s = %s\n' % (header, key, scalar)
    end = len(lines)
    for j in range(start + 1, len(lines)):
        s = lines[j].strip()
        if s.startswith('[') and s.endswith(']'):
            end = j
            break
    key_re = re.compile(r'^(\s*)#next\s+%s(\s*=\s*)("(?:[^"\\]|\\.)*"|\'[^\']*\'|[^#\n]*?)(\s*#.*)?$' % re.escape(key))
    for j in range(start + 1, end):
        m = key_re.match(lines[j])
        if m:
            lines[j] = '%s#next %s%s%s%s' % (m.group(1), key, m.group(2), scalar, m.group(4) or '')
            return '\n'.join(lines) + ('\n' if text.endswith('\n') else '')
    at = start + 1
    for j in range(end - 1, start, -1):
        if lines[j].strip():
            at = j + 1
            break
    lines.insert(at, '#next %s = %s' % (key, scalar))
    return '\n'.join(lines) + ('\n' if text.endswith('\n') else '')


def pending_value(table: str, key: str):
    """The value waiting behind '#next ' in one table, or None."""
    try:
        text = (root() / 'config.toml').read_text()
    except OSError:
        return None
    body = text
    if table:
        section = re.search(r'(?ms)^\[%s\][ \t]*\n(.*?)(?=^\[|\Z)' % re.escape(table), text)
        if not section:
            return None
        body = section.group(1)
    m = re.search(r'(?m)^#next[ \t]+%s[ \t]*=[ \t]*(.+?)[ \t]*$' % re.escape(key), body)
    if not m:
        return None
    try:
        return tomllib.loads('v = ' + m.group(1))['v']
    except ValueError:
        return None


def say(text: str) -> str:
    """One of AsciiWm's own sentences in the language chosen in Settings, for messages from outside a window."""
    try:
        lang = _lang()
        return lang.t(text) if lang else text
    except (ImportError, OSError, ValueError):
        return text


def _lang():
    """The words of the chosen language, or None for English."""
    if prefs().get('language', 'en') == 'en':
        return None
    import sys
    folder = str(root()/'widgets')
    if folder not in sys.path:
        sys.path.append(folder)
    import lang
    lang.load(lang.chosen())
    return lang if lang.now != 'en' else None


def lock_words() -> dict:
    """What the lock screen says, for its environment. Whatever goes wrong here, it locks, in English."""
    try:
        lang = _lang()
        return {'AWM_LANG': lang.SCRIPTS.get(lang.now, lang.now), 'AWM_WORDS': lang.lock_words()} if lang else {}
    except Exception:
        return {}


def prefs_path() -> Path:
    folder = state_home() / 'awm'
    if not folder.is_dir():
        folder.mkdir(parents=True, exist_ok=True)
    return folder / 'panel.json'


_prefs_cache = None


def prefs() -> dict:
    """One small cached read of panel.json; every widget can ask freely."""
    global _prefs_cache
    path = prefs_path()
    try:
        info = path.stat()
    except OSError:
        return {}
    key = (str(path), info.st_mtime_ns, info.st_ctime_ns, info.st_size, info.st_ino)
    if _prefs_cache and _prefs_cache[0] == key:
        return dict(_prefs_cache[1])
    got = read_json(path, {})
    got = got if isinstance(got, dict) else {}
    _prefs_cache = (key, got)
    return dict(got)


def set_pref(key: str, value) -> None:
    write_json(prefs_path(), {**prefs(), key: value})


PULSE_LIMIT = 5000  # lyric timing correction, in either direction (ms)


def pulse_prefs() -> dict:
    """One snapshot for the bar and card. Online lookup always needs an explicit opt-in."""
    p = prefs()
    mode, lyrics, offset = (p.get('pulse_' + key) for key in ('mode', 'lyrics', 'offset'))
    return {
        # Older previews used an Off intensity instead of a separate switch.
        'pulse_spectrum': p.get('pulse_spectrum', mode != 'off') is True,
        'pulse_mode': mode if mode in ('subtle', 'full') else 'full',
        'pulse_lyrics': lyrics if lyrics in ('off', 'local', 'online') else 'local',
        'pulse_offset': offset if type(offset) is int and abs(offset) <= PULSE_LIMIT else 0,
        'pulse_reduce': p.get('pulse_reduce') is True,
    }


def clock_12() -> bool:
    """Hours from 1 to 12 with AM and PM, instead of 0 to 23."""
    return prefs().get('clock_12') is True


def clock_half(t=None) -> str:
    """AM or PM where the user wants that, else nothing. t is a struct_time or a datetime."""
    t = t or time.localtime()
    return ('AM' if getattr(t, 'tm_hour', getattr(t, 'hour', 0)) < 12 else 'PM') if clock_12() else ''


def clock_text(t=None, half=True) -> str:
    """The time as the user wants to read it: 13:07, or 1:07 PM."""
    t = t or time.localtime()
    hour, minute = (t.tm_hour, t.tm_min) if hasattr(t, 'tm_hour') else (t.hour, t.minute)
    if not clock_12():
        return f'{hour:02}:{minute:02}'
    return f'{hour % 12 or 12}:{minute:02}' + (' ' + clock_half(t) if half else '')


def sleep_after() -> int:
    """Minutes without mouse and keys until the sleep screen comes; 0 for never."""
    got = prefs().get('sleep_after', 5)
    return got if type(got) is int and 0 <= got <= 1440 else 5


def screen_off_after() -> int:
    """Minutes without mouse and keys until the display turns off; 0 for never."""
    got = prefs().get('screen_off_after', 10)
    return got if type(got) is int and 0 <= got <= 1440 else 10


def color_scheme() -> str:
    """Preferred desktop color scheme: 'dark' or 'light'."""
    got = prefs().get('color_scheme', 'dark')
    return got if got in ('dark', 'light') else 'dark'


def set_color_scheme(scheme: str) -> str:
    """Switch GTK, KDE/Qt (Dolphin) and xdg-desktop-portal between dark and light."""
    import shutil
    scheme = 'light' if scheme == 'light' else 'dark'
    set_pref('color_scheme', scheme)
    dark = scheme == 'dark'
    if shutil.which('gsettings'):
        _run('gsettings', 'set', 'org.gnome.desktop.interface', 'color-scheme',
             'prefer-dark' if dark else 'default', timeout=3)
    for ver in ('gtk-3.0', 'gtk-4.0'):
        cfg = HOME / '.config' / ver / 'settings.ini'
        try:
            cfg.parent.mkdir(parents=True, exist_ok=True)
            lines = cfg.read_text().splitlines() if cfg.exists() else ['[Settings]']
            if not any(l.strip() == '[Settings]' for l in lines):
                lines.insert(0, '[Settings]')
            key = 'gtk-application-prefer-dark-theme'
            val = f'{key}={"1" if dark else "0"}'
            out, replaced = [], False
            for line in lines:
                if line.strip().startswith(key + '=') or line.strip().startswith(key + ' '):
                    out.append(val)
                    replaced = True
                else:
                    out.append(line)
            if not replaced:
                out.append(val)
            cfg.write_text('\n'.join(out) + '\n')
        except OSError:
            pass
    kde_scheme = 'BreezeDark' if dark else 'BreezeLight'
    applied = False
    if shutil.which('plasma-apply-colorscheme'):
        env = dict(os.environ)
        env.setdefault('QT_QPA_PLATFORM', 'offscreen')
        r = _run('plasma-apply-colorscheme', kde_scheme, timeout=5, env=env)
        applied = r.returncode == 0
    if not applied:
        kde = HOME / '.config/kdeglobals'
        try:
            kde.parent.mkdir(parents=True, exist_ok=True)
            text = kde.read_text() if kde.exists() else '[General]\n'
            if '[General]' not in text:
                text = '[General]\n' + text
            if re.search(r'(?m)^ColorScheme=.*$', text):
                text = re.sub(r'(?m)^ColorScheme=.*$', f'ColorScheme={kde_scheme}', text)
            else:
                text = text.replace('[General]\n', f'[General]\nColorScheme={kde_scheme}\n', 1)
            kde.write_text(text)
        except OSError:
            pass
    return scheme


def thumb_cache_dir() -> Path:
    base = Path(os.environ.get('XDG_CACHE_HOME', HOME / '.cache'))
    d = base / 'awm' / 'thumbs'
    d.mkdir(parents=True, exist_ok=True)
    return d


BAR_GROUPS = {
    'Tools': {'launcher': 'Apps', 'favorites': 'Favorites', 'picker': 'Widgets', 'gallery': 'Widget gallery', 'snip': 'Screenshot',
              'record': 'Record', 'clipboard': 'Clipboard', 'ocr': 'Read text', 'colors': 'Colours', 'notes': 'Notes', 'calc': 'Calculator',
              'zen': 'Focus mode'},
    'Canvas': {'radar': 'Radar', 'title': 'Title', 'apps': 'App icons', 'background': 'Background'},
    'Status': {'media': 'Media', 'stats': 'CPU, RAM', 'gpu': 'GPU', 'speed': 'Net speed', 'wifi': 'Wi-Fi', 'bluetooth': 'Bluetooth',
               'weather': 'Weather', 'updates': 'Updates', 'awake': 'Keep awake', 'volume': 'Volume', 'mic': 'Mic',
               'brightness': 'Brightness', 'battery': 'Battery', 'date': 'Date', 'power': 'Power', 'tray': 'System tray'},
}
BAR_PARTS = {name: text for group in BAR_GROUPS.values() for name, text in group.items()}

BAR_FEW = {'launcher', 'favorites', 'gallery', 'snip', 'apps', 'tray', 'volume', 'battery', 'wifi', 'date', 'power'}
BAR_MINIMAL = {'launcher', 'favorites', 'apps', 'volume', 'battery', 'wifi', 'date', 'power'}
BAR_DEFAULT_HIDE = sorted(set(BAR_PARTS) - BAR_FEW)
BAR_PRESET_PROFILES = {
    'Work': {'bar_hide': sorted(set(BAR_PARTS) - (BAR_FEW | {'title', 'stats', 'notes', 'clipboard'})),
             'bar_mode': 'reserve', 'bar_ascii': False},
    'Focus': {'bar_hide': sorted(set(BAR_PARTS) - {'launcher', 'favorites', 'apps', 'volume', 'date', 'power'}),
              'bar_mode': 'behind', 'bar_ascii': False},
    'Minimal': {'bar_hide': sorted(set(BAR_PARTS) - BAR_MINIMAL),
                'bar_mode': 'reserve', 'bar_ascii': False},
}


def bar_profiles() -> dict:
    """Saved bar profiles merged over built-in ones."""
    saved = prefs().get('bar_profiles')
    out = dict(BAR_PRESET_PROFILES)
    if isinstance(saved, dict):
        for k, v in saved.items():
            if isinstance(k, str) and k.strip() and isinstance(v, dict):
                out[k.strip()] = v
    return out


def save_bar_profile(name: str) -> dict:
    """Snapshot current bar settings under `name`."""
    name = name.strip()
    if not name:
        return bar_profiles()
    snap = {'bar_hide': sorted(bar_hidden()), 'bar_mode': bar_mode(),
            'bar_side': bar_side(), 'bar_scale': round(bar_scale() * 100), 'bar_layout': bar_layout(),
            'bar_ascii': bar_ascii()}
    saved = prefs().get('bar_profiles')
    saved = dict(saved) if isinstance(saved, dict) else {}
    saved[name] = snap
    set_pref('bar_profiles', saved)
    return bar_profiles()


def apply_bar_profile(name: str) -> bool:
    """Apply a named bar profile (built-in or saved)."""
    prof = bar_profiles().get(name)
    if not isinstance(prof, dict):
        return False
    p = prefs()
    for key in ('bar_hide', 'bar_mode', 'bar_side', 'bar_scale', 'bar_layout', 'bar_ascii'):
        if key in prof:
            p[key] = prof[key]
    p['bar_profile'] = name
    write_json(prefs_path(), p)
    return True


TILE_SLOTS = {
    'left': (0, 0, 2, 1), 'right': (1, 0, 2, 1),
    'top': (0, 0, 1, 2), 'bottom': (0, 1, 1, 2),
    'tl': (0, 0, 2, 2), 'top-left': (0, 0, 2, 2),
    'tr': (1, 0, 2, 2), 'top-right': (1, 0, 2, 2),
    'bl': (0, 1, 2, 2), 'bottom-left': (0, 1, 2, 2),
    'br': (1, 1, 2, 2), 'bottom-right': (1, 1, 2, 2),
}


def tile_rect(slot, view: tuple[float, float], bar: tuple[int, int, int, int],
              cam: tuple[float, float], z: float = 1.0, gap: float = 10.0) -> tuple[tuple[int, int], tuple[int, int]]:
    """Canvas (center_x, center_y), (width, height) for a tiling slot inside the visible usable area."""
    if isinstance(slot, str):
        slot = TILE_SLOTS[slot]
    col, row, ncols, nrows = slot
    z = max(0.05, float(z))
    vw, vh = float(view[0]), float(view[1])
    bl, bt, br, bb = bar
    ux0 = cam[0] - vw / (2 * z) + bl / z
    ux1 = cam[0] + vw / (2 * z) - br / z
    uy0 = cam[1] - vh / (2 * z) + bb / z
    uy1 = cam[1] + vh / (2 * z) - bt / z
    g = gap / z
    cw = max(160.0, (ux1 - ux0 - g * (ncols + 1)) / ncols)
    ch = max(120.0, (uy1 - uy0 - g * (nrows + 1)) / nrows)
    wx = ux0 + g + col * (cw + g) + cw / 2
    wy = uy1 - g - row * (ch + g) - ch / 2
    return (round(wx), round(wy)), (round(cw), round(ch))


def bar_hidden() -> set:
    got = prefs().get('bar_hide')
    if got is None:
        return set(BAR_DEFAULT_HIDE)
    return {n for n in got if n in BAR_PARTS} if isinstance(got, list) else set()


def bar_ascii() -> bool:
    """Draw the bar from characters that follow the pointer. Off by default for crisp readability."""
    return prefs().get('bar_ascii', False) is True


BAR_MODES = {'reserve': 'Reserve space', 'behind': 'Behind windows', 'float': 'Float over'}


def bar_mode() -> str:
    """How the bar interacts with maximized windows: reserve screen space, stay behind, or float over."""
    mode = prefs().get('bar_mode')
    return mode if mode in BAR_MODES else 'reserve'


BAR_LAYOUTS = {'boxed': 'Boxed', 'tmux': 'Tmux', 'islands': 'Floating islands', 'hud': 'Minimal HUD'}
BAR_LAYOUT_ORDER = ('boxed', 'tmux', 'islands', 'hud')


def bar_layout() -> str:
    """How the bar surfaces are arranged: single framed bar, tmux strip, floating islands or minimal HUD."""
    layout = prefs().get('bar_layout')
    return layout if layout in BAR_LAYOUTS else 'islands'


def cycle_bar_layout(step: int = 1) -> str:
    """The next or previous bar layout in the painted prototype order."""
    i = BAR_LAYOUT_ORDER.index(bar_layout())
    return BAR_LAYOUT_ORDER[(i + step) % len(BAR_LAYOUT_ORDER)]


def ui_scale() -> float:
    """Text and UI scale factor for cards, menus and settings (0.80 to 2.00, default 1.15)."""
    got = prefs().get('ui_scale', 115)
    if isinstance(got, (int, float)) and not isinstance(got, bool):
        pct = got * 100 if got <= 3.0 else got
        return round(max(80, min(200, pct)) / 100, 2)
    return 1.15


def settings_font_scale() -> float:
    """Text scale factor for the Settings window only (0.70 to 1.60, default 1.00)."""
    got = prefs().get('settings_font_scale', 100)
    if isinstance(got, (int, float)) and not isinstance(got, bool):
        pct = got * 100 if got <= 3.0 else got
        return round(max(70, min(160, pct)) / 100, 2)
    return 1.0


def bar_scale() -> float:
    """Text and sizing scale factor for the status bar (0.80 to 2.20, default 1.15)."""
    got = prefs().get('bar_scale', 115)
    if isinstance(got, (int, float)) and not isinstance(got, bool):
        pct = got * 100 if got <= 3.0 else got
        return round(max(80, min(220, pct)) / 100, 2)
    return 1.15


def dock_scale() -> float:
    """Size scale factor for the app dock (0.60 to 1.40, default 1.0)."""
    got = prefs().get('dock_scale', 100)
    if isinstance(got, (int, float)) and not isinstance(got, bool):
        pct = got * 100 if got <= 3.0 else got
        return round(max(60, min(140, pct)) / 100, 2)
    return 1.0


def bg_ascii_size() -> int:
    """ASCII character font size (px) for live animated wallpapers (7 to 24, default 11)."""
    got = prefs().get('bg_ascii_size', 11)
    if isinstance(got, (int, float)) and not isinstance(got, bool):
        return max(7, min(24, int(round(got))))
    return 11


BAR_SIDES = {'top': 'Top', 'bottom': 'Bottom', 'left': 'Left', 'right': 'Right'}
BAR_ROOM = 58
BAR_SIDE_ROOM = 70


def bar_side() -> str:
    """The edge of the screen the status bar is on."""
    side = prefs().get('bar_side')
    return side if side in tuple(BAR_SIDES) else 'top'


WIDGET_PLACEMENTS = {'center': 'Middle of the screen', 'beside': 'Beside a window', 'previous': 'Previous position'}


def widget_placement() -> str:
    """Where newly opened widgets appear: middle of the screen, beside a window or last place."""
    mode = prefs().get('widget_placement')
    return mode if mode in WIDGET_PLACEMENTS else 'previous'


def bar_room(st: dict | None = None) -> tuple[int, int, int, int]:
    """What the bar takes from the view, in px: left, top, right, bottom. Without a state it counts as shown."""
    if st is not None and not any(n.endswith('-bar') for n in st.get('layers', [])):
        return 0, 0, 0, 0
    if bar_mode() == 'behind':
        return 0, 0, 0, 0
    side = bar_side()
    scale = max(1.0, bar_scale())
    room = round((BAR_SIDE_ROOM if side in ('left', 'right') else BAR_ROOM) * scale)
    return tuple(room if side == edge else 0 for edge in ('left', 'top', 'right', 'bottom'))


def cards_ascii() -> bool:
    """Frame cards and build signs with characters. Off for the dotmatrix look."""
    return prefs().get('cards_ascii', False) is True


def menu_ascii() -> bool:
    """Draw the app menu from characters. Fuzzel shows it when this is switched off."""
    return prefs().get('menu_ascii', True) is not False


MENU_STYLES = {'split': 'Categories', 'list': 'Classic list'}


def menu_style() -> str:
    """Layout of the APPS launcher: 'split' (categories + apps) or 'list' (classic single list)."""
    got = prefs().get('menu_style', 'split')
    return got if got in MENU_STYLES else 'split'


def menu_size() -> tuple[int, int]:
    """Saved [width, height] of the split APPS launcher (default 860x540)."""
    got = prefs().get('menu_size')
    if isinstance(got, list) and len(got) == 2 and all(isinstance(v, (int, float)) for v in got):
        return max(520, min(2400, int(round(got[0])))), max(340, min(1600, int(round(got[1]))))
    return 860, 540


def choose(title: str, rows=None, prompt: str = 'Type to search', wide: int = 54):
    """Let the user pick one of rows, or type a line when there are none. Each row is a dict
    with a name and, if you like, about and mark. Returns the row's number, the line, or None.
    The menu of characters shows it; fuzzel does where that is switched off or cannot run."""
    if menu_ascii():
        layer = 'libgtk4-layer-shell.so.0'
        env = dict(os.environ)
        env['LD_PRELOAD'] = ':'.join(p for p in (layer, env.get('LD_PRELOAD')) if p)
        got = sp.run(['/usr/bin/python3', str(root()/'widgets/menu.py'), '--list'], text=True, stdout=sp.PIPE, env=env,
                     input=json.dumps({'title': title, 'rows': rows, 'prompt': prompt}))
        if got.returncode in (0, 2) or got.returncode < 0:
            return _chosen(got.stdout, rows) if got.returncode == 0 else None
    fsize = max(10, round(12 * ui_scale()))
    cmd = ['fuzzel', '--dmenu', '--config=/dev/null', f'--prompt={prompt}  ', f'--width={wide}',
           f'--lines={min(15, len(rows or []))}', f'--font=monospace:size={fsize}',
           '--background-color=141b2aff', '--text-color=edf2ffff', '--selection-color=263c4fff',
           '--input-color=edf2ffff', '--prompt-color=86e0d1ff', '--selection-text-color=9ff0e2ff',
           '--border-color=52877fff', '--border-radius=16', *(['--index'] if rows else [])]
    lines = [' '.join('  '.join(r[k] for k in ('mark', 'name', 'about') if r.get(k)).split('\n')) for r in rows or []]
    got = sp.run(cmd, input='\n'.join(lines) + '\n' if lines else '', text=True, stdout=sp.PIPE, timeout=120)
    return _chosen(got.stdout, rows) if got.returncode == 0 else None


def _chosen(text: str, rows):
    """Only a number from the list counts, never text that was typed over it."""
    text = text.strip()
    if not rows:
        return text or None
    return int(text) if text in {str(n) for n in range(len(rows))} else None


def show_switch(switch, on: bool) -> None:
    """Show a value on a GTK switch. Setting the value it already has would cancel a click
    that is still sliding, so a refresh at that moment would swallow it."""
    if switch.get_active() != bool(on):
        switch.set_active(bool(on))


def session_path() -> Path:
    return awm_state() / 'session.json'


def widget_copy_match(app_id: str, name: str) -> bool:
    """True for awm-<name> and its numbered copies awm-<name>-<n>."""
    app = str(app_id or '')
    base = f'awm-{name}'
    if app == base:
        return True
    if not app.startswith(base + '-'):
        return False
    return app[len(base) + 1:].isdigit()


def widget_type_of_app(app_id: str) -> str:
    """Widget name of an awm-<name> or awm-<name>-<n> app id, or ''."""
    app = str(app_id or '')
    if not app.startswith('awm-'):
        return ''
    rest = app[4:]
    if rest in WIDGET_NAMES:
        return rest
    for name in sorted(WIDGET_NAMES, key=len, reverse=True):
        if widget_copy_match(app, name):
            return name
    return ''


def window_by_app(app_id: str, st: dict | None = None) -> dict | None:
    """Open window or pinned surface with this exact app id."""
    live = st or state() or {}
    for w in live.get('windows', []) + live.get('pinned', []):
        if (w.get('app_id') or '') == app_id:
            return w
    return None


def session_widgets(st: dict) -> dict:
    """Open widget cards as {name: [x, y]}. Overlays you call up briefly are left out."""
    found = {}
    for w in st.get('windows', []) + st.get('pinned', []):
        app = w.get('app_id') or ''
        name = widget_type_of_app(app)
        if name and w.get('position'):
            found[name] = [round(v) for v in w['position'][:2]]
        elif app.endswith('.hud'):
            found['hud'] = None
    return found


def widget_positions_path() -> Path:
    return awm_state() / 'widget-positions.json'


def widget_positions() -> dict:
    """Last known place of each canvas widget: {name: [x, y]}."""
    got = read_json(widget_positions_path(), {})
    out = {}
    if not isinstance(got, dict):
        return out
    for name, at in got.items():
        if name not in WIDGET_NAMES:
            continue
        if (isinstance(at, list) and len(at) == 2 and
                all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in at)):
            out[name] = [round(at[0]), round(at[1])]
    return out


def widget_saved_position(name: str):
    """Where this widget was last left, or None to use the default placement."""
    return widget_positions().get(name)


def remember_widget_position(name: str, x, y) -> None:
    """Save one widget place atomically, so the next open puts it back there."""
    if name not in WIDGET_NAMES:
        return
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (x, y)):
        return
    items = widget_positions()
    at = [round(x), round(y)]
    if items.get(name) == at:
        return
    items[name] = at
    write_json(widget_positions_path(), items)


def remember_widget_positions(st: dict) -> None:
    """Record where all open canvas widgets sit, from one compositor state."""
    items = widget_positions()
    changed = False
    for w in (st or {}).get('windows', []):
        app = w.get('app_id') or ''
        name = widget_type_of_app(app)
        if not name:
            continue
        pos = w.get('position')
        if not (isinstance(pos, (list, tuple)) and len(pos) >= 2 and
                all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in pos[:2])):
            continue
        at = [round(pos[0]), round(pos[1])]
        if items.get(name) != at:
            items[name] = at
            changed = True
    if changed:
        write_json(widget_positions_path(), items)


def places() -> dict:
    """Saved views: {name: {'camera': [x, y], 'zoom': z}}."""
    got = read_json(awm_state() / 'places.json', {})
    return {n: p for n, p in got.items() if isinstance(p, dict) and len(p.get('camera', [])) == 2
            and p.get('zoom', 0) > 0} if isinstance(got, dict) else {}


def save_places(items: dict) -> None:
    write_json(awm_state() / 'places.json', items)


SIGN_COLOURS = ('#86e0d1', '#ffc27a', '#8fb8ff', '#ff8fa3', '#b9a1ff', '#9be08a')


def signs_path() -> Path:
    return awm_state() / 'signs.json'


def signs() -> list[dict]:
    """Names on the canvas floor. Anything malformed is left out, never shown half."""
    out = []
    got = read_json(signs_path(), [])
    for s in got if isinstance(got, list) else []:
        try:
            out.append({'id': int(s['id']), 'text': str(s['text'])[:40], 'x': int(s['x']), 'y': int(s['y']),
                        'size': min(600, max(24, int(s['size']))),
                        'color': s['color'] if re.fullmatch(r'#[0-9a-fA-F]{6}', s['color']) else SIGN_COLOURS[0]})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def save_signs(items: list[dict]) -> None:
    write_json(signs_path(), items)


def sign_spot(st: dict, size: int) -> tuple[int, int]:
    """Above the windows in view, as their heading; the view centre when there are none."""
    seen = [w for w in windows(st) if w.get('app_id') != 'awm-sign' and in_view(w['position'], w['size'], st)]
    if not seen:
        return tuple(map(round, camera(st)))
    x0, _, x1, y1 = bbox(seen)
    return round((x0 + x1) / 2), round(y1 + 60 + size * .75)


def hands_off(w: dict) -> bool:
    """Windows no tool may move, resize or start: Windows programs and AWM_PROTECT."""
    app = (w.get('app_id') or '').lower()
    listed = {a.strip().lower() for a in os.environ.get('AWM_PROTECT', '').split(',') if a.strip()}
    return app.endswith('.exe') or app in listed


def is_app(w: dict) -> bool:
    app = w.get('app_id') or ''
    return bool(app) and not w.get('is_widget') and not app.startswith('awm-')


def match_layout(wanted: list, live: list) -> list:
    """The open window for each saved one, or None. Two windows of the same app
    never share a match, and a matching title wins."""
    free = [w for w in live if is_app(w) and not hands_off(w)]
    out = [None] * len(wanted)
    for by_title in (True, False):
        for i, want in enumerate(wanted):
            if out[i] is not None:
                continue
            hit = next((w for w in free if w.get('app_id') == want.get('app_id') and
                        (not by_title or w.get('title') == want.get('title'))), None)
            if hit:
                out[i] = hit
                free.remove(hit)
    return out


def backups() -> list:
    """Newest first."""
    return sorted((awm_state() / 'backups').glob('*.toml'), reverse=True)


def backup_config(keep: int = 10) -> Path | None:
    try:
        text = (root() / 'config.toml').read_text()
        folder = awm_state() / 'backups'
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        old = backups()
        if old and old[0].read_text() == text:
            return old[0]
        path = folder / (time.strftime('%Y%m%d-%H%M%S') + '.toml')
        path.write_text(text)
        for extra in backups()[keep:]:
            extra.unlink()
        return path
    except OSError:
        return None


def restore_config(path: Path) -> bool:
    """Put a backup back if the compositor accepts it. Keys and paths come with it."""
    live = root() / 'config.toml'
    try:
        text = Path(path).read_text()
        with tempfile.TemporaryDirectory(dir=root()) as tmp:
            candidate = Path(tmp) / 'config.toml'
            candidate.write_text(text)
            candidate.chmod(live.stat().st_mode & 0o777)
            if sp.run([str(root() / 'asciiwm'), '--config', str(candidate), '--check-config'],
                      capture_output=True, timeout=8).returncode:
                return False
            candidate.replace(live)
    except (OSError, sp.SubprocessError):
        return False
    canvas_msg('action', 'reload-config')
    return True


def scenes_dir() -> Path:
    p = awm_state() / 'scenes'
    p.mkdir(parents=True, exist_ok=True)
    return p


def scene_slug(name: str) -> str:
    slug = re.sub(r'[^a-z0-9_-]+', '-', (name or '').strip().lower()).strip('-')
    return slug[:64] or 'default'


def scene_path(name: str) -> Path:
    return scenes_dir() / (scene_slug(name) + '.json')


def list_scenes() -> list[dict]:
    out = []
    for p in sorted(scenes_dir().glob('*.json')):
        d = read_json(p, {})
        if isinstance(d, dict) and d.get('windows') is not None:
            d['_path'] = str(p)
            out.append(d)
    return out


def scene_snapshot(name: str, st: dict | None = None) -> dict:
    st = st or state() or {}
    ws = []
    for w in st.get('windows', []):
        if not w.get('position') or not w.get('size'):
            continue
        rec = {
            'app_id': w.get('app_id') or '',
            'title': w.get('title') or '',
            'position': [float(w['position'][0]), float(w['position'][1])],
            'size': [float(w['size'][0]), float(w['size'][1])],
            'suspended': bool(w.get('suspended')),
            'widget': bool(w.get('is_widget')),
        }
        op = canvas_json('opacity', '--id', str(w['id']))
        if op and 'Ok' in op and isinstance(op['Ok'], dict):
            rec['opacity'] = float(op['Ok'].get('Opacity', 1.0))
        pin = canvas_json('pin', '--id', str(w['id']))
        if pin and 'Ok' in pin and isinstance(pin['Ok'], dict):
            rec['pinned'] = bool(pin['Ok'].get('Pin'))
        rc = canvas_json('relaunch-command', '--id', str(w['id']))
        if rc and 'Ok' in rc and isinstance(rc['Ok'], dict):
            cmd = rc['Ok'].get('RelaunchCommand') or {}
            if cmd.get('command'):
                rec['command'] = cmd['command']
                rec['label'] = cmd.get('label')
        ws.append(rec)
    return {
        'version': SCENE_VERSION,
        'name': name,
        'saved': time.strftime('%Y-%m-%d %H:%M:%S'),
        'camera': [float(st.get('camera', [0, 0])[0]), float(st.get('camera', [0, 0])[1])],
        'zoom': float(st.get('zoom') or 1.0),
        'windows': ws,
    }


def save_scene(name: str, st: dict | None = None) -> Path:
    snap = scene_snapshot(name, st)
    p = scene_path(name)
    write_json(p, snap)
    return p


def match_scene(saved: list[dict], current: list[dict]) -> tuple[list[tuple[dict, dict]],
                                                                 list[dict], list[dict]]:
    """Pair saved windows with live ones; return (pairs, missing, extra).

    Greedy by score, so two terminals do not both claim the same live window.
    """
    pairs: list[tuple[int, int]] = []
    used_saved, used_cur = set(), set()
    while True:
        best = None
        for i, sw in enumerate(saved):
            if i in used_saved:
                continue
            for j, cw in enumerate(current):
                if j in used_cur:
                    continue
                s = 0
                a, b = (sw.get('app_id') or ''), (cw.get('app_id') or '')
                if a and b and a == b:
                    s += 200
                elif a and b and (a in b or b in a):
                    s += 90
                if s == 0:
                    continue
                ta, tb = (sw.get('title') or ''), (cw.get('title') or '')
                if ta and tb:
                    if ta == tb:
                        s += 40
                    elif ta.lower() in tb.lower() or tb.lower() in ta.lower():
                        s += 15
                if best is None or s > best[0]:
                    best = (s, i, j)
        if not best:
            break
        _, i, j = best
        used_saved.add(i)
        used_cur.add(j)
        pairs.append((i, j))
    matched = [(saved[i], current[j]) for i, j in pairs]
    missing = [w for i, w in enumerate(saved) if i not in used_saved]
    extra = [w for j, w in enumerate(current) if j not in used_cur]
    return matched, missing, extra


def notes_path() -> Path:
    return awm_state() / 'notes.json'


def load_notes() -> list[dict]:
    d = read_json(notes_path(), {})
    if isinstance(d, dict):
        notes = d.get('notes') or []
    elif isinstance(d, list):
        notes = d
    else:
        notes = []
    return [n for n in notes if isinstance(n, dict)]


def save_notes(notes: list[dict]) -> None:
    set_aside(notes_path())
    write_json(notes_path(), {'version': 1, 'notes': notes})


def note_title(body: str, fallback: str = 'Untitled') -> str:
    for line in (body or '').splitlines():
        line = line.strip().lstrip('#').strip()
        if line:
            return line[:48]
    return fallback


def add_note(text: str) -> dict:
    notes = load_notes()
    now = time.time()
    n = {
        'id': int(now * 1000),
        'title': note_title(text),
        'body': text,
        'updated': now,
    }
    notes.insert(0, n)
    save_notes(notes)
    return n


def todo_path() -> Path:
    return awm_state() / 'todo.json'


def load_todo() -> list[dict]:
    d = read_json(todo_path(), {})
    items = d.get('items') if isinstance(d, dict) else d
    return [i for i in (items or []) if isinstance(i, dict)]


def save_todo(items: list[dict]) -> None:
    set_aside(todo_path())
    write_json(todo_path(), {'version': 1, 'items': items})


def add_todo(text: str) -> dict:
    items = load_todo()
    it = {'text': text.strip(), 'done': False, 'created': time.time()}
    items.append(it)
    save_todo(items)
    return it


def widget_pid_path(name: str) -> Path:
    import hashlib
    namespace = hashlib.sha256(os.fsencode(root())).hexdigest()[:16]
    d = runtime() / 'awm' / namespace
    d.mkdir(parents=True, exist_ok=True)
    return d / f'{name}.pid'


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def read_pid(name: str) -> int:
    try:
        return int(widget_pid_path(name).read_text().strip())
    except (OSError, ValueError):
        return 0


def write_pid(name: str, pid: int) -> None:
    widget_pid_path(name).write_text(str(pid))


def clear_pid(name: str) -> None:
    try:
        widget_pid_path(name).unlink()
    except OSError:
        pass


def widget_running(name: str, st: dict | None = None) -> dict | None:
    live = st or state() or {}
    for w in live.get('windows', []) + live.get('pinned', []):
        if widget_copy_match(w.get('app_id') or '', name):
            return w
    return None


def find_widget_window(name: str, st: dict | None = None) -> dict | None:
    return widget_running(name, st)


def widget_target(name: str, st: dict | None = None) -> tuple[float, float]:
    """Where a new widget should sit: display widgets on a left rail,
    interactive ones in the emptiest spot near the view centre."""
    st = st or state() or {}
    cx, cy = camera(st)
    vw, vh = viewport(st)
    z = zoom(st)
    hw, hh = vw / (2 * z), vh / (2 * z)
    w, h = WIDGET_SIZES.get(name, (320, 320))
    bar_l, bar_t, bar_r, bar_b = (n / z for n in bar_room(st))

    if name in ('clock', 'sessions', 'sysmon'):
        rail = ['clock', 'sessions', 'sysmon']
        top = first = max(30, bar_t)
        left = max(34, bar_l)
        for card in rail:
            cw, ch = WIDGET_SIZES[card]
            if top > first and top + ch > 2 * hh - bar_b:
                left, top = left + max(WIDGET_SIZES[c][0] for c in rail) + 16, first
            if card == name:
                break
            top += ch + 16
        return round(cx - hw + left + w / 2), round(cy + hh - top - h / 2)

    ws = windows(st)
    if name in CARDS:
        def rank(point):
            x, y = point
            area = 0
            for item in ws:
                ox, oy = item['position']
                ow, oh = item['size']
                dx = max(0, min(x+w/2+8, ox+ow/2) - max(x-w/2-8, ox-ow/2))
                dy = max(0, min(y+h/2+8, oy+oh/2) - max(y-h/2-8, oy-oh/2))
                area += dx * dy
            return area
        dx = max(0, hw - w/2 - 12)
        dy = max(0, hh - h/2 - 12)
        left, right = max(0, dx - bar_l), max(0, dx - bar_r)
        top, low = max(0, dy - bar_t), max(0, dy - bar_b)
        points = [(cx+x, cy+y) for y in (min(212, top), -min(212, low)) for x in (-min(198, left), min(198, right))]
        points.extend((cx+x, cy+y) for y in (top, -low, 0) for x in (-left, right, 0))
        return tuple(map(round, min(points, key=rank)))
    best = None
    for gy in range(5):
        for gx in range(5):
            x = cx + (gx - 2) * (w + 40) / 2
            y = cy + (2 - gy) * (h + 40) / 2
            if abs(x - cx) + w / 2 > hw + 120 or abs(y - cy) + h / 2 > hh + 80:
                continue
            overlap = 0.0
            for o in ws:
                ox, oy = o['position']
                ow, oh = o['size']
                dx = max(0.0, min(x + w / 2, ox + ow / 2) - max(x - w / 2, ox - ow / 2))
                dy = max(0.0, min(y + h / 2, oy + oh / 2) - max(y - h / 2, oy - oh / 2))
                overlap += dx * dy
            pref = abs(gx - 2) + abs(gy - 2)
            score = (overlap, pref)
            if best is None or score < best[0]:
                best = (score, x, y)
    if best:
        return round(best[1]), round(best[2])
    return round(cx), round(cy)


def _widget_box(name: str, st: dict):
    cx, cy = camera(st)
    vw, vh = viewport(st)
    z = zoom(st)
    hw, hh = vw / (2 * z), vh / (2 * z)
    left, top, right, bottom = (n / z for n in bar_room(st))
    w, h = WIDGET_SIZES.get(name, (320, 320))
    return cx, cy, hw, hh, left, top, right, bottom, w, h


def widget_center_target(name: str, st: dict | None = None) -> tuple[float, float]:
    """The middle of the usable screen, kept whole inside the view."""
    st = st or state() or {}
    cx, cy, hw, hh, left, top, right, bottom, w, h = _widget_box(name, st)
    x, y = cx + (left - right) / 2, cy + (top - bottom) / 2
    x0, x1 = cx - hw + left, cx + hw - right
    y0, y1 = cy - hh + bottom, cy + hh - top
    if x1 - x0 >= w:
        x = min(x1 - w / 2, max(x0 + w / 2, x))
    if y1 - y0 >= h:
        y = min(y1 - h / 2, max(y0 + h / 2, y))
    return round(x), round(y)


def widget_beside_target(name: str, st: dict | None = None) -> tuple[float, float]:
    """Right beside the focused window (or another visible one), without covering windows."""
    st = st or state() or {}
    cx, cy, hw, hh, left, top, right, bottom, w, h = _widget_box(name, st)
    ws = [o for o in windows(st) if not o.get('is_widget')]
    if not ws:
        return widget_center_target(name, st)
    visible = [o for o in ws if in_view(o['position'], o['size'], st)]
    anchor = next((o for o in ws if o.get('is_focused')), None) or (visible[-1] if visible else ws[-1])
    ax, ay = anchor['position']
    aw, ah = anchor['size']
    gap = 16 / max(zoom(st), .01)
    cands = [(ax + aw / 2 + gap + w / 2, ay), (ax - aw / 2 - gap - w / 2, ay),
             (ax, ay + ah / 2 + gap + h / 2), (ax, ay - ah / 2 - gap - h / 2)]
    x0, x1 = cx - hw + left, cx + hw - right
    y0, y1 = cy - hh + bottom, cy + hh - top

    def outside(x, y):
        return (max(0.0, x0 - (x - w / 2)) + max(0.0, (x + w / 2) - x1) +
                max(0.0, y0 - (y - h / 2)) + max(0.0, (y + h / 2) - y1))

    def overlap(x, y):
        total = 0.0
        for o in ws:
            ox, oy = o['position']
            ow, oh = o['size']
            dx = max(0.0, min(x + w / 2, ox + ow / 2) - max(x - w / 2, ox - ow / 2))
            dy = max(0.0, min(y + h / 2, oy + oh / 2) - max(y - h / 2, oy - oh / 2))
            total += dx * dy
        return total

    x, y = min(enumerate(cands), key=lambda p: (0 if outside(*p[1]) < 1e-6 else 1,
                                                overlap(*p[1]), outside(*p[1]), p[0]))[1]
    if x1 - x0 >= w:
        x = min(x1 - w / 2, max(x0 + w / 2, x))
    if y1 - y0 >= h:
        y = min(y1 - h / 2, max(y0 + h / 2, y))
    return round(x), round(y)


def widget_anchor_target(name: str, st: dict | None, side: str, x: float, y: float,
                         size=None) -> tuple[float, float]:
    """Hang a widget against the bar edge at screen point (x, y):
    top/bottom bars align on the button centre x, left/right bars on its centre y."""
    st = st or state() or {}
    cx, cy = camera(st)
    vw, vh = viewport(st)
    z = max(zoom(st), .01)
    w, h = WIDGET_SIZES.get(name, (320, 320))
    if isinstance(size, (list, tuple)) and len(size) >= 2 and size[0] > 0 and size[1] > 0:
        w, h = float(size[0]), float(size[1])
    sw, sh = w * z, h * z
    pad, gap = 8, 6
    if side == 'bottom':
        sx, sy = x - sw / 2, y - sh - gap
    elif side == 'left':
        sx, sy = x + gap, y - sh / 2
    elif side == 'right':
        sx, sy = x - sw - gap, y - sh / 2
    else:
        sx, sy = x - sw / 2, y + gap
    sx = min(max(pad, sx), max(pad, vw - sw - pad))
    sy = min(max(pad, sy), max(pad, vh - sh - pad))
    wx = cx + (sx + sw / 2 - vw / 2) / z
    wy = cy - (sy + sh / 2 - vh / 2) / z
    return round(wx), round(wy)
