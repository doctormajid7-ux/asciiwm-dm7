"""Design system for the AWM v2 terminal shell.

One drawing style: JetBrains Mono everywhere, 2 px frames, 1 px rules, 4 px floating
islands and a flat dark-terminal depth. The seven themes in themes.json only change the
palette and accents; old styles, motifs and custom fonts are ignored at runtime.
"""
import ctypes as ct
import os
import re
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
MOTIF = ''
MOTIF_ICON_PACK = ''
MOTIF_TITLE_BAR = ''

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
_SERIF = "'Liberation Serif','DejaVu Serif',Georgia,serif"
_DOTO = "'Doto','Geist',sans-serif"

# One complete set of drawing tokens per style family. See docs/THEMES.md.
STYLES = {
    'dotmatrix': {
        'font_display': _DOTO, 'font_ui': _UI, 'font_mono': _MONO, 'font_brand': _DOTO,
        'display_weight': 900, 'title_weight': 900, 'brand_weight': 900,
        'radius_panel': 22, 'radius_card': 20, 'radius_item': 12, 'radius_field': 12,
        'radius_pill': 99, 'radius_island': 18, 'radius_slider': 9, 'radius_switch': 12,
        'card_border': 1, 'island_border': 1, 'button_border': 1,
        'shadow_card': '0 14px 36px rgba(0,0,0,.38)',
        'shadow_panel': '0 18px 44px rgba(0,0,0,.48)',
        'shadow_island': '0 5px 16px rgba(0,0,0,.34)',
        'glow': True, 'icon_style': 'dot', 'icon_stroke': 1.0, 'scanline': False, 'dotted_text': True,
    },
    'paper': {
        'font_display': _SERIF, 'font_ui': _UI, 'font_mono': _MONO, 'font_brand': _UI,
        'display_weight': 700, 'title_weight': 700, 'brand_weight': 800,
        'radius_panel': 6, 'radius_card': 4, 'radius_item': 3, 'radius_field': 3,
        'radius_pill': 4, 'radius_island': 4, 'radius_slider': 1, 'radius_switch': 4,
        'card_border': 1, 'island_border': 1, 'button_border': 1,
        'shadow_card': '0 2px 10px rgba(0,0,0,.12)',
        'shadow_panel': '0 4px 18px rgba(0,0,0,.14)',
        'shadow_island': 'none',
        'glow': False, 'icon_style': 'line', 'icon_stroke': 1.0, 'scanline': False, 'dotted_text': False,
    },
    'slate': {
        'font_display': _UI, 'font_ui': _UI, 'font_mono': _MONO, 'font_brand': _UI,
        'display_weight': 700, 'title_weight': 700, 'brand_weight': 800,
        'radius_panel': 12, 'radius_card': 8, 'radius_item': 6, 'radius_field': 6,
        'radius_pill': 99, 'radius_island': 8, 'radius_slider': 5, 'radius_switch': 10,
        'card_border': 1, 'island_border': 1, 'button_border': 1,
        'shadow_card': '0 8px 24px rgba(0,0,0,.16)',
        'shadow_panel': '0 10px 28px rgba(0,0,0,.20)',
        'shadow_island': '0 3px 10px rgba(0,0,0,.14)',
        'glow': False, 'icon_style': 'line', 'icon_stroke': 1.0, 'scanline': False, 'dotted_text': False,
    },
    'phosphor': {
        'font_display': _MONO, 'font_ui': _MONO, 'font_mono': _MONO, 'font_brand': _MONO,
        'display_weight': 700, 'title_weight': 700, 'brand_weight': 700,
        'radius_panel': 2, 'radius_card': 2, 'radius_item': 2, 'radius_field': 2,
        'radius_pill': 2, 'radius_island': 4, 'radius_slider': 0, 'radius_switch': 0,
        'card_border': 1, 'island_border': 1, 'button_border': 1,
        'shadow_card': '0 14px 36px rgba(0,0,0,.6)', 'shadow_panel': '0 14px 36px rgba(0,0,0,.6)',
        'shadow_island': '0 14px 36px rgba(0,0,0,.6)',
        'glow': False, 'icon_style': 'line', 'icon_stroke': 1.0, 'scanline': False, 'dotted_text': False,
    },
    'brutal': {
        'font_display': _UI, 'font_ui': _UI, 'font_mono': _MONO, 'font_brand': _UI,
        'display_weight': 900, 'title_weight': 900, 'brand_weight': 900,
        'radius_panel': 0, 'radius_card': 0, 'radius_item': 0, 'radius_field': 0,
        'radius_pill': 0, 'radius_island': 0, 'radius_slider': 0, 'radius_switch': 0,
        'card_border': 3, 'island_border': 3, 'button_border': 2,
        'shadow_card': '5px 5px 0 {edge}', 'shadow_panel': '6px 6px 0 {edge}',
        'shadow_island': '3px 3px 0 {edge}',
        'glow': False, 'icon_style': 'line', 'icon_stroke': 1.3, 'scanline': False, 'dotted_text': False,
    },
}
# Optional art-direction tokens layered over a style family. See docs/THEMES_REDESIGN.md.
_FELL = "'IM Fell English','Liberation Serif','DejaVu Serif',Georgia,serif"
_JET = "'JetBrains Mono','DejaVu Sans Mono',monospace"
def _family(name, base=None):
    return f"'{name}',{base or _UI}"


