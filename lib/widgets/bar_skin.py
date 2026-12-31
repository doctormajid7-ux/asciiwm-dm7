"""The bar, every card, sheet and menu drawn from characters that follow the pointer.

lib/eye/strip.c does the drawing. This side tells it where the islands, gauges and controls
are, feeds it the pointer, and stops asking for frames as soon as everything has settled.
"""
import ctypes as ct
import json
from pathlib import Path
import socket
import threading
import time

import cairo
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import GLib, Gtk  # noqa: E402

import design  # noqa: E402

ISLAND, QUIET, BUTTON, GAUGE, BOX, FRAME, CLOCK, PANEL, SLIDER, SWITCH, WORD, RULE, CHECK, RING, DATE, LYRICS = range(16)
LIT, FLAT, OFF, PICTURE, HELD = 1, 2, 4, 8, 16  # flags of a panel's BUTTON
WARN = design.WARN
FRAME_TIME = 1 / 62
REST, MOVING = .034, .012


class Item(ct.Structure):
    _fields_ = [('kind', ct.c_int32), ('flags', ct.c_int32), ('x', ct.c_float), ('y', ct.c_float), ('w', ct.c_float),
                ('h', ct.c_float), ('value', ct.c_float), ('colour', ct.c_uint32), ('text', ct.c_char * 8)]


def rgb(text):
    return int(text.lstrip('#')[:6], 16)


def load(path):
    """The painter, or None where it was never built: the bar then keeps its plain look."""
    try:
        lib = ct.CDLL(str(path))
        lib.strip_open.argtypes, lib.strip_open.restype = [ct.c_int] * 3, ct.c_bool
        lib.strip_items.argtypes, lib.strip_items.restype = [ct.POINTER(Item), ct.c_int], None
        lib.strip_colours.argtypes, lib.strip_colours.restype = [ct.POINTER(ct.c_uint32)], None
        lib.strip_step.argtypes, lib.strip_step.restype = [ct.c_float] * 3, ct.c_bool
        lib.strip_ping.argtypes, lib.strip_ping.restype = [ct.c_float] * 2, None
        lib.strip_paint.argtypes, lib.strip_paint.restype = [ct.c_void_p], None
        lib.strip_clock_width.argtypes, lib.strip_clock_width.restype = [ct.c_char_p], ct.c_float
        lib.strip_date_width.argtypes, lib.strip_date_width.restype = [ct.c_char_p], ct.c_float
        lib.strip_picture.argtypes = [ct.c_void_p] * 2 + [ct.c_int] * 2 + [ct.c_float] * 3
        lib.strip_picture.restype = None
        lib.strip_word_width.argtypes, lib.strip_word_width.restype = [ct.c_int], ct.c_float
    except (OSError, AttributeError):
        return None
    return lib


def layout_gap(layout, scale=1.0):
    """Space between the five bar groups: flush inside one frame, loose when they float."""
    if layout in ('boxed', 'tmux'):
        return 0
    if layout == 'hud':
        return max(4, round(6 * scale))
    return max(8, round(10 * scale))


def layout_css(accent, scale=1.0, layout='islands', vertical=False):
    """Surface arrangement of the four bar layouts, layered after the theme family rules."""
    if layout not in ('boxed', 'tmux', 'hud'):
        return ''
    px = design.px
    ink, text, muted = design.SURFACE, design.TEXT, design.MUTED
    alpha = 1.0 if design.STYLE in ('paper', 'phosphor', 'brutal') else .93
    edge = 'right' if vertical else 'bottom'
    cross = 'top' if vertical else 'left'
    flat = 'background-color: transparent; background-image: none; border: 0; border-radius: 0; box-shadow: none;'
    if layout == 'boxed':
        rad = 0 if design.RADIUS_ISLAND in (0, '0') else px(design.RADIUS_ISLAND, scale)
        return f"""
.bar-boxed {{ background-color: {design.rgba(ink, alpha)}; {design.SCANLINE}
  border: {px(1, scale)}px solid {design.rgba(muted, .42)}; border-radius: {rad}px;
  padding: {px(1, scale)}px; box-shadow: {design.SHADOW_ISLAND}; }}
.bar-boxed .island {{ {flat} padding: {px(3, scale)}px {px(8, scale)}px; }}
.bar-boxed .island.island-tools, .bar-boxed .island.island-centre,
.bar-boxed .island.island-links, .bar-boxed .island.island-right {{
  border-{cross}: {px(1, scale)}px solid {design.rgba(muted, .16)}; }}
"""
    if layout == 'tmux':
        sep = f'border-{cross}: {px(1, scale)}px solid {design.rgba(muted, .24)};'
        return f"""
.bar-tmux {{ background-color: {design.rgba(ink, alpha)}; {design.SCANLINE}
  border: {px(1, scale)}px solid {design.rgba(muted, .42)}; border-{edge}: {px(2, scale)}px solid {accent};
  border-radius: 0; padding: 0; box-shadow: none; }}
.bar-tmux .island {{ {flat} padding: {px(3, scale)}px {px(8, scale)}px; }}
.bar-tmux .island.island-tools, .bar-tmux .island.island-centre,
.bar-tmux .island.island-links, .bar-tmux .island.island-right {{ {sep} }}
.bar-tmux .island.island-left {{ background-color: {design.rgba(accent, .17)}; }}
.bar-tmux .island .word {{ letter-spacing: 1.2px; }}
"""
    rule = f'border-{edge}: {px(1, scale)}px solid {design.rgba(muted, .32)};'
    return f"""
.bar-hud {{ background-color: transparent; border: 0; border-radius: 0; box-shadow: none;
  padding: {px(1, scale)}px {px(4, scale)}px {px(3, scale)}px; {rule} }}
.bar-hud .island {{ {flat} padding: {px(2, scale)}px {px(6, scale)}px; }}
.bar-hud .island.island-links, .bar-hud .island.island-right {{
  border-{cross}: {px(1, scale)}px solid {design.rgba(muted, .18)}; padding-{cross}: {px(8, scale)}px; }}
.bar-hud .island .word {{ letter-spacing: 1px; }}
"""


