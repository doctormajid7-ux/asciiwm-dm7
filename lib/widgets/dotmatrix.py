"""Dot-matrix drawing helpers: LED icons, rings, dots and small charts.

Everything here is drawn with Cairo, so the same shapes work in the bar,
cards, settings and popovers without extra image assets. The important
icons are drawn as crisp vector art in the same LED tone; the small
matrix bitmaps stay for the other symbols.
"""
import math
import weakref

import cairo
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk  # noqa: E402

import design  # noqa: E402

# 5x7 and 5x5 bitmaps. Each 1 is one LED dot.
ICONS = {
    'apps': ('10101', '00000', '10101', '00000', '10101'),
    'widgets': ('11111', '10101', '11111', '10101', '11111'),
    'gallery': ('11111', '10001', '10101', '11101', '11111'),
    'record': ('01110', '11111', '11111', '11111', '01110'),
    'ocr': ('11111', '10001', '01110', '00100', '01110'),
    'colors': ('01110', '10101', '10101', '01110', '00100'),
    'calc': ('11111', '10101', '11111', '10101', '11111'),
    'zen': ('00100', '01110', '11011', '01110', '00100'),
    'wifi': ('.............', '.............', '....#####....', '.###.....###.', '##.........##',
             '....#####....', '..##.....##..', '.............', '....#####....', '......#......',
             '.....###.....', '.............', '.............'),
    'wifi_off': ('.............', '.............', '..#.#####....', '.###.....###.', '##..#......##',
                 '....#####....', '..##..#..##..', '.......#.....', '....#####....', '......#..#...',
                 '.....###..#..', '.............', '.............'),
    'lan': ('00100', '01110', '10101', '00100', '00100', '01110', '00100'),
    'bt': ('.............', '......##.....', '...#..###....', '...##.#.##...', '.....##..##..',
           '......#.##...', '......##.....', '......#.##...', '.....##..##..', '...##.#.##...',
           '...#..###....', '......##.....', '.............'),
    'wake': ('01010', '11111', '10101', '11111', '01110'),
    'update': ('00100', '00100', '11111', '01110', '00100'),
    'check': ('00001', '00010', '10100', '01000', '00000'),
    'music': ('00110', '00101', '00100', '01100', '11100', '01100'),
    'cpu': ('01010', '11111', '10101', '10101', '11111', '01010'),
    'ram': ('11111', '10101', '11111', '10101', '11111'),
    'gpu': ('11111', '10001', '10111', '10001', '11111'),
    'volume': ('.............', '.............', '.....#...#...', '....##....#..', '...###..#.#..',
               '.#####...#.#.', '.#####...#.#.', '.#####...#.#.', '...###..#.#..', '....##....#..',
               '.....#...#...', '.............', '.............'),
    'volume_down': ('.............', '.............', '.....#.......', '....##.......', '...###..#....',
                    '.#####...#...', '.#####...#...', '.#####...#...', '...###..#....', '....##.......',
                    '.....#.......', '.............', '.............'),
    'volume_off': ('.............', '.............', '.....#.......', '....##..#.#..', '...###...#...',
                   '.#####..#.#..', '.#####...#...', '.#####..#.#..', '...###...#...', '....##..#.#..',
                   '.....#.......', '.............', '.............'),
    'brightness': ('00100', '10101', '01110', '10101', '00100'),
    'battery': ('01110', '11111', '10101', '10101', '11111', '01110'),
    'battery_bolt': ('01110', '11111', '10111', '10111', '11111', '01110'),
    'power': ('00100', '10101', '10001', '10001', '01010', '00100'),
    'calendar': ('11111', '10101', '11111', '10001', '11111'),
    'speed': ('00100', '01110', '00100', '00100', '01110', '00100'),
    'lock': ('01110', '10001', '10001', '11111', '10101', '11111'),
    'logout': ('10100', '11100', '10100', '00100', '00101', '00111', '00101'),
    'sleep': ('01110', '11000', '10000', '10000', '10000', '11000', '01110'),
    'restart': ('01110', '10001', '10011', '00100', '00100', '10001', '01110'),
    'close': ('10001', '01010', '00100', '01010', '10001'),
}
# A typo guard for the first wifi row (kept as a clean 13-dot row).
ICONS['wifi'] = ('.............', '.............', '....#####....', '.###.....###.', '##.........##',
                 '....#####....', '..##.....##..', '.............', '....#####....', '......#......',
                 '.....###.....', '.............', '.............')

