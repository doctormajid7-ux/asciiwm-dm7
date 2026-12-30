#!/usr/bin/python3
"""Weather from open-meteo.com for a city you type. Nothing is looked up until you do."""
import time

from kit import Card, GLib, Gtk, clipped, dl, empty, label, row, task
import lang
import design
from dotmatrix import LedIcon
from desktop_data import degrees, find_city, forecast, sky

card = Card('weather', 'AWM   /   OUTSIDE', 'Weather', dl.WIDGET_SIZES['weather'], close_escape=True)
STORE = dl.awm_state() / 'weather.json'

line = row(6)
city = Gtk.Entry(placeholder_text='Type your city', hexpand=True, max_length=60)
line.append(city)
unit = Gtk.Button(label='°C', tooltip_text='Celsius or Fahrenheit')
line.append(unit)
card.body.append(line)
top = row(12)
# Big dot-matrix glyph: the large LED face takes after matrix-desktop's dense
# round dot clock, so it gets its own finer grid instead of the tiny UI one.
sky_icon = LedIcon('partly_cloudy_day', 112, design.LED_SOFT, glow=False, grid=19)
top.append(sky_icon)
side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=2)
temp = label('', 'big')
text, feels, air = clipped('', 'title'), clipped('', 'small'), clipped('', 'small')
for w in (temp, text, feels, air):
    side.append(w)
top.append(side)
card.body.append(top)
days = Gtk.Grid(column_spacing=10, row_spacing=6)
card.body.append(days)
status = clipped('', 'small')
status.set_vexpand(True)
status.set_valign(Gtk.Align.END)
card.body.append(status)


def store(**change):
    dl.write_json(STORE, {**(dl.read_json(STORE, {}) or {}), **change})


def render():
    known = dl.read_json(STORE, {}) or {}
    u, data, place = known.get('unit', 'C'), known.get('data'), known.get('place')
    unit.set_label('°' + u)
    empty(days)
    if not data or not place:
        sky_icon.set_symbol('cloud')
        text.set_text('No city yet')
        status.set_text('Only the city you type is sent, to open-meteo.com')
        return
    now = data['now']
    temp.set_text(degrees(now['temp'], u))
    label_text, glyph = sky(now['code'], now['day'])
    sky_icon.set_symbol(glyph)
    text.set_text(label_text)
    feels.set_text(f'Feels like {degrees(now["feels"], u)}')
    wind = f'{now["wind"]*.621371:.0f} mph' if u == 'F' else f'{now["wind"]:.0f} km/h'
    air.set_text(f'Wind {wind} · humidity {now["humid"]:.0f}%')
    for i, d in enumerate(data['days']):
        name = 'Today' if i == 0 else lang.strftime('%a', time.strptime(d['date'], '%Y-%m-%d'))
        label_day, glyph_day = sky(d['code'])
        what = clipped(label_day, 'dim')
        rain = f'{d["rain"]:.0f}% wet' if d.get('rain') else ''
        icon = LedIcon(glyph_day, 24, design.LED_SOFT if i == 0 else design.MUTED, glow=False)
        for x, w in enumerate((icon, label(name), what, label(rain, 'small', 1), label(degrees(d['low'], u), 'dim', 1),
                               label(degrees(d['high'], u), None, 1))):
            days.attach(w, x, i, 1, 1)
    status.set_text(lang.own(f'{place["name"]} · {dl.clock_text(time.localtime(known.get("time", 0)))} · open-meteo.com'))


def refresh():
    place = (dl.read_json(STORE, {}) or {}).get('place')
    if place and time.time() - (dl.read_json(STORE, {}) or {}).get('time', 0) > 1500:
        task(lambda: forecast(place), arrived)
    return True


def arrived(data):
    if data:
        store(data=data, time=int(time.time()))
        render()
    else:
        status.set_text('Could not reach open-meteo.com')


def search(_):
    name = ' '.join(city.get_text().split())
    if not name:
        return
    status.set_text(f'Looking for {name}…')

    def found(result):
        if not result:
            status.set_text(f'Could not find {name}')
            return
        store(place=result[0], data=result[1], time=int(time.time()))
        city.set_text('')
        render()

    def look():
        place = find_city(name)
        data = place and forecast(place)
        return (place, data) if data else None
    task(look, found)


def switch(_):
    store(unit='C' if (dl.read_json(STORE, {}) or {}).get('unit') == 'F' else 'F')
    render()


city.connect('activate', search)
unit.connect('clicked', switch)
render()
refresh()
GLib.timeout_add_seconds(60, refresh)
card.present(GLib.MainLoop())
