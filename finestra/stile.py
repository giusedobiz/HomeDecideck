"""The look of the window: colours, sizes, letters and the controls drawn with the pictures of forme.py. Everything is measured
at 100% and multiplied by the scale of the screen (px)."""
import contextlib
import ctypes
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from finestra import forme

# the colours of the icon of the program and nothing else: white, Prussian blue for what is on, ink for words, buttons and the frame, a
# grain of brass for what is waiting; red only for a problem. No colour is there to decorate
GROUND, NAV, CARD, FIELD = "#f5f6f7", "#0e1014", "#ffffff", "#ffffff"
INK, MUTED, OFF_INK = "#121418", "#565b63", "#a4a9b0"
HOVER, DOWN, OFF_FILL, HAIR, RULE, EDGE = "#f2f3f5", "#e9ebee", "#f2f3f5", "#e6e8eb", "#e6e8eb", "#868b93"  # EDGE: 3 to 1 on white
SOFT, SOFT_OVER, SOFT_DOWN = "#ebedef", "#dfe2e5", "#d2d6da"  # the buttons that are not the main one
ACCENT, ACCENT_SOFT = "#1e4e8c", "#eaf0f8"
ON, OFF, WAIT, BAD, WHITE = ACCENT, "#868b93", "#a86a00", "#b3261e", "#ffffff"
RING = "#2f6fc4"  # around what the keyboard has reached
# on the frame
PALE, PALE_MUTED, PALE_ON, PALE_RING = "#eceef1", "#989ea8", "#8fb9f2", "#9cc4ff"
RADIUS = 10

_scale = 1.0


def px(n):
    """A measure at 100% -> pixels of this screen."""
    return round(n * _scale)


def scale():
    return _scale


class Lettere:
    """The letters, by use. Sizes are in pixels (negative for Tk) so that they follow px()."""
    title = section = node = text = strong = small = mono = icons = None


def _letters(root):
    families = set(tkfont.families(root))
    def first(*names):
        return next((n for n in names if n in families), "Segoe UI")
    mono = first("Cascadia Mono", "Consolas")
    display = first("Segoe UI Variable Display Semib", "Segoe UI Semibold")  # Windows cuts the names of the families at 31 letters
    strong = first("Segoe UI Variable Text Semibold", "Segoe UI Semibold")
    text = first("Segoe UI Variable Text")
    Lettere.title = (display, -px(26))
    Lettere.section = (strong, -px(15))
    Lettere.node = (strong, -px(14))
    Lettere.text = (text, -px(14))
    Lettere.strong = (strong, -px(14))
    Lettere.small = (first("Segoe UI Variable Small", "Segoe UI Variable Text"), -px(12))
    Lettere.mono = (mono, -px(12))
    Lettere.icons = "Segoe Fluent Icons" if "Segoe Fluent Icons" in families else "Segoe MDL2 Assets"
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
        tkfont.nametofont(name, root).configure(family=text, size=-px(14))


def mark(kind, colours):
    """Layers of a state mark, 14x14. The shape says the state too, not only the colour: full disc on, ring off, half disc
    starting, disc with ! problem."""
    on, off, wait, bad, inside = colours
    return {"on": [("box", 2.5, 2.5, 9, 9, 4.5, on)],
            "off": [("ring", 2.5, 2.5, 9, 9, 4.5, 1.6, off)],
            "wait": [("ring", 2, 2, 10, 10, 5, 1.8, wait), ("half", 7, 7, 4.5, wait)],
            "bad": [("box", 0, 0, 14, 14, 7, bad), ("line", 7, 3.6, 7, 7.6, 1.8, inside), ("line", 7, 10.3, 7, 10.5, 1.8, inside)]}[kind]


MARKS = ("on", "off", "wait", "bad")
MARK = (ON, OFF, WAIT, BAD, WHITE)


TALL = 32  # of a button, at 100%


