"""Design system for the AWM v2 terminal shell.

One drawing style: JetBrains Mono everywhere, 2 px frames, 1 px rules, 4 px floating
islands and a flat dark-terminal depth. The seven themes in themes.json only change the
palette and accents.
"""
import ctypes as ct
import os
from pathlib import Path

# AWM v2 terminal palette — Cyber Noir is the default look.
INK = '#0b0d11'
SURFACE = '#10131a'
SURFACE_2 = '#161b24'
RAISED = '#161b24'
RAISED_HOVER = '#1e2533'
RAISED_ACTIVE = '#1e2533'
FIELD = '#0b0d11'
BORDER = '#2b3547'
BORDER_SOFT = '#1b2331'
BORDER_HOVER = '#38bdf8'

# Text and accents
TEXT = '#e6edf5'
MUTED = '#8291a8'
DIM = '#61718a'
LED = '#38bdf8'
LED_SOFT = '#7dd3fc'
LED_DEEP = '#0b3a55'
ACCENT2 = '#34d399'
WARN = '#f59e0b'
OK = '#34d399'
DANGER = '#f43f5e'

# Type — one monospace terminal face everywhere
_MONO = "'JetBrains Mono','DejaVu Sans Mono',monospace"
FONT_UI = _MONO
FONT_DOT = _MONO
FONT_MONO = _MONO
FONT_BRAND = _MONO
FONT_TITLE = _MONO
UI_WEIGHT = 500
FONT_ICON = "'Material Symbols Rounded'"

# Shape — TUI corners: 2 px frames, 4 px floating islands
RADIUS_PANEL = 2
RADIUS_CARD = 2
RADIUS_ITEM = 2
RADIUS_FIELD = 2
RADIUS_PILL = 2
RADIUS_ISLAND = 4
RADIUS_SLIDER = 0
RADIUS_SWITCH = 0
CARD_BORDER = 1
ISLAND_BORDER = 1
BUTTON_BORDER = 1

# Effects — dark terminal depth, no CRT scanlines by default
SHADOW_CARD = '0 14px 36px rgba(0,0,0,.6)'
SHADOW_PANEL = '0 14px 36px rgba(0,0,0,.6)'
SHADOW_ISLAND = '0 14px 36px rgba(0,0,0,.6)'
GLOW = False
ICON_STYLE = 'line'
ICON_STROKE = 1.0
DOTTED_TEXT = False
DISPLAY_WEIGHT = 700
TITLE_WEIGHT = 700
BRAND_WEIGHT = 700
SCANLINE = ''

# Bar
BAR_ISLAND_MIN = 28

_UI = _MONO

STYLE = 'phosphor'


def px(n, scale=1.0):
    return max(1, round(n * scale))


def rgba(colour, alpha=1.0):
    """CSS rgba() for a #rrggbb token, so GTK never has to parse alpha(#hex)."""
    h = colour.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f'rgba({r},{g},{b},{alpha:g})'


def _luma(colour):
    h = colour.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return .2126 * r + .7152 * g + .0722 * b


def ink_on(colour):
    """Black or white text over a filled accent, whichever reads better."""
    return '#111111' if _luma(colour) > .52 else '#ffffff'


DOT_BRIGHTNESS = 1.0


def dot_ink(colour):
    """Text colour; kept as a small hook for terminal display brightness."""
    if not DOTTED_TEXT:
        return colour
    h = colour.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    f = DOT_BRIGHTNESS
    return '#%02x%02x%02x' % tuple(max(0, min(255, round(v * f))) for v in (r, g, b))


def _mix(a, b, t):
    ah = a.lstrip('#'); bh = b.lstrip('#')
    ar, ag, ab = (int(ah[i:i + 2], 16) for i in (0, 2, 4))
    br, bg_, bb = (int(bh[i:i + 2], 16) for i in (0, 2, 4))
    return '#%02x%02x%02x' % (round(ar + (br - ar) * t), round(ag + (bg_ - ag) * t), round(ab + (bb - ab) * t))