def css(p, accent, scale=1.0, layout='islands', vertical=False):
    """Ferron x dotmatrix bar: compact dark glass islands with red LED states, skinned per style family."""
    px = design.px
    ink, text, muted, dim = design.SURFACE, design.TEXT, design.MUTED, design.DIM
    accent = accent or design.LED
    island_alpha = 1.0 if design.STYLE in ('paper', 'phosphor', 'brutal') else .93
    tip_radius = px(min(8, design.RADIUS_FIELD, design.RADIUS_ITEM), scale)
    swatch_radius = px(min(6, design.RADIUS_ITEM), scale)
    clock_size = 20 if design.STYLE in ('paper', 'slate') else 21
    return f"""
window {{ background: transparent; }}
.island {{ background-color: {design.rgba(ink, island_alpha)}; {design.SCANLINE}border: {px(design.ISLAND_BORDER, scale)}px solid {design.rgba(muted, .22)};
          border-radius: {px(design.RADIUS_ISLAND, scale)}px; padding: {px(3, scale)}px {px(8, scale)}px;
          min-height: {px(design.BAR_ISLAND_MIN, scale)}px;
          box-shadow: {design.SHADOW_ISLAND}; }}
.island label {{ color: {text}; font-family: {design.FONT_UI}; font-size: {px(12, scale)}px; }}
.island .sub {{ color: {muted}; font-size: {px(10, scale)}px; }}
.island .main {{ font-size: {px(13, scale)}px; font-weight: 600; }}
.island .clock {{ color: {design.dot_ink(text)}; font-family: {design.FONT_DOT}; font-size: {px(clock_size, scale)}px;
                 font-weight: {design.DISPLAY_WEIGHT}; letter-spacing: .3px; }}
.island .clock-date {{ color: {design.dot_ink(text)}; font-family: {design.FONT_DOT}; font-size: {px(12, scale)}px;
                       font-weight: {design.TITLE_WEIGHT}; letter-spacing: .2px; }}
.island .glyph {{ font-family: {design.FONT_ICON}; font-size: {px(18, scale)}px; }}
.island .word {{ font-family: {design.FONT_UI}; font-size: {px(10, scale)}px; font-weight: {design.BRAND_WEIGHT}; letter-spacing: .7px; }}
.island .num {{ color: {design.dot_ink(text)}; font-family: {design.FONT_DOT}; font-size: {px(12, scale)}px; font-weight: {design.DISPLAY_WEIGHT}; }}
.island .weather {{ color: {design.dot_ink(text)}; font-family: {design.FONT_DOT}; font-size: {px(14, scale)}px;
                    font-weight: {design.DISPLAY_WEIGHT}; letter-spacing: .2px; }}
.island .ring-word {{ color: {design.dot_ink(text)}; font-family: {design.FONT_DOT}; font-size: {px(8.5, scale)}px;
                      font-weight: {design.DISPLAY_WEIGHT}; letter-spacing: -.1px; }}
.island .ring-pct {{ color: {design.dot_ink(text)}; font-family: {design.FONT_DOT}; font-size: {px(8, scale)}px;
                     font-weight: {design.DISPLAY_WEIGHT}; letter-spacing: -.2px; }}
.island button {{ background: transparent; color: {text}; border: {px(design.BUTTON_BORDER, scale)}px solid transparent;
                 box-shadow: none; outline: none; border-radius: {px(design.RADIUS_ITEM, scale)}px;
                 padding: 0 {px(6, scale)}px; min-height: {px(28, scale)}px; min-width: {px(28, scale)}px;
                 transition: background 120ms ease-out, border-color 120ms ease-out; }}
.island button:hover {{ background: {design.rgba(text, .08)}; border-color: {design.rgba(text, .10)}; }}
.island button:active {{ background: {design.rgba(text, .15)}; }}
.island button.lit {{ background: {design.rgba(accent, .17)}; border-color: {design.rgba(accent, .42)}; }}
.island button.lit label {{ color: {design.LED_SOFT}; }}
.island button.hot {{ background: {design.rgba(WARN, .18)}; border-color: {design.rgba(WARN, .45)}; }}
.island button.hot label {{ color: {WARN}; }}
.island button.tool {{ padding: 0 {px(5, scale)}px; }}
.island button.tool .glyph {{ font-size: {px(19, scale)}px; }}
.island button.app {{ padding: {px(3, scale)}px {px(5, scale)}px; min-width: {px(36, scale)}px; min-height: {px(44, scale)}px; }}
.island button.app:hover {{ background: {design.rgba(text, .08)}; border-color: {design.rgba(text, .12)}; }}
.island button.app.focused {{ background: {design.rgba(accent, .15)}; border-color: {design.rgba(accent, .40)}; }}
.island button.app .dock-glyph {{ font-family: {design.FONT_ICON}; font-size: {px(23, scale)}px; }}
.island button.app .dock-word {{ font-family: {design.FONT_UI}; font-size: {px(8, scale)}px; font-weight: {design.BRAND_WEIGHT}; letter-spacing: .4px; }}
.island button.app .dash {{ background: transparent; min-height: {px(3, scale)}px; min-width: {px(3, scale)}px;
                           border-radius: {px(design.RADIUS_PILL, scale)}px; padding: 0; }}
.island button.app.running .dash {{ background: {design.rgba(accent, .85)}; }}
.island button.app.focused .dash, .island button.app.running.focused .dash {{ background: {design.LED_SOFT}; }}
.dock-popover {{ background: transparent; border: 0; box-shadow: none; padding: 0; }}
.dock-menu {{ background: {design.rgba(design.SURFACE, .98)}; {design.SCANLINE}border: {px(design.CARD_BORDER, scale)}px solid {design.BORDER};
             border-radius: {px(min(10, design.RADIUS_ITEM + 3), scale)}px; padding: {px(6, scale)}px;
             box-shadow: {design.SHADOW_PANEL}; min-width: {px(150, scale)}px; }}
.dock-menu .dock-menu-name {{ color: {design.MUTED}; font-family: {design.FONT_UI}; font-size: {px(11, scale)}px;
                              padding: {px(2, scale)}px {px(6, scale)}px {px(4, scale)}px; }}
.dock-menu button.dock-menu-item {{ background: transparent; border: {px(design.BUTTON_BORDER, scale)}px solid transparent;
                                      border-radius: {px(design.RADIUS_ITEM, scale)}px; padding: {px(4, scale)}px {px(8, scale)}px;
                                      min-height: {px(28, scale)}px; color: {design.TEXT}; box-shadow: none; }}
.dock-menu button.dock-menu-item:hover {{ background: {design.rgba(design.TEXT, .08)}; border-color: {design.rgba(design.TEXT, .12)}; }}
.dock-menu button.dock-menu-item label {{ color: {design.TEXT}; font-family: {design.FONT_UI}; font-size: {px(12, scale)}px; }}
.dash {{ background: {design.rgba(text, .32)}; border-radius: {px(design.RADIUS_PILL, scale)}px; min-height: {px(4, scale)}px; min-width: {px(4, scale)}px;
        transition: min-width 170ms cubic-bezier(.2,.82,.29,1), min-height 170ms ease-out, background 120ms ease-out; }}
.focused .dash {{ background: {accent}; border-radius: {px(design.RADIUS_PILL, scale)}px; min-width: {px(6, scale)}px; min-height: {px(6, scale)}px; }}
.asleep image, .asleep .word, .asleep .dash {{ opacity: .38; }}
.island .count {{ background: {accent}; color: {design.SURFACE}; border-radius: {px(design.RADIUS_PILL, scale)}px;
                 font-family: {design.FONT_DOT}; min-width: {px(12, scale)}px; min-height: {px(12, scale)}px;
                 padding: 0 {px(3, scale)}px; font-size: {px(9, scale)}px; font-weight: {design.DISPLAY_WEIGHT}; }}
.island .mark {{ color: {dim}; }}
.island .focused .mark {{ color: {accent}; }}
.swatch {{ background: {accent}; border: {px(design.BUTTON_BORDER, scale)}px solid {design.rgba(text, .35)}; border-radius: {swatch_radius}px;
           min-width: {px(14, scale)}px; min-height: {px(12, scale)}px; }}
.tool-icon {{ color: {text}; }}
.power-icon {{ color: {text}; }}
tooltip, tooltip.background {{ background: {design.SURFACE_2}; border: {px(design.BUTTON_BORDER, scale)}px solid {design.BORDER};
                              border-radius: {tip_radius}px; padding: 4px 8px; }}
tooltip label {{ color: {text}; font-family: {design.FONT_UI}; font-size: 11px; }}

/* Dock keys: pressed keycap, greyed idle app, stacked sheets for many windows, hover growth. */
.island.dock-apps button.app {{ background: {design.rgba(design.RAISED, .55)}; border: {px(1, scale)}px solid {design.rgba(muted, .20)};
    box-shadow: 0 {px(2, scale)}px 0 {design.rgba(design.INK, .55)}; padding: {px(4, scale)}px {px(6, scale)}px;
    min-width: {px(38, scale)}px; min-height: {px(46, scale)}px;
    transition: background 120ms ease-out, border-color 120ms ease-out, padding 140ms ease-out, min-width 140ms ease-out, min-height 140ms ease-out; }}
.island.dock-apps button.app:hover {{ background: {design.rgba(text, .09)}; border-color: {design.rgba(text, .16)}; }}
.island.dock-apps button.app:active {{ background: {design.rgba(accent, .24)};
    box-shadow: inset 0 {px(2, scale)}px {px(4, scale)}px {design.rgba(design.INK, .65)}; }}
.island.dock-apps button.app.focused {{ background: {design.rgba(accent, .20)}; border-color: {design.rgba(accent, .55)};
    box-shadow: inset 0 {px(2, scale)}px {px(5, scale)}px {design.rgba(design.INK, .70)}, 0 {px(1, scale)}px 0 {design.rgba(accent, .35)}; }}
.island.dock-apps button.app.focused .dock-glyph, .island.dock-apps button.app.focused .dock-word {{ color: {design.LED_SOFT}; }}
.island.dock-apps button.app.idle image, .island.dock-apps button.app.idle .dock-glyph,
.island.dock-apps button.app.idle .dock-word {{ opacity: .42; }}
.island.dock-apps button.app.idle .dash {{ background: transparent; }}
.island.dock-apps button.app.asleep image, .island.dock-apps button.app.asleep .dock-glyph,
.island.dock-apps button.app.asleep .dock-word {{ opacity: .58; }}
.island.dock-apps button.app.asleep .dash {{ background: transparent; border: 1px solid {design.rgba(accent, .7)}; }}
.island.dock-apps button.app.near {{ padding: {px(6, scale)}px {px(8, scale)}px; min-width: {px(42, scale)}px; min-height: {px(50, scale)}px; }}
.island.dock-apps button.app.mag {{ padding: {px(8, scale)}px {px(10, scale)}px; min-width: {px(48, scale)}px; min-height: {px(56, scale)}px; }}
.island.dock-apps button.app.near .dock-glyph {{ font-size: {px(26, scale)}px; }}
.island.dock-apps button.app.mag .dock-glyph {{ font-size: {px(31, scale)}px; }}
.island.dock-apps button.app.near .dock-word {{ font-size: {px(9, scale)}px; }}
.island.dock-apps button.app.mag .dock-word {{ font-size: {px(10, scale)}px; }}
.dock-sheets {{ margin-top: {px(-1, scale)}px; }}
.dock-sheet {{ background: {design.rgba(text, .30)}; border: 1px solid {design.rgba(design.SURFACE, .65)};
               border-radius: {px(2, scale)}px; min-height: {px(2, scale)}px; min-width: {px(24, scale)}px; }}
.dock-sheet.short {{ min-width: {px(18, scale)}px; }}
.dock-preview {{ background: {design.rgba(design.SURFACE, .985)}; color: {design.TEXT};
    border: {px(1, scale)}px solid {design.BORDER}; border-radius: {px(18, scale)}px;
    padding: {px(8, scale)}px; box-shadow: 0 12px 34px rgba(0, 0, 0, .46); }}
.dock-preview .thumb-tile {{ background: transparent; border: 1px solid transparent; box-shadow: none; padding: 0;
    border-radius: {px(12, scale)}px; min-height: 0; }}
.dock-preview .thumb-tile:hover {{ background: {design.RAISED}; border-color: transparent; }}
.dock-preview .thumb-card {{ background: {design.SURFACE_2}; border: 1px solid {design.BORDER};
    border-radius: {px(12, scale)}px; padding: {px(5, scale)}px; }}
.dock-preview .thumb-tile:hover .thumb-card {{ border-color: {accent}; }}
.dock-preview .thumb-picture {{ background: {design.INK}; border-radius: {px(8, scale)}px; }}
.dock-preview .thumb-title {{ color: {design.TEXT}; font-size: {px(12, scale)}px; font-family: {design.FONT_UI}; }}
.dock-preview .thumb-close {{ background: {design.rgba(design.SURFACE_2, .92)}; color: {design.TEXT};
    border: 1px solid {design.BORDER}; border-radius: 99px; min-width: {px(22, scale)}px; min-height: {px(22, scale)}px;
    padding: 0; margin: {px(4, scale)}px; font-size: {px(12, scale)}px; font-weight: 700; box-shadow: none; }}
.dock-preview .thumb-close:hover {{ background: {accent}; border-color: {accent}; }}
/* Dock step 2: folders, separators, drag targets and notification badges. */
.island.dock-apps button.dock-sep {{ background: transparent; border: 0; box-shadow: none; padding: 0;
    min-width: {px(11, scale)}px; min-height: {px(46, scale)}px; }}
.island.dock-apps button.dock-sep:hover {{ background: transparent; border: 0; }}
.island.dock-apps button.dock-sep .dock-sep-line {{ background: {design.rgba(muted, .45)}; min-width: {px(1, scale)}px;
    min-height: {px(28, scale)}px; border-radius: 1px; }}
.island.dock-apps button.dock-folder {{ background: {design.rgba(design.RAISED, .55)}; }}
.island.dock-apps.dragging button.app.dragging {{ opacity: .35; }}
.island.dock-apps.drop-out {{ background: {design.rgba(WARN, .10)}; }}
.island.dock-apps button.app.drop-before {{ box-shadow: inset {px(3, scale)}px 0 0 {accent}, 0 {px(2, scale)}px 0 {design.rgba(design.INK, .55)}; }}
.island.dock-apps button.app.drop-after {{ box-shadow: inset -{px(3, scale)}px 0 0 {accent}, 0 {px(2, scale)}px 0 {design.rgba(design.INK, .55)}; }}
.island.dock-apps button.app.drop-into {{ background: {design.rgba(accent, .30)}; border-color: {accent}; }}
.island.dock-apps button.app .dock-badge {{ background: {accent}; color: {design.SURFACE}; border-radius: 99px;
    font-family: {design.FONT_DOT}; font-size: {px(9, scale)}px; font-weight: 700; min-width: {px(14, scale)}px;
    min-height: {px(14, scale)}px; padding: 0 {px(4, scale)}px; margin: 0; box-shadow: 0 1px 2px rgba(0, 0, 0, .55); }}
.dock-menu button.dock-menu-item.dock-folder-row {{ padding: {px(3, scale)}px {px(6, scale)}px; }}
.dock-menu button.dock-menu-item .dock-folder-name {{ color: {design.TEXT}; font-family: {design.FONT_UI}; font-size: {px(12, scale)}px; }}
.dock-menu button.dock-menu-item .dock-folder-glyph {{ color: {design.TEXT}; font-family: {design.FONT_ICON}; font-size: {px(18, scale)}px; }}
.dock-menu button.dock-menu-item .dock-folder-word {{ color: {design.TEXT}; font-family: {design.FONT_UI}; font-size: {px(9, scale)}px; font-weight: 700; }}
.dock-menu button.dock-menu-item .dock-folder-count {{ color: {design.MUTED}; font-family: {design.FONT_DOT}; font-size: {px(10, scale)}px; }}
{design.motif_bar_css(scale)}
{layout_css(accent, scale, layout, vertical)}
"""


