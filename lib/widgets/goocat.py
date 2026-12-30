"""Ink, the goo cat: pure model, drawing and day schedule (no GTK here).

Ported to Python from goo-shell's goocat extension for the AsciiWm canvas:
  https://github.com/exoxeph/goo-shell
  extensions/goocat@local/cat/{draw,moves,house,size,brain}.js,
  extensions/goocat@local/{perch,day}.js

goo-shell is Copyright its authors (exoxeph and contributors) and licensed
GPL-3.0-or-later, like this project. The geometry, moves and Cairo output are
kept close to the original so the cat keeps its look and its way of moving.
Besides the pure model, this module holds the small day schedule and the perch
state used by widgets/cat.py. Units: the cat sits about 45 high, y = 0 is the
floor; WIDE/HIGH/FLOOR are the picture box in the same units.
"""
from __future__ import annotations

import hashlib
import math
import time
from datetime import datetime, timedelta

TAU = math.pi * 2
PI = math.pi
sin, cos, sqrt, exp, floor, ceil = math.sin, math.cos, math.sqrt, math.exp, math.floor, math.ceil
max, min, hypot = max, min, math.hypot

WIDE, HIGH, FLOOR, DEEP = 100, 84, 76, 26

TILT = 0.36
ST = sin(TILT)
CT = cos(TILT)

SHAPE = dict(rimWidth=1.5, head=10.4, wide=1.05, torso=7, leg=2.7, ear=1.4, tail=1.9, tip=1, eyeSize=3.3)
LOOKS = {
    'ink': {**SHAPE, 'label': 'Ink', 'body': '#101014', 'rim': '#f4f4f6', 'line': '#4a4a55', 'eye': '#f7f7f2'},
    'snow': {**SHAPE, 'label': 'Snow', 'body': '#f7f7f5', 'rim': '#17171b', 'line': '#b4b4c0', 'eye': '#17171b'},
}


# ---------------------------------------------------------------------------
# Poses and moves (cat/moves.js)

def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def smooth(t):
    return t * t * (3 - 2 * t)


def bump(t, a, b):
    if t <= a or t >= b:
        return 0.0
    return sin((t - a) / (b - a) * PI) ** 2


def window01(t, a, b, c, d):
    return smooth(clamp((t - a) / (b - a))) * (1 - smooth(clamp((t - c) / (d - c))))


REST = {
    'yaw': 0, 'roll': 0, 'up': 0, 'squash': 1, 'melt': 0, 'dome': 0,
    'px': 0, 'py': 15.5, 'pz': -9, 'cx': 0, 'cy': 16.5, 'cz': 7, 'hx': 0, 'hy': 30, 'hz': 14,
    'hyaw': 0, 'hpitch': 0, 'hroll': 0, 'earL': 0, 'earR': 0,
    'flx': 5.2, 'fly': 3, 'flz': 9.5, 'frx': -5.2, 'fry': 3, 'frz': 9.5,
    'blx': 5.8, 'bly': 3, 'blz': -11, 'brx': -5.8, 'bry': 3, 'brz': -11,
    'tl': 0.55, 'tc': 0.17, 'ts': 0, 'tsc': 0, 'tw': 0.08, 'tp': 0,
    'open': 1, 'smile': 0, 'lookx': 0, 'looky': 0, 'mouth': 0,
    'motex': 0, 'motey': 0, 'mote': 0, 'hum': 0, 'puff': 0, 'hang': 0, 'daze': 0, 'zz': 0, 'fx': 0,
}


def pose(over=None, base=REST):
    out = dict(base)
    if over:
        out.update(over)
    return out


SIT = pose(dict(py=9.5, pz=-6, cy=18.2, cz=2.4, hy=31.8, hz=7, flz=8, frz=8, flx=3.7, frx=-3.7,
                blx=8.6, brx=-8.6, blz=2, brz=2, tl=-1.05, tc=0.18, ts=1.05, tsc=0.36, tw=0))


def sit(over=None):
    return pose(over, SIT)


SPHINX = sit(dict(py=8.6, pz=-8, cy=9.6, cz=4, hy=22, hz=10, flz=16, frz=16, flx=4.4, frx=-4.4,
                  blx=8.4, brx=-8.4, blz=-4, brz=-4, tl=-0.9, tc=0.13, ts=1.0, tsc=0.34))
CURL = sit(dict(px=9, py=9.4, pz=-5, cx=-1, cy=8.2, cz=-3, hx=-8.5, hy=11.5, hz=6, hyaw=0.1, hroll=0.3, hpitch=0.2,
                earL=0.2, earR=0.25, flx=1, frx=-5, flz=7, frz=8, blx=13, brx=5, blz=4, brz=5,
                tl=-0.7, tc=0.08, ts=1.2, tsc=0.46, open=0))
SPRAWL = pose(dict(roll=PI / 2, up=-7, py=15, cy=17, cz=7, hx=2.6, hy=28, hz=12, hroll=-0.6, hpitch=0.1,
                   flx=3, flz=13, fly=2, frx=-4, frz=9, fry=-1, blx=3, blz=-14, bly=2, brx=-4, brz=-10,
                   bry=-1, tl=0.15, tc=-0.05, ts=0.2, tsc=0.1, earL=0.35, earR=0.5, tw=0))

LOAF = pose(dict(py=9.4, pz=-6.5, cy=10.2, cz=2.5, hy=23.5, hz=8.5, flz=7, frz=7, flx=3, frx=-3, open=0.62,
                 tl=-0.85, ts=1.2, tsc=0.42), SPHINX)
LEDGE = pose(dict(py=8.8, pz=-9, cy=9.4, cz=4, hy=21.5, hz=11.5, hpitch=0.08, open=0.7,
                  tl=-0.25, tc=-0.24, ts=0, tsc=0, hang=1), SPHINX)
LOW = pose(dict(py=9, cy=9, hy=18, hz=6, flz=8, frz=8, looky=0.4), SPHINX)

WRAPS = {'yaw', 'roll', 'hroll', 'hyaw'}


def mix(a, b, t, turns=False):
    out = {}
    for key in REST:
        d = b[key] - a[key]
        if turns and key in WRAPS:
            d = math.atan2(sin(d), cos(d))
        out[key] = a[key] + d * t
    return out


LATE = {
    'cx': .03, 'cy': .03, 'cz': .02, 'hx': .05, 'hy': .05, 'hz': .04, 'hroll': .06, 'hpitch': .05,
    'earL': .1, 'earR': .1, 'tl': .09, 'tc': .17, 'ts': .12, 'tsc': .2,
}
END = 0.9
LANDS = 0.42


def through(seconds, stops, more=None):
    at = [t * END for t, _ in stops]
    n = len(stops)
    lines = []
    for key in REST:
        v = [p[key] for _, p in stops]
        if all(k == v[0] for k in v):
            continue
        rate = [(v[i + 1] - v[i]) / (at[i + 1] - at[i]) for i in range(n - 1)]
        slope = [0.0] * n
        for i in range(1, n - 1):
            a, b = rate[i - 1], rate[i]
            if a * b > 0:
                h = at[i] - at[i - 1]
                k = at[i + 1] - at[i]
                w = 2 * k + h
                u = k + 2 * h
                slope[i] = (w + u) / (w / a + u / b)
        lines.append((key, v, slope, LATE.get(key, 0) / seconds))

    def move(t):
        p = dict(stops[0][1])
        for key, v, slope, late in lines:
            u = clamp(t - late, 0, at[-1])
            i = 0
            while i < n - 2 and u >= at[i + 1]:
                i += 1
            h = at[i + 1] - at[i]
            s = (u - at[i]) / h
            s2 = s * s
            s3 = s2 * s
            p[key] = (v[i] * (2 * s3 - 3 * s2 + 1) + slope[i] * h * (s3 - 2 * s2 + s)
                      + v[i + 1] * (3 * s2 - 2 * s3) + slope[i + 1] * h * (s3 - s2))
        if more is not None:
            return more(p, t / END, t)
        return p
    return move


def give(t, src, seconds, size, beat=0.24):
    if t < src:
        return 0.0
    return -size * sin((t - src) * seconds / beat * TAU) * exp(-(t - src) * seconds * 7)


def blink(t, at, wide=0.03):
    return 1 - 0.95 * bump(t, at - wide, at + wide)


def _step(phase, reach, floor_, lift):
    phase -= floor(phase)
    if phase < floor_:
        return [reach * (1 - 2 * phase / floor_), 0.0]
    u = (phase - floor_) / (1 - floor_)
    return [reach * (2 * smooth(u) - 1), sin(u ** 0.72 * PI) * lift]


def _pace(spec, seconds):
    return 2 * spec['reach'] / (spec['floor'] * seconds)


STROLL = dict(reach=6, floor=0.64, lift=4.6)
DASH = dict(reach=11, floor=0.32, lift=6)


def stroll(t):
    p = pose(dict(tl=0.95, tc=0.07, tw=0.13, tp=t * TAU, hy=28.6, hz=16.5))
    for leg, at in (('bl', 0), ('fl', .22), ('br', .5), ('fr', .72)):
        z, y = _step(t + at, STROLL['reach'], STROLL['floor'],
                     STROLL['lift'] if leg[0] == 'f' else STROLL['lift'] * .8)
        p[leg + 'z'] += z
        p[leg + 'y'] += y
        p[leg + 'x'] *= .72
    a = t * TAU
    p['px'] = sin(a + .4) * 1.5
    p['cx'] = sin(a - 1.1) * 1.1
    p['hx'] = sin(a - 1.5) * .35
    p['py'] += cos(2 * a + .5) * .55
    p['cy'] += cos(2 * a - .9) * .8
    p['hy'] += cos(2 * a - 1.4) * .3
    p['hpitch'] = .03 + cos(2 * a - 1.6) * .03
    p['hroll'] = -sin(a - 1.1) * .03
    p['ts'] = sin(a - .6) * .18
    return p


