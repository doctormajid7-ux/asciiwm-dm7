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

    def __post_init__(self):
        if self.key.startswith('app:'):
            self.desktop_id = self.key[4:]


def build_entries(pins, windows, catalog=(), terminal=None):
    """Pinned entries in chosen order, then running apps that are not pinned, grouped."""
    entries = []
    seen = set()
    for pin in pins or ():
        if not isinstance(pin, str) or pin in seen:
            continue
        seen.add(pin)
        if pin.startswith('app:'):
            desktop_id = pin[4:]
            info = next((a for a in catalog if a.get('id') == desktop_id), None)
            keys = set(info.get('keys', ())) if info else app_keys(desktop_id)
            entries.append(Entry(key=pin, pin_key=pin, desktop_id=desktop_id,
                                 name=(info or {}).get('name') or fallback_name(desktop_id),
                                 aliases=frozenset(keys)))
        elif pin in SHORTCUT_NAMES:
            names = shortcut_aliases(pin, terminal)
            keys = set()
            info = None
            for name in names:
                keys |= app_keys(name)
                if info is None:
                    info = find_info(catalog, app_keys(name))
            if info:
                keys |= set(info.get('keys', ()))
            entries.append(Entry(key=pin, pin_key=pin,
                                 desktop_id=(info or {}).get('id'),
                                 name=SHORTCUT_NAMES[pin], shortcut=pin, aliases=frozenset(keys)))
    pinned = list(entries)
    remaining = []
    for win in windows or ():
        keys = app_keys(win.get('app_id'))
        match = next((entry for entry in pinned if keys & entry.aliases), None)
        if match is not None:
            match.windows.append(win)
        else:
            remaining.append(win)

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
    return pinned + list(running.values())


def click_action(entry: Entry):
    """What a left click on an entry does: launch, minimize, restore or focus."""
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


def signature(entries) -> tuple:
    """Changes only when the dock has to draw something new."""
    return tuple((e.key, e.pin_key, e.desktop_id, e.name, e.shortcut,
                  tuple((str(w.get('id')), bool(w.get('is_focused')), bool(w.get('minimized')),
                         str(w.get('title') or '')[:80]) for w in e.windows))
                 for e in entries)
