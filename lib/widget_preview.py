"""Real, read-only data for the widget gallery previews.

Every built-in widget has a small provider that reads the same sources as the
widget itself (awmlib, desktop_data, gadgets, state files). The gallery draws
those lines in the preview card instead of placeholder bars. User widgets are
never executed: they have no provider and show their description only.
"""
from pathlib import Path
import shutil
import sys
import time
from datetime import date, datetime, timedelta, timezone

ROOT = Path(__file__).resolve().parent
WIDGETS = ROOT / 'widgets'
for _p in (ROOT, WIDGETS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import awmlib as dl  # noqa: E402
import lang  # noqa: E402

# Providers whose value changes with time; the gallery refreshes these on a timer.
LIVE = frozenset({'clock', 'sessions', 'sysmon', 'world', 'calendar', 'stopwatch',
                  'weather', 'updates', 'colors', 'procs'})

SESSIONS = [('Sydney', 'Australia/Sydney', 7, 16), ('Tokyo', 'Asia/Tokyo', 9, 18),
            ('London', 'Europe/London', 8, 17), ('New York', 'America/New_York', 8, 17)]


def _short(text, limit=44):
    text = ' '.join(str(text or '').split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


def _state(name):
    return dl.read_json(dl.awm_state() / name, {}) or {}


def _session_now(tz_name, start_h, end_h):
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        now = datetime.now(ZoneInfo(tz_name))
    except ZoneInfoNotFoundError:
        return None
    start = now.replace(hour=start_h, minute=0, second=0, microsecond=0)
    end = now.replace(hour=end_h, minute=0, second=0, microsecond=0)
    weekday = now.weekday() < 5
    if weekday and start <= now < end:
        return True, now, end
    candidate = start if (weekday and now < start) else start + timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return False, now, candidate


def _delta(delta):
    secs = max(0, int(delta.total_seconds()))
    days, rem = divmod(secs, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60
    if days:
        return f'{days}d {hours}h'
    if hours:
        return f'{hours}h {minutes:02d}m'
    return f'{minutes}m'


def clock(st):
    now = time.localtime()
    return {'value': dl.clock_text(now, half=False),
            'lines': [lang.strftime('%A %d %B %Y', now),
                      'UTC ' + dl.clock_text(time.gmtime()) + f'  ·  {time.strftime("%Z", now)}  ·  week {time.strftime("%V", now)}']}


def sessions(st):
    lines, opened = [], 0
    for city, tz_name, start_h, end_h in SESSIONS:
        got = _session_now(tz_name, start_h, end_h)
        if not got:
            lines.append(f'{city}: timezone missing')
            continue
        is_open, now, edge = got
        opened += int(is_open)
        lines.append(f'{city} {now:%H:%M} · {"OPEN" if is_open else "CLOSED"} · {_delta(edge - now)}')
    return {'value': f'{opened}/4 open', 'lines': lines}


def sysmon(st):
    from desktop_data import battery, cpu_times, memory
    first, second = cpu_times(), None
    time.sleep(0.12)
    second = cpu_times()
    cpu = None
    if first and second and second[1] > first[1]:
        cpu = max(0, min(100, round(100 * (1 - (second[0] - first[0]) / (second[1] - first[1])))))
    lines = []
    mem = memory()
    if mem is not None:
        lines.append(f'RAM {mem * 100:.0f}% used')
    bat = battery()
    if bat:
        lines.append(f'Battery {bat[0]}% · ' + ('plugged' if bat[1] else 'on battery'))
    try:
        lines.append('Load ' + ' '.join(Path('/proc/loadavg').read_text().split()[:3]))
    except OSError:
        pass
    return {'value': f'{cpu}% CPU' if cpu is not None else None, 'lines': lines}


def focus(st):
    saved = dl.read_json(Path.home() / '.local/state/awm/focus.json', {}) or {}
    today = time.strftime('%Y-%m-%d')
    current = saved.get('date') == today
    count = saved.get('count', 0) if current else 0
    minutes = saved.get('minutes', 0) if current else 0
    return {'value': '25:00',
            'lines': ['Focus 25 min · Break 5 min', f'Today: {count} sessions · {minutes} min']}


def notes(st):
    saved = dl.load_notes()
    if not saved:
        return {'value': None, 'lines': ['No notes yet'], 'note': 'Type here to keep a note on the canvas'}
    lines = []
    for note in saved[:3]:
        body = note.get('body') or ''
        title = note.get('title') or (body.splitlines()[0] if body else '')
        lines.append(_short(title or 'Untitled'))
    return {'value': f'{len(saved)} note' + ('' if len(saved) == 1 else 's'), 'lines': lines}


def todo(st):
    items = dl.load_todo()
    open_items = [item for item in items if not item.get('done')]
    ordered = open_items + [item for item in items if item.get('done')]
    lines = [('[x] ' if item.get('done') else '[ ] ') + _short(item.get('text', ''), 38)
             for item in ordered[:4]]
    return {'value': f'{len(open_items)} to do', 'lines': lines or ['Nothing on the list']}


def _windows(st):
    rows = (st or {}).get('windows', []) or []
    return sorted(rows, key=lambda w: (w.get('app_id') or '').lower())


def map_preview(st):
    windows = _windows(st)
    pinned = (st or {}).get('pinned', []) or []
    return {'value': f'{len(windows)} windows',
            'lines': [f'View zoom {dl.zoom(st) * 100:.0f}%', f'{len(pinned)} pinned widget' + ('s' if len(pinned) != 1 else '')]}


def jump(st):
    windows = _windows(st)
    lines = [_short(w.get('title') or w.get('app_id') or '?', 38) for w in windows[:4]]
    return {'value': f'{len(windows)} windows', 'lines': lines or ['No windows open']}


def mission(st):
    windows = _windows(st)
    lines = [_short(w.get('title') or w.get('app_id') or '?', 38) for w in windows[:4]]
    return {'value': f'{len(windows)} windows', 'lines': lines or ['No windows open']}


def settings_preview(st):
    theme = dl.current_theme_name() or 'default'
    return {'value': f'{dl.ui_scale() * 100:.0f}%',
            'lines': [f'Theme: {theme}', f'Bar: {dl.bar_side()} · {dl.bar_scale() * 100:.0f}%',
                      f'Language: {lang.SHORT.get(lang.now, lang.now)}']}


def clipboard(st):
    try:
        from gadgets import clipboard_entries
        entries = clipboard_entries()
    except Exception:
        entries = None
    if entries is None:
        return {'value': None, 'lines': ['cliphist is not available']}
    if not entries:
        return {'value': '0 clips', 'lines': ['Nothing copied yet']}
    rows = [_short(value, 42) for value in list(entries.values())[:3]]
    return {'value': f'{len(entries)} clips', 'lines': rows}


def ocr(st):
    return {'value': None, 'lines': ['Select a screen region', 'The text goes to the clipboard'],
            'note': 'tesseract: ' + ('ready' if shutil.which('tesseract') else 'not installed')}


def pin(st):
    return {'value': None, 'lines': ['Keep a screenshot above the canvas', 'Select a region to pin it'],
            'note': 'Alt+P toggles the pin'}


def shelf(st):
    return {'value': None, 'lines': ['Drop files from your file manager', 'Click a file to copy its path']}


def network(st):
    from gadgets import gateway, ping
    target = gateway()
    if not target:
        return {'value': None, 'lines': ['No default gateway']}
    result = ping(target)
    value = f'{result:.0f} ms' if isinstance(result, (int, float)) else 'No answer'
    return {'value': value, 'lines': [f'Gateway {target}', 'One ping to the gateway']}


def mixer(st):
    from gadgets import streams
    try:
        data = streams()
    except Exception:
        data = None
    if data is None:
        return {'value': None, 'lines': ['pactl is not available']}
    if not data:
        return {'value': '0 apps', 'lines': ['No app is playing']}
    lines = []
    for (_index, _client, _pid, name), (level, muted) in list(data.items())[:3]:
        lines.append(f'{_short(name, 22)} {level}%' + (' · muted' if muted else ''))
    return {'value': f'{len(data)} apps', 'lines': lines}


def services(st):
    from gadgets import services as service_rows
    try:
        rows = service_rows('System')
    except Exception:
        rows = None
    if not rows:
        return {'value': None, 'lines': ['systemctl is not available']}
    failed = [row for row in rows if row[2]]
    running = [row for row in rows if row[1] == 'running']
    if failed:
        lines = [f'failed: {row[0]}' for row in failed[:3]]
        return {'value': f'{len(failed)} failed', 'lines': lines}
    lines = [f'{len(running)} running', f'{len(rows)} service units']
    return {'value': 'All healthy', 'lines': lines}


def quick(st):
    from desktop_data import controls
    volume, mic, light = controls()
    lines = []
    if volume:
        lines.append(f'Volume {volume[0]}%' + (' · muted' if volume[1] else ''))
    if mic:
        lines.append(f'Mic {mic[0]}%' + (' · muted' if mic[1] else ''))
    if light is not None:
        lines.append(f'Brightness {light}%')
    value = f'{volume[0]}%' if volume else (f'{light}%' if light is not None else None)
    return {'value': value, 'lines': lines or ['wpctl and brightnessctl are not available']}


def media(st):
    from desktop_data import track
    try:
        options, player, fields = track(None)
    except Exception:
        options, player, fields = [], None, None
    if not options or not fields:
        return {'value': None, 'lines': ['No media player']}
    status, _pos, _length, artist, title = fields
    lines = [_short(title or 'Untitled', 34)]
    if artist:
        lines.append(_short(artist, 34))
    return {'value': (status or '').capitalize() or None, 'lines': lines, 'note': player[0]}


def radar(st):
    windows = _windows(st)
    lines = [_short(w.get('title') or w.get('app_id') or '?', 38) for w in windows[:4]]
    return {'value': f'{len(windows)} windows', 'lines': lines or ['No windows open']}


def thermal(st):
    from desktop_data import sensors
    found = sensors() or {}
    lines = []
    if 'CPU' in found:
        lines.append(f'CPU {found["CPU"]:.0f}°C')
    if 'SSD' in found:
        lines.append(f'SSD {found["SSD"]:.0f}°C')
    if 'battery' in found:
        lines.append(f'Battery {found["battery"][0]}%')
    if 'health' in found:
        lines.append(f'Battery health {found["health"]}%')
    value = f'{found["CPU"]:.0f}°C' if 'CPU' in found else None
    return {'value': value, 'lines': lines or ['No temperature sensor found']}


def calendar_preview(st):
    today = date.today()
    return {'value': str(today.day),
            'lines': [lang.strftime('%B %Y', today), lang.strftime('%A', today) + f' · week {today:%V}']}


def calc(st):
    return {'value': '0', 'lines': ['+ − × ÷ and %', 'Offline arithmetic']}


def stopwatch(st):
    from extra_models import Watch, elapsed_text
    try:
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    except OSError:
        boot = None
    now = time.clock_gettime_ns(time.CLOCK_BOOTTIME) // 1_000_000
    saved = dl.read_json(dl.awm_state() / 'stopwatch.json', {})
    watch = Watch(saved, boot, now)
    return {'value': elapsed_text(watch.elapsed(now)),
            'lines': ['Running' if watch.start is not None else 'Paused', f'Laps: {len(watch.laps)}']}


def world(st):
    from extra_models import city_times
    now = datetime.now(timezone.utc)
    utc_text, lines = None, []
    for city, when in city_times(now, 0):
        if when is None:
            continue
        text = when.strftime('%H:%M')
        if city == 'UTC':
            utc_text = text
        else:
            lines.append(f'{city} {text}')
    return {'value': utc_text, 'lines': lines[:4]}


def procs(st):
    from gadgets import busiest, processes
    before = processes()
    time.sleep(0.15)
    now = processes()
    rows = busiest(before, now, 0.15, by='cpu')
    value, lines = None, []
    if rows:
        value = f'{rows[0][2]:.0f}%'
        lines = [f'{_short(name, 22)} {pct:.0f}% · {size // 1024 // 1024} MB'
                 for _key, name, pct, size, _safe in rows[:3]]
    try:
        lines.append('Load ' + ' '.join(Path('/proc/loadavg').read_text().split()[:3]))
    except OSError:
        pass
    return {'value': value, 'lines': lines}


def layouts(st):
    folder = dl.root() / 'layouts'
    files = sorted(folder.glob('*.json')) if folder.is_dir() else []
    lines = []
    try:
        lines += [f'Place: {name}' for name in list(dl.places().keys())[:2]]
    except Exception:
        pass
    lines += [f'Layout: {path.stem.replace("-", " ")}' for path in files[:2]]
    count = len(files)
    return {'value': f'{count} layout' + ('' if count == 1 else 's'), 'lines': lines or ['No saved view or layout yet']}


def watch(st):
    from gadgets import watch_file, watches
    path = watch_file()
    entries = None
    if path.is_file():
        try:
            entries = watches(path.read_text())
        except Exception:
            entries = None
    if not entries:
        return {'value': None, 'lines': ['No watch list yet', 'Commands come from watch.json']}
    return {'value': f'{len(entries)} commands',
            'lines': [f'{name} · every {every}s' for name, _argv, every in entries[:3]]}


def colors(st):
    saved = _state('colors.json')
    recent = [c for c in saved.get('recent', []) if isinstance(c, str) and len(c) == 7][:3]
    style = saved.get('style') if saved.get('style') in ('HEX', 'RGB', 'MQL5') else 'HEX'
    if recent:
        lines = [f'Format: {style}', 'Recent: ' + ' '.join(recent)]
    else:
        lines = ['Pick a colour from the screen', f'Format: {style}']
    return {'value': recent[0] if recent else None, 'lines': lines}


def updates(st):
    known = _state('updates.json')
    rows = [row for row in known.get('rows', []) if isinstance(row, list) and len(row) == 4]
    if not known.get('time'):
        return {'value': None, 'lines': ['No check yet'], 'note': 'Open the card to check'}
    lines = [f'{row[0]} {row[1]} → {row[2]}' for row in rows[:3]]
    checked = 'Checked ' + lang.strftime('%d %b %H:%M', time.localtime(known['time']))
    return {'value': f'{len(rows)} updates' if rows else 'Up to date',
            'lines': lines or ['Everything is up to date'], 'note': checked}


def wifi(st):
    from desktop_data import wifi as wifi_data
    try:
        data = wifi_data()
    except Exception:
        data = None
    if data is None:
        return {'value': None, 'lines': ['NetworkManager is not available']}
    if not data.get('on'):
        return {'value': 'Off', 'lines': ['Wi-Fi is off']}
    active = next((net for net in data.get('networks', []) if net.get('active')), None)
    if not active:
        return {'value': None, 'lines': ['Not connected', f'{len(data.get("networks", []))} networks in range']}
    lines = [_short(active['ssid'], 36), f'Signal {active["signal"]}%' + (' · secure' if active.get('secure') else '')]
    return {'value': f'{active["signal"]}%', 'lines': lines}


def bluetooth(st):
    from desktop_data import bluetooth as bt_data
    try:
        data = bt_data()
    except Exception:
        data = None
    if data is None:
        return {'value': None, 'lines': ['No Bluetooth adapter']}
    devices = data.get('devices', [])
    connected = [d for d in devices if d.get('connected')]
    ordered = connected + [d for d in devices if not d.get('connected')]
    lines = [_short(d['name'], 26) + (f' · {d["battery"]}%' if d.get('battery') else '') for d in ordered[:3]]
    return {'value': 'On' if data.get('on') else 'Off', 'lines': lines or ['No paired device']}


def weather(st):
    known = _state('weather.json')
    data, place = known.get('data'), known.get('place')
    if not data or not place:
        return {'value': None, 'lines': ['No city yet'], 'note': 'Type a city in the card'}
    from desktop_data import degrees, sky
    unit = known.get('unit') if known.get('unit') in ('C', 'F') else 'C'
    now = data['now']
    label_text, _glyph = sky(now['code'], now.get('day', True))
    lines = [_short(label_text, 34),
             f'Feels {degrees(now["feels"], unit)} · humidity {now["humid"]:.0f}%',
             _short(place.get('name', ''), 34)]
    return {'value': degrees(now['temp'], unit) + unit, 'lines': lines}


def risk(st):
    from decimal import Decimal, DecimalException
    from extra_models import lot_size
    saved = _state('risk.json')
    defaults = {'balance': '1000', 'risk': '1', 'stop': '100', 'value': '1', 'minimum': '0.01', 'step': '0.01'}
    try:
        numbers = {key: Decimal(str(saved.get(key, fallback)).replace(',', '.').replace(' ', ''))
                   for key, fallback in defaults.items()}
        if not all(value.is_finite() for value in numbers.values()):
            raise ValueError
        lots, risked, small = lot_size(**numbers)
        if numbers['step'] < 1:
            lots = lots.quantize(numbers['step'])
    except (DecimalException, ValueError, KeyError):
        return {'value': '—', 'lines': ['Check the balance, risk and stop']}
    share = risked / numbers['balance'] * 100
    return {'value': f'{lots} lots',
            'lines': [f'The smallest lot already risks {risked:.2f} ({share:.2f}%)' if small else
                      f'Loses {risked:.2f} at the stop ({share:.2f}%)',
                      f'Balance {numbers["balance"]} · risk {numbers["risk"]}% · stop {numbers["stop"]} pts']}


def power(st):
    from desktop_data import battery, power_profiles
    bat = battery()
    profile = None
    try:
        got = power_profiles()
        profile = got[0] if got else None
    except Exception:
        pass
    lines = []
    if bat:
        lines.append('Battery ' + ('charging' if bat[1] else 'on battery'))
    if profile:
        lines.append('Profile: ' + profile.replace('-', ' '))
    if not lines:
        lines.append('Lock, log out, sleep, restart, shut down')
    return {'value': f'{bat[0]}%' if bat else None, 'lines': lines}


def cat(st):
    running = bool(dl.widget_running('cat', st))
    return {'value': None, 'lines': ['Ink, the goo cat', 'On the canvas' if running else 'Not open'],
            'note': 'Drag yarn · pet · kick the ball'}


PROVIDERS = {
    'clock': clock, 'sessions': sessions, 'sysmon': sysmon, 'focus': focus,
    'notes': notes, 'todo': todo, 'map': map_preview, 'jump': jump, 'mission': mission,
    'settings': settings_preview, 'clipboard': clipboard, 'ocr': ocr, 'pin': pin,
    'shelf': shelf, 'network': network, 'mixer': mixer, 'services': services,
    'quick': quick, 'media': media, 'radar': radar, 'thermal': thermal,
    'calendar': calendar_preview, 'calc': calc, 'stopwatch': stopwatch, 'world': world,
    'procs': procs, 'layouts': layouts, 'watch': watch, 'colors': colors,
    'updates': updates, 'wifi': wifi, 'bluetooth': bluetooth, 'weather': weather,
    'risk': risk, 'power': power, 'cat': cat,
}


def live_info(type_id, st=None):
    """{'value', 'lines', 'note'} for a built-in widget; {} for user widgets or errors."""
    provider = PROVIDERS.get(type_id)
    if provider is None:
        return {}
    state = st if isinstance(st, dict) else (dl.state() or {})
    try:
        got = provider(state) or {}
    except Exception:
        return {}
    lines = []
    for line in got.get('lines', []) or []:
        text = ' '.join(str(line).split())
        if text:
            lines.append(text[:120])
    value = got.get('value')
    note = got.get('note')
    return {'value': str(value).strip()[:48] if value not in (None, '') else None,
            'lines': lines[:4],
            'note': ' '.join(str(note).split())[:80] if note else None}