def ascii_css(p, accent, scale=1.0):
    """On top of css(): the characters behind the words replace every surface."""
    px = lambda n: max(1, round(n * scale))  # noqa: E731
    return f"""
.bar-boxed, .bar-tmux, .bar-hud {{ background: transparent; border-color: transparent; box-shadow: none; }}
.bar-tmux .island-left {{ background-color: transparent; }}
.island {{ background: transparent; border-color: transparent; box-shadow: none; }}
.island label {{ font-family: 'JetBrains Mono','DejaVu Sans Mono',monospace; font-size: {px(13)}px; }}
.island .clock-date, .island .weather, .island .ring-word, .island .ring-pct {{ font-family: 'JetBrains Mono','DejaVu Sans Mono',monospace; }}
.island .main {{ font-size: {px(13)}px; font-weight: 700; }}
.island .word {{ font-size: {px(11)}px; font-weight: 700; }}
.island .sub {{ font-size: {px(12)}px; }}
.island .num {{ font-size: {px(11)}px; }}
.island .glyph {{ font-family: 'Material Symbols Rounded'; font-size: {px(18)}px; }}
.island button {{ border: 0; border-radius: 4px; }}
.island button:hover {{ background: transparent; }}
.island button:hover label {{ color: mix({accent}, white, .35); }}
.island button.lit, .island button.app.focused {{ background: alpha({accent}, .16); }}
.island button.lit label {{ color: {accent}; }}
.island button.app .dock-glyph {{ font-family: 'Material Symbols Rounded'; font-size: {px(22)}px; }}
.island button.app .dock-word {{ font-family: 'JetBrains Mono','DejaVu Sans Mono',monospace; font-size: {px(8)}px; font-weight: 700; }}
.island button.app.running .dash {{ background: {accent}; }}
.island button.app.focused .dash {{ background: mix({accent}, white, .35); }}
.island .count {{ background: transparent; color: {accent}; padding: 0 {px(2)}px; min-width: 0; min-height: 0; font-size: {px(10)}px; }}
"""


