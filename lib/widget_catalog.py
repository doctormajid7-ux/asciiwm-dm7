#!/usr/bin/python3
"""Widget catalog and API 1 manifests for the AsciiWm widget gallery.

Pure Python, no GTK and no display: built-in widgets come from the awmlib
registry (WIDGET_NAMES / WIDGET_SCRIPTS / WIDGET_SIZES) and from
WIDGET_TITLES in widget_tools; their manifest is generated on demand so the
registry stays the only source of truth. User widgets live in
``<AWM_ROOT>/widgets/<id>/widget.json`` (normally
``~/.local/share/asciiwm/widgets/<id>/widget.json``).

Manifest API 1::

    {
      "api": 1,
      "id": "my-widget",              lowercase letters, digits and hyphens
      "name": "My widget",
      "description": "Optional text",  (optional, up to 240 characters)
      "icon": "widgets",              dot-matrix symbol name
      "kind": "card" | "text",        widget.py (card) or run (text)
      "sizes": ["small", "medium"],   or {"small": {"height": 140}, ...}
      "entry": "widget.py" | "run",
      "settings": [                   (optional, 6 maximum)
        {"key": "refresh", "label": "Refresh", "type": "bool", "default": true},
        {"key": "city", "label": "City", "type": "text", "default": "Paris"}
      ]
    }

Standard widths come from goo-shell: small 208 px, medium and large 432 px.
A declared height is positive; a missing height (null) is measured by the
gallery. Normalized manifests always use ``{size: {"width", "height"}}``.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import awmlib as dl

API = 1
MANIFEST_MAX = 16 * 1024
ENTRY_MAX = 256 * 1024
SETTINGS_MAX = 6
SIZE_WIDTHS = {'small': 208, 'medium': 432, 'large': 432}
SIZES = tuple(SIZE_WIDTHS)
KINDS = ('card', 'text')
ENTRY_NAMES = {'card': 'widget.py', 'text': 'run'}
SETTING_TYPES = ('bool', 'text')
MAX_HEIGHT = 4000

ID_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
ENTRY_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
SETTING_KEY_RE = re.compile(r'^[a-z][a-z0-9_]*$')
ICON_RE = re.compile(r'^[a-z][a-z0-9_]*$')
MANIFEST_FIELDS = {'api', 'id', 'name', 'description', 'icon', 'kind', 'sizes',
                   'entry', 'settings'}
SETTING_FIELDS = {'key', 'label', 'type', 'default'}

# Dot-matrix icon symbols for the built-in widgets (see widgets/dotmatrix.py).
BUILTIN_ICONS = {
    'clock': 'bedtime', 'sessions': 'speed', 'sysmon': 'cpu', 'focus': 'zen',
    'notes': 'notes', 'todo': 'check', 'map': 'apps', 'jump': 'apps',
    'mission': 'widgets', 'settings': 'settings', 'clipboard': 'clipboard',
    'ocr': 'ocr', 'pin': 'snip', 'shelf': 'widgets', 'network': 'lan',
    'mixer': 'volume', 'services': 'settings', 'quick': 'brightness',
    'media': 'music', 'radar': 'zen', 'thermal': 'battery',
    'calendar': 'calendar', 'calc': 'calc', 'stopwatch': 'speed',
    'world': 'clear_day', 'procs': 'cpu', 'layouts': 'widgets',
    'watch': 'check', 'colors': 'colors', 'updates': 'update', 'wifi': 'wifi',
    'bluetooth': 'bt', 'weather': 'partly_cloudy_day', 'risk': 'calc',
    'power': 'off', 'cat': 'zen',
}

# Kept here so validation still works without PyGObject/GTK; when dotmatrix is
# importable, its live tables are authoritative (see icon_symbols()).
FALLBACK_ICONS = frozenset({
    'apps', 'battery', 'battery_full', 'battery_bolt', 'bedtime', 'bluetooth',
    'bluetooth_connected', 'bluetooth_disabled', 'bolt', 'brightness', 'brightness_6',
    'bt', 'calc', 'calculate', 'calendar', 'check', 'clear_day', 'clear_night',
    'clipboard', 'close', 'cloud', 'coffee', 'colors', 'colorize', 'content_paste',
    'cpu', 'developer_board', 'document_scanner', 'edit_note', 'filter_center_focus',
    'fog', 'foggy', 'gallery', 'gpu', 'lan', 'launcher', 'lock', 'logout', 'memory', 'memory_alt',
    'mic', 'mic_off', 'music', 'music_note', 'notes', 'ocr', 'off', 'partly_cloudy',
    'partly_cloudy_day', 'partly_cloudy_night', 'power', 'power_settings_new', 'rain',
    'rainy', 'ram', 'record', 'restart', 'screenshot_region', 'settings', 'sleep',
    'snip', 'snow', 'speed', 'storm', 'sun', 'thunderstorm', 'tune', 'update',
    'videocam', 'volume', 'volume_down', 'volume_mute', 'volume_off', 'volume_up',
    'wake', 'weather', 'weather_snowy', 'widgets', 'wifi', 'wifi_find', 'wifi_off',
    'zen',
})

_ICON_CACHE: set[str] | None = None


class CatalogError(ValueError):
    """A manifest, an entry or a widget folder that cannot be used."""


def _text(value, field, *, limit, allow_empty=False):
    if not isinstance(value, str):
        raise CatalogError(f'{field} must be a string')
    clean = value.strip()
    if not clean and not allow_empty:
        raise CatalogError(f'{field} must not be empty')
    if len(clean) > limit:
        raise CatalogError(f'{field} is longer than {limit} characters')
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in clean):
        raise CatalogError(f'{field} must not contain control characters')
    return clean


def icon_symbols():
    """Known dot-matrix icon names, or the built-in fallback list without GTK."""
    global _ICON_CACHE
    if _ICON_CACHE is None:
        try:
            widgets = str(Path(__file__).resolve().parent / 'widgets')
            if widgets not in sys.path:
                sys.path.append(widgets)
            import dotmatrix
            _ICON_CACHE = set(dotmatrix.ICONS) | set(dotmatrix.VECTOR_ICONS) | set(dotmatrix.ALIASES)
            _ICON_CACHE.update(dotmatrix.resolve(alias) for alias in dotmatrix.ALIASES)
        except ImportError:
            _ICON_CACHE = set(FALLBACK_ICONS)
    return _ICON_CACHE


def _icon(value):
    icon = _text(value, 'icon', limit=32)
    if not ICON_RE.match(icon):
        raise CatalogError('icon must be a dot-matrix symbol name')
    if icon not in icon_symbols():
        raise CatalogError(f'unknown icon symbol: {icon}')
    return icon


def _height(value, size):
    if value is None:
        return None
    if type(value) is not int or value <= 0 or value > MAX_HEIGHT:
        raise CatalogError(f'size {size}: height must be a positive integer up to {MAX_HEIGHT}')
    return value


def _sizes(raw):
    if isinstance(raw, (list, tuple)):
        if not raw:
            raise CatalogError('sizes must not be empty')
        seen = set()
        for name in raw:
            if not isinstance(name, str) or name not in SIZE_WIDTHS:
                raise CatalogError(f'unknown size: {name!r}')
            if name in seen:
                raise CatalogError(f'duplicate size: {name}')
            seen.add(name)
        return {name: {'width': SIZE_WIDTHS[name], 'height': None}
                for name in SIZE_WIDTHS if name in seen}
    if not isinstance(raw, dict):
        raise CatalogError('sizes must be a list of size names or a mapping')
    if not raw:
        raise CatalogError('sizes must not be empty')
    for name in raw:
        if name not in SIZE_WIDTHS:
            raise CatalogError(f'unknown size: {name}')
    out = {}
    for name in SIZE_WIDTHS:
        if name not in raw:
            continue
        spec = raw[name]
        width = SIZE_WIDTHS[name]
        if spec is None:
            height = None
        elif isinstance(spec, dict):
            extra = set(spec) - {'width', 'height'}
            if extra:
                raise CatalogError(f'size {name}: unknown field: {sorted(extra)[0]}')
            if spec.get('width') is not None:
                if type(spec['width']) is not int or spec['width'] != width:
                    raise CatalogError(f'size {name}: width must be {width}')
            height = _height(spec.get('height'), name) if 'height' in spec else None
        else:
            height = _height(spec, name)
        out[name] = {'width': width, 'height': height}
    return out


def _settings(raw):
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise CatalogError('settings must be a list')
    if len(raw) > SETTINGS_MAX:
        raise CatalogError(f'settings supports at most {SETTINGS_MAX} entries')
    out = []
    seen = set()
    for i, item in enumerate(raw):
        where = f'setting {i + 1}'
        if not isinstance(item, dict):
            raise CatalogError(f'{where}: must be an object')
        extra = set(item) - SETTING_FIELDS
        if extra:
            raise CatalogError(f'{where}: unknown field: {sorted(extra)[0]}')
        key = item.get('key')
        if not isinstance(key, str) or len(key) > 32 or not SETTING_KEY_RE.match(key):
            raise CatalogError(f'{where}: key must use lowercase letters, digits and _')
        if key in seen:
            raise CatalogError(f'{where}: duplicate key: {key}')
        seen.add(key)
        kind = item.get('type')
        if kind not in SETTING_TYPES:
            raise CatalogError(f"{where}: type must be 'bool' or 'text'")
        label = _text(item.get('label', key), f'{where} label', limit=60)
        if 'default' in item:
            default = item['default']
            if kind == 'bool':
                if type(default) is not bool:
                    raise CatalogError(f'{where}: default must be true or false')
            else:
                if not isinstance(default, str):
                    raise CatalogError(f'{where}: default must be a string')
                if len(default) > 200:
                    raise CatalogError(f'{where}: default is longer than 200 characters')
                if any(ord(ch) < 32 or ord(ch) == 127 for ch in default):
                    raise CatalogError(f'{where}: default must not contain control characters')
        else:
            default = False if kind == 'bool' else ''
        out.append({'key': key, 'label': label, 'type': kind, 'default': default})
    return out


def validate_manifest(data, *, origin='user', folder_name=None):
    """Check a manifest (API 1) and return its normalized dict.

    ``origin='user'`` requires the standard entry name for the kind and,
    when ``folder_name`` is given, an id equal to that folder name.
    ``origin='builtin'`` allows generated Python script names as entries.
    """
    if not isinstance(data, dict):
        raise CatalogError('manifest must be a JSON object')
    extra = set(data) - MANIFEST_FIELDS
    if extra:
        raise CatalogError(f'unknown manifest field: {sorted(extra)[0]}')
    api = data.get('api')
    if type(api) is not int or api != API:
        raise CatalogError(f'api must be {API}')
    ident = data.get('id')
    if not isinstance(ident, str) or len(ident) > 64 or not ID_RE.match(ident):
        raise CatalogError('id must use lowercase letters, digits and single hyphens (64 characters max)')
    if folder_name is not None and ident != folder_name:
        raise CatalogError(f'id must match the folder name: expected {folder_name!r}, got {ident!r}')
    name = _text(data.get('name'), 'name', limit=80)
    description = ''
    if 'description' in data:
        description = _text(data['description'], 'description', limit=240, allow_empty=True)
    icon = _icon(data.get('icon'))
    kind = data.get('kind')
    if kind not in KINDS:
        raise CatalogError("kind must be 'card' or 'text'")
    sizes = _sizes(data.get('sizes'))
    entry = data.get('entry')
    if not isinstance(entry, str) or len(entry) > 64 or not ENTRY_RE.match(entry):
        raise CatalogError('entry must be a simple file name')
    if origin == 'user':
        wanted = ENTRY_NAMES[kind]
        if entry != wanted:
            raise CatalogError(f'entry for a {kind} widget must be {wanted}')
    elif origin == 'builtin':
        if kind == 'card' and not entry.endswith('.py'):
            raise CatalogError('entry for a card widget must be a .py file')
    else:
        raise CatalogError(f'unknown manifest origin: {origin}')
    settings = _settings(data.get('settings'))
    manifest = {'api': API, 'id': ident, 'name': name}
    if description:
        manifest['description'] = description
    manifest.update({'icon': icon, 'kind': kind, 'sizes': sizes, 'entry': entry,
                     'settings': settings})
    return manifest


def manifest_fingerprint(manifest_bytes, entry_bytes):
    """SHA-256 of widget.json and its entry, as stored bytes."""
    return hashlib.sha256(bytes(manifest_bytes) + b'\0' + bytes(entry_bytes)).hexdigest()


def canonical_manifest_bytes(manifest):
    """Stable UTF-8 bytes for generated (built-in) manifests."""
    return json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def builtin_widgets_dir():
    """Where the built-in widget scripts live (repo lib/widgets or installed widgets)."""
    return Path(__file__).resolve().parent / 'widgets'


def user_widgets_dir():
    """The user widget folder: <root>/widgets, normally ~/.local/share/asciiwm/widgets."""
    return dl.root() / 'widgets'


def _builtin_titles():
    try:
        from widget_tools import WIDGET_TITLES
        return WIDGET_TITLES if isinstance(WIDGET_TITLES, dict) else {}
    except Exception:
        return {}


def _builtin_raw(name, titles):
    title_text = titles.get(name) or name
    title, _, about = title_text.partition(' · ')
    sizes = dl.WIDGET_SIZES.get(name, (320, 320))
    height = sizes[1]
    raw = {
        'api': API,
        'id': name,
        'name': title.strip() or name,
        'icon': BUILTIN_ICONS.get(name, 'widgets'),
        'kind': 'card',
        'sizes': {size: {'height': height} for size in SIZE_WIDTHS},
        'entry': dl.WIDGET_SCRIPTS.get(name, f'{name}.py'),
        'settings': [],
    }
    if about.strip():
        raw['description'] = about.strip()
    return raw


def builtin_manifest(name):
    """Generate and validate the manifest of one built-in widget."""
    if name not in dl.WIDGET_NAMES:
        raise CatalogError(f'unknown built-in widget: {name}')
    return validate_manifest(_builtin_raw(name, _builtin_titles()), origin='builtin')


def builtin_manifests():
    """Manifests of all current built-in widgets, keyed by id in registry order."""
    titles = _builtin_titles()
    return {name: validate_manifest(_builtin_raw(name, titles), origin='builtin')
            for name in dl.WIDGET_NAMES}


def _inside(folder, path):
    try:
        return path.resolve().is_relative_to(folder.resolve())
    except (OSError, ValueError):
        return False


def _read_limited(path, limit, what):
    try:
        with open(path, 'rb') as handle:
            data = handle.read(limit + 1)
    except OSError as exc:
        raise CatalogError(f'cannot read {what}: {exc.strerror or exc}') from exc
    if len(data) > limit:
        raise CatalogError(f'{what} is larger than {limit // 1024} KiB')
    return data


def _blank_entry(ident, origin, folder, size=None):
    return {'id': ident, 'origin': origin, 'manifest': None, 'folder': folder,
            'entry_path': None, 'fingerprint': None, 'size': size, 'error': None}


def load_user_widget(folder):
    """Load one user widget folder. Errors are returned in ``entry['error']``.

    The manifest is limited to 16 KiB and the entry to 256 KiB; both must
    stay inside the widget folder (symlinks leaving it are refused).
    """
    folder = Path(folder)
    entry = _blank_entry(folder.name, 'user', folder)
    manifest_path = folder / 'widget.json'
    try:
        if not folder.is_dir():
            raise CatalogError('widget folder is missing')
        if not _inside(folder, manifest_path):
            raise CatalogError('widget.json points outside the widget folder')
        if not manifest_path.is_file():
            raise CatalogError('widget.json is missing')
        raw = _read_limited(manifest_path, MANIFEST_MAX, 'manifest')
        try:
            data = json.loads(raw.decode('utf-8'))
        except UnicodeDecodeError as exc:
            raise CatalogError(f'invalid manifest JSON: {exc}') from exc
        except json.JSONDecodeError as exc:
            raise CatalogError(f'invalid manifest JSON: {exc.msg} (line {exc.lineno})') from exc
        manifest = validate_manifest(data, origin='user', folder_name=folder.name)
        name = manifest['entry']
        entry_path = folder / name
        if not _inside(folder, entry_path):
            raise CatalogError(f'entry file points outside the widget folder: {name}')
        if not entry_path.is_file():
            raise CatalogError(f'entry file is missing: {name}')
        raw_entry = _read_limited(entry_path, ENTRY_MAX, 'entry')
        entry.update(manifest=manifest, entry_path=entry_path,
                     fingerprint=manifest_fingerprint(raw, raw_entry))
    except CatalogError as exc:
        entry['error'] = str(exc)
    except OSError as exc:
        entry['error'] = f'cannot read widget folder: {exc}'
    return entry


def builtin_entries(builtin_dir=None):
    """Catalog entries for every built-in widget in registry order."""
    folder = Path(builtin_dir) if builtin_dir is not None else builtin_widgets_dir()
    titles = _builtin_titles()
    out = []
    for name in dl.WIDGET_NAMES:
        item = _blank_entry(name, 'builtin', folder, dl.WIDGET_SIZES.get(name))
        try:
            manifest = validate_manifest(_builtin_raw(name, titles), origin='builtin')
            entry_name = manifest['entry']
            entry_path = folder / entry_name
            if not _inside(folder, entry_path):
                raise CatalogError(f'entry file points outside the widget folder: {entry_name}')
            if not entry_path.is_file():
                raise CatalogError(f'entry file is missing: {entry_name}')
            raw = _read_limited(entry_path, ENTRY_MAX, 'entry')
            item.update(manifest=manifest, entry_path=entry_path,
                        fingerprint=manifest_fingerprint(canonical_manifest_bytes(manifest), raw))
        except CatalogError as exc:
            item['error'] = str(exc)
        except OSError as exc:
            item['error'] = f'cannot read entry: {exc}'
        out.append(item)
    return out


def scan_widgets(user_dir=None, builtin_dir=None):
    """Scan built-in widgets then user widget folders (each with widget.json).

    Flat files and folders without widget.json in the user folder are ignored
    (installed built-in scripts live there as flat files). Invalid user
    widgets are kept in the list with an ``error`` message.
    """
    entries = builtin_entries(builtin_dir)
    seen = {item['id'] for item in entries}
    folder = Path(user_dir) if user_dir is not None else user_widgets_dir()
    try:
        children = sorted(folder.iterdir(), key=lambda p: p.name) if folder.is_dir() else []
    except OSError:
        children = []
    for child in children:
        if child.name.startswith('.') or not child.is_dir():
            continue
        manifest_path = child / 'widget.json'
        try:
            has_manifest = manifest_path.is_file()
        except OSError:
            has_manifest = False
        if not has_manifest:
            continue
        item = load_user_widget(child)
        if item['id'] in seen:
            if not item['error']:
                item['error'] = f"id already used by another widget: {item['id']}"
            item['fingerprint'] = None
        else:
            seen.add(item['id'])
        entries.append(item)
    return entries
