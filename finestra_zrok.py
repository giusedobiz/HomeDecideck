"""The zrok part of the Internet tab: which account to use, adding and removing one, how it is doing. Only tkinter: what an
account is, is in conti_zrok.py."""
import tkinter as tk
from tkinter import messagebox, ttk

import conti_zrok
from finestra import stile
from finestra.parti import Testo, campo, tasti
from finestra.stile import px
from lingua import N_, t

STATI = {"nuovo": N_("ready to be enabled: it happens at the first start"), "pronto": N_("ready"),  # it: values of conti_zrok.stato
         "bloccato": N_("blocked by zrok: it is over the limit of its plan (free: 5 GB in 24 hours). It frees up when the traffic "  # it: value
                        "goes down"),
         "errore": N_("no answer from zrok: check the connection, or that the key is right")}  # it: value


class Riquadro(ttk.Frame):
    """app: cfg, zrok_token_var (key of the first account), task_libero(fn), ui(fn, *args), stato_zrok(id)."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app, self.cfg = app, app.cfg
        self.columnconfigure(0, weight=1)
        self.scelta = tk.StringVar(self)  # the id of the account in use
        ttk.Label(self, text=t("Account in use")).grid(row=0, column=0, sticky="w")
        self.elenco = ttk.Frame(self)  # one row each
        self.elenco.grid(row=1, column=0, sticky="ew", pady=(px(2), px(8)))
        box, self.campo = campo(self, t("Key of the account"), app.zrok_token_var, show="•", width=14)
        box.grid(row=2, column=0, sticky="ew")
        azioni, (_nuovo, self.bottone_stato, self.bottone_togli) = tasti(
            self, (t("Add an account…"), self.chiedi), (t("Check##verb"), self.controlla), (t("Remove"), self.togli))
        azioni.grid(row=3, column=0, sticky="w", pady=(px(8), 0))
        self.stato = tk.StringVar(self)
        self.riga_stato = Testo(self, self.stato)
        self.ripiego = tk.BooleanVar(self, value=bool(self.cfg.get("zrok_fallback")))
        ttk.Checkbutton(self, variable=self.ripiego, command=app._save_config,
                        text=" " + t("If zrok has blocked the account, open with Cloudflare")).grid(
            row=5, column=0, sticky="w", pady=(px(6), 0))
        self.finestra = None
        self.aggiorna()

    def di(self, testo):
        """What is known of the account, under the fields: the line takes room only when it says something."""
        self.stato.set(testo)
        if testo:
            self.riga_stato.grid(row=4, column=0, sticky="ew", pady=(px(8), 0))
        else:
            self.riga_stato.grid_remove()

    def aggiorna(self):
        conti, conto = conti_zrok.elenco(self.cfg), conti_zrok.scelto(self.cfg)
        self._ids = [i for i, _ in conti]
        self.scelta.set(conto)
        for riga in self.elenco.winfo_children():
            riga.destroy()
        for i, nome in conti:
            ttk.Radiobutton(self.elenco, text=" " + nome, value=i, variable=self.scelta, command=lambda c=i: self.scegli(c)).pack(anchor="w")
        self.di("")
        if conto:  # the key of the other accounts does not change: the account is removed and added again
            self._chiave = tk.StringVar(self, value=conti_zrok.chiave(self.cfg, conto))
            self.campo.configure(textvariable=self._chiave, state="readonly")
        else:
            self.campo.configure(textvariable=self.app.zrok_token_var, state="normal")
        self.bottone_togli.configure(state="normal" if conto else "disabled")

    def valori(self):
        """The fields of config.json that this box changes."""
        return {"zrok_accounts": self.cfg.get("zrok_accounts") or [], "zrok_account": conti_zrok.scelto(self.cfg), "zrok_fallback": self.ripiego.get()}

    def scegli(self, conto):
        self.cfg["zrok_account"] = conto
        self.app._save_config()
        self.aggiorna()

    def aggiungi(self, nome, chiave):
        """Saves the account and chooses it. ValueError if it cannot."""
        self.cfg["zrok_token"] = self.app.zrok_token_var.get().strip()
        self.scegli(conti_zrok.aggiungi(self.cfg, nome, chiave))

    def togli(self, sicuro=None):
        conto = conti_zrok.scelto(self.cfg)
        nome = conti_zrok.nome(self.cfg, conto)
        if not conto or not (sicuro or messagebox.askyesno("HomeDecideck", t(
                "Forget the zrok account {name}? Its key is deleted from this PC, the account on zrok stays.", name=nome), parent=self)):
            return
        conti_zrok.togli(self.cfg, conto)
        self.app._save_config()
        self.aggiorna()

    def controlla(self):
        conto = conti_zrok.scelto(self.cfg)
        self.di(t("asking zrok…"))
        self.bottone_stato.configure(state="disabled")

        def chiedi():
            try:
                esito = self.app.stato_zrok(conto)
            except OSError:
                esito = "errore"  # it: value
            self.app.ui(mostra, esito)

        def mostra(esito):
            self.bottone_stato.configure(state="normal")
            if conti_zrok.scelto(self.cfg) == conto:
                self.di(t("{name}: {state}.", name=conti_zrok.nome(self.cfg, conto), state=t(STATI[esito])))
        self.app.task_libero(chiedi)

    def chiedi(self, mostra=True):
        """The small window that asks for name and key."""
        win, corpo = stile.finestrella(self, t("New zrok account"))
        self.finestra = win
        if not mostra:
            win.withdraw()
        nome, chiave, esito = tk.StringVar(win, value=t("Account {n}", n=len(self._ids) + 1)), tk.StringVar(win), tk.StringVar(win)
        for riga, (testo, var, segreto) in enumerate(((t("Name"), nome, ""), (t("Key of the account"), chiave, "•"))):
            box, voce = campo(corpo, testo, var, show=segreto, width=44)
            box.grid(row=riga, column=0, sticky="ew", pady=(0, px(10)))
            voce.bind("<Return>", lambda e: conferma())
        ttk.Label(corpo, style="Hint.TLabel", wraplength=px(380), justify="left", text=t(
            "The key is on your account page on zrok, in the command «zrok2 enable …». It stays on this PC (config.json). You choose which "
            "account to use: the program never changes it on its own.")).grid(row=2, column=0, sticky="w", pady=(0, px(8)))
        ttk.Label(corpo, textvariable=esito, style="Bad.TLabel", wraplength=px(380), justify="left").grid(row=3, column=0, sticky="w", pady=(0, px(8)))

        def conferma():
            try:
                self.aggiungi(nome.get(), chiave.get())
            except ValueError as exc:
                esito.set(t("Not saved: {exc}.", exc=exc))
                return
            win.destroy()
        tasti(corpo, (t("Save the account"), conferma, "Primary.TButton"), (t("Cancel"), win.destroy))[0].grid(row=4, column=0, sticky="w")
        self.campi_nuovo = (nome, chiave, esito, conferma)
        if mostra:
            win.transient(self.winfo_toplevel())
            voce.focus_set()
