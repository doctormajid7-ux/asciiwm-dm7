#!/usr/bin/python3
"""Ink, the goo cat from goo-shell, in a small room as an AsciiWm canvas widget.

The pure cat and room model lives in lib/widgets/goocat.py (ported from
goo-shell's goocat extension, GPL-3.0-or-later). This file puts it in a Card,
draws Ink at home with Cairo and handles the pointer: click Ink to pet it
(hold to make it pounce), click the bed, box, window, scratching post or bowl
to send it there and act, click the yarn ball to bat it and watch Ink chase
and pounce on it. The wheel still rolls Ink over. Ink follows its own day
schedule and moves between the places it likes.
"""
import math
import time

import cairo  # noqa: F401  (Cairo context supplied by GTK)

from kit import Card, GLib, Gtk, Gdk, label, row
import awmlib as dl
import goocat as cat

card = Card('cat', 'AWM   /   GOOCAT', 'Cat', dl.WIDGET_SIZES['cat'], close_escape=True)
LOOK = cat.LOOKS['ink']
ASLEEP_WHAT = ('sleep', 'nap', 'rest')
WINDOW_YAW = -0.35
PHASE = {'sleep': 'Asleep', 'nap': 'Napping', 'rest': 'Resting', 'eat': 'Eating',
         'explore': 'Exploring', 'play': 'Playing'}
try:
    ACCENT = dl.theme_accent() or '#d99a4e'
except Exception:
    ACCENT = '#d99a4e'

area = Gtk.DrawingArea()
area.set_content_width(464)
area.set_content_height(300)
area.set_hexpand(True)
area.set_vexpand(True)
area.set_cursor(Gdk.Cursor.new_from_name('pointer'))
card.body.append(area)
foot = row(8)
status = label('', 'small')
status.set_hexpand(True)
hint = label('Click Ink to pet · click a place or yarn', 'small')
foot.append(status)
foot.append(hint)
card.body.append(foot)

state = cat.day_now()
asleep = state['what'] in ASLEEP_WHAT
perch = cat.Perch('sit')
ball = {'x': 2.0, 'vx': 0.0, 'spin': 0.0}
current_place = None
going = None
play_pending = 0
scene_y = 0.0
scene_target = 0.0
press_obj = None
hover = None
next_beat_at = cat.beat(state, time.time() * 1000)['at']
last = time.monotonic()


def unit_for(w, h):
    return max(0.1, min(w / 78.0, h / float(cat.HIGH)))


def scene_pos(widget, x, y):
    w, h = widget.get_width(), widget.get_height()
    if w <= 0 or h <= 0:
        return None
    unit = unit_for(w, h)
    oy = (h - cat.HIGH * unit) / 2
    return (x - w / 2) / unit, (y - (oy + cat.FLOOR * unit)) / unit


def target_place():
    what = state['what']
    if what == 'sleep':
        return 'bed'
    if what == 'eat':
        return 'bowl'
    return cat.place_for(state, cat.chance(state['key'], 'place'))


def set_caption():
    phase = PHASE.get(state['what'], 'Sitting').lower()
    if going:
        where = ' · walking'
    elif current_place in cat.PLACES:
        where = ' · ' + cat.PLACES[current_place].lower()
    else:
        where = ''
    status.set_text(f'Ink · {phase} · {state["mood"]}{where}')


def kick_ball(strong=True):
    direction = 1 if ball['x'] >= perch.x else -1
    if ball['x'] <= cat.ROOM_YARN_MIN + 1.0:
        direction = 1
    elif ball['x'] >= cat.ROOM_YARN_MAX - 1.0:
        direction = -1
    ball['vx'] = direction * (19.0 if strong else 16.0)
    ball['spin'] += direction * .9


def clear_move():
    """Drop the current animation so a new place starts from a clean hold."""
    if perch.move:
        perch._leave(.3)
        perch.move = None
        perch._next = None
        perch._t = 0.0
        perch._rounds = 1


