#!/usr/bin/python3
"""Pure model for the AsciiWm widget gallery (no GTK, no display).

The gallery layer (widgets/gallery.py) only draws and handles input. This
module owns the catalogue rows, copy counts, selection and size choices, the
settings of each copy, the persistent ``widgets.json`` store and the bounded
preview geometry, so all of it can be tested with plain Python.
"""
from __future__ import annotations

import math
from pathlib import Path

import awmlib as dl
import widget_catalog as wc

SIZE_ORDER = ('small', 'medium', 'large')
SIZE_LABELS = {'small': 'Small', 'medium': 'Medium', 'large': 'Large'}
DEFAULT_SIZE = 'medium'
DEFAULT_HEIGHT_RATIO = 0.56
MIN_AUTO_HEIGHT = 96
PREVIEW_PAD = 12
SNAP_STEP = 16
SNAP_DISTANCE = 16
MOVE_PAD = 48
ORIGIN_BADGES = {'builtin': 'built-in', 'user': 'user'}
STORE_NAME = 'widgets.json'
STORE_VERSION = 1
# Layer-shell widgets (minimap, jump, mission, settings) are single overlays.
NON_COPY = frozenset({'map', 'jump', 'mission', 'settings'})


def badge_for(origin):
    return ORIGIN_BADGES.get(origin, 'user')


def copies_text(count):
    count = max(0, int(count or 0))
    return '1 copy' if count == 1 else f'{count} copies'


def app_matches_type(app_id, ident):
    """True for awm-<ident> and its numbered copies awm-<ident>-<n>."""
    app = str(app_id or '')
    base = f'awm-{ident}'
    if app == base:
        return True
    if not app.startswith(base + '-'):
        return False
    return app[len(base) + 1:].isdigit()


def copies_for(ident, st=None):
    """Number of live copies of a widget in a compositor state snapshot."""
    if not ident or not isinstance(st, dict):
        return 0
    count = 0
    layers = st.get('layers') or []
    if isinstance(layers, (list, tuple, set)) and f'awm-{ident}' in layers:
        count += 1
    for group in ('windows', 'pinned'):
        rows = st.get(group) or []
        if isinstance(rows, list):
            count += sum(1 for w in rows
                         if isinstance(w, dict) and app_matches_type(w.get('app_id'), ident))
    return count


# ---- persistent copies (widgets.json) -------------------------------------

def default_store():
    return {'version': STORE_VERSION, 'order': [], 'copies': [], 'moving': False}


def store_path():
    return dl.awm_state() / STORE_NAME


def _clean_text(value, limit=200):
    text = str(value)
    text = ''.join(ch for ch in text if ord(ch) >= 32 and ord(ch) != 127)
    return text[:limit]


def _clean_position(value):
    if isinstance(value, (list, tuple)) and len(value) == 2:
        if all(isinstance(v, (int, float)) and not isinstance(v, bool)
               and math.isfinite(v) for v in value):
            return [round(value[0]), round(value[1])]
    return None


def _clean_settings_generic(raw):
    if not isinstance(raw, dict):
        return {}
    out = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not key or len(key) > 32:
            continue
        if not wc.SETTING_KEY_RE.match(key):
            continue
        if type(value) is bool:
            out[key] = value
        elif isinstance(value, str):
            out[key] = _clean_text(value)
    return out


def _clean_copy(raw):
    if not isinstance(raw, dict):
        return None
    ident = raw.get('id')
    if not isinstance(ident, str) or not ident or len(ident) > 80:
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in ident):
        return None
    type_id = raw.get('type')
    if not isinstance(type_id, str) or not type_id or len(type_id) > 64:
        return None
    if not wc.ID_RE.match(type_id):
        return None
    size = raw.get('size')
    if size not in SIZE_ORDER:
        size = DEFAULT_SIZE
    return {
        'id': ident,
        'type': type_id,
        'size': size,
        'position': _clean_position(raw.get('position')),
        'settings': _clean_settings_generic(raw.get('settings')),
    }