def ask_reply(sock, what, key=None):
    """One question to the canvas; the reply under key, or None when it does not answer."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(3)
            s.connect(str(sock))
            s.sendall(json.dumps(what).encode() + b'\n')
            with s.makefile('rb') as lines:
                return json.loads(lines.readline())['Ok'][what if key is None else key]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ask(sock, what, key=None):
    """One question to the canvas, without starting a program for it. {} when it does not answer."""
    got = ask_reply(sock, what, key)
    return {} if got is None else got


class Feed:
    """The one Subscribe connection to a canvas. State goes to listeners, cursor positions to pointers."""
    _feeds = {}
    _all = threading.Lock()

    @classmethod
    def for_socket(cls, sock):
        path = str(sock)
        with cls._all:
            feed = cls._feeds.get(path)
            if feed is None:
                feed = cls._feeds[path] = cls(path)
                threading.Thread(target=feed.run, daemon=True).start()
            return feed

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.state_cbs, self.pointers = [], []
        self.state, self.at = None, None
        self.seen_cursor, self.legacy, self.legacy_check = False, False, None

    def latest(self):
        with self.lock:
            return self.state

    def on_state(self, callback):
        with self.lock:
            self.state_cbs.append(callback)
            st = self.state
        if st is not None:
            callback(st)

    def on_cursor(self, pointer):
        with self.lock:
            self.pointers.append(pointer)
            at, legacy = self.at, self.legacy
        if at:
            pointer.at = at
        if legacy:
            pointer.legacy_poll()

    def arm_legacy(self):
        with self.lock:
            if self.legacy or self.legacy_check:
                return

            def check():
                with self.lock:
                    self.legacy_check = None
                    if self.seen_cursor:
                        return
                    self.legacy = True
                    pointers = list(self.pointers)
                for pointer in pointers:
                    pointer.legacy_poll()

            self.legacy_check = threading.Timer(.5, check)
            self.legacy_check.daemon = True
            self.legacy_check.start()

    def run(self):
        """Read State and Cursor lines from one connection and give them to the waiting widgets."""
        while True:
            if not Path(self.path).is_socket():
                time.sleep(1)
                continue
            with self.lock:
                self.seen_cursor, self.legacy = False, False
                check, self.legacy_check = self.legacy_check, None
            if check:
                check.cancel()
            try:
                with socket.socket(socket.AF_UNIX) as s:
                    s.settimeout(3)
                    s.connect(self.path)
                    s.sendall(b'"Subscribe"\n')
                    with s.makefile('rb') as lines:
                        s.settimeout(None)
                        started = False
                        for line in lines:
                            try:
                                msg = json.loads(line)
                            except (ValueError, TypeError):
                                continue
                            if not isinstance(msg, dict):
                                continue
                            if 'State' in msg:
                                if not started:
                                    started = True
                                    self.arm_legacy()
                                st = msg['State']
                                with self.lock:
                                    self.state = st
                                    cbs = list(self.state_cbs)
                                for cb in cbs:
                                    try:
                                        cb(st)
                                    except Exception:
                                        pass
                            elif 'Cursor' in msg:
                                with self.lock:
                                    self.seen_cursor = True
                                    active = any(p.on.is_set() for p in self.pointers)
                                    pointers = list(self.pointers) if active else ()
                                if not active:
                                    continue
                                try:
                                    got = msg['Cursor']
                                    at = float(got['x']), float(got['y'])
                                except (KeyError, TypeError, ValueError):
                                    continue
                                with self.lock:
                                    self.at = at
                                for pointer in pointers:
                                    pointer.take(at)
            except (OSError, ValueError, TypeError):
                pass
            time.sleep(1)


class Pointer:
    """Where the mouse is on the canvas. Calls moved() on the main loop when it starts to move."""
    def __init__(self, sock, moved):
        self.path, self.moved = str(sock), moved
        self.at, self.busy, self.on = None, False, threading.Event()
        self.same = b''
        self.polling, self.feed = None, None
        if sock:
            self.feed = Feed.for_socket(sock)
            self.feed.on_cursor(self)

    def legacy_poll(self):
        if self.polling and self.polling.is_alive():
            return
        self.polling = threading.Thread(target=self.poll, daemon=True)
        self.polling.start()

    def poll(self):
        """Older canvas: ask for the cursor again and again while the skin is shown."""
        while True:
            if not Path(self.path).is_socket():
                time.sleep(1)
                continue
            if self.feed and self.feed.seen_cursor:
                return
            try:
                with socket.socket(socket.AF_UNIX) as sock:
                    sock.settimeout(3)
                    sock.connect(self.path)
                    with sock.makefile('rb') as lines:
                        while True:
                            self.on.wait()
                            sock.sendall(b'"Cursor"\n')
                            line = lines.readline()
                            if not line:
                                break
                            self.look(line)
                            time.sleep(MOVING if self.busy else REST)
            except OSError:
                pass
            time.sleep(1)

    def take(self, at):
        if at != self.at:
            self.at = at
            if not self.busy and self.on.is_set():
                self.busy = True
                GLib.idle_add(self.moved)

    def look(self, line):
        if line == self.same:
            return
        self.same = line
        try:
            got = json.loads(line)['Ok']['Cursor']
            at = float(got['x']), float(got['y'])
        except (ValueError, KeyError, TypeError):
            return
        self.take(at)


class Near:
    """Stands in for Pointer where the window itself says where the mouse is on it."""
    def __init__(self):
        self.at, self.busy, self.on = None, False, threading.Event()


class Skin(Gtk.DrawingArea):
    """Lies under the real widgets and paints everything behind the words and symbols."""
    def __init__(self, lib, sock, collect, frame=FRAME_TIME):
        super().__init__(can_target=False)
        self.lib, self.collect, self.frame = lib, collect, frame
        self.stale, self.ticking, self.last = True, False, 0
        self.surface = self.memory = None
        self.items = b''
        self.moving = 0
        self.origin = lambda: (0, 0)
        self.pointer = Pointer(sock, self.wake) if sock else Near()
        self.set_draw_func(self.draw)

    def switch(self, on):
        self.set_visible(on)
        (self.pointer.on.set if on else self.pointer.on.clear)()
        if on:
            self.touch()

    def colours(self, *values):
        self.lib.strip_colours((ct.c_uint32 * 6)(*map(rgb, values)))
        self.queue_draw()

    def touch(self, seconds=0):
        """Something changed place or value, and may go on changing for a moment."""
        self.stale = True
        if seconds:
            self.moving = time.monotonic() + seconds
            self.wake()
        self.queue_draw()

    def refresh(self):
        """Something may have changed. Look, and draw again only if it did."""
        if b''.join(map(bytes, self.collect(self))) != self.items:
            self.touch()

    def ping(self, x, y):
        self.lib.strip_ping(x, y)
        self.wake()

    def wake(self):
        if not self.ticking and self.get_visible():
            self.ticking, self.pointer.busy, self.last = True, True, 0
            self.add_tick_callback(self.tick)
        return False

    def tick(self, _w, clock):
        now = clock.get_frame_time() / 1e6
        gap = now - self.last if self.last else self.frame
        if gap < self.frame * .8:
            return True
        self.last = now
        sliding = time.monotonic() < self.moving
        self.stale = self.stale or sliding
        if (self.step(gap) or sliding) and self.get_visible():
            self.queue_draw()
            return True
        self.queue_draw()
        self.ticking = self.pointer.busy = False
        return False

    def step(self, gap):
        x, y = self.pointer.at or (0, 0)
        ox, oy = self.origin()
        return self.lib.strip_step(x - ox, y - oy, gap)

    def draw(self, _a, cr, w, h):
        k = max(1, min(4, self.get_scale_factor()))
        if not self.lib.strip_open(w, h, k):
            return
        fresh = not self.surface or (self.surface.get_width(), self.surface.get_height()) != (w*k, h*k)
        if self.stale or fresh:
            self.stale = False
            found = self.collect(self)
            self.items = b''.join(map(bytes, found))
            self.lib.strip_items((Item * len(found))(*found), len(found))
        if fresh:
            self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w*k, h*k)
            self.memory = ct.c_char.from_buffer(self.surface.get_data())
            if self.pointer.at:
                self.step(FRAME_TIME)
        self.surface.flush()
        self.lib.strip_paint(ct.addressof(self.memory))
        self.surface.mark_dirty()
        cr.scale(1/k, 1/k)
        cr.set_source_surface(self.surface, 0, 0)
        cr.paint()


def island_items(islands, area, calm=lambda _w: .20):
    """Rounded islands with their buttons, words and symbols, in the area's coordinates."""
    found = []

    def bounds(w):
        ok, b = w.compute_bounds(area)
        return (b.get_x(), b.get_y(), b.get_width(), b.get_height()) if ok and w.get_mapped() else None

    def walk(w):
        child = w.get_first_child()
        while child:
            if child.get_visible():
                b = bounds(child)
                if b and isinstance(child, Gtk.Button):
                    found.append(Item(BUTTON, FLAT, *b))
                if b and isinstance(child, (Gtk.Label, Gtk.Image)) and b[2] > 0:
                    found.append(Item(QUIET, 0, *b, calm(child)))
                walk(child)
            child = child.get_next_sibling()

    for island in islands:
        b = island.get_visible() and bounds(island)
        if b:
            found.append(Item(ISLAND, 0, *b, 21))
            walk(island)
    return found


