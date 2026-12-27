"""Small pictures for the controls (buttons, ticks, arrows, cards with their shadow), drawn here with smooth edges at the scale of the
screen: no files to carry, sharp at 125% or 200%. A picture is a list of layers, each (shape, measures, colour):

    ("box", x, y, width, height, radius, colour)   ("ring", x, y, width, height, radius, thickness, colour)
    ("line", x1, y1, x2, y2, thickness, colour)    ("half", x, y, radius, colour)   the left half of a disc
    ("shade", x, y, width, height, radius, blur, colour)   the soft shadow of a box

A colour is #rrggbb, #rrggbbaa (aa: how much it covers) or more of them, at equal steps from the top to the bottom of the picture."""
import math
import struct
import tkinter as tk
import zlib


def _box(x, y, bx, by, w, h, r):
    """Distance of the point from the edge of a rounded box: negative inside."""
    qx, qy = abs(x - bx - w / 2) - w / 2 + r, abs(y - by - h / 2) - h / 2 + r
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r


def _line(x, y, x1, y1, x2, y2, thick):
    dx, dy = x2 - x1, y2 - y1
    k = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(x - x1 - k * dx, y - y1 - k * dy) - thick / 2


def _cover(layer, x, y, scale):
    """How much the layer covers the point, 0..1."""
    shape, m = layer[0], layer[1:-1]
    if shape == "shade":
        *box, blur = m
        k = max(0.0, min(1.0, 0.5 - _box(x, y, *box) / (2 * blur)))
        return k * k * (3 - 2 * k)
    if shape == "box":
        d = _box(x, y, *m)
    elif shape == "ring":
        *box, thick = m
        d = _box(x, y, *box)
        d = max(d, -d - thick)
    elif shape == "half":
        d = max(math.hypot(x - m[0], y - m[1]) - m[2], x - m[0])
    else:
        d = _line(x, y, *m)
    return max(0.0, min(1.0, 0.5 - d * scale))


def pixels(width, height, layers, scale=1.0):
    """RGBA rows of the picture. Measures are the ones at 100%: the picture is width*scale by height*scale."""
    w, h = max(1, round(width * scale)), max(1, round(height * scale))
    stops = [[[int((c + "ff")[i:i + 2], 16) for i in (1, 3, 5, 7)] for c in ((layer[-1],) * 2 if isinstance(layer[-1], str) else layer[-1])]
             for layer in layers]

    def between(colours, k):
        i = min(int(k * (len(colours) - 1)), len(colours) - 2)
        part = k * (len(colours) - 1) - i
        return [a + (b - a) * part for a, b in zip(colours[i], colours[i + 1])]
    rows = []
    for py in range(h):
        row = bytearray()
        colours = [between(c, py / max(1, h - 1)) for c in stops]
        for px in range(w):
            r = g = b = a = 0.0
            for layer, (lr, lg, lb, la) in zip(layers, colours):
                cover = la / 255 * _cover(layer, (px + 0.5) / scale, (py + 0.5) / scale, scale)
                if cover:
                    over = cover + a * (1 - cover)
                    r, g, b = ((c * cover + old * a * (1 - cover)) / over for c, old in ((lr, r), (lg, g), (lb, b)))
                    a = over
            row += bytes((round(r), round(g), round(b), round(a * 255)))
        rows.append(bytes(row))
    return w, h, rows


def _repeat(items, size):
    """The sequence made longer by repeating its middle element."""
    middle = len(items) // 2
    return items[:middle] + items[middle:middle + 1] * max(1, size - len(items) + 1) + items[middle + 1:]


def larger(w, h, rows, wide=0, tall=0):
    """The least size in pixels, reached by repeating the middle. Tk fills a control by repeating the middle of its picture: with one
    of a few pixels it takes thousands of draws, and changing view takes a third of a second."""
    if wide > w:
        rows, w = [b"".join(_repeat([r[i:i + 4] for i in range(0, len(r), 4)], wide)) for r in rows], wide
    if tall > h:
        rows, h = _repeat(rows, tall), tall
    return w, h, rows


def png(width, height, layers, scale=1.0, wide=0, tall=0):
    w, h, rows = larger(*pixels(width, height, layers, scale), wide, tall)

    def part(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + part(b"IDAT", zlib.compress(b"".join(b"\0" + r for r in rows), 1)) + part(b"IEND", b""))


def ppm(width, height, layers, scale=1.0, wide=0, tall=0):
    """The same without transparency (the first layer must cover everything): nothing to compress, and Tk draws it by copying."""
    w, h, rows = larger(*pixels(width, height, layers, scale), wide, tall)
    out = []
    last = kept = None
    for r in rows:  # equal rows (the middle of a card) are converted once
        if r is not last:
            kept = bytearray(3 * w)
            for c in range(3):
                kept[c::3] = r[c::4]
            last = r
        out.append(bytes(kept))
    return b"P6 %d %d 255\n" % (w, h) + b"".join(out)


def image(root, width, height, layers, scale=1.0, wide=0, tall=0, back=None):
    """back: the colour behind, for a picture without transparency."""
    if back:
        return tk.PhotoImage(master=root, format="ppm", data=ppm(width, height, [("box", -9, -9, width + 18, height + 18, 0, back), *layers], scale, wide, tall))
    return tk.PhotoImage(master=root, format="png", data=png(width, height, layers, scale, wide, tall))