def sanitize_store(raw):
    """Return a valid store from untrusted JSON."""
    store = default_store()
    if not isinstance(raw, dict):
        return store
    seen = set()
    for item in raw.get('copies') or []:
        copy = _clean_copy(item)
        if not copy or copy['id'] in seen:
            continue
        seen.add(copy['id'])
        store['copies'].append(copy)
    order = []
    for ident in raw.get('order') or []:
        if isinstance(ident, str) and ident in seen and ident not in order:
            order.append(ident)
    for copy in store['copies']:
        if copy['id'] not in order:
            order.append(copy['id'])
    store['order'] = order
    store['moving'] = raw.get('moving') is True
    return store


def load_store(path=None):
    """Load widgets.json; a corrupt file is set aside and the store is empty."""
    path = Path(path) if path is not None else store_path()
    raw = dl.read_json(path, None)
    if raw is None:
        if path.exists():
            dl.set_aside(path)
        return default_store()
    return sanitize_store(raw)


def save_store(store, path=None):
    """Atomically save widgets.json and return its sanitized form."""
    clean = sanitize_store(store)
    path = Path(path) if path is not None else store_path()
    dl.write_json(path, clean)
    return clean


def copy_by_id(store, copy_id):
    for copy in (store or {}).get('copies', []):
        if copy.get('id') == copy_id:
            return copy
    return None


def copies_of_type(store, type_id):
    by_id = {c['id']: c for c in (store or {}).get('copies', []) if isinstance(c, dict)}
    out = []
    for ident in (store or {}).get('order', []):
        copy = by_id.get(ident)
        if copy and copy.get('type') == type_id:
            out.append(copy)
    return out


def next_copy_id(type_id, copies):
    """Next stable awm-<type>-<n> id; existing copies keep their numbers."""
    base = f'awm-{type_id}'
    existing = {c.get('id') for c in copies or [] if isinstance(c, dict)}
    highest = 0
    if base in existing:
        highest = 1
    prefix = base + '-'
    for ident in existing:
        if isinstance(ident, str) and ident.startswith(prefix):
            tail = ident[len(prefix):]
            if tail.isdigit():
                highest = max(highest, int(tail))
    n = highest + 1
    while f'{base}-{n}' in existing:
        n += 1
    return f'{base}-{n}'


def manifest_of(item):
    had = (item or {}).get('entry') if isinstance(item, dict) else None
    manifest = had.get('manifest') if isinstance(had, dict) else None
    return manifest if isinstance(manifest, dict) else {}


def size_names(manifest):
    """Supported sizes of a manifest, in Small/Medium/Large order."""
    sizes = (manifest or {}).get('sizes') if isinstance(manifest, dict) else None
    if not isinstance(sizes, dict):
        return ()
    return tuple(name for name in SIZE_ORDER if name in sizes)


def valid_size(manifest, size):
    names = size_names(manifest)
    if names:
        if size in names:
            return size
        return DEFAULT_SIZE if DEFAULT_SIZE in names else names[0]
    return size if size in SIZE_ORDER else DEFAULT_SIZE


def settings_defaults(manifest):
    defs = (manifest or {}).get('settings') if isinstance(manifest, dict) else None
    out = {}
    for spec in defs or []:
        if not isinstance(spec, dict) or 'key' not in spec:
            continue
        kind = spec.get('type')
        default = spec.get('default', False if kind == 'bool' else '')
        out[spec['key']] = default if kind == 'bool' else _clean_text(default)
    return out


def clean_settings(manifest, raw):
    """Keep declared settings with their types, filling missing defaults."""
    raw = raw if isinstance(raw, dict) else {}
    defs = (manifest or {}).get('settings') if isinstance(manifest, dict) else None
    out = {}
    for spec in defs or []:
        if not isinstance(spec, dict):
            continue
        key, kind = spec.get('key'), spec.get('type')
        default = spec.get('default', False if kind == 'bool' else '')
        value = raw.get(key, default)
        if kind == 'bool':
            out[key] = value if type(value) is bool else bool(default)
        else:
            if not isinstance(value, str):
                value = default if isinstance(default, str) else ''
            out[key] = _clean_text(value)
    return out