def tasto(state="", primary=False):
    """Layers of a button, 36x32 and as wide as needed: a pill. The main one is a moulded black one, with light on its upper edge and a
    little coming back from below; the others are flat."""
    h, r = TALL - 2, (TALL - 2) / 2
    if state == ".disabled":
        return [("box", 0, 0, 36, h, r, "#e3e5e8" if primary else SOFT + "99")]
    if primary:
        face = {".over": ("#54585f", "#24272c", "#0a0b0d", "#0a0b0d", "#0a0b0d", "#2c2f34"),
                ".down": ("#0a0b0d", "#0a0b0d", "#121418", "#121418", "#15171b", "#22252a")}.get(state, ("#4b4f56", "#24272c", "#121418", "#121418", "#121418", "#33363c"))
        out = [("shade", 0, 1.2, 36, h, r, 1.8, "#12141855"), ("box", 0, 0, 36, h, r, "#0a0b0d"), ("box", 1, 1, 34, h - 2, r - 1, face),
               ("ring", 1, 1, 34, h - 2, r - 1, 1, "#ffffff14")]
    else:
        out = [("box", 0, 0, 36, h, r, {".over": SOFT_OVER, ".down": SOFT_DOWN}.get(state, SOFT))]
    return out + ([("ring", 0, 0, 36, h, r, 2, RING)] if state == ".focus" else [])


def leva(kind, state=""):
    """Layers of a switch, 44x26: a groove and a knob that stands out of it."""
    off = state == ".disabled"
    groove = {"on": (("#1a457c", "#2a61a8") if state != ".over" else ("#163b6a", "#1e4e8c")), "wait": ("#c98a1c", "#e0a63a"),
              "off": (("#b4b9c0", "#ccd0d6") if state != ".over" else ("#9da3ab", "#b8bdc4"))}[kind] if not off else ("#e4e7ea", "#eceef1")
    at = {"on": 21.5, "off": 3.5, "wait": 12.5}[kind]
    halo = [("ring", 0, 1, 44, 24, 12, 1.6, RING)] if state == ".focus" else []
    return [*halo, ("box", 2, 3, 40, 20, 10, groove), ("shade", at + 0.5, 5.6, 18, 18, 9, 2.2, "#1c202655"), ("box", at, 4, 19, 18, 9, "#ffffff"),
            ("box", at + 0.6, 5, 17.8, 16.4, 8.2, ("#ffffff", "#e9ecef") if not off else ("#fbfbfc", "#f3f4f6"))]