def apply_style(style='phosphor', motif='', fonts=None):
    """Keep the single AWM v2 terminal style; legacy arguments are accepted and ignored."""
    global STYLE
    STYLE = 'phosphor'
    _shadows()


def _shadows():
    """Card, panel and island shadows; CRT scanlines are always off in AWM v2."""
    global SHADOW_CARD, SHADOW_PANEL, SHADOW_ISLAND, SCANLINE
    if _luma(SURFACE) > .5:
        SHADOW_CARD = SHADOW_PANEL = SHADOW_ISLAND = '0 10px 28px rgba(24,26,28,.16)'
    else:
        SHADOW_CARD = SHADOW_PANEL = SHADOW_ISLAND = '0 14px 36px rgba(0,0,0,.6)'
    SCANLINE = ''


def apply_palette(colors, accent=None, style=None, motif=None, fonts=None):
    """Take the live terminal colours, accent and the single phosphor style."""
    global INK, SURFACE, SURFACE_2, RAISED, RAISED_HOVER, RAISED_ACTIVE, FIELD, BORDER, BORDER_SOFT, BORDER_HOVER
    global TEXT, MUTED, DIM, LED, LED_SOFT, LED_DEEP, ACCENT2, WARN, DANGER, DOT_BRIGHTNESS
    dl = None
    try:
        import awmlib as _dl
        dl = _dl
    except Exception:
        pass
    apply_style('phosphor')
    if not isinstance(colors, dict):
        colors = {}
    def pick(key, default):
        v = colors.get(key)
        return v.lower() if isinstance(v, str) and len(v) == 7 and v.startswith('#') else default
    bg, raised_ = pick('bg', '#10131a'), pick('raised', '#161b24')
    text, dim_, line = pick('text', '#e6edf5'), pick('dim', '#8291a8'), pick('line', '#2b3547')
    canvas = pick('canvas', '#0b0d11')
    hover = pick('hover', _mix(raised_, text, .10))
    led = accent if isinstance(accent, str) and len(accent) == 7 and accent.startswith('#') else '#38bdf8'
    led = led.lower()
    matched = None
    try:
        for entry in dl.themes().values() if dl is not None and hasattr(dl, 'themes') else ():
            bar = entry.get('bar') or {}
            if str(entry.get('accent', '')).lower() == led and str(bar.get('bg', '')).lower() == bg:
                matched = entry
                break
    except Exception:
        matched = None
    def theme_value(method, field, fallback, current):
        if matched is not None:
            v = matched.get(field)
            if isinstance(v, str) and len(v) == 7 and v.startswith('#'):
                return v.lower()
        try:
            v = getattr(dl, method)() if dl is not None and hasattr(dl, method) else None
        except Exception:
            v = None
        return v.lower() if isinstance(v, str) and len(v) == 7 and v.startswith('#') else (current or fallback)
    second = theme_value('theme_accent2', 'accent2', '#34d399', led)
    third = theme_value('theme_accent3', 'accent3', '#f59e0b', None)
    danger = theme_value('theme_danger', 'danger', '#f43f5e', None)
    light = _luma(bg) > .48
    new = {
        'INK': canvas,
        'SURFACE': bg,
        'SURFACE_2': _mix(bg, raised_, .55),
        'RAISED': raised_,
        'RAISED_HOVER': hover,
        'RAISED_ACTIVE': hover,
        'FIELD': canvas,
        'BORDER': line,
        'BORDER_SOFT': _mix(line, bg, .45),
        'BORDER_HOVER': led,
        'TEXT': text,
        'MUTED': dim_,
        'DIM': _mix(dim_, bg, .25),
        'LED': led,
        'LED_SOFT': _mix(led, '#ffffff', .28),
        'LED_DEEP': _mix(led, '#000000', .60),
        'ACCENT2': second,
        'WARN': third,
        'DANGER': danger,
    }
    old = {name: globals()[name] for name in new}
    for name, value in new.items():
        globals()[name] = value
    mapping = {}
    for name in new:
        if old[name] != new[name]:
            mapping.setdefault(old[name], new[name])
    try:
        DOT_BRIGHTNESS = dl.dot_brightness() if dl is not None else 1.0
    except Exception:
        DOT_BRIGHTNESS = 1.0
    _shadows()
    import sys as _sys
    dm = _sys.modules.get('dotmatrix')
    if dm is not None:
        dm.retheme(mapping)
    return new