ALIASES = {
    'launcher': 'apps', 'screenshot_region': 'snip', 'videocam': 'record',
    'content_paste': 'clipboard', 'document_scanner': 'ocr', 'colorize': 'colors',
    'edit_note': 'notes', 'calculate': 'calc', 'filter_center_focus': 'zen',
    'wifi_find': 'wifi', 'bluetooth': 'bt', 'bluetooth_connected': 'bt',
    'bluetooth_disabled': 'bt', 'coffee': 'wake', 'music_note': 'music',
    'memory': 'cpu', 'memory_alt': 'ram', 'developer_board': 'gpu',
    'volume_up': 'volume', 'volume_down': 'volume_down', 'volume_mute': 'volume_off',
    'brightness_6': 'brightness', 'battery_full': 'battery', 'bolt': 'battery_bolt',
    'power': 'off', 'power_settings_new': 'off', 'tune': 'settings',
    'weather': 'partly_cloudy_day', 'clear_night': 'bedtime', 'sun': 'clear_day',
    'rain': 'rainy', 'fog': 'foggy', 'snow': 'weather_snowy', 'storm': 'thunderstorm',
    'partly_cloudy': 'partly_cloudy_day',
}


def resolve(symbol):
    return ALIASES.get(symbol, symbol)


def has_icon(symbol):
    key = resolve(symbol)
    return key in VECTOR_ICONS or key in ICONS


def _rgb_raw(colour):
    h = colour.lstrip('#')
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _rgb(colour):
    """Colour with the dot-matrix brightness applied."""
    r, g, b = _rgb_raw(colour)
    f = getattr(design, 'DOT_BRIGHTNESS', 1.0)
    return min(1.0, r * f), min(1.0, g * f), min(1.0, b * f)


# ---------------------------------------------------------------------------
# High-definition vector icons (24 x 24 grid, crisp round strokes)

_LEDS = weakref.WeakSet()


class _Pen:
    """Small stroke/fill helper that also draws a soft LED glow pass."""

    def __init__(self, cr, rgb, alpha=1.0, glow=False):
        self.cr, self.rgb, self.alpha, self.glow = cr, rgb, alpha, glow

    def _paint(self, width, filled=False):
        r, g, b = self.rgb
        if not filled:
            width *= design.ICON_STROKE
        if self.glow:
            self.cr.set_source_rgba(r, g, b, self.alpha * .18)
            self.cr.set_line_width(width * (1.8 if not filled else 1.0))
            if filled:
                self.cr.fill_preserve()
            else:
                self.cr.stroke_preserve()
            self.cr.new_path()
            return
        self.cr.set_source_rgba(r, g, b, self.alpha)
        self.cr.set_line_width(width)
        self.cr.set_line_cap(cairo.LINE_CAP_ROUND)
        self.cr.set_line_join(cairo.LINE_JOIN_ROUND)
        if filled:
            self.cr.fill_preserve()
        else:
            self.cr.stroke_preserve()
        self.cr.new_path()

    def line(self, pts, width=2.0, close=False):
        cr = self.cr
        cr.move_to(*pts[0])
        for pt in pts[1:]:
            cr.line_to(*pt)
        if close:
            cr.close_path()
        self._paint(width)

    def polygon(self, pts, width=2.0, close=True):
        self.line(pts, width, close)

    def fill(self, pts):
        cr = self.cr
        cr.move_to(*pts[0])
        for pt in pts[1:]:
            cr.line_to(*pt)
        cr.close_path()
        self._paint(1.0, filled=True)

    def circle(self, cx, cy, r, width=2.0, fill=False):
        if self.glow and fill:
            self.cr.arc(cx, cy, r + .6, 0, math.tau)
            self._paint(width, filled=True)
            return
        self.cr.arc(cx, cy, r, 0, math.tau)
        self._paint(width, filled=fill)

    def surface_path(self):
        if self.glow:
            return
        cr = self.cr
        cr.set_source_rgba(*_rgb_raw(design.SURFACE), 1)
        cr.fill_preserve()

    def cloud(self, dx=0.0, dy=0.0, scale=1.0, width=1.9, hide=True):
        cr = self.cr
        cr.save()
        cr.translate(12 + dx, 15.2 + dy)
        cr.scale(scale, scale)
        cr.translate(-12, -15.2)
        cr.move_to(6.5, 18.5)
        cr.curve_to(3.9, 18.5, 2.5, 16.5, 2.9, 14.5)
        cr.curve_to(3.2, 12.8, 4.8, 11.8, 6.3, 12.1)
        cr.curve_to(6.8, 9.1, 9.2, 7.3, 12.0, 7.3)
        cr.curve_to(15.0, 7.3, 17.5, 9.4, 17.8, 12.3)
        cr.curve_to(19.8, 12.1, 21.3, 13.6, 21.2, 15.5)
        cr.curve_to(21.1, 17.4, 19.6, 18.5, 17.7, 18.5)
        cr.close_path()
        cr.restore()
        if hide and not self.glow:
            self.surface_path()
        self._paint(width / scale if scale else width)

    def moon(self, cx=12.0, cy=12.0, r=7.2, cut_dx=3.2, cut_dy=-2.6, cut_r=6.0):
        cr = self.cr
        if self.glow:
            self.circle(cx, cy, r, 1.0, fill=True)
            return
        cr.save()
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.arc(cx, cy, r, 0, math.tau)
        cr.new_sub_path()
        cr.arc(cx + cut_dx, cy + cut_dy, cut_r, 0, math.tau)
        r_, g, b = self.rgb
        cr.set_source_rgba(r_, g, b, self.alpha)
        cr.fill()
        cr.restore()
        cr.set_fill_rule(cairo.FILL_RULE_WINDING)

    def bolt(self):
        self.fill([(13.4, 11.8), (9.6, 18.0), (12.6, 18.0), (10.6, 22.4), (16.2, 15.8), (13.2, 15.8), (15.2, 11.8)])


