"""Design system for the shell: colours, type, shape and motion tokens per style family.

Ferron gives the structure: compact bar islands, panels, rounded cards and dense list
rows. A style family gives the skin: dotmatrix (Doto display numbers, dot/LED icons,
soft glow), paper (matte, serif titles, thin rules), slate (neutral, outline icons),
phosphor (monospace terminal, scanlines) and brutal (thick borders, hard shadows).
The chosen theme in themes.json names its family; apply_palette() loads both its
colours and its family tokens.
"""
import ctypes as ct
import os
import re
from pathlib import Path

# Surfaces
INK = '#070707'
SURFACE = '#0b0b0b'
SURFACE_2 = '#111111'
RAISED = '#1a1a1a'
RAISED_HOVER = '#242424'
RAISED_ACTIVE = '#303030'
FIELD = '#090909'
BORDER = '#2d2d2d'
BORDER_SOFT = '#202020'
BORDER_HOVER = '#454545'

# Text and accents
TEXT = '#f5f4ef'
MUTED = '#a3a29b'
DIM = '#77766f'
LED = '#ff4438'
LED_SOFT = '#ff7064'
LED_DEEP = '#5c1712'
WARN = '#ffb454'
OK = '#7ddcae'

# Type
FONT_UI = "'Geist','Inter','Noto Sans',sans-serif"
FONT_DOT = "'Doto','Geist',sans-serif"
FONT_MONO = "'JetBrains Mono','DejaVu Sans Mono',monospace"
FONT_BRAND = "'Doto','Geist',sans-serif"
FONT_TITLE = "'Doto','Geist',sans-serif"
FONT_ICON = "'Material Symbols Rounded'"
MOTIF = ''
MOTIF_ICON_PACK = ''
MOTIF_TITLE_BAR = ''

# Shape
RADIUS_PANEL = 22
RADIUS_CARD = 20
RADIUS_ITEM = 12
RADIUS_FIELD = 12
RADIUS_PILL = 99
RADIUS_ISLAND = 18
RADIUS_SLIDER = 9
RADIUS_SWITCH = 12
CARD_BORDER = 1
ISLAND_BORDER = 1
BUTTON_BORDER = 1

# Effects
SHADOW_CARD = '0 14px 36px rgba(0,0,0,.38)'
SHADOW_PANEL = '0 18px 44px rgba(0,0,0,.48)'
SHADOW_ISLAND = '0 5px 16px rgba(0,0,0,.34)'
GLOW = True
ICON_STYLE = 'dot'
ICON_STROKE = 1.0
DOTTED_TEXT = True
DISPLAY_WEIGHT = 900
TITLE_WEIGHT = 900
BRAND_WEIGHT = 900
SCANLINE = ''

# Bar
BAR_ISLAND_MIN = 34

_UI = "'Geist','Inter','Noto Sans',sans-serif"
_MONO = "'JetBrains Mono','DejaVu Sans Mono',monospace"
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
        'display_weight': 800, 'title_weight': 800, 'brand_weight': 800,
        'radius_panel': 0, 'radius_card': 0, 'radius_item': 0, 'radius_field': 0,
        'radius_pill': 0, 'radius_island': 0, 'radius_slider': 0, 'radius_switch': 0,
        'card_border': 1, 'island_border': 1, 'button_border': 1,
        'shadow_card': 'none', 'shadow_panel': 'none', 'shadow_island': 'none',
        'glow': True, 'icon_style': 'line', 'icon_stroke': 1.0, 'scanline': True, 'dotted_text': False,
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
MOTIFS = {
    'caribbean': {
        'icon_pack': 'ink-pirate', 'title_bar': 'caribbean',
        'font_display': "'Pirata One','Liberation Serif','DejaVu Serif',Georgia,serif",
        'font_brand': "'Pirata One','Liberation Serif','DejaVu Serif',Georgia,serif",
        'font_title': "'IM Fell English','Liberation Serif','DejaVu Serif',Georgia,serif",
    },
}
STYLE = 'dotmatrix'
_STYLE_SPEC = STYLES['dotmatrix']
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