def add_copy(store, type_id, size=None, settings=None, manifest=None, position=None):
    """Append a new copy record with a stable id; returns the record."""
    clean = sanitize_store(store)
    ident = next_copy_id(type_id, clean['copies'])
    record = {
        'id': ident,
        'type': type_id,
        'size': valid_size(manifest, size),
        'position': _clean_position(position),
        'settings': clean_settings(manifest, settings) if manifest is not None
        else _clean_settings_generic(settings),
    }
    clean['copies'].append(record)
    clean['order'].append(ident)
    store.clear()
    store.update(clean)
    return record


def update_copy(store, copy_id, *, size=None, settings=None, position=None, manifest=None):
    """Change one copy; size must be offered by its manifest. Returns the copy or None."""
    copy = copy_by_id(store, copy_id)
    if copy is None:
        return None
    if size is not None:
        names = size_names(manifest)
        if names and size not in names:
            return None
        if not names and size not in SIZE_ORDER:
            return None
        copy['size'] = size
    if settings is not None:
        copy['settings'] = clean_settings(manifest, settings) if manifest is not None \
            else _clean_settings_generic(settings)
    if position is not None:
        copy['position'] = _clean_position(position)
    return copy


def remove_copy(store, copy_id):
    """Drop a copy from the store; returns the removed record or None."""
    copy = copy_by_id(store, copy_id)
    if copy is None:
        return None
    store['copies'] = [c for c in store.get('copies', []) if c.get('id') != copy_id]
    store['order'] = [i for i in store.get('order', []) if i != copy_id]
    return copy


def copy_running(copy_id, st=None):
    live = st if isinstance(st, dict) else (dl.state() or {})
    for w in live.get('windows', []) + live.get('pinned', []):
        if isinstance(w, dict) and (w.get('app_id') or '') == copy_id:
            return True
    return False


def remember_copy_position(copy_id, x, y, path=None):
    """Save a copy's latest canvas place when its window closes or moves."""
    at = _clean_position([x, y])
    if not at:
        return False
    store = load_store(path)
    copy = copy_by_id(store, copy_id)
    if copy is None or copy.get('position') == at:
        return False
    copy['position'] = at
    save_store(store, path)
    return True


def sync_store_positions(store, st):
    """Copy live window positions into the store; returns True when it changed."""
    live = {}
    for group in ('windows', 'pinned'):
        for w in (st or {}).get(group, []) or []:
            if isinstance(w, dict) and w.get('app_id') and w.get('position'):
                at = _clean_position(w.get('position'))
                if at:
                    live[w['app_id']] = at
    changed = False
    for copy in store.get('copies', []):
        at = live.get(copy.get('id'))
        if at and copy.get('position') != at:
            copy['position'] = at
            changed = True
    return changed


def _infer_size(window_size):
    if isinstance(window_size, (list, tuple)) and window_size and window_size[0] <= 208:
        return 'small'
    return DEFAULT_SIZE


def adopt_live(store, st, known_types=None):
    """Add a saved copy for each live awm widget window not in the store yet."""
    known = list(known_types) if known_types is not None else [
        n for n in dl.WIDGET_NAMES if n not in NON_COPY]
    known = [n for n in known if n and n not in NON_COPY]
    have = {c.get('id') for c in store.get('copies', [])}
    changed = False
    for group in ('windows', 'pinned'):
        for w in (st or {}).get(group, []) or []:
            if not isinstance(w, dict):
                continue
            app = w.get('app_id') or ''
            if not app.startswith('awm-') or app in have:
                continue
            rest = app[4:]
            type_id = rest if rest in known else ''
            if not type_id:
                head, _, tail = rest.rpartition('-')
                if tail.isdigit() and head in known:
                    type_id = head
            if not type_id:
                continue
            copy = {
                'id': app,
                'type': type_id,
                'size': _infer_size(w.get('size')),
                'position': _clean_position(w.get('position')),
                'settings': {},
            }
            store['copies'].append(copy)
            store['order'].append(app)
            have.add(app)
            changed = True
    return changed


# ---- preview geometry ------------------------------------------------------

