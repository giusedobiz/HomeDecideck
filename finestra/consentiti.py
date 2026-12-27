"""The window with the models that the page and the API can use (and so have loaded): the others do not appear in the lists of the
page and whoever asks for them gets an error. From the program, on the PC, everything can still be loaded."""
import tkinter as tk
from tkinter import ttk

import finestra_password_python
from finestra import stile
from finestra.parti import tasti
from finestra.stile import px
from lingua import t, tn


def apri(app):
    p, cfg = app.programma, app.cfg
    win, body = stile.finestrella(app.root, t("Models allowed on the page and in the API"))
    win.transient(app.root)
    ttk.Label(body, style="Hint.TLabel", wraplength=px(600), justify="left", text=(
        t("Whoever uses the decisions page or the API sees, and can have loaded, only the ticked models; the others "
          "do not appear and whoever asks for them gets an error. From this program you can still load everything.")
    )).pack(anchor="w", pady=(0, px(10)))
    state = {"future": cfg.get("allowed_models") is None}  # "All": also the models you will download later
    checks = {}
    groups = (("decision", t("Decision model")), ("llm", t("LLM##section")), *p.modelli_pc.gruppi(p.MODELLI_PC))
    for kind, title in groups:
        items = [(k, label) for k, kd, label in app._allowed_choices() if kd == kind]
        if not items:
            continue
        ttk.Label(body, text=t(title), style="Section.TLabel").pack(anchor="w", pady=(px(8), px(2)))
        for key, label in items:
            var = tk.BooleanVar(value=app._ticked(key))
            checks[key] = var
            ttk.Checkbutton(body, text=" " + label, variable=var, command=lambda: state.update(future=False)).pack(anchor="w")
            if key == p.PYTHON_KEY:
                finestra_password_python.pulsante(body, cfg, app.save_python_password, app.log)
    if not checks:
        ttk.Label(body, text=t("No models: press Refresh list.")).pack(anchor="w")

    def missing():
        return [k for k in cfg.get("allowed_models") or [] if not any(p.nomi_modelli.stesso(cfg, k, c) for c in checks)]
    gone = missing()
    if gone:
        ttk.Label(body, text=t("Allowed but not found now"), style="Section.TLabel").pack(anchor="w", pady=(px(8), px(2)))
        ttk.Label(body, style="Hint.TLabel", wraplength=px(600), justify="left", text=(
            t("Deleted from LM Studio, or LM Studio is off, or the key of the provider is missing. Untick them to "
              "forget them."))).pack(anchor="w")
        for key in gone:
            checks[key] = tk.BooleanVar(value=True)
            ttk.Checkbutton(body, text=" " + key, variable=checks[key]).pack(anchor="w")
    note = tk.StringVar()

    def refresh_note():
        note.set(t("All: also the models you will download later.") if state["future"] else
                 tn("{n} model allowed.", "{n} models allowed.", sum(v.get() for v in checks.values())))

    def set_all(value):
        for var in checks.values():
            var.set(value)
        state["future"] = value
        refresh_note()

    def save():
        # those that got into the list while the window was open stay
        cfg["allowed_models"] = None if state["future"] else [k for k, v in checks.items() if v.get()] + missing()
        app.allowed_changed()
        win.destroy()
    for var in checks.values():
        var.trace_add("write", lambda *_: refresh_note())
    refresh_note()
    ttk.Label(body, textvariable=note, style="Hint.TLabel").pack(anchor="w", pady=(px(12), px(8)))
    tasti(body, (t("Save"), save, "Primary.TButton"), (t("All##models"), lambda: set_all(True)), (t("None##models"), lambda: set_all(False)),
          (t("Close"), win.destroy))[0].pack(anchor="w")
    return win
