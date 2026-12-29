#!/usr/bin/python3
from collections import deque
from kit import ASCII, Card, chars, GLib, Gtk, Poll, buttons, label, dl, row, cairo_rgba
from gadgets import gateway, ping, loss
import design
from dotmatrix import LedIcon

card = Card('network', 'AWM   /   CONNECTIVITY', 'Network stability', dl.WIDGET_SIZES['network'], close_escape=True)
samples = deque(maxlen=60)
mode = 'Pause'
version = 0


def tone(lab, on):
    (lab.add_css_class if on else lab.remove_css_class)('warn')


def select(name):
    global mode, version
    mode = name
    version += 1
    for b in tabs:
        if b.get_label() == name:
            b.add_css_class('lit')
        else:
            b.remove_css_class('lit')
    if name != 'Pause':
        samples.clear()
        chart.queue_draw()
        value.set_text('…')
        tone(value, False)
        summary.set_text('Waiting for the first sample')
        footer.set_text('Gateway · local router' if name == 'Router' else 'Internet · Cloudflare 1.1.1.1')
        poll.tick()
    else:
        footer.set_text('Paused · choose Router or Internet (1.1.1.1)')


bar, tabs = buttons(*[(s, lambda name=s: select(name)) for s in ('Router', 'Internet', 'Pause')])
card.body.append(bar)
value_row = row(8)
value_row.append(LedIcon('speed', 18, design.LED_SOFT, glow=False))
value = label('—', 'mid')
value_row.append(value)
card.body.append(value_row)
chart = Gtk.DrawingArea(content_height=78, hexpand=True, vexpand=True)
card.body.append(chart)
summary = label('Last 60 probes  ·  one every 2 seconds', 'small')
footer = label('Choose Router or Internet (Cloudflare 1.1.1.1)', 'small')
card.body.append(summary)
card.body.append(footer)


def plot(_, cr, w, h):
    if ASCII:
        chars.plot(cr, w, h, samples, design.LED, max([10]+[v for v in samples if v is not None]), design.WARN)
        return
    rows = max(4, min(14, int(h // 5)))
    cols = max(12, min(48, int(w // 7)))
    scale = max([10] + [v for v in samples if v is not None])
    cell_w, cell_h = w / cols, h / rows
    radius = max(1.1, min(cell_w, cell_h) * .27)
    for col in range(cols):
        idx = col - (cols - len(samples))
        x = (col + .5) * cell_w
        if idx < 0:
            cr.set_source_rgba(*cairo_rgba(design.DIM, .22))
            for r in range(rows):
                cr.arc(x, (r + .5) * cell_h, radius * .78, 0, 6.2832)
                cr.fill()
            continue
        v = samples[idx]
        if v is None:
            colour, level = design.WARN, rows
        else:
            colour = design.LED
            level = int(round(min(1.0, v / scale) * rows)) if v > 0 else 0
        for r in range(rows):
            lit = r >= rows - level
            cr.set_source_rgba(*cairo_rgba(colour if lit else design.DIM, .95 if lit else .15))
            cr.arc(x, (r + .5) * cell_h, radius if lit else radius * .76, 0, 6.2832)
            cr.fill()


def probe():
    generation, route = version, mode
    if route == 'Pause':
        return generation, None
    target = gateway() if route == 'Router' else '1.1.1.1'
    return generation, ping(target) if target else 'unavailable'


def draw(data, _):
    generation, sample = data
    if mode == 'Pause' or generation != version:
        return
    if sample == 'unavailable':
        value.set_text('No probe')
        tone(value, True)
        summary.set_text('Check the route and ping permissions')
        return
    samples.append(sample)
    value.set_text('No reply' if sample is None else f'{sample:.1f} ms')
    tone(value, sample is None)
    valid = [v for v in samples if v is not None]
    avg = f'{sum(valid)/len(valid):.1f} ms' if valid else '—'
    summary.set_text(f'Avg {avg}   ·   {loss(samples):.1f}% loss   ·   {len(samples)} probes')
    chart.queue_draw()


chart.set_draw_func(plot)
poll = Poll(2, probe, draw)
card.present(GLib.MainLoop())