def _power(p):
    # IEC power symbol: a ring with a gap at the top and a bar in the gap.
    p.cr.arc(12, 13.0, 7.0, math.radians(-58), math.radians(238))
    p._paint(2.0)
    p.line([(12, 3.4), (12, 11.8)], 2.0)


def _gear(p):
    pts = []
    for k in range(8):
        a = k * math.tau / 8
        for off, rad in ((-.17, 7.3), (-.11, 9.8), (.11, 9.8), (.17, 7.3)):
            pts.append((12 + math.cos(a + off) * rad, 12 + math.sin(a + off) * rad))
    p.polygon(pts, 1.9)
    p.circle(12, 12, 3.1, 2.1)


def _snip(p):
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        cx = 12 + sx * 8.8
        cy = 12 + sy * 8.8
        p.line([(cx, cy - sy * 4.4), (cx, cy), (cx - sx * 4.4, cy)], 2.0)
    p.circle(12, 12, 3.6, 1.9)
    p.circle(12, 12, 1.25, fill=True)


def _clipboard(p):
    p.line([(9, 5.6), (7, 5.6), (7, 20.4), (17, 20.4), (17, 5.6), (15, 5.6)], 1.9)
    p.line([(9.2, 4.1), (14.8, 4.1), (14.8, 7.3), (9.2, 7.3)], 1.9, close=True)
    for y in (11.0, 14.4, 17.8):
        p.line([(9.6, y), (14.6, y)], 1.8)


def _notes(p):
    p.line([(6, 3.4), (14, 3.4), (18.6, 8.0), (18.6, 20.6), (6, 20.6)], 1.9, close=True)
    p.line([(14, 3.4), (14, 8.0), (18.6, 8.0)], 1.8)
    for y, end in ((12.2, 15.6), (15.4, 15.6), (18.6, 12.4)):
        p.line([(8.9, y), (end, y)], 1.7)


def _mic(p):
    p.line([(9, 6.4), (9, 11.4), (12, 14.4), (15, 11.4), (15, 6.4), (12, 3.6)], 1.9, close=True)
    p.line([(6.4, 10.8), (6.4, 12.0)], 1.8)
    p.line([(6.4, 12.0), (7.3, 14.2), (9.4, 15.7), (12, 16.2), (14.6, 15.7), (16.7, 14.2), (17.6, 12.0), (17.6, 10.8)], 1.9)
    p.line([(12, 16.2), (12, 20.4)], 1.9)
    p.line([(8.6, 20.8), (15.4, 20.8)], 1.9)