def _pictures(root):
    """{name: PhotoImage} of the controls. Kept by the window: Tk forgets a picture nobody holds."""
    made = {}

    def add(name, w, h, layers, back=CARD, **size):  # opaque, except the smallest: Tk blends transparent pictures slowly
        made[name] = forme.image(root, w, h, layers, _scale, back=back, **size)

    for name, layers in {**{f"button{k}": tasto(k) for k in ("", ".over", ".down", ".focus", ".disabled")},
                         **{f"primary{k}": tasto(k, True) for k in ("", ".over", ".down", ".focus", ".disabled")}}.items():
        add(name, 36, TALL, layers, wide=px(400))
    for name, fill, edge, thick in (("flat", CARD, CARD, 1), ("flat.over", HOVER, HOVER, 1), ("flat.focus", CARD, RING, 2),
                                    ("field", FIELD, EDGE, 1), ("field.over", "#fafbfc", INK, 1), ("field.focus", FIELD, RING, 2),
                                    ("field.disabled", OFF_FILL, HAIR, 1), ("field.read", OFF_FILL, HAIR, 1)):
        add(name, 20, 20, [("box", 0, 0, 20, 20, RADIUS, edge), ("box", thick, thick, 20 - 2 * thick, 20 - 2 * thick, RADIUS - thick / 2, fill)], wide=px(400), tall=px(48))
    for name, empty, edge, full, ink in (("", FIELD, EDGE, INK, WHITE), (".over", HOVER, INK, "#343a43", WHITE), (".focus", FIELD, INK, INK, WHITE),
                                         (".disabled", OFF_FILL, "#cfd3d8", "#c5cad0", WHITE)):
        halo = [("ring", 0, 0, 22, 22, 7, 1.6, RING)] if name == ".focus" else []
        disc = [("ring", 0, 0, 22, 22, 11, 1.6, RING)] if name == ".focus" else []
        add("check" + name, 22, 22, [*halo, ("box", 2.5, 2.5, 17, 17, 5, edge), ("box", 3.6, 3.6, 14.8, 14.8, 4, empty)])
        add("check.on" + name, 22, 22, [*halo, ("box", 2.5, 2.5, 17, 17, 5, full), ("line", 6.8, 11.2, 9.8, 14.2, 1.8, ink), ("line", 9.8, 14.2, 15.4, 8, 1.8, ink)])
        add("radio" + name, 22, 22, [*disc, ("box", 2.5, 2.5, 17, 17, 8.5, edge), ("box", 3.6, 3.6, 14.8, 14.8, 7.4, empty)])
        add("radio.on" + name, 22, 22, [*disc, ("box", 2.5, 2.5, 17, 17, 8.5, full), ("box", 7.2, 7.2, 7.6, 7.6, 3.8, ink)])
        for on in (False, True):
            add("switch" + (".on" if on else "") + name, 44, 26, leva("on" if on else "off", name))
    for name, colour in (("arrow", INK), ("arrow.disabled", OFF_INK)):
        add(name, 24, 12, [("line", 8, 4, 12, 8, 1.6, colour), ("line", 12, 8, 16, 4, 1.6, colour)], back=None)
    add("closed", 20, 16, [("line", 7, 4, 11, 8, 1.6, MUTED), ("line", 11, 8, 7, 12, 1.6, MUTED)], back=None)
    add("opened", 20, 16, [("line", 5, 6, 9, 10, 1.6, MUTED), ("line", 9, 10, 13, 6, 1.6, MUTED)], back=None)
    made["none"] = tk.PhotoImage(master=root, width=px(14), height=px(14))
    for name, colour in (("thumb", "#c3c8cf"), ("thumb.over", "#868d97")):
        add(name, 12, 24, [("box", 3, 2, 6, 20, 3, colour)], tall=px(400))
        add(name + ".flat", 24, 12, [("box", 2, 3, 20, 6, 3, colour)], wide=px(400))
    add("blank", 12, 12, [], tall=px(400))
    for kind in MARKS:
        add("state." + kind, 14, 14, mark(kind, MARK), back=None)
        add("state.pale." + kind, 14, 14, mark(kind, (PALE_ON, PALE_MUTED, "#e6b04a", "#ff9e92", NAV)), back=None)
    return made


def picture(widget, name):
    return widget.winfo_toplevel().nametowidget(".")._pictures[name]


