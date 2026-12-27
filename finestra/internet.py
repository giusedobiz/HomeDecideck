"""Internet view: opening and closing, the service that gives the address, the password, what those outside can do."""
import tkinter as tk
from tkinter import ttk

import finestra_zrok
from finestra import stile
from finestra.parti import Testo, campo, leva, tasti
from finestra.stile import px
from lingua import N_, t

SERVICES = (("cloudflare", "Cloudflare", N_("No account. New address at every start. It needs port 7844, blocked on some networks.")),
            ("zrok", "zrok", N_("Free account on myzrok.io, port 443: 5 GB in 24 hours. New address at every start.")),
            ("ngrok", "ngrok", N_("Free account, port 443. With the fixed domain the address always stays the same.")),
            ("auto", N_("Automatic##service"), N_("With the VPN on it uses ngrok, otherwise cloudflare.")))


def costruisci(vista, app):
    stato = app.stato
    access = vista.sezione(t("Access"), t("A public address for those who are not at home."))
    app.public_head_var, app.public_var = tk.StringVar(value=t("Internet off")), tk.StringVar(value=t("(off)##address"))
    line = ttk.Frame(access)
    line.grid(row=0, column=0, sticky="ew")
    line.columnconfigure(1, weight=1)
    mark = ttk.Label(line, image=stile.picture(line, "state.off"))
    mark.grid(row=0, column=0, padx=(0, px(8)))
    Testo(line, app.public_head_var).grid(row=0, column=1, sticky="ew")
    row, (app.public_button, copy, page) = tasti(access, ("", app.start_public, "Primary.TButton"), (t("Copy the address"), app.copy_public),
                                                 (t("Open the page"), app.open_public_page))
    row.grid(row=1, column=0, sticky="w", pady=(px(8), 0))

    def show():
        mark.configure(image=stile.picture(mark, "state." + stato.rete()[0]))
        busy = stato.internet in ("on", "wait")
        app.public_button.configure(text=t("Stop##access") if stato.internet == "wait" else t("Turn off##access") if busy else t("Turn on##access"),
                                    command=app.stop_public if busy else app.start_public, style="TButton" if busy else "Primary.TButton")
        for b in (copy, page):
            b.configure(state="normal" if stato.internet == "on" else "disabled")
    stato.listeners.append(show)
    show()

    app.qr_note_var, app.page_addr_var = tk.StringVar(), tk.StringVar()
    phone = vista.sezione(t("From the phone"), app.qr_note_var)
    phone.columnconfigure(0, weight=0)
    phone.columnconfigure(1, weight=1)
    app.qr_label = tk.Label(phone, bg="#ffffff", fg=stile.MUTED, wraplength=px(150), font=stile.Lettere.small, borderwidth=0)
    app.qr_label.grid(row=0, column=0, rowspan=4, sticky="nw", padx=(0, px(20)))
    Testo(phone, app.page_addr_var).grid(row=0, column=1, sticky="ew", pady=(0, px(6)))
    leva(phone, t("Password in the QR"), app.qr_pass_var, lambda: (app._redraw_qr(), app._save_config())).grid(row=1, column=1, sticky="w")
    tasti(phone, (t("Large QR"), app.show_big_qr))[0].grid(row=2, column=1, sticky="w", pady=(px(8), 0))

    service = vista.sezione(t("Tunnel service"), t("It carries the data without being able to read it."))
    app.provider_var = tk.StringVar(value=app.cfg["tunnel_provider"])
    app.ngrok_token_var = tk.StringVar(value=app.cfg["ngrok_authtoken"])
    app.ngrok_domain_var = tk.StringVar(value=app.cfg["ngrok_domain"])
    app.zrok_token_var = tk.StringVar(value=app.cfg["zrok_token"])
    app.provider_rows = {}
    rows = {}
    for i, (key, name, note) in enumerate(SERVICES):
        box = rows[key] = ttk.Frame(service)
        box.grid(row=i, column=0, sticky="ew", pady=(0, px(6)))
        box.columnconfigure(0, weight=1)
        ttk.Radiobutton(box, text=" " + t(name), value=key, variable=app.provider_var, command=app._sync_provider).grid(row=0, column=0, sticky="w")
        Testo(box, t(note), "Hint.TLabel").grid(row=1, column=0, sticky="ew", padx=(px(28), 0))
    app.zrok_box = finestra_zrok.Riquadro(rows["zrok"], app)
    app.provider_rows["zrok"] = [app.zrok_box]
    ngrok = ttk.Frame(rows["ngrok"])
    for i, (label, var, secret, note) in enumerate(((t("ngrok authtoken"), app.ngrok_token_var, "•", t("empty if already configured")),
                                                    (t("Fixed domain"), app.ngrok_domain_var, "", t("optional")))):
        ngrok.columnconfigure(i, weight=1, uniform="ngrok")
        campo(ngrok, label, var, show=secret, hint=note)[0].grid(row=0, column=i, sticky="ew", padx=(px(12) if i else 0, 0))
    app.provider_rows["ngrok"] = [ngrok]
    for widget in (app.zrok_box, ngrok):
        widget.grid(row=2, column=0, sticky="ew", padx=(px(28), 0), pady=(px(6), px(10)))

    password = vista.sezione(t("Password"), t("It opens the page from home and from outside. It never travels: it only makes the key."))
    line = ttk.Frame(password)
    line.grid(row=0, column=0, sticky="ew")
    line.columnconfigure(0, weight=1)
    app.pass_entry = ttk.Entry(line, textvariable=app.e2e_pass_var, width=24, font=stile.Lettere.text)  # in clear: it is read and dictated
    app.pass_entry.grid(row=0, column=0, sticky="ew")
    row, (app.pass_toggle, _copy, _new) = tasti(line, (t("Hide"), app.toggle_password), (t("Copy"), lambda: app.copy(app.e2e_pass_var.get(), secret=True)),
                                               (t("New##password"), app.new_e2e_password))
    row.grid(row=0, column=1, padx=(px(8), 0))

    can = vista.sezione(t("Those who get in"), t("What the page and the API can do on this PC."))
    app.page_var = tk.BooleanVar(value=app.cfg["e2e_serve_page"])  # it: config key
    app.http_local_var = tk.BooleanVar(value=app.cfg.get("http_local", False))
    app.webcam_var = tk.BooleanVar(value=app.cfg.get("webcam", False))
    for i, (text, var, note) in enumerate((
            (t("The public address opens the decisions page"), app.page_var,
             t("Off, for the highest privacy: the page is not downloaded from the service, you use decisioni.html saved on the device.")),
            (t("HTTP blocks can call the home network"), app.http_local_var, t("This PC and the other devices at home. Off: only addresses on the Internet.")),
            (t("The Video block can turn on the webcam"), app.webcam_var, t("The one of this PC, also for those who use the page or the API from outside.")))):
        leva(can, text, var, app._save_config, note).grid(row=i, column=0, sticky="ew", pady=(0, px(8)))
    tasti(can, (t("Show decisioni.html"), app.show_chat_page))[0].grid(row=9, column=0, sticky="w", pady=(px(4), 0))
    app._sync_provider()