def side(label):
    """Where the words of a label begin, from 0 at the left. Right to left turns it around."""
    at = label.get_xalign()
    return 1 - at if label.get_direction() == Gtk.TextDirection.RTL else at


def items_of(area, root, accent):
    """What the painter has to know about the widgets under root, in the area's coordinates."""
    found, ink = [], rgb(accent)

    def walk(w, clip):
        child = w.get_first_child()
        while child:
            ok, b = child.compute_bounds(area) if child.get_mapped() else (False, None)
            if ok:
                x, y = max(clip[0], b.get_x()), max(clip[1], b.get_y())
                wide = min(clip[2], b.get_x() + b.get_width()) - x
                high = min(clip[3], b.get_y() + b.get_height()) - y
                if wide > 0 and high > 0:
                    whole = b.get_x(), b.get_y(), b.get_width(), b.get_height()
                    show(child, whole, (x, y, wide, high), clip)
            child = child.get_next_sibling()

    def show(w, whole, b, clip):
        centre = clip[1] <= whole[1] + whole[3]/2 <= clip[3]
        if isinstance(w, Gtk.Button):
            has = w.has_css_class
            flags = (LIT*(has('lit') or has('primary')) | OFF*(not w.get_sensitive()) |
                     FLAT*(has('quiet') or has('tab') or has('ghost') or has('close')) |
                     PICTURE*(has('thumb') or has('swatch')))
            found.append(Item(QUIET, 0, *b, 0 if flags & PICTURE else .6))
            found.append(Item(BUTTON, flags, *b))
        elif isinstance(w, Gtk.Label):
            words = w.get_layout().get_pixel_size()[0] if w.get_text() else 0
            left = whole[0] + max(0, whole[2] - words) * side(w)
            if words:
                found.append(Item(QUIET, 0, left, b[1], min(words, whole[2]), b[3], .10))
            return
        elif isinstance(w, (Gtk.Entry, Gtk.PasswordEntry)):
            found.append(Item(QUIET, 0, *b, .12))
            found.append(Item(BUTTON, OFF*(not w.get_sensitive()), *b))
            return
        elif getattr(w, 'dots', False):
            return
        elif isinstance(w, (Gtk.TextView, Gtk.DrawingArea, Gtk.Picture)):
            found.append(Item(QUIET, 0, *b, .06 if isinstance(w, Gtk.TextView) else 0))
            ring = getattr(w, 'ring', None)
            if ring:
                part, colour = ring()
                found.append(Item(RING, 0, *whole, part, rgb(colour)))
            return
        elif isinstance(w, Gtk.Scale):
            a, z = w.get_slider_range()[-2:]
            long = max(1, whole[2] - 12)
            found.append(Item(QUIET, 0, *b, .12))
            if centre:
                found.append(Item(SLIDER, 0, whole[0] + 6, whole[1], long, whole[3], ((a + z)/2 - 6) / long, ink))
            return
        elif isinstance(w, (Gtk.ProgressBar, Gtk.LevelBar)):
            full = (w.get_fraction() if isinstance(w, Gtk.ProgressBar) else
                    (w.get_value() - w.get_min_value()) / ((w.get_max_value() - w.get_min_value()) or 1))
            found.append(Item(QUIET, 0, *b, .06))
            if centre:
                found.append(Item(SLIDER, 1, whole[0] + 6, whole[1], max(1, whole[2] - 12), whole[3], full, ink))
            return
        elif isinstance(w, Gtk.Switch):
            knob = w.get_last_child()
            ok, k = knob.compute_bounds(w)
            room = whole[2] - k.get_width() - 6
            at = (k.get_x() - 3) / room if ok and room > 0 else w.get_active()
            found.append(Item(QUIET, 0, *b, 0))
            if centre:
                found.append(Item(SWITCH, OFF*(not w.get_sensitive()), *whole, at, ink))
            return
        elif isinstance(w, Gtk.CheckButton):
            ok, k = w.get_first_child().compute_bounds(area)
            if ok and centre:
                box = k.get_x(), k.get_y(), k.get_width(), k.get_height()
                found.append(Item(QUIET, 0, *box, 0))
                found.append(Item(CHECK, 0, *box, w.get_active(), ink))
        elif isinstance(w, Gtk.Separator):
            if centre:
                found.append(Item(RULE, 0, *whole))
            return
        elif isinstance(w, Gtk.ListBoxRow) and w.is_selected():
            found.append(Item(BUTTON, LIT, *b))
        walk(w, (b[0], b[1], b[0] + b[2], b[1] + b[3]) if isinstance(w, Gtk.ScrolledWindow) else clip)

    walk(root, (0, 0, area.get_width(), area.get_height()))
    return found