def _controls(root, style):
    pic, b = root._pictures, px(9)
    least = {"width": px(20), "height": px(20)}  # otherwise a control would be at least as big as its picture

    def element(name, first, *states, border=0, padding=0, sticky="nsew", **more):
        style.element_create(name, "image", pic[first], *((*s[:-1], pic[s[-1]]) for s in states), border=border, padding=padding, sticky=sticky, **more)
    element("LN.button", "button", ("disabled", "button.disabled"), ("pressed", "button.down"), ("active", "button.over"), ("focus", "button.focus"), border=(px(16), px(15)), width=px(36), height=px(TALL))
    element("LN.primary", "primary", ("disabled", "primary.disabled"), ("pressed", "primary.down"), ("focus", "primary.focus"), ("active", "primary.over"), border=(px(16), px(15)), width=px(36), height=px(TALL))
    element("LN.flat", "flat", ("disabled", "flat"), ("active", "flat.over"), ("focus", "flat.focus"), border=b, **least)
    element("LN.field", "field", ("disabled", "field.disabled"), ("focus", "field.focus"), ("readonly", "field.read"), border=b, **least)
    element("LN.drop", "field", ("disabled", "field.disabled"), ("focus", "field.focus"), ("active", "field.over"), border=b, **least, padding=px(2))
    for name in ("check", "radio", "switch"):
        element(f"LN.{name}", name, ("disabled", "selected", f"{name}.on.disabled"), ("disabled", f"{name}.disabled"), ("selected", "focus", f"{name}.on.focus"),
                ("focus", f"{name}.focus"), ("selected", "active", f"{name}.on.over"), ("selected", f"{name}.on"), ("active", f"{name}.over"), sticky="")
    element("LN.downarrow", "arrow", ("disabled", "arrow.disabled"), sticky="")
    element("LN.thumb", "thumb", ("active", "thumb.over"), ("pressed", "thumb.over"), border=(0, px(8)), sticky="ns", width=px(12), height=px(24))
    element("LN.flat.thumb", "thumb.flat", ("active", "thumb.over.flat"), ("pressed", "thumb.over.flat"), border=(px(8), 0), sticky="ew", width=px(24), height=px(12))
    element("LN.trough", "blank", sticky="nsew", **least)

    def button(name, element_name):
        style.layout(name, [(element_name, {"sticky": "nswe", "children": [("Button.padding", {"sticky": "nswe", "children": [
            ("Button.label", {"sticky": "nswe"})]})]})])
    style.configure(".", font=Lettere.text, background=CARD, foreground=INK, troughcolor=CARD, bordercolor=RULE, focuscolor=RING)
    button("TButton", "LN.button")
    button("Primary.TButton", "LN.primary")
    button("Flat.TButton", "LN.flat")
    style.configure("TButton", padding=(px(14), px(5), px(14), px(7)), anchor="center", foreground=INK)
    style.map("TButton", foreground=[("disabled", OFF_INK)], background=[])
    style.configure("Primary.TButton", padding=(px(16), px(5), px(16), px(7)), font=Lettere.strong, foreground=WHITE)
    style.map("Primary.TButton", foreground=[("disabled", OFF_INK)], background=[])
    style.configure("Flat.TButton", padding=(px(8), px(4)), foreground=INK, anchor="w")
    style.map("Flat.TButton", foreground=[("disabled", OFF_INK)], background=[])
    button("Fold.TButton", "LN.flat")  # the row that opens and closes a folding part
    style.configure("Fold.TButton", padding=(px(4), px(8)), foreground=INK, anchor="w", font=Lettere.strong)

    for name, part in (("TCheckbutton", "LN.check"), ("TRadiobutton", "LN.radio"), ("Switch.TCheckbutton", "LN.switch")):
        style.layout(name, [("Checkbutton.padding", {"sticky": "nswe", "children": [
            (part, {"side": "left", "sticky": ""}), ("Checkbutton.label", {"side": "left", "sticky": "nswe"})]})])
        style.configure(name, padding=(0, px(4)), background=CARD, foreground=INK, font=Lettere.text)
        style.map(name, foreground=[("disabled", OFF_INK)], background=[])
    style.layout("TEntry", [("LN.field", {"sticky": "nswe", "children": [("Entry.padding", {"sticky": "nswe", "children": [
        ("Entry.textarea", {"sticky": "nswe"})]})]})])
    style.configure("TEntry", padding=(px(8), px(6)), foreground=INK, insertwidth=px(1), insertcolor=INK, selectbackground="#cfe0f5", selectforeground=INK)
    style.map("TEntry", foreground=[("disabled", OFF_INK)])
    style.layout("TCombobox", [("LN.drop", {"sticky": "nswe", "children": [
        ("LN.downarrow", {"side": "right", "sticky": ""}), ("Combobox.padding", {"expand": "1", "sticky": "nswe", "children": [
            ("Combobox.textarea", {"sticky": "nswe"})]})]})])
    style.configure("TCombobox", padding=(px(6), px(4), 0, px(4)), foreground=INK, selectbackground=FIELD, selectforeground=INK, insertwidth=px(1), insertcolor=INK)
    style.map("TCombobox", foreground=[("disabled", OFF_INK)], selectbackground=[("!readonly", "focus", "#cfe0f5")],
              selectforeground=[("!readonly", "focus", INK)])
    style.layout("Vertical.TScrollbar", [("LN.trough", {"sticky": "nswe", "children": [("LN.thumb", {"expand": "1", "sticky": "nswe"})]})])
    style.layout("Horizontal.TScrollbar", [("LN.trough", {"sticky": "nswe", "children": [("LN.flat.thumb", {"expand": "1", "sticky": "nswe"})]})])

    style.configure("TFrame", background=CARD)
    style.configure("Rule.TFrame", background=RULE)
    style.configure("TLabel", background=CARD, foreground=INK, font=Lettere.text)
    style.configure("Title.TLabel", font=Lettere.title)
    style.configure("Section.TLabel", font=Lettere.section)
    style.configure("Hint.TLabel", font=Lettere.small, foreground=MUTED)
    style.configure("Bad.TLabel", font=Lettere.text, foreground=BAD)
    style.configure("TLabelframe", background=CARD, bordercolor=RULE, lightcolor=CARD, darkcolor=CARD, relief="solid", borderwidth=1)
    style.configure("TLabelframe.Label", background=CARD, font=Lettere.node, foreground=INK)
    style.configure("TProgressbar", background=ACCENT, troughcolor=DOWN, bordercolor=DOWN, lightcolor=ACCENT, darkcolor=ACCENT,
                    thickness=px(10))
    style.configure("Treeview", background=FIELD, fieldbackground=FIELD, foreground=INK, rowheight=px(32), bordercolor=HAIR, lightcolor=FIELD,
                    darkcolor=FIELD, borderwidth=1, font=Lettere.text)
    style.map("Treeview", background=[("selected", HOVER)], foreground=[("selected", INK)])
    style.configure("Treeview.Heading", background=CARD, foreground=MUTED, font=Lettere.small, relief="flat", borderwidth=0, padding=(px(6), px(5)))
    style.map("Treeview.Heading", background=[("active", CARD)])


