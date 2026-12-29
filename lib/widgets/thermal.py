#!/usr/bin/python3
import time

from kit import Card, GLib, Gtk, Poll, dl, empty, label, row
from desktop_data import Graphics, sensors
import design
from dotmatrix import DotBar, LedIcon

card = Card('thermal', 'AWM   /   HARDWARE', 'Thermals & power', dl.WIDGET_SIZES['thermal'], close_escape=True)


def line(name, where=None, symbol=None):
    box = row(8)
    if symbol:
        box.append(LedIcon(symbol, 13, design.LED_SOFT, glow=False))
    text = label(name, 'tiny')
    text.set_hexpand(True)
    value = label('—', 'title', 1)
    box.append(text)
    box.append(value)
    (where or card.body).append(box)
    return value


def tone(lab, on):
    (lab.add_css_class if on else lab.remove_css_class)('warn')


cpu, ssd = line('CPU PACKAGE', symbol='cpu'), line('SSD · HOTTEST', symbol='ram')
card.body.append(Gtk.Separator())
boards = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
card.body.append(boards)
card.body.append(Gtk.Separator())
battery = line('BATTERY', symbol='battery')
battery_bar = DotBar(0.0, height=8)
card.body.append(battery_bar)
health = label('', 'small')
card.body.append(health)


def bar(part, warn=False, where=None):
    b = DotBar(part, height=9)
    b.set_warn(warn)
    (where or boards).append(b)
    return b


def draw_boards(cards):
    empty(boards)
    if not cards:
        boards.append(label('NO GRAPHICS CARD FOUND', 'tiny'))
    for c in cards:
        value = line(c['name'].upper(), boards, 'gpu')
        if c['asleep']:
            value.set_text('Asleep')
            continue
        busy, heat = c['busy'], c['heat']
        value.set_text('   '.join(filter(None, ('—' if busy is None else f'{busy*100:.0f}%',
                                                heat and f'{heat:.0f} °C', c['watts'] and f'{c["watts"]:.0f} W'))))
        tone(value, bool((heat and heat >= 80) or (busy is not None and busy >= .9)))
        bar(busy or 0, warn=bool(busy and busy >= .85))
        if c['vram']:
            used, total = c['vram']
            line('VIDEO MEMORY', boards, 'ram').set_text(f'{used/1024:.1f} / {total/1024:.1f} GiB')
            bar(used/total, warn=used/total >= .85)


def draw(data, _):
    stats, cards = data
    for lab, key in [(cpu, 'CPU'), (ssd, 'SSD')]:
        if key in stats:
            lab.set_text(f'{stats[key]:.0f} °C')
            tone(lab, stats[key] >= 80)
        else:
            lab.set_text('—')
            tone(lab, False)
    draw_boards(cards)
    bat = stats.get('battery')
    if bat:
        battery.set_text(f'{bat[0]}% · {bat[1]}')
        try:
            part = max(0.0, min(1.0, float(str(bat[0]).strip('%')) / 100))
        except ValueError:
            part = 0.0
        battery_bar.set_value(part)
        battery_bar.set_warn(part <= .2)
        battery_bar.set_visible(True)
    else:
        battery.set_text('—')
        battery_bar.set_visible(False)
    health.set_text(f"Full capacity: {stats['health']}% of design" if 'health' in stats else '')


graphics = Graphics()


def measure():
    if graphics.scanned is None:
        graphics.look(time.monotonic(), patient=False)
        time.sleep(.7)
    return sensors(), graphics.look(time.monotonic(), patient=False)


poll = Poll(4, measure, draw)
card.present(GLib.MainLoop())
