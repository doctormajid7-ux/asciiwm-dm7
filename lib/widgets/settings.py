#!/usr/bin/python3
"""AsciiWm settings in six pages: look, mouse, control, widgets, bar and system.

Everything applies at once and shows its real state. Values are written to the
live config.toml after the compositor has checked them, and render_config keeps
them across a re-install. Esc, × or the bar's gear closes the panel.
"""
import fcntl
import math
import os
from pathlib import Path
import re
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time
import tomllib

LIB = 'libgtk4-layer-shell.so.0'
if 'libgtk4-layer-shell' not in os.environ.get('LD_PRELOAD', ''):
    _env = dict(os.environ)
    _env['LD_PRELOAD'] = LIB + (':' + _env['LD_PRELOAD'] if _env.get('LD_PRELOAD') else '')
    os.execve(sys.executable, [sys.executable] + sys.argv, _env)
_rest = ':'.join(p for p in os.environ.pop('LD_PRELOAD', '').split(':') if p and 'libgtk4-layer-shell' not in p)
if _rest:
    os.environ['LD_PRELOAD'] = _rest

WL = Path(os.environ['WAYLAND_DISPLAY']).name
lock = (Path(os.environ['XDG_RUNTIME_DIR']) / f'awm-settings-{WL}.pid').open('a+')
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit(0)
lock.truncate(0)
lock.write(str(os.getpid()))
lock.flush()

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

CHILD_ENV = dict(os.environ)
os.environ.setdefault('GTK_A11Y', 'none')
os.environ.setdefault('GSK_RENDERER', 'cairo')

import gi  # noqa: E402
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import Gtk4LayerShell as LS  # noqa: E402
gi.require_version('Gtk', '4.0')
gi.require_version('Gio', '2.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Graphene', '1.0')
from gi.repository import Gtk, Gdk, Gio, GdkPixbuf, GLib, Graphene, Pango  # noqa: E402

import awmlib as dl  # noqa: E402
import bar_skin as skin  # noqa: E402
import chars  # noqa: E402
import design  # noqa: E402
import desktop_data as dd  # noqa: E402
import keysheet  # noqa: E402
import lang  # noqa: E402
import pointers  # noqa: E402

SLEEPS = (0, 2, 5, 10, 30)
SCREEN_OFFS = (0, 2, 5, 10, 15, 30)
AWM, AWMW, ASCIIWM = (str(ROOT / n) for n in ('awm', 'awmw', 'asciiwm'))
CONFIG = ROOT / 'config.toml'
SOCK = str(Path(os.environ['XDG_RUNTIME_DIR']) / 'asciiwm' / f'ipc-{WL}.sock')
WIDTH, SIDEBAR_W, THUMB = 830, 232, (104, 60)
THEMES_W, THEME_COLS = 830, 5
PANEL_H = 755
BG_ROWS = 2
BG_CONTROLS = ('bg-scan', 'bg-import', 'bg-ascii-size', 'bg-remove', 'bg-enabled', 'bg-restore')

TITLES = 'The characters in title bars glow where the mouse is, like the status bar'
PAGES = {
    'wallpaper': ('Wallpaper', 'wallpaper', 'folder-pictures-symbolic'),
    'themes': ('Themes', 'palette', 'applications-graphics-symbolic'),
    'look': ('Appearance', 'brush', 'applications-graphics-symbolic'),
    'bar': ('Bar', 'dock_to_bottom', 'view-dual-symbolic'),
    'display': ('Display', 'monitor', 'computer-symbolic'),
    'network': ('Network', 'wifi', 'network-wireless-symbolic'),
    'mouse': ('Mouse', 'mouse', 'input-mouse-symbolic'),
    'keys': ('Shortcuts', 'keyboard', 'input-keyboard-symbolic'),
    'notifications': ('Notifications', 'notifications', 'preferences-system-notifications-symbolic'),
    'control': ('Power & Audio', 'tune', 'audio-volume-high-symbolic'),
    'battery': ('Battery', 'battery_full', 'battery-good-symbolic'),
    'widgets': ('Widgets', 'widgets', 'view-app-grid-symbolic'),
    'accounts': ('Users & Accounts', 'account_circle', 'system-users-symbolic'),
    'passwords': ('Passwords', 'key', 'dialog-password-symbolic'),
    'system': ('System', 'settings', 'preferences-system-symbolic'),
}
NAV_GROUPS = (
    ('PERSONALIZATION', ('wallpaper', 'themes', 'look', 'bar', 'widgets')),
    ('HARDWARE & INPUT', ('display', 'mouse', 'keys', 'control', 'battery')),
    ('CONNECTIVITY', ('network', 'notifications')),
    ('SYSTEM & SECURITY', ('accounts', 'passwords', 'system')),
)
SEARCH_HINTS = {
    'wallpaper': 'wallpaper background fond ecran ascii terminator gengar psyduck gengar-psyduck pokemon plage beach parasol mer sea scan import image shader webgl midnight sahara diamond starters bulbasaur charmander squirtle rain speed mouse brightness off disable remove hide restore',
    'themes': 'themes theme theme colors colours look apparence thème apparence sombre clair dark light wallpaper custom accent panel text ink paper pirate motif',
    'look': 'appearance look apparence theme dark light sombre clair dolphin blur flou opacity transparence title titre font police taille size launcher apps categories terminal texte text placement new windows nouvelles fenetres proximite pointer pointeur souris animation animations fenetres windows pop scale vitesse',
    'bar': 'bar barre status position top bottom left right clock horloge music musique lyrics profile profil maximize agrandir favorites favoris apps icones icons',
    'display': 'display screen monitor ecran resolution scale echelle hidpi dpi hz refresh',
    'network': 'network reseau wifi wi-fi bluetooth internet connection connexion',
    'mouse': 'mouse souris cursor pointer pointeur hover survol edge pan center snap aimant magnetique centre',
    'keys': 'keys shortcuts raccourcis keybindings clavier rebind modifier',
    'notifications': 'notifications notifications notices dnd do not disturb ne pas deranger chime son preview apercu banners bannieres',
    'control': 'power energie audio sound son volume brightness luminosite sleep veille screen off extinction awake microphone mic mute',
    'battery': 'battery batterie charge chargeur power alimentation health sante cycles consommation watts sleep veille power mode',
    'widgets': 'widgets galerie gallery copies copy reglages settings dock hud cards cartes scratchpads placement position middle milieu centre beside cote previous precedente dock size taille auto-hide masquer epingle pinned apps applis',
    'accounts': 'users utilisateurs accounts comptes account profil profile photo name nom email password mot de passe fingerprint empreinte',
    'passwords': 'passwords mots de passe keyring trousseau secret secrets credentials identifiants',
    'system': 'system systeme general about a propos language langue francais english backup sauvegarde health sante reload',
}
DISPLAY_SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)

TUNES = {
    'flight': ('motion', 'navigation', 'camera_speed', 0.72, 0.10, 0.95, 0.01, 'Flight', 'How fast the view flies to a window'),
    'effects': ('motion', 'effects', 'animation_speed', 0.5, 0.10, 1.00, 0.01, 'Effects', 'How fast windows open, close and fade'),
    'anim-speed': ('look', 'effects', 'animation_speed', 0.5, 0.10, 1.00, 0.01, 'Window speed', 'How fast windows open, close, move and minimize: 0.10 slow, 1.00 off'),
    'zoom': ('motion', 'zoom', 'step', 1.3, 1.05, 2.00, 0.05, 'Zoom step', 'How far one zoom step goes'),
    'title-bar': ('frame', 'decorations', 'title_bar_height', 34, 24, 60, 1, 'Title bar', 'Height of window title bars'),
    'font-size': ('frame', 'decorations', 'font_size', 13, 9, 24, 1, 'Title text', 'Size of window title bar text'),
    'corners': ('frame', 'decorations', 'corner_radius', 16, 0, 28, 1, 'Corners', 'How round window corners are'),
}
SHAPES = {'default': 'Arrow', 'pointer': 'Links', 'text': 'Text', 'wait': 'Busy', 'grab': 'Grab', 'move': 'Move',
          'crosshair': 'Exact spot', 'not-allowed': 'Not allowed'}
SIZES = {24: 'Small', 32: 'Medium', 48: 'Large', 64: 'Huge'}
POWER = {'power-saver': 'Saver', 'balanced': 'Balanced', 'performance': 'Fast'}
PULSE = {'pulse_mode': {'subtle': 'Subtle', 'full': 'Full motion'},
         'pulse_lyrics': {'off': 'Off', 'local': 'Local', 'online': 'Local + online'}}


STARTERS_ATLAS = ROOT / 'assets' / 'pokemon' / 'starters.bin'
STARTERS_BG_ORDER = ('night', 'forest', 'cave', 'shore', 'meadow', 'volcano', 'bamboo',
                     'ruins', 'swamp', 'snowpeak', 'rooftop', 'ocean')
_STARTER_TEX = {}
_STARTER_TEX_LOCK = threading.Lock()


def _starter_atlas_cells(bg_key=None, dex=None):
    """Read one backdrop or Pokemon frame from the starter atlas."""
    try:
        with STARTERS_ATLAS.open('rb') as f:
            head = f.read(12)
            if len(head) < 12 or head[:4] != b'AWMS':
                return None
            _magic, version, nbg = struct.unpack('<4sII', head)
            if version < 2:
                return None
            bg_idx = STARTERS_BG_ORDER.index(bg_key) if bg_key in STARTERS_BG_ORDER else -1
            for k in range(nbg):
                hdr = f.read(8)
                if len(hdr) < 8:
                    return None
                w, h = struct.unpack('<II', hdr)
                if k == bg_idx:
                    cells = f.read(w * h * 4)
                    return w, h, cells, True
                f.seek(w * h * 4, 1)
            if bg_key is not None:
                return None
            count = f.read(4)
            if len(count) < 4:
                return None
            for _ in range(struct.unpack('<I', count)[0]):
                hdr = f.read(44)
                if len(hdr) < 44:
                    return None
                d, w, h, nf = struct.unpack_from('<HHHH', hdr)
                if d == dex:
                    return w, h, f.read(w * h * 4), False
                f.seek(w * h * 4 * nf, 1)
    except (OSError, struct.error):
        return None
    return None


def _starter_ocean_cells():
    """Simple ocean thumbnail for the extra backdrop without atlas art."""
    w, h = 160, 90
    cells = bytearray(w * h * 4)
    for y in range(h):
        t = y / (h - 1)
        for x in range(w):
            wave = .5 + .25 * (math.sin(x * .08 + y * .27) + math.sin(x * .04 - y * .15))
            r = int(8 + 16 * wave + 8 * (1 - t))
            g = int(26 + 44 * wave + 20 * (1 - t))
            b = int(54 + 78 * wave + 34 * (1 - t))
            i = (y * w + x) * 4
            cells[i:i + 4] = bytes((min(255, b), min(255, g), min(255, r), 126))
    return w, h, bytes(cells)


def _starter_cells_rgba(cells, w, h, background):
    out = bytearray(w * h * 4)
    for i in range(w * h):
        j = i * 4
        c = cells[j + 3]
        if background:
            r, g, b = (4, 6, 10) if c == 0 else (cells[j + 2], cells[j + 1], cells[j])
            out[j:j + 4] = bytes((r, g, b, 255))
        elif c:
            out[j:j + 4] = bytes((cells[j + 2], cells[j + 1], cells[j], 255))
    return out


def _starter_texture(bg_key=None, dex=None):
    key = ('bg', bg_key) if bg_key is not None else ('dex', dex)
    with _STARTER_TEX_LOCK:
        tex = _STARTER_TEX.get(key)
    if tex is not None:
        return tex
    got = _starter_atlas_cells(bg_key, dex)
    if got is None and bg_key == 'ocean':
        w, h, cells = _starter_ocean_cells()
        got = (w, h, cells, True)
    if got is None:
        return None
    w, h, cells, background = got
    rgba = _starter_cells_rgba(cells, w, h, background)
    tex = Gdk.MemoryTexture.new(w, h, Gdk.MemoryFormat.R8G8B8A8_PREMULTIPLIED,
                               GLib.Bytes.new(rgba), w * 4)
    with _STARTER_TEX_LOCK:
        _STARTER_TEX[key] = tex
    return tex


def css(p, accent, scale=1.0, font_scale=1.0):
    """Settings after the ergonomic refonte: grouped sidebar, cards, rows, pills and soft accent states."""
    px = lambda n: max(1, round(n * .87 * scale))  # noqa: E731
    fs = lambda n: max(1, round(n * .87 * scale * font_scale))  # noqa: E731
    accent = accent or design.LED
    bg, side, raised, raised2 = design.SURFACE, design.SURFACE_2, design.RAISED, design.RAISED_HOVER
    text, dim, line = design.TEXT, design.MUTED, design.BORDER
    accent_fg, soft = design.ink_on(accent), design.rgba(accent, .16)
    danger, success = '#f07178', '#5ad48b'
    shapes = {'dotmatrix': (20, 14, 10, 6, 1), 'paper': (6, 4, 4, 3, 1), 'ink': (6, 4, 4, 3, 1),
              'slate': (12, 8, 6, 4, 1), 'phosphor': (0, 0, 0, 0, 1), 'brutal': (0, 0, 0, 0, 2.5)}
    r_shell, r_card, r_ctrl, r_pill, border_w = shapes.get(design.STYLE, shapes['dotmatrix'])
    bw = max(1, round(border_w * .87 * scale))
    return f"""
window {{ background: transparent; }}
.panel {{ background-color: {bg}; color: {text}; border: {bw}px solid {line}; border-radius: {px(r_shell)}px;
          box-shadow: 0 28px 70px rgba(0,0,0,.56); }}
.sidebar {{ background: {side}; border-right: {bw}px solid {line}; padding: {px(16)}px {px(13)}px {px(12)}px; }}
.side-footer {{ border-top: {bw}px solid {line}; padding-top: {px(8)}px; }}
.body {{ padding: {px(15)}px {px(22)}px {px(28)}px; }}
.content-head {{ padding: {px(13)}px {px(22)}px {px(11)}px {px(20)}px; border-bottom: {bw}px solid {line}; }}
.panel label {{ color: {text}; font-family: {design.FONT_UI}; font-size: {fs(12.2)}px; }}
.panel .dim {{ color: {dim}; font-size: {fs(11)}px; }}
.panel .tiny {{ color: {dim}; font-family: {design.FONT_MONO}; font-size: {fs(9.5)}px; font-weight: 700; }}
.panel .value, .panel .value-label {{ color: {accent}; font-family: {design.FONT_MONO}; font-size: {fs(11)}px; font-weight: 700; }}
.panel .shape {{ color: {dim}; font-size: {fs(10.5)}px; }}
.panel .kbd {{ color: {accent}; font-family: {design.FONT_MONO}; font-size: {fs(10)}px; font-weight: 700; background: {raised};
               border: 1px solid {line}; border-bottom: 2px solid {line}; border-radius: {px(4.5)}px; padding: {px(1.5)}px {px(6)}px; }}
.panel .glyph {{ color: {dim}; font-family: {design.FONT_ICON}; font-size: {fs(15.5)}px; font-weight: 400; }}
.panel .secret {{ color: {design.LED_SOFT}; font-family: {design.FONT_MONO}; font-size: {fs(10.5)}px; }}
.panel .qr {{ background: #ffffff; border-radius: {px(6)}px; padding: {px(5)}px; }}
.panel .remove-mark {{ background: {danger}; color: #ffffff; border-radius: 99px; padding: 0 {px(4.5)}px; font-weight: 700; }}
.panel .brand {{ color: {accent}; font-family: {design.FONT_MONO}; font-size: {fs(9)}px; font-weight: 700; letter-spacing: {px(1.5)}px; }}
.panel .title {{ color: {text}; font-family: {design.FONT_DOT}; font-size: {fs(24)}px; font-weight: 900; letter-spacing: .3px; }}
.panel .section {{ color: {accent}; font-family: {design.FONT_MONO}; font-size: {fs(10)}px; font-weight: 700; letter-spacing: {px(1.2)}px; }}
.panel .side-label, .panel .nav-group-label {{ color: {dim}; font-family: {design.FONT_MONO}; font-size: {fs(8.7)}px;
                                               font-weight: 700; letter-spacing: {px(1.2)}px; }}
.panel .card {{ background: {raised}; border: {bw}px solid {line}; border-radius: {px(r_card)}px; padding: {px(13)}px {px(15)}px; }}
.panel .card-title {{ color: {accent}; font-family: {design.FONT_MONO}; font-size: {fs(10)}px; font-weight: 700; letter-spacing: {px(1.2)}px; }}
.panel .pill {{ background: {bg}; border: 1px solid {line}; border-radius: {px(r_pill)}px; color: {dim};
                font-family: {design.FONT_MONO}; font-size: {fs(9.5)}px; font-weight: 700; padding: {px(1.5)}px {px(6)}px; }}
.panel .pill.accent, .panel .badge {{ background: {soft}; border-color: {accent}; color: {accent}; }}
.panel .pill.ok {{ background: rgba(90,212,139,.14); border-color: rgba(90,212,139,.45); color: {success}; }}
.panel .pill.bad {{ background: rgba(240,113,120,.15); border-color: rgba(240,113,120,.5); color: {danger}; }}
.panel button {{ background: {raised2}; color: {text}; border: {bw}px solid {line}; box-shadow: none; outline: none;
    border-radius: {px(r_ctrl)}px; min-height: {px(27)}px; min-width: 0; padding: {px(2)}px {px(11)}px;
    font-family: {design.FONT_UI}; font-size: {fs(11.3)}px; font-weight: 600; }}
.panel button label {{ color: {text}; font-family: {design.FONT_UI}; font-size: {fs(11.3)}px; }}
.panel button:hover {{ background: {raised2}; border-color: {accent}; }}
.panel button:active {{ background: {design.RAISED_ACTIVE}; }}
.panel button:disabled {{ opacity: .4; }}
.panel button:focus-visible, .panel switch:focus-visible, .panel scale:focus-visible {{ outline: 2px solid {accent}; outline-offset: 1px; }}
.panel button.sm {{ min-height: {px(21)}px; padding: 0 {px(8)}px; }}
.panel button.sm label {{ font-size: {fs(10.8)}px; }}
.panel button.lang {{ background: {bg}; border: {bw}px solid {line}; border-radius: {px(r_pill)}px; min-height: {px(15)}px; padding: {px(2)}px {px(6)}px; }}
.panel button.lang label {{ color: {accent}; font-family: {design.FONT_MONO}; font-size: {fs(9)}px; font-weight: 700; }}
.panel button.quiet {{ background: transparent; border-color: transparent; color: {dim}; }}
.panel button.quiet label {{ color: {dim}; font-weight: 500; }}
.panel button.quiet:hover {{ background: {design.rgba(design.TEXT, .08)}; border-color: transparent; }}
.panel button.quiet:hover label {{ color: {text}; }}
.panel button.danger label {{ color: {danger}; }}
.panel button.primary {{ background: {accent}; border-color: {accent}; }}
.panel button.primary label {{ color: {accent_fg}; font-weight: 700; }}
.panel button.primary:hover {{ background: {design.LED_SOFT}; border-color: {design.LED_SOFT}; }}
.panel button.lit, .panel button.tab.lit {{ background: {soft}; border-color: {design.rgba(accent, .55)}; box-shadow: none; }}
.panel button.lit label {{ color: {accent}; font-weight: 700; }}
.panel button.tab {{ background: transparent; border-color: transparent; }}
.panel button.tab label {{ color: {dim}; }}
.panel button.tab:hover {{ background: {design.rgba(design.TEXT, .06)}; }}
.panel button.compact {{ background: transparent; border-color: transparent; border-radius: {px(max(0, r_ctrl - 2))}px;
                         min-height: {px(20)}px; padding: 0 {px(7)}px; }}
.panel button.compact label {{ color: {dim}; font-size: {fs(10.5)}px; font-weight: 500; }}
.panel button.compact.lit {{ background: {soft}; border-color: {design.rgba(accent, .55)}; }}
.panel button.compact.lit label {{ color: {accent}; font-weight: 700; }}
.panel button.mute {{ background: transparent; border-color: transparent; padding: 0; }}
.panel button.mute label {{ color: {dim}; }}
.panel button.quick {{ background: {raised}; border: {bw}px solid {line}; border-radius: {px(r_ctrl)}px; min-height: {px(24)}px; padding: 0 {px(6)}px; }}
.panel button.quick label {{ color: {dim}; font-size: {fs(10.4)}px; font-weight: 600; }}
.panel button.quick .glyph {{ color: {dim}; font-size: {fs(12.5)}px; }}
.panel button.quick:hover {{ border-color: {accent}; }}
.panel button.quick:hover label, .panel button.quick:hover .glyph {{ color: {text}; }}
.panel button.nav {{ background: transparent; border: {bw}px solid transparent; border-radius: {px(r_ctrl)}px;
                     min-height: {px(24)}px; padding: {px(6)}px {px(9)}px; box-shadow: none; }}
.panel button.nav label {{ color: {text}; font-size: {fs(11.7)}px; font-weight: 500; }}
.panel button.nav .glyph {{ color: {dim}; font-size: {fs(15.5)}px; }}
.panel button.nav .nav-icon {{ color: {dim}; opacity: .85; }}
.panel button.nav:hover {{ background: {design.rgba(design.TEXT, .07)}; border-color: transparent; }}
.panel button.nav.lit {{ background: {soft}; border-color: {design.rgba(accent, .45)}; box-shadow: inset {px(3)}px 0 0 {accent}; }}
.panel button.nav.lit label {{ color: {accent}; font-weight: 700; }}
.panel button.nav.lit .glyph, .panel button.nav.lit .nav-icon {{ color: {accent}; opacity: 1; }}
.panel button.nav.dimmed {{ opacity: .28; }}
.panel entry, .panel passwordentry {{ background: {bg}; color: {text}; border: {bw}px solid {line}; border-radius: {px(r_ctrl)}px;
    padding: {px(4)}px {px(9)}px; font-family: {design.FONT_UI}; font-size: {fs(11.3)}px; min-height: {px(24)}px;
    caret-color: {accent}; box-shadow: none; }}
.panel entry:focus, .panel passwordentry:focus {{ border-color: {accent}; }}
.panel entry placeholder, .panel passwordentry placeholder {{ color: {dim}; }}
.panel entry selection {{ background: {design.rgba(accent, .35)}; }}
.panel .search-wrap entry {{ padding-left: {px(28)}px; padding-right: {px(52)}px; }}
.panel .search-ic {{ color: {dim}; font-size: {fs(13)}px; }}
.panel .search-kbd {{ color: {dim}; font-family: {design.FONT_MONO}; font-size: {fs(8.7)}px; font-weight: 700; background: {raised};
                      border: 1px solid {line}; border-radius: {px(3.5)}px; padding: {px(1)}px {px(4.5)}px; }}
.panel button.thumb {{ padding: {px(2)}px; border-radius: {px(r_ctrl)}px; background: transparent; border-color: transparent;
                       min-height: 0; box-shadow: inset 0 0 0 2px transparent; }}
.panel button.thumb:hover {{ box-shadow: inset 0 0 0 2px {design.rgba(design.TEXT, .28)}; background: transparent; border-color: transparent; }}
.panel button.thumb.lit {{ box-shadow: inset 0 0 0 2px {accent}; background: transparent; border-color: transparent; }}
.thumb picture {{ border-radius: {px(max(0, r_card - 3))}px; background: {bg}; }}
.panel .thumb-name {{ color: {dim}; font-size: {fs(9.6)}px; }}
.panel .starter-thumb {{ background: {design.rgba(design.TEXT, .05)}; border-radius: {px(max(0, r_card - 4))}px; }}
.panel button.tcard {{ padding: {px(8)}px {px(9)}px; border-radius: {px(r_card)}px; background: {bg}; border: {bw}px solid {line};
    min-height: {px(46)}px; box-shadow: none; }}
.panel button.tcard:hover {{ background: {bg}; border-color: {accent}; }}
.panel button.tcard.sel {{ border-color: {accent}; box-shadow: 0 0 0 1px {accent}; }}
.panel button.tcard.lit {{ background: {soft}; border-color: {accent}; box-shadow: none; }}
.panel button.tcard.lit.sel {{ box-shadow: 0 0 0 1px {accent}; }}
.panel button.tcard label {{ font-weight: 500; }}
.panel button.tcard .tname {{ color: {text}; font-size: {fs(11.3)}px; font-weight: 700; }}
.panel button.tcard .ttag {{ color: {dim}; font-size: {fs(9.6)}px; font-weight: 400; }}
.panel button.tcard.lit .tname {{ color: {accent}; }}
.panel button.tcard .glyph {{ font-size: {fs(13)}px; }}
.panel .canvas-box {{ background: {bg}; border: {bw}px solid {line}; border-radius: {px(r_card)}px; padding: {px(7)}px; }}
.panel .tdetails {{ background: {bg}; border: {bw}px solid {line}; border-radius: {px(r_card)}px; padding: {px(12)}px; }}
.panel .theading {{ color: {text}; font-family: {design.FONT_DOT}; font-size: {fs(21)}px; font-weight: 900; }}
.panel .tsub {{ color: {dim}; font-size: {fs(10.5)}px; }}
.panel .tdesc {{ color: {text}; font-size: {fs(11.5)}px; }}
.panel .tchange {{ color: {dim}; font-size: {fs(10.5)}px; }}
.panel .tswatch {{ border-radius: {px(5)}px; border: 1px solid rgba(255,255,255,.28); min-width: {px(22)}px; min-height: {px(22)}px; }}
.panel .tpreview {{ border-radius: {px(max(0, r_card - 4))}px; border: 0; background: {bg}; }}
.panel .row-card {{ background: {bg}; border: 1px solid {line}; border-radius: {px(r_ctrl)}px; padding: {px(7)}px {px(9)}px; }}
.panel .gallery {{ background: {raised}; border: {bw}px solid {line}; border-radius: {px(r_card)}px; }}
.panel .account-name {{ color: {text}; font-family: {design.FONT_DOT}; font-size: {fs(19)}px; font-weight: 900; }}
.panel .account-role {{ color: {dim}; font-size: {fs(10.5)}px; }}
.panel .avatar {{ background: {soft}; border: 2px solid {accent}; border-radius: 99px; min-width: {px(54)}px; min-height: {px(54)}px; }}
.panel .avatar-text {{ color: {accent}; font-family: {design.FONT_DOT}; font-size: {fs(22)}px; font-weight: 900; }}
.panel .avatar picture {{ border-radius: 99px; }}
.panel colordialogbutton {{ padding: 0; min-height: {px(23)}px; min-width: {px(38)}px; }}
.panel colordialogbutton button {{ min-height: {px(21)}px; min-width: {px(35)}px; padding: 0; border-radius: {px(5)}px; }}
.panel scale {{ padding: {px(2)}px {px(4)}px; min-height: {px(18)}px; }}
.panel scale trough {{ background: {bg}; border: 1px solid {line}; border-radius: 99px; min-height: {px(4)}px; outline: none; }}
.panel scale highlight {{ background: {accent}; border: 0; margin: 0; min-width: 0; border-radius: 99px; min-height: {px(4)}px; }}
.panel scale slider {{ background: {text}; border: 1.5px solid {accent}; box-shadow: none; border-radius: {px(4.5)}px;
                      min-width: {px(13)}px; min-height: {px(13)}px; margin: -5px; }}
.panel switch {{ background: {bg}; border: {bw}px solid {line}; border-radius: 99px; min-height: {px(18)}px; min-width: {px(34)}px; }}
.panel switch:checked {{ background: {accent}; border-color: {accent}; }}
.panel switch slider {{ background: {text}; border: 0; box-shadow: none; border-radius: 99px; min-width: {px(14)}px; min-height: {px(14)}px; margin: {px(2)}px; }}
.panel switch:checked slider {{ background: {accent_fg}; }}
.panel separator {{ background: {line}; min-height: 1px; }}
.panel scrollbar slider {{ background: {line}; border-radius: 99px; min-width: 4px; min-height: 4px; }}
.panel scrollbar trough {{ background: transparent; }}
"""


