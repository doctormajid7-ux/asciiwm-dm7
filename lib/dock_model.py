"""Pure model for the Ferron-style dock: pinned apps, running windows and the launcher.

No GTK here so the grouping, ordering and click rules can be tested on their own. The dock
takes the desktop application catalog and the canvas window list, and gets one entry per
pinned app followed by one entry per other running app. A pinned link keeps its place even
when its app has no window. Clicking a running app borrows Ferron's rule: the focused
window goes down, a reduced window comes back, another window comes forward.
"""
from dataclasses import dataclass, field
import re

SHORTCUT_ALIASES = {
    'alt+return': ('foot', 'kitty', 'konsole', 'alacritty', 'wezterm', 'ghostty',
                   'gnome-terminal', 'xfce4-terminal', 'xterm'),
    'alt+e': ('dolphin', 'nautilus', 'thunar', 'nemo', 'pcmanfm-qt', 'pcmanfm', 'caja', 'cosmic-files'),
    'alt+b': ('firefox', 'firefox-esr', 'librewolf', 'zen-browser', 'chromium', 'chromium-browser',
              'google-chrome-stable', 'google-chrome', 'brave', 'brave-browser', 'vivaldi-stable',
              'epiphany', 'falkon'),
    'alt+v': ('visual-studio-code-electron', 'code', 'code-oss', 'codium', 'zed', 'zeditor'),
    'alt+m': ('gnome-text-editor', 'kate', 'mousepad', 'gedit', 'xed', 'pluma', 'featherpad'),
}
SHORTCUT_NAMES = {'alt+return': 'Terminal', 'alt+e': 'Files', 'alt+b': 'Browser',
                  'alt+v': 'Code editor', 'alt+m': 'Text editor'}
# A small stable list for fallbacks; awmlib.FAVORITE_SHORTCUTS owns the names and icons in the UI.
FALLBACK_NAMES = {'terminal': 'Terminal', 'folder': 'Files', 'public': 'Browser',
                  'code': 'Code editor', 'description': 'Text editor'}


def app_keys(value) -> set[str]:
    """Canonical names for a desktop id, a window class or an executable basename."""
    text = str(value or '').strip().lower()
    if text.endswith('.desktop'):
        text = text[:-8]
    if not text:
        return set()
    parts = {text}
    if '.' in text:
        parts.add(text.rsplit('.', 1)[-1])
    out = set()
    for part in parts:
        canon = re.sub(r'[^a-z0-9]', '', part)
        if canon:
            out.add(canon)
    return out


def fallback_name(value) -> str:
    text = str(value or '').strip()
    if text.lower().endswith('.desktop'):
        text = text[:-8]
    leaf = text.rsplit('.', 1)[-1].rsplit('/', 1)[-1]
    words = leaf.replace('-', ' ').replace('_', ' ').strip()
    return words.title() if words else 'Application'


def shortcut_aliases(key: str, terminal=None) -> tuple[str, ...]:
    names = list(SHORTCUT_ALIASES.get(key, ()))
    if key == 'alt+return' and isinstance(terminal, str) and terminal:
        if terminal in names:
            names.remove(terminal)
        names.insert(0, terminal)
    return tuple(names)


def find_info(catalog, keys):
    for info in catalog or ():
        if set(info.get('keys', ())) & keys:
            return info
    return None


@dataclass
class Entry:
    key: str
    pin_key: str | None = None
    desktop_id: str | None = None
    name: str = ''
    shortcut: str | None = None
    aliases: frozenset = frozenset()
    windows: list = field(default_factory=list)
    kind: str = 'app'
    folder_id: str = ''
    folder_name: str = ''
    children: list = field(default_factory=list)

    def __post_init__(self):
        if self.key.startswith('app:'):
            self.desktop_id = self.key[4:]


def _pin_entry(pin, catalog=(), terminal=None):
    """One pinned app entry from a quick-launch key or a desktop app id."""
    if not isinstance(pin, str):
        return None
    if pin.startswith('app:'):
        desktop_id = pin[4:]
        info = next((a for a in catalog if a.get('id') == desktop_id), None)
        keys = set(info.get('keys', ())) if info else app_keys(desktop_id)
        return Entry(key=pin, pin_key=pin, desktop_id=desktop_id,
                     name=(info or {}).get('name') or fallback_name(desktop_id),
                     aliases=frozenset(keys))
    if pin in SHORTCUT_NAMES:
        names = shortcut_aliases(pin, terminal)
        keys = set()
        info = None
        for name in names:
            keys |= app_keys(name)
            if info is None:
                info = find_info(catalog, app_keys(name))
        if info:
            keys |= set(info.get('keys', ()))
        return Entry(key=pin, pin_key=pin, desktop_id=(info or {}).get('id'),
                     name=SHORTCUT_NAMES[pin], shortcut=pin, aliases=frozenset(keys))
    return None