def settle_place(pid):
    global current_place, scene_target
    current_place = pid
    if pid == 'yarn':
        scene_target = 0.0
    elif pid in cat.ROOM_PLACES:
        scene_target = cat.ROOM_PLACES[pid][1]
    else:
        scene_target = 0.0
    clear_move()
    what = state['what']
    if pid == 'bed':
        perch.turn(-1.0)
        if what in ('sleep', 'nap'):
            perch.hold('sleep')
        else:
            perch.hold('loaf')
            if what == 'rest':
                perch.play('knead')
    elif pid == 'box':
        perch.turn(0.0)
        perch.hold('boxed')
        if what in ('sleep', 'nap'):
            perch.play('box_doze')
    elif pid == 'window':
        perch.hold('ledge')
        perch.turn(WINDOW_YAW)
        perch.play('peer')
    elif pid == 'post':
        perch.turn(1.05)
        perch.hold('sit')
        perch.play('scratch')
    elif pid == 'bowl':
        perch.turn(0.0)
        perch.hold('sit')
        perch.play('eat')
    elif pid == 'yarn':
        perch.hold('sit')
        dx = ball['x'] - perch.x
        perch.turn(1.1 if dx >= 0 else -1.1)
        if abs(dx) <= 4.5:
            if play_pending and abs(dx) <= 3.2:
                perch.play('pounce')
            else:
                perch.play('dabLeft' if dx < 0 else 'dabRight')
    else:
        perch.hold('sit')


def go_to(pid):
    global going, current_place, scene_target, play_pending
    if pid == 'yarn':
        tx, ty = ball['x'], 0.0
    elif pid in cat.ROOM_PLACES:
        tx, ty = cat.ROOM_PLACES[pid]
    else:
        tx, ty = 0.0, 0.0
    if perch.held in cat.LAIN or perch.held in ('ledge', 'boxed', 'loaf'):
        perch.hold('sit')
    current_place = None
    dx = tx - perch.x
    if abs(dx) > 1.5:
        perch.hold('sit')
        scene_target = 0.0
        perch.walk(dx)
        going = {'place': pid, 'x': tx, 'y': ty, 'walking': True, 'at': None}
    else:
        perch.hold('sit')
        going = {'place': pid, 'x': tx, 'y': ty, 'walking': False, 'at': time.monotonic() + .3}
        if pid in ('window', 'bed'):
            scene_target = ty
    set_caption()


def arrive():
    global going
    p = going
    going = None
    if p is None:
        return
    pid = p['place']
    if pid == 'yarn' and abs(ball['x'] - perch.x) > 5.0:
        go_to('yarn')
        return
    settle_place(pid)
    set_caption()


def bat_yarn(strong=True):
    global play_pending
    kick_ball(strong)
    play_pending = 2 if strong else 1
    go_to('yarn')


def poke_place(pid):
    if pid == 'yarn':
        kick_ball(True)
        play_pending = 2
        go_to('yarn')
        return
    if pid == current_place and not going:
        if pid == 'post':
            perch.hold('sit')
            perch.play('scratch')
        elif pid == 'bowl':
            perch.hold('sit')
            perch.play('eat')
        elif pid == 'window':
            if perch.held != 'ledge':
                perch.hold('ledge')
            perch.turn(WINDOW_YAW)
            perch.play('peer')
        elif pid == 'bed':
            if perch.held == 'sleep' or state['what'] in ('sleep', 'nap'):
                perch.play('stir')
            else:
                perch.play('knead')
        elif pid == 'box':
            if perch.held == 'sleep':
                perch.hold('boxed')
            perch.play('perk')
        set_caption()
        return
    go_to(pid)


def after_move(mv):
    global play_pending
    if current_place != 'yarn' or going or perch.move or perch._left:
        return
    away = abs(ball['x'] - perch.x) > 4.5
    if away:
        if play_pending > 0:
            play_pending -= 1
        go_to('yarn')
        return
    if play_pending > 0 and mv in ('pounce', 'dabLeft', 'dabRight'):
        play_pending -= 1
        kick_ball(False)
        go_to('yarn')