def ascii_css(accent, scale=1.0, font_scale=1.0):
    """On top of css(): the characters behind the words replace every surface."""
    px = lambda n: max(1, round(n * scale))  # noqa: E731
    fs = lambda n: max(1, round(n * scale * font_scale))  # noqa: E731
    return chars.PANEL + f"""
.panel {{ background: transparent; }}
.panel label {{ font-family: {chars.MONO}; font-size: {fs(12)}px; }}
.panel button label {{ font-size: {fs(12)}px; }}
.panel .section, .panel .side-label {{ font-family: {chars.MONO}; font-size: {fs(12)}px; letter-spacing: 0; }}
.panel .shape {{ font-size: {fs(11)}px; }}
.panel .glyph {{ font-family: 'Material Symbols Rounded'; font-size: {fs(18)}px; }}
.panel .account-name, .panel .avatar-text {{ font-family: {chars.MONO}; }}
.panel button, .panel button:hover, .panel button:active, .panel button.quiet:hover,
.panel button.lit, .panel button.tab.lit {{ background: transparent; padding: 0 4px; }}
.panel button:hover label, .panel button.lit label {{ color: mix({accent}, white, .35); }}
.panel button.thumb, .panel button.thumb:hover, .panel button.thumb.lit {{ box-shadow: none; padding: 4px; }}
.panel scale trough, .panel scale highlight, .panel scale slider,
.panel switch, .panel switch:checked, .panel switch slider, .panel switch:checked slider {{ background: transparent; }}
"""