def dash(t):
    p = pose(dict(tl=.2, tc=.02, tw=.08, tp=t * TAU, earL=.5, earR=.5, hy=24.5, hz=19))
    for leg, at in (('bl', 0), ('br', .93), ('fl', .56), ('fr', .46)):
        z, y = _step(t + at, DASH['reach'], DASH['floor'], DASH['lift'])
        p[leg + 'z'] += z
        p[leg + 'y'] += y
    a = t * TAU
    s = cos(a - .35)
    p['pz'] += s * 3.6
    p['cz'] -= s * 2.6
    p['hz'] -= s * 2
    p['py'] += s * 2.4
    p['cy'] += -s * 1.2 + cos(a - 1.4) * .8
    p['hy'] += cos(a - 1.8) * 1.1
    p['hpitch'] = cos(a - 2) * .06
    p['up'] = (.5 - .5 * cos(2 * a - 1.1)) * 2.6
    p['tl'] += cos(a - 1.3) * .28
    return p


def linger(t):
    a = t * TAU
    p = pose(dict(tp=a, tw=.16, tl=.7))
    p['px'] = sin(a) * 1.1
    p['cx'] = sin(a - .5) * .7
    p['hx'] = sin(a - .8) * .4
    p['cy'] += sin(2 * a) * .4
    p['hy'] += sin(2 * a - .5) * .5
    p['earR'] = bump(t, .34, .42) * .5 + bump(t, .43, .49) * .3
    p['hyaw'] = -window01(t, .4, .5, .68, .8) * .45
    p['lookx'] = -window01(t, .38, .43, .66, .74) * .7
    p['open'] = blink(t, .45, .018) * blink(t, .86, .018)
    return p


def settle(t):
    a = t * TAU
    p = sit()
    p['cy'] += sin(2 * a) * .4
    p['hy'] += sin(2 * a - .5) * .55
    p['tsc'] += bump(t, .08, .2) * .12 + bump(t, .62, .72) * .16
    p['tl'] += bump(t, .62, .72) * .12
    p['hyaw'] = window01(t, .3, .38, .52, .62) * .4
    p['hroll'] = window01(t, .32, .42, .52, .62) * .1
    p['lookx'] = window01(t, .28, .32, .5, .57) * .7
    p['earL'] = bump(t, .24, .31) * .45
    p['open'] = blink(t, .34, .016) * blink(t, .8, .02) * blink(t, .85, .02)
    return p


def watch(t):
    a = t * TAU
    p = sit(dict(mote=1, cz=3.4, hz=8.5, hy=32.6))
    x = lambda d: sin(a - d)
    y = lambda d: sin(2 * a - d)
    p['motex'] = x(0) * 20
    p['motey'] = 13 + y(0) * 5 + sin(5 * a) * .8
    p['lookx'] = x(.12) * .9
    p['looky'] = .55 + y(.12) * .3
    p['hyaw'] = x(.45) * .42
    p['hpitch'] = -.2 - y(.45) * .09
    p['hroll'] = -x(.6) * .12
    p['hx'] = x(.5) * 1.6
    p['cx'] = x(.7) * .8
    p['fly'] += bump(t, .16, .26) * 3
    p['fry'] += bump(t, .66, .76) * 3
    p['tsc'] += sin(2 * a) * .1
    p['tl'] += bump(t, .4, .5) * .15
    p['open'] = blink(t, .5, .02)
    p['fx'] = t
    return p


_nestle_a = sit(dict(fly=6.5, hpitch=.25, hy=30, cx=-1))
_nestle_b = sit(dict(fry=6.5, hpitch=.28, hy=29.5, cx=1))
nestle = through(3, [
    (0, SIT), (.1, _nestle_a), (.2, _nestle_b), (.42, SPHINX),
    (.55, pose(dict(hyaw=-.3, open=.6), SPHINX)),
    (.74, pose(dict(px=4, hx=-4, hy=17, hyaw=0, hpitch=.1, hroll=.12, open=.25, cy=8.4), SPHINX)),
    (1, CURL),
])


def doze(t):
    p = pose(dict(zz=1, fx=t), CURL)
    breath = sin(t * PI) ** 2
    p['cy'] += breath * 1.3
    p['py'] += breath * 1
    p['hy'] += breath * .45
    p['squash'] = 1 + breath * .012
    p['earL'] += bump(t, .5, .57) * .45 + bump(t, .58, .64) * .3
    p['tsc'] -= bump(t, .62, .78) * .06
    return p


_yawning = pose(dict(hy=23.5, hz=9.5, hpitch=-.42, open=.05, mouth=1, earL=.7, earR=.7), SPHINX)
_rouse_a = pose(dict(hx=-6, hy=18, hyaw=.1, hroll=.08, hpitch=0, open=.35), CURL)
_rouse_b = pose(dict(open=.5), SPHINX)


def _rouse_more(p, t, raw):
    shake = window01(t, .76, .8, .88, .98) * sin(t * 2.9 * TAU * 5.5)
    p['hroll'] += shake * .2
    p['earL'] += shake * .35
    p['earR'] -= shake * .35
    return p


rouse = through(2.9, [
    (0, CURL), (.16, _rouse_a), (.32, _rouse_b), (.42, _yawning), (.52, _yawning),
    (.62, pose(dict(open=.7), SPHINX)), (.78, sit(dict(hy=30.5))), (1, SIT),
], _rouse_more)


def _dab(side):
    x = 1 if side == 'fl' else -1
    other = 'fr' if side == 'fl' else 'fl'
    up = sit({side + 'x': 14 * x, side + 'y': 19, side + 'z': 11, other + 'x': -2 * x,
              'cx': -2.2 * x, 'px': -.8 * x, 'hx': -2 * x, 'hyaw': .2 * x, 'hroll': -.16 * x, 'looky': -.4, 'hz': 8.5})
    high = pose({side + 'x': 16 * x, side + 'y': 26, side + 'z': 10}, up)
    down = pose({side + 'x': 5 * x, side + 'y': 4, side + 'z': 25, 'cz': 6, 'cy': 16, 'hz': 13, 'hy': 27.5,
                 'hpitch': .24, 'hroll': -.05 * x, 'hyaw': .1 * x, 'earL': .4, 'earR': .4}, up)
    back = pose({side + 'y': 9, side + 'z': 14}, up)

    def more(p, t, raw):
        p['puff'] = window01(t, LANDS - .02, LANDS, .5, .72)
        p['fx'] = clamp((t - LANDS) / .3)
        p['lookx'] = 0
        return p
    return through(.95, [(0, SIT), (.2, up), (.34, high), (LANDS / END, down), (.56, down), (.74, back), (1, SIT)], more)


dabLeft = _dab('fl')
dabRight = _dab('fr')

_crouch = pose(dict(py=11.5, pz=-9, cy=8.8, cz=5, hy=16.5, hz=14, flz=12, frz=12, blz=-8, brz=-8,
                    tl=-.15, tc=.02, looky=.2, earL=.12, earR=.12))
_spring = pose(dict(up=9, py=16, pz=-9, cy=21, cz=7, hy=31, hz=16, hpitch=.22, fly=19, fry=19, flz=18, frz=18,
                    blz=-17, brz=-17, bly=1, bry=1, tl=.7, tc=-.06, earL=.4, earR=.4))
_caught = pose(dict(py=16, pz=-7, cy=10.5, cz=10, hy=19, hz=19.5, hpitch=.42, flz=21, frz=21, flx=4.4, frx=-4.4,
                    blz=-7, brz=-7, tl=.95, tc=.08, earL=.3, earR=.3, looky=-.6))


def _pounce_more(p, t, raw):
    sway = window01(t, .12, .17, .28, .33) * sin(t * 1.9 * TAU * 4.2)
    p['px'] += sway * 2
    p['ts'] += sway * .4
    p['squash'] += give(t, .49, 1.9, .13)
    p['puff'] = window01(raw, .42, .45, .5, .64)
    p['fx'] = clamp((raw - .42) / .22)
    return p


pounce = through(1.9, [
    (0, SIT), (.13, _crouch), (.32, _crouch), (.4, _spring), (.49, _caught), (.66, _caught),
    (.82, pose(dict(hy=26), REST)), (1, SIT),
], _pounce_more)


def _rubbing(side):
    return pose({'yaw': side * .62, 'cx': side * 2.4, 'px': -side * 1, 'hx': side * 6.5, 'hy': 29, 'hz': 13,
                 'hroll': -side * .5, 'hyaw': side * .15, 'hpitch': -.14, 'py': 17.5, 'cy': 17,
                 'tl': 1.25, 'tc': .03, 'smile': 1, ('earL' if side > 0 else 'earR'): .75})


def _rub_more(p, t, raw):
    on = window01(t, .18, .3, .78, .94)
    p['cx'] += sin(t * 3 * TAU * 11) * .22 * on
    p['ts'] += sin(t * 3 * TAU * 9) * .07 * on
    p['hum'] = on
    p['fx'] = t * 3
    return p


rub = through(3, [
    (0, SIT), (.17, pose(dict(py=17, tl=1.1, tc=.05, smile=.4))), (.3, _rubbing(1)),
    (.42, pose(dict(hy=31.5, hx=7.5, hroll=-.66), _rubbing(1))), (.58, _rubbing(-1)),
    (.72, pose(dict(hy=31.5, hx=-7.5, hroll=.66), _rubbing(-1))),
    (.87, sit(dict(smile=.9, hy=32.4))), (1, SIT),
], _rub_more)

_bow = pose(dict(py=19, pz=-11, cy=8.2, cz=6, hy=16, hz=14, hpitch=-.3, flz=23, frz=23, flx=6, frx=-6,
                 tl=1.15, tc=.08, open=.05, earL=.45, earR=.45))


def _lean(side):
    return pose({'pz': -5, 'py': 14.5, 'cz': 11, 'cy': 18.5, 'hy': 33, 'hz': 19, 'hpitch': -.16,
                 'flz': 11, 'frz': 11, side + 'z': -23, side + 'y': 6, 'open': .3, 'tl': .35, 'tc': .03})


def _limber_more(p, t, raw):
    p['mouth'] *= window01(t, .3, .42, .48, .55)
    shiver = window01(t, .36, .42, .48, .53) * sin(t * 3.6 * TAU * 10)
    p['cy'] += shiver * .18
    p['tl'] += shiver * .04
    return p


limber = through(3.6, [
    (0, SIT), (.09, REST), (.26, _bow),
    (.46, pose(dict(pz=-13, hy=15, hpitch=-.5, mouth=1, flz=25, frz=25), _bow)),
    (.6, _lean('bl')), (.68, _lean('bl')), (.78, _lean('br')), (.85, _lean('br')), (1, SIT),
], _limber_more)

