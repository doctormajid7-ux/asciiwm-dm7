#!/usr/bin/python3
"""AsciiWm widget gallery: the awm-gallery layer.

A centred, dimmed overlay with two columns: the catalogue on the left and a
static card preview with size choices on the right. Esc, a click outside the
panel or [x] closes it. The layer-shell keyboard mode is ON_DEMAND and losing
focus closes the gallery, so it never traps the session.
"""
import atexit
import fcntl
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path

LIB = 'libgtk4-layer-shell.so.0'
if __name__ == '__main__' and 'libgtk4-layer-shell' not in os.environ.get('LD_PRELOAD', ''):
    _env = dict(os.environ)
    _env['LD_PRELOAD'] = LIB + (':' + _env['LD_PRELOAD'] if _env.get('LD_PRELOAD') else '')
    os.execve(sys.executable, [sys.executable, *sys.argv], _env)

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT, Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import cairo  # noqa: E402
import gi  # noqa: E402

gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Gtk4LayerShell', '1.0')
from gi.repository import Gdk, GLib, Gtk, Pango, Gtk4LayerShell as LS  # noqa: E402

import awmlib as dl  # noqa: E402
import design  # noqa: E402
import dotmatrix as dm  # noqa: E402
import lang  # noqa: E402
import widget_gallery as wg  # noqa: E402
import widget_preview as wp  # noqa: E402
import widget_tools as wt  # noqa: E402
from dotmatrix import LedIcon  # noqa: E402


def _scope_gallery_css(text):
    """Keep gallery rules inside its .gallery wrapper and off Settings' .panel classes."""
    text = (text.replace('.panel', '.gal-panel').replace('.backdrop', '.gal-backdrop')
                .replace('.sidebar', '.gal-sidebar').replace('.content', '.gal-content'))
    blocks = []
    for block in text.split('}'):
        if '{' not in block:
            blocks.append(block)
            continue
        sel, decl = block.split('{', 1)
        lead = sel[:len(sel) - len(sel.lstrip())]
        parts = []
        for part in sel.split(','):
            name = part.strip()
            if name:
                parts.append(name if name.startswith('window') else '.gallery ' + name)
        blocks.append(lead + ', '.join(parts) + ' {' + decl)
    return '}'.join(blocks)


def gallery_css(scale=1.0):
    px = lambda n: design.px(n, scale)  # noqa: E731
    accent = design.LED
    return _scope_gallery_css(f"""
window {{ background: transparent; }}
.backdrop {{ background: {design.rgba(design.INK, .70)}; }}
.panel {{ background-color: {design.rgba(design.SURFACE, .985)}; {design.SCANLINE}color: {design.TEXT};
          border: {px(design.CARD_BORDER)}px solid {design.BORDER}; border-radius: {px(design.RADIUS_PANEL)}px;
          box-shadow: {design.SHADOW_PANEL}; }}
.sidebar {{ background: {design.rgba(design.SURFACE_2, .72)}; border-right: 1px solid {design.BORDER_SOFT};
            padding: {px(14)}px {px(10)}px; }}
.content {{ padding: {px(14)}px {px(18)}px {px(12)}px {px(20)}px; }}
.panel label {{ color: {design.TEXT}; font-family: {design.FONT_UI}; font-size: {px(13)}px; }}
.panel .brand {{ color: {design.dot_ink(accent)}; font-family: {design.FONT_BRAND}; font-size: {px(9)}px;
                font-weight: {design.BRAND_WEIGHT}; letter-spacing: {px(1.6)}px; }}
.panel .title {{ color: {design.dot_ink(design.TEXT)}; font-family: {design.FONT_DOT}; font-size: {px(23)}px;
                font-weight: {design.TITLE_WEIGHT}; letter-spacing: .3px; }}
.panel .dim, .panel .hint {{ color: {design.MUTED}; font-size: {px(11.5)}px; }}
.panel .hint {{ color: {design.DIM}; font-size: {px(10.5)}px; }}
.panel .section {{ color: {design.MUTED}; font-family: {design.FONT_MONO}; font-size: {px(9)}px;
                  font-weight: 700; letter-spacing: {px(1.2)}px; }}
.panel .widget-title {{ color: {design.dot_ink(design.TEXT)}; font-family: {design.FONT_DOT};
                       font-size: {px(25)}px; font-weight: {design.TITLE_WEIGHT}; letter-spacing: .2px; }}
.panel .desc {{ color: {design.MUTED}; font-size: {px(12)}px; }}
.panel .value {{ color: {design.TEXT}; font-family: {design.FONT_MONO}; font-size: {px(12)}px; font-weight: 700; }}
.panel .error {{ color: {design.WARN}; font-size: {px(11.5)}px; }}
.panel .badge {{ border-radius: {px(design.RADIUS_PILL)}px; padding: 1px {px(7)}px;
                font-family: {design.FONT_MONO}; font-size: {px(9)}px; font-weight: 700; letter-spacing: .5px; }}
.panel .badge.builtin {{ background: {design.rgba(design.MUTED, .14)}; color: {design.MUTED}; }}
.panel .badge.user {{ background: {design.rgba(accent, .18)}; color: {accent}; }}
.panel .row-name {{ color: {design.TEXT}; font-family: {design.FONT_UI}; font-size: {px(12.5)}px; font-weight: 550; }}
.panel .row-meta {{ color: {design.MUTED}; font-size: {px(10.5)}px; }}
.panel .row-warn {{ color: {design.WARN}; font-family: {design.FONT_MONO}; font-size: {px(11)}px; font-weight: 700; }}
.panel button {{ background: transparent; color: {design.TEXT}; border: {px(design.BUTTON_BORDER)}px solid transparent;
                border-radius: {px(design.RADIUS_ITEM)}px; box-shadow: none; outline: none;
                padding: {px(5)}px {px(9)}px; min-height: 0; }}
.panel button:hover {{ background: {design.rgba(design.TEXT, .06)}; border-color: {design.rgba(design.TEXT, .08)}; }}
.panel button:focus {{ border-color: {accent}; }}
.panel button.row-item {{ background: {design.rgba(design.TEXT, .03)}; border: 1px solid transparent;
                         border-radius: {px(design.RADIUS_ITEM)}px; padding: {px(7)}px {px(8)}px;
                         min-height: {px(42)}px; }}
.panel button.row-item:hover {{ background: {design.rgba(design.TEXT, .07)}; border-color: {design.rgba(design.TEXT, .09)}; }}
.panel button.row-item.lit {{ background: {design.rgba(accent, .13)}; border-color: {design.rgba(accent, .42)};
                             box-shadow: inset {px(2)}px 0 0 {accent}; }}
.panel button.row-item.lit .row-name {{ color: {design.TEXT}; font-weight: 700; }}
.panel button.size-btn {{ background: {design.FIELD}; border: {px(design.BUTTON_BORDER)}px solid {design.BORDER};
                         border-radius: {px(design.RADIUS_FIELD)}px; padding: {px(5)}px {px(14)}px;
                         min-height: {px(28)}px; color: {design.MUTED}; font-family: {design.FONT_MONO};
                         font-size: {px(11)}px; font-weight: 600; }}
.panel button.size-btn:hover {{ background: {design.RAISED_HOVER}; color: {design.TEXT}; }}
.panel button.size-btn.lit {{ background: {design.rgba(accent, .16)}; border-color: {design.rgba(accent, .55)};
                             color: {design.LED_SOFT}; }}
.panel button.size-btn:disabled {{ opacity: .35; }}
.panel button.action {{ background: {design.FIELD}; border: {px(design.BUTTON_BORDER)}px solid {design.BORDER};
                      border-radius: {px(design.RADIUS_FIELD)}px; padding: {px(5)}px {px(12)}px;
                      min-height: {px(28)}px; color: {design.TEXT}; font-family: {design.FONT_MONO};
                      font-size: {px(11)}px; font-weight: 600; }}
.panel button.action:hover {{ background: {design.RAISED_HOVER}; }}
.panel button.action.primary {{ background: {design.rgba(accent, .16)}; border-color: {design.rgba(accent, .55)};
                                color: {design.LED_SOFT}; }}
.panel button.action.danger:hover {{ border-color: {design.WARN}; color: {design.WARN}; }}
.panel button.action:disabled {{ opacity: .35; }}
.panel button.copy-chip {{ background: {design.rgba(design.TEXT, .03)}; border: 1px solid {design.BORDER_SOFT};
                          border-radius: {px(design.RADIUS_PILL)}px; padding: {px(3)}px {px(9)}px;
                          min-height: {px(24)}px; color: {design.MUTED}; font-family: {design.FONT_MONO};
                          font-size: {px(10)}px; font-weight: 600; }}
.panel button.copy-chip:hover {{ color: {design.TEXT}; border-color: {design.BORDER}; }}
.panel button.copy-chip.lit {{ background: {design.rgba(accent, .15)}; border-color: {design.rgba(accent, .55)};
                              color: {design.LED_SOFT}; }}
.panel button.settings-toggle {{ background: transparent; color: {design.MUTED}; padding: {px(3)}px 0;
                                min-height: 0; font-family: {design.FONT_MONO}; font-size: {px(9)}px;
                                font-weight: 700; letter-spacing: {px(1.2)}px; }}
.panel button.settings-toggle:hover {{ color: {design.TEXT}; background: transparent; }}
.panel entry {{ background: {design.FIELD}; color: {design.TEXT}; border: 1px solid {design.BORDER};
               border-radius: {px(design.RADIUS_FIELD)}px; padding: {px(4)}px {px(7)}px;
               min-height: {px(24)}px; font-size: {px(11.5)}px; }}
.panel entry:focus {{ border-color: {accent}; }}
.panel .status {{ color: {design.MUTED}; font-family: {design.FONT_MONO}; font-size: {px(10.5)}px; }}
.panel .status.error {{ color: {design.WARN}; }}
.copies-scroll scrollbar slider {{ min-height: {px(3)}px; min-width: {px(28)}px; }}
.panel button.close {{ background: transparent; border: 1px solid transparent; color: {design.MUTED};
                      min-width: {px(28)}px; min-height: {px(28)}px; padding: 0;
                      font-family: {design.FONT_MONO}; font-size: {px(12)}px; font-weight: 700;
                      border-radius: {px(min(10, design.RADIUS_ITEM))}px; }}
.panel button.close:hover {{ background: {design.rgba(design.TEXT, .07)}; color: {design.TEXT}; }}
.panel .rule {{ background: {design.BORDER_SOFT}; min-height: 1px; }}
scrollbar {{ background: transparent; border: none; }}
scrollbar slider {{ background: {design.rgba(design.TEXT, .18)}; border: none; box-shadow: none;
                   border-radius: {px(design.RADIUS_PILL)}px; min-width: {px(4)}px; min-height: {px(28)}px; }}
""")