def run(*cmd):
    try:
        return subprocess.run([str(c) for c in cmd], env=dict(CHILD_ENV, ASCIIWM_SOCKET=SOCK), timeout=30,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def label(text='', cls='', **kw):
    return Gtk.Label(label=text, xalign=kw.pop('xalign', 0), css_classes=cls.split(), **kw)


def picture(path, size):
    """The first image of a pointer file, or None."""
    got = pointers.read(path, size) if path else []
    if not got:
        return None
    w, h, _x, _y, _delay, pixels = got[0]
    return Gdk.MemoryTexture.new(w, h, Gdk.MemoryFormat.B8G8R8A8_PREMULTIPLIED, GLib.Bytes.new(pixels), w * 4)


class Preview(Gtk.DrawingArea):
    """A small picture in the middle of a box that keeps its height whatever the picture is."""
    def __init__(self, high):
        super().__init__(content_height=high)
        self.shown = None

    def show_picture(self, texture):
        self.shown = texture
        self.queue_draw()
        return False

    def do_snapshot(self, snap):
        if self.shown:
            wide, high = self.get_width(), self.get_height()
            w, h = self.shown.get_width(), self.shown.get_height()
            k = min(1, wide / w, high / h)
            area = Graphene.Rect().init(round((wide - w*k)/2), round((high - h*k)/2), w*k, h*k)
            snap.append_texture(self.shown, area)


class Settings:
    def __init__(self):
        GLib.set_prgname('awm-settings')
        Gtk.init()
        if not LS.is_supported():
            sys.exit('AsciiWm settings needs gtk4-layer-shell')
        lang.follow(watch=False)
        self.loop = GLib.MainLoop()
        self.jobs = None
        self.busy = 0
        self.waiting = {}
        self.controls = {}
        self.syncing = False
        self.wake = threading.Event()
        self.accent, self.colors = dl.theme_accent() or design.LED, dl.shell_palette()
        self.dot_bright = dl.dot_brightness()
        self.syncing_color = False
        self.color_buttons = {}
        self.custom_colors = dict(dl.custom_theme() or dl.CUSTOM_DEFAULT)
        self.theme_style = dl.theme_style()
        self.theme_names = dl.theme_names()
        self.theme_cards = None
        self.theme_entries = []
        self.theme_sel = dl.current_theme_name() or ''
        self._theme_state = None
        self.theme_mock_state = None
        design.apply_palette(self.colors, self.accent, self.theme_style)

        win = self.win = Gtk.Window(title='AsciiWm Settings', decorated=False, resizable=False)
        self.symbols = 'Material Symbols Rounded' in {
            f.get_name() for f in win.get_pango_context().list_families()}
        LS.init_for_window(win)
        LS.set_namespace(win, 'awm-settings')
        LS.set_layer(win, LS.Layer.OVERLAY)
        LS.set_exclusive_zone(win, -1)
        LS.set_keyboard_mode(win, LS.KeyboardMode.ON_DEMAND)
        win.connect('close-request', lambda *_: self.quit())
        self.style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(win.get_display(), self.style,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.gallery_style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(win.get_display(), self.gallery_style,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
        self.swatch_style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(win.get_display(), self.swatch_style,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 4)
        keys = Gtk.EventControllerKey()
        keys.connect('key-pressed', self.on_key)
        win.add_controller(keys)
        win.connect('notify::is-active', self.focus_changed)
        self.focused = False

        self.polls = 0
        self.power = None
        self._shown_sig = None
        self.gallery_view = None
        self.scale = dl.ui_scale()
        self.font_scale = dl.settings_font_scale()
        self.panel = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0, css_classes=['panel'])
        self.panel.set_overflow(Gtk.Overflow.HIDDEN)
        side_w = round(SIDEBAR_W * max(1.0, self.scale))
        self.sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(7 * max(1.0, self.scale)),
                               css_classes=['sidebar'])
        self.sidebar.set_size_request(side_w, -1)
        self.right_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, hexpand=True)
        self.body = self.outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=['body'])
        scroll = Gtk.ScrolledWindow(child=self.body, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                    vscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                                    propagate_natural_height=False,
                                    min_content_width=round(WIDTH * max(1.0, self.scale)))
        scroll.set_vexpand(True)
        scroll.set_overflow(Gtk.Overflow.HIDDEN)
        self.scroll = scroll
        self.panel.append(self.sidebar)
        self.panel.append(self.right_pane)
        self.view, self.side, self.top = dl.viewport(dl.state() or {}), None, 0
        self.left = dl.bar_side() == 'left'
        self.place()
        self.fancy = dl.cards_ascii()
        lib = skin.load(ROOT / 'bar-strip.so')
        self.skin = skin.Skin(lib, SOCK, self.layout_items, 1/40) if lib else None
        if self.skin:
            self.skin.origin = lambda: (self.aside if self.left else self.view[0] - self.aside - self.skin.get_width(),
                                        self.top)
            stack = Gtk.Overlay(child=self.skin)
            stack.add_overlay(self.panel)
            stack.set_measure_overlay(self.panel, True)
            win.set_child(stack)
            press = Gtk.GestureClick(button=0, propagation_phase=Gtk.PropagationPhase.CAPTURE)
            press.connect('pressed', lambda _g, _n, x, y: self.fancy and self.skin.ping(x, y))
            stack.add_controller(press)
            scroll.get_vadjustment().connect('value-changed', lambda _: self.touch())
        else:
            win.set_child(chars.framed(self.panel) if self.fancy else self.panel)
        self.feed = skin.Feed.for_socket(SOCK)
        self.feed.on_state(lambda _st: self.wake.set())
        self._open_done = False
        self._build_queue = []
        self._thumbs_started = set()
        self.build_shell()
        page = dl.prefs().get('page')
        self.start_page = page if page in PAGES else 'wallpaper'
        self.page = self.start_page
        self.build_page(self.start_page)
        self.pages.set_visible_child_name(self.start_page)
        self.page_title.set_text(PAGES[self.start_page][0])
        for name in PAGES:
            self._lit('tab-' + name, name == self.start_page)
        self.dress()

    def place(self):
        """A large page in the middle of the screen, clear of the bar, with room for cards and previews."""
        self.side = dl.bar_side()
        left, top, right, bottom = dl.bar_room()
        self.top, self.aside = max(12, top), max(12, left if self.left else right)
        scale = max(1.0, self.scale)
        vw, vh = self.view
        margin = 20
        area_w = max(1.0, vw - left - right)
        area_h = max(1.0, vh - top - bottom)
        w = min(round((SIDEBAR_W + WIDTH) * scale), max(360, round(area_w - 2 * margin)))
        h = min(round(PANEL_H * scale), max(320, round(area_h - 2 * margin)))
        self.panel.set_size_request(w, h)
        x = max(round(left), round(left + (area_w - w) / 2))
        y = max(round(top), round(top + (area_h - h) / 2))
        for edge in (LS.Edge.LEFT, LS.Edge.RIGHT, LS.Edge.TOP, LS.Edge.BOTTOM):
            LS.set_anchor(self.win, edge, False)
        LS.set_anchor(self.win, LS.Edge.TOP, True)
        LS.set_anchor(self.win, LS.Edge.LEFT, True)
        LS.set_margin(self.win, LS.Edge.LEFT, x)
        LS.set_margin(self.win, LS.Edge.TOP, y)
        LS.set_margin(self.win, LS.Edge.RIGHT, 0)
        LS.set_margin(self.win, LS.Edge.BOTTOM, 0)

    def dress(self):
        """Characters that follow the pointer or the plain look, as chosen on the Look page."""
        if self.skin:
            self.skin.switch(self.fancy)
            self.title.set_visible(not self.fancy)
            self.name.set_visible(self.fancy)
            self.brand.set_visible(not self.fancy)
        self.restyle()

    def touch(self, seconds=0):
        if self.skin and self.fancy:
            self.skin.touch(seconds)

    def layout_items(self, area):
        """Everything the character painter has to know, in its own coordinates."""
        Item, high = skin.Item, area.get_height()
        found = [Item(skin.PANEL, 0, 0, 0, area.get_width(), high)] + skin.items_of(area, self.panel, self.accent)
        ok, b = self.name.compute_bounds(area)
        if ok and self.name.dots:
            found.append(Item(skin.QUIET, 0, b.get_x(), b.get_y(), b.get_width(), b.get_height(), .10))
            found.append(Item(skin.WORD, 0, b.get_x(), b.get_y(), b.get_width(), b.get_height(), 0,
                              skin.rgb(self.colors['text']), b'SETTINGS'))
        return found

    def _cards_target(self):
        return self._cards_parent if self._cards_parent is not None else self.page_box

    def _row_card(self):
        """A plain card for rows added before any named section."""
        sc = max(1.0, self.scale)
        if self.card is None or self.body is not self.card:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(9 * sc), css_classes=['card'])
            self._cards_target().append(card)
            self.card = card
            self.body = card
        return self.card

    def section(self, text, *extra):
        sc = max(1.0, self.scale)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(9 * sc), css_classes=['card'])
        head = Gtk.Box(spacing=round(7 * sc), css_classes=['card-head'])
        head.append(label(text.upper(), 'card-title', hexpand=True))
        for child in extra:
            head.append(child)
        card.append(head)
        self._cards_target().append(card)
        self.card = card
        self.body = card
        return card

    def button(self, name, text, action, glyph='', cls='', tip=None):
        if glyph and self.symbols:
            child = Gtk.Box(spacing=round(5 * max(1.0, self.scale)), halign=Gtk.Align.CENTER)
            child.append(label(glyph, 'glyph'))
            child.append(label(text))
        else:
            child = label(text, xalign=.5)
        b = Gtk.Button(child=child, css_classes=cls.split(), tooltip_text=tip)
        b.connect('clicked', lambda *_: action())
        self.controls[name] = b
        return b

    def even(self, widgets, columns, gap=6):
        sc = max(1.0, self.scale)
        grid = Gtk.Grid(column_spacing=max(2, round(gap * sc)), row_spacing=max(2, round(gap * sc)),
                        column_homogeneous=True)
        self._row_card()
        for i, w in enumerate(widgets):
            w.set_hexpand(True)
            grid.attach(w, i % columns, i // columns, 1, 1)
        self.body.append(grid)

    def slider(self, name, caption, low, high, step, change, tip, side=None):
        """`change(value)` runs shortly after the last movement."""
        sc = max(1.0, self.scale)
        row = Gtk.Box(spacing=round(9 * sc), tooltip_text=tip)
        row.append(label(caption, hexpand=True, xalign=0))
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, step)
        scale.set_draw_value(False)
        scale.set_direction(Gtk.TextDirection.LTR)
        scale.set_size_request(round(150 * sc), -1)
        for c in list(scale.observe_controllers()):
            if isinstance(c, Gtk.EventControllerScroll):
                scale.remove_controller(c)
        row.append(scale)
        value = side or label('', 'value', xalign=1, width_chars=7)
        row.append(value)
        self._row_card()
        self.body.append(row)
        self.controls[name] = scale

        def moved(_):
            self.caption(name)
            self.touch()
            if self.syncing:
                return
            if name in self.waiting:
                GLib.source_remove(self.waiting[name][0])
            job = lambda v=scale.get_value(): change(v)  # noqa: E731
            self.waiting[name] = GLib.timeout_add(180, self.settle, name), job
        scale.connect('value-changed', moved)
        scale.value_label = value.get_child() if side else value
        return row

    def switch(self, name, caption, action, tip):
        sc = max(1.0, self.scale)
        box = Gtk.Box(spacing=round(10 * sc), tooltip_text=tip, height_request=round(29 * sc))
        box.append(label(caption, hexpand=True, xalign=0))
        s = Gtk.Switch(valign=Gtk.Align.CENTER)
        s.connect('notify::active', lambda w, _: self.syncing or self.do(lambda: action(w.get_active())))
        s.connect('notify::state', lambda *_: self.touch(.4))
        s.connect('notify::active', lambda *_: self.touch(.4))
        box.append(s)
        self.controls[name] = s
        return box

    def switches(self, items):
        sc = max(1.0, self.scale)
        grid = Gtk.Grid(column_spacing=round(20 * sc), row_spacing=round(1 * sc), column_homogeneous=True)
        self._row_card()
        for i, w in enumerate(items):
            w.set_hexpand(True)
            grid.attach(w, i % 2, i // 2, 1, 1)
        self.body.append(grid)

    def tunes(self, group):
        for name, (owner, table, key, shipped, low, high, step, caption, tip) in TUNES.items():
            if owner == group:
                kind = type(shipped)
                self.slider(name, caption, low, high, step,
                            lambda v, t=table, k=key, kind=kind: dl.tune({(t, k): kind(round(v, 2))}), tip)

    def group(self, text, group):
        self.section(text, Gtk.Box(hexpand=True),
                     self.button('reset-' + group, 'Reset', lambda: self.reset(group), cls='quiet',
                                 tip='Back to the shipped values'))
        self.tunes(group)

    def _nav_key(self, key):
        return lang.alpha(lang.t(PAGES[key][0]))

    def sort_nav(self):
        """Sort each sidebar group by the labels of the current language."""
        for grp, keys in getattr(self, 'nav_groups', []):
            for key in keys:
                grp.remove(self.controls['tab-' + key])
            for key in sorted(keys, key=self._nav_key):
                grp.append(self.controls['tab-' + key])

    def nav_button(self, key, text, glyph, icon_name):
        sc = max(1.0, self.scale)
        row = Gtk.Box(spacing=round(8 * sc))
        if self.symbols:
            row.append(label(glyph, 'glyph'))
        else:
            img = Gtk.Image.new_from_icon_name(icon_name)
            img.set_pixel_size(max(15, round(16 * sc)))
            img.add_css_class('nav-icon')
            row.append(img)
        row.append(label(text, hexpand=True, ellipsize=Pango.EllipsizeMode.END, max_width_chars=16))
        b = Gtk.Button(child=row, css_classes=['nav'], hexpand=True)
        b.connect('clicked', lambda *_: self.turn(key))
        self.controls['tab-' + key] = b
        return b

    def build_shell(self):
        self.pages_built = set()
        sc = max(1.0, self.scale)
        u = lambda n: max(1, round(n * .87 * sc))  # noqa: E731
        # Sidebar: brand row, title, search, groups of categories, quick actions at the foot
        brand_row = Gtk.Box(spacing=u(6), margin_start=u(3), margin_end=u(3))
        self.brand = label('AWM / SETTINGS', 'brand', hexpand=True)
        brand_row.append(self.brand)
        brand_row.append(self.button('language', lang.own(lang.SHORT[lang.now]),
                                     lambda: self.speak('en' if lang.now == 'fr' else 'fr'),
                                     cls='lang', tip='Language'))
        self.sidebar.append(brand_row)
        side_head = Gtk.Box(spacing=u(6), margin_start=u(3), margin_top=u(1))
        self.title = label('Settings', 'title', hexpand=True)
        side_head.append(self.title)
        if self.skin:
            self.name = chars.heading('SETTINGS', self.skin.lib, self.colors['text'])
            self.name.set_hexpand(True)
            side_head.append(self.name)
        self.sidebar.append(side_head)

        wrap = Gtk.Overlay(css_classes=['search-wrap'])
        self.search_entry = Gtk.Entry(placeholder_text='Search settings…', css_classes=['search'], hexpand=True)
        self.search_entry.connect('changed', self.filter_pages)
        wrap.set_child(self.search_entry)
        if self.symbols:
            ic = label('search', 'glyph search-ic', halign=Gtk.Align.START, valign=Gtk.Align.CENTER, margin_start=u(9))
        else:
            ic = Gtk.Image.new_from_icon_name('edit-find-symbolic')
            ic.set_pixel_size(u(14))
            ic.set_halign(Gtk.Align.START)
            ic.set_valign(Gtk.Align.CENTER)
            ic.set_margin_start(u(9))
            ic.add_css_class('search-ic')
        ic.set_can_target(False)
        wrap.add_overlay(ic)
        kbd = label('Ctrl+K', 'search-kbd', halign=Gtk.Align.END, valign=Gtk.Align.CENTER, margin_end=u(7))
        kbd.set_can_target(False)
        wrap.add_overlay(kbd)
        self.sidebar.append(wrap)

        nav_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                        vscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                                        propagate_natural_height=False)
        nav_scroll.set_vexpand(True)
        nav_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=u(8))
        self.nav_groups = []
        for group, keys in NAV_GROUPS:
            grp = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=u(1))
            grp.append(label(group, 'nav-group-label', margin_start=u(6), margin_bottom=u(1)))
            for key in sorted(keys, key=self._nav_key):
                text, glyph, icon_name = PAGES[key]
                grp.append(self.nav_button(key, text, glyph, icon_name))
            self.nav_groups.append((grp, keys))
            nav_holder.append(grp)
        nav_scroll.set_child(nav_holder)
        self.nav_scroll = nav_scroll
        self.sidebar.append(nav_scroll)

        footer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=u(3), css_classes=['side-footer'])
        footer.append(label('QUICK ACTIONS', 'nav-group-label', margin_start=u(2)))
        quick = Gtk.Grid(column_spacing=u(4), row_spacing=u(4), column_homogeneous=True)
        for i, btn in enumerate((
            self.button('home', 'Home', lambda: self.start(ASCIIWM, 'msg', 'action', 'home-toggle'), 'home',
                        cls='quick', tip='Back to the middle, and back again'),
            self.button('fit', 'Fit', lambda: self.start(AWM, 'fit'), 'fit_screen', cls='quick',
                        tip='Fit the focused window'),
            self.button('mission', 'Windows', lambda: self.start(AWMW, 'toggle', 'mission'), 'grid_view',
                        cls='quick', tip='Mission Control'),
            self.button('keys', 'Keys', lambda: self.start(AWM, 'sheet'), 'keyboard', cls='quick',
                        tip='Keyboard shortcuts'),
        )):
            btn.set_hexpand(True)
            quick.attach(btn, i % 2, i // 2, 1, 1)
        footer.append(quick)
        self.sidebar.append(footer)

        # Right pane: active category header + close button + scrollable cards
        rhead = Gtk.Box(spacing=u(8), css_classes=['content-head'])
        head_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=u(1), hexpand=True)
        self.page_title = label('', 'title')
        self.page_sub = label('', 'dim')
        head_text.append(self.page_title)
        head_text.append(self.page_sub)
        rhead.append(head_text)
        rhead.append(self.button('cmd', '⌘K', lambda: self.search_entry.grab_focus(), cls='quiet sm',
                                 tip='Search settings'))
        rhead.append(self.button('close', '✕', self.quit, cls='quiet sm', tip='Close · Esc'))
        self.right_pane.append(rhead)
        self.right_pane.append(self.scroll)

        self.pages = Gtk.Stack(vhomogeneous=False, hhomogeneous=False)
        self.outer.append(self.pages)

    def build_page(self, key):
        if key in self.pages_built:
            return
        sc = max(1.0, self.scale)
        self.page_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(11 * sc), css_classes=['page'])
        self._cards_parent = self.page_box
        self.card = None
        self.body = self.page_box
        getattr(self, 'page_' + key)()
        self.pages.add_named(self.page_box, key)
        self.pages_built.add(key)

    def build(self):
        self.build_shell()
        for key in PAGES:
            self.build_page(key)
        page = dl.prefs().get('page')
        self.turn(page if page in PAGES else 'wallpaper', False)

    def filter_pages(self, entry):
        q = entry.get_text().strip().lower()
        first = None
        for key in PAGES:
            b = self.controls['tab-' + key]
            hit = (not q) or (q in SEARCH_HINTS.get(key, '')) or (q in PAGES[key][0].lower())
            if b.has_css_class('dimmed') == hit:
                (b.add_css_class if not hit else b.remove_css_class)('dimmed')
            if hit and first is None:
                first = key
        if q and first and first != self.page:
            self.turn(first, keep=False)

    def turn(self, key, keep=True):
        if key not in self.pages_built:
            self.build_page(key)
        self.page = key
        self.pages.set_visible_child_name(key)
        self.page_title.set_text(PAGES[key][0])
        self.page_sub.set_text('')
        self.apply_width()
        for name in PAGES:
            self._lit('tab-' + name, name == key)
        self.scroll.get_vadjustment().set_value(0)
        self.touch(.2)
        self.wake.set()
        if keep:
            self.do(lambda: dl.set_pref('page', key))
        if key in ('control', 'battery'):
            self.power = None
        if key == 'wallpaper':
            self.start_thumbs('backgrounds', self.load_bg_thumbs)
        elif key == 'themes':
            self.theme_sel = dl.current_theme_name() or ''
            self.select_theme(self.theme_sel)
            self.page_sub.set_text(self.theme_summary())
        elif key == 'mouse':
            self.start_thumbs('pointers', self.load_pointer_thumbs)
        elif key == 'battery':
            self.refresh_battery()
        elif key == 'system' and not self.health.get_text():
            self.check()
        elif key == 'network':
            self.refresh_network()
        elif key == 'display':
            self.refresh_display()
        elif key == 'keys':
            self.refresh_keys()
        elif key == 'accounts':
            self.refresh_account()
            self.refresh_fingerprints()
        elif key == 'passwords':
            self.refresh_passwords()
        elif key == 'widgets':
            if self.gallery_view is not None:
                self.gallery_view.sync()
            else:
                GLib.idle_add(self.ensure_gallery)

    def page_wallpaper(self):
        self.scene = label('', 'badge')
        self.removing = False
        self.section('Background', self.scene, Gtk.Box(hexpand=True),
                     self.button('bg-scan', 'Scan', self.scan_backgrounds, cls='sm',
                                 tip='Rescan backgrounds folder and refresh thumbnail cache'),
                     self.button('bg-import', 'Import', self.import_background, cls='sm',
                                 tip='Import an image (.jpg/.png/.webp) or shader (.glsl)'),
                     self.button('bg-remove', 'Remove', self.toggle_background_removal, cls='danger sm',
                                 tip='Remove backgrounds from the list'),
                     self.button('bg-restore', 'Restore removed', self.restore_removed_backgrounds, cls='quiet sm',
                                 tip='Bring back backgrounds removed from the list'))
        self.body.append(self.switch('bg-enabled', 'Show background', self.set_background_enabled,
                                     'Keep a background behind windows. Off stops the animated background and saves energy'))
        self.slider('bg-ascii-size', 'ASCII size', 7, 24, 1,
                    self.set_bg_ascii_size,
                    'Size of characters in the animated background')
        self.web_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.body.append(self.web_box)
        self.web_preset = None
        self.section('Wallpapers')
        self.bg_scroll = Gtk.ScrolledWindow(vexpand=False, hexpand=True,
                                            hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                                            vscrollbar_policy=Gtk.PolicyType.NEVER)
        self.bg_grid = Gtk.Grid(column_spacing=6, row_spacing=6,
                                margin_bottom=round(10 * max(1.0, self.scale)))
        self.bg_scroll.set_child(self.bg_grid)
        self.body.append(self.bg_scroll)
        self.bg_tools = Gtk.Box(spacing=6)
        self.bg_hint = label('', 'dim', wrap=True, hexpand=True)
        self.bg_restore = self.controls['bg-restore']
        self.bg_tools.append(self.bg_hint)
        self.body.append(self.bg_tools)
        self.pictures = {}
        self.populate_backgrounds()

    def apply_width(self):
        """Every page has the same width, so the page never jumps when the category changes."""
        self.scroll.set_min_content_width(round(WIDTH * max(1.0, self.scale)))
        self.scroll.set_max_content_width(round(WIDTH * max(1.0, self.scale)))

    def page_themes(self):
        self.theme_entries = [('', 'Wallpaper', 'Follow the wallpaper colours', 'wallpaper', None),
                              ('custom', 'Custom', 'Your own accent and colours', 'palette', None)]
        for name, theme in dl.themes().items():
            if not isinstance(theme, dict):
                continue
            self.theme_entries.append((name, theme.get('name', name),
                                       theme.get('tagline') or theme.get('about', 'Bar, widgets and window colours'),
                                       theme.get('icon', ''), theme))
        self.theme_entries.sort(key=lambda e: (e[0] not in ('', 'custom'), str(e[1]).lower()))
        sc = max(1.0, self.scale)
        self.section('Themes', Gtk.Box(hexpand=True), label('← ↑ ↓ → choose · Enter use', 'tiny'))
        grid = Gtk.Grid(column_spacing=round(6 * sc), row_spacing=round(6 * sc), column_homogeneous=True, hexpand=True)
        self.theme_cards = {}
        for i, (key, title, tagline, icon, theme) in enumerate(self.theme_entries):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(2 * sc))
            head = Gtk.Box(spacing=round(5 * sc))
            if self.symbols and icon:
                head.append(label(icon, 'glyph'))
            head.append(label(title, 'tname', ellipsize=Pango.EllipsizeMode.END, hexpand=True))
            card.append(head)
            tag = label(tagline, 'ttag', ellipsize=Pango.EllipsizeMode.END)
            card.append(tag)
            card.append(self.theme_dots(key, theme))
            tip = theme.get('about', '') if theme else tagline
            b = Gtk.Button(child=card, css_classes=['tcard'], tooltip_text=tip or None)
            b.connect('clicked', lambda *_, k=key: self.select_theme(k))
            b._theme_tag = tag
            b._theme_tagline = tagline
            grid.attach(b, i % THEME_COLS, i // THEME_COLS, 1, 1)
            self.controls['theme-' + (key or 'default')] = b
            self.theme_cards[key] = b
        self.body.append(grid)
        row = Gtk.Box(spacing=round(10 * sc), margin_top=round(1 * sc))
        canvas_box = Gtk.Box(css_classes=['canvas-box'], hexpand=True)
        mock = Gtk.DrawingArea(css_classes=['tpreview'])
        mock.set_content_width(round(380 * sc))
        mock.set_content_height(round(266 * sc))
        mock.set_hexpand(False)
        mock.set_halign(Gtk.Align.CENTER)
        mock.set_overflow(Gtk.Overflow.HIDDEN)
        mock.set_draw_func(self.draw_theme_mock)
        canvas_box.append(mock)
        self.theme_mock = mock
        row.append(canvas_box)
        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(7 * sc), hexpand=True, css_classes=['tdetails'])
        head = Gtk.Box(spacing=round(7 * sc))
        self.theme_name = label('', 'theading', hexpand=True)
        self.theme_badge = label('', 'pill')
        head.append(self.theme_name)
        head.append(self.theme_badge)
        details.append(head)
        self.theme_sub = label('', 'tsub', wrap=True)
        details.append(self.theme_sub)
        self.theme_desc = label('', 'tdesc', wrap=True, max_width_chars=46)
        details.append(self.theme_desc)
        self.theme_btn = Gtk.Button(child=label('', xalign=.5), css_classes=['primary'], margin_top=2)
        self.theme_btn.connect('clicked', lambda *_: self.use_selected_theme())
        details.append(self.theme_btn)
        swatches = Gtk.Box(spacing=round(5 * sc))
        self.theme_swatches = [Gtk.Box(css_classes=['tswatch', f'tswatch-{i}']) for i in range(6)]
        for sw in self.theme_swatches:
            swatches.append(sw)
        details.append(swatches)
        self.theme_changes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(2 * sc), margin_top=round(2 * sc))
        details.append(self.theme_changes)
        row.append(details)
        self.body.append(row)
        self.wcag_badges = Gtk.Box(spacing=round(5 * sc))
        self.section('Custom colours', self.wcag_badges)
        colors_grid = Gtk.Grid(column_spacing=round(7 * sc), row_spacing=round(7 * sc), column_homogeneous=True)
        names = (('accent', 'Accent'), ('bg', 'Panel'), ('raised', 'Raised'), ('text', 'Text'),
                 ('dim', 'Dim text'), ('line', 'Lines'))
        for i, (key, text) in enumerate(names):
            cell = Gtk.Box(spacing=round(5 * sc), hexpand=True, css_classes=['row-card'])
            cell.append(label(text, 'dim', hexpand=True))
            btn = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(title=text + ' colour'))
            btn.set_rgba(self._rgba(self.custom_colors.get(key, dl.CUSTOM_DEFAULT[key])))
            btn.connect('notify::rgba', self.custom_color_changed, key)
            self.color_buttons[key] = btn
            cell.append(btn)
            self.controls['custom-' + key] = btn
            colors_grid.attach(cell, i % 2, i // 2, 1, 1)
        self.body.append(colors_grid)
        self.update_wcag_badges()
        self.select_theme(self.theme_sel)

    def theme_dots(self, key, theme):
        """Three colour dots on a theme card: accent, panel and raised."""
        if key == '':
            accent, bar = self.accent, self.colors
        elif key == 'custom':
            accent, bar = self.custom_colors.get('accent'), self.custom_colors
        else:
            theme = theme or {}
            bar = theme.get('bar') or {}
            accent = theme.get('accent') or self.accent

        def rgb(value):
            try:
                v = str(value).lstrip('#')
                if len(v) == 3:
                    v = ''.join(c * 2 for c in v)
                return tuple(int(v[i:i + 2], 16) / 255 for i in (0, 2, 4))
            except (ValueError, IndexError):
                return (.2, .2, .2)
        cols = [rgb(accent), rgb(bar.get('bg') or '#0d1118'), rgb(bar.get('raised') or '#1c212b')]
        sc = max(1.0, self.scale)
        area = Gtk.DrawingArea()
        area.set_content_width(round(40 * sc))
        area.set_content_height(round(13 * sc))
        area.set_halign(Gtk.Align.START)

        def draw(_a, cr, w, h):
            r = min(h * .34, w / 9)
            step = r * 2.9
            for i, c in enumerate(cols):
                cr.set_source_rgba(*c, 1)
                cr.arc(r + i * step, h / 2, r, 0, 6.2832)
                cr.fill_preserve()
                cr.set_source_rgba(1, 1, 1, .25)
                cr.set_line_width(1)
                cr.stroke()
        area.set_draw_func(draw)
        return area

    @staticmethod
    def _contrast(a, b):
        def lum(value):
            try:
                v = str(value).lstrip('#')
                if len(v) == 3:
                    v = ''.join(c * 2 for c in v)
                rgb = [int(v[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            except (ValueError, IndexError):
                return 0.0
            lin = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in rgb]
            return .2126 * lin[0] + .7152 * lin[1] + .0722 * lin[2]
        la, lb = lum(a), lum(b)
        hi, lo = max(la, lb), min(la, lb)
        return (hi + .05) / (lo + .05)

    def update_wcag_badges(self):
        box = getattr(self, 'wcag_badges', None)
        if box is None:
            return
        while child := box.get_first_child():
            box.remove(child)
        c = self.custom_colors
        for name, fg, bg in (('Text/Panel', c.get('text', '#ffffff'), c.get('bg', '#000000')),
                             ('Accent/Panel', c.get('accent', '#f7c948'), c.get('bg', '#000000'))):
            ratio = self._contrast(fg, bg)
            grade = 'AAA' if ratio >= 7 else 'AA' if ratio >= 4.5 else 'Low'
            box.append(label(f'{name}: {ratio:.1f}:1 ({grade})', 'pill ok' if ratio >= 4.5 else 'pill bad'))

    def select_theme(self, key):
        keys = [e[0] for e in self.theme_entries]
        self.theme_sel = key if key in keys else ''
        for k, b in self.theme_cards.items():
            (b.add_css_class if k == self.theme_sel else b.remove_css_class)('sel')
        self._theme_state = None
        self.refresh_theme_details()
        self.touch(.3)

    def use_selected_theme(self):
        self.set_theme(self.theme_sel)
        self._theme_state = None

    def theme_summary(self):
        current = dl.current_theme_name() or ''
        cur_name = next((e[1] for e in self.theme_entries if e[0] == current), 'Wallpaper')
        return f'{cur_name} is on'

    def refresh_theme_details(self):
        if not self.theme_cards:
            return
        current = dl.current_theme_name() or ''
        key = self.theme_sel
        entry = next((e for e in self.theme_entries if e[0] == key), self.theme_entries[0])
        _k, title, tagline, _icon, theme = entry
        state = (current, key, tuple(sorted(self.custom_colors.items())), self.accent,
                 tuple(sorted(self.colors.items())), self.theme_style)
        if state == self._theme_state:
            return
        self._theme_state = state
        for k, b in self.theme_cards.items():
            tag = 'In use' if k == current else b._theme_tagline
            if b._theme_tag.get_text() != tag:
                b._theme_tag.set_text(tag)
        cur_name = next((e[1] for e in self.theme_entries if e[0] == current), 'Wallpaper')
        if getattr(self, 'page', '') == 'themes':
            self.page_sub.set_text(f'{cur_name} is on')
        motif = ''
        if theme is not None:
            bar = dict(theme.get('bar', {}))
            win_cfg = dict(theme.get('windows', {}))
            accent = theme.get('accent', self.accent)
            sub = ' · '.join(x for x in (theme.get('tagline', ''), (theme.get('mode', '') or '').capitalize()) if x)
            desc = theme.get('description') or theme.get('about', '')
            style = theme.get('style', 'dotmatrix')
            motif = theme.get('motif', '') if isinstance(theme.get('motif'), str) else ''
            badge = (motif or style).upper()
            tb = win_cfg.get('title_bar_style', 'plain')
            tbm = theme.get('title_bar_motif', '')
            changes = [f"{style.capitalize()} look" + (f" with the {motif} motif" if motif else '')]
            changes.append(f"Windows: {win_cfg.get('corner_radius', 0)} px corners, " +
                           (f'{tbm} title bar' if tbm else f'{tb} title bar') +
                           (', shadow' if win_cfg.get('shadow') else ', no shadow'))
            changes.append(f"Accent {str(accent).upper()} on panels {str(bar.get('bg', '')).upper()}")
            fonts = theme.get('fonts') if isinstance(theme.get('fonts'), dict) else {}
            if fonts:
                changes.append('Fonts: ' + ', '.join(str(v) for v in fonts.values() if v))
            if theme.get('icon_pack'):
                changes.append('Icons: ' + str(theme.get('icon_pack')))
        else:
            if key == 'custom':
                bar = {k: self.custom_colors.get(k, dl.CUSTOM_DEFAULT[k]) for k in ('bg', 'raised', 'text', 'dim', 'line')}
                accent = self.custom_colors.get('accent', dl.CUSTOM_DEFAULT['accent'])
                sub = 'Your own accent and colours'
                desc = 'Choose the accent, panel, raised, text, dim and line colours below. Changes apply at once to the bar, cards and icons.'
                badge = 'CUSTOM'
                changes = ['Your colour choices apply to the bar, cards, icons and menus',
                           'Windows keep their own colours from config.toml']
            else:
                bar = {k: self.colors.get(k, design.SURFACE) for k in ('bg', 'raised', 'text', 'dim', 'line')}
                accent = self.accent
                sub = 'Follow the wallpaper colours'
                desc = 'No fixed theme: the bar, cards and icons take their colours from the current background picture.'
                badge = 'AUTO'
                changes = ['Follows the background palette', 'Windows keep the compositor default look',
                           'Pick a theme above to change every surface at once']
            win_cfg = {'bg_color': bar['bg'], 'fg_color': bar['text'], 'corner_radius': 8,
                       'title_bar_style': 'plain', 'border_width': 1, 'border_color': bar['line'],
                       'border_color_focused': accent, 'shadow': True}
            style = self.theme_style
        self.theme_name.set_text(title)
        self.theme_badge.set_text(badge)
        self.theme_sub.set_text(sub)
        self.theme_desc.set_text(desc)
        on = key == current
        self.theme_btn.get_child().set_text(('✓ ' + title + ' is on') if on else ('Use ' + title))
        if on:
            self.theme_btn.remove_css_class('primary')
            self.theme_btn.add_css_class('lit')
        else:
            self.theme_btn.remove_css_class('lit')
            self.theme_btn.add_css_class('primary')
        colours = (accent, bar.get('bg', '#000000'), bar.get('raised', '#111111'), bar.get('text', '#ffffff'),
                   bar.get('dim', '#888888'), bar.get('line', '#333333'))
        self.swatch_style.load_from_string('\n'.join(f'.tswatch-{i} {{ background: {c}; }}' for i, c in enumerate(colours)))
        while child := self.theme_changes.get_first_child():
            self.theme_changes.remove(child)
        for line in changes:
            self.theme_changes.append(label('◆  ' + line, 'tchange', wrap=True))
        self.theme_mock_state = {'accent': accent, 'bar': bar, 'win': win_cfg, 'style': style, 'motif': motif}
        self.theme_mock.queue_draw()

    def draw_theme_mock(self, _area, cr, w, h):
        """Miniature of the desktop in the selected theme: wallpaper glow, bar, dock, card and two windows."""
        st = self.theme_mock_state
        if not st:
            return

        def rgb(value, fallback=(40, 40, 40)):
            try:
                v = str(value).lstrip('#')
                if len(v) == 3:
                    v = ''.join(c * 2 for c in v)
                return tuple(int(v[i:i + 2], 16) / 255 for i in (0, 2, 4))
            except (ValueError, IndexError):
                return tuple(c / 255 for c in fallback)

        def rr(x, y, bw, bh, r, fill=None, stroke=None, lw=1.0, alpha=1.0, keep=False):
            r = max(0.0, min(r, bw / 2, bh / 2))
            cr.new_sub_path()
            cr.arc(x + bw - r, y + r, r, -1.5708, 0)
            cr.arc(x + bw - r, y + bh - r, r, 0, 1.5708)
            cr.arc(x + r, y + bh - r, r, 1.5708, 3.1416)
            cr.arc(x + r, y + r, r, 3.1416, 4.7124)
            cr.close_path()
            if fill is not None:
                cr.set_source_rgba(*fill, alpha)
                cr.fill_preserve()
            if stroke is not None:
                cr.set_source_rgba(*stroke, alpha)
                cr.set_line_width(lw)
                cr.stroke()
            elif not keep:
                cr.new_path()

        bar, win, accent = st['bar'], st['win'], rgb(st['accent'], (255, 112, 100))
        bg, raised = rgb(bar.get('bg'), (24, 24, 28)), rgb(bar.get('raised'), (40, 40, 46))
        text, dim, line = rgb(bar.get('text'), (235, 235, 235)), rgb(bar.get('dim'), (150, 150, 150)), rgb(bar.get('line'), (70, 70, 80))
        wbg, wfg = rgb(win.get('bg_color'), (28, 30, 40)), rgb(win.get('fg_color'), (230, 232, 240))
        wbor, wfoc = rgb(win.get('border_color'), line), rgb(win.get('border_color_focused'), accent)
        cr.save()
        rr(0, 0, w, h, 14, fill=wbg, keep=True)
        cr.clip()
        cr.set_source_rgba(*accent, .22)
        cr.arc(w * .22, h * .78, w * .34, 0, 6.2832)
        cr.fill()
        cr.set_source_rgba(*raised, .35)
        cr.arc(w * .86, h * .2, w * .28, 0, 6.2832)
        cr.fill()
        dw, dh = w * .3, max(10, h * .075)
        dx, dy = (w - dw) / 2, h - dh - h * .055
        rr(dx, dy, dw, dh, min(dh / 2, 6), fill=bg, stroke=line, alpha=.96)
        for i in range(5):
            sz = dh * .42
            rr(dx + dw * .09 + i * dw * .17, dy + (dh - sz) / 2, sz, sz, 2, fill=accent if i == 0 else text,
               alpha=.9 if i == 0 else .55)
        m, bh = w * .045, max(9, h * .085)
        rr(m, m, w - 2 * m, bh, min(bh / 2, 7), fill=bg, stroke=line, alpha=.97)
        rr(m + bh * .55, m + bh * .22, bh * 1.3, bh * .56, min(bh * .28, 4), fill=accent)
        x = m + bh * 2.6
        for bw in (w * .085, w * .07, w * .06):
            rr(x, m + bh * .22, bw, bh * .56, min(bh * .28, 4), fill=raised, stroke=line, alpha=.95)
            rr(x + bw * .14, m + bh * .42, bw * .62, max(2, bh * .16), 1, fill=text, alpha=.7)
            x += bw + bh * .35
        rr(w - m - bh * 2.4, m + bh * .26, bh * 1.7, bh * .48, min(bh * .24, 4), fill=raised, stroke=line)
        rr(w - m - bh * 1.6, m + bh * .42, bh * .9, max(2, bh * .16), 1, fill=accent, alpha=.85)
        cw, ch = w * .2, h * .17
        cx, cy = w * .055, h * .68
        rr(cx, cy, cw, ch, min(win.get('corner_radius', 8) * .45, 8), fill=raised, stroke=line, alpha=.94)
        rr(cx + cw * .1, cy + ch * .18, cw * .45, max(2, ch * .1), 1, fill=accent)
        for i in range(3):
            rr(cx + cw * .1, cy + ch * (.36 + i * .16), cw * (.78 - i * .16), max(2, ch * .08), 1, fill=dim, alpha=.7)

        def window(x, y, ww, wh, focused):
            radius = min(max(win.get('corner_radius', 8), 0) * .55, ww * .08, wh * .12)
            if win.get('shadow', True):
                rr(x + 4, y + 5, ww, wh, radius, fill=(0, 0, 0), alpha=.35)
            rr(x, y, ww, wh, radius, fill=wbg, stroke=wfoc if focused else wbor, lw=2.0 if focused else 1.0)
            th = max(9, wh * .15)
            if win.get('title_bar_style') == 'ascii':
                for i in range(int(ww * .5) // 8):
                    rr(x + ww * .08 + i * 8, y + th * .3, 4, th * .4, 0, fill=wfoc if focused else wfg, alpha=.75)
            elif focused and st['motif'] == 'caribbean':
                rr(x + ww * .2, y + th * .16, ww * .6, th * .68, 2, fill=(232 / 255, 216 / 255, 180 / 255))
                rr(x + ww * .3, y + th * .42, ww * .4, max(2, th * .16), 1, fill=(42 / 255, 29 / 255, 20 / 255))
            else:
                rr(x + ww * .3, y + th * .42, ww * .4, max(2, th * .16), 1, fill=wfoc if focused else wfg, alpha=.8)
            for i in range(3 if focused else 2):
                rr(x + ww * .1, y + th + wh * (.12 + i * .16), ww * (.8 - i * .2), max(2, wh * .05), 1, fill=wfg, alpha=.32)

        window(w * .17, h * .25, w * .4, h * .42, False)
        window(w * .44, h * .37, w * .42, h * .4, True)
        cr.restore()

    def page_look(self):
        self.section('Color scheme')
        self.even([self.button('scheme-dark', 'Dark', lambda: self.set_scheme('dark'),
                               tip='Dark theme for GTK, Qt/Dolphin and apps'),
                   self.button('scheme-light', 'Light', lambda: self.set_scheme('light'),
                               tip='Light theme for GTK, Qt/Dolphin and apps')], 2)
        self.section('Dot-matrix')
        self.slider('dot-brightness', 'Text and icon brightness', 40, 140, 5, self.set_dot_brightness,
                    'Brightness of dot-matrix writing and LED icons')
        self.section('App windows')
        self.switches([
            self.switch('glass', 'See-through', self.set_glass, 'Show the background through every app'),
            self.switch('blur', 'Blur background', lambda on: dl.tune({('decorations', 'blur'): on}),
                        'Soften what is behind see-through apps, so text stays readable')])
        self.slider('see-through', 'Amount', 0, 70, 1, dl.see_through, 'How much of the background shows through apps')
        self.switches([
            self.switch('apps-ascii', 'ASCII in apps',
                        lambda on: dl.tune({('decorations', 'app_background'): 'ascii' if on else 'plain'}),
                        'Characters on the plain background of every app, never on its text or pictures'),
            self.switch('titles', 'Titles follow mouse', dl.follow_titles, TITLES)])
        self.slider('apps-strength', 'Strength', 10, 100, 1,
                    lambda v: dl.tune({('decorations', 'app_background_strength'): round(v / 100, 2)}),
                    'How clearly the characters in apps show')
        self.group('Window frames', 'frame')
        self.slider('ui-scale', 'UI text size', 80, 200, 5,
                    self.set_ui_scale,
                    'Text size for menus, settings and cards')
        self.slider('settings-font-scale', 'Settings text size', 70, 160, 5,
                    self.set_settings_font_scale,
                    'Text size of this Settings window, without changing its layout')
        self.switches([
            self.switch('cards-ascii', 'ASCII cards', lambda on: dl.set_pref('cards_ascii', on),
                        'Characters that follow the pointer here, on signs, and on every card and sheet you open'),
            self.switch('menu-ascii', 'ASCII menus', lambda on: dl.set_pref('menu_ascii', on),
                        dl.keys('Alt+D and every other list, drawn from characters that follow the pointer'))])
        self.section('Window animations')
        self.tunes('look')
        self.switches([
            self.switch('animate-windows', 'Animate windows', self.set_animate_windows,
                        'Open, close and move windows with a short pop and glide')])
        self.slider('animation-scale', 'Opening size', 80, 100, 1,
                    lambda v: dl.tune({('effects', 'animation_scale'): round(v / 100, 2)}),
                    'How large a window is when it opens: 100% only fades. 92% is a short pop')
        short_names = {'pop': 'Pop', 'fade': 'Fade', 'fold': 'Fold', 'burn': 'Burn',
                       'genie': 'Genie', 'drop': 'Drop', 'shatter': 'Shatter'}
        for key, title, prefix in (('open_animation', 'Open', 'open-'),
                                   ('close_animation', 'Close', 'close-')):
            row = Gtk.Box(spacing=8)
            row.append(label(title, 'dim', width_chars=6))
            grid = Gtk.Grid(column_spacing=4, row_spacing=4, column_homogeneous=True, hexpand=True)
            for i, (choice, text) in enumerate(dl.ANIMATION_STYLES):
                b = self.button(prefix + choice, short_names.get(choice, text),
                                lambda k=choice, which=key: self.set_window_animation(which, k),
                                cls='compact', tip=f'{title}: {text}')
                grid.attach(b, i % 4, i // 4, 1, 1)
            row.append(grid)
            self.body.append(row)
        self.section('App launcher')
        self.even([self.button('menu-style-' + key, text,
                               lambda k=key: self.do(lambda: dl.set_pref('menu_style', k)),
                               tip='Two columns: categories with icons on the left, apps on the right' if key == 'split' else 'Original single-column app list')
                   for key, text in dl.MENU_STYLES.items()], 2)
        self.section('Terminal')
        names = {'foot': 'Foot', 'kitty': 'Kitty', 'konsole': 'Konsole', 'alacritty': 'Alacritty',
                 'wezterm': 'WezTerm', 'ghostty': 'Ghostty', 'gnome-terminal': 'GNOME Terminal',
                 'xfce4-terminal': 'Xfce Terminal', 'xterm': 'XTerm'}
        self.terminals = dl.installed_terminals()
        if self.terminals:
            self.even([self.button('term-' + name, names.get(name, name),
                                   lambda n=name: self.do(lambda: dl.set_pref('terminal', n)),
                                   tip=f'Open {names.get(name, name)} with Super+Enter')
                       for name in self.terminals], 2)
        else:
            self.body.append(label('No terminal found. Install foot, kitty or konsole.', 'dim', wrap=True))
        self.slider('terminal-font-size', 'Text size', 8, 28, 1,
                    lambda v: dl.set_pref('terminal_font_size', int(round(v))),
                    'Text size for foot, the original terminal')
        self.section('New windows')
        self.placement = 'auto'
        self.even([
            self.button('place-auto', 'Beside a window', lambda: self.set_placement('auto'),
                        tip='New windows open beside the focused window. They can land off screen on a scrolled canvas.'),
            self.button('place-cursor', 'At the pointer', lambda: self.set_placement('cursor'),
                        tip='New windows open at the mouse pointer, whole inside the view.'),
            self.button('place-center', 'Middle', lambda: self.set_placement('center'),
                        tip='New windows open in the middle of the view, stepped off the other windows.'),
        ], 2)

    def page_display(self):
        self.section('Monitors', Gtk.Box(hexpand=True),
                     self.button('disp-refresh', 'Refresh', self.refresh_display, cls='quiet',
                                 tip='Detect connected monitors again'))
        self.disp_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.body.append(self.disp_box)
        self.body.append(label('Changes apply immediately in config.toml.', 'dim', wrap=True, max_width_chars=52))
        self.section('Screen lock and energy saving')
        self.even([self.button(f'disp-sleep-{n}', f'{n} min' if n else 'Off',
                               lambda n=n: self.do(lambda: run(AWM, 'sleep', 'after', n or 'off')),
                               tip=f'Lock the screen after {n} minutes without mouse and keys' if n else 'Never lock by itself')
                   for n in SLEEPS], len(SLEEPS))
        self.even([self.button(f'disp-screen-off-{n}', f'{n} min' if n else 'Off',
                               lambda n=n: self.do(lambda: run(AWM, 'screen', 'after', n or 'off')),
                               tip=f'Turn off the display after {n} minutes' if n else 'Never turn off automatically')
                   for n in SCREEN_OFFS], len(SCREEN_OFFS))
        self.switches([self.switch('disp-sleep-lock', 'Ask for password', lambda on: dl.set_pref('sleep_lock', on),
                                   'Only your password ends the sleep screen')])

    def refresh_display(self):
        while child := self.disp_box.get_first_child():
            self.disp_box.remove(child)
        st = dl.state() or {}
        outs = st.get('outputs') or []
        try:
            cfg_outs = {o.get('name'): o for o in tomllib.loads(CONFIG.read_text()).get('outputs', [])
                        if isinstance(o, dict) and o.get('name')}
        except (OSError, ValueError):
            cfg_outs = {}
        if not outs:
            self.disp_box.append(label('No monitor info available', 'dim'))
            return
        for out in outs:
            name = out.get('name') or 'output'
            size = out.get('size') or [0, 0]
            cur_scale = float(cfg_outs.get(name, {}).get('scale', out.get('scale', 1.0) or 1.0))
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=['row-card'])
            head = Gtk.Box(spacing=8)
            head.append(label(lang.own(name), 'section', hexpand=True))
            head.append(label(lang.own(f'{size[0]}×{size[1]}'), 'dim'))
            card.append(head)
            grid = Gtk.Grid(column_spacing=6, row_spacing=4, column_homogeneous=True)
            for i, sc in enumerate(DISPLAY_SCALES):
                b = Gtk.Button(child=label(f'{sc:g}×', xalign=.5))
                if abs(cur_scale - sc) < 0.05:
                    b.add_css_class('lit')
                b.set_hexpand(True)
                b.connect('clicked', lambda *_, n=name, s=sc: self.apply_output_scale(n, s))
                grid.attach(b, i, 0, 1, 1)
            card.append(grid)
            self.disp_box.append(card)

    def apply_output_scale(self, name, scale):
        def work():
            dl.set_output_scale(name, scale)
            GLib.idle_add(self.refresh_display)
        self.do(work)

    def page_network(self):
        self.wifi_asking = None
        self.section('Connection', Gtk.Box(hexpand=True),
                     self.button('net-scan', 'Refresh', lambda: self.refresh_network(True), cls='quiet',
                                 tip='Check network devices and scan for Wi-Fi networks again'))
        self.net_summary = label('Loading…', 'dim', wrap=True, max_width_chars=56)
        self.body.append(self.net_summary)

        self.section('Wi-Fi', Gtk.Box(hexpand=True),
                     self.button('net-wifi-card', 'Open card', lambda: self.start(AWMW, 'toggle', 'wifi'), cls='quiet',
                                 tip='Open the floating Wi-Fi card'))
        self.wifi_status = label('Loading…', 'dim')
        self.body.append(self.wifi_status)
        self.wifi_ask = Gtk.Box(spacing=6, visible=False)
        self.wifi_ask_label = label('', 'dim', ellipsize=Pango.EllipsizeMode.END)
        self.wifi_ask_pass = Gtk.PasswordEntry(placeholder_text='Password', show_peek_icon=True, hexpand=True)
        self.wifi_ask_pass.connect('activate', lambda *_: self._wifi_ask_connect())
        self.wifi_ask_connect_b = self.button('net-wifi-ask-connect', 'Connect', self._wifi_ask_connect, cls='lit')
        self.wifi_ask.append(self.wifi_ask_label)
        self.wifi_ask.append(self.wifi_ask_pass)
        self.wifi_ask.append(self.wifi_ask_connect_b)
        self.wifi_ask.append(self.button('net-wifi-ask-cancel', 'Cancel', self._wifi_ask_close, cls='quiet'))
        self.body.append(self.wifi_ask)
        self.wifi_manual = Gtk.Box(spacing=6, visible=False)
        self.wifi_ssid = Gtk.Entry(placeholder_text='Network name (SSID)', hexpand=True, css_classes=['search'])
        self.wifi_ssid.connect('activate', lambda *_: self._wifi_join_manual())
        self.wifi_manual.append(self.wifi_ssid)
        self.wifi_manual.append(self.button('net-wifi-join', 'Join', self._wifi_join_manual, cls='lit',
                                           tip='Connect to a hidden network'))
        self.body.append(self.wifi_manual)
        self.wifi_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.body.append(self.wifi_list)
        self.body.append(self.button('net-wifi-other', 'Join another network…', self._wifi_other_toggle, cls='quiet',
                                     tip='Type the name of a network that is not in the list'))

        self.section('Ethernet')
        self.eth_status = label('Loading…', 'dim', wrap=True, max_width_chars=56)
        self.body.append(self.eth_status)
        self.eth_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.body.append(self.eth_list)

        self.section('Bluetooth', Gtk.Box(hexpand=True),
                     self.button('net-bt-card', 'Open card', lambda: self.start(AWMW, 'toggle', 'bluetooth'), cls='quiet',
                                 tip='Open the floating Bluetooth card'),
                     self.button('net-bt-scan', 'Find devices', self.scan_bluetooth, cls='quiet',
                                 tip='Look for nearby Bluetooth devices'))
        self.bt_status = label('Loading…', 'dim')
        self.body.append(self.bt_status)
        self.bt_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.body.append(self.bt_list)
        self.bt_note = label('', 'dim', wrap=True, max_width_chars=56, visible=False)
        self.body.append(self.bt_note)
        self.bt_new_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.body.append(self.bt_new_list)
        self.net_last = None
        self.wifi_details_open = False
        self.wifi_share_open = False
        self.wifi_share_secret = None
        self.wifi_share_show = False
        self._share_loaded_for = None
        self.bt_details_mac = None
        self._qr_cache = {}

    @staticmethod
    def _note(widget, text):
        widget.set_text(text)
        return False

    @staticmethod
    def _clear(box):
        while child := box.get_first_child():
            box.remove(child)

    def _wifi_other_toggle(self):
        self.wifi_manual.set_visible(not self.wifi_manual.get_visible())
        if self.wifi_manual.get_visible():
            self.wifi_ssid.grab_focus()

    def _wifi_join_manual(self):
        ssid = self.wifi_ssid.get_text().strip()
        if ssid:
            self._ask_wifi_password(ssid)

    def _ask_wifi_password(self, ssid):
        self.wifi_asking = ssid
        self.wifi_ask_label.set_text(lang.own(f'Password for {ssid}'))
        self.wifi_ask_pass.set_text('')
        self.wifi_ask.set_visible(True)
        self.wifi_ask_pass.grab_focus()
        return False

    def _wifi_ask_connect(self):
        if not self.wifi_asking:
            return
        ssid, password = self.wifi_asking, self.wifi_ask_pass.get_text()
        self._wifi_ask_close()
        self._wifi_connect(ssid, password)

    def _wifi_ask_close(self):
        self.wifi_asking = None
        self.wifi_ask_pass.set_text('')
        self.wifi_ask.set_visible(False)

    def _wifi_connect(self, ssid, password=None):
        def work():
            why = dd.wifi_join(ssid, password)
            if why == 'password' and password is None:
                GLib.idle_add(self._ask_wifi_password, ssid)
            elif why == 'password':
                GLib.idle_add(self._note, self.wifi_status, 'Wrong password')
                GLib.idle_add(self._ask_wifi_password, ssid)
            elif why:
                GLib.idle_add(self._note, self.wifi_status, why)
            else:
                self.refresh_network()
        self.do(work)

    def _wifi_forget(self, ssid):
        def work():
            if not dd.wifi_forget(ssid):
                GLib.idle_add(self._note, self.wifi_status, 'Could not forget that network')
            self.refresh_network()
        self.do(work)

    def refresh_network(self, rescan=False):
        def work():
            wifi = dd.wifi(rescan=rescan)
            bt = dd.bluetooth()
            bt_ad = dd.bt_adapter()
            if bt is not None and bt_ad is not None:
                bt['adapter'] = bt_ad
                for dev in bt.get('devices') or []:
                    dev['info'] = dd.bt_info(dev['mac'])
            eth = dd.ethernet()
            eth_det = dd.ethernet_details()
            addr = dd.address()
            known = dd.known_networks()
            link = dd.wifi_link()
            saved = dd.wifi_saved()
            extra = {'link': link, 'saved': saved, 'bt_ad': bt_ad, 'eth_det': eth_det}
            GLib.idle_add(self._show_network, wifi, bt, eth, addr, known, extra)
        threading.Thread(target=work, daemon=True).start()

    def _redraw_network(self):
        if self.net_last:
            self._show_network(*self.net_last)

    def _toggle_wifi_details(self):
        self.wifi_details_open = not self.wifi_details_open
        if self.wifi_details_open:
            self.wifi_share_open = False
            self.wifi_share_secret = None
            self.wifi_share_show = False
            self._share_loaded_for = None
        self._redraw_network()

    def _toggle_bt_details(self, mac):
        self.bt_details_mac = None if self.bt_details_mac == mac else mac
        self._redraw_network()

    def _armed_button(self, text, tip, action, cls='quiet'):
        """A button that asks for a second click before it does something destructive."""
        b = Gtk.Button(child=label(text, xalign=.5), css_classes=cls.split(), tooltip_text=tip)
        state = {'armed': False}
        def clicked(_b):
            if state['armed']:
                state['armed'] = False
                action()
                return
            state['armed'] = True
            b.get_child().set_text('Confirm?')
            def reset():
                state['armed'] = False
                try:
                    b.get_child().set_text(text)
                except Exception:
                    pass
                return False
            GLib.timeout_add_seconds(4, reset)
        b.connect('clicked', clicked)
        return b

    def _copy_text(self, text, message):
        if not text:
            return
        try:
            Gdk.Display.get_default().get_clipboard().set(text)
            self.wifi_status.set_text(message)
        except Exception:
            self.wifi_status.set_text('Could not copy to the clipboard')

    def _net_info_row(self, caption, value, width=13, selectable=True):
        row = Gtk.Box(spacing=8)
        row.append(label(caption, 'value-label', width_chars=width))
        row.append(label(value or '—', hexpand=True, wrap=True, max_width_chars=36, selectable=selectable))
        return row

    @staticmethod
    def _qr_escape(s):
        for ch in ('\\', ';', ',', ':', '"'):
            s = s.replace(ch, '\\' + ch)
        return s

    def _wifi_qr_texture(self, payload):
        if payload in self._qr_cache:
            return self._qr_cache[payload]
        tex = None
        if shutil.which('qrencode'):
            try:
                p = subprocess.run(['qrencode', '-t', 'PNG', '-s', '4', '-m', '2', '-o', '-', payload],
                                   capture_output=True, timeout=5)
                if p.returncode == 0 and p.stdout:
                    loader = GdkPixbuf.PixbufLoader()
                    loader.write(p.stdout)
                    loader.close()
                    pix = loader.get_pixbuf()
                    if pix is not None:
                        tex = Gdk.Texture.new_for_pixbuf(pix)
            except Exception:
                tex = None
        if len(self._qr_cache) > 8:
            self._qr_cache.clear()
        self._qr_cache[payload] = tex
        return tex

    def _toggle_wifi_share(self, link, active):
        if self.wifi_share_open:
            self.wifi_share_open = False
            self.wifi_share_secret = None
            self.wifi_share_show = False
            self._share_loaded_for = None
            self._redraw_network()
            return
        self.wifi_share_open = True
        self.wifi_share_show = False
        self.wifi_share_secret = None
        self._share_loaded_for = None
        self._redraw_network()
        conn = link.get('connection') or active['ssid']
        def work():
            text = dd.wifi_secret(conn)
            if not text and conn != active['ssid']:
                text = dd.wifi_secret(active['ssid'])
            GLib.idle_add(self._share_loaded, active['ssid'], text or '')
        threading.Thread(target=work, daemon=True).start()

    def _share_loaded(self, ssid, text):
        self._share_loaded_for = ssid
        self.wifi_share_secret = text
        self._redraw_network()
        return False

    def _wifi_share_box(self, link, active):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        if self._share_loaded_for != active['ssid']:
            box.append(label('Reading the saved password…', 'dim'))
            return box
        secret = self.wifi_share_secret or ''
        if not secret:
            box.append(label('No saved password could be read for this network. Open networks have none; '
                             'otherwise NetworkManager may keep it for another user.',
                             'dim', wrap=True, max_width_chars=44))
            return box
        row = Gtk.Box(spacing=6)
        shown = secret if self.wifi_share_show else '•' * min(16, max(8, len(secret)))
        row.append(label(shown, 'secret', hexpand=True, wrap=True, selectable=self.wifi_share_show))
        show_b = Gtk.Button(child=label('Hide' if self.wifi_share_show else 'Show', xalign=.5), css_classes=['quiet'])
        show_b.connect('clicked', lambda *_: setattr(self, 'wifi_share_show', not self.wifi_share_show) or self._redraw_network())
        row.append(show_b)
        copy_b = Gtk.Button(child=label('Copy', xalign=.5), css_classes=['quiet'])
        copy_b.connect('clicked', lambda *_: self._copy_text(secret, 'Wi-Fi password copied'))
        row.append(copy_b)
        box.append(row)
        payload = f"WIFI:T:{'WPA' if active.get('secure') else 'nopass'};S:{self._qr_escape(active['ssid'])};P:{self._qr_escape(secret)};;"
        tex = self._wifi_qr_texture(payload)
        if tex is not None:
            pic = Gtk.Picture(paintable=tex, content_fit=Gtk.ContentFit.CONTAIN, width_request=150, height_request=150,
                              halign=Gtk.Align.START, css_classes=['qr'])
            box.append(pic)
            box.append(label('Scan with a phone camera to join this network.', 'dim', wrap=True, max_width_chars=44))
        else:
            box.append(label('QR code needs qrencode to be installed.', 'dim', wrap=True, max_width_chars=44))
        return box

    def _wifi_details_box(self, link, active):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, css_classes=['row-card'])
        card.append(label('CONNECTION DETAILS', 'value-label'))
        rows = (('Interface', link.get('interface') or '—'),
                ('BSSID', link.get('bssid') or '—'),
                ('IPv4 address', ', '.join(link.get('ipv4') or []) or '—'),
                ('IPv6 address', ', '.join((link.get('ipv6') or [])[:2]) or '—'),
                ('Gateway', link.get('gateway') or '—'),
                ('DNS', ', '.join(link.get('dns') or []) or '—'),
                ('Security', lang.own(link.get('security') or ('Open' if not active.get('secure') else 'Protected'))))
        for caption, value in rows:
            card.append(self._net_info_row(caption, value))
        actions = Gtk.Box(spacing=6)
        share = Gtk.Button(child=label('Hide Wi-Fi share' if self.wifi_share_open else 'Share Wi-Fi', xalign=.5),
                           css_classes=['quiet'])
        share.connect('clicked', lambda *_: self._toggle_wifi_share(link, active))
        actions.append(share)
        ip = (link.get('ipv4') or [''])[0]
        copy_ip = Gtk.Button(child=label('Copy IPv4', xalign=.5), css_classes=['quiet'])
        copy_ip.set_sensitive(bool(ip))
        copy_ip.connect('clicked', lambda *_: self._copy_text(ip, 'IP address copied'))
        actions.append(copy_ip)
        card.append(actions)
        if self.wifi_share_open:
            card.append(self._wifi_share_box(link, active))
        return card

    def _show_network(self, wifi, bt, eth, addr, known, extra=None):
        self.net_last = (wifi, bt, eth, addr, known, extra)
        extra = extra or {}
        link = extra.get('link')
        saved = extra.get('saved') or []
        eth_det = extra.get('eth_det')
        for box in (self.wifi_list, self.eth_list, self.bt_list, self.bt_new_list):
            self._clear(box)

        bits = []
        if addr:
            bits.append(f'Internet on {addr[1]} · {addr[0]}')
        active = next((n for n in (wifi or {}).get('networks') or [] if n['active']), None)
        if active:
            bits.append(f"Wi-Fi {active['ssid']} · {active['signal']}%")
        elif wifi and wifi['on']:
            bits.append('Wi-Fi on · not connected')
        for dev in eth or []:
            if dev['state'].startswith('connected') and dev['address']:
                bits.append(f"Ethernet {dev['device']} · {dev['address']}")
        self.net_summary.set_text('\n'.join(bits) if bits else 'Not connected')

        if wifi is None:
            self.wifi_status.set_text('No Wi-Fi adapter, or NetworkManager is not running')
        else:
            on, nets = wifi['on'], wifi.get('networks') or []
            active = next((n for n in nets if n['active']), None)
            self.wifi_status.set_text(
                f"{'Connected to ' + active['ssid'] if active else 'Not connected'} · {len(nets)} network(s) in range"
                if on else 'Wi-Fi is off')
            toggle_b = Gtk.Button(child=label('Turn off Wi-Fi' if on else 'Turn on Wi-Fi', xalign=.5))
            toggle_b.connect('clicked', lambda *_: self.do(lambda: (dd.wifi_power(not on), self.refresh_network())))
            self.wifi_list.append(toggle_b)
            for net in nets[:12]:
                row = Gtk.Box(spacing=8, css_classes=['row-card'])
                row.append(label(lang.own(net['ssid']), hexpand=True, ellipsize=Pango.EllipsizeMode.END))
                kind = 'secured' if net['secure'] else 'open'
                row.append(label(lang.own(f"{net['signal']}% · {kind}"), 'dim'))
                if net['active']:
                    details = Gtk.Button(child=label('Hide' if self.wifi_details_open else 'Details', xalign=.5),
                                         css_classes=['quiet'], tooltip_text='Interface, addresses, DNS and Wi-Fi sharing')
                    details.connect('clicked', lambda *_: self._toggle_wifi_details())
                    row.append(details)
                    act = Gtk.Button(child=label('Disconnect', xalign=.5), css_classes=['lit'])
                    act.connect('clicked', lambda *_: self.do(lambda: (dd.wifi_leave(), self.refresh_network())))
                    row.append(act)
                else:
                    act = Gtk.Button(child=label('Connect', xalign=.5))
                    if net['secure'] and net['ssid'] not in known:
                        act.connect('clicked', lambda *_, s=net['ssid']: self._ask_wifi_password(s))
                    else:
                        act.connect('clicked', lambda *_, s=net['ssid']: self._wifi_connect(s))
                    row.append(act)
                if net['ssid'] in known:
                    forget = self._armed_button('Forget', 'Remove the saved password of this network',
                                                lambda s=net['ssid']: self._wifi_forget(s))
                    row.append(forget)
                self.wifi_list.append(row)
                if net['active'] and self.wifi_details_open and link and link.get('ssid') == net['ssid']:
                    self.wifi_list.append(self._wifi_details_box(link, net))
            if saved:
                self.wifi_list.append(label('SAVED NETWORKS', 'value-label', margin_top=6))
                for name in saved[:8]:
                    row = Gtk.Box(spacing=8, css_classes=['row-card'])
                    row.append(label(name, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
                    row.append(self._armed_button('Forget', 'Remove this saved network profile',
                                                  lambda n=name: self._wifi_forget(n)))
                    self.wifi_list.append(row)
                self.wifi_list.append(label('Saved passwords stay in NetworkManager. Forget removes the profile; '
                                            'open Wi-Fi details for share and QR.', 'dim', wrap=True,
                                            max_width_chars=48))

        if eth is None:
            self.eth_status.set_text('NetworkManager is not running' if not addr else '')
        elif not eth:
            self.eth_status.set_text('No Ethernet adapter')
        else:
            up = sum(1 for d in eth if d['state'].startswith('connected'))
            self.eth_status.set_text('Connected' if up else 'No cable link')
            blocks, profiles = eth_det if eth_det else ([], [])
            by_dev = {b.get('device'): b for b in blocks}
            for dev in eth:
                info = by_dev.get(dev['device'], {})
                connected = dev['state'].startswith('connected')
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=['row-card'])
                row = Gtk.Box(spacing=8)
                row.append(label(lang.own(dev['device']), hexpand=True, ellipsize=Pango.EllipsizeMode.END))
                row.append(label('Connected' if connected else lang.own(dev['state'] or 'unknown'), 'dim'))
                act = Gtk.Button(child=label('Disconnect' if connected else 'Connect', xalign=.5), css_classes=['quiet'])
                act.connect('clicked', lambda *_, d=dev['device'], c=connected: self.do(
                    lambda: (dd.ethernet_connect(d, not c), self.refresh_network())))
                row.append(act)
                card.append(row)
                card.append(self._net_info_row('Connection', dev['connection'] or '—'))
                card.append(self._net_info_row('IPv4 address', dev['address'] or ', '.join(info.get('ipv4') or [])))
                card.append(self._net_info_row('IPv6 address', ', '.join((info.get('ipv6') or [])[:2])))
                card.append(self._net_info_row('Gateway', info.get('gateway')))
                card.append(self._net_info_row('DNS', ', '.join(info.get('dns') or [])))
                card.append(self._net_info_row('MAC address', dev.get('mac') or info.get('mac')))
                card.append(self._net_info_row('Link speed', info.get('speed')))
                btn_row = Gtk.Box(spacing=6)
                copy_b = Gtk.Button(child=label('Copy IPv4', xalign=.5), css_classes=['quiet'])
                copy_b.set_sensitive(bool(dev['address']))
                copy_b.connect('clicked', lambda *_, ip=dev['address']: self._copy_text(ip, 'IP address copied'))
                btn_row.append(copy_b)
                card.append(btn_row)
                if profiles:
                    card.append(label('SAVED PROFILES', 'value-label', margin_top=4))
                    prow = Gtk.Box(spacing=4)
                    for prof in profiles[:3]:
                        b = Gtk.Button(child=label(prof, xalign=.5, ellipsize=Pango.EllipsizeMode.END, max_width_chars=14),
                                       css_classes=['quiet'], tooltip_text=f'Connect the profile {prof}')
                        b.connect('clicked', lambda *_, p=prof: self.do(
                            lambda: (dd.ethernet_activate(p), self.refresh_network())))
                        prow.append(b)
                    card.append(prow)
                self.eth_list.append(card)

        if bt is None:
            self.bt_status.set_text('No Bluetooth adapter')
        else:
            on = bt['on']
            devs = bt.get('devices') or []
            bt_ad = bt.get('adapter') or extra.get('bt_ad')
            text = (f"On · {len(devs)} paired device(s)" if devs else 'On · no paired device') if on else 'Bluetooth is off'
            if bt_ad:
                if bt_ad.get('address'):
                    text += f" · {bt_ad.get('alias') or 'Bluetooth'} ({bt_ad['address']})"
                if bt_ad.get('discoverable'):
                    text += ' · discoverable'
            self.bt_status.set_text(text)
            toggle_b = Gtk.Button(child=label('Turn off Bluetooth' if on else 'Turn on Bluetooth', xalign=.5))
            toggle_b.connect('clicked', lambda *_: self.do(lambda: (dd.bt_power(not on), self.refresh_network())))
            self.bt_list.append(toggle_b)
            if bt_ad and bt_ad.get('tool'):
                disc = Gtk.Box(spacing=8, css_classes=['row-card'],
                               tooltip_text='Let nearby devices find this computer while Bluetooth is on')
                disc.append(label('Discoverable', hexpand=True))
                sw = Gtk.Switch(active=bool(bt_ad.get('discoverable')), valign=Gtk.Align.CENTER)
                sw.set_sensitive(bool(on))
                sw.connect('notify::active', lambda w, _: self.do(
                    lambda: (dd.bt_set_discoverable(w.get_active()), self.refresh_network())))
                disc.append(sw)
                self.bt_list.append(disc)
            for dev in devs[:10]:
                info = dev.get('info') or {}
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=['row-card'])
                row = Gtk.Box(spacing=8)
                bat = f" · {dev['battery']}%" if dev.get('battery') is not None else ''
                row.append(label(lang.own(dev['name'] + bat), hexpand=True, ellipsize=Pango.EllipsizeMode.END))
                row.append(label('Connected' if dev['connected'] else 'Paired', 'dim'))
                act = Gtk.Button(child=label('Disconnect' if dev['connected'] else 'Connect', xalign=.5),
                                 css_classes=['lit'] if dev['connected'] else [])
                act.connect('clicked', lambda *_, m=dev['mac'], c=dev['connected']: self.do(
                    lambda: (dd.bt_connect(m, not c), self.refresh_network())))
                row.append(act)
                forget = self._armed_button('Forget', 'Unpair and remove this device',
                                            lambda m=dev['mac']: self.do(
                                                lambda: (dd.bt_remove(m), self.refresh_network())))
                row.append(forget)
                card.append(row)
                if info or bt_ad:
                    opened = self.bt_details_mac == dev['mac']
                    info_b = Gtk.Button(child=label('Hide details' if opened else 'Details', xalign=.5),
                                        css_classes=['quiet'], tooltip_text='Adapter details for this device')
                    info_b.connect('clicked', lambda *_, m=dev['mac']: self._toggle_bt_details(m))
                    card.append(info_b)
                    if opened:
                        card.append(self._net_info_row('Address', dev['mac']))
                        card.append(self._net_info_row('Name', info.get('name') or info.get('alias') or dev['name']))
                        if info.get('class') or info.get('icon'):
                            card.append(self._net_info_row('Type', ' · '.join(
                                x for x in (info.get('class'), info.get('icon')) if x)))
                        if info.get('battery') is not None:
                            card.append(self._net_info_row('Battery', f"{info['battery']}%"))
                        if info.get('rssi') is not None:
                            card.append(self._net_info_row('Signal', f"{info['rssi']} dBm"))
                        trusted = info.get('trusted') == 'yes'
                        card.append(self._net_info_row('Trusted', 'Yes' if trusted else 'No'))
                        card.append(self._net_info_row('Connected', 'Yes' if dev['connected'] else 'No'))
                        if bt_ad and bt_ad.get('tool'):
                            trust_b = Gtk.Button(child=label('Forget trust' if trusted else 'Trust device', xalign=.5),
                                                 css_classes=['quiet'])
                            trust_b.connect('clicked', lambda *_, m=dev['mac'], t=trusted: self.do(
                                lambda: (dd.bt_trust(m, not t), self.refresh_network())))
                            card.append(trust_b)
                self.bt_list.append(card)
        return False

    def scan_bluetooth(self):
        self._clear(self.bt_new_list)
        self.bt_note.set_visible(True)
        self.bt_note.set_text('Looking for nearby devices…')

        def work():
            GLib.idle_add(self._show_bt_new, dd.bt_scan(6))
        threading.Thread(target=work, daemon=True).start()

    def _show_bt_new(self, found):
        self._clear(self.bt_new_list)
        if not found:
            self.bt_note.set_text('No new device answered. Keep the device in pairing mode and try again.')
            return False
        self.bt_note.set_text('Click Pair, then confirm on the device.')
        for dev in found[:8]:
            row = Gtk.Box(spacing=8, css_classes=['row-card'])
            row.append(label(lang.own(dev['name']), hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            pair = Gtk.Button(child=label('Pair', xalign=.5))
            pair.connect('clicked', lambda *_, m=dev['mac']: self._bt_pair(m))
            row.append(pair)
            self.bt_new_list.append(row)
        return False

    def _bt_pair(self, mac):
        self.bt_note.set_text('Pairing…')

        def work():
            ok = dd.bt_pair(mac)
            GLib.idle_add(self._note, self.bt_note, 'Paired' if ok else 'Pairing failed')
            self.refresh_network()
        self.do(work)

    def page_keys(self):
        self.section('Shortcuts', Gtk.Box(hexpand=True),
                     self.button('keys-card', 'Open card', lambda: self.start(AWM, 'sheet'), cls='quiet',
                                 tip='Open the floating keyboard reference'))
        self.keys_filter = Gtk.Entry(placeholder_text='Filter shortcuts…', css_classes=['search'])
        self.keys_filter.connect('changed', lambda *_: self.refresh_keys())
        self.body.append(self.keys_filter)
        self.keys_status = label('Click Edit to change a shortcut in config.toml', 'dim')
        self.body.append(self.keys_status)
        self.keys_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.body.append(self.keys_box)

    def refresh_keys(self):
        while child := self.keys_box.get_first_child():
            self.keys_box.remove(child)
        try:
            kbs = tomllib.loads(CONFIG.read_text()).get('keybindings', {})
        except (OSError, ValueError):
            kbs = {}
        q = self.keys_filter.get_text().strip().lower()
        for key, action in kbs.items():
            if key.lower().startswith('xf86'):
                continue
            _, desc = keysheet.describe(str(action))
            if q and q not in key.lower() and q not in desc.lower():
                continue
            row = Gtk.Box(spacing=8, css_classes=['row-card'])
            row.append(label(desc, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            entry = Gtk.Entry(text=key, width_chars=16, css_classes=['search'])
            entry.set_visible(False)
            kbd = label(lang.own(key), 'kbd')
            row.append(kbd)
            row.append(entry)
            edit_b = Gtk.Button(child=label('Edit', xalign=.5), css_classes=['quiet'])

            def toggle_edit(_b, k=key, a=str(action), e=entry, l=kbd, btn=edit_b):
                if not e.get_visible():
                    l.set_visible(False)
                    e.set_visible(True)
                    btn.get_child().set_text('Save')
                    e.grab_focus()
                else:
                    new_k = e.get_text().strip()
                    if new_k and new_k != k:
                        def save():
                            ok = dl.set_keybinding(k, new_k, a)
                            GLib.idle_add(self._key_saved, ok, new_k)
                        self.do(save)
                    else:
                        e.set_visible(False)
                        l.set_visible(True)
                        btn.get_child().set_text('Edit')
            edit_b.connect('clicked', toggle_edit)
            row.append(edit_b)
            self.keys_box.append(row)

    def _key_saved(self, ok, new_k):
        self.keys_status.set_text(f'Saved: {new_k}' if ok else 'Invalid shortcut (kept previous)')
        if ok:
            self.refresh_keys()
        return False

    def page_mouse(self):
        self.pointer = None
        self.arrows = {}
        found = pointers.themes(ROOT)
        mine = [n for n in found if n.startswith(pointers.PREFIX)]

        def choices(names, columns, high):
            buttons = []
            for name in names:
                pic = Preview(high)
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
                box.append(pic)
                text = found.get(name, 'System')
                text = text if name in mine or name == 'none' else lang.own(text)
                box.append(label(text, 'shape', xalign=.5, ellipsize=Pango.EllipsizeMode.END, max_width_chars=12))
                about = pointers.STYLES.get(name.removeprefix(pointers.PREFIX), ('', text))[1]
                b = Gtk.Button(child=box, css_classes=['thumb'], tooltip_text=about)
                b.connect('clicked', lambda *_, n=name: self.set_pointer(theme=n))
                self.controls['ptr-' + name] = b
                self.arrows[name] = pic, high
                buttons.append(b)
            self.even(buttons, columns, 2)
        self.section('Drawn with characters', label('open apps change when reopened', 'dim'))
        choices(mine, 7, 34)
        self.section('Size')
        self.even([self.button(f'ptr-size-{n}', text, lambda n=n: self.set_pointer(size=n), tip=f'{n} pixels')
                   for n, text in SIZES.items()], 4)
        named = label('move over these', 'dim')
        self.section('Try it', named)
        self.trial = {}
        cells = []
        for shape, text in SHAPES.items():
            pic = Preview(40)
            pic.set_cursor_from_name(shape)
            over = Gtk.EventControllerMotion()
            over.connect('enter', lambda *_, t=text: named.set_text(t))
            over.connect('leave', lambda *_: named.set_text('move over these'))
            pic.add_controller(over)
            self.trial[shape] = pic
            cells.append(pic)
        self.even(cells, len(cells))
        self.section('Behaviour')
        self.switches([
            self.switch('hover', 'Hover focus', lambda on: dl.tune({('', 'focus_follows_mouse'): on}),
                        'Focus the window under the pointer without clicking'),
            self.switch('edge', 'Edge pan', lambda on: run(AWM, 'pan', 'on' if on else 'off'),
                        'Move the view when the pointer reaches a screen edge'),
            self.switch('center-snap', 'Magnetic centre',
                        lambda on: dl.tune({('navigation', 'center_snap'): on}),
                        'When the view comes to rest after a pan, a window near the middle of the screen snaps to the exact centre')])
        self.section('Installed on this computer')
        choices(['none', *(n for n in found if n not in mine)], 4, 28)

    def page_control(self):
        self.group('Motion', 'motion')
        mute = self.button('mute', '', self.mute, cls='quiet mute', tip='Mute or unmute')
        mute.get_child().set_width_chars(5)
        mute.get_child().set_xalign(1)
        self.section('Sound and screen')
        self.sound_card = self.card
        self.volume_row = self.slider('volume', 'Volume', 0, 100, 1, lambda v: dd.level('volume', v),
                                      'Speaker volume', side=mute)
        self.light_row = self.slider('brightness', 'Brightness', 5, 100, 1, lambda v: dd.level('brightness', v),
                                     'Screen brightness')
        self.section('Power')
        self.power_card = self.card
        tips = {'power-saver': 'Longest battery life', 'balanced': 'The everyday setting',
                'performance': 'Full speed, more heat and noise'}
        self.even([self.button('power-' + key, text, lambda k=key: self.set_power(k), tip=tips[key])
                   for key, text in POWER.items()], 3)
        self.power_row = self.body.get_last_child()
        for widget in (self.sound_card, self.volume_row, self.light_row, self.power_card, self.power_row):
            widget.set_visible(False)
        self.section('Connections')
        self.even([self.button('net-wifi', 'Wi-Fi', lambda: self.start(AWMW, 'toggle', 'wifi'), 'wifi', tip='Networks nearby'),
                   self.button('net-bluetooth', 'Bluetooth', lambda: self.start(AWMW, 'toggle', 'bluetooth'), 'bluetooth',
                               tip='Headphones and other devices'),
                   self.button('awake', 'Keep awake', self.awake, 'coffee',
                               tip='Hold off lock, screen-off and sleep until you switch it off')], 3)
        self.switches([self.switch('awake-lid', 'Awake with lid closed', self.awake_lid,
                                   'Keep awake also holds when you close the laptop. '
                                   'It stays unlocked and warm: not for in a bag')])
        self.body.get_last_child().set_visible(dd.has_lid())

        self.section('Sleep screen', self.button('sleep-now', 'Show it', lambda: self.start(AWM, 'sleep'), cls='quiet',
                                                 tip='A scene that follows the mouse. A key or a click ends it'))
        self.even([self.button(f'sleep-{n}', f'{n} min' if n else 'Off', lambda n=n: self.do(lambda: run(AWM, 'sleep', 'after', n or 'off')),
                               tip=f'Comes after {n} minutes without mouse and keys. Your apps run on' if n else 'Never by itself')
                   for n in SLEEPS], len(SLEEPS))
        self.sleep_row = self.body.get_last_child()
        self.sleep_row.set_visible(dl.is_session())
        self.switches([self.switch('sleep-lock', 'Ask for password', lambda on: dl.set_pref('sleep_lock', on),
                                   'Only your password ends the sleep screen')])
        self.section('Screen off', self.button('screen-off-now', 'Turn off',
                                               lambda: self.start(AWM, 'screen', 'off'), cls='quiet',
                                               tip='Turn off the display right now'))
        self.even([self.button(f'screen-off-{n}', f'{n} min' if n else 'Off',
                               lambda n=n: self.do(lambda: run(AWM, 'screen', 'after', n or 'off')),
                               tip=f'Turn off the display after {n} minutes of inactivity' if n else 'Never turn off automatically')
                   for n in SCREEN_OFFS], len(SCREEN_OFFS))

    def page_notifications(self):
        self.section('Notification banners', Gtk.Box(hexpand=True),
                     self.button('notif-preview', 'Preview notification', self.preview_notice, cls='quiet',
                                 tip='Show a test notification'))
        self.notif_status = label('Loading…', 'dim', wrap=True, max_width_chars=54)
        self.body.append(self.notif_status)
        for box in (
            self.switch('notices', 'Draw notifications with AsciiWm', self.set_notices,
                        'Show app notifications at the top right, drawn in characters'),
            self.switch('dnd', 'Do Not Disturb',
                        lambda on: self.do(lambda: dl.set_pref('dnd', bool(on))),
                        'Hide new notification banners until this is switched off'),
            self.switch('notice-chime', 'Play a soft chime',
                        lambda on: self.do(lambda: dl.set_pref('notice_chime', bool(on))),
                        'Play a quiet sound when a new notification arrives'),
        ):
            self.body.append(box)
        self.body.append(label('Do Not Disturb keeps new banners away. Chime and preview belong to the '
                               'notifications drawn by AsciiWm; another program keeps its own settings.',
                               'dim', wrap=True, max_width_chars=54))

    def set_notices(self, on):
        self.do(lambda: (dl.set_pref('notices', bool(on)), run(AWM, 'notices', 'on' if on else 'off')))

    def preview_notice(self):
        def work():
            cmd = (['gdbus', 'call', '--session', '--dest', 'org.freedesktop.Notifications',
                    '--object-path', '/org/freedesktop/Notifications', '--method',
                    'org.freedesktop.Notifications.Notify', 'AsciiWm', '0', '', 'Hello',
                    'Notifications look like this.', '@as []', '@a{sv} {}', '4000']
                   if shutil.which('gdbus') else [AWM, 'notices', 'test'])
            try:
                subprocess.run(cmd, env=CHILD_ENV, timeout=6, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                pass
        threading.Thread(target=work, daemon=True).start()

    def page_battery(self):
        self.battery_info = None
        self.section('Battery', self.button('bat-refresh', 'Refresh', self.refresh_battery, cls='quiet',
                                           tip='Read the battery again'))
        self.bat_summary = label('Loading…', 'dim', wrap=True, max_width_chars=54)
        self.body.append(self.bat_summary)
        self.bat_fields = {}
        for key, caption in (('charge', 'Current charge'), ('status', 'Status'), ('health', 'Battery health'),
                             ('rate', 'Charge rate'), ('cycles', 'Charge cycles'), ('model', 'Battery model')):
            row = Gtk.Box(spacing=10)
            row.append(label(caption, 'value-label', width_chars=15))
            val = label('—', '', hexpand=True, wrap=True, max_width_chars=34)
            row.append(val)
            self.body.append(row)
            self.bat_fields[key] = (row, val)
        self.section('Power mode')
        tips = {'power-saver': 'Longest battery life', 'balanced': 'The everyday setting',
                'performance': 'Full speed, more heat and noise'}
        self.even([self.button('bat-power-' + key, text, lambda k=key: self.set_power(k), tip=tips[key])
                   for key, text in POWER.items()], 3)
        self.bat_power_row = self.body.get_last_child()
        self.section('Sleep and power saving')
        self.even([self.button(f'bat-sleep-{n}', f'{n} min' if n else 'Off',
                               lambda n=n: self.do(lambda: run(AWM, 'sleep', 'after', n or 'off')),
                               tip=f'Lock the screen after {n} minutes without mouse and keys' if n else 'Never lock by itself')
                   for n in SLEEPS], len(SLEEPS))
        self.even([self.button(f'bat-screen-off-{n}', f'{n} min' if n else 'Off',
                               lambda n=n: self.do(lambda: run(AWM, 'screen', 'after', n or 'off')),
                               tip=f'Turn off the display after {n} minutes' if n else 'Never turn off automatically')
                   for n in SCREEN_OFFS], len(SCREEN_OFFS))
        self.switches([self.switch('bat-sleep-lock', 'Ask for password', lambda on: dl.set_pref('sleep_lock', on),
                                   'Only your password ends the sleep screen')])
        self.body.append(label('Battery charge, health and rate come from the kernel battery files in '
                               '/sys/class/power_supply. Power mode needs power-profiles-daemon.',
                               'dim', wrap=True, max_width_chars=54))

    def refresh_battery(self):
        self.battery_info = dd.battery_details()
        self.show_battery(self.battery_info)
        self.wake.set()

    def show_battery(self, data):
        data = data or {'present': False, 'plugged': False}
        if not data.get('present'):
            self.bat_summary.set_text(('Connected to AC power · ' if data.get('plugged') else 'On battery · ') +
                                      'No internal battery detected on this computer.')
            for row, _val in self.bat_fields.values():
                row.set_visible(False)
            return
        pct = data.get('pct')
        status = data.get('status') or 'Unknown'
        extra = ' · plugged in' if data.get('plugged') and not data.get('charging') else ''
        self.bat_summary.set_text(f'{pct if pct is not None else "—"}% · {status}{extra}')
        values = {
            'charge': f'{pct}%' if pct is not None else '—',
            'status': status,
            'health': f"{data['health']}%" if data.get('health') is not None else '—',
            'rate': f"{data['watts']:.2f} W" if data.get('watts') is not None else '—',
            'cycles': str(data['cycles']) if data.get('cycles') is not None else '—',
            'model': ' · '.join(p for p in (data.get('manufacturer'), data.get('model'), data.get('technology')) if p) or '—',
        }
        for key, (row, val) in self.bat_fields.items():
            row.set_visible(True)
            val.set_text(values[key])

    def _gallery_width(self):
        sc = max(1.0, self.scale)
        u = lambda n: round(n * .87 * sc)  # noqa: E731
        # Page side padding, card padding, borders, and 2 px spare so the
        # gallery panel cannot widen the window.
        return max(320, round(WIDTH * sc) - 2 * u(22) - 2 * u(15) - 6)

    def page_widgets(self):
        part = lambda n: lambda on: run(AWM, 'widgets', 'on' if on else 'off', n)  # noqa: E731
        self.section('Widgets', label('add, size, settings and copies', 'dim'))
        self.gallery_view = None
        self.gallery_box = Gtk.Box(css_classes=['gallery'])
        self.gallery_placeholder = label('Loading widgets…', 'dim')
        self.gallery_box.append(self.gallery_placeholder)
        self.gallery_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                                 vscrollbar_policy=Gtk.PolicyType.NEVER,
                                                 propagate_natural_height=True,
                                                 propagate_natural_width=False,
                                                 min_content_width=self._gallery_width())
        self.gallery_scroll.set_child(self.gallery_box)
        self.gallery_scroll.set_overflow(Gtk.Overflow.HIDDEN)
        self.body.append(self.gallery_scroll)
        self.section('On screen')
        self.switches([self.switch('dock', 'Dock', part('dock'), 'Show the app dock'),
                       self.switch('hud', 'Small clock', part('hud'), 'Show the pinned clock')])
        self.body.append(self.switch('dock-auto-hide', 'Hide the dock automatically',
                                     lambda on: dl.set_dock_hide_mode('auto' if on else 'off'),
                                     'Move the pointer to the bottom edge to show the dock again'))
        self.body.append(self.switch('dock-smart-hide', 'Hide the dock only when a window is in the way',
                                     lambda on: dl.set_dock_hide_mode('smart' if on else 'off'),
                                     'The dock stays visible unless a window overlaps it'))
        self.slider('dock-scale', 'Dock size', 60, 140, 5, lambda v: dl.set_pref('dock_scale', round(v)),
                    'Size of the app dock: 60% to 140%')
        self.dock_quick = {}
        self.dock_pins = []
        self.dock_apps = []
        self.dock_app_infos = None
        self.dock_add_expanded = False
        self.dock_pins_shown = None
        self.dock_pin_note = label('', 'dim')
        self.section('Pinned apps', self.dock_pin_note)
        self.body.append(label('Pin apps to the dock, reorder them with the arrows, or right-click an icon in the dock.',
                               'dim', wrap=True, max_width_chars=48))
        quick = []
        for key, (name, _icons) in dl.FAVORITE_SHORTCUTS.items():
            b = self.button('dockpin-' + key.replace('+', '-'), name,
                            lambda k=key: self.do(lambda: dl.toggle_dock_pin(k)),
                            tip=f'Pin {name} to the dock')
            quick.append(b)
            self.dock_quick[key] = b
        self.even(quick, 3)
        self.dock_pinned_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.body.append(self.dock_pinned_box)
        self.body.append(self.button('dock-add', 'Add an installed app', self.toggle_dock_apps))
        self.dock_apps_search = Gtk.Entry(placeholder_text='Search apps', css_classes=['search'])
        self.dock_apps_search.connect('changed', lambda e: self.filter_dock_apps(e.get_text()))
        self.dock_apps_search.set_visible(False)
        self.dock_apps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.dock_apps_scroll = Gtk.ScrolledWindow(vexpand=False, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                                    min_content_height=180, max_content_height=230)
        self.dock_apps_scroll.set_child(self.dock_apps_box)
        self.dock_apps_scroll.set_visible(False)
        self.body.append(self.dock_apps_search)
        self.body.append(self.dock_apps_scroll)
        self.refresh_dock_pins(force=True)
        self.dock_layouts_shown = None
        self.dock_layout_note = label('', 'dim')
        self.section('Dock layouts', self.dock_layout_note)
        self.body.append(label('Save the current dock row (apps, folders and separators) under a name and load it later.',
                               'dim', wrap=True, max_width_chars=48))
        row = Gtk.Box(spacing=8)
        self.dock_layout_entry = Gtk.Entry(placeholder_text='Layout name', css_classes=['search'], hexpand=True)
        try:
            self.dock_layout_entry.set_max_length(32)
        except Exception:
            pass
        row.append(self.dock_layout_entry)
        row.append(self.button('dock-layout-save', 'Save current', self.save_dock_layout_named))
        self.body.append(row)
        self.dock_layouts_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.body.append(self.dock_layouts_box)
        self.refresh_dock_layouts(force=True)
        self.section('Scratchpads', label('lit = in view', 'dim'))
        icons = {'terminal': 'terminal', 'calc': 'calculate', 'files': 'folder', 'notes': 'edit_note'}
        self.even([self.button('pad-' + n, n.capitalize(), lambda n=n: self.start(AWM, 'scratchpad', n),
                               icons.get(n, '')) for n in dl.SCRATCHPADS], 4)
        self.section('Where widgets open', label('lit = chosen', 'dim'))
        self.even([
            self.button('wplace-center', 'Middle of the screen', lambda: self.set_widget_placement('center'),
                        tip='Open each widget in the middle of the screen'),
            self.button('wplace-beside', 'Beside a window', lambda: self.set_widget_placement('beside'),
                        tip='Open each widget next to the focused window'),
            self.button('wplace-previous', 'Previous position', lambda: self.set_widget_placement('previous'),
                        tip='Open each widget where you left it last time'),
        ], 3)

    def ensure_gallery(self):
        """Build the widget gallery the first time its page is opened."""
        if self.gallery_view is not None or not hasattr(self, 'gallery_box'):
            return
        from gallery import GalleryPanel, gallery_css
        if hasattr(self, 'gallery_style'):
            self.gallery_style.load_from_string(gallery_css(self.scale))
        placeholder = getattr(self, 'gallery_placeholder', None)
        if placeholder is not None:
            self.gallery_box.remove(placeholder)
            self.gallery_placeholder = None
        view = GalleryPanel(overlay=False)
        # Fit the gallery in the page card instead of its own 960 px panel width.
        avail = self._gallery_width()
        side = view.panel.get_first_child()
        if side is not None:
            sc = max(1.0, self.scale)
            side_w = min(round(270 * sc), max(182, int(avail * .36)))
            side.set_size_request(max(140, side_w - 12), -1)
        view.panel_w = avail
        view.panel.set_size_request(avail, -1)
        self.gallery_view = view
        self.gallery_box.append(view.panel)

    def toggle_dock_apps(self):
        self.dock_add_expanded = not self.dock_add_expanded
        if self.dock_add_expanded and self.dock_app_infos is None:
            self.load_dock_apps()
        self.dock_apps_search.set_visible(self.dock_add_expanded)
        self.dock_apps_scroll.set_visible(self.dock_add_expanded)
        self._text(self.controls['dock-add'].get_child(),
                   'Hide installed apps' if self.dock_add_expanded else 'Add an installed app')
        self.touch(.2)

    def load_dock_apps(self):
        self.dock_app_infos = []
        seen = set()
        try:
            infos = sorted(Gio.AppInfo.get_all(), key=lambda a: (a.get_display_name() or '').casefold())
        except Exception:
            infos = []
        for info in infos:
            ident = info.get_id() or ''
            if not ident or ident in seen:
                continue
            try:
                if not info.should_show() or not info.get_commandline():
                    continue
            except Exception:
                continue
            key = 'app:' + ident
            if not dl.dock_pin_valid(key):
                continue
            seen.add(ident)
            name = info.get_display_name() or ident.removesuffix('.desktop')
            row = Gtk.Box(spacing=8)
            icon = info.get_icon()
            if icon:
                try:
                    image = Gtk.Image.new_from_gicon(icon)
                    image.set_pixel_size(18)
                    row.append(image)
                except Exception:
                    pass
            row.append(label(name, hexpand=True, ellipsize=Pango.EllipsizeMode.END, xalign=0))
            mark = label('', 'dim', width_chars=3)
            row.append(mark)
            b = Gtk.Button(child=row, css_classes=['quiet', 'fav-row'], tooltip_text=f'Pin {name} to the dock')
            b.connect('clicked', lambda _b, k=key: self.do(lambda: dl.toggle_dock_pin(k)))
            self.dock_apps_box.append(b)
            self.dock_apps.append((key, b, name, mark))
            self.dock_app_infos.append(ident)
        self.refresh_dock_pins(force=True)

    def filter_dock_apps(self, text):
        if not hasattr(self, 'dock_apps'):
            return
        q = text.strip().casefold()
        for key, b, name, _mark in self.dock_apps:
            show = not q or q in name.casefold() or q in key.casefold()
            if b.get_visible() != show:
                b.set_visible(show)

    def refresh_dock_pins(self, force=False):
        if not hasattr(self, 'dock_pinned_box'):
            return
        pins = dl.dock_pins()
        if not force and pins == self.dock_pins_shown:
            return
        self.dock_pins_shown = list(pins)
        box = self.dock_pinned_box
        child = box.get_first_child()
        while child:
            box.remove(child)
            child = box.get_first_child()
        if not pins:
            box.append(label('No pinned apps. Add one below.', 'dim'))
        for key in pins:
            row = Gtk.Box(spacing=8)
            if key in dl.FAVORITE_SHORTCUTS:
                name, icons = dl.FAVORITE_SHORTCUTS[key]
                if icons and icons[0]:
                    try:
                        image = Gtk.Image.new_from_icon_name(icons[0])
                        image.set_pixel_size(18)
                        row.append(image)
                    except Exception:
                        pass
            elif key.startswith('app:'):
                ident = key[4:]
                info = Gio.DesktopAppInfo.new(ident)
                name = (info.get_display_name() if info else None) or ident.removesuffix('.desktop')
                icon = info.get_icon() if info else None
                if icon:
                    try:
                        image = Gtk.Image.new_from_gicon(icon)
                        image.set_pixel_size(18)
                        row.append(image)
                    except Exception:
                        pass
            else:
                continue
            row.append(label(name, hexpand=True, ellipsize=Pango.EllipsizeMode.END, xalign=0))
            for glyph, tip, action in (
                    ('↑', 'Move up', lambda k=key: self.do(lambda: dl.move_dock_pin(k, -1))),
                    ('↓', 'Move down', lambda k=key: self.do(lambda: dl.move_dock_pin(k, 1))),
                    ('✕', 'Unpin from dock', lambda k=key: self.do(lambda: dl.toggle_dock_pin(k)))):
                btn = Gtk.Button(label=glyph, css_classes=['quiet'], tooltip_text=tip)
                btn.connect('clicked', lambda _b, f=action: f())
                row.append(btn)
            box.append(row)
        for key, b in self.dock_quick.items():
            self._lit(b, key in pins)
        for key, b, _name, mark in getattr(self, 'dock_apps', []):
            on = key in pins
            self._lit(b, on)
            self._text(mark, '[x]' if on else '[ ]')
        self._text(self.dock_pin_note, f'{len(pins)}/{dl.DOCK_PINS_MAX}')

    def save_dock_layout_named(self):
        name = self.dock_layout_entry.get_text().strip()
        if not name:
            name = f'Layout {len(dl.dock_layouts()) + 1}'
        self.dock_layout_entry.set_text('')
        self.do(lambda n=name[:32]: dl.save_dock_layout(n))
        self.schedule_layouts_refresh()

    def load_named_layout(self, name):
        self.do(lambda n=name: dl.load_dock_layout(n))
        self.schedule_layouts_refresh()

    def delete_named_layout(self, name):
        self.do(lambda n=name: dl.delete_dock_layout(n))
        self.schedule_layouts_refresh()

    def schedule_layouts_refresh(self):
        GLib.timeout_add(260, self.refresh_layouts_idle, True)

    def refresh_layouts_idle(self, force=False):
        self.refresh_dock_pins(force=force)
        self.refresh_dock_layouts(force=force)
        return False

    def refresh_dock_layouts(self, force=False):
        if not hasattr(self, 'dock_layouts_box'):
            return
        data = dl.dock_layouts()
        sig = [(name, repr(items)) for name, items in data.items()]
        if not force and sig == self.dock_layouts_shown:
            return
        self.dock_layouts_shown = sig
        box = self.dock_layouts_box
        child = box.get_first_child()
        while child:
            box.remove(child)
            child = box.get_first_child()
        if not data:
            box.append(label('No saved layouts.', 'dim'))
        for name, items in data.items():
            apps = 0
            folders = 0
            seps = 0
            for item in items:
                kind = item.get('type')
                if kind == 'app':
                    apps += 1
                elif kind == 'folder':
                    folders += 1
                    apps += len(item.get('apps', ()))
                elif kind == 'sep':
                    seps += 1
            parts = [f'{apps} apps']
            if folders:
                parts.append(f'{folders} folders')
            if seps:
                parts.append(f'{seps} separators')
            row = Gtk.Box(spacing=8)
            row.append(label(name, hexpand=True, ellipsize=Pango.EllipsizeMode.END, xalign=0))
            row.append(label(' · '.join(parts), 'dim'))
            load_b = Gtk.Button(label='Load', css_classes=['quiet'], tooltip_text=f'Load layout {name}')
            load_b.connect('clicked', lambda _b, n=name: self.load_named_layout(n))
            row.append(load_b)
            delete_b = Gtk.Button(label='✕', css_classes=['quiet'], tooltip_text=f'Delete layout {name}')
            delete_b.connect('clicked', lambda _b, n=name: self.delete_named_layout(n))
            row.append(delete_b)
            box.append(row)
        self._text(self.dock_layout_note, f'{len(data)}/{dl.DOCK_LAYOUTS_MAX}')

    def page_accounts(self):
        self.account = {}
        self.account_editing = False
        self.fp_available = False
        self.fp_remove_armed = False
        card = Gtk.Box(spacing=12, css_classes=['row-card'])
        self.avatar_stack = Gtk.Stack(hhomogeneous=True, vhomogeneous=True, css_classes=['avatar'],
                                      halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
        self.avatar_stack.set_size_request(72, 72)
        self.avatar_stack.set_overflow(Gtk.Overflow.HIDDEN)
        self.avatar_label = label('', 'avatar-text', xalign=.5, yalign=.5)
        self.avatar_pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        self.avatar_stack.add_named(self.avatar_label, 'initials')
        self.avatar_stack.add_named(self.avatar_pic, 'photo')
        card.append(self.avatar_stack)
        who = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        self.acc_name = label('', 'account-name')
        self.acc_role = label('', 'account-role')
        who.append(self.acc_name)
        who.append(self.acc_role)
        card.append(who)
        photo_btns = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        photo_btns.append(self.button('acc-photo', 'Choose photo', self.choose_account_photo, cls='quiet'))
        photo_btns.append(self.button('acc-photo-reset', 'Reset', self.reset_account_photo, cls='quiet'))
        card.append(photo_btns)
        self.body.append(card)
        line = Gtk.Box(spacing=8)
        line.append(self.button('acc-edit', 'Edit', self.toggle_account_edit, cls='quiet'))
        self.acc_saved = label('', 'dim', hexpand=True)
        line.append(self.acc_saved)
        self.body.append(line)
        self.acc_form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=['row-card'], visible=False)
        for key, caption, placeholder in (('name', 'Full name', 'Your name'), ('email', 'Email address', 'name@example.com')):
            row = Gtk.Box(spacing=8)
            row.append(label(caption, 'value-label', width_chars=13))
            entry = Gtk.Entry(placeholder_text=placeholder, hexpand=True, css_classes=['search'])
            row.append(entry)
            self.acc_form.append(row)
            setattr(self, 'acc_' + key + '_entry', entry)
        form_btns = Gtk.Box(spacing=6)
        save = self.button('acc-save', 'Save', self.save_account, cls='lit')
        cancel = self.button('acc-cancel', 'Cancel', self.cancel_account_edit, cls='quiet')
        form_btns.append(save)
        form_btns.append(cancel)
        self.acc_form.append(form_btns)
        self.body.append(self.acc_form)
        self.section('Account Information')
        self.acc_info = {}
        for key, caption in (('username', 'Username'), ('email', 'Email address'), ('home', 'Home directory'),
                             ('role', 'Account type'), ('shell', 'Shell')):
            row = Gtk.Box(spacing=10)
            row.append(label(caption, 'value-label', width_chars=15))
            val = label('—', '', hexpand=True, wrap=True, max_width_chars=34)
            row.append(val)
            self.body.append(row)
            self.acc_info[key] = val
        self.section('Authentication')
        auth = Gtk.Box(spacing=8, css_classes=['row-card'])
        auth.append(label('Login password', hexpand=True))
        auth.append(self.button('acc-passwd', 'Change', self.change_password,
                                tip='Run passwd in a terminal'))
        self.body.append(auth)
        self.section('Fingerprint', Gtk.Box(hexpand=True),
                     self.button('fp-refresh', 'Refresh', self.refresh_fingerprints, cls='quiet'))
        self.fp_status = label('', 'dim', wrap=True, max_width_chars=54)
        self.body.append(self.fp_status)
        self.fp_fingers = label('', '', wrap=True, max_width_chars=54)
        self.body.append(self.fp_fingers)
        fp_btns = Gtk.Box(spacing=6)
        fp_btns.append(self.button('fp-add', 'Add fingerprint', self.add_fingerprint))
        fp_btns.append(self.button('fp-remove', 'Remove all', self.arm_remove_fingerprints, cls='quiet'))
        self.body.append(fp_btns)
        self.body.append(label('The system asks for the login password in a terminal, then reads a finger '
                               'on the reader. Fingerprint login also needs fprintd and its PAM module.',
                               'dim', wrap=True, max_width_chars=54))

    def refresh_account(self):
        def work():
            info = dd.account_info()
            GLib.idle_add(self._show_account, info)
        threading.Thread(target=work, daemon=True).start()

    def _show_account(self, info):
        self.account = info or {}
        info = self.account
        name = info.get('full_name') or info.get('username') or 'User'
        self.acc_name.set_text(name)
        self.acc_role.set_text('Administrator' if info.get('admin') else 'Standard account')
        words = [w for w in name.split() if w]
        initials = ''.join(w[0] for w in words[:2]).upper() or (info.get('username') or 'U')[:2].upper()
        self.avatar_label.set_text(initials)
        self.update_account_photo()
        self.acc_info['username'].set_text(info.get('username') or '—')
        self.acc_info['email'].set_text(info.get('email') or 'Not set')
        self.acc_info['home'].set_text(info.get('home') or '—')
        self.acc_info['role'].set_text('Administrator' if info.get('admin') else 'Standard account')
        self.acc_info['shell'].set_text(info.get('shell') or '—')
        if self.account_editing:
            self.acc_name_entry.set_text(info.get('full_name') or '')
            self.acc_email_entry.set_text(info.get('email') or '')
        self.update_fingerprint_buttons()
        return False

    def update_account_photo(self, path=None):
        path = path if path is not None else dl.prefs().get('account_photo')
        if isinstance(path, str) and path and Path(path).is_file():
            try:
                pix = GdkPixbuf.Pixbuf.new_from_file(path)
                w, h = pix.get_width(), pix.get_height()
                side = min(w, h)
                crop = pix.new_subpixbuf((w - side) // 2, (h - side) // 2, side, side)
                small = crop.scale_simple(72, 72, GdkPixbuf.InterpType.BILINEAR)
                tex = Gdk.Texture.new_for_pixbuf(small) if small is not None else None
            except (GLib.Error, OSError):
                tex = None
            if tex is not None:
                self.avatar_pic.set_paintable(tex)
                self.avatar_stack.set_visible_child_name('photo')
                return
        self.avatar_pic.set_paintable(None)
        self.avatar_stack.set_visible_child_name('initials')

    def choose_account_photo(self):
        dialog = Gtk.FileDialog(title='Choose photo')
        flt = Gtk.FileFilter()
        flt.set_name('Images')
        for pat in ('*.jpg', '*.jpeg', '*.png', '*.webp'):
            flt.add_pattern(pat)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(flt)
        dialog.set_filters(filters)

        def chosen(dlg, res):
            try:
                gfile = dlg.open_finish(res)
            except GLib.Error:
                return
            path = gfile.get_path() if gfile else None
            if path and Path(path).is_file():
                dl.set_pref('account_photo', path)
                self.update_account_photo(path)
        dialog.open(self.win, None, chosen)

    def reset_account_photo(self):
        dl.set_pref('account_photo', '')
        self.update_account_photo('')

    def toggle_account_edit(self):
        if self.account_editing:
            self.cancel_account_edit()
            return
        self.account_editing = True
        self.acc_name_entry.set_text(self.account.get('full_name') or '')
        self.acc_email_entry.set_text(self.account.get('email') or '')
        self.acc_form.set_visible(True)
        self.controls['acc-edit'].get_child().set_text('Cancel')
        self.acc_name_entry.grab_focus()

    def cancel_account_edit(self):
        self.account_editing = False
        self.acc_form.set_visible(False)
        self.controls['acc-edit'].get_child().set_text('Edit')

    def save_account(self):
        name = self.acc_name_entry.get_text().strip()
        email = self.acc_email_entry.get_text().strip()
        self.acc_saved.set_text('Saving…')
        def work():
            ok = dd.set_account(name, email)
            GLib.idle_add(self._account_saved, ok)
        self.do(work)

    def _account_saved(self, ok):
        self.acc_saved.set_text('Account updated' if ok else 'Saved for AsciiWm; the system account could not be changed')
        self.cancel_account_edit()
        self.refresh_account()
        return False

    def spawn_terminal(self, argv):
        try:
            subprocess.Popen(dl.terminal_command(argv), env=dict(CHILD_ENV, ASCIIWM_SOCKET=SOCK),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return True
        except OSError:
            return False

    def change_password(self):
        if self.spawn_terminal(['passwd']):
            self.acc_saved.set_text('Password change opened in a terminal.')
        else:
            self.acc_saved.set_text('No terminal found to run passwd.')

    def refresh_fingerprints(self):
        if not shutil.which('fprintd-list'):
            self.fp_available = False
            self.fp_status.set_text('No fingerprint reader tools found. Install fprintd to use a fingerprint reader.')
            self.fp_fingers.set_text('')
            self.update_fingerprint_buttons()
            return
        self.fp_available = True
        user = self.account.get('username') or os.environ.get('USER', '')
        def work():
            out = dd.cmd('fprintd-list', user, timeout=5) or ''
            GLib.idle_add(self._show_fingerprints, out)
        threading.Thread(target=work, daemon=True).start()

    def _show_fingerprints(self, out):
        text = out or ''
        lines = text.splitlines()
        fingers = [re.sub(r'^\s*[-*]\s*', '', ln).strip() for ln in lines if re.match(r'^\s*[-*]\s+\S', ln)]
        bad = any(k in text.lower() for k in ('no devices', 'impossible', 'not found', 'error', 'failed'))
        if fingers:
            self.fp_status.set_text('Enrolled fingerprints')
            self.fp_fingers.set_text(', '.join(fingers))
        else:
            self.fp_status.set_text('No fingerprint reader found.' if bad else 'No fingerprints enrolled yet.')
            self.fp_fingers.set_text('')
        self.fp_remove_armed = False
        self.update_fingerprint_buttons()
        return False

    def update_fingerprint_buttons(self):
        self._sensitive('fp-add', self.fp_available)
        self._sensitive('fp-remove', self.fp_available and bool(self.fp_fingers.get_text()))
        self.controls['fp-remove'].get_child().set_text('Confirm removal' if self.fp_remove_armed else 'Remove all')

    def add_fingerprint(self):
        user = self.account.get('username') or os.environ.get('USER', '')
        if not user:
            return
        if self.spawn_terminal(['fprintd-enroll', '-f', 'right-index-finger', user]):
            self.fp_status.set_text('Touch the fingerprint reader in the terminal, then press Refresh.')
        else:
            self.fp_status.set_text('No terminal found to enroll a fingerprint.')

    def arm_remove_fingerprints(self):
        if not self.fp_remove_armed:
            self.fp_remove_armed = True
            self.update_fingerprint_buttons()
            GLib.timeout_add_seconds(4, self._disarm_fp_remove)
            return
        self.fp_remove_armed = False
        self.update_fingerprint_buttons()
        user = self.account.get('username') or os.environ.get('USER', '')
        def work():
            if user:
                dd.cmd('fprintd-delete', user, timeout=8)
            GLib.idle_add(self.refresh_fingerprints)
        self.do(work)

    def _disarm_fp_remove(self):
        if self.fp_remove_armed:
            self.fp_remove_armed = False
            self.update_fingerprint_buttons()
        return False

    def page_passwords(self):
        self.secret_rows = []
        self.secret_timers = {}
        self.section('Saved passwords', Gtk.Box(hexpand=True),
                     self.button('pw-refresh', 'Refresh', self.refresh_passwords, cls='quiet',
                                 tip='Read the keyring again'))
        self.pw_search = Gtk.Entry(placeholder_text='Search apps and saved items', css_classes=['search'])
        self.pw_search.connect('changed', lambda *_: self.filter_passwords())
        self.body.append(self.pw_search)
        self.pw_status = label('Loading…', 'dim', wrap=True, max_width_chars=54)
        self.body.append(self.pw_status)
        self.pw_form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=['row-card'], visible=False)
        row = Gtk.Box(spacing=8)
        row.append(label('App or site', 'value-label', width_chars=12))
        self.pw_app_entry = Gtk.Entry(placeholder_text='For example mail or a website', hexpand=True, css_classes=['search'])
        row.append(self.pw_app_entry)
        self.pw_form.append(row)
        row = Gtk.Box(spacing=8)
        row.append(label('Password', 'value-label', width_chars=12))
        self.pw_pass_entry = Gtk.PasswordEntry(show_peek_icon=True, hexpand=True, placeholder_text='New password')
        row.append(self.pw_pass_entry)
        self.pw_form.append(row)
        btns = Gtk.Box(spacing=6)
        btns.append(self.button('pw-save', 'Save password', self.save_password, cls='lit'))
        btns.append(self.button('pw-cancel', 'Cancel', self.toggle_password_form, cls='quiet'))
        self.pw_form.append(btns)
        self.body.append(self.pw_form)
        bar = Gtk.Box(spacing=6)
        bar.append(self.button('pw-add', 'Add password', self.toggle_password_form))
        self.body.append(bar)
        self.pw_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.body.append(self.pw_box)
        self.body.append(label('Passwords live in the system keyring (Secret Service). Each password is '
                               'shown for 15 seconds, then covered again.', 'dim', wrap=True, max_width_chars=54))

    def toggle_password_form(self):
        show = not self.pw_form.get_visible()
        self.pw_form.set_visible(show)
        if show:
            self.pw_status.set_text('')
            self.pw_app_entry.grab_focus()
        else:
            self.pw_app_entry.set_text('')
            self.pw_pass_entry.set_text('')

    def refresh_passwords(self):
        self.pw_status.set_text('Loading…')
        def work():
            groups, err = [], ''
            try:
                import gi
                gi.require_version('Secret', '1')
                from gi.repository import Secret
                svc = Secret.Service.get_sync(Secret.ServiceFlags.LOAD_COLLECTIONS, None)
                for col in svc.get_collections():
                    items = []
                    for it in (col.get_items() or []):
                        items.append({'label': it.get_label() or 'Saved item',
                                      'attrs': dict(it.get_attributes() or {}), 'item': it})
                    groups.append({'label': col.get_label() or 'Keyring', 'locked': bool(col.get_locked()),
                                   'items': items, 'collection': col, 'service': svc})
            except Exception as e:  # missing Secret service or typelib
                err = str(e) or type(e).__name__
            GLib.idle_add(self._show_passwords, groups, err)
        threading.Thread(target=work, daemon=True).start()

    def _clear_secret_timers(self):
        for timer in self.secret_timers.values():
            GLib.source_remove(timer)
        self.secret_timers = {}

    def _show_passwords(self, groups, err):
        self._clear_secret_timers()
        child = self.pw_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.pw_box.remove(child)
            child = nxt
        self.secret_rows = []
        if err:
            self.pw_status.set_text('The system keyring is not available: ' + err)
            return False
        total = sum(len(g['items']) for g in groups)
        self.pw_status.set_text(f'{total} saved password' + ('' if total == 1 else 's') if total else 'No saved passwords yet.')
        for group in groups:
            if not group['items'] and not group['locked']:
                continue
            head = Gtk.Box(spacing=8, margin_top=4)
            state = 'locked' if group['locked'] else 'unlocked'
            head.append(label(f'{group["label"].upper()} · {state} · {len(group["items"])}', 'section', hexpand=True))
            if group['locked']:
                ub = Gtk.Button(child=label('Unlock', xalign=.5), css_classes=['quiet'],
                                tooltip_text='Ask the keyring to unlock this collection')
                ub.connect('clicked', lambda _b, g=group: self.unlock_keyring(g['service'], g['collection']))
                head.append(ub)
            self.pw_box.append(head)
            for entry in group['items']:
                self._secret_row(entry)
        if total == 0:
            self.pw_box.append(label('Add a password here, or save one in a browser or app that uses the keyring.',
                                     'dim', wrap=True, max_width_chars=50))
        self.filter_passwords()
        return False

    def _secret_row(self, entry):
        wrapper = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=['row-card'])
        top = Gtk.Box(spacing=8)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        title = label(entry['label'], ellipsize=Pango.EllipsizeMode.END)
        text.append(title)
        detail = ' · '.join(str(v) for k, v in entry['attrs'].items()
                            if k not in ('xdg:schema',) and str(v).strip())
        if detail:
            text.append(label(detail, 'dim', ellipsize=Pango.EllipsizeMode.END, max_width_chars=38))
        top.append(text)
        btn = Gtk.Button(child=label('Show', xalign=.5), css_classes=['quiet'], tooltip_text='Show this password for 15 seconds')
        top.append(btn)
        wrapper.append(top)
        out = label('', 'secret', wrap=True, selectable=True, visible=False, max_width_chars=42)
        wrapper.append(out)
        self.pw_box.append(wrapper)
        self.secret_rows.append({'widget': wrapper, 'text': (entry['label'] + ' ' + detail).lower()})
        eid = id(entry)

        def hide():
            out.set_visible(False)
            out.set_text('')
            btn.get_child().set_text('Show')
            self.secret_timers.pop(eid, None)
            return False

        def reveal(text):
            btn.set_sensitive(True)
            out.set_text(text if text else 'This password could not be read.')
            out.set_visible(True)
            btn.get_child().set_text('Hide')
            self.secret_timers[eid] = GLib.timeout_add_seconds(15, hide)
            self.touch()
            return False

        def load():
            text = ''
            try:
                if entry['item'].load_secret_sync(None):
                    value = entry['item'].get_secret()
                    text = value.get_text() if value else ''
            except Exception:
                text = ''
            GLib.idle_add(reveal, text)

        def toggle(_b):
            timer = self.secret_timers.pop(eid, None)
            if timer:
                GLib.source_remove(timer)
            if out.get_visible():
                hide()
                return
            btn.set_sensitive(False)
            threading.Thread(target=load, daemon=True).start()

        btn.connect('clicked', toggle)

    def filter_passwords(self):
        q = self.pw_search.get_text().strip().lower()
        for row in getattr(self, 'secret_rows', []):
            row['widget'].set_visible(not q or q in row['text'])

    def unlock_keyring(self, service, collection):
        def work():
            try:
                service.unlock_sync([collection], None)
            except Exception:
                pass
            self.refresh_passwords()
        self.do(work)

    def save_password(self):
        app = self.pw_app_entry.get_text().strip()
        pwd = self.pw_pass_entry.get_text()
        if not app or not pwd:
            self.pw_status.set_text('Enter an app or website and a password.')
            return
        self.pw_status.set_text('Saving…')
        def work():
            ok = False
            try:
                if shutil.which('secret-tool'):
                    p = subprocess.run(['secret-tool', 'store', '--label', f'Password for {app}',
                                        'application', app], input=pwd + '\n', text=True,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
                    ok = p.returncode == 0
                else:
                    import gi
                    gi.require_version('Secret', '1')
                    from gi.repository import Secret
                    schema = Secret.Schema.new('org.freedesktop.Secret.Generic', Secret.SchemaFlags.NONE,
                                               {'application': Secret.SchemaAttributeType.STRING})
                    ok = Secret.password_store_sync(schema, {'application': app}, Secret.COLLECTION_DEFAULT,
                                                    f'Password for {app}', pwd, None)
            except Exception:
                ok = False
            GLib.idle_add(self._password_saved, ok)
        self.do(work)

    def _password_saved(self, ok):
        if ok:
            self.pw_app_entry.set_text('')
            self.pw_pass_entry.set_text('')
            self.pw_form.set_visible(False)
            self.pw_status.set_text('Password saved.')
            self.refresh_passwords()
        else:
            self.pw_status.set_text('Could not save the password in the system keyring.')
        return False

    def page_bar(self):
        # Two views in the same footprint: the parts alone fill a 900px screen.
        outer = self.body
        views = Gtk.Stack(vhomogeneous=False)

        def choose(which):
            views.set_visible_child_name(which)
            for key in ('parts', 'favorites', 'music'):
                self._lit('bar-' + key, which == key)
            self.scroll.get_vadjustment().set_value(0)
            if which == 'favorites' and not getattr(self, 'fav_apps_loaded', False):
                GLib.idle_add(self.load_fav_apps)
            self.touch(.2)

        self.even([self.button('bar-parts', 'Status bar', lambda: choose('parts'), cls='tab quiet'),
                   self.button('bar-favorites', 'Favorites', lambda: choose('favorites'), cls='tab quiet'),
                   self.button('bar-music', 'Music', lambda: choose('music'), cls='tab quiet')], 3)
        parent = self._cards_parent
        for name, build in (('parts', self.bar_parts), ('favorites', self.bar_favs), ('music', self.music)):
            pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=round(10 * max(1.0, self.scale)))
            self.body = pane
            self._cards_parent = pane
            self.card = None
            build()
            views.add_named(pane, name)
        self._cards_parent = parent
        self.body = outer
        self.card = None
        outer.append(views)
        choose('parts')

    def bar_parts(self):
        self.switches([
            self.switch('bar', 'Show the bar', lambda on: run(AWM, 'widgets', 'on' if on else 'off', 'bar'),
                        dl.keys('Show the status bar · Alt+`')),
            self.switch('bar-ascii', 'ASCII, follows mouse', lambda on: dl.set_pref('bar_ascii', on),
                        'Draw the bar from characters that follow the pointer')])
        self.slider('bar-scale', 'Bar text size', 80, 220, 5,
                    lambda v: dl.set_pref('bar_scale', round(v)),
                    'Size of text and icons in the status bar')
        self.section('Layout')
        layout_tips = {
            'boxed': 'One framed bar around every part',
            'tmux': 'One strip with separate segments and a tmux accent',
            'islands': 'Separate floating islands with shadows',
            'hud': 'Thin transparent HUD with a single rule',
        }
        self.even([self.button('layout-' + key, text, lambda k=key: self.do(lambda: dl.set_pref('bar_layout', k)),
                               tip=layout_tips[key]) for key, text in dl.BAR_LAYOUTS.items()], 4)
        self.section('Position')
        self.even([self.button('side-' + key, text, lambda k=key: self.do(lambda: dl.set_pref('bar_side', k)),
                               tip=f'Put the bar at the {key} of the screen') for key, text in dl.BAR_SIDES.items()], 4)
        self.section('Maximized windows')
        mode_tips = {
            'reserve': 'Keep maximized windows clear of the bar',
            'behind': 'Let maximized windows cover the bar',
            'float': 'Keep the bar floating in front of windows',
        }
        self.even([self.button('mode-' + key, text, lambda k=key: self.do(lambda: dl.set_pref('bar_mode', k)),
                               tip=mode_tips[key]) for key, text in dl.BAR_MODES.items()], 3)
        self.section('Profiles')
        self.even([self.button('prof-' + name, name, lambda n=name: self.do(lambda: dl.apply_bar_profile(n)),
                               tip=f'Apply the {name} bar profile') for name in dl.BAR_PRESET_PROFILES], 3)
        self.section('Clock')
        self.even([self.button('clock-24', '24 hours · 13:07', lambda: self.clock(False),
                               tip='On the bar, the clock cards, the lock and the sleep screen'),
                   self.button('clock-12', 'AM/PM · 1:07 PM', lambda: self.clock(True),
                               tip='On the bar, the clock cards, the lock and the sleep screen')], 2)
        for group, parts in dl.BAR_GROUPS.items():
            self.section(group, *([label('lit = shown', 'dim')] if group == 'Tools' else []))
            self.even([self.button('part-' + key, text, lambda k=key: self.part(k)) for key, text in parts.items()], 4)
        self.even([self.button('bar-min', 'Minimal', lambda: self.do(lambda: dl.set_pref(
                       'bar_hide', sorted(set(dl.BAR_PARTS) - dl.BAR_MINIMAL))),
                       tip='Only apps, clock and essential controls'),
                   self.button('bar-few', 'Essentials', lambda: self.do(lambda: dl.set_pref(
                       'bar_hide', sorted(set(dl.BAR_PARTS) - dl.BAR_FEW))),
                       tip='Only the parts you need every day'),
                   self.button('bar-all', 'Everything', lambda: self.do(lambda: dl.set_pref('bar_hide', [])),
                               tip='Show every part')], 3)
        self.body.append(label('Parts with nothing to show hide themselves, like media when nothing plays. '
                               'If the bar gets too long, the least important go first. '
                               'At the left or right it has no title.', 'dim',
                               wrap=True, max_width_chars=48))

    def bar_favs(self):
        self.fav_buttons = {}
        self.fav_apps = []
        self.favs_shown = None
        self.section('On the bar', label('lit = shown · up to 8 apps', 'dim'))
        self.body.append(label('One click on a favourite opens the app from the top bar.', 'dim',
                               wrap=True, max_width_chars=46))
        quick = []
        for key, text in (('alt+return', 'Terminal'), ('alt+e', 'Files'), ('alt+b', 'Browser'),
                          ('alt+m', 'Editor'), ('alt+v', 'Code')):
            b = self.button('fav-' + key.replace('+', '-'), text, lambda k=key: self.toggle_favorite(k),
                            tip=f'Show {text} in the bar')
            quick.append(b)
            self.fav_buttons[key] = b
        self.even(quick, 3)
        self.fav_note = label('', 'dim')
        self.section('Installed apps', self.fav_note)
        search = Gtk.Entry(placeholder_text='Search apps', css_classes=['search'])
        search.connect('changed', lambda e: self.filter_favorites(e.get_text()))
        self.body.append(search)
        scroller = Gtk.ScrolledWindow(vexpand=False, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                      min_content_height=190, max_content_height=240)
        apps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        scroller.set_child(apps_box)
        self.body.append(scroller)
        self.fav_search = search
        self.fav_apps_box = apps_box
        self.fav_apps_loaded = False
        self.mark_favorites(force=True)

    def load_fav_apps(self):
        """Fill the installed apps list the first time Favorites is opened."""
        if getattr(self, 'fav_apps_loaded', True):
            return False
        self.fav_apps_loaded = True
        seen = set()
        infos = sorted(Gio.AppInfo.get_all(), key=lambda a: (a.get_display_name() or '').casefold())
        for info in infos:
            ident = info.get_id() or ''
            if not ident or ident in seen or not info.should_show() or not info.get_commandline():
                continue
            seen.add(ident)
            key = 'app:' + ident
            name = info.get_display_name() or ident.removesuffix('.desktop')
            row = Gtk.Box(spacing=8)
            icon = info.get_icon()
            if icon:
                image = Gtk.Image.new_from_gicon(icon)
                image.set_pixel_size(18)
                row.append(image)
            row.append(label(name, hexpand=True, ellipsize=Pango.EllipsizeMode.END, xalign=0))
            mark = label('', 'dim', width_chars=3)
            row.append(mark)
            b = Gtk.Button(child=row, css_classes=['quiet', 'fav-row'], tooltip_text=f'Show {name} in the bar')
            b.connect('clicked', lambda _b, k=key: self.toggle_favorite(k))
            self.fav_buttons[key] = b
            self.fav_apps.append((key, b, name, mark))
            self.fav_apps_box.append(b)
        self.mark_favorites(force=True)
        q = self.fav_search.get_text()
        if q:
            self.filter_favorites(q)
        return False

    def toggle_favorite(self, key):
        def change():
            current = dl.bar_favorites()
            if key in current or len(current) < dl.BAR_FAVORITES_MAX:
                dl.toggle_bar_favorite(key)
        self.do(change)

    def mark_favorites(self, force=False):
        if not hasattr(self, 'fav_buttons'):
            return
        favs = dl.bar_favorites()
        if not force and favs == self.favs_shown:
            return
        self.favs_shown = favs
        full = len(favs) >= dl.BAR_FAVORITES_MAX
        for key, b in self.fav_buttons.items():
            on = key in favs
            self._lit(b, on)
            self._sensitive(b, on or not full)
        for key, _b, _name, mark in self.fav_apps:
            self._text(mark, '[x]' if key in favs else '[ ]')
        self._text(self.fav_note, f'{len(favs)}/{dl.BAR_FAVORITES_MAX}')

    def filter_favorites(self, text):
        if not hasattr(self, 'fav_apps'):
            return
        q = text.strip().casefold()
        for key, b, name, _mark in self.fav_apps:
            show = not q or q in name.casefold() or q in key.casefold()
            if b.get_visible() != show:
                b.set_visible(show)

    def music(self):
        def choices(name):
            self.even([self.button(name + '-' + key, text, lambda k=key: self.do(lambda: dl.set_pref(name, k)))
                       for key, text in PULSE[name].items()], len(PULSE[name]))

        self.section(lang.own('Pulse'), Gtk.Box(hexpand=True),
                     self.button('music-card', 'Now playing', lambda: self.start(AWMW, 'toggle', 'media')))
        self.body.append(label('The bar reacts to all desktop audio, not the microphone.', 'dim',
                               wrap=True, max_width_chars=48))
        self.body.append(self.switch('pulse_spectrum', 'ASCII spectrum',
                                     lambda on: dl.set_pref('pulse_spectrum', on),
                                     'Use the bar accent for the spectrum. Lyrics and playback stay on when disabled.'))
        choices('pulse_mode')
        self.body.append(self.switch('pulse_reduce', 'Reduce motion', lambda on: dl.set_pref('pulse_reduce', on),
                                     'Skip ripples and lyric fades'))
        self.section('Lyrics')
        choices('pulse_lyrics')
        self.body.append(label('Local uses a matching .lrc file next to the song. '
                               'Online sends artist, title, album and duration to LRCLIB.',
                               'dim', wrap=True, max_width_chars=48))
        self.section('Lyric timing', Gtk.Box(hexpand=True),
                     self.button('reset-pulse', 'Reset', lambda: self.controls['pulse_offset'].set_value(0), cls='quiet'))
        hint = 'Positive values show lyrics earlier, negative values later.'
        self.slider('pulse_offset', 'Offset', -dl.PULSE_LIMIT, dl.PULSE_LIMIT, 100,
                    lambda v: dl.set_pref('pulse_offset', round(v / 100) * 100), hint)
        self.controls['pulse_offset'].value_label.set_width_chars(11)
        self.body.append(label(hint, 'dim', wrap=True, max_width_chars=48))

    def show_music(self, force=False):
        prefs = dl.pulse_prefs()
        sig = tuple(prefs[k] for k in ('pulse_spectrum', 'pulse_mode', 'pulse_lyrics', 'pulse_offset', 'pulse_reduce'))
        waiting = 'pulse_offset' in self.waiting
        if not force and not waiting and sig == getattr(self, '_music_shown', None):
            return
        for name, choices in PULSE.items():
            for key in choices:
                self._lit(name + '-' + key, key == prefs[name])
        for name in ('pulse_spectrum', 'pulse_reduce'):
            dl.show_switch(self.controls[name], prefs[name])
        for key in PULSE['pulse_mode']:
            self._sensitive('pulse_mode-' + key, prefs['pulse_spectrum'] and not prefs['pulse_reduce'])
        self._scale('pulse_offset', prefs['pulse_offset'])
        for name in ('reset-pulse', 'pulse_offset'):
            self._sensitive(name, prefs['pulse_lyrics'] != 'off')
        self._music_shown = None if waiting else sig

    def clock(self, twelve):
        def change():
            dl.set_pref('clock_12', twelve)
            run(AWM, 'login', 'look')
        self.do(change)

    def page_system(self):
        self.section('General')
        info = dd.system_info()
        self.general_rows = []
        rows = (('Device name', info.get('hostname') or '—'),
                ('Operating system', info.get('os') or 'Linux'),
                ('Kernel', info.get('kernel') or '—'),
                ('User', os.environ.get('USER') or '—'),
                ('Session', ('Wayland · AsciiWm' if os.environ.get('WAYLAND_DISPLAY') else 'X11 · AsciiWm')))
        for caption, value in rows:
            row = Gtk.Box(spacing=10)
            row.append(label(caption, 'value-label', width_chars=15))
            val = label(value, '', hexpand=True, wrap=True, max_width_chars=36)
            row.append(val)
            self.body.append(row)
            self.general_rows.append((row, val))
        self.section('Language')
        self.even([self.button('lang-' + code, lang.own(name), lambda c=code: self.speak(c)) for code, name in lang.LANGUAGES.items()], 2)
        for code in lang.LANGUAGES:
            self.controls['lang-' + code].get_child().set_attributes(lang.script(code))
        self.mark_language()
        self.body.append(label('Everything AsciiWm says, here and on every card. Your apps keep their own', 'dim', wrap=True,
                               max_width_chars=48))
        self.section('Health', Gtk.Box(hexpand=True),
                     self.button('check', 'Check now', self.check, cls='quiet', tip='Run every check again'))
        self.health = label('', wrap=True, max_width_chars=48)
        self.body.append(self.health)
        self.about = label('', 'dim', wrap=True, max_width_chars=48)
        self.body.append(self.about)
        self.section('Start-up')
        box = self.switch('reopen', 'Bring my widgets back after a restart', lambda on: dl.set_pref('reopen', on),
                          dl.keys('Open widgets and the Alt+1 to Alt+4 places return with AsciiWm'))
        self.body.append(box)
        self.section('Settings backup')
        self.saved = label('', 'dim')
        self.body.append(self.saved)
        self.even([self.button('backup', 'Back up now', self.backup, 'save', tip='Keeps the last ten'),
                   self.button('restore', 'Restore last', self.restore, 'history',
                               tip='Puts the last backup back. Your current settings are kept as a new backup.')], 2)
        self.section('Tools')
        self.even([self.button('updates', 'Updates', lambda: self.start(AWMW, 'open', 'updates'), 'update'),
                   self.button('procs', 'Processes', lambda: self.start(AWMW, 'open', 'procs'), 'memory'),
                   self.button('layouts', 'Places', lambda: self.start(AWMW, 'open', 'layouts'), 'bookmark')], 3)
        self.even([self.button('reload', 'Reload config', lambda: self.start(ASCIIWM, 'msg', 'action', 'reload-config'),
                               'refresh', tip='Read config.toml again'),
                   self.button('captures', 'Screenshots', lambda: self.start(AWM, 'captures'), 'image',
                               tip='Your recent captures')], 2)

    def do(self, action):
        """Run one change off the main loop, in order, then show the result."""
        self.busy += 1

        def done(_):
            GLib.idle_add(self.finished)
        self.jobs.submit(action).add_done_callback(done)

    def finished(self):
        self.busy -= 1
        self.wake.set()
        return False

    def start(self, *cmd):
        """Actions that may wait for a window: never hold up a setting."""
        def work():
            run(*cmd)
            self.wake.set()
        threading.Thread(target=work, daemon=True).start()

    def settle(self, name):
        _, job = self.waiting.pop(name)
        self.do(job)
        return False

    def speak(self, code):
        """The panel changes at once. The other windows see the choice as soon as it is on record."""
        self.do(lambda: dl.set_pref('language', code))
        self.use_language(code)

    def use_language(self, code):
        self.syncing = True
        lang.use(code)
        self.syncing = False
        self.sort_nav()
        view = getattr(self, 'gallery_view', None)
        if view is not None:
            view.resort()
        self.mark_language()
        self.touch(.2)

    def mark_language(self):
        for code in lang.LANGUAGES:
            self._lit('lang-' + code, code == lang.now)
        child = self.controls['language'].get_child()
        self._text(child.get_last_child() if isinstance(child, Gtk.Box) else child, lang.own(lang.SHORT[lang.now]))

    def background_entries(self):
        bg_dir = ROOT / 'backgrounds'
        hidden = dl.hidden_backgrounds()
        entries, seen = [], set()
        for name in dl.WEB_PRESETS:
            p = bg_dir / f'{name}.jpg'
            if p.is_file():
                entries.append((name, p, True))
                seen.add(p.name)
        for name in dl.BACKDROPS:
            p = bg_dir / f'{name}.jpg'
            if p.is_file():
                entries.append((name, p, True))
                seen.add(p.name)
        if bg_dir.is_dir():
            for p in sorted(bg_dir.iterdir()):
                if p.is_file() and p.name not in seen and p.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp'):
                    entries.append((p.stem, p, False))
        return [e for e in entries if e[0] not in hidden]

    def refresh_bg_tools(self):
        hidden = dl.hidden_backgrounds()
        self.bg_tools.set_visible(self.removing or bool(hidden))
        self.bg_restore.set_visible(bool(hidden))
        self._sensitive('bg-remove', bool(self.background_entries()))
        self._text(self.bg_hint, 'Click a background to remove it from the list.' if self.removing else '')

    def populate_backgrounds(self):
        while child := self.bg_grid.get_first_child():
            self.bg_grid.remove(child)
        for k in [k for k in self.controls if k.startswith('bg-') and k not in BG_CONTROLS]:
            del self.controls[k]
        self.pictures = {}
        entries = self.background_entries()
        for idx, (name, path, is_preset) in enumerate(entries):
            pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True, alternative_text=name,
                              halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            pic.set_size_request(*THUMB)
            pic.set_overflow(Gtk.Overflow.HIDDEN)
            title = dl.WEB_PRESETS[name]['name'] if name in dl.WEB_PRESETS else lang.own(name.capitalize())
            child = pic
            if self.removing:
                over = Gtk.Overlay(child=pic)
                over.add_overlay(label('✕', 'remove-mark', halign=Gtk.Align.START, valign=Gtk.Align.START,
                                       margin_start=4, margin_top=4))
                child = over
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            tile.append(child)
            tile.append(label(title, 'thumb-name', xalign=.5, ellipsize=Pango.EllipsizeMode.END,
                              max_width_chars=15))
            b = Gtk.Button(child=tile, css_classes=['thumb'], tooltip_text=title)
            b.connect('clicked', lambda *_, n=name, p=path, preset=is_preset: self.click_background(n, p, preset))
            self.controls['bg-' + name] = b
            self.pictures[path] = pic
            self.bg_grid.attach(b, idx // BG_ROWS, idx % BG_ROWS, 1, 1)
        self.refresh_bg_tools()
        current = getattr(self, 'current_bg', None)
        if current and not self.removing and ('bg-' + current) in self.controls:
            self._lit('bg-' + current, True)

    def click_background(self, name, path, is_preset):
        if self.removing:
            self.remove_background(name)
        elif is_preset:
            self.background(name)
        else:
            self.custom_background(name, path)

    def background(self, name):
        self.mark(name)
        self.background_on = True
        dl.show_switch(self.controls['bg-enabled'], True)
        self.do(lambda: run(AWM, 'bg', 'set', name))

    def custom_background(self, name, path):
        self.mark(name)
        self.background_on = True
        dl.show_switch(self.controls['bg-enabled'], True)
        self.do(lambda: run(AWM, 'bg', 'image', str(path)))

    def toggle_background_removal(self):
        self.removing = not self.removing
        self._lit('bg-remove', self.removing)
        self._text(self.controls['bg-remove'].get_child(), 'Done' if self.removing else 'Remove')
        self.populate_backgrounds()
        threading.Thread(target=self.load_bg_thumbs, daemon=True).start()

    def remove_background(self, name):
        dl.hide_background(name)
        current = getattr(self, 'current_bg', None)
        entries = self.background_entries()
        self.populate_backgrounds()
        threading.Thread(target=self.load_bg_thumbs, daemon=True).start()
        if getattr(self, 'background_on', True) and current == name:
            if entries:
                next_name, next_path, next_preset = entries[0]
                if next_preset:
                    self.background(next_name)
                else:
                    self.custom_background(next_name, next_path)
            else:
                self.mark('none')
                self.background_on = False
                dl.show_switch(self.controls['bg-enabled'], False)
                self.do(lambda: run(AWM, 'bg', 'off'))

    def restore_removed_backgrounds(self):
        dl.set_hidden_backgrounds([])
        self.populate_backgrounds()
        threading.Thread(target=self.load_bg_thumbs, daemon=True).start()

    def set_background_enabled(self, on):
        self.background_on = bool(on)
        run(AWM, 'bg', 'on' if on else 'off')

    def scan_backgrounds(self):
        cache = dl.thumb_cache_dir()
        for f in cache.glob('*.png'):
            try:
                f.unlink()
            except OSError:
                pass
        self.populate_backgrounds()
        threading.Thread(target=self.load_bg_thumbs, daemon=True).start()

    def import_background(self):
        dialog = Gtk.FileDialog(title='Import background')
        flt = Gtk.FileFilter()
        flt.set_name('Images & Shaders')
        for pat in ('*.jpg', '*.jpeg', '*.png', '*.webp', '*.glsl'):
            flt.add_pattern(pat)
        from gi.repository import Gio
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(flt)
        dialog.set_filters(filters)

        def chosen(dlg, res):
            try:
                gfile = dlg.open_finish(res)
            except GLib.Error:
                return
            src = Path(gfile.get_path() or '')
            if not src.is_file():
                return
            dst_dir = ROOT / 'backgrounds'
            dst_dir.mkdir(parents=True, exist_ok=True)
            dst = dst_dir / src.name
            try:
                if src.resolve() != dst.resolve():
                    shutil.copy2(src, dst)
            except OSError:
                return
            if dst.suffix.lower() == '.glsl':
                self.do(lambda: run(AWM, 'bg', 'shader', str(dst)))
            else:
                self.populate_backgrounds()
                threading.Thread(target=self.load_bg_thumbs, daemon=True).start()
                self.custom_background(dst.stem, dst)
        dialog.open(self.win, None, chosen)

    def set_placement(self, key):
        self.do(lambda: dl.tune({('', 'window_placement'): key}))

    def set_widget_placement(self, mode):
        self.do(lambda: dl.set_pref('widget_placement', mode))

    def set_scheme(self, scheme):
        for key in ('dark', 'light'):
            b = self.controls['scheme-' + key]
            (b.add_css_class if key == scheme else b.remove_css_class)('lit')
        self.do(lambda: dl.set_color_scheme(scheme))

    def set_bg_ascii_size(self, value):
        dl.set_pref('bg_ascii_size', round(value))
        subprocess.run(['pkill', '-x', 'eye-render'], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        dl.canvas_msg('action', 'exec', str(ROOT / 'eye-start'))

    def show_web_options(self, name, force=False):
        """Rebuild the WebGL controls for the active web preset."""
        if not hasattr(self, 'web_box'):
            return
        if not force and name == getattr(self, 'web_preset', None):
            return
        for key in [k for k in self.waiting if k.startswith('web-')]:
            GLib.source_remove(self.waiting[key][0])
            self.waiting.pop(key, None)
        self.web_preset = name
        for key in [k for k in self.controls if k.startswith(('web-', 'starters-'))]:
            del self.controls[key]
        while child := self.web_box.get_first_child():
            self.web_box.remove(child)
        if name not in dl.WEB_PRESETS:
            return
        preset = dl.WEB_PRESETS[name]
        was_syncing = self.syncing
        self.syncing = True
        try:
            head = Gtk.Box(spacing=6, margin_top=5)
            head.append(label(preset['name'] + ' options', 'section'))
            head.append(Gtk.Box(hexpand=True))
            native = name == 'starters'
            head.append(self.button('web-reset', 'Reset',
                                    lambda n=name: self.starters_reset() if n == 'starters' else self.web_reset(n),
                                    cls='quiet', tip='Back to the shipped options'))
            self.web_box.append(head)
            if native:
                self.starters_options()
                return
            if not dl.web_bg_host_ready():
                self.web_box.append(label('WebGL host not built yet: run setup.sh or install.sh to animate this background.', 'dim'))
            paused_box = self.switch('web-paused', 'Freeze animation', lambda on, n=name: self.web_pause(n, on),
                                     'Pause the WebGL animation without closing the background')
            dl.show_switch(self.controls['web-paused'], dl.web_bg_paused())
            self.web_box.append(paused_box)
            specs = list(dl.WEB_COMMON_OPTIONS) + list(dl.WEB_BACKGROUND_OPTIONS[name])
            for spec in specs:
                value = dl.web_bg_value(spec['key'])
                control = 'web-' + spec['key']
                if spec['kind'] == 'select':
                    row = Gtk.Box(spacing=6, tooltip_text=spec.get('tip') or None)
                    row.append(label(spec['label'], width_chars=16))
                    choices = Gtk.Box(spacing=4, hexpand=True)
                    for choice, text in spec['choices']:
                        b = self.button(f'{control}-{choice}', text,
                                        lambda v=choice, k=spec['key'], n=name: self.web_select(n, k, v),
                                        cls='quiet', tip=spec.get('tip'))
                        if choice == value:
                            b.add_css_class('lit')
                        choices.append(b)
                    row.append(choices)
                    self.web_box.append(row)
                else:
                    self.web_slider(control, spec['label'], spec['min'], spec['max'], spec['step'],
                                    value, lambda v, s=spec: dl.web_bg_format(s, v),
                                    lambda v, k=spec['key'], n=name: self.web_change(n, k, v),
                                    spec.get('tip', ''))
        finally:
            self.syncing = was_syncing

    def web_slider(self, name, caption, low, high, step, value, fmt, change, tip):
        row = Gtk.Box(spacing=6, tooltip_text=tip or None)
        row.append(label(caption, width_chars=16))
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, step)
        scale.set_draw_value(False)
        scale.set_direction(Gtk.TextDirection.LTR)
        scale.set_hexpand(True)
        for c in list(scale.observe_controllers()):
            if isinstance(c, Gtk.EventControllerScroll):
                scale.remove_controller(c)
        scale.set_value(value)
        row.append(scale)
        shown = label(fmt(value), 'value', xalign=1, width_chars=8)
        row.append(shown)
        self.web_box.append(row)
        self.controls[name] = scale

        def moved(_):
            v = scale.get_value()
            shown.set_text(fmt(v))
            self.touch()
            if self.syncing:
                return
            if name in self.waiting:
                GLib.source_remove(self.waiting[name][0])
            job = lambda vv=v: change(vv)  # noqa: E731
            self.waiting[name] = GLib.timeout_add(120, self.settle, name), job
        scale.connect('value-changed', moved)

    def web_change(self, name, key, value):
        dl.web_bg_set(key, value, preset=name)

    def web_pause(self, name, on):
        dl.web_bg_set_paused(bool(on), preset=name)

    def web_select(self, name, key, value):
        dl.web_bg_set(key, value, preset=name)
        spec = dl.WEB_OPTION_SPECS[key]
        for choice, _ in spec['choices']:
            b = self.controls.get(f'web-{key}-{choice}')
            if b is not None:
                (b.add_css_class if choice == value else b.remove_css_class)('lit')

    def web_reset(self, name):
        dl.web_bg_reset(name)
        self.web_preset = None
        self.show_web_options(name, force=True)

    def starters_options(self):
        """Backdrop thumbnails and Pokemon pickers of the native scene."""
        prefs = dl.starters_prefs()
        bg, pk = prefs['backdrop'], prefs['pokemon']
        names = dl.starters_pokemon_names()
        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True)
        self.web_box.append(cols)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        left.append(label('BACKDROP', 'section'))
        choices = Gtk.Grid(column_spacing=4, row_spacing=4, column_homogeneous=True)
        left.append(choices)
        thumb_w, thumb_h = round(64 * self.scale), round(38 * self.scale)
        self.starter_bg_pics = {}
        for i, (key, text) in enumerate(dl.STARTERS_BACKDROPS):
            pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True, alternative_text=text)
            pic.set_size_request(thumb_w, thumb_h)
            pic.set_overflow(Gtk.Overflow.HIDDEN)
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            tile.append(pic)
            tile.append(label(text, 'thumb-name', xalign=.5, ellipsize=Pango.EllipsizeMode.END,
                              max_width_chars=9))
            b = Gtk.Button(child=tile, css_classes=['thumb'], tooltip_text=text)
            b.connect('clicked', lambda *_, k=key: self.starters_set(backdrop=k))
            if key == bg:
                b.add_css_class('lit')
            choices.attach(b, i % 3, i // 3, 1, 1)
            self.controls[f'starters-bg-{key}'] = b
            self.starter_bg_pics[key] = pic
        cols.append(left)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        right.append(label('POKEMONS', 'section'))
        options = [(0, 'Aucun')] + [(d, f'{d:03d} {names.get(d, d)}') for d in range(1, 252)]
        self.starter_slot_pics = {}
        self.starter_slot_gen = [0, 0, 0]
        slot_px = round(44 * self.scale)
        for slot in range(3):
            row = Gtk.Box(spacing=6, tooltip_text=f'Pokemon in slot {slot + 1}')
            pic = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True,
                              width_request=slot_px, height_request=slot_px,
                              css_classes=['starter-thumb'])
            pic.set_overflow(Gtk.Overflow.HIDDEN)
            row.append(pic)
            combo = Gtk.DropDown.new_from_strings([text for _, text in options])
            idx = next((i for i, (v, _) in enumerate(options) if v == pk[slot]), 0)
            combo.set_selected(idx)
            combo.set_hexpand(True)
            combo.connect('notify::selected',
                          lambda dd, _p, s=slot, o=options: self.starters_pick(s, o[dd.get_selected()][0]))
            row.append(combo)
            right.append(row)
            self.controls[f'starters-slot-{slot}'] = combo
            self.starter_slot_pics[slot] = pic
            if pk[slot]:
                self._starter_sprite_async(slot, pk[slot])
        cols.append(right)
        self._load_starter_backdrops()
        rs = self.switch('starters-realsize', 'Taille réelle',
                         lambda on: self.starters_set(realsize=bool(on)),
                         'Afficher chaque Pokemon a sa taille reelle du Pokedex')
        dl.show_switch(self.controls['starters-realsize'], bool(prefs['realsize']))
        self.web_box.append(rs)
        self.web_slider('starters-attack', 'Fréquence des attaques', 25, 200, 5,
                        float(prefs['attack']), lambda v: f'{int(round(v))} %',
                        lambda v: self.starters_set(attack=int(round(v))),
                        'Vitesse a laquelle les Pokemon lancent leurs attaques (100 % = rythme de reference)')

    def _load_starter_backdrops(self):
        items = list(getattr(self, 'starter_bg_pics', {}).items())

        def work():
            for key, pic in items:
                tex = _starter_texture(bg_key=key)
                if tex is not None:
                    GLib.idle_add(lambda p=pic, t=tex: p.set_paintable(t) and False)
        threading.Thread(target=work, daemon=True).start()

    def _starter_sprite_async(self, slot, dex):
        pics = getattr(self, 'starter_slot_pics', {})
        pic = pics.get(slot)
        gen_list = getattr(self, 'starter_slot_gen', None)
        if pic is None or gen_list is None:
            return
        gen_list[slot] += 1
        gen = gen_list[slot]
        if not dex:
            pic.set_paintable(None)
            return

        def done(tex):
            if gen_list[slot] == gen:
                pic.set_paintable(tex)
            return False

        def work():
            tex = _starter_texture(dex=dex)
            if tex is not None:
                GLib.idle_add(done, tex)
        threading.Thread(target=work, daemon=True).start()

    def starters_set(self, backdrop=None, slot=None, dex=None, realsize=None, attack=None):
        bg, pk = dl.starters_config()
        if backdrop is not None:
            bg = backdrop
            for key, _ in dl.STARTERS_BACKDROPS:
                b = self.controls.get(f'starters-bg-{key}')
                if b is not None:
                    (b.add_css_class if key == backdrop else b.remove_css_class)('lit')
        if slot is not None and dex is not None:
            pk = list(pk)
            pk[slot] = dex
        dl.starters_write(bg, pk, realsize=realsize, attack=attack)

    def starters_pick(self, slot, dex):
        if self.syncing:
            return
        self.starters_set(slot=slot, dex=dex)
        self._starter_sprite_async(slot, dex)

    def starters_reset(self):
        dl.starters_write(dl.STARTERS_DEFAULT_BACKDROP, list(dl.STARTERS_DEFAULT_POKEMON),
                          realsize=dl.STARTERS_DEFAULT_REALSIZE, attack=dl.STARTERS_DEFAULT_ATTACK)
        self.web_preset = None
        self.show_web_options('starters', force=True)

    @staticmethod
    def _rgba(colour):
        rgba = Gdk.RGBA()
        rgba.parse(colour if isinstance(colour, str) else '#000000')
        return rgba

    def sync_custom_colours(self, colors):
        """Show the six custom pickers without firing their change handlers."""
        self.custom_colors = {k: colors.get(k, dl.CUSTOM_DEFAULT[k]) for k in dl.CUSTOM_DEFAULT}
        self.syncing_color = True
        try:
            for key, btn in self.color_buttons.items():
                btn.set_rgba(self._rgba(self.custom_colors[key]))
        finally:
            self.syncing_color = False
        self.update_wcag_badges()

    def custom_color_changed(self, btn, _pspec, key):
        if self.syncing_color:
            return
        rgba = btn.get_rgba()
        value = '#%02x%02x%02x' % tuple(max(0, min(255, round(c * 255))) for c in (rgba.red, rgba.green, rgba.blue))
        if value == self.custom_colors.get(key):
            return
        self.custom_colors[key] = value
        self.colors = {k: self.custom_colors[k] for k in ('bg', 'raised', 'text', 'dim', 'line')}
        self.accent = self.custom_colors['accent']
        self.theme_style = 'dotmatrix'
        design.apply_palette(self.colors, self.accent, self.theme_style)
        self.restyle()
        self._lit('theme-default', False)
        self._lit('theme-custom', True)
        for name in self.theme_names:
            self._lit('theme-' + name, False)
        self.do(lambda c=dict(self.custom_colors): dl.save_custom_theme(c))
        if self.theme_cards is not None:
            self._theme_state = None
            self.refresh_theme_details()
        self.update_wcag_badges()

    def set_dot_brightness(self, value):
        dl.set_pref('dot_brightness', int(round(value)))
        GLib.idle_add(self._dot_brightness_done)

    def _dot_brightness_done(self):
        self.dot_bright = dl.dot_brightness()
        self.restyle()
        return False

    def set_theme(self, name):
        if name == 'custom' and not dl.custom_theme():
            base = {'accent': self.accent, **{k: self.colors[k] for k in ('bg', 'raised', 'text', 'dim', 'line')}}
            self.sync_custom_colours(base)
            self.do(lambda: dl.save_custom_theme(base))
            return
        self.do(lambda: dl.apply_theme(name))

    def set_window_animation(self, key, style):
        self.do(lambda: dl.tune({('effects', key): style}, wait=True))

    def set_animate_windows(self, on):
        try:
            data = tomllib.loads(CONFIG.read_text())
            speed = float(data.get('effects', {}).get('animation_speed', .5))
        except (OSError, ValueError, TypeError):
            speed = .5
        if on:
            want = dl.prefs().get('animation_speed_on', .5)
            if isinstance(want, bool) or not isinstance(want, (int, float)) or not (0 < want < 1):
                want = .5
            dl.tune({('effects', 'animation_speed'): round(float(want), 2)})
            return
        if 0 < speed < 1:
            dl.set_pref('animation_speed_on', round(speed, 2))
        dl.tune({('effects', 'animation_speed'): 1.0})

    def set_ui_scale(self, value):
        pct = round(value)
        dl.set_pref('ui_scale', pct)
        GLib.idle_add(self._apply_ui_scale, round(pct / 100, 2))

    def _apply_ui_scale(self, scale):
        self.scale = scale
        self.restyle()
        return False

    def set_settings_font_scale(self, value):
        pct = round(value)
        dl.set_pref('settings_font_scale', pct)
        GLib.idle_add(self._apply_settings_font_scale, round(pct / 100, 2))

    def _apply_settings_font_scale(self, scale):
        self.font_scale = scale
        self.restyle()
        return False

    def set_glass(self, on):
        kept = dl.prefs().get('see_through')
        dl.see_through(0 if not on else kept if isinstance(kept, int) and 0 < kept <= 70 else dl.SEE_THROUGH)

    def set_pointer(self, theme=None, size=None):
        """The compositor swaps the pointer as soon as the change is written."""
        change = {('cursor', 'theme'): theme} if theme else {('cursor', 'size'): size}
        self.mark_pointer(theme or self.pointer[0], size or self.pointer[1])
        self.do(lambda: dl.tune(change))

    def reset(self, group):
        mine = {name: spec for name, spec in TUNES.items() if spec[0] == group}
        self.syncing = True
        for name, spec in mine.items():
            self.controls[name].set_value(spec[3])
        self.syncing = False
        for name in mine:
            if name in self.waiting:
                GLib.source_remove(self.waiting.pop(name)[0])
        self.do(lambda: dl.tune({spec[1:3]: spec[3] for spec in mine.values()}))

    @staticmethod
    def canvas_pid():
        try:
            return dl._peer_pid(Path(SOCK))
        except OSError:
            return None

    def awake(self):
        self.do(lambda: dd.keep_awake(not dd.awake_pid(), self.canvas_pid()))

    def awake_lid(self, on):
        dd.set_awake_lid(on, self.canvas_pid())

    def set_power(self, name):
        def change():
            dd.set_power(name)
            self.power = dd.power_profiles()
        self.do(change)

    def part(self, key):
        def change():
            hidden = dl.bar_hidden() ^ {key}
            dl.set_pref('bar_hide', sorted(hidden))
        self.do(change)

    def check(self):
        self.controls['check'].set_sensitive(False)
        self.health.set_text('Checking…')

        def work():
            try:
                p = subprocess.run([AWM, 'doctor'], env=dict(CHILD_ENV, ASCIIWM_SOCKET=SOCK), timeout=40, text=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, ok = p.stdout, p.returncode == 0
            except (OSError, subprocess.SubprocessError):
                out, ok = '', False
            GLib.idle_add(self.checked, re.sub(r'\x1b\[[\d;]*m', '', out), ok)
        threading.Thread(target=work, daemon=True).start()

    def checked(self, out, ok):
        self.controls['check'].set_sensitive(True)
        bad = [' '.join(m[1].split()) for m in re.finditer(r'(?m)^\[ *(?:fail|FAIL|bad|BAD|x|✗)[^\]]*\] *(.+)$', out)]
        total = re.search(r'(\d+)/(\d+) checks passed', out)
        if not total:
            text = ('AsciiWm is running and its settings are valid' if ok else
                    'Needs a look: ' + (out.strip()[-160:] or 'the check did not run'))
        elif total[1] == total[2]:
            text = f'All {total[2]} checks passed'
        else:
            text = f'{total[1]} of {total[2]} checks passed\n' + '\n'.join('Needs a look: ' + b[:70] for b in bad)
        self.health.set_text(text)
        return False

    def backup(self):
        self.do(dl.backup_config)

    def restore(self):
        def work():
            last = dl.backups()
            if last:
                text = last[0].read_text()
                dl.backup_config()
                keep = dl.awm_state() / 'restore.toml'
                keep.write_text(text)
                try:
                    dl.restore_config(keep)
                finally:
                    keep.unlink(missing_ok=True)
        self.do(work)

    def mute(self):
        def flip():
            now = dd.audio(dd.SINK)
            return bool(now) and dd.change('speaker', not now[1])
        self.do(flip)

    def on_key(self, _c, val, *_):
        if val == Gdk.KEY_Escape:
            return self.escape()
        if getattr(self, 'page', '') == 'themes' and self.theme_entries:
            keys = [Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space]
            if val not in keys:
                return False
            n = len(self.theme_entries)
            idx = next((i for i, e in enumerate(self.theme_entries) if e[0] == self.theme_sel), 0)
            if val == Gdk.KEY_Right:
                idx = (idx + 1) % n
            elif val == Gdk.KEY_Left:
                idx = (idx - 1) % n
            elif val == Gdk.KEY_Down:
                idx = min(n - 1, idx + THEME_COLS)
            elif val == Gdk.KEY_Up:
                idx = max(0, idx - THEME_COLS)
            else:
                self.use_selected_theme()
                return True
            self.select_theme(self.theme_entries[idx][0])
            return True
        return False

    def escape(self):
        if (getattr(self, 'page', None) == 'widgets' and self.gallery_view is not None
                and self.gallery_view.moving):
            self.gallery_view.finish_moving(sync=True)
            return True
        return self.quit()

    def quit(self):
        if getattr(self, 'gallery_view', None) is not None and self.gallery_view.moving:
            self.gallery_view.finish_moving(sync=True)
        self.loop.quit()
        return True

    def _popup_open(self):
        """Vrai si un menu déroulant (popover) du panneau est ouvert : il prend le
        focus clavier sans que l'utilisateur ait quitté les réglages."""
        stack = [self.win]
        while stack:
            w = stack.pop()
            if isinstance(w, Gtk.Popover) and w.get_visible():
                return True
            try:
                kids = w.observe_children()
                for i in range(kids.get_n_items()):
                    stack.append(kids.get_item(i))
            except Exception:
                pass
        return False

    def _focus_lost(self):
        self._focus_timer = None
        if not self.win.is_active() and not self._popup_open():
            self.quit()
        return False

    def focus_changed(self, *_):
        """Close when a click on another window or the canvas takes the keyboard away."""
        if self.win.is_active():
            self.focused = True
        elif self.focused:
            # Un menu déroulant ouvert (liste des Pokémon) fait perdre « is-active »
            # le temps du clic : on laisse une courte marge et on vérifie qu'aucun
            # popover n'est ouvert avant de fermer.
            if self._popup_open():
                return
            if getattr(self, '_focus_timer', None) is None:
                self._focus_timer = GLib.timeout_add(120, self._focus_lost)

    def _lit(self, target, on):
        b = self.controls.get(target) if isinstance(target, str) else target
        if b is None:
            return
        on = bool(on)
        if b.has_css_class('lit') != on:
            (b.add_css_class if on else b.remove_css_class)('lit')

    def _sensitive(self, target, on):
        b = self.controls.get(target) if isinstance(target, str) else target
        if b is not None and b.get_sensitive() != bool(on):
            b.set_sensitive(bool(on))

    def _visible(self, widget, on):
        if widget.get_visible() != bool(on):
            widget.set_visible(bool(on))

    def _tooltip(self, widget, text):
        if getattr(widget, '_awm_tip', None) != text:
            widget._awm_tip = text
            widget.set_tooltip_text(text)

    def _text(self, widget, text):
        if getattr(widget, '_awm_text', None) != text:
            widget._awm_text = text
            widget.set_text(text)

    def _scale(self, name, value):
        if name in self.waiting:
            return
        scale = self.controls[name]
        if abs(scale.get_value() - value) > 1e-6:
            scale.set_value(value)
        self.caption(name)

    def _last_backup(self):
        folder = dl.state_home() / 'awm' / 'backups'
        try:
            stamp = folder.stat().st_mtime_ns
        except OSError:
            self._backup_cache = (None, [], None)
            return [], None
        cache = getattr(self, '_backup_cache', None)
        if cache and cache[0] == stamp:
            return cache[1], cache[2]
        files = dl.backups()
        when = None
        if files:
            try:
                when = files[0].stat().st_mtime
            except OSError:
                files, when = [], None
        self._backup_cache = (stamp, files, when)
        return files, when

    def caption(self, name):
        value = self.controls[name].get_value()
        if name == 'pulse_offset':
            offset = int(value) if self.syncing else round(value / 100) * 100
            self._text(self.controls[name].value_label, f'{offset:+d} ms' if offset else '0 ms')
            return
        if name in ('font-size', 'terminal-font-size'):
            self._text(self.controls[name].value_label, f'{value:.0f} pt')
            return
        if name == 'bg-ascii-size':
            self._text(self.controls[name].value_label, f'{value:.0f} px')
            return
        if name in ('animation-scale', 'dock-scale', 'dot-brightness', 'settings-font-scale'):
            self._text(self.controls[name].value_label, f'{value:.0f}%')
            return
        self._text(self.controls[name].value_label,
                   f'{value:.0f}%' if name not in TUNES else f'{value:.0f} px' if isinstance(TUNES[name][3], int) else f'{value:.2f}')

    def restyle(self):
        design.apply_palette(self.colors, self.accent, self.theme_style)
        self.dot_bright = dl.dot_brightness()
        if hasattr(self, 'gallery_style') and self.gallery_view is not None:
            from gallery import gallery_css
            self.gallery_style.load_from_string(gallery_css(self.scale))
            self.gallery_view.update_look()
        look = '' if not self.fancy else ascii_css(self.accent, self.scale, self.font_scale) if self.skin else chars.PANEL
        self.style.load_from_string(css(self.colors, self.accent, self.scale, self.font_scale) + look)
        self.sidebar.set_size_request(round(SIDEBAR_W * max(1.0, self.scale)), -1)
        self.apply_width()
        self.place()
        if self.skin:
            c = self.colors
            self.skin.colours(self.accent, c['text'], c['dim'], c['line'], c['bg'], c['raised'])
            self.touch()

    def mark(self, name):
        """Light up the chosen background and take its colour."""
        self.current_bg = name
        for key, b in self.controls.items():
            if key.startswith('bg-') and key not in BG_CONTROLS:
                self._lit(b, key == 'bg-' + name)
        title = 'Off' if name == 'none' else dl.WEB_PRESETS[name]['name'] if name in dl.WEB_PRESETS else lang.own(name)
        self._text(self.scene, title)
        accent = dl.theme_accent() or design.LED
        colors = dl.shell_palette()
        style = dl.theme_style()
        if accent != self.accent or colors != self.colors or style != self.theme_style:
            self.accent, self.colors, self.theme_style = accent, colors, style
            self.restyle()
        self.show_web_options(None if name == 'none' else name)

    def mark_pointer(self, theme, size):
        if (theme, size) == self.pointer:
            return
        self.pointer = theme, size
        nearest = min(SIZES, key=lambda n: abs(n - size))
        for key, b in self.controls.items():
            if key.startswith('ptr-'):
                self._lit(b, key in ('ptr-' + theme, f'ptr-size-{nearest}'))
        for shape, pic in self.trial.items():
            pic.show_picture(picture(pointers.find('default' if theme == 'none' else theme, shape, ROOT), 32))

    def read_config(self):
        try:
            self.stamp = CONFIG.stat().st_mtime_ns
            text = CONFIG.read_text()
            data = tomllib.loads(text)
        except (OSError, ValueError):
            self.stamp = 0
            return
        for name, (_, table, key, shipped, *_) in TUNES.items():
            value = data.get(table, {}).get(key, shipped)
            if name not in self.waiting and isinstance(value, (int, float)):
                self.controls[name].set_value(value)
                self.caption(name)
        place = data.get('window_placement')
        self.placement = place if place in ('auto', 'cursor', 'center') else 'auto'
        frame = data.get('decorations', {})
        through = round(100 - 100*float(frame.get('opacity', 1)))
        dl.show_switch(self.controls['glass'], through > 0)
        dl.show_switch(self.controls['blur'], bool(frame.get('blur', False)))
        self.controls['blur'].set_sensitive(through > 0)
        if 'see-through' not in self.waiting:
            self.controls['see-through'].set_value(through)
            self.caption('see-through')
        waits = '\n#next app_background' in text
        drawn = frame.get('app_background') == 'ascii'
        dl.show_switch(self.controls['apps-ascii'], drawn)
        self.controls['apps-ascii'].set_sensitive(not waits)
        self.controls['apps-ascii'].get_parent().set_tooltip_text(
            'Starts working when the canvas is next opened' if waits else
            'Characters on the plain background of every app, never on its text or pictures')
        self.controls['apps-strength'].set_sensitive(drawn)
        waits = '\n#next title_bar_glow' in text
        dl.show_switch(self.controls['titles'], frame.get('title_bar_glow', 'none') != 'none')
        self.controls['titles'].set_sensitive(not waits and frame.get('title_bar_style') == 'ascii')
        self.controls['titles'].get_parent().set_tooltip_text(
            'Starts working when the canvas is next opened' if waits else TITLES)
        if 'apps-strength' not in self.waiting:
            self.controls['apps-strength'].set_value(100*float(frame.get('app_background_strength', .35)))
            self.caption('apps-strength')
        dl.show_switch(self.controls['hover'], bool(data.get('focus_follows_mouse', False)))
        effects = data.get('effects', {})
        speed = effects.get('animation_speed', .5)
        dl.show_switch(self.controls['animate-windows'],
                       isinstance(speed, (int, float)) and not isinstance(speed, bool) and speed < .999)
        if 'animation-scale' not in self.waiting:
            self.controls['animation-scale'].set_value(round(100 * float(effects.get('animation_scale', .95))))
            self.caption('animation-scale')
        known = dict(dl.ANIMATION_STYLES)
        animations = {}
        for key in ('open_animation', 'close_animation'):
            value = effects.get(key)
            if value not in known:
                value = dl.pending_value('effects', key)
            animations[key] = value if value in known else 'pop'
        self.animations = animations
        navigation = data.get('navigation', {})
        dl.show_switch(self.controls['center-snap'], bool(navigation.get('center_snap', True)))
        edge = navigation.get('edge_pan', {})
        dl.show_switch(self.controls['edge'], bool(edge.get('cursor_pan', False)))
        mouse = data.get('cursor', {})
        self.mark_pointer(str(mouse.get('theme') or 'none'), int(mouse.get('size') or 24))
        back = data.get('background', {})
        self.background_on = back.get('type') != 'none'
        dl.show_switch(self.controls['bg-enabled'], self.background_on)
        name = Path(back['path']).stem if back.get('path') else back.get('type', 'default')
        self.mark(name if self.background_on else 'none')

    def show(self, st, audio, light):
        if self.busy:
            return False
        if lang.chosen() != lang.now:
            self.use_language(lang.chosen())
        self.syncing = True
        try:
            prefs = dl.prefs()
            if self.skin and dl.cards_ascii() != self.fancy:
                self.fancy = not self.fancy
                self.dress()
            ui_s = dl.ui_scale()
            if ui_s != self.scale:
                self.scale = ui_s
                self.restyle()
            font_s = dl.settings_font_scale()
            if font_s != self.font_scale:
                self.font_scale = font_s
                self.restyle()
            self._scale('ui-scale', round(ui_s * 100))
            self._scale('settings-font-scale', round(font_s * 100))
            self._scale('dot-brightness', round(dl.dot_brightness() * 100))
            self._scale('bar-scale', round(dl.bar_scale() * 100))
            self._scale('dock-scale', round(dl.dock_scale() * 100))
            self._scale('bg-ascii-size', dl.bg_ascii_size())
            stamp = CONFIG.stat().st_mtime_ns if CONFIG.exists() else 0
            if stamp != self.stamp:
                self.read_config()
            layers = st.get('layers', [])
            pinned = [w.get('app_id') or '' for w in st.get('pinned', [])]
            for name in ('bar', 'dock', 'hud'):
                dl.show_switch(self.controls[name], any(n.endswith('-' + name) for n in layers) or
                                               any(n.endswith('.' + name) for n in pinned))
            mode = dl.dock_hide_mode()
            dl.show_switch(self.controls['dock-auto-hide'], mode == 'auto')
            dl.show_switch(self.controls['dock-smart-hide'], mode == 'smart')
            self.refresh_dock_pins()
            self.refresh_dock_layouts()
            self.mark_favorites()
            for name in dl.SCRATCHPADS:
                status = dl.scratch_status(name, st)
                b = self.controls['pad-' + name]
                self._lit(b, status == 'open')
                self._tooltip(b, {'open': 'In view · click to hide', 'hidden': 'Running, hidden · click to show',
                                  'closed': 'Click to open'}[status])
            if self.page == 'widgets' and self.gallery_view is not None:
                self.gallery_view.sync(st)
            self._lit('awake', dd.awake_pid())
            dl.show_switch(self.controls['awake-lid'], prefs.get('awake_lid') is True)
            after = dl.sleep_after()
            for n in SLEEPS:
                for prefix in ('sleep-', 'disp-sleep-', 'bat-sleep-'):
                    self._lit(f'{prefix}{n}', n == after)
            off_after = dl.screen_off_after()
            for n in SCREEN_OFFS:
                for prefix in ('screen-off-', 'disp-screen-off-', 'bat-screen-off-'):
                    self._lit(f'{prefix}{n}', n == off_after)
            for name in ('sleep-lock', 'disp-sleep-lock', 'bat-sleep-lock'):
                dl.show_switch(self.controls[name], prefs.get('sleep_lock') is True)
            notices_on = prefs.get('notices', True) is not False
            dnd_on = prefs.get('dnd') is True
            dl.show_switch(self.controls['notices'], notices_on)
            dl.show_switch(self.controls['dnd'], dnd_on)
            dl.show_switch(self.controls['notice-chime'], prefs.get('notice_chime') is True)
            self._sensitive('dnd', notices_on)
            self._sensitive('notice-chime', notices_on)
            self._sensitive('notif-preview', notices_on and not dnd_on)
            text = ('Drawn by AsciiWm at the top right of the screen.' if notices_on else
                    'Left to another notification program (mako, dunst, swaync, fnott).')
            if notices_on and dnd_on:
                text += ' Do Not Disturb is on, so banners are hidden.'
            if self.notif_status.get_text() != text:
                self.notif_status.set_text(text)
            if self.page == 'battery' and self.battery_info is not None:
                self.show_battery(self.battery_info)
            for key in POWER:
                b = self.controls['bat-power-' + key]
                self._sensitive(b, bool(self.power) and key in self.power[1])
                self._lit(b, bool(self.power) and self.power[0] == key)
            scheme = dl.color_scheme()
            for key in ('dark', 'light'):
                self._lit('scheme-' + key, key == scheme)
            colors = dl.shell_palette()
            accent = dl.theme_accent() or design.LED
            bright = dl.dot_brightness()
            style = dl.theme_style()
            if colors != self.colors or accent != self.accent or bright != self.dot_bright or style != self.theme_style:
                self.colors, self.accent, self.theme_style = colors, accent, style
                self.restyle()
            theme = dl.current_theme_name()
            if theme == 'custom':
                shown = dl.custom_theme() or dl.CUSTOM_DEFAULT
            else:
                shown = {**(dl.custom_theme() or dl.CUSTOM_DEFAULT), 'accent': accent, **colors}
            if self.color_buttons and (shown != self.custom_colors or theme == 'custom'):
                self.sync_custom_colours(shown)
            self._lit('theme-default', not theme)
            self._lit('theme-custom', theme == 'custom')
            for name in self.theme_names:
                self._lit('theme-' + name, name == theme)
            if self.theme_cards is not None:
                self.refresh_theme_details()
            for prefix, key in (('open-', 'open_animation'), ('close-', 'close_animation')):
                style = getattr(self, 'animations', {}).get(key, 'pop')
                for choice, _ in dl.ANIMATION_STYLES:
                    self._lit(prefix + choice, choice == style)
            dl.show_switch(self.controls['sleep-lock'], prefs.get('sleep_lock') is True)
            if dl.bar_side() != self.side:
                self.place()
            for key in dl.BAR_SIDES:
                self._lit('side-' + key, key == self.side)
            mode = dl.bar_mode()
            for key in dl.BAR_MODES:
                self._lit('mode-' + key, key == mode)
            layout = dl.bar_layout()
            for key in dl.BAR_LAYOUTS:
                self._lit('layout-' + key, key == layout)
            active_prof = prefs.get('bar_profile')
            for name in dl.BAR_PRESET_PROFILES:
                self._lit('prof-' + name, name == active_prof)
            twelve = dl.clock_12()
            self._lit('clock-12', twelve)
            self._lit('clock-24', not twelve)
            hidden = dl.bar_hidden()
            for key in dl.BAR_PARTS:
                self._lit('part-' + key, key not in hidden)
            dl.show_switch(self.controls['bar-ascii'], dl.bar_ascii())
            self.show_music()
            dl.show_switch(self.controls['cards-ascii'], dl.cards_ascii())
            dl.show_switch(self.controls['menu-ascii'], dl.menu_ascii())
            mstyle = dl.menu_style()
            for key in dl.MENU_STYLES:
                self._lit('menu-style-' + key, key == mstyle)
            pick = prefs.get('terminal')
            term = pick if isinstance(pick, str) and pick in self.terminals else (
                'foot' if 'foot' in self.terminals else (self.terminals[0] if self.terminals else 'foot'))
            for name in self.terminals:
                self._lit('term-' + name, name == term)
            try:
                size = int(prefs.get('terminal_font_size', 12))
            except (TypeError, ValueError):
                size = 12
            self._scale('terminal-font-size', min(32, max(6, size)))
            self._sensitive('terminal-font-size', term == 'foot')
            self._tooltip(self.controls['terminal-font-size'].get_parent(),
                          'Text size for foot, the original terminal' if term == 'foot'
                          else 'Only foot, the original terminal, takes this text size')
            placement = getattr(self, 'placement', 'auto')
            for key in ('auto', 'cursor', 'center'):
                self._lit('place-' + key, key == placement)
            wplace = dl.widget_placement()
            for key in dl.WIDGET_PLACEMENTS:
                self._lit('wplace-' + key, key == wplace)
            dl.show_switch(self.controls['reopen'], prefs.get('reopen', True) is not False)
            last, when = self._last_backup()
            self._sensitive('restore', bool(last))
            self._text(self.saved, 'Last backup ' + lang.strftime('%d %b %H:%M', time.localtime(when))
                       if last and when is not None else 'No backup yet')
            apps = [w for w in st.get('windows', []) if dl.is_app(w)]
            self._text(self.about, f'{len(apps)} app windows · zoom {dl.zoom(st)*100:.0f}% · running {self.uptime()}')
            self._visible(self.power_card, bool(self.power))
            self._visible(self.power_row, bool(self.power))
            for key in POWER:
                b = self.controls['power-' + key]
                self._sensitive(b, bool(self.power) and key in self.power[1])
                self._lit(b, self.power and self.power[0] == key)
            self._visible(self.volume_row, bool(audio))
            self._visible(self.light_row, light is not None)
            self._visible(self.sound_card, bool(audio) or light is not None)
            if audio and 'volume' not in self.waiting:
                self._scale('volume', min(100, audio[0]))
                if audio[1]:
                    self._text(self.controls['mute'].get_child(), 'muted')
            if light is not None and 'brightness' not in self.waiting:
                self._scale('brightness', light)
        finally:
            self.syncing = False
            if self.skin and self.fancy:
                self.skin.refresh()
        return False

    def uptime(self):
        now = time.monotonic()
        cache = getattr(self, '_uptime_cache', None)
        if cache and now - cache[0] < 20:
            return cache[1]
        try:
            start = Path(f'/proc/{dl._peer_pid(Path(SOCK))}').stat().st_mtime
        except OSError:
            self._uptime_cache = (now, 'for an unknown time')
            return 'for an unknown time'
        minutes = int(time.time() - start) // 60
        text = f'{minutes // 1440} d {minutes // 60 % 24} h' if minutes >= 1440 else f'{minutes // 60} h {minutes % 60} min'
        self._uptime_cache = (now, text)
        return text

    def apply(self, st, audio, light, sig):
        if self.busy:
            return False
        self.show(st, audio, light)
        self._shown_sig = sig
        return False

    def poll(self):
        while True:
            self.wake.clear()
            st = self.feed.latest() or dl.state() or {}
            audio = light = None
            battery = None
            if self.page in ('control', 'battery'):
                if self.power is None or self.polls % 6 == 0:
                    self.power = dd.power_profiles()
            if self.page == 'control':
                audio = dd.audio(dd.SINK)
                light = dd.backlight()
            if self.page == 'battery':
                if self.battery_info is None or self.polls % 4 == 0:
                    self.battery_info = dd.battery_details()
                battery = self.battery_info
            self.polls += 1
            try:
                backups_stamp = (dl.state_home() / 'awm' / 'backups').stat().st_mtime_ns
            except OSError:
                backups_stamp = None
            try:
                config_stamp = CONFIG.stat().st_mtime_ns
            except OSError:
                config_stamp = None
            sig = (repr(st), repr(dl.prefs()), config_stamp, backups_stamp, self.page,
                   audio, light, self.power, repr(battery), bool(dd.awake_pid()), int(time.time() // 60))
            if sig != self._shown_sig:
                GLib.idle_add(self.apply, st, audio, light, sig)
            busy_page = self.page in ('control', 'battery')
            wait = 1.5 if busy_page else min(30.0, max(1.0, 60.0 - time.time() % 60))
            self.wake.wait(wait)

    def load_bg_thumbs(self):
        cache = dl.thumb_cache_dir()
        w, h = (n * getattr(self, 'pixels', 1) for n in THUMB)

        def load_one(item):
            path, pic = item
            cached = cache / f'{path.stem}_{w}x{h}.png'
            try:
                src_mtime = path.stat().st_mtime
                if cached.is_file() and cached.stat().st_mtime >= src_mtime:
                    texture = Gdk.Texture.new_from_filename(str(cached))
                    GLib.idle_add(lambda p=pic, t=texture: p.set_paintable(t) and False)
                    return
                buf = GdkPixbuf.Pixbuf.new_from_file(str(path))
                k = max(w / buf.get_width(), h / buf.get_height())
                buf = buf.scale_simple(max(w, round(buf.get_width()*k)), max(h, round(buf.get_height()*k)),
                                       GdkPixbuf.InterpType.BILINEAR)
                buf = buf.new_subpixbuf((buf.get_width()-w)//2, (buf.get_height()-h)//2, w, h)
                try:
                    buf.savev(str(cached), 'png', [], [])
                except GLib.Error:
                    pass
                texture = Gdk.MemoryTexture.new(buf.get_width(), buf.get_height(), Gdk.MemoryFormat.R8G8B8,
                                                buf.read_pixel_bytes(), buf.get_rowstride())
                GLib.idle_add(lambda p=pic, t=texture: p.set_paintable(t) and False)
            except (GLib.Error, OSError):
                pass

        items = list(self.pictures.items())
        if len(items) > 1:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=min(4, len(items))) as pool:
                list(pool.map(load_one, items))
        else:
            for item in items:
                load_one(item)

    def start_thumbs(self, name, work):
        if name not in self._thumbs_started:
            self._thumbs_started.add(name)
            threading.Thread(target=work, daemon=True).start()

    def load_pointer_thumbs(self):
        for name, (pic, high) in getattr(self, 'arrows', {}).items():
            texture = picture(pointers.find('default' if name == 'none' else name, 'default', ROOT), high * self.pixels)
            GLib.idle_add(pic.show_picture, texture)

    def run(self):
        try:
            from gi.repository import GLibUnix
            watch = GLibUnix.signal_add
        except (ImportError, AttributeError):
            watch = GLib.unix_signal_add
        watch(GLib.PRIORITY_HIGH, signal.SIGTERM, self.quit)
        self.win.connect('map', lambda *_: GLib.idle_add(self.finish_open))
        self.win.present()
        self.pixels = self.win.get_scale_factor()
        self.loop.run()
        self.win.set_visible(False)
        self.win.get_display().flush()
        if self.jobs is not None:
            for _, job in self.waiting.values():
                self.jobs.submit(job)
            self.jobs.shutdown(wait=True)

    def finish_open(self):
        if self._open_done:
            return False
        self._open_done = True
        from concurrent.futures import ThreadPoolExecutor
        self.jobs = ThreadPoolExecutor(1)
        self._build_queue = [key for key in PAGES if key not in self.pages_built]
        GLib.idle_add(self._build_step)
        return False

    def _build_step(self):
        """Build one hidden page per idle turn, so the first page shows at once."""
        if not self._build_queue:
            self._open_pages_done()
            return False
        key = self._build_queue.pop(0)
        if key not in self.pages_built:
            self.build_page(key)
        if self._build_queue:
            return True
        self._open_pages_done()
        return False

    def _open_pages_done(self):
        self.syncing = True
        try:
            self.read_config()
            self.show_music()
        finally:
            self.syncing = False
        self.turn(self.page, False)
        threading.Thread(target=self.poll, daemon=True).start()
        return False

if __name__ == '__main__':
    dl.write_pid('settings', os.getpid())
    try:
        Settings().run()
    finally:
        if dl.read_pid('settings') == os.getpid():
            dl.clear_pid('settings')
