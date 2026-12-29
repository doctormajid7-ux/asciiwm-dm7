#!/usr/bin/python3
"""Lock, log out, sleep, restart or shut down. Everything but the lock needs a second click."""
import time

from kit import Card, GLib, Gtk, Poll, dl, label, row
from desktop_data import leave, terminal_running
import design
from dotmatrix import LedIcon

SESSION = dl.is_session()
card = Card('power', 'AWM   /   SESSION', 'Power', dl.WIDGET_SIZES['power'], close_escape=True)
card.body.set_spacing(6)
CHOICES = (
    ('lock', 'Lock the screen', 'lock'),
    ('logout', 'Log out', 'logout'),
    ('sleep', 'Sleep', 'sleep'),
    ('restart', 'Restart the PC', 'restart'),
    ('off', 'Shut down', 'power'),
)
armed, shown = None, {}
note = label('', 'small', wrap=True)
note.set_margin_top(4)


def show():
    for key, text, _glyph in CHOICES:
        btn, lab, icon = shown[key]
        sure = bool(armed and armed[0] == key and time.monotonic() < armed[1])
        lab.set_label(f'Click again: {text}' if sure else text)
        (btn.add_css_class if sure else btn.remove_css_class)('armed')
        icon.set_color(design.LED_SOFT if sure else design.TEXT)


def press(key):
    global armed
    if key != 'lock' and not (armed and armed[0] == key and time.monotonic() < armed[1]):
        armed = key, time.monotonic() + 5
        show()
        return
    armed = None
    show()
    poll.tick(lambda: leave(key))


for key, text, glyph in CHOICES:
    btn = Gtk.Button(css_classes=['row-item'])
    content = row(10)
    content.set_hexpand(True)
    content.set_halign(Gtk.Align.FILL)
    icon = LedIcon(glyph, 16, design.TEXT)
    lab = label(text)
    lab.set_hexpand(True)
    content.append(icon)
    content.append(lab)
    btn.set_child(content)
    btn.connect('clicked', lambda _, k=key: press(k))
    card.body.append(btn)
    shown[key] = btn, lab, icon
card.body.append(note)


def draw(running, done):
    if done is False:
        note.set_text('The system refused.' if SESSION else 'The system refused. Try it from your desktop menu.')
    else:
        note.set_text('MT5 is running. Log out, sleep, restart and shut down all stop your EA.' if running else
                      'Save your work first.' if SESSION else 'Applies to the whole PC, not only AsciiWm. Log out closes every app.')
    (note.add_css_class if running or done is False else note.remove_css_class)('warn')
    show()


poll = Poll(3, lambda: terminal_running(dl.prefs().get('mt5_prefix')), draw)
card.present(GLib.MainLoop())