def _mic_off(p):
    p.line([(9, 6.4), (9, 11.4), (12, 14.4), (15, 11.4), (15, 6.4), (12, 3.6)], 1.8, close=True)
    p.line([(6.4, 10.8), (6.4, 12.0)], 1.8)
    p.line([(6.4, 12.0), (7.3, 14.2), (9.4, 15.7), (12, 16.2), (14.6, 15.7), (16.7, 14.2), (17.6, 12.0), (17.6, 10.8)], 1.8)
    p.line([(12, 16.2), (12, 20.4)], 1.8)
    p.line([(8.6, 20.8), (15.4, 20.8)], 1.8)
    p.line([(4.4, 4.4), (19.6, 19.6)], 2.2)


def _sun(p, cx=12.0, cy=12.0, r=4.0, rays=True, ray_from=6.4, ray_to=9.3):
    p.circle(cx, cy, r, fill=True)
    if rays:
        for k in range(8):
            a = k * math.tau / 8
            p.line([(cx + math.cos(a) * ray_from, cy + math.sin(a) * ray_from),
                    (cx + math.cos(a) * ray_to, cy + math.sin(a) * ray_to)], 1.9)


def _clear_day(p):
    _sun(p)


def _partly_cloudy_day(p):
    _sun(p, 8.2, 8.0, 3.0, True, 4.7, 6.3)
    p.cloud(dx=1.4, dy=1.9, scale=.91, hide=True)


def _cloud(p):
    p.cloud(dx=0.0, dy=0.0, scale=1.0)


def _foggy(p):
    p.cloud(dy=-3.2, scale=.86)
    p.line([(4.2, 18.6), (19.8, 18.6)], 1.9)
    p.line([(6.4, 21.8), (17.6, 21.8)], 1.9)


def _rainy(p):
    p.cloud(dy=-3.2, scale=.86)
    for x in (8.2, 12.4, 16.6):
        p.line([(x, 17.8), (x - 1.1, 21.6)], 2.0)


def _weather_snowy(p):
    p.cloud(dy=-3.2, scale=.86)
    for x, y in ((8.0, 19.0), (12.0, 21.4), (16.0, 19.0)):
        p.circle(x, y, 1.15, fill=True)


def _thunderstorm(p):
    p.cloud(dy=-3.6, scale=.86)
    p.bolt()


def _bedtime(p):
    p.moon(11.2, 12.4, 7.4, 3.3, -2.6, 6.1)
    p.circle(17.6, 16.8, 1.05, fill=True)


def _partly_cloudy_night(p):
    p.moon(8.2, 8.4, 4.6, 2.4, -1.7, 3.8)
    p.cloud(dx=1.5, dy=2.0, scale=.90, hide=True)


VECTOR_ICONS = {
    'settings': _gear,
    'off': _power,
    'snip': _snip,
    'clipboard': _clipboard,
    'notes': _notes,
    'mic': _mic,
    'mic_off': _mic_off,
    'clear_day': _clear_day,
    'partly_cloudy_day': _partly_cloudy_day,
    'cloud': _cloud,
    'foggy': _foggy,
    'rainy': _rainy,
    'weather_snowy': _weather_snowy,
    'thunderstorm': _thunderstorm,
    'bedtime': _bedtime,
    'partly_cloudy_night': _partly_cloudy_night,
}


# These icons are drawn as fine dot-matrix grids: the vector painter is
# rasterised once, then sampled into a grid of small round LEDs.
DOT_MATRIX_ICONS = frozenset({
    'settings', 'off', 'snip', 'clipboard', 'notes',
    'clear_day', 'partly_cloudy_day', 'cloud', 'foggy', 'rainy',
    'weather_snowy', 'thunderstorm', 'bedtime', 'partly_cloudy_night',
})
DOT_GRID = 13
DOT_RESOLUTION = 78
DOT_LIT = 30
_DOT_GRIDS = {}


class _MaskPen(_Pen):
    """Pen for the dot-matrix sampler: strokes paint white, cut-outs clear."""

    def surface_path(self):
        if self.glow:
            return
        cr = self.cr
        cr.save()
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.fill_preserve()
        cr.restore()