def build_entries(layout, windows, catalog=(), terminal=None):
    """Dock entries from a layout (app keys, folders, separators), then running apps."""
    entries = []
    for pos, item in enumerate(layout or ()):
        if isinstance(item, str):
            entry = _pin_entry(item, catalog, terminal)
            if entry is not None:
                entries.append(entry)
            continue
        if not isinstance(item, dict):
            continue
        kind = item.get('type') or item.get('kind') or 'app'
        if kind in ('sep', 'separator'):
            entries.append(Entry(key=f'sep:{pos}', name='Separator', kind='separator'))
            continue
        if kind == 'folder':
            name = str(item.get('name') or 'Folder')[:32]
            children = []
            for key in item.get('apps') or ():
                child = _pin_entry(key, catalog, terminal)
                if child is not None:
                    children.append(child)
            if not children:
                continue
            folder = Entry(key='folder:' + str(item.get('id') or pos), name=name, kind='folder',
                           folder_id=str(item.get('id') or ''), folder_name=name, children=children,
                           aliases=frozenset().union(*(c.aliases for c in children)))
            entries.append(folder)
            continue
        entry = _pin_entry(item.get('key'), catalog, terminal)
        if entry is not None:
            entries.append(entry)
    pinned = [e for e in entries if e.kind == 'app']
    for e in entries:
        if e.kind == 'folder':
            pinned.extend(e.children)
    remaining = []
    for win in windows or ():
        keys = app_keys(win.get('app_id'))
        match = next((entry for entry in pinned if keys & entry.aliases), None)
        if match is not None:
            match.windows.append(win)
        else:
            remaining.append(win)
    for e in entries:
        if e.kind == 'folder':
            e.windows = [w for child in e.children for w in child.windows]

    running = {}
    for win in remaining:
        app = win.get('app_id') or ''
        keys = app_keys(app)
        info = find_info(catalog, keys)
        group_id = (info or {}).get('id') or ('raw:' + app.lower())
        entry = running.get(group_id)
        if entry is None:
            entry = Entry(key='run:' + group_id,
                          desktop_id=(info or {}).get('id'),
                          name=(info or {}).get('name') or fallback_name(app),
                          aliases=frozenset(keys | set((info or {}).get('keys', ()))))
            running[group_id] = entry
        entry.windows.append(win)
    return entries + list(running.values())


def click_action(entry: Entry):
    """What a left click on an entry does: launch, minimize, restore or focus."""
    if getattr(entry, 'kind', 'app') != 'app':
        return 'none', None
    windows = entry.windows
    if not windows:
        return 'launch', None
    focused = next((w for w in windows if w.get('is_focused')), None)
    if focused is not None:
        wid = focused.get('id')
        return ('restore' if focused.get('minimized') else 'minimize'), wid
    reduced = next((w for w in windows if w.get('minimized')), None)
    if reduced is not None:
        return 'restore', reduced.get('id')
    return 'focus', windows[0].get('id')


def hover_switch(entry):
    """What dragging a file over this dock entry does: bring an existing window forward.

    Returns (action, window_id) or None when there is nothing to switch to. A focused
    visible window needs no change; a minimized one is restored; an off-screen one is
    fitted back into the view before it is focused.
    """
    if getattr(entry, 'kind', 'app') != 'app':
        return None
    windows = entry.windows
    if not windows:
        return None
    focused = next((w for w in windows if w.get('is_focused') and not w.get('minimized')), None)
    if focused is not None:
        return ('fit', focused.get('id')) if focused.get('in_view') is False else None
    active = next((w for w in windows if not w.get('minimized')), None)
    if active is not None:
        return ('fit' if active.get('in_view') is False else 'focus', active.get('id'))
    return 'restore', windows[0].get('id')


def screen_rect(pos, size, view):
    """(x, y, w, h) on screen for a canvas window. Its position is its centre."""
    sw, sh, cx, cy, z = view
    w, h = float(size[0]) * z, float(size[1]) * z
    x = (float(pos[0]) - cx) * z + sw / 2 - w / 2
    y = (float(pos[1]) - cy) * z + sh / 2 - h / 2
    return x, y, w, h


def overlaps(rect, other, pad=0.0):
    ax, ay, aw, ah = rect
    bx, by, bw, bh = other
    return ax < bx + bw + pad and ax + aw > bx - pad and ay < by + bh + pad and ay + ah > by - pad


def dock_obstructed(windows, view, dock_rect, pad=4.0):
    """True when a visible window covers the dock area: smart hide slides the dock away."""
    for win in windows or ():
        if not isinstance(win, dict) or win.get('minimized'):
            continue
        if win.get('is_fullscreen'):
            return True
        pos, size = win.get('position'), win.get('size')
        if not (isinstance(pos, (list, tuple)) and isinstance(size, (list, tuple))
                and len(pos) == 2 and len(size) == 2):
            continue
        try:
            if overlaps(screen_rect(pos, size, view), dock_rect, pad):
                return True
        except (TypeError, ValueError):
            continue
    return False