class Sheet(Skin):
    """The skin of one card or sheet. It watches its own window: the mouse, and what changes on it."""
    LOOK = .1

    def __init__(self, lib, root, colours, word=None, sock=None):
        super().__init__(lib, sock, self.layout_items, 1/40)
        self.root, self.word, self.accent, self.ink = root, word, colours[0], rgb(colours[1])
        self.looked, self.later = 0, 0
        self.colours(*colours)
        self.connect('realize', lambda *_: self.get_frame_clock().connect('after-paint', self.painted))

    def layout_items(self, area):
        found = [Item(PANEL, 0, 0, 0, area.get_width(), area.get_height())] + items_of(area, self.root, self.accent)
        if self.word and getattr(self.word[0], 'dots', True):
            ok, b = self.word[0].compute_bounds(area)
            if ok:
                found.append(Item(WORD, 0, b.get_x(), b.get_y(), b.get_width(), b.get_height(), 0, self.ink,
                                  self.word[1].encode()[:8]))
        return found

    def painted(self, *_):
        """The window was drawn again, so a word or a value may be new. Never looks more often than needed."""
        if self.later:
            return
        wait = self.looked + self.LOOK - time.monotonic()
        if wait > 0:
            self.later = GLib.timeout_add(int(wait * 1000) + 1, self.look)
        else:
            self.look()

    def look(self):
        self.later, self.looked = 0, time.monotonic()
        self.refresh()
        return False

    def draw(self, a, cr, w, h):
        self.frame = 1/28 if w * h > 900000 else 1/40
        super().draw(a, cr, w, h)

    def mouse(self, _c, x, y):
        self.pointer.at = x, y
        self.wake()

    def gone(self, _c):
        if self.pointer.at:
            x, y = self.pointer.at
            self.pointer.at = x, -300 if y < self.get_height()/2 else self.get_height() + 300
            self.wake()