def _dot_grid(key, n=DOT_GRID):
    """Mean ink coverage (0..255) of each cell of an n x n dot grid for an icon."""
    painter = VECTOR_ICONS.get(key)
    if painter is None:
        return None
    got = _DOT_GRIDS.get((key, n))
    if got is not None:
        return got
    res = DOT_RESOLUTION
    surf = cairo.ImageSurface(cairo.FORMAT_A8, res, res)
    ctx = cairo.Context(surf)
    ctx.set_antialias(cairo.ANTIALIAS_GRAY)
    ctx.scale(res / 24.0, res / 24.0)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    painter(_MaskPen(ctx, (1.0, 1.0, 1.0), 1.0, False))
    surf.flush()
    data = surf.get_data()
    stride = surf.get_stride()
    cell = res / float(n)
    rows = []
    for ri in range(n):
        y0, y1 = int(ri * cell), int((ri + 1) * cell)
        row = []
        for ci in range(n):
            x0, x1 = int(ci * cell), int((ci + 1) * cell)
            total = count = 0
            for yy in range(y0, y1, 2):
                base = yy * stride
                for xx in range(x0, x1, 2):
                    total += data[base + xx]
                    count += 1
            row.append(total / max(1, count))
        rows.append(row)
    _DOT_GRIDS[(key, n)] = rows
    return rows


def _draw_dot_icon(cr, grid, x, y, w, h, r, g, b, alpha, glow):
    n = len(grid)
    size = min(w, h)
    cell = size / float(n)
    ox = x + (w - size) / 2.0
    oy = y + (h - size) / 2.0
    radius = max(.38, cell * .30)
    dots = [(ox + (ci + .5) * cell, oy + (ri + .5) * cell)
            for ri, row in enumerate(grid) for ci, ink in enumerate(row) if ink >= DOT_LIT]
    if glow:
        cr.set_source_rgba(r, g, b, alpha * .16)
        for px, py in dots:
            cr.arc(px, py, radius * 1.85, 0, math.tau)
            cr.fill()
    cr.set_source_rgba(r, g, b, alpha)
    for px, py in dots:
        cr.arc(px, py, radius, 0, math.tau)
        cr.fill()


def retheme(mapping):
    """Recolour live LED icons after a theme or brightness change."""
    for widget in list(_LEDS):
        try:
            new = mapping.get(getattr(widget, 'color', None))
            if new and hasattr(widget, 'set_color'):
                widget.set_color(new)
            elif new:
                widget.color = new
            if hasattr(widget, 'queue_draw'):
                widget.queue_draw()
        except Exception:
            pass


SVG_NAMES = {
    'apps': 'compass', 'launcher': 'compass', 'settings': 'compass', 'widgets': 'chest',
    'record': 'inkwell', 'colors': 'inkwell',
    'notes': 'scroll', 'clipboard': 'scroll', 'ocr': 'scroll', 'calendar': 'scroll',
    'music': 'scroll', 'todo': 'scroll',
    'wifi': 'lantern', 'battery': 'lantern', 'battery_bolt': 'lantern', 'brightness': 'lantern',
    'wake': 'lantern',
    'volume': 'spyglass', 'volume_down': 'spyglass', 'volume_off': 'spyglass',
    'power': 'skull', 'off': 'skull', 'close': 'skull', 'logout': 'skull',
    'lock': 'anchor', 'lan': 'anchor', 'check': 'anchor',
    'cpu': 'chest', 'ram': 'chest', 'gpu': 'chest', 'calc': 'chest',
}
_SVG_CACHE = {}


def svg_icon_path(symbol):
    """Path of the motif SVG for a symbol name, or None when the pack has none."""
    name = SVG_NAMES.get(resolve(symbol))
    pack = getattr(design, 'MOTIF_ICON_PACK', '')
    if not name or not pack:
        return None
    for folder in design.theme_asset_dirs():
        path = folder / pack / 'icons' / f'{name}.svg'
        if path.is_file():
            return path
    return None