def prepara(root):
    """Letters, pictures and controls of a window just created. To be called before any control is made."""
    global _scale
    _scale = max(1.0, root.winfo_fpixels("1i") / 96)
    _letters(root)
    root._pictures = _pictures(root)
    style = ttk.Style(root)
    with contextlib.suppress(tk.TclError):
        style.theme_use("clam")
    _controls(root, style)
    root.configure(bg=GROUND)
    for option, value in (("background", FIELD), ("foreground", INK), ("selectBackground", ACCENT_SOFT), ("selectForeground", INK),
                          ("font", " ".join(("{Segoe UI}", str(-px(14)))))):
        root.option_add(f"*TCombobox*Listbox.{option}", value)
    for sequence in ("<MouseWheel>", "<TouchpadScroll>")[:2 if tk.TkVersion >= 8.7 else 1]:
        root.unbind_class("TCombobox", sequence)  # scrolling the view over a list must not change its value
    for kind in ("TButton", "TCheckbutton", "TRadiobutton"):
        root.bind_class(kind, "<Return>", lambda e: e.widget.invoke())


def barra_del_titolo(window, bar=NAV, text=PALE):
    """The title bar in the colour of the program (Windows 11; before it, the usual one)."""
    def colour(c):
        return ctypes.byref(ctypes.c_int(int(c[5:7] + c[3:5] + c[1:3], 16)))
    with contextlib.suppress(AttributeError, OSError, tk.TclError):
        window.update_idletasks()
        handle = ctypes.c_void_p(ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id())
        for attribute, value in ((35, bar), (36, text), (34, bar)):  # caption, its text, the border
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, attribute, colour(value), 4)


def finestrella(parent, title, resizable=False):
    """A secondary window with the look of the program; returns (window, body)."""
    win = tk.Toplevel(parent)
    win.title(title)
    win.configure(bg=CARD)
    win.resizable(resizable, resizable)
    body = ttk.Frame(win, padding=px(20))
    body.pack(fill="both", expand=True)
    win.bind("<Map>", lambda e: e.widget is win and barra_del_titolo(win, CARD, INK))  # before it is shown Windows has no title bar to colour
    return win, body


def movimento():
    """Does the person want animations? (Windows: Settings > Accessibility > Visual effects)"""
    on = ctypes.c_int(1)
    with contextlib.suppress(AttributeError, OSError):
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)
    return bool(on.value)