_side = pose(dict(roll=PI / 2), SPRAWL)
_other = pose(dict(SPRAWL, roll=PI * 1.5, hx=-2.6, hroll=.6, flx=4, frx=-3, blx=4, brx=-3))
_on_back = pose(dict(roll=PI, up=-4.5, py=16, cy=17, hy=17, hz=18, hroll=PI, hpitch=-.1, fly=1, fry=4,
                     flz=9, frz=12, flx=8, frx=-8, bly=3, bry=1, blz=-14, brz=-17, blx=10, brx=-9,
                     tl=.3, tc=-.03, ts=.3, earL=.4, earR=.4, smile=1))


def _tumble_more(p, t, raw):
    on = window01(t, .36, .42, .6, .68)
    s = sin(t * 2.8 * TAU * 1.7)
    q = sin(t * 2.8 * TAU * 1.7 + 1.6)
    p['px'] += s * 3 * on
    p['cx'] -= s * 3 * on
    p['hx'] -= q * 3 * on
    p['hroll'] += q * .25 * on
    p['fly'] += s * 3 * on
    p['fry'] -= s * 3 * on
    p['bly'] -= q * 3 * on
    p['bry'] += q * 3 * on
    p['roll'] %= TAU
    p['hroll'] %= TAU
    return p


tumble = through(2.8, [
    (0, SIT), (.13, pose(dict(cx=-2, hx=-4, hroll=.2), SPHINX)), (.26, pose(dict(hroll=.4), _side)),
    (.38, _on_back), (.64, _on_back), (.77, pose(dict(hroll=TAU - .4), _other)),
    (.89, pose(dict(roll=TAU, hroll=TAU), SPHINX)), (1, sit(dict(roll=TAU, hroll=TAU))),
], _tumble_more)


def _perk_pose():
    return sit(dict(hy=36.5, cy=20.5, hz=6, earL=-.18, earR=-.18, tl=-.6))


perk = through(1.5, [
    (0, SIT), (.12, sit(dict(earL=-.15, earR=-.15, hy=31))), (.3, _perk_pose()),
    (.55, sit(dict(hy=35, cy=19.8, hroll=.16, earL=-.15, earR=-.15, smile=.3))),
    (.74, sit(dict(hy=33, hroll=.1, smile=1))), (1, SIT),
])

# House moves we use without the furniture (cat/house.js).

_licking = sit(dict(frx=-2.6, fry=22, frz=14.5, flx=1, cx=1, hx=-.6, hy=28.6, hz=10.5, hpitch=.34, hyaw=-.12, open=.12))
_wash_over = sit(dict(frx=-9.5, fry=37, frz=11, flx=1, cx=1.4, hx=1.2, hy=28.4, hz=9, hpitch=.26, hroll=.38,
                      open=0, earR=.7))
_wash_down = pose(dict(frx=-7, fry=25, frz=16, hroll=.2, earR=.25), _wash_over)


def _wash_more(p, t, raw):
    lick = window01(t, .1, .13, .32, .36) + window01(t, .74, .77, .86, .9)
    s = sin(t * 5.4 * TAU * 2.6)
    p['hpitch'] += lick * s * .07
    p['hy'] += lick * s * .5
    p['mouth'] = lick * max(0, s) * .35
    p['fry'] += lick * s * .5
    return p


wash = through(5.4, [
    (0, SIT), (.1, _licking), (.34, _licking), (.42, _wash_over), (.5, _wash_down),
    (.58, _wash_over), (.66, _wash_down), (.74, _licking), (.88, _licking), (1, SIT),
], _wash_more)


def sway(t):
    a = t * TAU
    p = sit(dict(smile=1))
    p['px'] = sin(a) * .8
    p['cx'] = sin(a - .25) * 2.2
    p['hx'] = sin(a - .5) * 4
    p['hroll'] = -sin(a - .6) * .2
    p['hy'] += sin(2 * a) * .7
    p['cy'] += sin(2 * a + .4) * .35
    p['tsc'] += max(0, sin(2 * a)) * .14
    p['tl'] += max(0, sin(2 * a)) * .12
    return p


_sniff_nose = pose(dict(pz=-8, py=14.5, cy=12.5, cz=9.5, hy=17.5, hz=21, hpitch=.28, flz=11, frz=9, tl=.5,
                        tc=.1, looky=-.4, earL=-.1, earR=-.1))


def _sniff_more(p, t, raw):
    on = window01(t, .26, .32, .46, .52) + window01(t, .62, .68, .78, .84)
    s = sin(t * 3.2 * TAU * 4)
    p['hy'] += on * s * .45
    p['hz'] += on * s * .5
    p['hpitch'] += on * s * .03
    return p


sniff = through(3.2, [
    (0, SIT), (.16, REST), (.3, _sniff_nose), (.48, _sniff_nose),
    (.56, pose(dict(hy=23, hz=17, open=.8, hpitch=.1), _sniff_nose)),
    (.66, pose(dict(hyaw=.3, hx=2.5), _sniff_nose)), (.8, pose(dict(hyaw=.3, hx=2.5), _sniff_nose)),
    (.9, REST), (1, SIT),
], _sniff_more)


def _knead_more(p, t, raw):
    a = t * TAU
    p['fly'] += max(0, sin(a)) * 4
    p['fry'] += max(0, -sin(a)) * 4
    p['flz'] -= max(0, sin(a)) * 2
    p['frz'] -= max(0, -sin(a)) * 2
    p['cx'] = -sin(a) * 1.1
    p['hx'] = -sin(a - .3) * .7
    p['cy'] += cos(2 * a) * .3
    p['hroll'] = sin(a - .4) * .05
    return p


knead_base = pose(dict(hy=20, hpitch=.14, open=.2, smile=.5, hum=.6, cy=11.5, py=10.5), SPHINX)


def knead(t):
    return _knead_more(dict(knead_base, fx=t), t, t)


_awake = pose(dict(hx=-6.5, hy=17.5, hyaw=.15, hroll=.06, hpitch=0, open=.4), CURL)


def _stir_more(p, t, raw):
    p['tsc'] -= bump(t, .3, .44) * .08
    return p


stir = through(2.6, [
    (0, CURL), (.24, _awake), (.44, _awake), (.54, pose(dict(open=0), _awake)),
    (.64, pose(dict(open=.3, smile=.2), _awake)), (1, CURL),
], _stir_more)


def gaze(t):
    a = t * TAU
    p = sit(dict(hpitch=-.12, tl=-.7, ts=.5, tsc=.16))
    p['hyaw'] = sin(a) * .34
    p['hroll'] = -sin(a - .5) * .08
    p['hx'] = sin(a - .3) * .8
    p['ts'] += sin(a - .4) * .35
    p['tsc'] += sin(a - 1.1) * .09
    p['earL'] = bump(t, .2, .27) * .4
    p['earR'] = bump(t, .66, .73) * .4
    p['cy'] += sin(2 * a) * .35
    p['hy'] += sin(2 * a - .5) * .45
    return p


def peer(t):
    """Lying on the windowsill, watching the street outside."""
    a = t * TAU
    p = pose(dict(hpitch=-.06 + sin(a) * .04, hroll=sin(a - .4) * .06, open=.85), LEDGE)
    p['hyaw'] = sin(a) * .26
    p['hx'] += sin(a - .3) * .6
    p['cy'] += sin(2 * a) * .25
    p['hy'] += sin(2 * a - .4) * .3
    p['earL'] = bump(t, .18, .26) * .35
    p['earR'] = bump(t, .64, .72) * .35
    p['open'] = blink(t, .46, .018) * blink(t, .88, .016)
    p['tsc'] += sin(a * 2) * .06
    return p


def box_doze(t):
    """Napping in the cardboard box, chin near the front edge."""
    p = pose(dict(open=.06, hpitch=.12, earL=.25, earR=.3), LOW)
    breath = sin(t * PI) ** 2
    a = t * TAU
    p['cy'] += breath * .9
    p['py'] += breath * .5
    p['hy'] += breath * .35
    p['squash'] = 1 + breath * .012
    p['earL'] += bump(t, .5, .57) * .3
    p['earR'] += bump(t, .66, .72) * .2
    p['hroll'] += sin(a) * .03
    return p


def _eat_more(p, t, raw):
    on = window01(t, .14, .22, .78, .88)
    chew = sin(t * TAU * 6)
    p['hpitch'] += chew * .05 * on
    p['hy'] += -abs(chew) * .45 * on
    p['mouth'] = .35 * max(0, chew) * on
    p['earR'] += bump(t, .42, .5) * .35
    return p


_eat_down = pose(dict(py=8.8, pz=-7, cy=10.5, cz=4, hy=16, hz=15, hpitch=.58, flz=12.5, frz=12.5,
                      flx=4.2, frx=-4.2, blx=8.4, brx=-8.4, blz=2, brz=2,
                      tl=-.85, tc=.1, ts=.95, tsc=.32, open=.35, earL=.12, earR=.12), SPHINX)

eat = through(3.2, [
    (0, SIT), (.16, _eat_down), (.72, _eat_down), (.88, sit(dict(open=.55, smile=.2))), (1, SIT),
], _eat_more)


_scratch_up = pose(dict(py=9, pz=-5, cy=17.5, cz=8, hy=29.5, hz=12, hpitch=-.18,
                        flx=3.2, fly=19, flz=10.5, frx=-3.2, fry=16, frz=10.5,
                        blx=5.6, bly=3, blz=-2, brx=-5.6, bry=3, brz=-2,
                        tl=-.5, tc=.12, ts=.9, tsc=.2, earL=.08, earR=.08, open=.72, smile=.25), SIT)


def _scratch_more(p, t, raw):
    on = window01(t, .14, .24, .76, .9)
    a = sin(t * TAU * 7)
    p['fly'] += max(0, a) * 3.8 * on
    p['fry'] += max(0, -a) * 3.8 * on
    p['flz'] -= max(0, a) * 1.4 * on
    p['frz'] -= max(0, -a) * 1.4 * on
    p['cx'] += a * .55 * on
    p['hx'] += a * .45 * on
    p['hroll'] += a * .05 * on
    return p


scratch = through(2.8, [
    (0, SIT), (.16, _scratch_up), (.76, _scratch_up), (.9, sit(dict(smile=.45, open=.8))), (1, SIT),
], _scratch_more)


