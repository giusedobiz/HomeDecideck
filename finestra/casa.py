"""Home network view: the LM Studio server, the decisions page for the devices at home, the addresses to write in them."""
import tkinter as tk
from tkinter import ttk

from finestra import stile
from finestra.parti import Testo, campo, leva, tasti
from finestra.stile import Lettere, px
from lingua import t


class Indirizzi(ttk.Frame):
    """The addresses, one row each with its own button. Filled as a list of lines «address   what it is»."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app, self.lines = app, []
        self.columnconfigure(0, weight=1)

    def riempi(self, lines):
        if lines == self.lines:
            return
        self.lines = lines
        for child in self.winfo_children():
            child.destroy()
        for i, line in enumerate(lines):
            address, _, what = line.partition("   ")
            box = ttk.Frame(self)
            box.grid(row=i, column=0, sticky="ew", pady=(0, px(8)))
            box.columnconfigure(0, weight=1)
            if not address.startswith("http"):
                Testo(box, line).grid(row=0, column=0, sticky="ew")
                continue
            ttk.Label(box, text=address.split("//")[-1].rstrip("/"), font=Lettere.strong).grid(row=0, column=0, sticky="w")
            ttk.Label(box, text=what, style="Hint.TLabel").grid(row=1, column=0, sticky="w")
            ttk.Button(box, text=t("Copy"), command=lambda a=address: self.app.copy(a)).grid(row=0, column=1, rowspan=2)


def costruisci(vista, app):
    stato = app.stato
    server = vista.sezione("LM Studio", t("The program that runs the models. Its APIs have no password."), more=(t("Who can use the APIs, and the network"), t(
        "Anyone on the same network uses the LM Studio APIs without a password, with any model, even one that is not allowed. "
        "They are reachable from the network only if you choose 0.0.0.0 or an address in «Who can use the APIs»: for the decisions page "
        "127.0.0.1 is enough.")))
    app.status_var = tk.StringVar(value=t("Server: checking"))
    line = ttk.Frame(server)
    line.grid(row=0, column=0, sticky="w")
    mark = ttk.Label(line, image=stile.picture(line, "state.wait"))
    mark.pack(side="left", padx=(0, px(8)))
    ttk.Label(line, textvariable=app.status_var, style="TLabel").pack(side="left")
    row, (start, stop, _open) = tasti(server, (t("Start##server"), lambda: app.task(app._start_server), "Primary.TButton"),
                                      (t("Stop"), lambda: app.task(app._stop_server)), (t("Open LM Studio"), app.open_lmstudio_app))
    row.grid(row=1, column=0, sticky="w", pady=(px(8), px(14)))

    def show():
        mark.configure(image=stile.picture(mark, "state." + {None: "wait", True: "on", False: "off"}[stato.server]))
        start.configure(text=t("Restart") if stato.server else t("Start##server"), style="TButton" if stato.server else "Primary.TButton")
        stop.configure(state="normal" if stato.server else "disabled")
    stato.listeners.append(show)
    fields = ttk.Frame(server)
    fields.grid(row=2, column=0, sticky="ew")
    fields.columnconfigure(1, weight=1)
    app.port_var, app.bind_var = tk.StringVar(value=str(app.cfg["port"])), tk.StringVar()
    campo(fields, t("Port"), app.port_var, width=7)[0].grid(row=0, column=0, sticky="w")
    box, app.bind_box = campo(fields, t("Who can use the APIs"), app.bind_var, values=(), readonly=True, width=30)
    box.grid(row=0, column=1, sticky="ew", padx=(px(12), 0))

    page = vista.sezione(t("Decisions page"), t("Encrypted end to end, with the password of Internet access."))
    app.lan_page_var = tk.BooleanVar(value=app.cfg.get("lan_page", True))
    leva(page, t("Open it to the devices at home"), app.lan_page_var, lambda: app.task(app._sync_lan_now),
         t("It works even if LM Studio is for this PC only.")).grid(row=0, column=0, sticky="ew")

    where = vista.sezione(t("Addresses"), t("To write in the browser of the other devices."), more=(t("Firewall and VPN"), t(
        "The firewall rule opens the ports listed here to the devices of the same network, on every network the PC connects to "
        "(public ones too). With the VPN on and the home network out of reach, turn on in the VPN client the option that allows access to "
        "the local network (the kill switch blocks it), or use Internet access, which also works with the VPN.")))
    app.lan_list = Indirizzi(where, app)
    app.lan_list.grid(row=0, column=0, sticky="ew")
    tasti(where, (t("Open the firewall (admin)"), app.add_firewall_rule))[0].grid(row=1, column=0, sticky="w", pady=(px(8), 0))

    closing = vista.sezione(t("On closing"))
    app.reset_var = tk.BooleanVar(value=app.cfg["reset_on_close"])
    leva(closing, t("Remove access from the home network"), app.reset_var, app._save_config,
         t("When this program closes, the LM Studio server goes back to this PC only.")).grid(row=0, column=0, sticky="ew")