def font_dirs():
    here = Path(__file__).resolve().parent
    seen = []
    for folder in (here.parent / 'assets' / 'fonts', here.parent.parent / 'assets' / 'fonts', here / 'fonts'):
        if folder not in seen:
            seen.append(folder)
    return seen


_fonts_loaded = None


def load_fonts():
    """Add every bundled font to this process via fontconfig."""
    global _fonts_loaded
    if _fonts_loaded is not None:
        return _fonts_loaded
    loaded = []
    try:
        fc = ct.CDLL('libfontconfig.so.1')
        fc.FcConfigAppFontAddFile.argtypes = [ct.c_void_p, ct.c_char_p]
        fc.FcConfigAppFontAddFile.restype = ct.c_bool
    except OSError:
        _fonts_loaded = loaded
        return loaded
    seen = set()
    for folder in font_dirs():
        if not folder.is_dir():
            continue
        for path in sorted(folder.iterdir()):
            if path.suffix.lower() not in ('.ttf', '.otf'):
                continue
            key = path.resolve()
            if key in seen:
                continue
            seen.add(key)
            if fc.FcConfigAppFontAddFile(None, os.fsencode(str(path))):
                loaded.append(str(path))
    _fonts_loaded = loaded
    return loaded


def buttons_css(scale=1.0, primary=None):
    primary = primary or LED
    on = ink_on(primary)
    return f"""
button {{ background: {RAISED}; color: {TEXT}; border: {px(BUTTON_BORDER, scale)}px solid {BORDER};
         border-radius: {px(RADIUS_ITEM, scale)}px; min-height: {px(28, scale)}px;
         padding: {px(2, scale)}px {px(9, scale)}px; font-family: {FONT_UI};
         font-size: {px(11, scale)}px; font-weight: 600; box-shadow: none; }}
button:hover {{ background: {RAISED_HOVER}; border-color: {LED}; color: {LED}; }}
button:hover label {{ color: {LED}; }}
button:active {{ background: {RAISED_ACTIVE}; }}
button:focus-visible {{ outline: 2px solid {primary}; outline-offset: 1px; }}
button.primary {{ background: {primary}; color: {on}; border-color: {primary}; }}
button.primary:hover {{ background: {LED_SOFT}; border-color: {LED_SOFT}; color: {on}; }}
button.primary label {{ color: {on}; }}
button.ghost {{ background: transparent; color: {MUTED}; border-color: transparent;
                min-width: {px(26, scale)}px; padding: {px(1, scale)}px {px(6, scale)}px; }}
button.ghost:hover {{ background: {RAISED_HOVER}; color: {TEXT}; border-color: transparent; }}
button.quiet {{ background: transparent; border-color: transparent; color: {MUTED}; }}
button.quiet:hover {{ background: {RAISED_HOVER}; color: {TEXT}; }}
button.lit {{ background: {rgba(LED, .16)}; border-color: {rgba(LED, .65)}; color: {LED}; }}
button.lit label {{ color: {LED}; }}
button:disabled {{ opacity: .42; }}
"""