MOVES = {
    'linger': dict(seconds=5, loop=True, at=linger),
    'stroll': dict(seconds=.84, loop=True, at=stroll, speed=_pace(STROLL, .84)),
    'dash': dict(seconds=.46, loop=True, at=dash, speed=_pace(DASH, .46)),
    'settle': dict(seconds=6, loop=True, at=settle),
    'watch': dict(seconds=4.2, loop=True, at=watch),
    'nestle': dict(seconds=3, ends='doze', at=nestle),
    'doze': dict(seconds=3.4, loop=True, at=doze),
    'rouse': dict(seconds=2.9, at=rouse),
    'dabLeft': dict(seconds=.95, at=dabLeft),
    'dabRight': dict(seconds=.95, at=dabRight),
    'pounce': dict(seconds=1.9, at=pounce),
    'rub': dict(seconds=3, at=rub),
    'limber': dict(seconds=3.6, at=limber),
    'tumble': dict(seconds=2.8, at=tumble),
    'perk': dict(seconds=1.5, at=perk),
    'wash': dict(seconds=5.4, at=wash),
    'sway': dict(seconds=2.4, loop=True, at=sway),
    'sniff': dict(seconds=3.2, at=sniff),
    'knead': dict(seconds=1.1, loop=True, at=knead),
    'stir': dict(seconds=2.6, ends='doze', at=stir),
    'gaze': dict(seconds=7, loop=True, at=gaze),
    'eat': dict(seconds=3.2, at=eat),
    'scratch': dict(seconds=2.8, at=scratch),
    'peer': dict(seconds=6, loop=True, at=peer),
    'box_doze': dict(seconds=4.2, loop=True, at=box_doze),
}

HOLDS = {
    'sit': SIT,
    'alert': pose(dict(hy=33, cy=19, earL=-.12, earR=-.12), SIT),
    'flat': pose(dict(py=6, cy=6, cz=5, hy=13, hz=13, open=.5, earL=.35, earR=.35, flz=14, frz=14, flx=9,
                      frx=-9, blx=11, brx=-11, blz=-8, brz=-8, ts=.9), SIT),
    'sleep': doze(0),
    'loaf': LOAF,
    'ledge': LEDGE,
    'boxed': LOW,
    'nod': pose(dict(open=.3, hpitch=.28, hroll=.2, hy=27, hz=9, earL=.25, earR=.25), SIT),
    'gone': pose(dict(melt=1, open=0, earL=.7, earR=.7)),
}
LAIN = ('sleep',)


# ---------------------------------------------------------------------------
# Drawing (cat/draw.js + cat/paint-cairo.js)

def _mul(a, b):
    return [sum(a[r * 3 + k] * b[k * 3 + c] for k in range(3)) for r in range(3) for c in range(3)]


def _rx(a):
    return [1, 0, 0, 0, cos(a), -sin(a), 0, sin(a), cos(a)]


def _ry(a):
    return [cos(a), 0, sin(a), 0, 1, 0, -sin(a), 0, cos(a)]


def _rz(a):
    return [cos(a), -sin(a), 0, sin(a), cos(a), 0, 0, 0, 1]


def _turn(m, v):
    return [m[0] * v[0] + m[1] * v[1] + m[2] * v[2],
            m[3] * v[0] + m[4] * v[1] + m[5] * v[2],
            m[6] * v[0] + m[7] * v[1] + m[8] * v[2]]


PIVOT = 14


def bones(p, look):
    root = _mul(_ry(p['yaw']), _rz(p['roll']))
    flat = 1 - p['melt'] * .9
    spread = 1 + p['melt'] * .45
    wide = 1 / sqrt(p['squash'])

    def place(v):
        x, y, z = _turn(root, [v[0], v[1] - PIVOT, v[2]])
        return [x * spread * wide, (y + PIVOT + p['up']) * p['squash'] * flat, z * spread * wide]

    def screen(v):
        return [v[0], -v[1] * CT + v[2] * ST, v[2] * CT + v[1] * ST]

    def thin(r):
        return r * (1 - p['melt'] * .62)

    groups = {'body': [], 'head': [], 'tail': [], 'fl': [], 'fr': []}
    depth = {}

    def add(group, a, ra, b=None, rb=None):
        if b is None:
            b = a
        if rb is None:
            rb = ra
        sa, sb = screen(a), screen(b)
        x1, y1 = sa[0], sa[1]
        x2, y2 = sb[0], sb[1]
        if group == 'head':
            size = lambda r: r + (thin(r) - r) * (1 - p['dome'])
        else:
            size = thin
        groups[group].append([x1, y1, size(ra), x2, y2, size(rb)])

    T, L = look['torso'], look['leg']
    pelvis = place([p['px'], p['py'], p['pz']])
    chest = place([p['cx'], p['cy'], p['cz']])
    head = place([p['hx'], p['hy'], p['hz']])
    add('body', pelvis, T, chest, T * .94)
    add('body', chest, T * .86, head, look['head'] * .55)
    for leg, x, y, z, src in (('bl', 4.6, 0, 0, 'p'), ('br', -4.6, 0, 0, 'p'),
                              ('fl', 4, -1, 1, 'c'), ('fr', -4, -1, 1, 'c')):
        hip = [p[src + 'x'] + x, p[src + 'y'] + y - 2, p[src + 'z'] + z]
        paw = [p[leg + 'x'], p[leg + 'y'] + L - 3, p[leg + 'z']]
        knee = [(hip[0] + paw[0]) / 2 + x * .18, (hip[1] + paw[1]) / 2,
                (hip[2] + paw[2]) / 2 + (1.6 if src == 'p' else -.6)]
        h, k, f = map(place, (hip, knee, paw))
        toe = place([paw[0], paw[1] - .2, paw[2] + 1.9])
        group = leg if src == 'c' and p[leg + 'y'] > 7 else 'body'
        add(group, h, T * .62 if src == 'p' else T * .5, k, L * 1.06)
        add(group, k, L * 1.06, f, L * .95)
        add(group, f, L, toe, L * .92)
        depth[leg] = screen(f)[2]

    at = [p['px'], p['py'] + T * .3, p['pz'] - T * .72]
    before = place(at)
    last = before
    N = 7
    for i in range(N):
        up = p['tl'] + p['tc'] * i
        side = p['ts'] + p['tsc'] * i + sin(p['tp'] - i * .65) * p['tw'] * (.4 + i * .22)
        at = [at[0] + sin(side) * cos(up) * 4.1, at[1] + sin(up) * 4.1, at[2] - cos(side) * cos(up) * 4.1]
        nxt = place(at)
        nxt[1] = max(nxt[1], look['tail'] * flat - p['hang'] * 60)
        r = lambda k: look['tail'] * (1.35 - .75 * k / N)
        add('tail', last, r(i), nxt, r(i + 1))
        last = nxt
    add('tail', last, look['tip'])
    depth['tail'] = (screen(last)[2] + screen(before)[2]) / 2

    frame = _mul(root, _mul(_mul(_ry(p['hyaw']), _rx(p['hpitch'])), _rz(p['hroll'])))

    def skull(v):
        o = _turn(frame, v)
        return [head[0] + o[0],
                max(head[1] + p['melt'] * (5 + p['dome'] * 5)
                    + o[1] * (flat * .75 + .25 + p['dome'] * (.75 - flat * .75)), 1.5),
                head[2] + o[2]]

    H, W = look['head'], look['wide']
    add('head', skull([-H * (W - .86), 0, 0]), H * .88, skull([H * (W - .86), 0, 0]), H * .88)
    add('head', skull([-H * .36 * W, -H * .3, H * .24]), H * .6,
        skull([H * .36 * W, -H * .3, H * .24]), H * .6)
    add('head', skull([0, -H * .3, H * .66]), H * .4)
    for side, back in ((1, p['earL']), (-1, p['earR'])):
        long = H * .92 * look['ear'] * (1 - back * .28)
        root0 = [side * H * .56 * W, H * .56, 0]
        tip = [root0[0] + side * long * (.3 + back * .55), root0[1] + long * (.95 - back * .45),
               -long * back * .6]
        add('head', skull(root0), H * .36, skull(tip), H * .07)
    if p['melt'] > .01:
        for i in range(9):
            a = i / 9 * TAU + .3
            far = 1 + .16 * sin(i * 2.4)
            r = (3 + sin(i * 1.7) * .8) * p['melt']
            at2 = screen([cos(a) * 23 * far * p['melt'], .6, sin(a) * 23 * far * p['melt']])
            half = [at2[0] * .35, at2[1] * .35]
            groups['body'].append([at2[0], at2[1], r, half[0], half[1], r * 1.7])
    mid = [(pelvis[i] + chest[i]) / 2 for i in range(3)]
    depth['body'] = screen(mid)[2]
    depth['head'] = screen(head)[2]
    return dict(groups=groups, depth=depth, head=head, skull=skull, frame=frame, screen=screen,
                pelvis=pelvis, chest=chest)


JOIN = 3
FAR = 1e3
CELL = 1.5


def _join(a, b):
    h = JOIN - abs(a - b)
    return min(a, b) - (h * h / (4 * JOIN) if h > 0 else 0)


def sample(groups, room):
    x0 = y0 = 1e9
    x1 = y1 = -1e9
    for piece in (q for group in groups.values() for q in group):
        a, b, r, c, d, s = piece
        x0 = min(x0, a - r, c - s)
        x1 = max(x1, a + r, c + s)
        y0 = min(y0, b - r, d - s)
        y1 = max(y1, b + r, d + s)
    room += CELL * 2
    x0 -= room
    y0 -= room
    w = ceil((x1 + room - x0) / CELL) + 1
    h = ceil((y1 + room - y0) / CELL) + 1
    allv = [FAR] * (w * h)
    reach = room + JOIN
    fields = {}
    for name, pieces in groups.items():
        if not pieces:
            continue
        v = [FAR] * (w * h)
        for a, b, r, c, d, s in pieces:
            big = max(r, s) + reach
            dx, dy = c - a, d - b
            l = dx * dx + dy * dy
            i0 = max(0, floor((min(a, c) - big - x0) / CELL))
            i1 = min(w - 1, ceil((max(a, c) + big - x0) / CELL))
            j0 = max(0, floor((min(b, d) - big - y0) / CELL))
            j1 = min(h - 1, ceil((max(b, d) + big - y0) / CELL))
            for j in range(j0, j1 + 1):
                y = y0 + j * CELL
                base = j * w
                for i in range(i0, i1 + 1):
                    x = x0 + i * CELL
                    t = 0.0 if l < 1e-6 else max(0, min(1, ((x - a) * dx + (y - b) * dy) / l))
                    dist = hypot(x - a - dx * t, y - b - dy * t) - r - (s - r) * t
                    v[base + i] = _join(v[base + i], dist)
        fields[name] = dict(x0=x0, y0=y0, w=w, h=h, v=v)
        for i in range(w * h):
            allv[i] = _join(allv[i], v[i])
    return dict(all=dict(x0=x0, y0=y0, w=w, h=h, v=allv), fields=fields)