def tick_ball(dt):
    vx = ball['vx']
    if vx == 0:
        return False
    x = ball['x'] + vx * dt
    if x < cat.ROOM_YARN_MIN:
        x = cat.ROOM_YARN_MIN
        vx = abs(vx) * .5
    elif x > cat.ROOM_YARN_MAX:
        x = cat.ROOM_YARN_MAX
        vx = -abs(vx) * .5
    vx *= math.exp(-2.0 * dt)
    if abs(vx) < .25:
        vx = 0.0
    ball['spin'] += (x - ball['x']) / cat.ROOM_YARN_R
    ball['x'] = x
    ball['vx'] = vx
    return True


def do_beat(now_ms):
    global next_beat_at
    b = cat.beat(state, now_ms)
    next_beat_at = b['at']
    what = state['what']
    asleep_now = what in ('sleep', 'nap')
    if current_place == 'bed':
        if asleep_now:
            perch.play(cat.quirk_for(state, b['chance'], True))
        elif what == 'rest':
            perch.play('knead' if b['chance'] < .65 else 'wash')
        else:
            perch.play(cat.quirk_for(state, b['chance'], False))
    elif current_place == 'box':
        if asleep_now:
            perch.play('box_doze')
        elif what == 'play':
            perch.play('perk' if b['chance'] < .55 else 'pounce')
        else:
            perch.play('wash')
    elif current_place == 'window':
        perch.play('peer')
    elif current_place == 'post':
        perch.play('scratch' if what == 'play' and b['chance'] < .75 else 'perk')
    elif current_place == 'bowl':
        perch.play('eat' if what == 'eat' else 'sniff')
    elif current_place == 'yarn':
        if what == 'play':
            bat_yarn(True)
        else:
            perch.play('dabLeft' if b['chance'] < .5 else 'dabRight')
    elif asleep:
        perch.play(cat.quirk_for(state, b['chance'], True))
    elif what == 'play' and b['chance'] < .35:
        bat_yarn(True)
    elif what in ('explore', 'play') and b['chance'] < .5:
        span = 22 if what == 'play' else 14
        way = 1 if cat.chance(state['key'], 'walk', b['n']) > .5 else -1
        target_x = max(-22.0, min(20.0, perch.x + way * span))
        dx = target_x - perch.x
        if abs(dx) > 1.5:
            perch.hold('sit')
            perch.walk(dx)
    else:
        perch.play(cat.quirk_for(state, b['chance'], False))


def draw(_area, cr, w, h):
    if w <= 0 or h <= 0:
        return
    unit = unit_for(w, h)
    oy = (h - cat.HIGH * unit) / 2
    lt = time.localtime()
    hour = lt.tm_hour + lt.tm_min / 60.0
    cr.save()
    cr.translate(w / 2, oy + cat.FLOOR * unit)
    cr.scale(unit, unit)
    cat.paint_room_back(cr, hour, ACCENT, hover)
    cr.restore()
    cr.save()
    cr.translate(w / 2 + perch.x * unit, oy + (cat.FLOOR + scene_y) * unit)
    cr.scale(unit, unit)
    p = perch.pose()
    items = cat.shapes(p, LOOK)
    cr.translate(0, -cat.lift(items, cat.HIGH - cat.FLOOR))
    cat.paint_cairo(cr, items)
    cr.restore()
    cr.save()
    cr.translate(w / 2, oy + cat.FLOOR * unit)
    cr.scale(unit, unit)
    cat.paint_room_front(cr, ball, ACCENT, hover)
    cr.restore()


area.set_draw_func(draw)


def pressed(_gesture, _n, x, y):
    global press_obj, hover
    pos = scene_pos(_gesture.get_widget(), x, y)
    if pos is None:
        return
    sx, sy = pos
    obj = cat.object_at(sx, sy, ball['x'])
    if obj:
        press_obj = obj
        hover = obj
    else:
        press_obj = None
        perch.press()
    area.queue_draw()