def intrinsic_size(manifest, size):
    """(width, height) of a card at this size; missing heights use a stable fallback."""
    sizes = (manifest or {}).get('sizes') if isinstance(manifest, dict) else None
    if not isinstance(sizes, dict):
        return None
    spec = sizes.get(size)
    if not isinstance(spec, dict):
        return None
    width = spec.get('width')
    height = spec.get('height')
    if type(width) is not int or width <= 0:
        return None
    if type(height) is not int or height <= 0:
        height = max(MIN_AUTO_HEIGHT, round(width * DEFAULT_HEIGHT_RATIO))
    return width, height


def fit_preview(width, height, frame_w, frame_h, pad=PREVIEW_PAD):
    """Fit a card inside a frame, centred and never larger than its real size."""
    width, height = max(1, int(width)), max(1, int(height))
    frame_w, frame_h = max(1, float(frame_w)), max(1, float(frame_h))
    pad = max(0.0, min(float(pad), frame_w / 2 - .5, frame_h / 2 - .5))
    inner_w, inner_h = max(1.0, frame_w - 2 * pad), max(1.0, frame_h - 2 * pad)
    scale = min(1.0, inner_w / width, inner_h / height)
    shown_w, shown_h = width * scale, height * scale
    return {
        'intrinsic_w': width, 'intrinsic_h': height,
        'frame_w': frame_w, 'frame_h': frame_h,
        'scale': scale, 'shown_w': shown_w, 'shown_h': shown_h,
        'x': (frame_w - shown_w) / 2, 'y': (frame_h - shown_h) / 2,
    }


def _error_layout(message, frame_w, frame_h):
    frame_w, frame_h = max(1, float(frame_w)), max(1, float(frame_h))
    return {'error': message, 'size': None, 'intrinsic_w': 0, 'intrinsic_h': 0,
            'frame_w': frame_w, 'frame_h': frame_h, 'scale': 0.0,
            'shown_w': 0.0, 'shown_h': 0.0, 'x': 0.0, 'y': 0.0}


def preview_layout(manifest, size, frame_w, frame_h, pad=PREVIEW_PAD):
    dimensions = intrinsic_size(manifest, size)
    if not dimensions:
        return _error_layout('No preview available', frame_w, frame_h)
    out = fit_preview(dimensions[0], dimensions[1], frame_w, frame_h, pad=pad)
    out.update(error=None, size=size)
    return out


def preview_frame(area_w, area_h, margin=14, caption=30):
    """The bounded frame inside a drawing area, with room for a caption below."""
    area_w, area_h = max(1.0, float(area_w)), max(1.0, float(area_h))
    margin = max(0.0, min(float(margin), area_w / 4, area_h / 4))
    caption = max(0.0, min(float(caption), area_h / 3))
    width = max(1.0, area_w - 2 * margin)
    height = max(1.0, area_h - 2 * margin - caption)
    return {'x': margin, 'y': margin, 'width': width, 'height': height,
            'caption_x': margin, 'caption_y': margin + height + caption * .62}


def list_item(entry, st=None, store=None):
    entry = entry if isinstance(entry, dict) else {}
    manifest = entry.get('manifest') if isinstance(entry.get('manifest'), dict) else {}
    ident = entry.get('id') or manifest.get('id') or 'widget'
    origin = entry.get('origin') if entry.get('origin') in ORIGIN_BADGES else 'user'
    error = entry.get('error')
    copies = copies_for(ident, st)
    if store is not None and ident not in NON_COPY:
        stored = copies_of_type(store, ident)
        if stored:
            copies = len(stored)
    return {
        'id': ident,
        'name': manifest.get('name') or ident,
        'description': manifest.get('description') or '',
        'icon': manifest.get('icon') or 'widgets',
        'kind': manifest.get('kind') or 'card',
        'origin': origin,
        'badge': badge_for(origin),
        'sizes': size_names(manifest),
        'copies': copies,
        'copies_text': copies_text(copies),
        'settings': list(manifest.get('settings') or []),
        'error': str(error) if error else None,
        'valid': not error,
        'can_copy': not error and ident not in NON_COPY,
        'entry': entry,
    }


def summary_text(items):
    items = list(items or [])
    built = sum(1 for item in items if item.get('origin') == 'builtin')
    user = sum(1 for item in items if item.get('origin') == 'user')
    if user:
        return f'{len(items)} widgets · {built} built-in · {user} user'
    return f'{len(items)} widgets · {built} built-in'