def value_at(field, x, y):
    x0, y0, w, v = field['x0'], field['y0'], field['w'], field['v']
    u = (x - x0) / CELL
    t = (y - y0) / CELL
    i = floor(u)
    j = floor(t)
    a = u - i
    b = t - j
    k = j * w + i
    return (v[k] * (1 - a) + v[k + 1] * a) * (1 - b) + (v[k + w] * (1 - a) + v[k + w + 1] * a) * b


def outline(field, level):
    x0, y0, w, h, v = field['x0'], field['y0'], field['w'], field['h'], field['v']
    nxt = {}
    where = {}

    def cut(i, j, down):
        key = (j * w + i) * 2 + down
        if key not in where:
            a = v[j * w + i] - level
            b = (v[(j + 1) * w + i] if down else v[j * w + i + 1]) - level
            t = a / (a - b)
            where[key] = [x0 + (i + (0 if down else t)) * CELL, y0 + (j + (t if down else 0)) * CELL]
        return key

    for j in range(h - 1):
        base = j * w
        below = (j + 1) * w
        for i in range(w - 1):
            a = v[base + i] < level
            b = v[base + i + 1] < level
            c = v[below + i + 1] < level
            d = v[below + i] < level
            if a == b == c == d:
                continue
            out, into = [], []
            if a != b:
                (out if a else into).append(cut(i, j, 0))
            if b != c:
                (out if b else into).append(cut(i + 1, j, 1))
            if c != d:
                (out if c else into).append(cut(i, j + 1, 0))
            if d != a:
                (out if d else into).append(cut(i, j, 1))
            if len(out) == 2 and a:
                into.reverse()
            for k in range(len(out)):
                nxt[into[k]] = out[k]
    loops = []
    while nxt:
        loop = []
        key = next(iter(nxt))
        while key in nxt:
            loop.append(where[key])
            to = nxt.pop(key)
            key = to
        if len(loop) > 5:
            loops.append(loop)
    return loops


def _ring(cx, cy, a, b, n=18):
    return [[cx + cos(i / n * TAU) * a, cy + sin(i / n * TAU) * b] for i in range(n)]


def shapes(p, look):
    out = []
    b = bones(p, look)
    groups, depth, screen = b['groups'], b['depth'], b['screen']

    def fill(paths, color, alpha=1.0):
        out.append(dict(paths=paths, fill=color, alpha=alpha, closed=True))

    def line(path, color, width, alpha=1.0):
        out.append(dict(paths=[path], stroke=color, width=width, alpha=alpha, closed=False))

    a = screen([b['pelvis'][0], 0, b['pelvis'][2]])
    c = screen([b['chest'][0], 0, b['chest'][2]])
    high = max(0, 1 - p['up'] * .05)
    long_ = hypot(c[0] - a[0], c[1] - a[1]) / 2
    for grow, alpha in ((5, .07), (2.5, .09), (0, .12)):
        fill([_ring((a[0] + c[0]) / 2, (a[1] + c[1]) / 2 + 1,
                    (long_ + look['torso'] + 1.5 + grow + p['melt'] * 8) * high,
                    (look['torso'] * .55 + grow * .6 + abs(c[1] - a[1]) / 2) * high, 24)],
             '#000000', alpha)

    sampled = sample(groups, look['rimWidth'])
    all_field, fields = sampled['all'], sampled['fields']
    solid = lambda loops: [l for l in loops if len(l) > 14]
    fill(solid(outline(all_field, look['rimWidth'])), look['rim'])
    fill(solid(outline(all_field, 0)), look['body'])

    if p['melt'] < .5:
        order = sorted(fields, key=lambda m: depth[m])
        for i in range(1, len(order)):
            front = order[i + 1:]
            back = order[:i]
            for loop in outline(fields[order[i]], 0):
                hidden = []
                for x, y in loop:
                    if value_at(all_field, x, y) > -1.6:
                        hidden.append(True)
                    elif all(value_at(fields[g], x, y) > -.5 for g in back):
                        hidden.append(True)
                    elif any(value_at(fields[g], x, y) < .3 for g in front):
                        hidden.append(True)
                    else:
                        hidden.append(False)
                start = hidden.index(True) if True in hidden else 0
                # JS: from = max(0, hidden.indexOf(true)); a missing true keeps 0
                run = []
                for k in range(len(loop) + 1):
                    n = (start + k) % len(loop)
                    if k < len(loop) and not hidden[n]:
                        run.append(loop[n])
                    elif run:
                        if len(run) > 4:
                            line(run, look['line'], .8, .9 * (1 - p['melt'] * 2))
                        run = []

    _face(p, look, b, fill, line)
    _effects(p, look, b, fill, line)
    return out


def lift(items, below):
    low = below
    for item in items:
        if item.get('fill') == '#000000':
            continue
        width = item.get('width', 0)
        for path in item['paths']:
            for _, y in path:
                low = max(low, y + width / 2)
    return low - below


def _face(p, look, b, fill, line):
    H, W = look['head'], look['wide']
    skull, frame, screen = b['skull'], b['frame'], b['screen']

    def patch(at):
        n = _turn(frame, at)
        l = hypot(*at)
        towards = (n[1] * ST + n[2] * CT) / l
        side = [at[2], 0, -at[0]]
        sl = hypot(*side) or 1
        u = [k / sl for k in side]
        v = [(at[1] * u[2] - at[2] * u[1]) / l, (at[2] * u[0] - at[0] * u[2]) / l,
             (at[0] * u[1] - at[1] * u[0]) / l]

        def to(x, y):
            pt = screen(skull([at[i] + u[i] * x + v[i] * y for i in range(3)]))
            return [pt[0], pt[1]]
        return dict(seen=towards > .12, to=to)

    def oval(s, x, y, a, b_, n):
        return [s['to'](q[0], q[1]) for q in _ring(x, y, a, b_, n)]

    S = look['eyeSize']
    for side in (1, -1):
        s = patch([side * H * .46 * W, -H * .02, H * .84])
        if not s['seen']:
            continue
        open_ = p['open'] * (1 - p['smile'])
        if open_ < .16:
            bend = 1 if p['smile'] > .5 else -1
            pts = []
            for i in range(9):
                k = i / 4 - 1
                pts.append(s['to'](k * S * .92, bend * S * .5 * (1 - k * k) - bend * S * .2))
            line(pts, look['eye'], 1.15)
        else:
            h = S * .78 * min(1, open_)
            dx = p['lookx'] * S * .3
            dy = p['looky'] * S * .3
            pts = []
            for x, y in _ring(0, 0, 1, 1, 24):
                pts.append(s['to'](dx + x * S * 1.08, dy + y * h * (1 - .28 * x * x) + x * side * S * .22))
            fill([pts], look['eye'])
    m = patch([0, -H * .36, H * .9])
    if m['seen']:
        if p['mouth'] > .08:
            fill([oval(m, 0, -H * .1 * p['mouth'], H * .2, H * .25 * p['mouth'], 20)], '#e06a86')
            fill([oval(m, 0, -H * .2 * p['mouth'], H * .12, H * .1 * p['mouth'], 12)], '#f7a3b4')
        fill([[m['to'](x * H * .085, y * H * .085 + H * .12) for x, y in
               ((-1, .5), (0, .72), (1, .5), (0, -.55))]], look['line'])


def _effects(p, look, b, fill, line):
    frac = lambda v: v - floor(v)
    hd = b['screen'](b['head'])
    hx, hy = hd[0], hd[1]
    skull, screen = b['skull'], b['screen']

    def mark(path, alpha):
        line(path, look['body'], 2.6, alpha * .8)
        line(path, look['rim'], 1.2, alpha)

    def arc(x, y, far, way, wide=.6):
        pts = []
        for i in range(7):
            a = way + (i / 6 - .5) * 2 * wide
            pts.append([x + cos(a) * far, y + sin(a) * far])
        return pts

    if p['mote'] > .02:
        x = hx + p['motex']
        y = hy - look['head'] - p['motey']
        glow = .75 + .25 * sin(p['fx'] * TAU * 6)
        for r, alpha in ((5.5, .1), (3.4, .2)):
            fill([_ring(x, y, r, r, 16)], look['eye'], alpha * glow * p['mote'])
        fill([_ring(x, y, 1.5, 1.5, 12)], look['eye'], p['mote'])
        line(_ring(x, y, 1.5, 1.5, 12) + [[x + 1.5, y]], look['body'], .5, p['mote'])
    if p['hum'] > .02:
        pt = screen(skull([0, -look['head'] * .35, look['head']]))
        x, y = pt[0], pt[1]
        left = x < hx - 1
        far = 15 if p['mouth'] > .3 else 7
        for lag in (0, .5):
            k = frac(p['fx'] - lag)
            mark(arc(x, y, 5 + k * far, (PI if left else 0) + (.35 if left else -.35), .5),
                 sin(k * PI) * .85 * p['hum'])
    if p['puff'] > .02:
        front = max(p['flz'], p['frz'])
        way = p['flx'] if p['flz'] > p['frz'] + 2 else p['frx'] if p['frz'] > p['flz'] + 2 else 0
        if p['roll'] > .5:
            pt = screen([0, 0, 4])
        else:
            pt = screen([way * cos(p['yaw']) + front * sin(p['yaw']), 0,
                         front * cos(p['yaw']) - way * sin(p['yaw'])])
        x, y = pt[0], pt[1]
        wide = 20 if p['roll'] > .5 else 6
        for side, k in ((-1, 1), (1, 1), (-.7, .6), (.7, .6)):
            r = (1 + p['fx'] * 1.5) * k
            fill([_ring(x + side * (wide + p['fx'] * 6), y - p['fx'] * 3 * k, r, r * .8, 10)],
                 look['rim'], .65 * (1 - p['fx']) * p['puff'])
    if p['daze'] > .02:
        for i in range(3):
            a = p['fx'] * 2.2 + i / 3 * TAU
            x = hx + cos(a) * look['head'] * 1.25
            y = hy - look['head'] * .9 + sin(a) * 3.4
            r = 1.7 + sin(a) * .5
            fill([_ring(x, y, r + .7, r + .7, 12)], look['body'], p['daze'])
            fill([_ring(x, y, r, r, 12)], look['rim'], p['daze'])
    if p['zz'] > .02:
        for lag in (0, .5):
            k = frac(p['fx'] + .3 + lag)
            r = 1.5 + k * 1.8
            x = hx + 5 + k * 9 + sin(k * TAU) * 1.4
            y = hy - look['head'] - 3 - k * 15
            mark([[x - r, y - r], [x + r, y - r], [x - r, y + r], [x + r, y + r]],
                 sin(k * PI) * p['zz'])