MOTIFS = {
    'caribbean': {
        'icon_pack': 'ink-pirate', 'title_bar': 'caribbean',
        'font_display': "'Pirata One','Liberation Serif','DejaVu Serif',Georgia,serif",
        'font_brand': "'Pirata One','Liberation Serif','DejaVu Serif',Georgia,serif",
        'font_title': _FELL,
    },
    'hud': {'title_bar': 'hud', 'font_display': _family('Orbitron'), 'font_brand': _family('Orbitron'),
            'font_title': _JET, 'font_ui': _JET, 'font_mono': _JET, 'display_weight': 800,
            'title_weight': 600, 'brand_weight': 700, 'ui_weight': 500},
    'neon': {'title_bar': 'neon', 'font_display': _family('Chakra Petch'), 'font_brand': _family('Chakra Petch'),
             'font_title': _family('Chakra Petch'), 'font_ui': _family('Rubik'), 'font_mono': _JET,
             'display_weight': 600, 'title_weight': 600, 'brand_weight': 600, 'ui_weight': 400},
    'print': {'title_bar': 'print', 'font_display': _family('Playfair Display', _SERIF),
              'font_brand': _family('Old Standard TT', _SERIF), 'font_title': _family('Old Standard TT', _SERIF),
              'font_ui': _family('Old Standard TT', _SERIF), 'font_mono': _family('Old Standard TT', _SERIF),
              'display_weight': 700, 'title_weight': 700, 'brand_weight': 700, 'ui_weight': 400},
    'deco': {'title_bar': 'deco', 'font_display': _family('Poiret One'), 'font_brand': _family('Josefin Sans'),
             'font_title': _family('Josefin Sans'), 'font_ui': _family('Josefin Sans'),
             'font_mono': _family('Josefin Sans'), 'display_weight': 400, 'title_weight': 600,
             'brand_weight': 600, 'ui_weight': 600},
    'observatory': {'title_bar': 'observatory', 'font_display': _family('IM FELL English SC', _FELL),
                    'font_brand': _family('IM FELL English SC', _FELL), 'font_title': _family('IM FELL English SC', _FELL),
                    'font_ui': _family('EB Garamond', _SERIF), 'font_mono': _family('EB Garamond', _SERIF),
                    'display_weight': 400, 'title_weight': 400, 'brand_weight': 400, 'ui_weight': 400},
    'cathedral': {'title_bar': 'cusp', 'font_display': _family('UnifrakturMaguntia', _SERIF),
                  'font_brand': _family('Grenze Gotisch', _SERIF), 'font_title': _family('Grenze Gotisch', _SERIF),
                  'font_ui': _family('Alegreya', _SERIF), 'font_mono': _family('Alegreya', _SERIF),
                  'display_weight': 400, 'title_weight': 500, 'brand_weight': 500, 'ui_weight': 400},
    'abyss': {'title_bar': 'lume', 'font_display': _family('Michroma'), 'font_brand': _family('B612'),
              'font_title': _family('B612'), 'font_ui': _family('B612'), 'font_mono': _family('B612'),
              'display_weight': 400, 'title_weight': 700, 'brand_weight': 700, 'ui_weight': 400},
    'wasteland': {'title_bar': 'plate', 'font_display': _family('Stardos Stencil'),
                  'font_brand': _family('Big Shoulders Stencil'), 'font_title': _family('Big Shoulders Stencil'),
                  'font_ui': _family('Barlow Semi Condensed'), 'font_mono': _family('Barlow Semi Condensed'),
                  'display_weight': 700, 'title_weight': 700, 'brand_weight': 700, 'ui_weight': 500},
    'wabi-sabi': {'title_bar': 'pebble', 'font_display': _family('Noto Serif CJK JP', _SERIF),
                  'font_brand': _family('Noto Serif CJK JP', _SERIF), 'font_title': _family('Noto Serif CJK JP', _SERIF),
                  'font_ui': _family('Noto Serif CJK JP', _SERIF), 'font_mono': _family('Noto Serif CJK JP', _SERIF),
                  'display_weight': 400, 'title_weight': 400, 'brand_weight': 400, 'ui_weight': 400},
    'devaloka': {'title_bar': 'zari', 'font_display': _family('Eczar', _SERIF), 'font_brand': _family('Eczar', _SERIF),
                 'font_title': _family('Eczar', _SERIF), 'font_ui': _family('Tiro Devanagari Sanskrit', _SERIF),
                 'font_mono': _family('Tiro Devanagari Sanskrit', _SERIF), 'display_weight': 600,
                 'title_weight': 600, 'brand_weight': 600, 'ui_weight': 400},
    'siege': {'title_bar': 'crenel', 'font_display': _family('Germania One', _SERIF), 'font_brand': _family('Germania One', _SERIF),
              'font_title': _family('Germania One', _SERIF), 'font_ui': _family('Texturina', _SERIF),
              'font_mono': _family('Texturina', _SERIF), 'display_weight': 400, 'title_weight': 400,
              'brand_weight': 400, 'ui_weight': 400},
    'sekiro': {'title_bar': 'posture', 'font_display': _family('Zen Old Mincho', _SERIF),
               'font_brand': _family('Zen Old Mincho', _SERIF), 'font_title': _family('Zen Old Mincho', _SERIF),
               'font_ui': _family('Spectral', _SERIF), 'font_mono': _family('Spectral', _SERIF),
               'display_weight': 700, 'title_weight': 700, 'brand_weight': 700, 'ui_weight': 400},
    'grimoire': {'title_bar': 'thorn', 'font_display': _family('Metamorphous', _SERIF),
                 'font_brand': _family('Metamorphous', _SERIF), 'font_title': _family('Metamorphous', _SERIF),
                 'font_ui': _family('Spectral', _SERIF), 'font_mono': _family('Spectral', _SERIF),
                 'display_weight': 400, 'title_weight': 400, 'brand_weight': 400, 'ui_weight': 400},
    'still': {'title_bar': 'soft', 'font_display': _family('Adwaita Sans'), 'font_brand': _family('Adwaita Sans'),
              'font_title': _family('Adwaita Sans'), 'font_ui': _family('Adwaita Sans'),
              'font_mono': _family('Adwaita Sans'), 'display_weight': 300, 'title_weight': 300,
              'brand_weight': 400, 'ui_weight': 300},
    'astral': {'title_bar': 'pill', 'font_display': _family('Adwaita Sans'), 'font_brand': _family('Adwaita Sans'),
               'font_title': _family('Adwaita Sans'), 'font_ui': _family('Adwaita Sans'),
               'font_mono': _JET, 'display_weight': 400, 'title_weight': 500, 'brand_weight': 500, 'ui_weight': 500},
    'cave-abode': {'title_bar': 'seal', 'font_display': _family('Noto Serif', _SERIF),
                   'font_brand': _family('Noto Serif', _SERIF), 'font_title': _family('Noto Serif', _SERIF),
                   'font_ui': _family('Noto Serif', _SERIF), 'font_mono': _family('Noto Serif', _SERIF),
                   'display_weight': 400, 'title_weight': 500, 'brand_weight': 500, 'ui_weight': 400},
    'caelestia': {'title_bar': 'pill', 'font_display': _family('Google Sans Flex'),
                  'font_brand': _family('Google Sans Flex'), 'font_title': _family('Google Sans Flex'),
                  'font_ui': _family('Google Sans Flex'), 'font_mono': _JET,
                  'display_weight': 500, 'title_weight': 600, 'brand_weight': 600, 'ui_weight': 500},
}
STYLE = 'phosphor'
_STYLE_SPEC = STYLES['phosphor']
_MOTIF_SPEC = {}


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
    """A dot-matrix text colour at the brightness chosen in Settings; plain in other styles."""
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