def rgba(colour, alpha=1.0):
    h = colour.lstrip('#')
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, alpha)


def rounded_rect(cr, x, y, w, h, r):
    r = max(0.0, min(float(r), w / 2, h / 2))
    if r <= 0:
        cr.rectangle(x, y, w, h)
        return
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5708, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
    cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
    cr.arc(x + r, y + r, r, 3.1416, 4.7124)
    cr.close_path()


def use_font(cr, size, bold=False, mono=False):
    family = 'DejaVu Sans Mono' if mono else 'DejaVu Sans'
    cr.select_font_face(family, cairo.FONT_SLANT_NORMAL,
                        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(max(5.0, float(size)))


def fitted(cr, text, max_width):
    if cr.text_extents(text).x_advance <= max_width:
        return text
    cut = text
    while cut and cr.text_extents(cut + '…').x_advance > max_width:
        cut = cut[:-1]
    return (cut.rstrip() + '…') if cut else '…'


def wrap_lines(cr, text, max_width, max_lines=3):
    words, lines, cur = text.split(), [], ''
    for word in words:
        trial = word if not cur else cur + ' ' + word
        if not cur or cr.text_extents(trial).x_advance <= max_width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = fitted(cr, lines[-1] + '…', max_width)
    return lines


def say(cr, text, x, y, size, colour, *, bold=False, mono=False, alpha=1.0,
        max_width=None, align='left'):
    use_font(cr, size, bold, mono)
    if max_width:
        text = fitted(cr, text, max_width)
    advance = cr.text_extents(text).x_advance
    if align == 'right':
        x -= advance
    elif align == 'centre':
        x -= advance / 2
    cr.set_source_rgba(*rgba(colour, alpha))
    cr.move_to(x, y)
    cr.show_text(text)
    return advance


def label(text='', cls='', wrap=False, xalign=0, **kw):
    lab = Gtk.Label(label=text, xalign=xalign, css_classes=cls.split() if cls else [], **kw)
    if wrap:
        lab.set_wrap(True)
        lab.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    return lab


class GalleryPanel:
    """Catalogue, preview and copy controls. Used by the gallery layer and by Settings."""

    def __init__(self, *, overlay=True, on_close=None):
        self.overlay = overlay
        self.on_close = on_close
        self.scale = dl.ui_scale()
        self.st = dl.state() or {}
        self.colors = dl.shell_palette()
        self.accent = dl.theme_accent() or design.LED
        self.theme_style = dl.theme_style()
        self.dot_bright = dl.dot_brightness()
        design.apply_palette(self.colors, self.accent, self.theme_style)
        self.store = wg.load_store()
        try:
            self.store = wt.gallery_sync()
        except Exception:
            pass
        if self.store.get('moving'):
            self.store['moving'] = False
            try:
                self.store = wg.save_store(self.store)
            except Exception:
                pass
        self.model = wg.scan_gallery(st=self.st, store=self.store)
        self._sort_catalogue(keep=False)
        self.rows = []
        self.size_buttons = {}
        self.preview_item = None
        self.busy = False
        self.status_text = ''
        self.status_error = False
        self.settings_open = False
        self.settings_for = None
        self.setting_widgets = []
        self.updating_settings = False
        self.copies_sig = None
        self.copies_holder = None
        self.settings_scroll = None
        self.settings_box = None
        self.settings_toggle = None
        self.add_btn = None
        self.apply_btn = None
        self.remove_btn = None
        self.status_label = None
        self.preview_cache = {}
        self.preview_pending = set()
        self.moving = False
        self.move_active = None
        self.move_guides = None
        self.move_drag = None
        self.board_tf = None

        wide, high = dl.viewport(self.st)
        self.view_w, self.view_h = wide, high
        panel_w = min(960, max(320, int(wide - 32)))
        panel_h = min(652, max(320, int(high - 32)))
        self.panel_w, self.panel_h = panel_w, panel_h
        sidebar_w = min(round(270 * max(1.0, self.scale)), max(182, int(panel_w * .36)))

        self.panel = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, css_classes=['gal-panel'],
                             halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.panel.set_size_request(panel_w, panel_h)
        self.panel.set_overflow(Gtk.Overflow.HIDDEN)
        self.panel.append(self.build_sidebar(sidebar_w))
        self.panel.append(self.build_content())
        self._tips = {}
        self.refresh(scroll=False)
        self.sync_sig = self._sync_signature(self.st, self.store)
        GLib.timeout_add_seconds(20, self.preview_tick)

    def _sort_catalogue(self, keep=True):
        """List widgets alphabetically by the name shown in the current language."""
        keep_id = self.model.current()['id'] if keep and self.model.current() else None

        def key(pair):
            item = pair[1]
            name = lang.t(item.get('name') or item.get('id') or '')
            return (lang.alpha(name), str(item.get('id') or ''))

        pairs = sorted(zip(self.model.entries, self.model.items), key=key)
        self.model.entries = [entry for entry, _ in pairs]
        self.model.items = [item for _, item in pairs]
        if keep_id is None:
            self.model.index = 0
        else:
            self.model.select_id(keep_id)

    def resort(self):
        """Sort again after a language change and keep the chosen widget."""
        self._sort_catalogue()
        if not self.rows:
            return
        while (child := self.list_box.get_first_child()) is not None:
            self.list_box.remove(child)
        self.rows = []
        for index, item in enumerate(self.model.items):
            self.rows.append(self.make_row(index, item))
        self.refresh(scroll=False)
        self.scroll_to_row(self.model.index)

    def close(self):
        if self.on_close:
            self.on_close()

    def update_look(self):
        """Follow a palette, scale or theme change made in Settings."""
        self.scale = dl.ui_scale()
        self.colors = dl.shell_palette()
        self.accent = dl.theme_accent() or design.LED
        self.theme_style = dl.theme_style()
        self.dot_bright = dl.dot_brightness()
        self.refresh(scroll=False)

    def _sync_signature(self, st, store):
        """Only what the gallery shows: widget windows, widget layers and the saved store."""
        st = st if isinstance(st, dict) else {}
        copy_ids = {c.get('id') for c in (store or {}).get('copies', []) if isinstance(c, dict)}
        wins = []
        for group in ('windows', 'pinned'):
            for w in st.get(group) or []:
                if not isinstance(w, dict):
                    continue
                app = w.get('app_id') or ''
                if not (app.startswith('awm-') or app in copy_ids):
                    continue
                pos, size = w.get('position'), w.get('size')
                wins.append((w.get('id'), app,
                             tuple(pos) if isinstance(pos, (list, tuple)) else pos,
                             tuple(size) if isinstance(size, (list, tuple)) else size,
                             bool(w.get('is_minimized')), bool(w.get('suspended'))))
        wins.sort(key=repr)
        layers = []
        for layer in st.get('layers') or []:
            name = layer.get('name') if isinstance(layer, dict) else layer
            if isinstance(name, str) and name.startswith('awm-') and name not in ('awm-settings', 'awm-gallery'):
                layers.append(name)
        layers.sort()
        try:
            saved = json.dumps(store or {}, sort_keys=True, default=str)
        except (TypeError, ValueError):
            saved = repr(store)
        return (tuple(wins), tuple(layers), saved)

    def sync(self, st=None):
        """Pick up live windows and saved copies without dropping unsaved draft edits."""
        if self.busy or self.moving:
            return
        if isinstance(st, dict):
            self.st = st
        try:
            store = wt.gallery_sync()
        except Exception:
            store = wg.load_store()
        sig = self._sync_signature(self.st, store)
        if sig == self.sync_sig:
            self.store = store
            return
        self.store = store
        self.sync_sig = sig
        self.model.refresh_live(self.st, self.store)
        self.refresh(scroll=False)

    def _tip(self, widget, text):
        """Set a tooltip only when it changes; repeated sets make GTK rebuild popups."""
        key = id(widget)
        if self._tips.get(key) == (widget, text):
            return
        self._tips[key] = (widget, text)
        widget.set_tooltip_text(text)

    def preview_info(self, item):
        return self.preview_cache.get(item['id'], (0, {}))[1] if item else {}

    def request_preview(self, item, force=False):
        """Read real widget data off the UI thread; keep the old lines until it arrives."""
        if not item or item.get('origin') != 'builtin':
            return
        key = item['id']
        record = self.preview_cache.get(key)
        if key in self.preview_pending:
            return
        if not force and record and (key not in wp.LIVE or time.time() - record[0] < 15):
            return
        self.preview_pending.add(key)
        state = self.st

        def work():
            try:
                info = wp.live_info(key, state)
            except Exception:
                info = {}
            GLib.idle_add(self.preview_done, key, info)
        threading.Thread(target=work, daemon=True).start()

    def preview_done(self, key, info):
        self.preview_pending.discard(key)
        self.preview_cache[key] = (time.time(), info or {})
        item = self.model.current()
        if item and item['id'] == key:
            self.stage.queue_draw()
        return False

    def preview_tick(self):
        stage = getattr(self, 'stage', None)
        if stage is not None and stage.get_mapped():
            self.request_preview(self.model.current())
        return True

    # ---- widgets -----------------------------------------------------------
    def build_sidebar(self, width):
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=['gal-sidebar'])
        side.set_size_request(width, -1)
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_bottom=2)
        head.append(label('AWM   /   WIDGETS', 'brand'))
        head.append(label('Gallery', 'title'))
        self.summary = label(wg.summary_text(self.model.items), 'dim')
        head.append(self.summary)
        side.append(head)

        line = Gtk.Box(css_classes=['rule'], margin_top=2, margin_bottom=4)
        side.append(line)

        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3,
                                margin_start=1, margin_end=3)
        self.list_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                              vscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                                              vexpand=True, css_classes=['list-scroll'])
        self.list_scroll.set_focusable(False)
        self.list_scroll.set_child(self.list_box)
        side.append(self.list_scroll)

        for index, item in enumerate(self.model.items):
            self.rows.append(self.make_row(index, item))
        side.append(label('↑ ↓ / ← → browse   ·   Esc close', 'hint', margin_top=2))
        return side

    def make_row(self, index, item):
        box = Gtk.Box(spacing=9)
        icon = None
        if dm.has_icon(item['icon']):
            icon = LedIcon(item['icon'], max(15, round(16 * self.scale)),
                           color=design.TEXT, glow=False)
            box.append(icon)
        else:
            box.append(label('•', 'row-name'))

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
        name = label(item['name'], 'row-name')
        name.set_ellipsize(Pango.EllipsizeMode.END)
        name.set_hexpand(True)
        text.append(name)
        meta = Gtk.Box(spacing=5)
        badge = label(item['badge'], f"badge {item['origin']}")
        meta.append(badge)
        copies = label(item['copies_text'], 'row-meta')
        meta.append(copies)
        text.append(meta)
        box.append(text)
        if item['error']:
            box.append(label('!', 'row-warn'))
        button = Gtk.Button(child=box, css_classes=['row-item'], focus_on_click=False)
        button.set_focusable(False)
        tip = item['name']
        if item['error']:
            tip += ' · ' + item['error']
        button.set_tooltip_text(tip)
        button.connect('clicked', lambda _b, idx=index: self.select(idx))
        self.list_box.append(button)
        return {'button': button, 'icon': icon, 'copies': copies, 'item': item}

    def build_content(self):
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9, css_classes=['gal-content'],
                          hexpand=True, vexpand=True)

        header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        topline = Gtk.Box(spacing=10)
        self.title_label = label('', 'widget-title', xalign=0)
        self.title_label.set_hexpand(True)
        self.title_label.set_ellipsize(Pango.EllipsizeMode.END)
        topline.append(self.title_label)
        if self.overlay:
            close = Gtk.Button(label='[x]', css_classes=['close'], valign=Gtk.Align.START,
                               tooltip_text='Close gallery (Esc)')
            close.connect('clicked', lambda *_: self.close())
            topline.append(close)
        header.append(topline)
        self.desc_label = label('', 'desc', wrap=True, xalign=0)
        self.desc_label.set_lines(2)
        self.desc_label.set_ellipsize(Pango.EllipsizeMode.END)
        header.append(self.desc_label)
        content.append(header)

        self.stage = Gtk.DrawingArea(hexpand=True, vexpand=True, can_target=False)
        self.stage.set_content_height(140)
        self.stage.set_draw_func(self.draw_stage)
        self.move_gesture = Gtk.GestureDrag()
        self.move_gesture.connect('drag-begin', self.move_drag_begin)
        self.move_gesture.connect('drag-update', self.move_drag_update)
        self.move_gesture.connect('drag-end', self.move_drag_end)
        self.stage.add_controller(self.move_gesture)
        content.append(self.stage)

        rule = Gtk.Box(css_classes=['rule'])
        content.append(rule)

        controls = Gtk.Box(spacing=24)
        size_block = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        size_block.append(label('SIZE', 'section'))
        size_row = Gtk.Box(spacing=6)
        for name in wg.SIZE_ORDER:
            btn = Gtk.Button(label=wg.SIZE_LABELS[name], css_classes=['size-btn'])
            btn.connect('clicked', lambda _b, s=name: self.choose_size(s))
            self.size_buttons[name] = btn
            size_row.append(btn)
        size_block.append(size_row)
        controls.append(size_block)

        copies_block = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        copies_block.append(label('COPIES', 'section'))
        self.copies_value = label('', 'value', xalign=0)
        copies_block.append(self.copies_value)
        controls.append(copies_block)

        origin_block = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        origin_block.append(label('ORIGIN', 'section'))
        self.origin_value = label('', 'value', xalign=0)
        origin_block.append(self.origin_value)
        controls.append(origin_block)
        content.append(controls)
        self.controls_row = controls

        copies_block = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.copies_block = copies_block
        copies_block.append(label('COPIES', 'section'))
        self.copies_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                                                vscrollbar_policy=Gtk.PolicyType.NEVER,
                                                css_classes=['copies-scroll'])
        self.copies_scroll.set_focusable(False)
        self.copies_scroll.set_size_request(-1, 38)
        self.copies_holder = Gtk.Box(spacing=5, valign=Gtk.Align.START)
        self.copies_scroll.set_child(self.copies_holder)
        copies_block.append(self.copies_scroll)
        content.append(copies_block)

        settings_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.settings_toggle = Gtk.Button(label='▸ SETTINGS', css_classes=['settings-toggle'],
                                          halign=Gtk.Align.START, focus_on_click=False)
        self.settings_toggle.connect('clicked', lambda *_: self.toggle_settings())
        settings_wrap.append(self.settings_toggle)
        self.settings_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                                  vscrollbar_policy=Gtk.PolicyType.AUTOMATIC)
        self.settings_scroll.set_focusable(False)
        self.settings_scroll.set_propagate_natural_height(True)
        self.settings_scroll.set_max_content_height(92)
        self.settings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.settings_scroll.set_child(self.settings_box)
        self.settings_scroll.set_visible(False)
        settings_wrap.append(self.settings_scroll)
        content.append(settings_wrap)
        self.settings_wrap = settings_wrap

        self.error_label = label('', 'error', wrap=True, xalign=0)
        self.error_label.set_visible(False)
        content.append(self.error_label)

        actions = Gtk.Box(spacing=7, margin_top=1)
        self.add_btn = Gtk.Button(label='+ Add', css_classes=['action', 'primary'])
        self.add_btn.connect('clicked', lambda *_: self.add_copy())
        actions.append(self.add_btn)
        self.apply_btn = Gtk.Button(label='Apply', css_classes=['action'])
        self.apply_btn.connect('clicked', lambda *_: self.apply_copy())
        actions.append(self.apply_btn)
        self.remove_btn = Gtk.Button(label='Remove', css_classes=['action', 'danger'])
        self.remove_btn.connect('clicked', lambda *_: self.remove_copy())
        actions.append(self.remove_btn)
        self.move_btn = Gtk.Button(label='Move widgets', css_classes=['action'])
        self.move_btn.connect('clicked', lambda *_: self.begin_moving())
        actions.append(self.move_btn)
        content.append(actions)
        self.actions = actions

        self.move_bar = Gtk.Box(spacing=9, margin_top=1)
        self.move_info = label('Drag a card  ·  snaps to 16 px and edges', 'dim', xalign=0)
        self.move_info.set_hexpand(True)
        self.move_bar.append(self.move_info)
        self.done_btn = Gtk.Button(label='Done', css_classes=['action', 'primary'])
        self.done_btn.connect('clicked', lambda *_: self.finish_moving())
        self.move_bar.append(self.done_btn)
        self.move_bar.set_visible(False)
        content.append(self.move_bar)

        self.status_label = label('', 'status', xalign=0)
        self.status_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.status_label.set_visible(False)
        content.append(self.status_label)

        foot = Gtk.Box(spacing=9)
        hint_text = ('↑ ↓ / ← → choose   ·   Tab controls   ·   Enter add   ·   Esc close' if self.overlay
                     else 'Click a widget   ·   Tab controls   ·   Enter add')
        self.base_hint = hint_text
        self.hint = label(hint_text, 'hint', xalign=0)
        self.hint.set_hexpand(True)
        foot.append(self.hint)
        foot.append(label('· live info', 'hint', xalign=1))
        content.append(foot)
        return content

    # ---- state -------------------------------------------------------------
    def refresh(self, scroll=True):
        item = self.model.current()
        index = self.model.index
        moving = self.moving
        for box in (self.controls_row, self.copies_block, self.settings_wrap, self.actions):
            box.set_visible(not moving)
        self.move_bar.set_visible(moving)
        self.stage.set_can_target(moving)
        try:
            self.stage.set_cursor_from_name('grab' if moving else 'default')
        except Exception:
            pass
        self.done_btn.set_sensitive(not self.busy)
        has_copies = bool(self.store.get('copies'))
        self.move_btn.set_sensitive(has_copies and not self.busy and not moving)
        self._tip(self.move_btn,
                  'Drag widgets on the canvas · 16 px snap · Done to lock' if has_copies
                  else 'Add a widget before moving them')
        self.hint.set_text('Drag a card · snaps to 16 px · Done saves and locks' if moving
                           else self.base_hint)
        for n, row in enumerate(self.rows):
            lit = n == index
            button = row['button']
            (button.add_css_class if lit else button.remove_css_class)('lit')
            if row['icon'] is not None:
                row['icon'].set_color(self.accent if lit else design.TEXT)
            if n < len(self.model.items):
                row['item'] = self.model.items[n]
                row['copies'].set_text(row['item']['copies_text'])
        self.request_preview(item)
        self.status_label.set_text(self.status_text)
        self.status_label.set_visible(bool(self.status_text))
        (self.status_label.add_css_class if self.status_error
         else self.status_label.remove_css_class)('error')
        if not item:
            self.title_label.set_text('No widgets')
            self.desc_label.set_text('The widget catalogue is empty.')
            self.copies_value.set_text('0 copies')
            self.origin_value.set_text('—')
            self.error_label.set_visible(False)
            for btn in self.size_buttons.values():
                btn.set_sensitive(False)
                btn.remove_css_class('lit')
            self.rebuild_copies([])
            self.rebuild_settings(None)
            self.settings_scroll.set_visible(False)
            self.settings_toggle.set_label('▸ SETTINGS')
            self.settings_toggle.set_sensitive(False)
            for btn in (self.add_btn, self.apply_btn, self.remove_btn):
                btn.set_sensitive(False)
            self.stage.queue_draw()
            return
        if self.moving:
            self.title_label.set_text('Move widgets')
            self.desc_label.set_text('Drag a card to place it. It snaps to the 16 px grid and to other cards. Click Done to save and lock.')
        else:
            self.title_label.set_text(item['name'])
            desc = item['description'] or ('User widget' if item['origin'] == 'user' else 'Built-in widget')
            self.desc_label.set_text(desc)
        options = self.model.copy_options(item)
        self.copies_value.set_text(wg.copies_text(len(options)) if options else item['copies_text'])
        self.origin_value.set_text('Built-in' if item['origin'] == 'builtin' else 'User')
        self.error_label.set_text(f"Error: {item['error']}" if item['error'] else '')
        self.error_label.set_visible(bool(item['error']) and not self.moving)
        current_size = self.model.size_of(item)
        for name, btn in self.size_buttons.items():
            available = item['valid'] and name in item['sizes']
            btn.set_sensitive(available and not self.busy)
            if available and name == current_size:
                btn.add_css_class('lit')
            else:
                btn.remove_css_class('lit')
        self.rebuild_copies(options)
        self.rebuild_settings(item)
        self.sync_settings_values(item)
        self.settings_toggle.set_label(f"{'▾' if self.settings_open else '▸'} SETTINGS")
        self.settings_toggle.set_sensitive(not self.busy)
        self.settings_scroll.set_visible(self.settings_open)
        copy = self.model.current_copy()
        self.add_btn.set_label('+ Add copy' if options else '+ Add')
        self.add_btn.set_sensitive(item['can_copy'] and not self.busy)
        if not item['can_copy']:
            tip = 'Overlay layers cannot be copied'
        elif item['origin'] == 'user':
            tip = 'Save a copy; user widgets start after approval (phase 5)'
        else:
            tip = 'Add a new copy with this size and these settings (Enter)'
        self._tip(self.add_btn, tip)
        self.apply_btn.set_sensitive(bool(copy) and not self.busy)
        self.remove_btn.set_sensitive(bool(copy) and not self.busy)
        self._tip(self.apply_btn,
                  f"Save and relaunch {copy['id']}" if copy else 'Select a copy to apply changes')
        self._tip(self.remove_btn,
                  f"Close and remove {copy['id']}" if copy else 'Select a copy to remove')
        self.stage.queue_draw()
        if scroll:
            self.scroll_to_row(index)

    def rebuild_copies(self, options):
        sig = tuple((o['id'], o['index'], o['size'], o['running'], o['selected']) for o in options)
        if sig == self.copies_sig:
            return
        self.copies_sig = sig
        while (child := self.copies_holder.get_first_child()) is not None:
            self.copies_holder.remove(child)
        if not options:
            self.copies_holder.append(label('No copies yet — + Add creates the first one.', 'dim'))
            return
        for opt in options:
            mark = '●' if opt['running'] else '○'
            text = f"{mark} Copy {opt['index']} · {opt['size'] or '—'}"
            btn = Gtk.Button(label=text, css_classes=['copy-chip'], focus_on_click=False)
            if opt['selected']:
                btn.add_css_class('lit')
            btn.set_sensitive(not self.busy)
            btn.set_tooltip_text(f"{opt['id']} · {'open' if opt['running'] else 'stopped'}")
            btn.connect('clicked', lambda _b, ident=opt['id']: self.select_copy(ident))
            self.copies_holder.append(btn)

    def rebuild_settings(self, item):
        ident = item['id'] if item else None
        if self.settings_for == ident:
            return
        self.settings_for = ident
        while (child := self.settings_box.get_first_child()) is not None:
            self.settings_box.remove(child)
        self.setting_widgets = []
        defs = item['settings'] if item else []
        if not defs:
            self.settings_box.append(label('No settings for this widget.', 'dim'))
            return
        values = self.model.settings_of(item)
        for spec in defs:
            key = spec.get('key')
            kind = spec.get('type')
            text = spec.get('label') or key
            if kind == 'bool':
                row_box = Gtk.Box(spacing=8)
                name = label(text, 'row-name', xalign=0)
                name.set_hexpand(True)
                row_box.append(name)
                switch = Gtk.Switch(active=bool(values.get(key)), valign=Gtk.Align.CENTER)
                switch.connect('notify::active', self.setting_toggled, key)
                row_box.append(switch)
                self.settings_box.append(row_box)
                self.setting_widgets.append({'spec': spec, 'widget': switch})
            else:
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                col.append(label(text, 'dim'))
                entry = Gtk.Entry(text=values.get(key) or '', hexpand=True)
                entry.connect('changed', self.setting_changed, key)
                col.append(entry)
                self.settings_box.append(col)
                self.setting_widgets.append({'spec': spec, 'widget': entry})

    def sync_settings_values(self, item):
        if not item or not item['settings']:
            return
        values = self.model.settings_of(item)
        self.updating_settings = True
        try:
            for rec in self.setting_widgets:
                spec = rec['spec']
                key = spec.get('key')
                widget = rec['widget']
                if spec.get('type') == 'bool':
                    dl.show_switch(widget, bool(values.get(key)))
                else:
                    value = values.get(key) or ''
                    if widget.get_text() != value:
                        widget.set_text(value)
        finally:
            self.updating_settings = False

    def toggle_settings(self):
        if self.busy or self.moving:
            return
        self.settings_open = not self.settings_open
        self.refresh(scroll=False)

    def setting_toggled(self, switch, _pspec, key):
        if self.updating_settings:
            return
        if self.model.set_setting(key, bool(switch.get_active())):
            self.stage.queue_draw()

    def setting_changed(self, entry, key):
        if self.updating_settings:
            return
        if self.model.set_setting(key, entry.get_text()):
            self.stage.queue_draw()

    def select(self, index):
        if self.busy or self.moving or not self.model.items:
            return
        self.model.select(index)
        self.refresh()

    def step(self, delta):
        if self.busy or self.moving or not self.model.items:
            return
        self.model.move(delta)
        self.refresh()

    def choose_size(self, size):
        if self.busy or self.moving:
            return
        if self.model.set_size(size):
            self.refresh(scroll=False)

    def select_copy(self, copy_id):
        if self.busy or self.moving:
            return
        if self.model.select_copy(copy_id):
            self.refresh(scroll=False)

    # ---- Move widgets ------------------------------------------------------
    def begin_moving(self):
        if self.busy or self.moving or not self.store.get('copies'):
            return
        try:
            self.store = wt.gallery_sync()
        except Exception:
            self.store = wg.load_store()
        self.model.refresh_live(self.st, self.store)
        scene = self.model.start_move()
        if not scene:
            self.status_text = 'No widgets to move — add one first.'
            self.status_error = True
            self.refresh(scroll=False)
            return
        try:
            self.store = wg.save_store(self.model.store)
            self.model.store = self.store
        except Exception:
            pass
        self.moving = True
        self.move_active = None
        self.move_guides = None
        self.move_drag = None
        self.board_tf = None
        self.status_text = ''
        self.status_error = False
        self.refresh(scroll=False)

    def finish_moving(self, sync=False):
        if not self.moving:
            return
        self.model.finish_move()
        try:
            self.store = wg.save_store(self.model.store)
            self.model.store = self.store
        except Exception:
            self.store = wg.sanitize_store(self.model.store)
        self.moving = False
        self.move_active = None
        self.move_guides = None
        self.move_drag = None
        self.board_tf = None
        if sync:
            try:
                ok, message, _ = wt.gallery_move_apply()
            except Exception as exc:
                ok, message = False, f'Move failed: {exc}'
            self.stage.queue_draw()
            self.status_text = message
            self.status_error = not ok
            self.refresh(scroll=False)
        else:
            self.start_action('Saving positions…', wt.gallery_move_apply)

    def move_drag_begin(self, _gesture, start_x, start_y):
        if not self.moving or self.busy or self.model.move_scene is None:
            return
        tf = self.board_tf
        if not tf:
            return
        wx, wy = wg.board_to_world(start_x, start_y, tf)
        hit = None
        for item in reversed(self.model.move_scene['items']):
            x, y = item['position']
            if abs(wx - x) <= item['width'] / 2 and abs(wy - y) <= item['height'] / 2:
                hit = item
                break
        self.move_drag = None
        if hit is None:
            self.move_active = None
            self.move_guides = None
            self.stage.queue_draw()
            return
        self.move_active = hit['id']
        self.move_guides = None
        self.move_drag = {'id': hit['id'],
                          'grab_x': wx - hit['position'][0],
                          'grab_y': wy - hit['position'][1],
                          'center': list(hit['position'])}
        self.model.select_copy(hit['id'])
        self.stage.queue_draw()

    def move_drag_update(self, _gesture, off_x, off_y):
        drag = self.move_drag
        if not self.moving or self.busy or not drag or not self.board_tf:
            return
        scale = max(1e-9, self.board_tf['scale'])
        wx = drag['center'][0] + drag['grab_x'] + off_x / scale
        wy = drag['center'][1] + drag['grab_y'] - off_y / scale
        got = self.model.move_to(drag['id'], wx, wy)
        if not got or not self.model.move_scene:
            return
        self.move_guides = got.get('guides')
        item = next((i for i in self.model.move_scene['items'] if i['id'] == drag['id']), None)
        if item:
            self.status_text = f"{item['name']}  ·  x {got['x']}  ·  y {got['y']}"
            self.status_label.set_text(self.status_text)
            self.status_label.set_visible(True)
            self.status_label.remove_css_class('error')
        self.stage.queue_draw()

    def move_drag_end(self, _gesture, _off_x, _off_y):
        if not self.moving or not self.move_drag:
            self.move_drag = None
            return
        self.move_drag = None
        self.move_guides = None
        if self.model.move_scene:
            self.model.sync_move_store()
            try:
                self.store = wg.save_store(self.model.store)
                self.model.store = self.store
            except Exception:
                pass
        active = None
        if self.model.move_scene:
            active = next((i for i in self.model.move_scene['items']
                           if i['id'] == self.move_active), None)
        if active:
            self.status_text = (f"Saved {active['name']}  ·  "
                                f"x {active['position'][0]}  ·  y {active['position'][1]}")
            self.status_error = False
        self.refresh(scroll=False)

    # ---- actions -----------------------------------------------------------
    def add_copy(self):
        if self.busy or self.moving:
            return
        item = self.model.current()
        if not item or not item['can_copy']:
            return
        values = self.model.add_values(item)
        type_id = item['id']
        self.start_action(f'Adding {item["name"]}…',
                          lambda: wt.gallery_add(type_id, values['size'], values['settings']))

    def apply_copy(self):
        if self.busy or self.moving:
            return
        item = self.model.current()
        copy = self.model.current_copy()
        if not item or not copy:
            return
        values = self.model.add_values(item)
        copy_id = copy['id']
        self.start_action(f'Applying {copy_id}…',
                          lambda: wt.gallery_apply(copy_id, values['size'], values['settings']))

    def remove_copy(self):
        if self.busy or self.moving:
            return
        copy = self.model.current_copy()
        if not copy:
            return
        copy_id = copy['id']
        self.start_action(f'Removing {copy_id}…', lambda: wt.gallery_remove(copy_id))

    def start_action(self, message, work):
        self.busy = True
        self.status_text = message
        self.status_error = False
        self.refresh(scroll=False)

        def worker():
            try:
                result = work()
                if not isinstance(result, tuple):
                    result = (True, str(result), None)
                elif len(result) == 2:
                    result = (result[0], result[1], None)
            except Exception as exc:  # keep the gallery usable on any failure
                result = (False, f'Action failed: {exc}', None)
            GLib.idle_add(self.finish_action, result)
        threading.Thread(target=worker, daemon=True).start()

    def finish_action(self, result):
        ok, message, copy_id = result
        self.busy = False
        try:
            self.store = wt.gallery_sync()
        except Exception:
            self.store = wg.load_store()
        try:
            self.st = dl.state() or self.st
        except Exception:
            pass
        self.model.refresh_live(self.st, self.store)
        self.model.reset_drafts()
        item = self.model.current()
        if item:
            self.preview_cache.pop(item['id'], None)
        if copy_id:
            self.model.select_copy(copy_id)
        self.copies_sig = None
        self.status_text = message
        self.status_error = not ok
        self.refresh(scroll=False)
        return False

    def scroll_to_row(self, index):
        if not (0 <= index < len(self.rows)):
            return
        row = self.rows[index]['button']

        def later():
            ok, rect = row.compute_bounds(self.list_box)
            if not ok:
                return False
            adj = self.list_scroll.get_vadjustment()
            top, bottom = rect.get_y(), rect.get_y() + rect.get_height()
            value, page = adj.get_value(), adj.get_page_size()
            if top < value:
                adj.set_value(top)
            elif bottom > value + page:
                adj.set_value(bottom - page)
            return False
        GLib.idle_add(later)

    # ---- drawing -----------------------------------------------------------
    def draw_stage(self, area, cr, width, height):
        if self.moving:
            self.draw_board(cr, width, height)
        else:
            self.draw_preview(area, cr, width, height)

    def draw_board(self, cr, width, height):
        frame = wg.preview_frame(width, height, margin=8, caption=0)
        fx, fy, fw, fh = frame['x'], frame['y'], frame['width'], frame['height']
        radius = min(design.RADIUS_ITEM, max(6, fw * .03))
        rounded_rect(cr, fx + .5, fy + .5, fw - 1, fh - 1, radius)
        cr.set_source_rgba(*rgba(design.INK, .55))
        cr.fill_preserve()
        cr.set_source_rgba(*rgba(design.BORDER, .9))
        cr.set_line_width(1)
        cr.stroke()
        scene = self.model.move_scene
        self.board_tf = None
        cr.save()
        rounded_rect(cr, fx, fy, fw, fh, radius)
        cr.clip()
        if not scene or not scene.get('items'):
            say(cr, 'No widgets to move', fx + fw / 2, fy + fh / 2, 13, design.MUTED,
                bold=True, align='centre')
            cr.restore()
            return
        tf = wg.board_transform(fw, fh, scene['bounds'], pad=20)
        tf['ox'] += fx
        tf['oy'] += fy
        self.board_tf = tf
        vx0, vy0, vx1, vy1 = scene['view']
        sx0, sy0 = wg.world_to_board(vx0, vy1, tf)
        sx1, sy1 = wg.world_to_board(vx1, vy0, tf)
        cr.save()
        cr.set_dash([4, 4])
        cr.set_source_rgba(*rgba(design.MUTED, .55))
        cr.set_line_width(1)
        cr.rectangle(sx0, sy0, sx1 - sx0, sy1 - sy0)
        cr.stroke()
        cr.restore()
        if sx1 - sx0 > 40:
            say(cr, 'VIEW', sx0 + 4, sy0 + 10, 7.5, design.DIM, bold=True, mono=True, alpha=.8)
        for item in scene['items']:
            self.draw_board_item(cr, item, tf, item['id'] == self.move_active)
        guides = self.move_guides or {}
        cr.set_source_rgba(*rgba(design.LED, .6))
        cr.set_line_width(1)
        if guides.get('v') is not None:
            gx, _ = wg.world_to_board(guides['v'], 0, tf)
            cr.move_to(gx, fy)
            cr.line_to(gx, fy + fh)
            cr.stroke()
        if guides.get('h') is not None:
            _, gy = wg.world_to_board(0, guides['h'], tf)
            cr.move_to(fx, gy)
            cr.line_to(fx + fw, gy)
            cr.stroke()
        cr.restore()

    def draw_board_item(self, cr, item, tf, active):
        x, y = item['position']
        left, top = wg.world_to_board(x - item['width'] / 2, y + item['height'] / 2, tf)
        right, bottom = wg.world_to_board(x + item['width'] / 2, y - item['height'] / 2, tf)
        bw, bh = max(2.0, right - left), max(2.0, bottom - top)
        radius = min(design.RADIUS_ITEM, max(4.0, min(bw, bh) * .12))
        rounded_rect(cr, left, top, bw, bh, radius)
        cr.set_source_rgba(*rgba(design.SURFACE_2 if active else design.SURFACE,
                                .96 if active else .86))
        cr.fill_preserve()
        cr.set_source_rgba(*rgba(self.accent if active else design.BORDER,
                                .95 if active else .85))
        cr.set_line_width(1.6 if active else 1.0)
        cr.stroke()
        if bw < 22 or bh < 12:
            return
        pad = max(4.0, min(9.0, bw * .06))
        fs = max(7.5, min(10.0, bh * .17))
        if dm.has_icon(item.get('icon')) and bw >= 70 and bh >= 26:
            isz = max(10.0, min(18.0, bh * .34))
            dm.draw_icon(cr, item['icon'], left + pad, top + bh / 2 - isz / 2, isz, isz,
                         self.accent if active else design.MUTED, alpha=.95)
            tx = left + pad + isz + 5
        else:
            tx = left + pad
        tw = right - pad - tx
        if tw > 16:
            use_font(cr, fs, True, False)
            name = fitted(cr, item.get('name') or item['id'], tw)
            cr.set_source_rgba(*rgba(design.TEXT if active else design.MUTED, 1.0))
            cr.move_to(tx, top + pad + fs * .82)
            cr.show_text(name)
        if active and bh >= 42 and tw > 16:
            sfs = max(7.0, fs * .82)
            use_font(cr, sfs, False, True)
            cr.set_source_rgba(*rgba(design.LED, .95))
            cr.move_to(tx, top + pad + fs * 1.9)
            cr.show_text(fitted(cr, f'{x}  ·  {y}', tw))

    def draw_preview(self, _area, cr, width, height):
        frame = wg.preview_frame(width, height)
        fx, fy = frame['x'], frame['y']
        fw, fh = frame['width'], frame['height']
        radius = min(design.RADIUS_ITEM, max(6, fw * .04))
        rounded_rect(cr, fx + .5, fy + .5, fw - 1, fh - 1, radius)
        cr.set_source_rgba(*rgba(design.INK, .55))
        cr.fill_preserve()
        cr.set_source_rgba(*rgba(design.BORDER, .9))
        cr.set_line_width(1)
        cr.stroke()

        item = self.model.current()
        layout = self.model.preview(fw, fh, pad=wg.PREVIEW_PAD)
        caption = wg.dimensions_text(layout)
        if item and layout.get('error'):
            cr.save()
            rounded_rect(cr, fx, fy, fw, fh, radius)
            cr.clip()
            icon_size = min(40, max(24, fw * .12))
            dm.draw_icon(cr, item['icon'], fx + (fw - icon_size) / 2, fy + fh * .28 - icon_size / 2,
                         icon_size, icon_size, design.MUTED, alpha=.7)
            say(cr, 'No preview', fx + fw / 2, fy + fh * .44, max(11, min(15, fw * .03)),
                design.MUTED, bold=True, align='centre')
            use_font(cr, max(9, min(12, fw * .024)), False, False)
            lines = wrap_lines(cr, layout['error'] or 'Preview unavailable',
                               max(80, fw - 48), max_lines=3)
            y = fy + fh * .54
            for line in lines:
                say(cr, line, fx + fw / 2, y, max(9, min(12, fw * .024)), design.DIM,
                    align='centre', max_width=max(80, fw - 32))
                y += 16
            cr.restore()
            caption = 'No preview'
        elif item:
            cr.save()
            rounded_rect(cr, fx, fy, fw, fh, radius)
            cr.clip()
            self.draw_card(cr, item, layout, fx, fy, self.preview_info(item))
            cr.restore()

        cap_size = max(9, min(11.5, 10.5))
        say(cr, caption, frame['caption_x'], frame['caption_y'], cap_size, design.MUTED, mono=True)
        say(cr, 'LIVE INFO', frame['caption_x'] + frame['width'], frame['caption_y'],
            cap_size, design.DIM, mono=True, align='right')

    def draw_card(self, cr, item, layout, fx, fy, info=None):
        w, h = layout['intrinsic_w'], layout['intrinsic_h']
        scale = layout['scale']
        x = fx + layout['x']
        y = fy + layout['y']
        accent = self.accent
        radius = min(design.RADIUS_CARD, max(8.0, w * .055))

        cr.save()
        cr.translate(x, y)
        cr.scale(scale, scale)
        # card shadow and body
        rounded_rect(cr, 1.5 / scale, 5 / scale, w - 3 / scale, h - 6 / scale, radius)
        cr.set_source_rgba(0, 0, 0, .32)
        cr.fill()
        rounded_rect(cr, 0, 0, w, h, radius)
        grad = cairo.LinearGradient(0, 0, w, h)
        grad.add_color_stop_rgb(0, *rgba(design.SURFACE_2)[:3])
        grad.add_color_stop_rgb(1, *rgba(design.SURFACE)[:3])
        cr.set_source(grad)
        cr.fill_preserve()
        cr.set_source_rgba(*rgba(design.BORDER, .95))
        cr.set_line_width(max(1.0, 1.0 / scale))
        cr.stroke()
        cr.save()
        rounded_rect(cr, 0, 0, w, h, radius)
        cr.clip()

        pad = max(12.0, w * .058)
        top = max(11.0, h * .065)
        tiny = max(6.5, min(11.0, w * .026))
        title_fs = max(12.0, min(28.0, w * .062))
        body_fs = max(8.0, min(13.0, w * .031))

        # brand row
        dot_r = max(1.6, tiny * .28)
        cr.set_source_rgba(*rgba(accent, .95))
        cr.arc(pad + dot_r, top + tiny * .62, dot_r, 0, 6.2832)
        cr.fill()
        brand_x = pad + dot_r * 2 + max(4, tiny * .55)
        say(cr, f"AWM / {item['id'].upper()}", brand_x, top + tiny, tiny, design.LED,
            bold=True, mono=True, max_width=w - pad - brand_x - tiny * 4)
        say(cr, item['badge'].upper(), w - pad, top + tiny, tiny, design.MUTED,
            bold=True, mono=True, align='right')

        # title
        title_y = top + tiny + title_fs * 1.02 + 4
        say(cr, item['name'], pad, title_y, title_fs, design.TEXT, bold=True,
            max_width=w - 2 * pad)

        # divider
        rule_y = title_y + max(8.0, title_fs * .38)
        cr.set_source_rgba(*rgba(design.BORDER_SOFT, .95))
        cr.rectangle(pad, rule_y, w - 2 * pad, max(.8, 1 / scale))
        cr.fill()

        foot_pad = max(9.0, h * .055)
        foot_y = h - foot_pad
        body_top = rule_y + max(8.0, h * .028)
        body_bottom = foot_y - max(14.0, tiny * 2.0)
        bw = w - 2 * pad
        bh = body_bottom - body_top

        info = info or {}
        value = info.get('value')
        lines = info.get('lines') or []
        note = info.get('note')
        desc = item['description']
        if bw >= 250 and bh >= 72:
            tile = max(44.0, min(bw * .28, bh * .72))
            self.draw_icon_tile(cr, item['icon'], pad, body_top, tile, accent, scale)
            tx = pad + tile + max(12.0, w * .038)
            tw = w - pad - tx
            if tw > 40:
                y = body_top
                if value:
                    vfs = max(14.0, min(34.0, bh * .30))
                    say(cr, value, tx, y + vfs * .86, vfs, design.LED_SOFT, bold=True, mono=True,
                        max_width=tw)
                    y += vfs * 1.20
                use_font(cr, body_fs)
                reserve = body_fs * 1.5 if note else 0.0
                room = max(body_fs * 1.2, body_bottom - y - reserve)
                shown = lines[:max(0, min(4, int(room // (body_fs * 1.45))))]
                if shown:
                    for line in shown:
                        say(cr, fitted(cr, line, tw), tx, y + body_fs, body_fs, design.MUTED,
                            max_width=tw)
                        y += body_fs * 1.45
                elif desc:
                    for line in wrap_lines(cr, desc, tw, max_lines=max(1, min(3, int(room // (body_fs * 1.5))))):
                        say(cr, line, tx, y + body_fs, body_fs, design.MUTED, max_width=tw)
                        y += body_fs * 1.45
                if note and y + body_fs * 1.1 <= body_bottom:
                    nfs = max(7.5, body_fs * .88)
                    use_font(cr, nfs)
                    say(cr, fitted(cr, note, tw), tx, y + nfs, nfs, design.DIM, max_width=tw)
        elif bh > 8:
            tile = max(24.0, min(bh, 42.0, bw * .26))
            self.draw_icon_tile(cr, item['icon'], pad, body_top + max(0, (bh - tile) / 2), tile, accent, scale)
            tx = pad + tile + max(8.0, w * .035)
            tw = w - pad - tx
            if tw > 24:
                cfs = max(10.0, body_fs * 1.05)
                text = value or (lines[0] if lines else desc)
                second = lines[0] if value and lines else ''
                sfs = max(8.0, body_fs * .86)
                gap = sfs * 1.25 if second else 0.0
                ty = body_top + max(0.0, (bh - cfs - gap) / 2)
                if text:
                    use_font(cr, cfs, bool(value), bool(value))
                    say(cr, fitted(cr, text, tw), tx, ty + cfs * .85, cfs,
                        design.TEXT if value else design.MUTED, bold=bool(value), mono=bool(value),
                        max_width=tw)
                if second:
                    use_font(cr, sfs)
                    say(cr, fitted(cr, second, tw), tx, ty + cfs + gap, sfs, design.MUTED,
                        max_width=tw)

        # footer
        cr.set_source_rgba(*rgba(design.BORDER_SOFT, .95))
        cr.rectangle(pad, foot_y - tiny * 1.95, w - 2 * pad, max(.8, 1 / scale))
        cr.fill()
        size = layout.get('size') or ''
        left = f"{item['badge'].upper()}  ·  {item['kind'].upper()}"
        right = f"{size.upper()}  ·  {w}×{h}" if size else f'{w}×{h}'
        say(cr, left, pad, foot_y - tiny * .25, tiny, design.DIM, bold=True, mono=True,
            max_width=(w - 2 * pad) * .55)
        say(cr, right, w - pad, foot_y - tiny * .25, tiny, design.MUTED, bold=True, mono=True,
            align='right', max_width=(w - 2 * pad) * .45)
        cr.restore()
        cr.restore()

    def draw_icon_tile(self, cr, symbol, x, y, size, accent, scale):
        rounded_rect(cr, x, y, size, size, min(design.RADIUS_ITEM, size * .22))
        cr.set_source_rgba(*rgba(accent, .085))
        cr.fill_preserve()
        cr.set_source_rgba(*rgba(accent, .30))
        cr.set_line_width(max(1.0, 1.0 / scale))
        cr.stroke()
        inset = size * .20
        if not dm.draw_icon(cr, symbol, x + inset, y + inset, size - 2 * inset, size - 2 * inset,
                            accent, alpha=.95, glow=True):
            say(cr, (symbol or '?')[:1].upper(), x + size / 2, y + size / 2 + size * .18,
                size * .42, accent, bold=True, align='centre')

class Gallery:
    """The awm-gallery overlay layer: a dimmed full-screen window around a GalleryPanel."""

    def __init__(self):
        GLib.set_prgname('awm-gallery')
        Gtk.init()
        if not LS.is_supported():
            sys.exit('AsciiWm gallery needs gtk4-layer-shell')
        lang.follow(watch=False)
        self.loop = GLib.MainLoop()
        self.focused = False
        wide, high = dl.viewport(dl.state() or {})
        self.view = GalleryPanel(overlay=True, on_close=self.quit)
        self.panel = self.view.panel

        self.win = Gtk.Window(title='AsciiWm · Widget gallery', decorated=False, resizable=False)
        LS.init_for_window(self.win)
        LS.set_namespace(self.win, 'awm-gallery')
        LS.set_layer(self.win, LS.Layer.OVERLAY)
        LS.set_exclusive_zone(self.win, -1)
        LS.set_keyboard_mode(self.win, LS.KeyboardMode.ON_DEMAND)
        self.win.set_default_size(int(wide), int(high))
        for edge in (LS.Edge.TOP, LS.Edge.BOTTOM, LS.Edge.LEFT, LS.Edge.RIGHT):
            LS.set_anchor(self.win, edge, True)
            LS.set_margin(self.win, edge, 0)
        self.style = Gtk.CssProvider()
        self.style.load_from_string(gallery_css(self.view.scale))
        Gtk.StyleContext.add_provider_for_display(self.win.get_display(), self.style,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

        self.root = Gtk.Overlay()
        self.root.add_css_class('gallery')
        self.backdrop = Gtk.Box(hexpand=True, vexpand=True, css_classes=['gal-backdrop'])
        self.root.set_child(self.backdrop)
        self.root.add_overlay(self.panel)
        self.win.set_child(self.root)

        click = Gtk.GestureClick(button=1)
        click.connect('pressed', self.pressed)
        self.root.add_controller(click)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', self.key)
        self.win.add_controller(keys)
        self.win.connect('close-request', self.close_request)
        self.win.connect('notify::is-active', self.focus_changed)
        atexit.register(lambda: dl.clear_pid('gallery') if dl.read_pid('gallery') == os.getpid() else None)

    def pressed(self, gesture, n, x, y):
        if n != 1:
            return
        ok, bounds = self.panel.compute_bounds(self.root)
        if ok:
            left, top = bounds.get_x(), bounds.get_y()
            if (left <= x <= left + bounds.get_width()
                    and top <= y <= top + bounds.get_height()):
                return
        if self.view.moving:
            self.view.finish_moving(sync=True)
            return
        self.quit()

    def key(self, _controller, val, _code, state):
        view = self.view
        if val == Gdk.KEY_Escape:
            if view.moving:
                view.finish_moving(sync=True)
            else:
                self.quit()
            return True
        if state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK |
                    Gdk.ModifierType.SUPER_MASK):
            return False
        focus = self.win.get_focus()
        if isinstance(focus, (Gtk.Entry, Gtk.TextView, Gtk.SpinButton, Gtk.Switch)):
            return False
        if val in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if view.moving:
                if not view.busy:
                    view.finish_moving()
                return True
            if not view.busy and not isinstance(focus, Gtk.Button):
                view.add_copy()
                return True
            return False
        if view.busy:
            return True
        if val in (Gdk.KEY_Up, Gdk.KEY_Left):
            view.step(-1)
            return True
        if val in (Gdk.KEY_Down, Gdk.KEY_Right):
            view.step(1)
            return True
        if val == Gdk.KEY_Home:
            view.select(0)
            return True
        if val == Gdk.KEY_End:
            view.select(len(view.model.items) - 1)
            return True
        if val == Gdk.KEY_Page_Up:
            view.step(-5)
            return True
        if val == Gdk.KEY_Page_Down:
            view.step(5)
            return True
        return False

    def focus_changed(self, *_):
        if self.win.is_active():
            self.focused = True
        elif self.focused:
            self.quit()

    def close_request(self, *_):
        self.quit()
        return False

    def quit(self, *_):
        if self.view.moving:
            self.view.finish_moving(sync=True)
        self.loop.quit()
        return False

    def run(self):
        try:
            from gi.repository import GLibUnix
            watch = GLibUnix.signal_add
        except (ImportError, AttributeError):
            watch = GLib.unix_signal_add
        watch(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self.quit)
        self.win.present()
        self.loop.run()
        self.win.destroy()
        display = Gdk.Display.get_default()
        if display is not None:
            display.flush()


if __name__ == '__main__':
    sock = dl.ipc_socket()
    if not sock or dl.display_name() != os.environ.get('WAYLAND_DISPLAY'):
        sys.exit('Start Widget Gallery inside AsciiWm')
    os.environ.setdefault('GTK_A11Y', 'none')
    os.environ.setdefault('GSK_RENDERER', 'cairo')
    with dl.widget_pid_path('gallery').with_suffix('.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit(0)
        dl.write_pid('gallery', os.getpid())
        try:
            Gallery().run()
        finally:
            if dl.read_pid('gallery') == os.getpid():
                dl.clear_pid('gallery')