def controls_css(scale=1.0, accent=None):
    accent = accent or LED
    sw_slider = max(0, RADIUS_SWITCH - 2)
    return f"""
switch {{ background: {FIELD}; border: {px(BUTTON_BORDER, scale)}px solid {BORDER}; border-radius: {px(RADIUS_SWITCH, scale)}px;
          min-height: 20px; min-width: 36px; }}
switch:checked {{ background: {rgba(accent, .25)}; border-color: {accent}; }}
switch slider {{ background: {MUTED}; border: 0; box-shadow: none; border-radius: {px(sw_slider, scale)}px;
                min-width: 14px; min-height: 14px; margin: 2px; }}
switch:checked slider {{ background: {accent}; }}
scale {{ padding: 4px 6px; min-height: 22px; }}
scale trough {{ background: {FIELD}; border: 1px solid {BORDER}; border-radius: {px(RADIUS_SLIDER, scale)}px; min-height: 6px; outline: none; }}
scale highlight {{ background: {accent}; border: 0; margin: 0; min-width: 0; border-radius: 0; min-height: 6px; }}
scale slider {{ background: {TEXT}; border: {px(BUTTON_BORDER, scale)}px solid {accent}; box-shadow: none;
                border-radius: 0; min-width: 12px; min-height: 16px; margin: -6px; }}
entry, passwordentry {{ background: {FIELD}; color: {TEXT}; border: {px(BUTTON_BORDER, scale)}px solid {BORDER};
                        border-radius: {px(RADIUS_FIELD, scale)}px; padding: 5px {px(9, scale)}px;
                        font-family: {FONT_UI}; font-size: {px(12, scale)}px; caret-color: {accent}; }}
entry:focus, passwordentry:focus {{ border-color: {accent}; }}
textview, textview text {{ background: {FIELD}; color: {TEXT}; font-family: {FONT_UI};
                           font-size: {px(12, scale)}px; }}
separator {{ background: {BORDER}; }}
levelbar block {{ border: 0; min-height: 6px; border-radius: 0; }}
levelbar block.empty {{ background: {FIELD}; }}
levelbar block.filled {{ background: {accent}; }}
progressbar {{ min-height: 6px; }}
progressbar trough {{ background: {FIELD}; border: 1px solid {BORDER}; border-radius: 0; min-height: 6px; padding: 0; }}
progressbar progress {{ background: {accent}; border: 0; border-radius: 0; min-height: 6px; }}
list, listbox, row {{ background: transparent; }}
row:selected, listbox row:selected {{ background: {RAISED_HOVER}; }}
scrollbar slider {{ background: {BORDER}; border-radius: 0; min-width: 6px; min-height: 6px; }}
scrollbar slider:hover {{ background: {accent}; }}
"""