def _svg_surface(symbol, size, colour):
    key = (resolve(symbol), int(size), colour.upper())
    if key in _SVG_CACHE:
        return _SVG_CACHE[key]
    path = svg_icon_path(symbol)
    if path is None:
        _SVG_CACHE[key] = None
        return None
    try:
        import gi
        gi.require_version('GdkPixbuf', '2.0')
        from gi.repository import GdkPixbuf
        ink = colour if colour.startswith('#') else '#' + colour
        raw = path.read_text('utf-8').replace('#000000', ink.lower())
        loader = GdkPixbuf.PixbufLoader.new_with_type('svg')
        loader.set_size(int(size), int(size))
        loader.write(raw.encode('utf-8'))
        loader.close()
        pix = loader.get_pixbuf()
        pw, ph = pix.get_width(), pix.get_height()
        stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, pw)
        src, src_stride = pix.get_pixels(), pix.get_rowstride()
        channels, has_alpha = pix.get_n_channels(), pix.get_has_alpha()
        buf = bytearray(stride * ph)
        for yy in range(ph):
            srow, drow = yy * src_stride, yy * stride
            for xx in range(pw):
                off = srow + xx * channels
                r, g, b = src[off], src[off + 1], src[off + 2]
                a = src[off + 3] if has_alpha else 255
                if has_alpha:
                    r, g, b = r * a // 255, g * a // 255, b * a // 255
                d = drow + xx * 4
                buf[d], buf[d + 1], buf[d + 2], buf[d + 3] = b, g, r, a
        surface = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, pw, ph, stride)
        value = (surface, buf, pw, ph)
    except Exception:
        value = None
    _SVG_CACHE[key] = value
    return value


def _draw_svg_icon(cr, symbol, x, y, w, h, colour, alpha):
    if not getattr(design, 'MOTIF_ICON_PACK', ''):
        return False
    side = max(8, int(round(max(w, h))))
    cached = _svg_surface(symbol, side, colour)
    if cached is None:
        return False
    surface, _keep, sw, sh = cached
    cr.save()
    cr.translate(x + (w - min(w, h)) / 2, y + (h - min(w, h)) / 2)
    cr.scale(min(w, h) / 24.0, min(w, h) / 24.0)
    pattern = cairo.SurfacePattern(surface)
    pattern.set_extend(cairo.EXTEND_NONE)
    pattern.set_matrix(cairo.Matrix(xx=24.0 / sw, yy=24.0 / sh))
    cr.set_source(pattern)
    cr.paint_with_alpha(max(0.0, min(1.0, alpha)))
    cr.restore()
    return True


def draw_icon(cr, symbol, x, y, w, h, colour=design.TEXT, alpha=1.0, glow=False, grid=None):
    key = resolve(symbol)
    if design.MOTIF_ICON_PACK and _draw_svg_icon(cr, key, x, y, w, h, colour, alpha):
        return True
    if key in DOT_MATRIX_ICONS and design.ICON_STYLE == 'dot':
        dots = _dot_grid(key, grid or DOT_GRID)
        if dots is not None:
            r, g, b = _rgb(colour)
            _draw_dot_icon(cr, dots, x, y, w, h, r, g, b, alpha, glow and design.GLOW)
            return True
    painter = VECTOR_ICONS.get(key)
    if painter is not None:
        r, g, b = _rgb(colour)
        scale = min(w, h) / 24.0
        ox = x + (w - 24 * scale) / 2
        oy = y + (h - 24 * scale) / 2
        cr.save()
        cr.translate(ox, oy)
        cr.scale(scale, scale)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        if glow and design.GLOW:
            painter(_Pen(cr, (r, g, b), alpha, glow=True))
        painter(_Pen(cr, (r, g, b), alpha, glow=False))
        cr.restore()
        return True
    rows = ICONS.get(key)
    if not rows:
        return False
    cols = max(len(row) for row in rows)
    cell = min(w / cols, h / len(rows))
    ox = x + (w - cols * cell) / 2
    oy = y + (h - len(rows) * cell) / 2
    r, g, b = _rgb(colour)
    radius = max(.42, min(2.2, cell * .38))
    square = design.STYLE in ('phosphor', 'brutal')
    if glow and design.GLOW:
        cr.set_source_rgba(r, g, b, alpha * .13)
        for ri, row in enumerate(rows):
            for ci, bit in enumerate(row):
                if bit in '1#@':
                    cx, cy = ox + (ci + .5) * cell, oy + (ri + .5) * cell
                    if square:
                        s = cell * .62
                        cr.rectangle(cx - s / 2, cy - s / 2, s, s)
                    else:
                        cr.arc(cx, cy, radius * 1.6, 0, math.tau)
                    cr.fill()
    cr.set_source_rgba(r, g, b, alpha)
    for ri, row in enumerate(rows):
        for ci, bit in enumerate(row):
            if bit in '1#@':
                cx, cy = ox + (ci + .5) * cell, oy + (ri + .5) * cell
                if square:
                    s = cell * .56
                    cr.rectangle(cx - s / 2, cy - s / 2, s, s)
                else:
                    cr.arc(cx, cy, radius, 0, math.tau)
                cr.fill()
    return True


