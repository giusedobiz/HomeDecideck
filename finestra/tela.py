"""A canvas that draws a piece of the window: cards with their shadow, buttons, switches, bars, lists that scroll. It is drawn again
from the state every time something changes (paint): there is nothing to keep up to date. What can be pressed is a Punto: it lights
up under the mouse, and Tab, the arrows, Enter and the space bar reach it too. The pictures have no transparency (each knows the
colour behind it): Tk only copies them."""
import tkinter as tk

from finestra import forme, stile
from finestra.stile import Lettere, px

ICONS = {"overview": "\ue80f", "models": "\ue950", "home": "\ue701", "internet": "\ue774", "cloud": "\ue753", "usage": "\ue9d9", "activity": "\ue81c",
         "settings": "\ue713", "copy": "\ue8c8", "open": "\ue8a7", "phone": "\ue8ea", "why": "\ue897"}  # the same in Windows 10 and 11
BUTTON = stile.TALL  # height, at 100%
SHADOW = 10  # room around a card for its shadow


class Misura:
    """How wide a text is. Not tkinter.font.Font: it turns the pixels of a size into whole points, and measures another size."""

    def __init__(self, widget, letters):
        self.widget, self.letters, self.known = widget, letters, {}

    def measure(self, text):
        if text not in self.known:
            if len(self.known) > 2000:
                self.known.clear()
            self.known[text] = int(self.widget.tk.call("font", "measure", self.letters, "-displayof", self.widget, text))
        return self.known[text]


class Punto:
    """Something to press: where it is, what it does, the pictures of its three states."""

    def __init__(self, name, box, command, item=None, pictures=None):
        self.name, self.box, self.command, self.item, self.pictures = name, box, command, item, pictures


