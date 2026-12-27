"""The pieces every view is made of. A view is a column of cards that scrolls; each has the name and one line of explanation on the
left and the controls on the right, so the names read from top to bottom like an index."""
import tkinter as tk
from tkinter import ttk

from finestra import stile
from finestra.stile import Lettere, px
from finestra.tela import Tela

SIDE = 176  # width of the names of the sections, at 100%


def barra(parent, widget, row=0, column=1):
    """A scroll bar for a list or a text, there only while there is something to scroll."""
    bar = ttk.Scrollbar(parent, orient="vertical", command=widget.yview)

    def follow(first, last):
        if float(first) <= 0 and float(last) >= 1:
            bar.grid_remove()
        else:
            bar.grid(row=row, column=column, sticky="ns")
        bar.set(first, last)
    widget.configure(yscrollcommand=follow)
    return bar


class Testo(ttk.Label):
    """A text that wraps at the width it is given, also when the window changes size."""

    def __init__(self, parent, text="", style="TLabel", **more):
        """text: the words, or the variable that holds them."""
        source = {"textvariable": text} if isinstance(text, tk.Variable) else {"text": text}
        super().__init__(parent, style=style, justify="left", width=1, wraplength=px(200), **source, **more)
        self.bind("<Configure>", lambda e: e.width > 1 and self.configure(wraplength=e.width))