def dimensions_text(layout):
    if not layout or layout.get('error'):
        return 'No preview'
    return f"{layout['intrinsic_w']} × {layout['intrinsic_h']} px  ·  {round(layout['scale'] * 100)}%"


# ---- Move widgets (phase 4) -----------------------------------------------

def canvas_rect(st):
    """Visible canvas area in world coords (Y-up): (x0, y0, x1, y1)."""
    cx, cy = dl.camera(st)
    z = max(0.001, dl.zoom(st))
    vw, vh = dl.viewport(st)
    hw, hh = vw / (2 * z), vh / (2 * z)
    return (cx - hw, cy - hh, cx + hw, cy + hh)


def copy_frame_size(copy, manifest=None, live=None):
    """Frame size (w, h) of a copy: live window, else its manifest size choice."""
    if isinstance(live, dict):
        size = live.get('size')
        if (isinstance(size, (list, tuple)) and len(size) == 2
                and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                        and math.isfinite(v) and v > 0 for v in size)):
            return int(round(size[0])), int(round(size[1]))
    dims = intrinsic_size(manifest or {}, (copy or {}).get('size') or DEFAULT_SIZE)
    if dims:
        return int(dims[0]), int(dims[1])
    fallback = dl.WIDGET_SIZES.get((copy or {}).get('type'), (320, 320))
    return int(fallback[0]), int(fallback[1])


def fallback_position(index, total, width, height, view):
    """Stable place near the middle of the view for a copy without a saved position."""
    x0, y0, x1, y1 = view
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    shift = (index - (max(1, total) - 1) / 2) * 32
    x, y = cx + shift, cy - shift * .6
    if x1 - x0 >= width:
        x = min(x1 - width / 2, max(x0 + width / 2, x))
    else:
        x = cx
    if y1 - y0 >= height:
        y = min(y1 - height / 2, max(y0 + height / 2, y))
    else:
        y = cy
    return int(round(x)), int(round(y))


def move_scene(store, st, manifest_for=None):
    """Board items for Move widgets: frame rects in canvas coords + world bounds."""
    view = canvas_rect(st)
    live = {}
    for group in ('windows', 'pinned'):
        for w in (st or {}).get(group, []) or []:
            if isinstance(w, dict) and w.get('app_id'):
                live[w['app_id']] = w
    copies = [c for c in (store or {}).get('copies', []) or []
              if isinstance(c, dict) and c.get('id')]
    items = []
    for index, copy in enumerate(copies):
        type_id = copy.get('type') or ''
        manifest = manifest_for(type_id) if callable(manifest_for) else {}
        manifest = manifest if isinstance(manifest, dict) else {}
        win = live.get(copy['id'])
        width, height = copy_frame_size(copy, manifest, win)
        at = _clean_position(win.get('position')) if win else None
        at = at or _clean_position(copy.get('position'))
        if at is None:
            at = fallback_position(index, len(copies), width, height, view)
        items.append({
            'id': copy['id'], 'type': type_id,
            'size': copy.get('size') or DEFAULT_SIZE,
            'name': manifest.get('name') or type_id or copy['id'],
            'icon': manifest.get('icon') or 'widgets',
            'running': win is not None,
            'width': int(width), 'height': int(height),
            'position': [int(at[0]), int(at[1])],
        })
    x0, y0, x1, y1 = view
    for item in items:
        x, y = item['position']
        w, h = item['width'], item['height']
        x0, x1 = min(x0, x - w / 2), max(x1, x + w / 2)
        y0, y1 = min(y0, y - h / 2), max(y1, y + h / 2)
    bounds = (x0 - MOVE_PAD, y0 - MOVE_PAD, x1 + MOVE_PAD, y1 + MOVE_PAD)
    return {'view': view, 'bounds': bounds, 'items': items}


