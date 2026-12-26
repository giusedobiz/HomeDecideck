"""Box of the window for the password of the Python functions (strumenti/python_password.py): it says whether editing the
code from the page is on or off, and sets, changes or removes the password. Only tkinter."""
import tkinter as tk
from tkinter import messagebox, ttk

from lingua import N_, t
from strumenti import python_password

TITOLO = N_("Python functions password")


def pulsante(parent, cfg, salva, log):
    """The button next to the Python functions entry of the allowed models. salva(segnala) writes config.json."""
    b = ttk.Button(parent, text=t("Password to edit them from the page…"),
                   command=lambda: Riquadro(b.winfo_toplevel(), cfg, salva, log))
    b.pack(anchor="w", padx=(22, 0), pady=(2, 4))
    return b


class Riquadro:
    def __init__(self, parent, cfg, salva, log, mostra=True):
        self.cfg, self._salva, self.log = cfg, salva, log
        self.win = win = tk.Toplevel(parent)
        if not mostra:
            win.withdraw()
        win.title(t(TITOLO))
        win.configure(bg=ttk.Style(win).lookup("TFrame", "background") or win.cget("bg"))
        win.resizable(False, False)
        corpo = ttk.Frame(win, padding=18)
        corpo.pack(fill="both", expand=True)
        self.stato, self.esito = tk.StringVar(win), tk.StringVar(win)
        self.prima, self.seconda = tk.StringVar(win), tk.StringVar(win)
        ttk.Label(corpo, textvariable=self.stato, wraplength=440, justify="left").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(corpo, style="Hint.TLabel", wraplength=440, justify="left", text=(
            t("Whoever knows this password can write and run any Python code on this PC from the decisions page. Do not "
              "use the one of the page and do not give it to guests. Without a password the functions are written only on "
              "the PC, in the funzioni folder."))).grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 12))
        campi = []
        for riga, (testo, var) in enumerate(((t("New password"), self.prima), (t("Retype it"), self.seconda)), start=2):
            ttk.Label(corpo, text=testo).grid(row=riga, column=0, sticky="w", pady=3)
            campi.append(ttk.Entry(corpo, textvariable=var, show="•", width=34))
            campi[-1].grid(row=riga, column=1, sticky="ew", padx=(10, 0), pady=3)
            campi[-1].bind("<Return>", lambda e: self.salva())
        ttk.Label(corpo, textvariable=self.esito, wraplength=440, justify="left").grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 8))
        azioni = ttk.Frame(corpo)
        azioni.grid(row=5, column=0, columnspan=2, sticky="w")
        ttk.Button(azioni, text=t("Save the password"), style="Primary.TButton", command=self.salva).pack(side="left")
        ttk.Button(azioni, text=t("Close"), command=win.destroy).pack(side="left", padx=8)
        self.bottone_togli = ttk.Button(azioni, text=t("Remove the password"), command=self.togli)
        self._aggiorna()
        if mostra:
            win.transient(parent)
            campi[0].focus_set()

    def _aggiorna(self):
        attiva = python_password.attiva(self.cfg)
        self.stato.set(t("Editing the Python functions from the page: on, with the password chosen here.") if attiva else
                       t("Editing the Python functions from the page: off, there is no password."))
        if attiva:
            self.bottone_togli.pack(side="left")
        else:
            self.bottone_togli.pack_forget()
        self.prima.set("")
        self.seconda.set("")

    def salva(self):
        try:
            python_password.imposta(self.cfg, self.prima.get(), self.seconda.get(), self._salva)
        except ValueError as exc:
            self.esito.set(t("Nothing changed: {exc}.", exc=exc))
            return
        self._aggiorna()
        self.esito.set(t("Password saved: it applies from now on."))
        self.log(t("Python functions: password set, they can be edited from the page."))

    def togli(self, conferma=messagebox.askyesno):
        if not conferma(t(TITOLO), t("Remove the password? The Python functions can then be written only on the PC."),
                        parent=self.win):
            return
        try:
            python_password.togli(self.cfg, self._salva)
        except ValueError as exc:
            self.esito.set(t("Nothing changed: {exc}.", exc=exc))
            return
        self._aggiorna()
        self.esito.set(t("Password removed."))
        self.log(t("Python functions: password removed, they are edited only on the PC."))