_FONT_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$')


def _font_stack(name, fallback):
    """One named family in front of the family fallback chain."""
    if not isinstance(name, str):
        return fallback
    clean = name.strip()
    return f"'{clean}',{fallback}" if _FONT_NAME.fullmatch(clean) else fallback


def apply_style(style='phosphor', motif='', fonts=None):
    """AWM v2 has one terminal drawing style; old styles, motifs and fonts are ignored."""
    global STYLE, _STYLE_SPEC, _MOTIF_SPEC, MOTIF, MOTIF_ICON_PACK, MOTIF_TITLE_BAR
    global FONT_DOT, FONT_UI, FONT_MONO, FONT_BRAND, FONT_TITLE
    global DISPLAY_WEIGHT, TITLE_WEIGHT, BRAND_WEIGHT, UI_WEIGHT
    global RADIUS_PANEL, RADIUS_CARD, RADIUS_ITEM, RADIUS_FIELD, RADIUS_PILL
    global RADIUS_ISLAND, RADIUS_SLIDER, RADIUS_SWITCH
    global CARD_BORDER, ISLAND_BORDER, BUTTON_BORDER
    global GLOW, ICON_STYLE, ICON_STROKE, DOTTED_TEXT
    STYLE = 'phosphor'
    s = _STYLE_SPEC = STYLES[STYLE]
    _MOTIF_SPEC = {}
    MOTIF = MOTIF_ICON_PACK = MOTIF_TITLE_BAR = ''
    FONT_DOT = FONT_UI = FONT_MONO = FONT_BRAND = FONT_TITLE = s['font_display']
    DISPLAY_WEIGHT, TITLE_WEIGHT, BRAND_WEIGHT, UI_WEIGHT = (
        s['display_weight'], s['title_weight'], s['brand_weight'], 500)
    RADIUS_PANEL, RADIUS_CARD, RADIUS_ITEM, RADIUS_FIELD = (
        s['radius_panel'], s['radius_card'], s['radius_item'], s['radius_field'])
    RADIUS_PILL, RADIUS_ISLAND, RADIUS_SLIDER, RADIUS_SWITCH = (
        s['radius_pill'], s['radius_island'], s['radius_slider'], s['radius_switch'])
    CARD_BORDER, ISLAND_BORDER, BUTTON_BORDER = s['card_border'], s['island_border'], s['button_border']
    GLOW, ICON_STYLE, ICON_STROKE, DOTTED_TEXT = s['glow'], s['icon_style'], s['icon_stroke'], s['dotted_text']
    _shadows()


def _shadows():
    """Shadows and scanlines: the only tokens that depend on the live palette."""
    global SHADOW_CARD, SHADOW_PANEL, SHADOW_ISLAND, SCANLINE
    s = _STYLE_SPEC
    edge = rgba(BORDER, .9)
    SHADOW_CARD = s['shadow_card'].replace('{edge}', edge)
    SHADOW_PANEL = s['shadow_panel'].replace('{edge}', edge)
    SHADOW_ISLAND = s['shadow_island'].replace('{edge}', edge)
    if _luma(SURFACE) > .5:
        SHADOW_CARD = SHADOW_PANEL = SHADOW_ISLAND = '0 10px 28px rgba(24,26,28,.16)'
    if s['scanline']:
        strength = '.16' if _luma(SURFACE) < .5 else '.05'
        SCANLINE = ('background-image: repeating-linear-gradient(to bottom, '
                    f'rgba(0,0,0,{strength}) 0px, rgba(0,0,0,{strength}) 1px, transparent 1px, transparent 3px); ')
    else:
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
    """Add every bundled font (Doto, Geist, motif faces) to this process via fontconfig."""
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


def theme_asset_dirs():
    """Bundled motif asset folders (glyph packs), repo checkout first, then installed root."""
    here = Path(__file__).resolve().parent
    seen = []
    for folder in (here.parent.parent / 'assets' / 'themes', here.parent / 'assets' / 'themes'):
        if folder not in seen:
            seen.append(folder)
    return seen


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