class Vista(Tela):
    """One view: title and sentence, under them the sections, each on its own card. It scrolls only if it does not fit.
    disegno: a part all drawn, before the cards: disegno(vista, x, y, width, height) gives where it ends.
    figura: the object of the diagram this view is about, at the top right: figura() gives its picture, or None."""

    def __init__(self, parent, title, sentence="", disegno=None, figura=None):
        super().__init__(parent, self._draw)
        self.figura = figura
        self.title, self.sentence, self.disegno, self.cards, self.drag = title, sentence, disegno, [], None
        self.heading = title  # the first view says who can use the program instead of its own name
        self.action = None  # (text, function) of the button at the top right
        self.configure(yscrollcommand=self._slid, yscrollincrement=px(24))
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))

    # ---------- drawing
    def _draw(self, _tela):
        margin, pad, width, height = px(32), px(20), self.winfo_width(), self.winfo_height()
        room = width - 2 * margin
        taken = self.tasto(width - margin, px(26), *self.action, "primary", right=True) + px(16) if self.action else 0
        picture = self.figura() if self.figura else None
        y = px(62)
        if picture:  # whole, above the first card
            taken = picture.width() + px(16)
            self.create_image(width - margin - px(12), px(8), image=picture, anchor="ne")
            y = max(y, px(8) + picture.height() - px(14))
        self.testo(margin, px(42), self.heading, Lettere.title, room=room - taken)
        if self.sentence:
            item = self.testo(margin, px(64), self.sentence, colour=stile.MUTED, anchor="nw", wrap=room - taken)
            y = max(y, self.bbox(item)[3])
        y += px(18)
        if self.disegno:
            y = self.disegno(self, margin, y, room, height - y - px(16))
        for i, (card, grows) in enumerate(self.cards):
            tall = card.winfo_reqheight()
            if grows:
                tall = max(tall, height - y - px(16) - 2 * pad)
            self.carta(margin, y, room, tall + 2 * pad)
            self.sfondo()
            self.coords(card.item, margin + pad, y + pad)
            self.itemconfigure(card.item, width=room - 2 * pad, height=tall if grows else 0)
            y += tall + 2 * pad + px(16)
        self.configure(scrollregion=(0, 0, width, max(height, y + px(4))))
        self._slid(*self.yview())

    def _slid(self, first, last):
        """After every scroll the thumb follows."""
        first, last = float(first), float(last)
        self.delete("thumb")
        top, height = self.canvasy(0), self.winfo_height()
        if last - first < 0.999:
            x = self.winfo_width() - px(9)
            self.create_line(x, top + first * height + px(8), x, top + last * height - px(8), fill="#c3c8cf", width=px(5), capstyle="round", tags="thumb")

    def _press(self, event):
        first, last = self.yview()
        if last - first < 0.999 and event.x > self.winfo_width() - px(18):
            self.drag = event.y, first
        else:
            super()._press(event)

    def _drag(self, event):
        if self.drag:
            self.yview_moveto(self.drag[1] + (event.y - self.drag[0]) / max(1, self.winfo_height()))

    def scroll(self, steps):
        if self.yview() != (0.0, 1.0):
            self.yview_scroll(steps, "units")

    def vedi(self, box):
        """Scrolls just enough to see a place: moving with Tab must not lose the focus out of sight."""
        whole, seen, first = float(self.cget("scrollregion").split()[3]), self.winfo_height(), self.canvasy(0)
        if box[1] < first or box[3] - box[1] > seen:
            self.yview_moveto(max(0, box[1] - px(16)) / whole)
        elif box[3] > first + seen:
            self.yview_moveto((box[3] + px(16) - seen) / whole)

    def show(self, widget):
        top = widget.winfo_rooty() - self.winfo_rooty() + self.canvasy(0)
        self.vedi((0, top, 0, top + widget.winfo_height()))

    # ---------- sections
    def _card(self, grows=False):
        card = ttk.Frame(self)
        card.item = self.create_window(0, 0, window=card, anchor="nw", tags="fisso")
        card.bind("<Configure>", self.presto)
        self.cards.append((card, grows))
        return card

    def foglio(self):
        """A card without a name that takes all the height left."""
        sheet = self._card(grows=True)
        sheet.columnconfigure(0, weight=1)
        return sheet

    def sezione(self, title, note="", more=(), wide=False):
        """A section; returns the frame of its controls. wide: the controls go under the name, on the whole width.
        more: (name, text) of a long explanation, closed until it is asked for."""
        row = self._card()
        side = ttk.Frame(row)
        controls = ttk.Frame(row)
        controls.columnconfigure(0, weight=1)
        if wide:
            row.columnconfigure(0, weight=1)
            side.grid(row=1, column=0, sticky="ew")
            controls.grid(row=2, column=0, sticky="nsew", pady=(px(10), 0))
        else:
            row.columnconfigure(0, minsize=px(SIDE))
            row.columnconfigure(1, weight=1)
            side.grid(row=1, column=0, sticky="new", padx=(0, px(24)))
            controls.grid(row=1, column=1, sticky="new")
        side.columnconfigure(0, weight=1)
        Testo(side, title, "Section.TLabel").grid(row=0, column=0, sticky="ew")
        if note:
            Testo(side, note, "Hint.TLabel").grid(row=1, column=0, sticky="ew", pady=(px(4), 0))
        if more:
            Altro(controls if not wide else side, *more).grid(row=99, column=0, columnspan=9, sticky="ew", pady=(px(8), 0))
        return controls


class Altro(ttk.Frame):
    """A long explanation, closed until it is asked for: its name says what is inside."""

    def __init__(self, parent, name, text):
        super().__init__(parent)
        self.columnconfigure(0, weight=1)
        self.button = ttk.Button(self, text=name, style="Flat.TButton", compound="left", command=self.turn,
                                 image=stile.picture(self, "closed"))
        self.button.grid(row=0, column=0, sticky="w")
        self.text = Testo(self, text, "Hint.TLabel")

    def turn(self):
        opening = not self.text.winfo_manager()
        self.button.configure(image=stile.picture(self, "opened" if opening else "closed"))
        if opening:
            self.text.grid(row=1, column=0, sticky="ew", padx=(px(28), 0), pady=(px(4), 0))
        else:
            self.text.grid_remove()