def released(_gesture, _n, x, y):
    global press_obj, hover
    if press_obj is not None:
        obj = press_obj
        press_obj = None
        pos = scene_pos(_gesture.get_widget(), x, y)
        hover = None
        if pos is not None:
            sx, sy = pos
            if cat.object_at(sx, sy, ball['x']) == obj:
                poke_place(obj)
        area.queue_draw()
        return
    perch.release()
    area.queue_draw()


click = Gtk.GestureClick()
click.set_button(1)
click.connect('pressed', pressed)
click.connect('released', released)
area.add_controller(click)


def pointer(controller, x, y):
    global hover
    widget = controller.get_widget()
    w, h = widget.get_width(), widget.get_height()
    pos = scene_pos(widget, x, y)
    if pos is None:
        return
    sx, sy = pos
    obj = cat.object_at(sx, sy, ball['x'])
    if obj != hover:
        hover = obj
    unit = unit_for(w, h)
    oy = (h - cat.HIGH * unit) / 2
    cx = w / 2 + perch.x * unit
    cy = oy + (cat.FLOOR + scene_y - 32) * unit
    perch.look((x - cx) / (24 * unit), (y - cy) / (20 * unit))
    area.queue_draw()


def leave(_controller):
    global hover
    hover = None
    perch.look(0, 0)
    area.queue_draw()


motion = Gtk.EventControllerMotion()
motion.connect('motion', pointer)
motion.connect('leave', leave)
area.add_controller(motion)

scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)


def scrolled(_controller, _dx, dy):
    if dy:
        perch.scroll()
        area.queue_draw()
        return True
    return False


scroll.connect('scroll', scrolled)
area.add_controller(scroll)


def tick():
    global state, asleep, next_beat_at, last, going, play_pending, scene_y
    now = time.monotonic()
    dt = min(.1, max(0.0, now - last))
    last = now
    now_ms = time.time() * 1000
    dirty = False

    fresh = cat.day_now()
    if fresh['key'] != state['key']:
        prev = state
        state = fresh
        asleep = state['what'] in ASLEEP_WHAT
        next_beat_at = cat.beat(state, now_ms)['at']
        if prev['what'] != state['what']:
            target = target_place()
            if going:
                if going['place'] != target:
                    go_to(target)
            elif target != current_place:
                go_to(target)
            else:
                settle_place(current_place)
        set_caption()
        dirty = True

    moving = perch.moving
    prev_move = perch.move
    perch.tick(dt)
    finished = prev_move if prev_move and not perch.move else None

    if going:
        if going['walking']:
            if not perch.move and not perch._left:
                arrive()
        elif now >= going['at']:
            arrive()
    if finished:
        after_move(finished)
    if (current_place == 'yarn' and not going and not perch.move and not perch._left
            and abs(ball['x'] - perch.x) > 4.5):
        go_to('yarn')

    if abs(scene_target - scene_y) > .02:
        scene_y += (scene_target - scene_y) * min(1.0, dt * 7.0)
        dirty = True
    else:
        scene_y = scene_target

    if tick_ball(dt):
        dirty = True

    if now_ms >= next_beat_at and not perch.move and not perch._left and not going:
        do_beat(now_ms)
        set_caption()
        dirty = True

    if moving or perch.moving or dirty:
        area.queue_draw()
    return True


# Start Ink where its current phase likes to be.
_start = target_place()
if _start in cat.ROOM_PLACES:
    perch.x, scene_y = cat.ROOM_PLACES[_start][0], cat.ROOM_PLACES[_start][1]
elif _start == 'yarn':
    perch.x, scene_y = ball['x'], 0.0
else:
    _start = None
scene_target = scene_y
settle_place(_start)
set_caption()
GLib.timeout_add(33, tick)
card.present(GLib.MainLoop())