def _motif_look():
    """CSS values for one named shell motif, derived from the live palette."""
    base = {
        'island_bg': SURFACE, 'island_img': 'none', 'island_bw': ISLAND_BORDER,
        'island_border': BORDER, 'island_radius': RADIUS_ISLAND,
        'island_shadow': SHADOW_ISLAND, 'bar_sp': '.2px',
        'focus_bg': rgba(LED, .18), 'focus_border': rgba(LED, .65),
        'focus_shadow': f'inset 0 0 0 1px {rgba(LED, .45)}', 'clock': dot_ink(LED),
        'menu_bg': SURFACE_2,
        'card_bg': SURFACE, 'card_img': 'none', 'card_bw': CARD_BORDER,
        'card_border': BORDER, 'card_radius': RADIUS_CARD, 'card_shadow': SHADOW_CARD,
        'title': dot_ink(TEXT), 'title_font': FONT_TITLE, 'title_sp': '.2px', 'title_weight': TITLE_WEIGHT,
        'brand': dot_ink(LED), 'brand_font': FONT_BRAND, 'brand_sp': f'{px(1.5)}px', 'brand_weight': BRAND_WEIGHT,
        'body': dot_ink(TEXT), 'small': MUTED, 'close_hover': _mix(SURFACE, LED, .35), 'close_ink': ink_on(LED),
        'ui_font': FONT_UI, 'mono_font': FONT_MONO, 'display_font': FONT_DOT, 'ui_weight': UI_WEIGHT,
        'display_weight': DISPLAY_WEIGHT,
        'bar_extra': '', 'card_extra': '',
    }
    spec = {}
    if MOTIF == 'hud':
        grid = 'repeating-linear-gradient(0deg, rgba(44,232,255,.045) 0px, rgba(44,232,255,.045) 1px, transparent 1px, transparent 8px), repeating-linear-gradient(90deg, rgba(44,232,255,.045) 0px, rgba(44,232,255,.045) 1px, transparent 1px, transparent 8px)'
        spec = dict(
            island_bg='#0e1721', island_img=f'{grid}, linear-gradient(180deg, #15212d 0%, #0c131b 100%)',
            island_bw=1, island_border=rgba('#2ce8ff', .55), island_radius=0,
            island_shadow=f'inset 0 2px 0 {rgba("#ffb000", .85)}, inset 0 -2px 0 {rgba("#2ce8ff", .35)}, 0 4px 12px rgba(0,0,0,.45)',
            bar_sp='1.1px', focus_bg=rgba('#ffb000', .24), focus_border='#ffb000',
            focus_shadow=f'inset 0 0 0 1px {rgba("#ffb000", .85)}, 0 0 10px {rgba("#ffb000", .18)}',
            clock='#ffb000', menu_bg='#0e1721',
            card_bg='#0e1721', card_img=f'{grid}, linear-gradient(135deg, #13202d 0%, #0b1219 100%)',
            card_bw=1, card_border=rgba('#ffb000', .55), card_radius=1,
            card_shadow=f'inset 0 2px 0 {rgba("#ffb000", .75)}, inset 0 -1px 0 {rgba("#2ce8ff", .35)}, 0 10px 26px rgba(0,0,0,.5)',
            title='#ffd27a', title_sp='1.2px', brand='#ffb000', brand_sp='2px',
            body='#f2f7fb', small='#9db0c0',
            bar_extra='.island .clock { letter-spacing: 1.5px; } .island .clock-date { color: #2ce8ff; } '
                      '.dock-menu { background-image: linear-gradient(180deg, #15212d 0%, #0c131b 100%); }',
            card_extra='.card .title { border-bottom: 1px solid rgba(44,232,255,.35); padding-bottom: 2px; }',
        )
    elif MOTIF == 'neon':
        spec = dict(
            island_bg='#0b0714',
            island_img='repeating-linear-gradient(0deg, rgba(34,230,255,.055) 0px, rgba(34,230,255,.055) 1px, transparent 1px, transparent 3px), linear-gradient(135deg, #1b0f31 0%, #0a0612 60%, #160b27 100%)',
            island_bw=1, island_border='#ff2fb3', island_radius=0,
            island_shadow=f'inset 0 0 0 1px {rgba("#22e6ff", .5)}, inset 0 0 14px {rgba("#ff2fb3", .22)}, 0 0 14px {rgba("#ff2fb3", .28)}',
            bar_sp='1px', focus_bg='linear-gradient(90deg, rgba(255,47,179,.28), rgba(34,230,255,.20))',
            focus_border='#22e6ff', focus_shadow=f'inset 0 0 12px {rgba("#ff2fb3", .4)}, 0 0 10px {rgba("#22e6ff", .25)}',
            clock='#22e6ff', menu_bg='#120a1f',
            card_bg='#120a1f',
            card_img='repeating-linear-gradient(0deg, rgba(34,230,255,.05) 0px, rgba(34,230,255,.05) 1px, transparent 1px, transparent 3px), linear-gradient(160deg, #1b0f31 0%, #0b0714 100%)',
            card_border='#ff2fb3', card_radius=0,
            card_shadow=f'inset 0 0 0 1px {rgba("#22e6ff", .35)}, 0 0 22px {rgba("#ff2fb3", .28)}',
            title='#22e6ff', title_sp='1.4px', brand='#ff6fd0', brand_sp='2px',
            body='#f6e9ff', small='#a996c2',
            bar_extra='.island { border-bottom-color: #22e6ff; } .island .clock-date { color: #ff7bd5; } '
                      '.dock-menu { box-shadow: inset 0 0 0 1px rgba(34,230,255,.35), 0 0 18px rgba(255,47,179,.25); }',
            card_extra='.card .title { border-bottom: 1px solid rgba(34,230,255,.55); padding-bottom: 2px; }',
        )
    elif MOTIF == 'print':
        spec = dict(
            island_bg='#ece6d6', island_bw=1, island_border='#17140f', island_radius=0,
            island_shadow='inset 0 2px 0 #17140f, inset 0 -2px 0 #b3261e, 4px 4px 0 rgba(23,20,15,.28)',
            bar_sp='.6px', focus_bg=rgba('#b3261e', .16), focus_border='#b3261e',
            focus_shadow='inset 0 -2px 0 #b3261e', clock='#17140f', menu_bg='#f7f3e8',
            card_bg='#f1ecdd',
            card_img='repeating-linear-gradient(0deg, rgba(23,20,15,.035) 0px, rgba(23,20,15,.035) 1px, transparent 1px, transparent 4px), linear-gradient(180deg, #f5f0e3 0%, #ebe4d2 100%)',
            card_border='#17140f', card_radius=0, card_shadow='6px 6px 0 rgba(23,20,15,.85)',
            title='#17140f', title_sp='.5px', brand='#b3261e', brand_sp='1.8px',
            body='#17140f', small='#5a5346', close_hover='#b3261e', close_ink='#f7f3e8',
            bar_extra='.island { border-top-width: 3px; border-bottom-width: 2px; } '
                      '.island .clock-date { color: #5a5346; }',
            card_extra='.card .title { border-top: 1px solid #17140f; border-bottom: 2px solid #17140f; padding: 2px 0; letter-spacing: .8px; }',
        )
    elif MOTIF == 'deco':
        spec = dict(
            island_bg='#0b0b0e', island_img='linear-gradient(180deg, #16161c 0%, #0c0c10 100%)',
            island_border='#c9a227', island_radius=0,
            island_shadow=f'inset 0 0 0 1px #4a3f24, inset 0 0 0 3px #0b0b0e, inset 0 0 0 4px {rgba("#e8c65a", .4)}, inset 0 3px 0 {rgba("#e8c65a", .7)}, inset 0 -3px 0 {rgba("#e8c65a", .7)}, 0 4px 12px rgba(0,0,0,.45)',
            bar_sp='1.8px', focus_bg=rgba('#c9a227', .22), focus_border='#e8c65a',
            focus_shadow='inset 0 0 0 1px #e8c65a', clock='#e8c65a', menu_bg='#101014',
            card_bg='#101014', card_img='linear-gradient(180deg, #17171d 0%, #0b0b0f 100%)',
            card_border='#c9a227', card_radius=0,
            card_shadow=f'inset 0 0 0 1px #4a3f24, inset 0 0 0 3px #101014, inset 0 0 0 4px {rgba("#e8c65a", .4)}, 0 14px 34px rgba(0,0,0,.55)',
            title='#e8c65a', title_sp='2.2px', brand='#c9a227', brand_sp='3px',
            body='#f5e9c8', small='#b3a583',
            bar_extra='.island .clock { letter-spacing: 2px; } .island .word { letter-spacing: 2px; }',
            card_extra='.card .title { border-top: 1px solid #c9a227; border-bottom: 1px solid #4a3f24; padding: 3px 0; }',
        )
    elif MOTIF == 'observatory':
        spec = dict(
            island_bg='#0c1320', island_img='linear-gradient(180deg, #172235 0%, #0c1320 100%)',
            island_border='#b98a3e', island_radius=2,
            island_shadow=f'inset 0 0 0 1px {rgba("#d8ab5c", .25)}, inset 0 -3px 0 #b98a3e, inset 0 2px 0 {rgba("#d8ab5c", .55)}, 0 4px 14px rgba(0,0,0,.45)',
            bar_sp='.6px', focus_bg=rgba('#b98a3e', .22), focus_border='#d8ab5c',
            focus_shadow='inset 0 -2px 0 #d8ab5c', clock='#f0dfb8', menu_bg='#111b2c',
            card_bg='#111b2c', card_img='linear-gradient(180deg, #16243a 0%, #0d1524 100%)',
            card_border='#b98a3e', card_radius=4,
            card_shadow='inset 0 2px 0 #b98a3e, inset 0 -1px 0 #d8ab5c, 0 12px 30px rgba(0,0,0,.5)',
            title='#f0dfb8', title_sp='.8px', brand='#d8ab5c', brand_sp='2px',
            body='#e9eef7', small='#9eabc2',
            bar_extra='.island .clock-date { color: #b98a3e; } .island .word { letter-spacing: 1px; }',
            card_extra='.card .title { border-bottom: 1px solid rgba(185,138,62,.6); padding-bottom: 3px; } '
                       '.card .brand { border-top: 1px solid rgba(216,171,92,.35); padding-top: 1px; }',
        )
    elif MOTIF == 'cathedral':
        spec = dict(
            island_bg='#0d0a12', island_img='linear-gradient(135deg, #1d1630 0%, #140f1f 45%, #0d0a12 100%)',
            island_border='#b0304a', island_radius='12 5 12 5',
            island_shadow=f'inset 0 0 0 1px {rgba("#4b7bd6", .6)}, 0 4px 14px rgba(0,0,0,.45)',
            bar_sp='.5px', focus_bg=rgba('#b0304a', .26), focus_border='#d14a63',
            focus_shadow=f'inset 0 0 0 1px {rgba("#4b7bd6", .75)}', clock='#e2b04a', menu_bg='#130e1b',
            card_bg='#130e1b', card_img='linear-gradient(135deg, #1e1630 0%, #140f1f 45%, #0e0a14 100%)',
            card_border='#b0304a', card_radius='14 5 14 5',
            card_shadow=f'inset 0 0 0 1px {rgba("#4b7bd6", .45)}, 0 14px 34px rgba(0,0,0,.55)',
            title='#f0d9c8', title_sp='.8px', brand='#d14a63', brand_sp='1.8px',
            body='#f2e9e0', small='#b0a3b8',
            bar_extra='.island .clock-date { color: #d14a63; } .island .word { letter-spacing: 1px; }',
            card_extra='.card .title { border-bottom: 1px solid rgba(75,123,214,.55); padding-bottom: 3px; }',
        )
    elif MOTIF == 'abyss':
        spec = dict(
            island_bg='#061418', island_img='linear-gradient(180deg, #0e2429 0%, #061418 100%)',
            island_border=rgba('#86e0d1', .55), island_radius=12,
            island_shadow=f'inset 0 1px 0 {rgba("#86e0d1", .35)}, inset 0 -3px 0 {rgba("#45c8e0", .8)}, 0 0 18px {rgba("#86e0d1", .22)}',
            bar_sp='.8px', focus_bg=rgba('#86e0d1', .22), focus_border='#86e0d1',
            focus_shadow=f'inset 0 -3px 0 #86e0d1, 0 0 12px {rgba("#45c8e0", .3)}', clock='#b8f4ee', menu_bg='#0e2429',
            card_bg='#0a1c21', card_img='linear-gradient(180deg, #0f2a30 0%, #061418 100%)',
            card_border=rgba('#86e0d1', .45), card_radius=12,
            card_shadow=f'inset 0 -3px 0 {rgba("#45c8e0", .7)}, 0 0 22px {rgba("#86e0d1", .16)}, 0 12px 30px rgba(0,0,0,.5)',
            title='#c8fff8', title_sp='1px', brand='#86e0d1', brand_sp='2px',
            body='#e6f7f5', small='#8fb3b3',
            bar_extra='.island .clock-date { color: #45c8e0; } .island .word { letter-spacing: 1.2px; }',
            card_extra='.card .title { border-bottom: 2px solid rgba(69,200,224,.7); padding-bottom: 3px; }',
        )
    elif MOTIF == 'wasteland':
        spec = dict(
            island_bg='#1a160f', island_img='linear-gradient(180deg, #241d13 0%, #14110c 100%)',
            island_bw=2, island_border='#b5532a', island_radius=1,
            island_shadow='inset 0 0 0 1px rgba(255,176,0,.35), inset 0 -3px 0 #ffb000, 3px 3px 0 rgba(0,0,0,.55)',
            bar_sp='1.1px', focus_bg=rgba('#ffb000', .22), focus_border='#ffb000',
            focus_shadow='inset 0 -3px 0 #ffb000, inset 0 0 0 1px rgba(181,83,42,.8)', clock='#ffb000', menu_bg='#1a160f',
            card_bg='#1a160f',
            card_img='repeating-linear-gradient(135deg, #1a160f 0px, #1a160f 6px, #221c13 6px, #221c13 12px)',
            card_bw=2, card_border='#b5532a', card_radius=0, card_shadow='4px 4px 0 #000',
            title='#ffb000', title_sp='1.5px', brand='#ffb000', brand_sp='2px',
            body='#f5ecd8', small='#b9aa8c',
            bar_extra='.island .clock-date { color: #b5532a; } .island .word { letter-spacing: 1.5px; }',
            card_extra='.card .title { border-top: 2px solid #b5532a; border-bottom: 2px solid #ffb000; padding: 3px 0; }',
        )
    elif MOTIF == 'wabi-sabi':
        spec = dict(
            island_bg='#f2ede2', island_img='linear-gradient(180deg, #f7f3ea 0%, #ebe4d6 100%)',
            island_border='#c9bca6', island_radius='12 5 14 7',
            island_shadow='0 2px 8px rgba(80,60,40,.14)',
            bar_sp='.5px', focus_bg=rgba('#8a6f4d', .16), focus_border='#b08a4e',
            focus_shadow='inset 0 -2px 0 #c99a3e', clock='#4a3d2c', menu_bg='#f6f1e7',
            card_bg='#f6f1e7', card_img='linear-gradient(180deg, #f8f4ec 0%, #efe8da 100%)',
            card_border='#d6c9b3', card_radius='12 5 14 7',
            card_shadow='0 3px 12px rgba(80,60,40,.16)',
            title='#2e261c', title_sp='.5px', brand='#8a6f4d', brand_sp='1.8px',
            body='#2e261c', small='#6b6050', close_hover='#8a6f4d', close_ink='#f8f4ec',
            bar_extra='.island .clock-date { color: #8a6f4d; }',
            card_extra='.card .title { border-bottom: 1px solid #c99a3e; padding-bottom: 2px; }',
        )
    elif MOTIF == 'devaloka':
        spec = dict(
            island_bg='#20100d', island_img='linear-gradient(180deg, #2a1511 0%, #170b0a 100%)',
            island_border='#f2a33a', island_radius=6,
            island_shadow='inset 0 0 0 1px #55302a, inset 0 0 0 2px rgba(242,163,58,.25), inset 0 -3px 0 #b63a2e, inset 0 3px 0 #f2a33a, 0 4px 12px rgba(0,0,0,.45)',
            bar_sp='.6px', focus_bg=rgba('#f2a33a', .22), focus_border='#ffbf66',
            focus_shadow='inset 0 -2px 0 #ffbf66', clock='#f6b95c', menu_bg='#20100d',
            card_bg='#20100d', card_img='linear-gradient(180deg, #2a1511 0%, #180c0a 100%)',
            card_border='#f2a33a', card_radius=6,
            card_shadow='inset 0 3px 0 #f2a33a, inset 0 -3px 0 #b63a2e, 0 12px 30px rgba(0,0,0,.5)',
            title='#fbe0b4', title_sp='.7px', brand='#f2a33a', brand_sp='2px',
            body='#fbead2', small='#c9a98e',
            bar_extra='.island .clock-date { color: #b63a2e; } .island .word { letter-spacing: 1px; }',
            card_extra='.card .title { padding-top: 4px; padding-bottom: 4px; border-bottom: 1px solid #b63a2e; }',
        )
    elif MOTIF == 'siege':
        spec = dict(
            island_bg='#17171a', island_img='linear-gradient(180deg, #232329 0%, #131316 100%)',
            island_bw=2, island_border='#6b6b75', island_radius=0,
            island_shadow='inset 0 3px 0 #a9a38f, inset 0 -3px 0 #d0363f, 3px 3px 0 rgba(0,0,0,.5)',
            bar_sp='.6px', focus_bg=rgba('#d0363f', .22), focus_border='#d0363f',
            focus_shadow='inset 0 -3px 0 #d0363f', clock='#e8ddd0', menu_bg='#17171a',
            card_bg='#17171a', card_img='linear-gradient(180deg, #202026 0%, #121215 100%)',
            card_bw=2, card_border='#6b6b75', card_radius=0, card_shadow='4px 4px 0 #000',
            title='#f2eadf', title_sp='1px', brand='#d0363f', brand_sp='2px',
            body='#f2eadf', small='#b0aaa0',
            bar_extra='.island .clock-date { color: #a9a38f; } .island .word { letter-spacing: 1px; }',
            card_extra='.card .title { border-top: 2px solid #a9a38f; border-bottom: 2px solid #d0363f; padding: 3px 0; }',
        )
    elif MOTIF == 'sekiro':
        spec = dict(
            island_bg='#15120e', island_img='linear-gradient(180deg, #1d1814 0%, #0e0c0a 100%)',
            island_border='#e0463a', island_radius=0,
            island_shadow='inset 0 -3px 0 #e0463a, inset 0 2px 0 #d8b071, 0 4px 12px rgba(0,0,0,.45)',
            bar_sp='.6px', focus_bg=rgba('#e0463a', .22), focus_border='#e0463a',
            focus_shadow='inset 0 -2px 0 #e0463a, inset 0 2px 0 #d8b071', clock='#e8a23a', menu_bg='#15120e',
            card_bg='#15120e', card_img='linear-gradient(180deg, #1c1712 0%, #100d0a 100%)',
            card_border='#e0463a', card_radius=0,
            card_shadow='inset 0 -2px 0 rgba(224,70,58,.6), inset 0 2px 0 rgba(216,176,113,.5), 0 12px 28px rgba(0,0,0,.5)',
            title='#f0e8dc', title_sp='.8px', brand='#e0463a', brand_sp='2px',
            body='#f0e8dc', small='#b3a696',
            bar_extra='.island .clock-date { color: #d8b071; } .island .word { letter-spacing: 1px; }',
            card_extra='.card .title { border-bottom: 2px solid rgba(224,70,58,.7); padding-bottom: 3px; }',
        )
    elif MOTIF == 'grimoire':
        spec = dict(
            island_bg='#11140d', island_img='repeating-linear-gradient(135deg, rgba(143,209,79,.045) 0px, rgba(143,209,79,.045) 1px, transparent 1px, transparent 7px), linear-gradient(180deg, #171a12 0%, #0b0d09 100%)',
            island_border='#8fd14f', island_radius=2,
            island_shadow='inset 0 0 10px rgba(143,209,79,.16), inset 0 2px 0 #c9b27a, 0 4px 12px rgba(0,0,0,.45)',
            bar_sp='.5px', focus_bg=rgba('#8fd14f', .2), focus_border='#b6e878',
            focus_shadow='inset 0 0 12px rgba(143,209,79,.35)', clock='#b6e878', menu_bg='#11140d',
            card_bg='#11140d', card_img='repeating-linear-gradient(135deg, rgba(143,209,79,.04) 0px, rgba(143,209,79,.04) 1px, transparent 1px, transparent 7px), linear-gradient(180deg, #161a11 0%, #0c0e09 100%)',
            card_border='#8fd14f', card_radius=2,
            card_shadow='inset 0 0 0 1px rgba(143,209,79,.2), inset 0 2px 0 #c9b27a, 0 12px 30px rgba(0,0,0,.55)',
            title='#d9f0b8', title_sp='.6px', brand='#8fd14f', brand_sp='2px',
            body='#ece7d6', small='#aba895',
            bar_extra='.island .clock-date { color: #c9b27a; } .island .word { letter-spacing: 1px; }',
            card_extra='.card .title { border-bottom: 1px solid #c9b27a; padding-bottom: 3px; }',
        )
    elif MOTIF == 'still':
        spec = dict(
            island_bg='#16191d', island_border='transparent', island_bw=0, island_radius=14,
            island_shadow='0 2px 10px rgba(0,0,0,.2)', bar_sp='.6px',
            focus_bg=rgba(TEXT, .08), focus_border='transparent', focus_shadow='none',
            clock='#c9ced6', menu_bg='#1c1f24', card_bg='#16191d', card_bw=0,
            card_border='transparent', card_radius=14, card_shadow='0 8px 24px rgba(0,0,0,.26)',
            title='#e8ebef', title_sp='.6px', brand='#9aa0a6', brand_sp='1.8px',
            body='#e8ebef', small='#9aa0a8',
            bar_extra='.island .clock-date { color: #9aa0a6; }',
        )
    elif MOTIF == 'astral':
        spec = dict(
            island_bg='#0f1528', island_img='radial-gradient(circle at 18% 30%, rgba(255,255,255,.32) 1px, transparent 2px), radial-gradient(circle at 72% 68%, rgba(185,204,255,.35) 1px, transparent 2px), linear-gradient(180deg, #151c34 0%, #0a0e1c 100%)',
            island_border=rgba('#7aa2ff', .45), island_radius=99,
            island_shadow=f'inset 0 1px 0 {rgba("#b9ccff", .35)}, 0 0 14px {rgba("#7aa2ff", .22)}',
            bar_sp='.8px', focus_bg=rgba('#7aa2ff', .24), focus_border='#7aa2ff',
            focus_shadow='0 0 12px rgba(122,162,255,.4)', clock='#b9ccff', menu_bg='#0f1528',
            card_bg='#0f1528',
            card_img='radial-gradient(circle at 12% 18%, rgba(255,255,255,.35) 1px, transparent 2px), radial-gradient(circle at 78% 72%, rgba(185,204,255,.3) 1px, transparent 2px), linear-gradient(180deg, #151c34 0%, #0a0e1c 100%)',
            card_border=rgba('#7aa2ff', .4), card_radius=16,
            card_shadow='0 0 22px rgba(122,162,255,.14), 0 12px 30px rgba(0,0,0,.5)',
            title='#dbe6ff', title_sp='.7px', brand='#7aa2ff', brand_sp='2px',
            body='#eaf0ff', small='#9aa6c9',
            bar_extra='.island .clock-date { color: #9aa6c9; }',
        )
    elif MOTIF == 'cave-abode':
        spec = dict(
            island_bg='#f4f2e8', island_img='linear-gradient(180deg, #f8f6ee 0%, #e9e6da 100%)',
            island_border='#3f6b4f', island_radius='4 2 5 2',
            island_shadow='inset 0 2px 0 #8a7a55, 0 2px 8px rgba(30,40,35,.14)',
            bar_sp='.4px', focus_bg=rgba('#3f6b4f', .16), focus_border='#3f6b4f',
            focus_shadow='inset 0 -2px 0 #8a7a55', clock='#2c4a38', menu_bg='#f4f2e8',
            card_bg='#f4f2e8', card_img='linear-gradient(180deg, #f8f6ee 0%, #eceadf 100%)',
            card_border='#3f6b4f', card_radius='4 2 5 2',
            card_shadow='inset 0 2px 0 #8a7a55, 0 3px 12px rgba(30,40,35,.16)',
            title='#232c26', title_sp='.5px', brand='#3f6b4f', brand_sp='1.8px',
            body='#232c26', small='#5f6b62', close_hover='#3f6b4f', close_ink='#f8f6ee',
            bar_extra='.island .clock-date { color: #8a7a55; }',
            card_extra='.card .title { border-bottom: 1px solid #8a7a55; padding-bottom: 2px; }',
        )
    elif MOTIF == 'caelestia':
        light = _luma(SURFACE) > .48
        primary, elev = LED, RAISED
        spec = dict(
            island_bg=elev,
            island_img=f'linear-gradient(180deg, {_mix(elev, TEXT, .04)} 0%, {elev} 100%)',
            island_bw=0, island_border=elev, island_radius=24,
            island_shadow='0 6px 20px rgba(0,0,0,.30)' if not light else '0 4px 16px rgba(90,50,62,.14)',
            bar_sp='.1px',
            focus_bg=rgba(primary, .22 if not light else .18),
            focus_border=elev,
            focus_shadow=f'inset 0 0 0 1px {rgba(primary, .38)}',
            clock=TEXT, menu_bg=elev,
            card_bg=SURFACE_2,
            card_bw=0, card_border=SURFACE_2, card_radius=28,
            card_shadow='0 12px 32px rgba(0,0,0,.34)' if not light else '0 10px 28px rgba(90,50,62,.16)',
            title=TEXT, title_sp='0px', brand=primary, brand_sp='.2px',
            body=TEXT, small=MUTED,
            close_hover=_mix(elev, TEXT, .12), close_ink=TEXT,
            bar_extra=(f'.island button, .island button.tool, .island button.app {{ border-radius: 99px; }} '
                       f'.island button:hover {{ background: {rgba(primary, .10)}; border-color: transparent; }} '
                       f'.island button.lit, .island button.app.focused {{ background: {rgba(primary, .22 if not light else .18)}; '
                       f'border-color: transparent; box-shadow: inset 0 0 0 1px {rgba(primary, .32)}; }} '
                       f'.island.dock-apps button.app {{ border-radius: 99px; border-color: transparent; box-shadow: none; }} '
                       f'.island.dock-apps button.app.focused {{ box-shadow: inset 0 0 0 1px {rgba(primary, .38)}; }} '
                       f'.island .clock {{ color: {TEXT}; }} '
                       f'.island .clock-date {{ color: {MUTED}; }} '
                       f'.island .weather {{ color: {TEXT}; }} '
                       f'.dock-menu {{ border-radius: 20px; border: 0; }}'),
            card_extra=('.card .title { letter-spacing: 0; } '
                        '.card button { border-radius: 99px; border-color: transparent; } '
                        '.card button:hover { border-color: transparent; } '
                        '.card .pill { border-radius: 99px; } '
                        '.card .list-row, .card .row-card { border: 0; }'),
        )
    else:
        return None
    base.update(spec)
    return base