class Picture(Gtk.DrawingArea):
    """A window's picture in characters. Under the mouse it clears, so you can read what is there."""
    REACH = 95

    def __init__(self, lib, ground):
        super().__init__(hexpand=True, vexpand=True)
        self.lib, self.ground = lib, tuple(int(ground.lstrip('#')[i:i+2], 16)/255 for i in (0, 2, 4))
        self.source = self.small = self.drawn = self.near = None
        self.set_draw_func(self.draw)
        move = Gtk.EventControllerMotion()
        move.connect('enter', self.look)
        move.connect('motion', self.look)
        move.connect('leave', lambda *_: self.look())
        self.add_controller(move)

    def put(self, surface):
        self.source, self.small = surface, None
        self.queue_draw()

    def look(self, _c=None, x=None, y=None):
        self.near = None if x is None else (x, y)
        self.queue_draw()

    def draw(self, _a, cr, w, h):
        if not self.source:
            return
        k = max(1, min(4, self.get_scale_factor()))
        iw, ih = self.source.get_width(), self.source.get_height()
        fit = min(w*k / iw, h*k / ih)
        wide, high = max(1, round(iw*fit)), max(1, round(ih*fit))
        if not self.small or (self.small.get_width(), self.small.get_height()) != (wide, high):
            self.small, self.drawn = (cairo.ImageSurface(cairo.FORMAT_ARGB32, wide, high) for _ in range(2))
            c = cairo.Context(self.small)
            c.set_source_rgb(*self.ground)
            c.paint()
            c.scale(wide/iw, high/ih)
            c.set_source_surface(self.source, 0, 0)
            c.get_source().set_filter(cairo.FILTER_GOOD)
            c.paint()
            self.memory = [ct.c_char.from_buffer(s.get_data()) for s in (self.small, self.drawn)]
        self.small.flush()
        self.drawn.flush()
        left, top = (w - wide/k) / 2, (h - high/k) / 2
        x, y = ((self.near[0] - left)*k, (self.near[1] - top)*k) if self.near else (0, 0)
        self.lib.strip_picture(*(ct.addressof(m) for m in self.memory), wide, high, x, y, self.REACH*k if self.near else 0)
        self.drawn.mark_dirty()
        cr.translate(left, top)
        cr.scale(1/k, 1/k)
        cr.set_source_surface(self.drawn, 0, 0)
        cr.paint()