def board_transform(area_w, area_h, bounds, pad=12):
    """Fit world bounds (Y-up) into a screen area (Y-down) for the move board."""
    bx0, by0, bx1, by1 = bounds
    bw, bh = max(1.0, bx1 - bx0), max(1.0, by1 - by0)
    aw, ah = max(1.0, float(area_w)), max(1.0, float(area_h))
    pad = max(0.0, min(float(pad), aw / 4, ah / 4))
    scale = max(1e-9, min((aw - 2 * pad) / bw, (ah - 2 * pad) / bh))
    return {'scale': scale, 'ox': aw / 2 - (bx0 + bx1) / 2 * scale,
            'oy': ah / 2 + (by0 + by1) / 2 * scale,
            'width': aw, 'height': ah, 'bounds': bounds}


def world_to_board(x, y, tf):
    """World point (Y-up) to board pixels (Y-down)."""
    return tf['ox'] + x * tf['scale'], tf['oy'] - y * tf['scale']


def board_to_world(sx, sy, tf):
    """Board pixels (Y-down) to world point (Y-up)."""
    scale = max(1e-9, tf['scale'])
    return (sx - tf['ox']) / scale, (tf['oy'] - sy) / scale


def _snap_axis(center, size, magnets, lo, hi):
    """Snap one axis centre: magnetic edges/centres first, then the 16 px grid."""
    half = size / 2
    left, right = center - half, center + half
    best = None
    for line in magnets:
        for pos in (left, center, right):
            delta = line - pos
            if abs(delta) <= SNAP_DISTANCE and (best is None or abs(delta) < abs(best[0]) - 1e-9):
                best = (delta, line)
    if best is not None:
        center, guide = center + best[0], best[1]
    else:
        dl_ = left - round(left / SNAP_STEP) * SNAP_STEP
        dr_ = right - round(right / SNAP_STEP) * SNAP_STEP
        center -= dl_ if abs(dl_) <= abs(dr_) else dr_
        guide = None
    if size <= hi - lo:
        clamped = min(hi - half, max(lo + half, center))
    else:
        clamped = (lo + hi) / 2
    if abs(clamped - center) > 1e-9:
        center, guide = clamped, None
    return center, guide


def snap_position(x, y, width, height, others, bounds):
    """Snap a frame centre to the 16 px grid or to edges/centres within 16 px.

    `others` are scene items or (x, y, w, h) tuples; `bounds` is the world rect.
    Returns (x, y, guides) where guides is {'v': line or None, 'h': line or None}.
    """
    x0, y0, x1, y1 = bounds
    xs, ys = [], []
    for other in others or ():
        if isinstance(other, dict):
            pos = other.get('position') or [0, 0]
            ow, oh = other.get('width', 0), other.get('height', 0)
            ox, oy = pos[0], pos[1]
        else:
            ox, oy, ow, oh = other[:4]
        xs += [ox - ow / 2, ox, ox + ow / 2]
        ys += [oy - oh / 2, oy, oy + oh / 2]
    mx = [x0, x1, (x0 + x1) / 2] + xs
    my = [y0, y1, (y0 + y1) / 2] + ys
    nx, gx = _snap_axis(x, width, mx, x0, x1)
    ny, gy = _snap_axis(y, height, my, y0, y1)
    return int(round(nx)), int(round(ny)), {'v': gx, 'h': gy}