def _radius_css(value, scale=1.0):
    """A radius token (int or 'a b c d' string) as scaled CSS pixels."""
    if isinstance(value, str):
        parts = value.split()
        if len(parts) > 1:
            return ' '.join(f'{px(int(v), scale)}px' for v in parts)
        return f'{px(int(value), scale)}px'
    return f'{px(value, scale)}px'


def motif_bar_css(scale=1.0):
    """Optional bar and dock surface rules layered on top of the family CSS."""
    if MOTIF == 'caribbean':
        tail = '' if SHADOW_ISLAND == 'none' else f', {SHADOW_ISLAND}'
        return f"""
.island {{ background-color: #1f1b16; background-image: linear-gradient(180deg, #2b231a 0%, #1f1b16 55%, #181410 100%);
          border: {px(1, scale)}px solid #8a6f4d;
          box-shadow: inset 0 1px 0 {rgba('#f2c27a', .18)}, inset 0 -1px 0 rgba(0,0,0,.55){tail}; }}
.island button.app.focused, .island button.lit {{ background: {rgba(LED, .20)}; border-color: {rgba(LED, .65)};
          box-shadow: inset 0 0 0 1px {rgba('#9e3b2b', .55)}; }}
.island .clock, .island .clock-date {{ color: #f2c27a; }}
.island button.app .dash {{ border-radius: 1px; }}
.dock-menu {{ background-color: #241f1a; border-color: #8a6f4d; }}
"""
    lk = _motif_look()
    if lk is None:
        return ''
    rad = _radius_css(lk['island_radius'], scale)
    iborder = f'{px(lk["island_bw"], scale)}px solid {lk["island_border"]}' if lk['island_bw'] else '0'
    return f"""
.island {{ background-color: {lk['island_bg']}; background-image: {lk['island_img']};
          border: {iborder}; border-radius: {rad};
          box-shadow: {lk['island_shadow']}; }}
.island label {{ font-family: {lk['ui_font']}; font-weight: {lk['ui_weight']}; letter-spacing: {lk['bar_sp']}; }}
.island .main {{ font-family: {lk['ui_font']}; font-weight: 600; }}
.island .sub, .island .word {{ font-family: {lk['ui_font']}; letter-spacing: {lk['bar_sp']}; }}
.island .word {{ font-family: {lk['brand_font']}; font-weight: {lk['brand_weight']}; }}
.island .clock, .island .clock-date {{ font-family: {lk['display_font']}; font-weight: {lk['display_weight']};
          color: {lk['clock']}; letter-spacing: {lk['bar_sp']}; }}
.island .num, .island .weather, .island .ring-word, .island .ring-pct {{ font-family: {lk['display_font']};
          font-weight: {lk['display_weight']}; }}
.island button.app.focused, .island button.lit {{ background: {lk['focus_bg']}; border-color: {lk['focus_border']};
          box-shadow: {lk['focus_shadow']}; }}
.dock-menu {{ background-color: {lk['menu_bg']}; border-color: {lk['island_border']}; font-family: {lk['ui_font']}; }}
{lk['bar_extra']}
"""