def apply_style(style='dotmatrix', motif='', fonts=None):
    """Load one style family's drawing tokens, then optional motif and theme fonts."""
    global STYLE, _STYLE_SPEC, _MOTIF_SPEC, MOTIF, MOTIF_ICON_PACK, MOTIF_TITLE_BAR
    global FONT_DOT, FONT_UI, FONT_MONO, FONT_BRAND, FONT_TITLE
    global DISPLAY_WEIGHT, TITLE_WEIGHT, BRAND_WEIGHT
    global RADIUS_PANEL, RADIUS_CARD, RADIUS_ITEM, RADIUS_FIELD, RADIUS_PILL
    global RADIUS_ISLAND, RADIUS_SLIDER, RADIUS_SWITCH
    global CARD_BORDER, ISLAND_BORDER, BUTTON_BORDER
    global GLOW, ICON_STYLE, ICON_STROKE, DOTTED_TEXT
    STYLE = style if style in STYLES else 'dotmatrix'
    s = _STYLE_SPEC = STYLES[STYLE]
    m = MOTIFS.get(motif, {}) if isinstance(motif, str) else {}
    _MOTIF_SPEC = m
    MOTIF = motif if m else ''
    MOTIF_ICON_PACK, MOTIF_TITLE_BAR = m.get('icon_pack', ''), m.get('title_bar', '')
    FONT_DOT = m.get('font_display', s['font_display'])
    FONT_BRAND = m.get('font_brand', s['font_brand'])
    FONT_TITLE = m.get('font_title', s['font_display'])
    FONT_UI, FONT_MONO = s['font_ui'], s['font_mono']
    if isinstance(fonts, dict):
        FONT_DOT = _font_stack(fonts.get('display'), FONT_DOT)
        FONT_BRAND = _font_stack(fonts.get('brand'), FONT_BRAND)
        FONT_TITLE = _font_stack(fonts.get('title'), FONT_TITLE)
    DISPLAY_WEIGHT, TITLE_WEIGHT, BRAND_WEIGHT = s['display_weight'], s['title_weight'], s['brand_weight']
    RADIUS_PANEL, RADIUS_CARD, RADIUS_ITEM, RADIUS_FIELD = (s['radius_panel'], s['radius_card'],
                                                             s['radius_item'], s['radius_field'])
    RADIUS_PILL, RADIUS_ISLAND, RADIUS_SLIDER, RADIUS_SWITCH = (s['radius_pill'], s['radius_island'],
                                                                s['radius_slider'], s['radius_switch'])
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
    if s['scanline']:
        strength = '.16' if _luma(SURFACE) < .5 else '.05'
        SCANLINE = ('background-image: repeating-linear-gradient(to bottom, '
                    f'rgba(0,0,0,{strength}) 0px, rgba(0,0,0,{strength}) 1px, transparent 1px, transparent 3px); ')
    else:
        SCANLINE = ''


def apply_palette(colors, accent=None, style=None, motif=None, fonts=None):
    """Take the live shell colours (theme or wallpaper), accent, style family and motif."""
    global INK, SURFACE, SURFACE_2, RAISED, RAISED_HOVER, RAISED_ACTIVE, FIELD, BORDER, BORDER_SOFT, BORDER_HOVER
    global TEXT, MUTED, DIM, LED, LED_SOFT, LED_DEEP, DOT_BRIGHTNESS
    dl = None
    try:
        import awmlib as _dl
        dl = _dl
    except Exception:
        pass
    if style is None:
        try:
            style = dl.theme_style() if dl is not None else 'dotmatrix'
        except Exception:
            style = 'dotmatrix'
    if motif is None:
        try:
            motif = dl.theme_motif() if dl is not None else ''
        except Exception:
            motif = ''
    if fonts is None:
        try:
            fonts = dl.theme_fonts() if dl is not None else {}
        except Exception:
            fonts = {}
    apply_style(style, motif, fonts)
    if not isinstance(colors, dict):
        colors = {}
    def pick(key, default):
        v = colors.get(key)
        return v.lower() if isinstance(v, str) and len(v) == 7 and v.startswith('#') else default
    bg, raised_ = pick('bg', '#0b0b0b'), pick('raised', '#1a1a1a')
    text, dim_, line = pick('text', '#f5f4ef'), pick('dim', '#a3a29b'), pick('line', '#2d2d2d')
    led = accent if isinstance(accent, str) and len(accent) == 7 and accent.startswith('#') else '#ff4438'
    led = led.lower()
    light = _luma(bg) > .48
    new = {
        'INK': _mix(bg, '#000000', .28) if not light else _mix(bg, '#000000', .06),
        'SURFACE': bg,
        'SURFACE_2': _mix(bg, raised_, .55),
        'RAISED': raised_,
        'RAISED_HOVER': _mix(raised_, text, .10),
        'RAISED_ACTIVE': _mix(raised_, text, .18),
        'FIELD': _mix(bg, '#ffffff', .45) if light else _mix(bg, '#000000', .22),
        'BORDER': line,
        'BORDER_SOFT': _mix(line, bg, .45),
        'BORDER_HOVER': _mix(line, text, .20),
        'TEXT': text,
        'MUTED': dim_,
        'DIM': _mix(dim_, bg, .35),
        'LED': led,
        'LED_SOFT': _mix(led, '#ffffff', .28),
        'LED_DEEP': _mix(led, '#000000', .60),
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
         border-radius: {px(RADIUS_ITEM, scale)}px; min-height: {px(32, scale)}px;
         padding: 2px {px(12, scale)}px; font-family: {FONT_UI};
         font-size: {px(13, scale)}px; font-weight: 600; box-shadow: none; }}