def paint_cairo(cr, items):
    """Paint shapes() with Cairo (cat/paint-cairo.js)."""
    def rgb(c):
        return tuple(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))

    cr.set_line_cap(1)   # cairo.LINE_CAP_ROUND
    cr.set_line_join(1)  # cairo.LINE_JOIN_ROUND
    cr.set_fill_rule(1)  # cairo.FILL_RULE_EVEN_ODD
    for s in items:
        alpha = max(0.0, min(1.0, s.get('alpha', 1)))
        cr.new_path()
        for path in s['paths']:
            n = len(path)
            if s.get('sharp') or n < 5:
                for i, (x, y) in enumerate(path):
                    if i:
                        cr.line_to(x, y)
                    else:
                        cr.move_to(x, y)
            else:
                def mid(i):
                    return ((path[i % n][0] + path[(i + 1) % n][0]) / 2,
                            (path[i % n][1] + path[(i + 1) % n][1]) / 2)
                closed = s.get('closed')
                if closed:
                    x, y = mid(n - 1)
                    first, stop = 0, n
                else:
                    x, y = path[0]
                    first, stop = 1, n - 1
                cr.move_to(x, y)
                for i in range(first, stop):
                    qx, qy = path[i]
                    if not closed and i == n - 2:
                        ex, ey = path[n - 1]
                    else:
                        ex, ey = mid(i)
                    cr.curve_to(x + (qx - x) * 2 / 3, y + (qy - y) * 2 / 3,
                                ex + (qx - ex) * 2 / 3, ey + (qy - ey) * 2 / 3, ex, ey)
                    x, y = ex, ey
            if s.get('closed'):
                cr.close_path()
        if s.get('fill'):
            cr.set_source_rgba(*rgb(s['fill']), alpha)
            if s.get('stroke'):
                cr.fill_preserve()
            else:
                cr.fill()
        if s.get('stroke'):
            cr.set_source_rgba(*rgb(s['stroke']), alpha)
            cr.set_line_width(s['width'])
            cr.stroke()


# ---------------------------------------------------------------------------
# Room furniture (house.js): bed, box, window, scratching post, bowl and yarn

ROOM_GROUND = 5.5
ROOM_YARN_R = 3.3
ROOM_YARN_Y = ROOM_GROUND - ROOM_YARN_R
ROOM_YARN_MIN, ROOM_YARN_MAX = -12.0, 16.5
ROOM_PLACES = {
    'bed': (-37.0, -4.5),
    'box': (31.0, 0.0),
    'window': (31.0, -28.5),
    'post': (4.5, 0.0),
    'bowl': (-19.0, 0.0),
}
ROOM_HITS = (
    ('post', (3.5, -38.5, 9.5, 45.0)),
    ('window', (11.5, -68.0, 39.0, 47.5)),
    ('box', (18.0, -13.0, 26.0, 19.5)),
    ('bowl', (-23.5, -2.0, 9.5, 9.0)),
    ('bed', (-50.0, -2.0, 26.0, 10.0)),
)
WOOD_DARK, WOOD, WOOD_HI = '#4a382d', '#6b503d', '#d2b999'
LINE_WARM = '#e0cdb2'


def object_at(sx, sy, ball_x):
    """Which room object is at scene coordinates (x from centre, y from the floor)."""
    if (sx - ball_x) ** 2 + (sy - ROOM_YARN_Y) ** 2 <= 5.2 ** 2:
        return 'yarn'
    for name, (x, y, w, h) in ROOM_HITS:
        if x <= sx <= x + w and y <= sy <= y + h:
            return name
    return None


def _rgb(c, a=1.0):
    if not isinstance(c, str) or len(c) != 7 or c[0] != '#':
        c = '#d99a4e'
    return (int(c[1:3], 16) / 255, int(c[3:5], 16) / 255, int(c[5:7], 16) / 255, a)


def _round_path(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -PI / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, PI / 2)
    cr.arc(x + r, y + h - r, r, PI / 2, PI)
    cr.arc(x + r, y + r, r, PI, 3 * PI / 2)
    cr.close_path()


def _oval(cr, cx, cy, rx, ry):
    cr.save()
    cr.translate(cx, cy)
    cr.scale(rx, ry)
    cr.new_sub_path()
    cr.arc(0, 0, 1, 0, TAU)
    cr.restore()


def _paint(cr, fill=None, stroke=None, width=.5, alpha=1.0, stroke_alpha=1.0):
    if fill:
        cr.set_source_rgba(*_rgb(fill, alpha))
        if stroke:
            cr.fill_preserve()
        else:
            cr.fill()
    if stroke:
        cr.set_source_rgba(*_rgb(stroke, stroke_alpha))
        cr.set_line_width(width)
        cr.stroke()
    cr.new_path()


def _rect(cr, x, y, w, h, fill=None, stroke=None, width=.5, r=0.0, alpha=1.0, stroke_alpha=1.0):
    if r > 0:
        _round_path(cr, x, y, w, h, r)
    else:
        cr.rectangle(x, y, w, h)
    _paint(cr, fill, stroke, width, alpha, stroke_alpha)


def _shadow(cr, cx, rx, ry=1.8):
    cr.new_path()
    _oval(cr, cx, ROOM_GROUND + .2, rx, ry)
    _paint(cr, '#000000', alpha=.32)


