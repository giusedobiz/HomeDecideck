"""Activity view: everything the program did, line by line."""
import tkinter as tk

from finestra import stile
from finestra.parti import barra, tasti
from finestra.stile import px
from lingua import t


def costruisci(vista, app):
    box = vista.foglio()
    box.rowconfigure(0, weight=1)
    app.log_box = tk.Text(box, height=12, state="disabled", font=stile.Lettere.mono, relief="flat", bg=stile.FIELD, fg=stile.INK, wrap="word",
                          borderwidth=0, padx=px(10), pady=px(8), highlightthickness=1, highlightbackground=stile.RULE,
                          highlightcolor=stile.RING, spacing1=px(2), selectbackground="#cfe0f5", selectforeground=stile.INK, insertbackground=stile.INK)
    app.log_box.grid(row=0, column=0, sticky="nsew")
    barra(box, app.log_box)
    tasti(box, (t("Copy everything"), lambda: app.copy(app.log_box.get("1.0", "end-1c"), secret=True)))[0].grid(
        row=1, column=0, sticky="w", pady=(px(10), 0))