def cycle_target(windows, direction):
    """Window id to focus when the wheel turns over an app key: +1 next, -1 previous."""
    wins = [w for w in (windows or ()) if isinstance(w, dict) and w.get('id') is not None]
    if not wins:
        return None
    step = 1 if direction > 0 else -1
    at = next((i for i, w in enumerate(wins) if w.get('is_focused')), None)
    if at is None:
        at = 0 if step > 0 else len(wins) - 1
    else:
        at = (at + step) % len(wins)
    return wins[at].get('id')


def _entry_sig(e):
    return (e.key, e.pin_key, e.desktop_id, e.name, e.shortcut,
            getattr(e, 'kind', 'app'), getattr(e, 'folder_name', ''),
            tuple(_entry_sig(c) for c in getattr(e, 'children', ())),
            tuple((str(w.get('id')), bool(w.get('is_focused')), bool(w.get('minimized')),
                   str(w.get('title') or '')[:80]) for w in e.windows))


def signature(entries) -> tuple:
    """Changes only when the dock has to draw something new."""
    return tuple(_entry_sig(e) for e in entries)


def layout_keys(layout):
    """Every app key of a layout, top-level or inside a folder."""
    out = []
    for item in layout or ():
        if not isinstance(item, dict):
            continue
        if item.get('type') == 'app' and isinstance(item.get('key'), str):
            out.append(item['key'])
        elif item.get('type') == 'folder':
            out.extend(k for k in item.get('apps') or () if isinstance(k, str))
    return out


def layout_move(layout, src, at):
    """Move the top-level item at src before index at (given before the removal)."""
    items = [dict(i) for i in layout or ()]
    if not (0 <= src < len(items)):
        return items
    item = items.pop(src)
    if at > src:
        at -= 1
    at = max(0, min(len(items), int(at)))
    items.insert(at, item)
    return items


def layout_folder(layout, source_index, target_index, name='Folder'):
    """Drop the top-level app at source on the app or folder at target."""
    items = [dict(i) for i in layout or ()]
    if not (0 <= source_index < len(items) and 0 <= target_index < len(items)) or source_index == target_index:
        return items
    src, tgt = items[source_index], items[target_index]
    if src.get('type') != 'app':
        return items
    key = src['key']
    if tgt.get('type') == 'folder':
        apps = list(tgt.get('apps', []))
        if key in apps:
            return items
        apps.append(key)
        items[target_index] = dict(tgt, apps=apps)
        items.pop(source_index)
        return items
    if tgt.get('type') == 'app':
        if tgt.get('key') == key:
            return items
        folder = {'type': 'folder', 'name': name, 'apps': [tgt['key'], key]}
        items[target_index] = folder
        items.pop(source_index)
        return items
    return items


def layout_pin(layout, key, at=None, into=None):
    """Add a running app to the layout: inside a folder, or before top-level index at."""
    items = [dict(i) for i in layout or ()]
    if key in layout_keys(items):
        return items
    if into is not None and 0 <= into < len(items) and items[into].get('type') == 'folder':
        apps = list(items[into].get('apps', [])) + [key]
        items[into] = dict(items[into], apps=apps)
        return items
    pos = len(items) if at is None else max(0, min(len(items), int(at)))
    items.insert(pos, {'type': 'app', 'key': key})
    return items


def layout_separator(layout, after=None):
    """Add a separator after top-level index after (before that index when None and after<0)."""
    items = [dict(i) for i in layout or ()]
    if after is None:
        pos = len(items)
    elif after < 0:
        pos = 0
    else:
        pos = max(0, min(len(items), int(after) + 1))
    if items and pos > 0 and items[pos - 1].get('type') == 'sep':
        return items
    if pos < len(items) and items[pos].get('type') == 'sep':
        return items
    if pos == 0 or pos == len(items):
        return items
    items.insert(pos, {'type': 'sep'})
    return items


def badge_for(entry, counts):
    """Waiting notifications for this entry; a folder adds up its apps."""
    kind = getattr(entry, 'kind', 'app')
    if kind == 'separator':
        return 0
    if kind == 'folder':
        return sum(badge_for(child, counts) for child in entry.children)
    if not isinstance(counts, dict) or not counts:
        return 0
    targets = set(entry.aliases or ()) | app_keys(entry.name)
    if entry.desktop_id:
        targets |= app_keys(entry.desktop_id)
    if isinstance(entry.key, str) and entry.key.startswith('app:'):
        targets |= app_keys(entry.key[4:])
    total = 0
    for name, count in counts.items():
        if not isinstance(name, str) or not isinstance(count, (int, float)) or isinstance(count, bool) or count <= 0:
            continue
        if app_keys(name) & targets:
            total += int(count)
    return min(total, 999)
