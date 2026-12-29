#!/usr/bin/python3
from kit import Card, GLib, Gtk, Poll, buttons, dl, label, row
from desktop_data import change, controls
import design
from dotmatrix import DotBar, LedIcon

card = Card('quick', 'AWM   /   DEVICE', 'Quick controls', dl.WIDGET_SIZES['quick'], close_escape=True)


def tone(lab, on):
    (lab.add_css_class if on else lab.remove_css_class)('warn')


def meter(title, symbol):
    head = row(8)
    head.append(LedIcon(symbol, 14, design.LED_SOFT, glow=False))
    name = label(title, 'tiny')
    name.set_hexpand(True)
    text = label('—', 'mid', 1)
    head.append(name)
    head.append(text)
    bar = DotBar(0.0, height=9)
    card.body.append(head)
    card.body.append(bar)
    return text, bar


mute_targets = {}


def do(key):
    desired = mute_targets.get(key)
    poll.tick(lambda: change(key, desired))


speaker, volume = meter('SPEAKERS', 'volume')
box, sound = buttons(('−5%', lambda: do('quieter')), ('Mute', lambda: do('speaker')), ('+5%', lambda: do('louder')))
card.body.append(box)
mic_icon = LedIcon('mic', 14, design.LED_SOFT, glow=False)
mic_label = label('Microphone')
mic_row = row(6)
mic_row.set_halign(Gtk.Align.CENTER)
mic_row.append(mic_icon)
mic_row.append(mic_label)
mic = Gtk.Button(child=mic_row)
mic.connect('clicked', lambda _: do('mic'))
card.body.append(mic)
card.body.append(Gtk.Separator())
screen, brightness = meter('DISPLAY', 'brightness')
box, light = buttons(('Dim −5%', lambda: do('dimmer')), ('Brighten +5%', lambda: do('brighter')))
card.body.append(box)
status = label('', 'small', .5)
card.body.append(status)


def draw(data, ok):
    out, source, level = data
    mute_targets['speaker'] = not out[1] if out else None
    mute_targets['mic'] = not source[1] if source else None
    if out:
        speaker.set_text(('Muted · ' if out[1] else '') + f'{out[0]}%')
        speaker.set_css_classes(['mid'])
    else:
        speaker.set_text('Unavailable')
        speaker.set_css_classes(['small'])
    tone(speaker, bool(out and out[1]))
    volume.set_value(min(1, out[0]/100) if out else 0)
    volume.set_warn(bool(out and out[1]))
    sound[1].set_label('Unmute' if out and out[1] else 'Mute')
    for button in sound:
        button.set_sensitive(out is not None)
    if source:
        muted = bool(source[1])
        mic_label.set_text(('Mic muted  ·  Unmute' if muted else 'Mic on  ·  Mute'))
        mic_icon.set_symbol('mic_off' if muted else 'mic')
        mic_icon.set_color(design.WARN if muted else design.LED_SOFT)
    else:
        mic_label.set_text('Mic unavailable')
        mic_icon.set_symbol('mic_off')
        mic_icon.set_color(design.MUTED)
    mic.set_sensitive(source is not None)
    if level is not None:
        screen.set_text(f'{level}%')
        screen.set_css_classes(['mid'])
    else:
        screen.set_text('Unavailable')
        screen.set_css_classes(['small'])
    tone(screen, level is not None and level < 15)
    brightness.set_value(min(1, level/100) if level is not None else 0)
    brightness.set_warn(level is not None and level < 15)
    for button in light:
        button.set_sensitive(level is not None)
    if ok is False:
        status.set_text('Change failed · check device permissions')
    elif ok or not status.get_text():
        status.set_text('System controls · changes affect all apps')


poll = Poll(3, controls, draw)
card.present(GLib.MainLoop())