class Tela(tk.Canvas):
    def __init__(self, parent, paint=None, ground=stile.GROUND, **more):
        super().__init__(parent, bg=ground, highlightthickness=0, takefocus=0, **more)
        self.ground, self.paint = ground, paint
        self.points, self.lists, self.over, self.at = [], {}, None, None  # at: the name of the one reached with the keyboard
        self.tops, self.cache, self.fonts = {}, {}, {}
        self.old, self.waiting, self.keys = True, None, False
        self.bind("<Configure>", lambda e: self.presto())
        self.bind("<Map>", lambda e: self.old and self.presto())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._light(None))
        self.bind("<Button-1>", self._press)
        self.bind("<FocusOut>", lambda e: self._reach(None))
        for key, step in (("<Tab>", 1), ("<Shift-Tab>", -1), ("<Down>", 1), ("<Up>", -1)):
            self.bind(key, lambda e, s=step, tab="Tab" in key: self._walk(s, tab))
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda e: self._enter())

    # ---------- drawing again
    def presto(self, *_):
        """Drawn again as soon as the window is idle; if it is not in sight, when it comes back."""
        self.old = True
        if not self.waiting and self.winfo_exists():
            self.waiting = self.after_idle(self.disegna)

    def disegna(self):
        self.waiting = None
        if not self.winfo_ismapped() or self.winfo_width() < 20 or self.winfo_toplevel().state() == "iconic":
            return  # Tk would draw a minimised window too: it is drawn when it comes back (App._shown)
        self.old = False
        self.delete("!fisso")
        self.points, self.lists = [], {}
        self.under = self.ground  # the colour behind what is drawn now: carta() changes it for what goes on a card
        if self.paint:
            self.paint(self)
        self.configure(takefocus=int(bool(self.points)))
        self.over = None
        if self.at and not any(p.name == self.at for p in self.points):
            self.at = None
        self._ring()

    # ---------- pieces
    def font(self, letters):
        if letters not in self.fonts:
            self.fonts[letters] = Misura(self, letters)
        return self.fonts[letters]

    def testo(self, x, y, text, letters=None, colour=None, anchor="w", room=None, wrap=0, justify="left"):
        """room: cut to this width; wrap: on more lines. Returns the item."""
        letters = letters or Lettere.text
        if room is not None:
            text = accorcia(text, self.font(letters), room)
        return self.create_text(x, y, text=text, font=letters, fill=colour or stile.INK, anchor=anchor, **({"width": wrap, "justify": justify} if wrap else {}))

    def icona(self, x, y, name, size=16, colour=None, anchor="w"):
        return self.create_text(x, y, text=ICONS[name], font=(Lettere.icons, -px(size)), fill=colour or stile.INK, anchor=anchor)

    def carta(self, x, y, width, height, radius=18):
        """A white card with its shadow. What is drawn after it is on white, until sfondo()."""
        side = 2 * (radius + SHADOW) + 4
        w, h = width + 2 * px(SHADOW), height + 2 * px(SHADOW)
        inner = side - 2 * SHADOW
        picture = self._shape(("card", radius, w, h), side, side, [
            ("shade", SHADOW, SHADOW + 3, inner, inner, radius, 7, "#1214180d"), ("shade", SHADOW, SHADOW + 1, inner, inner, radius, 3, "#1214180d"),
            ("shade", SHADOW, SHADOW, inner, inner, radius, 1.3, "#1214183d"), ("box", SHADOW, SHADOW, inner, inner, radius, stile.CARD)], w, h, stile.GROUND)
        self.create_image(x - px(SHADOW), y - px(SHADOW), image=picture, anchor="nw")
        self.under = stile.CARD

    def sfondo(self):
        self.under = self.ground

    def segno(self, x, y, kind):
        self.create_image(x, y, image=stile.picture(self, "state." + kind), anchor="w")

    def _shape(self, key, width, height, layers, wide=0, tall=0, back=None):
        if key not in self.cache:
            if len(self.cache) > 400:  # the window has been resized many times
                self.cache.clear()
            self.cache[key] = forme.image(self, width, height, layers, stile.scale(), wide, tall, back)
        return self.cache[key]

    def tasto(self, x, y, text, command, style="", icon="", name=None, right=False, width=0, over=False):
        """A button with its top left corner in (x, y), or the top right with right=True: "" soft, "primary" black, "white" on a row that is lit, "plain" only words.
        over: it is on something that changes colour (a row of a list), so its corners are transparent. Returns its width."""
        font = self.font(Lettere.strong if style == "primary" else Lettere.text)
        w = max(width, px(36), font.measure(text) + px((30 if style != "plain" else 24) if text else 14) + (px(22) if icon else 0))
        x -= w if right else 0
        under = self.under
        if style == "plain":
            faces = [[("box", 0, 0, 36, BUTTON - 2, 15, c)] + ([("ring", 0, 0, 36, BUTTON - 2, 15, 2, stile.RING)] if ring else [])
                     for c, ring in ((under + "00" if over else under, False), (stile.HOVER if under == stile.CARD else stile.DOWN, False), (under + "00" if over else under, True))]
        elif style == "white":
            pill = ("box", 0, 0, 36, BUTTON - 2, 15, stile.CARD)
            faces = [[pill], [("box", 0, 0, 36, BUTTON - 2, 15, stile.SOFT_OVER)], [pill, ("ring", 0, 0, 36, BUTTON - 2, 15, 2, stile.RING)]]
        else:
            faces = [stile.tasto(state, style == "primary") for state in ("", ".over", ".focus")]
        pictures = [self._shape(("button", style, i, w, under, over), 36, BUTTON, face, w, 0, None if over else under) for i, face in enumerate(faces)]
        item = self.create_image(x, y, image=pictures[0], anchor="nw")
        colour = stile.WHITE if style == "primary" else stile.INK
        middle, start = y + px(BUTTON) // 2 - 1, x + (w - font.measure(text) - (px(22) if icon and text else 0)) // 2
        if icon:
            self.icona(start if text else x + w // 2, middle, icon, 14, stile.MUTED if style == "plain" else colour, "w" if text else "center")
            start += px(22)
        if text:
            self.create_text(start, middle, text=text, font=font.letters, fill=colour, anchor="w")
        self.points.append(Punto(name or text or icon, (x, y, x + w, y + px(BUTTON)), command, item, pictures))
        return w

    def leva(self, x, y, on, command, name, wait=False):
        """A switch, 44x26, with its left edge in x and its middle in y."""
        kind = "wait" if wait else "on" if on else "off"
        pictures = [self._shape(("switch", kind, state, self.under), 44, 26, stile.leva(kind, state), back=self.under) for state in ("", ".over", ".focus")]
        top = y - px(26) // 2
        item = self.create_image(x, top, image=pictures[0], anchor="nw")
        self.points.append(Punto(name, (x, top, x + px(44), top + px(26)), command, item, pictures))

    def barra(self, x, y, width, share, height=6):
        """A bar, full for the share (0..1) of its width."""
        full = max(px(height), round(width * max(0.0, min(1.0, share))))
        for w, colour, key in ((width, "#dfe3e8" if self.under == stile.GROUND else "#e9ebee", "track"), (full, ("#2a61a8", stile.ACCENT), "full")):
            self.create_image(x, y, anchor="nw", image=self._shape(("bar", key, w, height, self.under), height * 2, height, [("box", 0, 0, height * 2, height, height / 2, colour)],
                                                                   w, 0, self.under))

    def linea(self, x1, y, x2):
        self.create_line(x1, y, x2, y, fill=stile.HAIR)

    def zona(self, box, command, name, chosen=False):
        """A place to press without a drawing of its own: a row of a list. It lights up."""
        x1, y1, x2, y2 = box
        w, h = x2 - x1, y2 - y1
        side = 24
        pictures = [self._shape(("row", state, w, h, chosen), side, side, [("box", 0, 0, side, side, 11, fill), *([("ring", 0, 0, side, side, 11, 2, stile.RING)] if state == 2 else [])], w, h, self.under)
                    for state, fill in enumerate((stile.ACCENT_SOFT if chosen else self.under, stile.ACCENT_SOFT if chosen else stile.HOVER, stile.ACCENT_SOFT if chosen else self.under))]
        item = self.create_image(x1, y1, image=pictures[0], anchor="nw")
        self.points.append(Punto(name, box, command, item, pictures))

    def elenco(self, name, x, y, width, height, rows, row_height, draw):
        """The rows that fit, from the one the wheel has reached; draw(i, row, x, y, width). Returns how many are in sight."""
        fit = max(1, height // row_height)
        last = max(0, len(rows) - fit)
        top = self.tops[name] = min(self.tops.get(name, 0), last)
        self.lists[name] = (x, y, x + width, y + height), last
        room = width - (px(12) if last else 0)
        for i, row in enumerate(rows[top:top + fit]):
            draw(top + i, row, x, y + i * row_height, room)
        if last:
            track = fit * row_height - px(8)
            size = max(px(24), track * fit // len(rows))
            at = y + px(4) + (track - size) * top // last
            self.create_line(x + width - px(3), at + px(2), x + width - px(3), at + size, fill="#c3c8cf", width=px(4), capstyle="round")
        return fit

    # ---------- mouse, wheel, keys
    def _find(self, event):
        x, y = self.canvasx(event.x), self.canvasy(event.y)
        return next((p for p in reversed(self.points) if p.box[0] <= x < p.box[2] and p.box[1] <= y < p.box[3]), None)

    def _light(self, point):
        if point is not self.over:
            for p, state in ((self.over, 0), (point, 1)):
                if p and p.item:
                    self.itemconfigure(p.item, image=p.pictures[2 if state == 0 and self.keys and p.name == self.at else state])
            self.over = point
            self.configure(cursor="hand2" if point else "")

    def _motion(self, event):
        self._light(self._find(event))

    def _press(self, event):
        self.keys = False
        self.focus_set()
        point = self._find(event)
        self.at = point.name if point else None
        self._ring()
        if point:
            point.command()

    def _ring(self):
        """The edge around the one the keyboard has reached."""
        for p in self.points:
            if p.item and p is not self.over:
                self.itemconfigure(p.item, image=p.pictures[2 if self.keys and p.name == self.at else 0])

    def _reach(self, name):
        if name is None:
            self.keys = False
        self.at = name
        self._ring()

    def _walk(self, step, tab):
        names = [p.name for p in self.points]
        i = names.index(self.at) + step if self.keys and self.at in names else 0 if step > 0 else len(names) - 1
        if not 0 <= i < len(names):
            self._reach(None)
            return None if tab else "break"  # Tab goes on to the next control of the window
        self.keys = True
        self._reach(names[i])
        self.vedi(self.points[i].box)
        return "break"

    def _enter(self):
        point = next((p for p in self.points if p.name == self.at), None)
        if point:
            self.keys = True
            point.command()
        return "break"

    def rotella(self, event, steps):
        """The wheel over a list moves its rows. False if there is none here, or nothing more to show: then it is for the view."""
        x, y = event.x_root - self.winfo_rootx(), self.canvasy(event.y_root - self.winfo_rooty())
        for name, ((x1, y1, x2, y2), last) in self.lists.items():
            if x1 <= x < x2 and y1 <= y < y2 and last:
                new = max(0, min(last, self.tops[name] + (1 if steps > 0 else -1)))
                if new != self.tops[name]:
                    self.tops[name] = new
                    self.disegna()
                    return True
        return False

    def vedi(self, box):
        """Only the views that scroll need it."""


def accorcia(text, font, width):
    """The text cut to fit: an address in the middle, because both ends matter, words at the end."""
    if font.measure(text) <= width:
        return text
    keep = len(text)
    if " " in text:
        while keep > 1 and font.measure(text[:keep].rstrip(" ,") + "…") > width:
            keep -= 1
        return text[:keep].rstrip(" ,") + "…"
    while keep > 4 and font.measure(text[:(keep + 1) // 2] + "…" + text[len(text) - keep // 2:]) > width:
        keep -= 1
    return text[:(keep + 1) // 2] + "…" + text[len(text) - keep // 2:]