def motif_card_css(scale=1.0):
    """Optional card, sheet and menu rules layered on top of the family CSS."""
    if MOTIF == 'caribbean':
        return f"""
.card {{ background-color: #241f1a; background-image: linear-gradient(180deg, #2b231b 0%, #211a14 100%);
        border-color: #8a6f4d;
        box-shadow: 0 0 0 1px #3a2d20, 0 16px 38px rgba(0,0,0,.55); }}
.card .title {{ color: #f0e4c8; font-family: {FONT_TITLE}; letter-spacing: .3px; }}
.card .brand {{ color: #d99a4e; letter-spacing: 1.8px; }}
.card .body {{ color: #e8d8b4; }}
.card .small, .card .tiny {{ color: #b89a6a; }}
.card .close:hover {{ background: #9e3b2b; color: #f5ead2; }}
"""
    lk = _motif_look()
    if lk is None:
        return ''
    rad = _radius_css(lk['card_radius'], scale)
    cborder = f'{px(lk["card_bw"], scale)}px solid {lk["card_border"]}' if lk['card_bw'] else '0'
    return f"""
.card {{ background-color: {lk['card_bg']}; background-image: {lk['card_img']};
        border: {cborder}; border-radius: {rad};
        box-shadow: {lk['card_shadow']}; }}
.card .title {{ color: {lk['title']}; font-family: {lk['title_font']}; font-weight: {lk['title_weight']};
        letter-spacing: {lk['title_sp']}; }}
.card .brand {{ color: {lk['brand']}; font-family: {lk['brand_font']}; font-weight: {lk['brand_weight']};
        letter-spacing: {lk['brand_sp']}; }}
.card .body {{ color: {lk['body']}; font-family: {lk['ui_font']}; }}
.card .small, .card .tiny {{ color: {lk['small']}; font-family: {lk['ui_font']}; }}
.card .close:hover {{ background: {lk['close_hover']}; color: {lk['close_ink']}; }}
{lk['card_extra']}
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