def _bar_path(cr, x, y, w, h, r):
    if r <= .2 or w <= 0 or h <= 0:
        cr.rectangle(x, y, max(0.0, w), h)
        return
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def draw_dot_ring(cr, w, h, value, colour=design.LED, dim=design.DIM, warn=False):
    """A ring of LED dots: dark dots follow, active dots fill clockwise from the top."""
    cx, cy = w / 2, h / 2
    radius = max(4.0, min(w, h) / 2 - 2.2)
    if design.ICON_STYLE != 'dot':
        active = design.WARN if warn else colour
        lw = max(2.0, radius * .20)
        r, g, b = _rgb(dim)
        cr.set_source_rgba(r, g, b, .32)
        cr.set_line_width(lw)
        cr.arc(cx, cy, radius, 0, math.tau)
        cr.stroke()
        if value > 1e-4:
            r, g, b = _rgb(active)
            cr.set_source_rgba(r, g, b, 1)
            cr.set_line_width(lw)
            cr.set_line_cap(cairo.LINE_CAP_BUTT if design.STYLE in ('phosphor', 'brutal') else cairo.LINE_CAP_ROUND)
            cr.arc(cx, cy, radius, -math.pi / 2, -math.pi / 2 + math.tau * min(1.0, value))
            cr.stroke()
        return
    count = 18
    dot = max(1.05, radius * .13)
    active_colour = design.WARN if warn else colour
    for i in range(count):
        angle = -math.pi / 2 + i * math.tau / count
        px = cx + math.cos(angle) * radius
        py = cy + math.sin(angle) * radius
        if (i + .5) / count <= value + 1e-6:
            r, g, b = _rgb(active_colour)
            cr.set_source_rgba(r, g, b, 1)
            size = dot * 1.1
        else:
            r, g, b = _rgb(dim)
            cr.set_source_rgba(r, g, b, .42)
            size = dot * .86
        cr.arc(px, py, size, 0, math.tau)
        cr.fill()


def draw_dots(cr, x, y, cols, rows, cell, colour=design.LED, alpha=1.0, active=None):
    """A small dot grid. `active(col, row)` chooses which dots light up."""
    r, g, b = _rgb(colour)
    radius = max(.5, cell * .28)
    for row in range(rows):
        for col in range(cols):
            if active is not None and not active(col, row):
                cr.set_source_rgba(r, g, b, alpha * .16)
            else:
                cr.set_source_rgba(r, g, b, alpha)
            cr.arc(x + (col + .5) * cell, y + (row + .5) * cell, radius, 0, math.tau)
            cr.fill()