class Pieghevole(ttk.Frame):
    """A row with a name and what it is about; a click opens what is inside (self.inside)."""

    def __init__(self, parent, title, about="", mark="", opened=False):
        super().__init__(parent)
        self.columnconfigure(1, weight=1)
        self.button = ttk.Button(self, text=title, style="Fold.TButton", compound="left", command=self.turn)
        self.button.grid(row=0, column=0, sticky="w")
        self.about = tk.StringVar(self, about)
        ttk.Label(self, textvariable=self.about, style="Hint.TLabel", width=1).grid(row=0, column=1, sticky="ew", padx=(px(10), px(8)))
        self.mark = ttk.Label(self, compound="left", style="Hint.TLabel")
        self.mark.grid(row=0, column=2, sticky="e", padx=(0, px(6)))
        if mark:
            self.segna(*mark)
        self.inside = ttk.Frame(self, padding=(px(24), px(4), 0, px(12)))
        self.inside.columnconfigure(0, weight=1)
        self.opened = False
        self.turn(opened)

    def segna(self, kind, word):
        self.mark.configure(image=stile.picture(self, "state." + kind), text=" " + word)

    def turn(self, opened=None):
        self.opened = not self.opened if opened is None else opened
        self.button.configure(image=stile.picture(self, "opened" if self.opened else "closed"))
        if self.opened:
            self.inside.grid(row=1, column=0, columnspan=3, sticky="ew")
        else:
            self.inside.grid_remove()


class Suggerimento:
    """Small window with a text, shown while the mouse or the keyboard stays on a control."""

    def __init__(self, widget, text, delay=350):
        self.widget, self.text, self.delay, self.job, self.tip = widget, text, delay, None, None
        for event in ("<Enter>", "<FocusIn>"):
            widget.bind(event, self._schedule, add="+")
        for event in ("<Leave>", "<ButtonPress>", "<FocusOut>", "<Escape>"):
            widget.bind(event, self._hide, add="+")

    def _schedule(self, _event=None):
        self._hide()
        self.job = self.widget.after(self.delay, self._show)

    def _show(self):
        self.job = None
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{self.widget.winfo_rootx()}+{self.widget.winfo_rooty() + self.widget.winfo_height() + px(6)}")
        tk.Label(self.tip, text=self.text, justify="left", wraplength=px(360), bg=stile.INK, fg=stile.WHITE, borderwidth=0,
                 padx=px(10), pady=px(8), font=Lettere.small).pack()

    def _hide(self, _event=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


def campo(parent, label, var, width=10, values=None, show="", hint=None, readonly=False):
    """A field with its name above and, under it, a small note (a text or a variable). Returns (frame, field)."""
    box = ttk.Frame(parent)
    box.columnconfigure(0, weight=1)
    ttk.Label(box, text=label).grid(row=0, column=0, sticky="w", pady=(0, px(3)))
    if values is None:
        field = ttk.Entry(box, textvariable=var, width=width, show=show, font=Lettere.text)
    else:
        field = ttk.Combobox(box, textvariable=var, values=values, width=width, font=Lettere.text,
                             state="readonly" if readonly else "normal")
    field.grid(row=1, column=0, sticky="ew")
    if hint is not None:
        ttk.Label(box, style="Hint.TLabel", **({"textvariable": hint} if isinstance(hint, tk.Variable) else {"text": hint})).grid(
            row=2, column=0, sticky="w", pady=(px(3), 0))
    return box, field


def leva(parent, text, var, command=None, note=""):
    """A switch: what it says is on or off from the moment it is pressed."""
    box = ttk.Frame(parent)
    box.columnconfigure(0, weight=1)
    ttk.Checkbutton(box, text="  " + text, variable=var, command=command, style="Switch.TCheckbutton").grid(row=0, column=0, sticky="w")
    if note:
        Testo(box, note, "Hint.TLabel").grid(row=1, column=0, sticky="ew", padx=(px(52), 0))
    return box


def tasti(parent, *buttons):
    """A row of buttons: (text, command) or (text, command, style). Returns (frame, [buttons])."""
    row, made = ttk.Frame(parent), []
    for i, (text, command, *look) in enumerate(buttons):
        made.append(ttk.Button(row, text=text, command=command, style=look[0] if look else "TButton"))
        made[-1].pack(side="left", padx=(px(8) if i else 0, 0))
    return row, made