def card_css(scale=1.0):
    """Shared GTK4 card and widget style."""
    return f"""
window {{ background: transparent; }}
.card {{ background-color: {SURFACE}; border: {px(CARD_BORDER, scale)}px solid {BORDER}; border-radius: {px(RADIUS_CARD, scale)}px;
         box-shadow: {SHADOW_CARD}; }}
.head {{ padding: {px(10, scale)}px {px(12, scale)}px 0 {px(14, scale)}px; }}
.brand {{ color: {LED}; font-family: {FONT_BRAND}; letter-spacing: {px(1.4, scale)}px;
          font-size: {px(9, scale)}px; font-weight: 700; }}
.title {{ color: {TEXT}; font-family: {FONT_DOT}; font-size: {px(16, scale)}px; font-weight: 700;
          letter-spacing: .3px; }}
.close {{ background: transparent; color: {MUTED}; border: 0; border-radius: {px(RADIUS_ITEM, scale)}px;
         min-width: {px(24, scale)}px; min-height: {px(24, scale)}px; padding: 0;
         font-family: {FONT_UI}; font-size: {px(14, scale)}px; box-shadow: none; }}
.close:hover {{ background: {RAISED_HOVER}; color: {DANGER}; }}
.body {{ padding: {px(8, scale)}px {px(14, scale)}px {px(12, scale)}px; }}
.tiny {{ font-family: {FONT_UI}; font-size: {px(9, scale)}px; letter-spacing: {px(1.1, scale)}px;
         color: {MUTED}; font-weight: 700; }}
.small {{ font-family: {FONT_UI}; font-size: {px(11, scale)}px; color: {MUTED}; }}
.dim {{ color: {MUTED}; }}
.mono {{ font-family: {FONT_MONO}; }}
.big {{ font-family: {FONT_DOT}; font-size: {px(52, scale)}px; font-weight: {DISPLAY_WEIGHT};
        letter-spacing: 0; color: {dot_ink(TEXT)}; }}
.mid {{ font-family: {FONT_DOT}; font-size: {px(30, scale)}px; font-weight: {DISPLAY_WEIGHT};
        letter-spacing: 0; color: {dot_ink(TEXT)}; }}
.pill {{ border: 1px solid {BORDER}; background: {RAISED}; border-radius: {px(RADIUS_PILL, scale)}px;
         padding: {px(1, scale)}px {px(7, scale)}px; font-family: {FONT_UI};
         font-size: {px(9, scale)}px; font-weight: 700; letter-spacing: .8px; }}
.pill.open {{ background: {rgba(LED, .16)}; border-color: {LED}; color: {LED}; }}
.pill.closed {{ background: transparent; color: {MUTED}; }}
.pill.warn {{ background: {rgba(WARN, .16)}; border-color: {WARN}; color: {WARN}; }}
.list-row {{ background: {rgba(TEXT, .03)}; border: 1px solid transparent;
             border-radius: {px(RADIUS_ITEM, scale)}px; padding: {px(6, scale)}px {px(10, scale)}px; }}
button.row-item {{ background: {rgba(TEXT, .03)}; border: 1px solid transparent;
                   border-radius: {px(RADIUS_ITEM, scale)}px; padding: {px(5, scale)}px {px(10, scale)}px;
                   min-height: {px(34, scale)}px; }}
button.row-item:hover {{ background: {rgba(TEXT, .07)}; border-color: {rgba(TEXT, .09)}; }}
button.row-item.lit {{ background: {rgba(LED, .13)}; border-color: {rgba(LED, .42)}; }}
button.row-item.lit label {{ color: {TEXT}; }}
button.row-item.armed {{ background: {rgba(LED, .15)}; border-color: {rgba(LED, .55)};
                        box-shadow: inset {px(2, scale)}px 0 0 {LED}; }}
button.row-item.armed label {{ color: {LED_SOFT}; font-weight: 700; }}
.cal-grid button {{ background: transparent; border: 1px solid transparent; border-radius: {px(max(0, RADIUS_ITEM - 3), scale)}px;
                    padding: 0; min-height: {px(30, scale)}px; min-width: 0; box-shadow: none; }}
.cal-grid button:hover {{ background: {RAISED_HOVER}; border-color: {BORDER}; }}
.cal-grid button.ghost {{ background: transparent; color: {DIM}; }}
.cal-grid button.ghost:hover {{ background: {RAISED_HOVER}; }}
.cal-grid button.lit {{ background: {rgba(LED, .16)}; border-color: {rgba(LED, .55)};
                        box-shadow: inset {px(2, scale)}px 0 0 {LED}; }}
.cal-grid button label {{ font-family: {FONT_DOT}; font-size: {px(14, scale)}px; font-weight: {DISPLAY_WEIGHT}; }}
.cal-grid button.ghost label {{ color: {DIM}; }}
.cal-grid button.lit label {{ color: {dot_ink(LED_SOFT)}; }}
label {{ color: {TEXT}; font-family: {FONT_UI}; font-size: {px(13, scale)}px; }}
label.warn {{ color: {WARN}; }}
button.swatch {{ padding: 0; background: transparent; border: 0; }}
button.swatch:hover {{ background: {TEXT}; }}
{buttons_css(scale)}
{controls_css(scale)}
tooltip {{ background: {SURFACE}; border: {px(BUTTON_BORDER, scale)}px solid {BORDER}; border-radius: {px(RADIUS_ITEM, scale)}px; }}
tooltip label {{ font-family: {FONT_UI}; font-size: {px(10, scale)}px; color: {TEXT}; }}
"""


# Load the bundled fonts as soon as this module is imported by a UI process.
load_fonts()
_shadows()