def draw_dot_bar(cr, x, y, w, h, value, colour=design.LED, track=design.BORDER):
    """Horizontal meter made of close-set dots, or a plain bar in the other styles."""
    if design.ICON_STYLE != 'dot':
        bh = h * (.5 if design.RADIUS_SLIDER else .58)
        by = y + (h - bh) / 2
        r = min(float(design.RADIUS_SLIDER), bh / 2)
        rr, gg, bb = _rgb(track)
        cr.set_source_rgba(rr, gg, bb, .62)
        _bar_path(cr, x, by, w, bh, r)
        cr.fill()
        fillw = w * max(0.0, min(1.0, value))
        if fillw > 0:
            rr, gg, bb = _rgb(colour)
            cr.set_source_rgba(rr, gg, bb, 1)
            _bar_path(cr, x, by, fillw, bh, r)
            cr.fill()
        return
    cell = max(3.0, h)
    gap = max(1.0, cell * .35)
    count = max(1, int(w // (cell + gap)))
    filled = max(0, min(count, int(round(value * count))))
    for i in range(count):
        r, g, b = _rgb(colour if i < filled else track)
        cr.set_source_rgba(r, g, b, 1 if i < filled else .6)
        cr.arc(x + (i + .5) * (w / count), y + h / 2, cell * .28, 0, math.tau)
        cr.fill()


def draw_dot_sparkline(cr, w, h, values, colour=design.LED, peak=None):
    """Dotted sparkline for CPU, memory and network cards."""
    if not values:
        return
    peak = peak or max(values) or 1
    cols = max(8, min(48, int(w // 4)))
    rows = max(4, min(16, int(h // 4)))
    samples = [values[min(len(values) - 1, int(i * len(values) / cols))] for i in range(cols)]
    r, g, b = _rgb(colour)
    if design.ICON_STYLE != 'dot':
        pts = [((i + .5) * w / cols, h - h * .08 - (val / peak) * h * .84) for i, val in enumerate(samples)]
        cr.set_source_rgba(r, g, b, .10)
        cr.move_to(pts[0][0], h)
        for px, py in pts:
            cr.line_to(px, py)
        cr.line_to(pts[-1][0], h)
        cr.close_path()
        cr.fill()
        cr.set_source_rgba(r, g, b, .95)
        cr.set_line_width(max(1.4, min(w, h) * .05))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.move_to(*pts[0])
        for px, py in pts[1:]:
            cr.line_to(px, py)
        cr.stroke()
        return
    cell_w, cell_h = w / cols, h / rows
    for col, val in enumerate(samples):
        level = max(1, int(round(val / peak * rows))) if val > 0 else 0
        for row in range(rows):
            lit = row >= rows - level
            cr.set_source_rgba(r, g, b, .95 if lit else .12)
            cr.arc((col + .5) * cell_w, (row + .5) * cell_h, min(cell_w, cell_h) * .26, 0, math.tau)
            cr.fill()


class DotBar(Gtk.DrawingArea):
    """A horizontal LED-dot meter for cards, like the rings on the bar."""

    def __init__(self, value=0.0, height=8, color=design.LED, warn_color=design.WARN, **kw):
        super().__init__(valign=Gtk.Align.CENTER, hexpand=True, **kw)
        self.value = max(0.0, min(1.0, float(value or 0)))
        self.color, self.warn_color = color, warn_color
        self.warn = False
        self.slot = max(6, int(height))
        self.set_content_height(self.slot)
        self.set_draw_func(self._draw)
        _LEDS.add(self)

    def set_value(self, value):
        value = max(0.0, min(1.0, float(value or 0)))
        if abs(value - self.value) > 1e-4:
            self.value = value
            self.queue_draw()

    def get_value(self):
        return self.value

    def set_warn(self, on):
        on = bool(on)
        if on != self.warn:
            self.warn = on
            self.queue_draw()

    def _draw(self, _area, cr, w, h):
        draw_dot_bar(cr, 0, 0, w, h, self.value, self.warn_color if self.warn else self.color, design.BORDER)


class LedIcon(Gtk.DrawingArea):
    """A small LED icon for buttons, rings and menu rows."""

    def __init__(self, symbol='apps', size=16, color=design.TEXT, glow=True, grid=None, **kw):
        super().__init__(valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER, **kw)
        self.symbol = resolve(symbol)
        self.color = color
        self.glow = glow
        self.grid = grid
        self.pixel = max(8, int(size))
        self.set_content_width(self.pixel)
        self.set_content_height(self.pixel)
        self.set_draw_func(self._draw)
        _LEDS.add(self)

    def set_symbol(self, symbol):
        symbol = resolve(symbol)
        if symbol != self.symbol:
            self.symbol = symbol
            self.queue_draw()

    def set_color(self, color):
        if color != self.color:
            self.color = color
            self.queue_draw()

    def set_pixel_size(self, size):
        self.pixel = max(8, int(size))
        self.set_content_width(self.pixel)
        self.set_content_height(self.pixel)
        self.queue_draw()

    def _draw(self, _area, cr, w, h):
        draw_icon(cr, self.symbol, 0, 0, w, h, self.color, glow=self.glow, grid=self.grid)