button:hover {{ background: {RAISED_HOVER}; border-color: {BORDER_HOVER}; }}
button:active {{ background: {RAISED_ACTIVE}; }}
button:focus-visible {{ outline: 2px solid {primary}; outline-offset: 1px; }}
button.primary {{ background: {primary}; color: {on}; border-color: {primary}; }}
button.primary:hover {{ background: {LED_SOFT}; border-color: {LED_SOFT}; }}
button.primary label {{ color: {on}; }}
button.ghost {{ background: transparent; color: {MUTED}; border-color: transparent;
                min-width: {px(28, scale)}px; padding: 1px {px(6, scale)}px; }}
button.ghost:hover {{ background: {RAISED_HOVER}; color: {TEXT}; border-color: transparent; }}
button.quiet {{ background: transparent; border-color: transparent; color: {MUTED}; }}
button.quiet:hover {{ background: {RAISED_HOVER}; color: {TEXT}; }}
button.lit {{ background: {rgba(LED, .18)}; border-color: {rgba(LED, .55)}; color: {TEXT}; }}
button.lit label {{ color: {LED_SOFT}; }}
button:disabled {{ opacity: .42; }}
"""


def controls_css(scale=1.0, accent=None):
    accent = accent or LED
    sw_slider = max(0, RADIUS_SWITCH - 2)
    return f"""
switch {{ background: {BORDER}; border: {px(BUTTON_BORDER, scale)}px solid {BORDER}; border-radius: {px(RADIUS_SWITCH, scale)}px;
          min-height: 22px; min-width: 38px; }}
switch:checked {{ background: {accent}; border-color: {accent}; }}
switch slider {{ background: {TEXT}; border: 0; box-shadow: none; border-radius: {px(sw_slider, scale)}px;
                min-width: 16px; min-height: 16px; margin: 2px; }}
switch:checked slider {{ background: {SURFACE}; }}
scale {{ padding: 4px 6px; min-height: 22px; }}
scale trough {{ background: {BORDER}; border: 0; border-radius: {px(RADIUS_SLIDER, scale)}px; min-height: 5px; outline: none; }}
scale highlight {{ background: {accent}; border: 0; margin: 0; min-width: 0; border-radius: {px(RADIUS_SLIDER, scale)}px; min-height: 5px; }}
scale slider {{ background: {TEXT}; border: {px(BUTTON_BORDER, scale)}px solid {BORDER_HOVER}; box-shadow: none;
                border-radius: {px(RADIUS_SLIDER, scale)}px; min-width: 15px; min-height: 15px; margin: -6px; }}
entry, passwordentry {{ background: {FIELD}; color: {TEXT}; border: {px(BUTTON_BORDER, scale)}px solid {BORDER};
                        border-radius: {px(RADIUS_FIELD, scale)}px; padding: 5px {px(9, scale)}px;
                        font-family: {FONT_UI}; font-size: {px(13, scale)}px; }}
entry:focus, passwordentry:focus {{ border-color: {accent}; }}
textview, textview text {{ background: {FIELD}; color: {TEXT}; font-family: {FONT_UI};
                           font-size: {px(13, scale)}px; }}
separator {{ background: {BORDER_SOFT}; }}
levelbar block {{ border: 0; min-height: 5px; border-radius: {px(RADIUS_SLIDER, scale)}px; }}
levelbar block.empty {{ background: {BORDER}; }}
levelbar block.filled {{ background: {accent}; }}
progressbar {{ min-height: 6px; }}
progressbar trough {{ background: {BORDER_SOFT}; border: 0; border-radius: {px(RADIUS_SLIDER, scale)}px; min-height: 6px; padding: 0; }}
progressbar progress {{ background: {accent}; border: 0; border-radius: {px(RADIUS_SLIDER, scale)}px; min-height: 6px; }}
list, listbox, row {{ background: transparent; }}
row:selected, listbox row:selected {{ background: {RAISED}; }}
scrollbar slider {{ background: {BORDER_HOVER}; border-radius: {px(RADIUS_PILL, scale)}px; min-width: 5px; min-height: 5px; }}
"""


def motif_bar_css(scale=1.0):
    """Optional bar and dock surface rules layered on top of the family CSS."""
    if MOTIF != 'caribbean':
        return ''
    return f"""
