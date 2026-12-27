"""The list of the views on the left: always in sight, each with its state in words, so nobody has to open a view to know whether
something is on. It is the dark frame of the window: the view being shown is lit on it. Arrows, Home, End and Ctrl+1..9 move, F6 goes to the
view and back."""
from finestra import stile
from finestra.stile import Lettere, px
from finestra.tela import Punto, Tela

TALL, SHORT = 54, 40  # of a view with its state and of one without, at 100%


class Voce:
    """One view of the list."""

    def __init__(self, title, below):
        self.title, self.below, self.kind, self.words = title, below, "", ""


class Navigazione(Tela):
    """views: {name: Vista}, in order; the ones added with below=True stay at the bottom of the list."""

    def __init__(self, parent, title, width=216):
        super().__init__(parent, self._draw, stile.NAV, width=px(width))
        self.title = title
        self.views, self.items, self.current, self.on_change = {}, {}, None, []
        self.winfo_toplevel().bind("<F6>", self._other_side)
        for key, step in (("<Up>", -1), ("<Down>", 1), ("<Home>", None), ("<End>", None)):
            self.bind(key, lambda e, s=step, k=key: self._move(s, k))
        for key in ("<Tab>", "<Shift-Tab>"):  # Tab stops here once, on the view shown
            self.unbind(key)
        self.bind("<FocusIn>", lambda e: self._reach(self.current))

    def aggiungi(self, name, view, below=False):
        self.views[name] = view
        self.items[name] = Voce(view.title, below)
        view.grid(row=0, column=0, sticky="nsew")
        view.grid_remove()
        n = len(self.views)
        if n <= 9:
            self.winfo_toplevel().bind(f"<Control-Key-{n}>", lambda e: self.mostra(name))
        self.presto()

    def stato(self, name, kind, words):
        item = self.items[name]
        if (item.kind, item.words) != (kind, words):
            item.kind, item.words = kind, words
            self.presto()

    def _draw(self, _tela):
        width, height = self.winfo_width(), self.winfo_height()
        self.testo(px(22), px(42), self.title, (Lettere.title[0], -px(18)), stile.WHITE)
        y = px(74)
        low = [n for n, i in self.items.items() if i.below]
        for name, item in self.items.items():
            if low and name == low[0]:
                y = max(y, height - px(12) - px(SHORT + 2) * len(low))
            y += self._row(name, item, px(10), y, width - px(20)) + px(2)

    def _row(self, name, item, x, y, width):
        tall = px(TALL if item.kind else SHORT)
        self.voce((x, y, x + width, y + tall), lambda: self.mostra(name), name, name == self.current)
        middle = y + px(19) if item.kind else y + tall // 2
        self.icona(x + px(12), middle, name, 16, stile.WHITE if name == self.current else stile.PALE_MUTED)
        self.testo(x + px(40), middle, item.title, Lettere.node, stile.WHITE if name == self.current else stile.PALE, room=width - px(72))
        if item.kind:
            self.testo(x + px(40), y + px(37), item.words, Lettere.small, stile.PALE_MUTED, room=width - px(50))
            self.segno(x + width - px(26), middle, "pale." + item.kind)
        return tall

    def voce(self, box, command, name, chosen):
        """The place of a view in the list, lit if it is the one shown."""
        x1, y1, x2, y2 = box
        w, h, side = x2 - x1, y2 - y1, 28
        lit = [("box", 0, 0, side, side, 11, "#ffffff1f"), ("ring", 0, 0, side, side, 11, 1, "#ffffff0d")]
        rest = lit if chosen else [("box", 0, 0, side, side, 0, stile.NAV)]
        looks = rest, lit if chosen else [("box", 0, 0, side, side, 11, "#ffffff12")], [*rest, ("ring", 0, 0, side, side, 11, 2, stile.PALE_RING)]
        pictures = [self._shape(("view", chosen, i, w, h), side, side, look, w, h, stile.NAV) for i, look in enumerate(looks)]
        self.points.append(Punto(name, box, command, self.create_image(x1, y1, image=pictures[0], anchor="nw"), pictures))

    def _move(self, step, key):
        names = list(self.views)
        i = 0 if key == "<Home>" else len(names) - 1 if key == "<End>" else (names.index(self.current) + step) % len(names)
        self.keys = True
        self.mostra(names[i])
        return "break"

    def _reach(self, name):
        self.keys = self.keys or name is not None
        super()._reach(name)

    def _press(self, event):
        super()._press(event)
        self.keys = False
        self._ring()

    def _other_side(self, _event):
        """F6: from the list to the view, and back."""
        (self if self.focus_get() is not self else self.tk_focusNext()).focus_set()
        return "break"

    def mostra(self, name):
        if name == self.current:
            return
        if self.current:
            self.views[self.current].grid_remove()
        self.current = self.at = name
        self.views[name].grid()
        self.presto()
        for tell in self.on_change:
            tell(name)

    def vista_di(self, widget):
        """The view a control belongs to, or None."""
        path = str(widget)
        return next((v for v in self.views.values() if path == str(v) or path.startswith(str(v) + ".")), None)


class Riga(Tela):
    """The line at the bottom: the last thing the program did, and whether it is working now. A click opens Activity."""

    def __init__(self, parent, choose, hidden=lambda: False):
        super().__init__(parent, self._draw, height=px(34))
        self.working, self.words, self.hidden = False, "", hidden
        self.bind("<Button-1>", lambda e: choose())
        self.configure(cursor="hand2")

    def _draw(self, _tela):
        if self.hidden():  # the first view already shows the last lines
            return
        self.linea(px(32), 0, self.winfo_width() - px(32))
        if self.working:
            self.segno(px(32), px(17), "wait")
        self.testo(px(32) + (px(24) if self.working else 0), px(17), self.words, Lettere.small, stile.MUTED, room=self.winfo_width() - px(80))

    def lavora(self, working):
        self.working = working
        self.presto()

    def scrivi(self, line):
        self.words = line
        self.presto()