class Gallery:
    """Catalogue rows, copy drafts and selection state for one gallery session."""

    def __init__(self, entries, st=None, selected=None, store=None):
        self.state = st if isinstance(st, dict) else {}
        self.entries = list(entries or [])
        self.store = sanitize_store(store) if store is not None else default_store()
        self.items = [list_item(entry, self.state, self.store) for entry in self.entries]
        self.move_scene = None
        self.index = 0
        self.chosen = {}
        self.selected_copies = {}
        self.copy_drafts = {}
        self.new_settings = {}
        if selected is not None:
            self.select_id(selected)
        self._sync_copy_selection()

    def current(self):
        return self.items[self.index] if self.items else None

    def select(self, index):
        if not self.items:
            self.index = 0
            return None
        self.index = max(0, min(len(self.items) - 1, int(index)))
        self._sync_copy_selection()
        return self.current()

    def select_id(self, ident):
        for index, item in enumerate(self.items):
            if item['id'] == ident:
                self.index = index
                self._sync_copy_selection()
                return True
        return False

    def move(self, step):
        if not self.items:
            return None
        self.index = (self.index + int(step)) % len(self.items)
        self._sync_copy_selection()
        return self.current()

    def refresh_live(self, st=None, store=None):
        """Refresh live state and saved copies without losing the selected widget."""
        if isinstance(st, dict):
            self.state = st
        if store is not None:
            self.store = sanitize_store(store)
        keep = self.current()['id'] if self.current() else None
        self.items = [list_item(entry, self.state, self.store) for entry in self.entries]
        if keep:
            for index, item in enumerate(self.items):
                if item['id'] == keep:
                    self.index = index
                    break
        valid = {c['id'] for c in self.store.get('copies', [])}
        for ident in list(self.copy_drafts):
            if ident not in valid:
                del self.copy_drafts[ident]
        self._sync_copy_selection()

    def reset_drafts(self):
        """Drop unsaved copy edits so the form shows widgets.json again."""
        self.copy_drafts.clear()

    # ---- Move widgets ------------------------------------------------------
    def manifest_for(self, type_id):
        for item in self.items:
            if item.get('id') == type_id:
                return manifest_of(item)
        return {}

    def start_move(self):
        """Enter Move widgets mode; returns the board scene or None without copies."""
        if not self.store.get('copies'):
            self.move_scene = None
            return None
        self.move_scene = move_scene(self.store, self.state, self.manifest_for)
        if not self.move_scene['items']:
            self.move_scene = None
            return None
        self.store['moving'] = True
        return self.move_scene

    def snap_move(self, copy_id, x, y):
        """Snapped centre for one copy on the move board, or None."""
        if not self.move_scene:
            return None
        item = next((i for i in self.move_scene['items'] if i['id'] == copy_id), None)
        if item is None:
            return None
        others = [i for i in self.move_scene['items'] if i['id'] != copy_id]
        nx, ny, guides = snap_position(x, y, item['width'], item['height'], others,
                                       self.move_scene['bounds'])
        return {'x': nx, 'y': ny, 'guides': guides}

    def move_to(self, copy_id, x, y, snap=True):
        """Place one copy on the board and keep its store record in step."""
        if not self.move_scene:
            return None
        item = next((i for i in self.move_scene['items'] if i['id'] == copy_id), None)
        if item is None:
            return None
        if snap:
            got = self.snap_move(copy_id, x, y)
        else:
            got = {'x': int(round(x)), 'y': int(round(y)), 'guides': {'v': None, 'h': None}}
        item['position'] = [got['x'], got['y']]
        update_copy(self.store, copy_id, position=item['position'])
        return got

    def sync_move_store(self):
        """Write every board position into the store copies; True when changed."""
        if not self.move_scene:
            return False
        changed = False
        for item in self.move_scene['items']:
            copy = copy_by_id(self.store, item['id'])
            at = _clean_position(item['position'])
            if copy is not None and at and copy.get('position') != at:
                copy['position'] = at
                changed = True
        return changed

    def finish_move(self):
        """Leave move mode: save every board position and return {copy_id: [x, y]}."""
        positions = {}
        if self.move_scene:
            for item in self.move_scene['items']:
                copy = copy_by_id(self.store, item['id'])
                at = _clean_position(item['position'])
                if copy is not None and at:
                    copy['position'] = at
                    positions[item['id']] = list(at)
        self.store['moving'] = False
        self.move_scene = None
        return positions

    def _sync_copy_selection(self):
        item = self.current()
        if not item:
            return
        type_id = item['id']
        copies = copies_of_type(self.store, type_id)
        ids = {c['id'] for c in copies}
        if self.selected_copies.get(type_id) not in ids:
            self.selected_copies[type_id] = copies[0]['id'] if copies else None

    def current_copy(self):
        item = self.current()
        if not item:
            return None
        ident = self.selected_copies.get(item['id'])
        copy = copy_by_id(self.store, ident) if ident else None
        if copy and copy.get('type') == item['id']:
            return copy
        return None

    def select_copy(self, copy_id):
        item = self.current()
        if not item:
            return False
        if copy_id is None:
            self.selected_copies[item['id']] = None
            return True
        copy = copy_by_id(self.store, copy_id)
        if not copy or copy.get('type') != item['id']:
            return False
        self.selected_copies[item['id']] = copy_id
        return True

    def copy_options(self, item=None):
        item = item or self.current()
        if not item:
            return []
        selected = self.selected_copies.get(item['id'])
        out = []
        for number, copy in enumerate(copies_of_type(self.store, item['id']), 1):
            out.append({
                'id': copy['id'],
                'index': number,
                'size': copy.get('size'),
                'running': copy_running(copy['id'], self.state),
                'selected': copy['id'] == selected,
            })
        return out

    def _draft(self, copy):
        ident = copy['id']
        if ident not in self.copy_drafts:
            item = self.current()
            manifest = manifest_of(item) if item and item['id'] == copy.get('type') else {}
            self.copy_drafts[ident] = {
                'size': valid_size(manifest, copy.get('size')),
                'settings': clean_settings(manifest, copy.get('settings')),
            }
        return self.copy_drafts[ident]

    def default_size(self, item=None):
        item = item or self.current()
        if not item or not item['sizes']:
            return None
        return DEFAULT_SIZE if DEFAULT_SIZE in item['sizes'] else item['sizes'][0]

    def size_of(self, item=None):
        item = item or self.current()
        if not item or not item['sizes']:
            return None
        copy = self.current_copy() if item is self.current() else None
        if copy is not None:
            draft = self._draft(copy)
            return draft['size'] if draft['size'] in item['sizes'] else self.default_size(item)
        chosen = self.chosen.get(item['id'])
        return chosen if chosen in item['sizes'] else self.default_size(item)

    def set_size(self, size, item=None):
        item = item or self.current()
        if not item or size not in item['sizes']:
            return False
        copy = self.current_copy() if item is self.current() else None
        if copy is not None:
            self._draft(copy)['size'] = size
        else:
            self.chosen[item['id']] = size
        return True

    def size_choices(self, item=None):
        item = item or self.current()
        available = item['sizes'] if item else ()
        return [(name, SIZE_LABELS[name], name in available) for name in SIZE_ORDER]

    def settings_of(self, item=None):
        item = item or self.current()
        if not item:
            return {}
        manifest = manifest_of(item)
        copy = self.current_copy() if item is self.current() else None
        if copy is not None:
            draft = self._draft(copy)
            draft['settings'] = clean_settings(manifest, draft['settings'])
            return dict(draft['settings'])
        values = self.new_settings.setdefault(item['id'], settings_defaults(manifest))
        values = clean_settings(manifest, values)
        self.new_settings[item['id']] = values
        return dict(values)

    def set_setting(self, key, value, item=None):
        item = item or self.current()
        if not item:
            return False
        spec = next((s for s in item['settings'] if s.get('key') == key), None)
        if spec is None:
            return False
        if spec.get('type') == 'bool':
            if type(value) is not bool:
                return False
        else:
            if not isinstance(value, str):
                return False
            value = _clean_text(value)
        copy = self.current_copy() if item is self.current() else None
        if copy is not None:
            self._draft(copy)['settings'][key] = value
        else:
            manifest = manifest_of(item)
            values = self.new_settings.setdefault(item['id'], settings_defaults(manifest))
            values[key] = value
        return True

    def add_values(self, item=None):
        item = item or self.current()
        return {'size': self.size_of(item), 'settings': self.settings_of(item)}

    def preview(self, frame_w, frame_h, pad=PREVIEW_PAD):
        item = self.current()
        if not item:
            return _error_layout('No widget selected', frame_w, frame_h)
        if not item['valid']:
            return _error_layout(item['error'] or 'Widget refused', frame_w, frame_h)
        size = self.size_of(item)
        if not size:
            return _error_layout('No preview available', frame_w, frame_h)
        manifest = manifest_of(item)
        return preview_layout(manifest, size, frame_w, frame_h, pad=pad)


def scan_gallery(st=None, user_dir=None, builtin_dir=None, selected=None, store=None):
    """Scan built-in and user widgets and return a ready Gallery model."""
    entries = wc.scan_widgets(user_dir=user_dir, builtin_dir=builtin_dir)
    return Gallery(entries, st=st, selected=selected, store=store)