.island {{ background-color: #1f1b16; background-image: linear-gradient(180deg, #2b231a 0%, #1f1b16 55%, #181410 100%);
          border: {px(1, scale)}px solid #8a6f4d;
          box-shadow: inset 0 1px 0 {rgba('#f2c27a', .18)}, inset 0 -1px 0 rgba(0,0,0,.55), {SHADOW_ISLAND}; }}
.island button.app.focused, .island button.lit {{ background: {rgba(LED, .20)}; border-color: {rgba(LED, .65)};
          box-shadow: inset 0 0 0 1px {rgba('#9e3b2b', .55)}; }}
.island .clock, .island .clock-date {{ color: #f2c27a; }}
.island button.app .dash {{ border-radius: 1px; }}
.dock-menu {{ background-color: #241f1a; border-color: #8a6f4d; }}
"""


def motif_card_css(scale=1.0):
    """Optional card, sheet and menu rules layered on top of the family CSS."""
    if MOTIF != 'caribbean':
        return ''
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


def card_css(scale=1.0):
    """Shared GTK4 card and widget style."""
    return f"""
window {{ background: transparent; }}
.card {{ background-color: {SURFACE}; {SCANLINE}border: {px(CARD_BORDER, scale)}px solid {BORDER}; border-radius: {px(RADIUS_CARD, scale)}px;
         box-shadow: {SHADOW_CARD}; }}
.head {{ padding: {px(14, scale)}px {px(14, scale)}px 0 {px(18, scale)}px; }}
.brand {{ color: {dot_ink(LED)}; font-family: {FONT_BRAND}; letter-spacing: {px(1.5, scale)}px;
          font-size: {px(10, scale)}px; font-weight: {BRAND_WEIGHT}; }}
.title {{ color: {dot_ink(TEXT)}; font-family: {FONT_DOT}; font-size: {px(20, scale)}px; font-weight: {TITLE_WEIGHT};
          letter-spacing: .2px; }}
.close {{ background: transparent; color: {MUTED}; border: 0; border-radius: {px(min(10, RADIUS_ITEM), scale)}px;
         min-width: {px(26, scale)}px; min-height: {px(26, scale)}px; padding: 0;
         font-family: {FONT_UI}; font-size: {px(16, scale)}px; box-shadow: none; }}
.close:hover {{ background: {RAISED_HOVER}; color: {TEXT}; }}
.body {{ padding: {px(8, scale)}px {px(18, scale)}px {px(16, scale)}px; }}
.tiny {{ font-family: {FONT_UI}; font-size: {px(10, scale)}px; letter-spacing: {px(1.1, scale)}px;
         color: {MUTED}; font-weight: 700; }}
.small {{ font-family: {FONT_UI}; font-size: {px(12, scale)}px; color: {MUTED}; }}
.dim {{ color: {MUTED}; }}
.mono {{ font-family: {FONT_MONO}; }}
.big {{ font-family: {FONT_DOT}; font-size: {px(52, scale)}px; font-weight: {DISPLAY_WEIGHT};
        letter-spacing: 0; color: {dot_ink(TEXT)}; }}
.mid {{ font-family: {FONT_DOT}; font-size: {px(30, scale)}px; font-weight: {DISPLAY_WEIGHT};
        letter-spacing: 0; color: {dot_ink(TEXT)}; }}
.pill {{ border-radius: {px(RADIUS_PILL, scale)}px; padding: 1px {px(8, scale)}px; font-family: {FONT_UI};
         font-size: {px(10, scale)}px; font-weight: 750; letter-spacing: .7px; }}
.pill.open {{ background: {rgba(LED, .18)}; color: {LED_SOFT}; }}
.pill.closed {{ background: {rgba(MUTED, .14)}; color: {MUTED}; }}
.pill.warn {{ background: {rgba(WARN, .16)}; color: {WARN}; }}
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
tooltip {{ background: {SURFACE_2}; border: {px(BUTTON_BORDER, scale)}px solid {BORDER}; border-radius: {px(min(8, RADIUS_FIELD), scale)}px; }}
tooltip label {{ font-family: {FONT_UI}; font-size: 11px; color: {TEXT}; }}
{motif_card_css(scale)}
"""


# Load the bundled fonts as soon as this module is imported by a UI process.
load_fonts()
_shadows()