def paint_room_back(cr, hour=12.0, accent='#d99a4e', hover=None):
    """Wall, window and the furniture parts that stay behind Ink."""
    # Floor line and baseboard.
    cr.set_source_rgba(*_rgb('#d8c8b2', .28))
    cr.set_line_width(.45)
    cr.move_to(-62, ROOM_GROUND)
    cr.line_to(62, ROOM_GROUND)
    cr.stroke()
    cr.set_source_rgba(*_rgb('#d8c8b2', .12))
    cr.move_to(-62, ROOM_GROUND + 1.5)
    cr.line_to(62, ROOM_GROUND + 1.5)
    cr.stroke()

    # Window: night and day glass, a small skyline, clouds and curtains.
    night = hour < 5.5 or hour >= 20.5
    dusk = not night and (hour < 7.5 or hour >= 18.0)
    _rect(cr, 15, -67, 32, 39, WOOD, LINE_WARM, .55, r=1.4)
    cr.save()
    _round_path(cr, 17.4, -64.4, 27.2, 31.9, .6)
    cr.clip()
    sky = '#16233f' if night else '#b96c58' if dusk else '#7fb2d4'
    cr.rectangle(17.4, -64.4, 27.2, 31.9)
    _paint(cr, sky)
    if night:
        for sx, sy, sr in ((20, -60, .35), (24, -56, .25), (29, -61.5, .3), (34, -58, .24),
                           (38, -62.5, .32), (42.5, -58, .28), (36, -52, .22), (21, -52.5, .22)):
            cr.new_path()
            _oval(cr, sx, sy, sr, sr)
            _paint(cr, '#f0ead4', alpha=.85)
        cr.new_path()
        _oval(cr, 39.0, -55.5, 2.7, 2.7)
        _paint(cr, '#f0ead4')
        cr.new_path()
        _oval(cr, 38.1, -56.4, 2.3, 2.3)
        _paint(cr, sky)
    else:
        cr.new_path()
        _oval(cr, 39.5, -56 if not dusk else -51, 3.2, 3.2)
        _paint(cr, '#ffe4a6' if not dusk else '#ffc17c', alpha=.95)
        cr.new_path()
        _oval(cr, 39.5, -56 if not dusk else -51, 4.6, 4.6)
        _paint(cr, '#ffe4a6', alpha=.12)
        shift = (hour * 1.4) % 22
        for cx, cy, rx in ((18.5 + shift, -55, 4.2), (21.5 + shift, -54.3, 2.8),
                           (34 + shift * .7, -59.5, 3.4), (36.5 + shift * .7, -58.9, 2.4)):
            cr.new_path()
            _oval(cr, cx, cy, rx, 1.45)
            _paint(cr, '#f4f6f8', alpha=.22)
    buildings = ((-1.0, 5.8, 8.0), (4.8, 4.8, 11.0), (10.0, 6.4, 9.0),
                 (16.8, 4.6, 12.5), (21.6, 5.4, 9.5))
    for bx, bw, bh in buildings:
        _rect(cr, 17.4 + bx, -32.5 - bh, bw, bh + 1, '#172130', alpha=.88)
        for wi in range(int(bw // 2)):
            for wj in range(2):
                if (int(bx * 7) + wi + wj) % 3 != 0:
                    _rect(cr, 17.4 + bx + .7 + wi * 1.8, -32.5 - bh + 1.2 + wj * 2.6,
                          .7, 1.1, '#f0d48b', alpha=.72)
    cr.restore()
    # Frame inner edge and mullions.
    _rect(cr, 17.4, -64.4, 27.2, 31.9, None, WOOD_DARK, .8, r=.6, stroke_alpha=.8)
    cr.set_source_rgba(*_rgb(WOOD_DARK, .9))
    cr.set_line_width(1.25)
    cr.move_to(31, -64.4)
    cr.line_to(31, -32.5)
    cr.move_to(17.4, -48.5)
    cr.line_to(44.6, -48.5)
    cr.stroke()
    # Curtains and their rod.
    cr.set_source_rgba(*_rgb(LINE_WARM, .55))
    cr.set_line_width(.8)
    cr.move_to(12, -67.6)
    cr.line_to(50, -67.6)
    cr.stroke()
    cr.new_path()
    cr.move_to(14.8, -67)
    cr.curve_to(18, -61, 16, -52, 18.2, -46)
    cr.curve_to(16.5, -39, 19, -33, 16.5, -28.5)
    cr.line_to(13.6, -28.5)
    cr.line_to(13.6, -67)
    cr.close_path()
    _paint(cr, accent, accent, .45, alpha=.32, stroke_alpha=.55)
    cr.new_path()
    cr.move_to(47.2, -67)
    cr.curve_to(44, -61, 46, -52, 43.8, -46)
    cr.curve_to(45.5, -39, 43, -33, 45.5, -28.5)
    cr.line_to(48.4, -28.5)
    cr.line_to(48.4, -67)
    cr.close_path()
    _paint(cr, accent, accent, .45, alpha=.32, stroke_alpha=.55)
    # Sill (Ink can lie on its top, at y = -23).
    _rect(cr, 12, -28, 38, 5, WOOD, LINE_WARM, .55, r=1.0)
    _rect(cr, 13, -27.6, 36, .8, LINE_WARM, alpha=.18)

    # Bed: low wooden base and a soft cushion with a pillow.
    _shadow(cr, -37.0, 13.8, 2.0)
    _rect(cr, -49.5, 2.2, 25.0, 4.8, WOOD_DARK, LINE_WARM, .55, r=1.2)
    cr.new_path()
    _oval(cr, -37.0, 4.2, 12.2, 3.2)
    _paint(cr, '#7b5953', LINE_WARM, .55, stroke_alpha=.5)
    cr.new_path()
    _oval(cr, -37.0, 3.7, 10.2, 2.2)
    _paint(cr, accent, alpha=.42)
    cr.new_path()
    _oval(cr, -44.2, 2.6, 3.8, 2.1)
    _paint(cr, '#dfd1ba', LINE_WARM, .35, alpha=.9)

    # Cardboard box: the open back and dark inside.
    _shadow(cr, 31.0, 13.0, 2.0)
    _rect(cr, 19, -12, 24, 17.5, '#8b6340', LINE_WARM, .55, r=.8)
    _rect(cr, 20.6, -10.7, 20.8, 14.2, '#241a13', alpha=.96)
    _rect(cr, 20.6, -10.7, 20.8, 1.2, '#3a2a1e', alpha=.9)

    # Scratching post: weighted base, sisal pole and a pom-pom on top.
    _shadow(cr, 9.5, 5.6, 1.6)
    _rect(cr, 4.0, 2.6, 11.0, 3.2, WOOD_DARK, LINE_WARM, .55, r=1.0)
    _rect(cr, 7.6, -33.4, 3.8, 36.2, '#c4a476', WOOD_DARK, .6, r=1.1)
    for k in range(20):
        yy = -31.7 + k * 1.72
        cr.set_source_rgba(*_rgb('#8f704b', .55))
        cr.set_line_width(.32)
        cr.move_to(7.8, yy)
        cr.curve_to(8.7, yy + .35, 10.4, yy + .35, 11.2, yy)
        cr.stroke()
    cr.new_path()
    _oval(cr, 9.5, -35.3, 2.5, 2.5)
    _paint(cr, accent, LINE_WARM, .45, alpha=.92)

    # Bowl: ceramic body behind Ink's head when eating.
    _shadow(cr, -19.0, 5.2, 1.4)
    cr.new_path()
    cr.move_to(-23.4, 1.8)
    cr.curve_to(-23.0, 5.0, -21.2, 5.8, -19.0, 5.8)
    cr.curve_to(-16.8, 5.8, -15.0, 5.0, -14.6, 1.8)
    cr.close_path()
    _paint(cr, '#bdb5a7', LINE_WARM, .5)
    cr.set_source_rgba(*_rgb(accent, .75))
    cr.set_line_width(.7)
    cr.move_to(-22.7, 4.1)
    cr.curve_to(-21.0, 5.0, -17.0, 5.0, -15.3, 4.1)
    cr.stroke()


def paint_room_front(cr, ball, accent='#d99a4e', hover=None):
    """Furniture fronts, food and the yarn ball, drawn over Ink."""
    ball_x = float(ball.get('x', 2.0))
    spin = float(ball.get('spin', 0.0))

    # Bed front board.
    _rect(cr, -49.5, 4.5, 25.0, 2.4, WOOD_DARK, LINE_WARM, .45, r=.8, stroke_alpha=.7)
    _rect(cr, -48.8, 4.9, 23.6, .6, LINE_WARM, alpha=.14)

    # Box front panel and open flaps.
    cr.new_path()
    cr.move_to(19, -1.2)
    cr.line_to(14.2, -5.6)
    cr.line_to(20.2, -6.8)
    cr.line_to(26.5, -1.2)
    cr.close_path()
    _paint(cr, '#8e6742', LINE_WARM, .4, stroke_alpha=.6)
    cr.new_path()
    cr.move_to(43, -1.2)
    cr.line_to(47.8, -5.6)
    cr.line_to(41.8, -6.8)
    cr.line_to(35.5, -1.2)
    cr.close_path()
    _paint(cr, '#8e6742', LINE_WARM, .4, stroke_alpha=.6)
    _rect(cr, 19, -1.2, 24, 6.7, '#a87a4d', LINE_WARM, .6, r=.7)
    _rect(cr, 30.2, -1.2, 1.5, 6.7, '#ead4a2', alpha=.45)
    _rect(cr, 19.4, -1.0, 23.2, .55, WOOD_DARK, alpha=.5)
    cr.set_source_rgba(*_rgb(WOOD_DARK, .35))
    cr.set_line_width(.35)
    cr.move_to(23.2, 0.0)
    cr.line_to(23.2, 5.5)
    cr.stroke()

    # Bowl rim and kibble.
    cr.new_path()
    _oval(cr, -19.0, 1.9, 4.45, 1.35)
    _paint(cr, '#3d2e23', LINE_WARM, .3, stroke_alpha=.45)
    for kx, ky, kr in ((-21.4, 1.5, .62), (-20.4, 1.1, .55), (-19.3, 1.45, .66),
                       (-18.2, 1.05, .52), (-17.1, 1.45, .6), (-20.0, 1.95, .5),
                       (-18.5, 1.9, .54), (-19.4, 2.15, .45)):
        cr.new_path()
        _oval(cr, kx, ky, kr, kr * .82)
        _paint(cr, '#b47a43' if (int(kx * 10) % 2 == 0) else '#8f5d31', WOOD_DARK, .2)
    cr.new_path()
    cr.move_to(-23.4, 1.8)
    cr.curve_to(-23.0, 5.0, -21.2, 5.8, -19.0, 5.8)
    cr.curve_to(-16.8, 5.8, -15.0, 5.0, -14.6, 1.8)
    cr.curve_to(-16.5, 2.7, -21.5, 2.7, -23.4, 1.8)
    cr.close_path()
    _paint(cr, '#c8c0b2', LINE_WARM, .45)

    # Yarn ball: rolling loops, a loose strand and a soft highlight.
    cy = ROOM_YARN_Y
    _shadow(cr, ball_x, 4.2, 1.15)
    cr.set_source_rgba(*_rgb(accent, .65))
    cr.set_line_width(.55)
    cr.move_to(ball_x - 2.8, cy + 2.6)
    cr.curve_to(ball_x - 7.5, ROOM_GROUND - .5 + sin(spin) * .8,
                ball_x - 10.5, ROOM_GROUND - 1.0 - sin(spin * .7) * 1.0,
                ball_x - 13.0 + sin(spin) * 1.2, ROOM_GROUND - .7)
    cr.stroke()
    cr.new_path()
    cr.arc(ball_x, cy, ROOM_YARN_R, 0, TAU)
    _paint(cr, accent, '#2b211c', .65)
    cr.save()
    cr.translate(ball_x, cy)
    cr.rotate(spin)
    for ang in (0.0, PI / 3, 2 * PI / 3):
        cr.save()
        cr.rotate(ang)
        cr.new_path()
        _oval(cr, 0, 0, ROOM_YARN_R - .35, (ROOM_YARN_R - .35) * .34)
        cr.restore()
        cr.set_source_rgba(*_rgb('#2b211c', .5))
        cr.set_line_width(.42)
        cr.stroke()
    cr.restore()
    cr.new_path()
    _oval(cr, ball_x - 1.0, cy - 1.3, .9, .5)
    _paint(cr, '#ffffff', alpha=.35)

    # Hover outline so every object clearly answers the pointer.
    if hover == 'yarn':
        cr.save()
        cr.set_dash([2.0, 1.6])
        cr.new_path()
        cr.arc(ball_x, cy, ROOM_YARN_R + 1.3, 0, TAU)
        cr.set_source_rgba(*_rgb(accent, .8))
        cr.set_line_width(.65)
        cr.stroke()
        cr.restore()
    elif hover in ('window', 'post', 'box', 'bowl', 'bed'):
        box = {
            'window': (14.4, -67.5, 33.2, 40.5, 2.0),
            'post': (7.0, -38.0, 5.0, 41.5, 1.2),
            'box': (18.4, -12.4, 25.2, 18.0, 1.5),
            'bowl': (-23.8, 1.2, 9.6, 4.8, 1.4),
            'bed': (-50.0, 0.8, 26.0, 6.4, 2.0),
        }[hover]
        cr.save()
        cr.set_dash([2.0, 1.6])
        _round_path(cr, *box[:4], box[4])
        cr.set_source_rgba(*_rgb(accent, .8))
        cr.set_line_width(.65)
        cr.stroke()
        cr.restore()


# ---------------------------------------------------------------------------
# Day schedule (day.js)

MINUTE = 60_000
DAY = 86_400_000

PLACES = {
    'bed': 'Bed', 'box': 'Box', 'window': 'Window', 'post': 'Post',
    'bowl': 'Bowl', 'yarn': 'Yarn ball',
}

HABITS = [
    (0, 'sleep', 600, ['bed', 'box']),
    (7.75, 'eat', 20, ['bowl']),
    (8.25, 'explore', 28, []),
    (10.5, 'rest', 50, ['window', 'bed']),
    (11.5, 'explore', 30, []),
    (13, 'nap', 70, ['bed', 'box', 'window']),
    (15.5, 'explore', 28, []),
    (17.5, 'eat', 20, ['bowl']),
    (18, 'play', 25, ['yarn', 'post', 'box']),
    (19.5, 'explore', 32, []),
    (21.5, 'rest', 50, ['window', 'bed']),
    (23.25, 'sleep', 600, ['bed', 'box']),
]
DRIFT = 20
MOODS = ('lazy', 'curious', 'playful', 'grumpy')
PAUSES = {'sleep': (25, 50), 'nap': (18, 35), 'rest': (7, 13), 'eat': (4, 7),
          'explore': (4, 9), 'play': (2.5, 5)}
PACE = {'lazy': 1.35, 'curious': .9, 'playful': .75, 'grumpy': 1.15}


def chance(*of):
    """0 up to 1, always the same for the same words (deterministic)."""
    h = hashlib.sha256('|'.join(str(x) for x in of).encode()).digest()
    return int.from_bytes(h[:4], 'big') / 4294967296


def pick(items, *of):
    return items[int(chance(*of) * len(items))]


def _day_number(dt):
    return (dt.date() - dt.date().replace(1970, 1, 1)).days


def _ms(dt, base_dt, minutes):
    return (base_dt + timedelta(minutes=minutes)).timestamp() * 1000


def habits(dt):
    start = datetime(dt.year, dt.month, dt.day)
    day = _day_number(dt)
    times = []
    for i, (hours, *_rest) in enumerate(HABITS):
        drift = round((chance(day, 'drift', i) * 2 - 1) * DRIFT / 2) if i else 0
        times.append(_ms(dt, start, round(hours * 60 + drift)))
    out = []
    for n, (_hours, what, stay, likes) in enumerate(HABITS):
        out.append(dict(what=what, n=n, stay=stay, likes=likes, from_=times[n],
                        to=times[n + 1] if n + 1 < len(times) else _ms(dt, start, 1440)))
    return out


def day_now(dt=None):
    """{what, mood, place, key, from, to} for the cat's day at `dt`."""
    dt = dt or datetime.now()
    t = dt.timestamp() * 1000
    day = _day_number(dt)
    all_ = habits(dt)
    habit = all_[0]
    for h in all_:
        if h['from_'] <= t:
            habit = h
    span = habit['to'] - habit['from_']
    stays = max(1, round(span / MINUTE / habit['stay']))
    long_ = span / stays
    stay = min(stays - 1, floor((t - habit['from_']) / long_))
    mood = pick(MOODS, day, habit['n'] // 3, 'mood')
    return dict(what=habit['what'], mood=mood, place=None, likes=habit['likes'],
                key=f'{day}.{habit["n"]}.{stay}',
                from_=habit['from_'] + stay * long_, to=round(habit['from_'] + (stay + 1) * long_))


def place_for(state, r=0.5):
    """Pick one of the places the day phase likes, None for exploring."""
    what = state.get('what')
    if what == 'sleep':
        return 'bed'
    if what == 'eat':
        return 'bowl'
    likes = state.get('likes') or []
    if not likes:
        return None
    return likes[int(r * len(likes)) % len(likes)]


def beat(state, at_ms):
    """When the next little thing happens after `at_ms`, and a number to choose it by."""
    least, most = PAUSES[state['what']]
    t, n = state['from_'], 0
    while True:
        t += round((least + (most - least) * chance(state['key'], 'beat', n)) * PACE[state['mood']] * MINUTE)
        n += 1
        if t > at_ms:
            break
    return dict(at=t, n=n, chance=chance(state['key'], 'quirk', n))


# ---------------------------------------------------------------------------
# Perch (perch.js): holds a pose, plays moves, walks a little along the edge

SIDE = -0.35
SIDES = {'ledge': -1.15, 'loaf': -0.7}
WALKS = 1.35


def _near(d):
    return math.atan2(sin(d), cos(d))


class Perch:
    def __init__(self, held='sit'):
        self.held = held
        self.move = None
        self._next = None
        self.sunk = 1.0 if held == 'gone' else 0.0
        self._t = 0.0
        self._from = None
        self._blend = 1.0
        self._over = .35
        self._look = [0.0, 0.0]
        self._want = [0.0, 0.0]
        self._blink = 1.0
        self._paw = 'dabRight'
        self._since = float('inf')
        self._yaw = self._side = SIDE
        self._rounds = self._left = 0
        self.x = 0.0
        self._hold = -1.0

    def hold(self, name):
        if name not in HOLDS or name == self.held:
            return
        was = self.held
        down = name in LAIN
        up = was in LAIN
        if self.move and down == up and name != 'gone':
            self.held = name
            self.turn()
            return
        self._leave(.5 if was == 'gone' or name == 'gone' else .7)
        self.held = name
        if name != 'gone':
            self.turn()
        self._t = self._left = 0
        self._rounds = 1
        self._next = None
        self.move = None if down == up or was in ('gone', name) or name == 'gone' else ('nestle' if down else 'rouse')

    def vanish(self):
        self.held = 'gone'
        self.move = None
        self.sunk = 1.0
        self.x = 0.0
        self._t = 0.0
        self._blend = 1.0
        self._blink = 1.0
        self._hold = -1.0
        self._left = 0
        self._next = None
        self._yaw = self._side = SIDE
        self._look = [0.0, 0.0]
        self._want = [0.0, 0.0]

    def play(self, name, rounds=1):
        mv = MOVES.get(name)
        if not mv or self.held == 'gone' or name == self.move:
            return
        lies = self.held in LAIN
        self._leave(.45 if lies or mv.get('loop') else .16)
        self.move = name
        self._rounds = rounds if rounds is not None else 1
        self._next = 'nestle' if lies and mv.get('ends') != 'doze' else None
        self._t = self._left = 0

    def walk(self, far):
        if self.held == 'gone' or self.held in LAIN or abs(far) < 1:
            return
        self._leave(.45)
        self.move = 'stroll'
        self._rounds = 2
        self._next = None
        self._t = 0.0
        self._left = far
        self._side = (1 if far > 0 else -1) * WALKS

    def turn(self, side=None):
        if side is None:
            side = SIDES.get(self.held, SIDE) * (1 if self._side < 0 else -1)
        self._side = side

    def _leave(self, over):
        self._from = self._raw()
        self._blend = 0.0
        self._over = over

    def press(self):
        self._hold = 0.0

    def release(self):
        if 0 <= self._hold < .35:
            if self._since < .7:
                self._paw = 'dabLeft' if self._paw == 'dabRight' else 'dabRight'
            self.play(self._paw if self._since < .7 else ('stir' if self.held == 'sleep' else 'rub'))
            self._since = 0.0
        self._hold = -1.0

    def drop(self):
        self._hold = -1.0

    def scroll(self):
        self.play('tumble')

    def look(self, x, y):
        self._want = [clamp(x, -1, 1), clamp(y, -1, 1)]

    def blink(self):
        if self.still:
            self._blink = 0.0

    @property
    def still(self):
        return (not self.move and self._blend >= 1 and self._blink >= 1 and self._hold < 0
                and self._yaw == self._side and self._look == self._want
                and self.sunk == (1.0 if self.held == 'gone' else 0.0))

    @property
    def moving(self):
        return bool(self.move) or self._blend < 1 or self._blink < 1 or self._yaw != self._side

    def tick(self, dt):
        dt = min(dt, .1)
        self._since += dt
        self._blend = min(1.0, self._blend + dt / self._over)
        self._blink = min(1.0, self._blink + dt / .24)
        self._look = [self._want[i] if abs(self._want[i] - v) < .01
                      else v + (self._want[i] - v) * min(1, dt * 9)
                      for i, v in enumerate(self._look)]
        off = _near(self._side - self._yaw)
        self._yaw = self._side if abs(off) < .01 else _near(self._yaw + off * min(1, dt * 6))
        sink = self.held == 'gone'
        if not sink or self._blend >= 1:
            self.sunk = clamp(self.sunk + (dt if sink else -dt) / .35)
        if self._hold >= 0:
            was = self._hold
            self._hold += dt
            if was < .35 <= self._hold:
                self.play('pounce')
        if self._left:
            self._walk(dt)
        mv = MOVES.get(self.move)
        if mv:
            self._t += 0 if self._left else dt / mv['seconds']
            if self._t >= 1 and self._rounds > 1:
                self._rounds -= 1
                self._t -= 1
            elif self._t >= 1:
                nxt = self._next
                if self.move != 'doze':
                    self._leave(.35)
                self.move = self._next = None
                self._t = 0.0
                if nxt:
                    self.move = nxt

    def _walk(self, dt):
        mv = MOVES['stroll']
        way = 1 if self._left > 0 else -1
        step = min(abs(self._left), mv['speed'] * dt * max(0, cos(_near(self._side - self._yaw)) * 2 - 1))
        self.x += way * step
        self._left -= way * step
        self._t = (self._t + step / (mv['speed'] * mv['seconds'])) % 1
        if abs(self._left) < .01:
            self._left = 0
            self._leave(.6)
            self.move = None
            self._t = 0.0
            self.turn()

    def _raw(self):
        if self.move:
            now = MOVES[self.move]['at'](min(1.0, self._t))
        else:
            now = HOLDS[self.held]
        return mix(self._from, now, smooth(self._blend), True) if self._blend < 1 else now

    def pose(self):
        p = dict(self._raw())
        x, y = self._look
        if x or y:
            eyes = 0 if self.move else 1
            p['lookx'] = clamp(p['lookx'] + x * eyes, -1, 1)
            p['looky'] = clamp(p['looky'] - y * eyes, -1, 1)
            p['hyaw'] = _near(p['hyaw'] + x * .35 * eyes)
        if self._blink < 1:
            p['open'] *= 1 - .95 * sin(self._blink * PI)
        p['yaw'] = _near(p['yaw'] + self._yaw)
        return p


def quirk_for(state, r, asleep=False):
    """Pick a small thing to do, from the mood or from sleep."""
    if asleep:
        return 'stir' if r < .3 else 'doze'
    what, mood = state['what'], state['mood']
    if what == 'play':
        choices = ('tumble', 'pounce', 'dabLeft', 'dabRight', 'perk')
    elif what in ('eat', 'rest'):
        choices = ('sniff', 'knead', 'wash')
    elif mood == 'lazy':
        choices = ('wash', 'limber', 'watch', 'gaze')
    elif mood == 'curious':
        choices = ('perk', 'sniff', 'gaze', 'watch', 'wash')
    elif mood == 'playful':
        choices = ('tumble', 'pounce', 'dabLeft', 'perk')
    else:
        choices = ('wash', 'watch', 'limber')
    return choices[int(r * len(choices)) % len(choices)]


def now_seconds():
    return time.monotonic()
