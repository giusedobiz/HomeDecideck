"""Cloud view: which service answers when a module does not say it, and one folding part for each service, Inception too: key, models,
limits, credit. Adding one more is at the end."""
import tkinter as tk
import webbrowser
from tkinter import ttk

from finestra.parti import Altro, Pieghevole, Testo, campo, leva, tasti
from finestra.stile import px
from lingua import t


def costruisci(vista, app):
    p, cfg = app.programma, app.cfg
    app.inception_key_var = tk.StringVar(value=cfg.get("inception_api_key", ""))
    app.inception_model_var = tk.StringVar(value=cfg.get("inception_model") or p.INCEPTION_DEFAULT_MODEL)
    app.inception_parallel_var = tk.StringVar(value=str(p.inception_parallel(cfg)))
    app.inception_context_var = tk.StringVar(value=str(cfg.get("inception_context_limit") or ""))
    app.inception_credit_var = tk.StringVar(value=str(cfg.get("inception_credit") or ""))
    app.usage_var, app.remaining_var, app.usage_bar = tk.StringVar(), tk.StringVar(), None
    app.cloud_max_var = tk.StringVar(value=str(cfg.get("cloud_insieme_max") or ""))
    app.engine_var = tk.StringVar(value=cfg.get("decision_engine") if cfg.get("decision_engine") in p.decision_engines(cfg) else "lmstudio")
    app.cloud_opened = set()  # the parts left open: they stay so when the list is made again

    engine = vista.sezione(t("Default engine"), t("It answers for the modules and blocks with no chosen model."))
    app.engine_box = ttk.Frame(engine)
    app.engine_box.grid(row=0, column=0, sticky="w")

    services = vista.sezione(t("Services"), wide=True, note=t(
        "The keys stay on this PC: the page and the tunnel never see them. A service without a key does not appear in the lists."))
    app.cloud_cards = ttk.Frame(services)
    app.cloud_cards.grid(row=0, column=0, sticky="ew")
    app.cloud_cards.columnconfigure(0, weight=1)
    schede(app)

    limit = vista.sezione(t("Limit for all"), t("The calls that all the services can have running together."), more=(t("If a service says to slow down"), t(
        "Each service has its own limits, in its part above. Parallel requests are the maximum: if the service answers 429 the program "
        "sends fewer of them, pauses that service and tries again on its own, then goes back up.")))
    box, field = campo(limit, t("Calls together (empty = no limit)"), app.cloud_max_var, width=8)
    box.grid(row=0, column=0, sticky="w")
    field.bind("<FocusOut>", lambda e: app._save_config())

    adding = vista.sezione(t("Another service"), t("Any API with the OpenAI format."))
    app.cloud_add = Pieghevole(adding, t("Add an API"))
    app.cloud_add.grid(row=0, column=0, sticky="ew")
    modulo(app, app.cloud_add.inside)

    for var in (app.inception_key_var, app.inception_model_var, app.inception_credit_var, app.engine_var, app.inception_parallel_var,
                app.inception_context_var, app.cloud_max_var):
        var.trace_add("write", lambda *_: app._apply_inception())  # applies at once, also with the tunnel on


def motori(app):
    p = app.programma
    for child in app.engine_box.winfo_children():
        child.destroy()
    choices = [("lmstudio", t("LM Studio on this PC")), ("inception", t("Inception (cloud)"))]
    choices += [(s["id"], f"{s['label']} (cloud)") for s in p.cloud_providers(app.cfg) if s["id"] != "inception" and p.decision_capable(s)]
    for value, label in choices:
        ttk.Radiobutton(app.engine_box, text=" " + label, value=value, variable=app.engine_var,
                        command=lambda: (app._save_config(), app._warn_default_not_allowed())).pack(anchor="w")


def segno(app, service):
    """(mark, word) of a service."""
    p = app.programma
    if not service["enabled"]:
        return "off", t("off##service")
    if not p.provider_key(app.cfg, service):
        return "off", t("the key is missing")
    if service["legacy"] and p.INCEPTION_USAGE.summary(app.cfg)["exhausted"]:
        return "bad", t("credit used up")
    return "on", t("ready##service")


def schede(app):
    """The services again, one folding part each: what is on first, then what is off, to be turned on again from here."""
    p, cfg = app.programma, app.cfg
    motori(app)
    for child in app.cloud_cards.winfo_children():
        child.destroy()
    app.cloud_key_vars, app.cloud_limit_vars, app.cloud_parts = {}, {}, {}
    declared = [s for s in (p._normalize_provider(item) for item in p._provider_items(cfg)) if s]
    services = p.cloud_providers(cfg)
    seen = {s["id"] for s in services}
    services += [s for s in declared if s["id"] not in seen]
    if not services:
        Testo(app.cloud_cards, t("No service declared: add one below."), "Hint.TLabel").grid(row=0, column=0, sticky="ew")
    for i, service in enumerate(services):
        models = ([service["decision_model"]] if p.decision_capable(service) else []) + service["chat_models"]
        kind = t("decisions and chat") if p.decision_capable(service) else t("chat only, for the LLM blocks")
        part = Pieghevole(app.cloud_cards, service["label"], kind, segno(app, service), service["id"] in app.cloud_opened)
        part.grid(row=i, column=0, sticky="ew")
        part.button.bind("<ButtonRelease-1>", lambda e, s=service["id"], w=part: app.root.after_idle(ricorda, app, s, w), add="+")
        app.cloud_parts[service["id"]] = part, service
        (inception if service["legacy"] else altro)(app, part.inside, service)
        env = t(" or ").join(p.provider_env_names(service["id"]))
        contested = p.CONTESI.nota(cfg, service["id"])
        Testo(part.inside, t("Models: {models}. In modules and blocks they are called {id}/model. Empty key = the variable {variable}, if there is one.",
                             models=", ".join(models) or t("no model declared"), id=service["id"], variable=env)
              + (f"\n{contested}" if contested else ""), "Hint.TLabel").grid(row=8, column=0, sticky="ew", pady=(px(8), 0))


def ricorda(app, service, part):
    if part.winfo_exists():
        (app.cloud_opened.add if part.opened else app.cloud_opened.discard)(service)


def _limiti(app, parent, fields):
    """A row of small fields that save when they are left. fields: (label, variable, note)."""
    line = ttk.Frame(parent)
    for i, (label, var, note) in enumerate(fields):
        line.columnconfigure(i, weight=1, uniform="limits")
        box, field = campo(line, label, var, width=10, hint=note)
        box.grid(row=0, column=i, sticky="new", padx=(px(12) if i else 0, 0))
        field.bind("<FocusOut>", lambda e: app._save_config())
    return line


def altro(app, parent, service):
    """Key, limits and switch of a service added by the owner."""
    key = tk.StringVar(value=service["api_key"])
    limits = {"parallel": tk.StringVar(value=str(service.get("parallel") or "")), "rate": tk.StringVar(value=str(service.get("rate_per_minute") or "")),
              "context": tk.StringVar(value=str(service.get("context_limit") or "")), "enabled": tk.BooleanVar(value=service["enabled"])}
    app.cloud_key_vars[service["id"]], app.cloud_limit_vars[service["id"]] = key, limits
    box, field = campo(parent, t("API key"), key, show="•")
    box.grid(row=0, column=0, sticky="ew")
    field.bind("<FocusOut>", lambda e: app._save_config())
    none = t("empty = no limit")
    _limiti(app, parent, ((t("Parallel requests"), limits["parallel"], none), (t("Requests per minute"), limits["rate"], none),
                          (t("Context (tokens)"), limits["context"], none))).grid(row=1, column=0, sticky="ew", pady=(px(10), 0))
    leva(parent, t("In use (off: hidden from the lists)"), limits["enabled"], app._save_config).grid(row=2, column=0, sticky="w", pady=(px(8), 0))
    for var in (key, *(limits[k] for k in ("parallel", "rate", "context"))):
        var.trace_add("write", lambda *_: app._apply_inception())


def inception(app, parent, service):
    """Inception: also its model, the tokens used and the credit left."""
    p = app.programma
    line = ttk.Frame(parent)
    line.grid(row=0, column=0, sticky="ew")
    line.columnconfigure(0, weight=1)
    box, app.inception_key_entry = campo(line, t("API key"), app.inception_key_var, show="•")
    box.grid(row=0, column=0, sticky="ew")
    app.inception_key_entry.bind("<FocusOut>", lambda e: app._save_config())
    row, (app.inception_key_toggle, _check, _create) = tasti(line, (t("Show"), app.toggle_inception_key), (t("Check##verb"), app.check_inception_key),
                                                            (t("Create a key"), lambda: webbrowser.open(p.INCEPTION_KEYS_URL)))
    row.grid(row=0, column=1, sticky="s", padx=(px(8), 0))
    _limiti(app, parent, ((t("Decision model"), app.inception_model_var, " "),
                          (t("Parallel requests"), app.inception_parallel_var, t("from 1 to {max}", max=p.INCEPTION_PARALLEL_MAX)),
                          (t("Context (tokens)"), app.inception_context_var, t("empty = no limit")))).grid(row=1, column=0, sticky="ew", pady=(px(10), 0))
    use = ttk.Frame(parent)
    use.grid(row=2, column=0, sticky="ew", pady=(px(14), 0))
    use.columnconfigure(1, weight=1)
    box, credit = campo(use, t("Credit (tokens)"), app.inception_credit_var, width=14)
    box.grid(row=0, column=0, sticky="w")
    credit.bind("<FocusOut>", lambda e: app._save_config())
    left = ttk.Frame(use)
    left.grid(row=0, column=1, sticky="sew", padx=(px(16), 0), pady=(0, px(4)))
    left.columnconfigure(0, weight=1)
    Testo(left, app.remaining_var).grid(row=0, column=0, sticky="ew", pady=(0, px(6)))
    app.usage_bar = ttk.Progressbar(left, maximum=100)
    app.usage_bar.grid(row=1, column=0, sticky="ew")
    Testo(parent, app.usage_var, "Hint.TLabel").grid(row=3, column=0, sticky="ew", pady=(px(8), 0))
    tasti(parent, (t("Balance on Inception"), lambda: webbrowser.open(p.INCEPTION_BILLING_URL)), (t("Reset the count"), app.reset_inception_usage))[0].grid(
        row=4, column=0, sticky="w", pady=(px(8), 0))
    Altro(parent, t("How the credit is counted"), t("Inception does not give the balance through the API: the program adds up the tokens of every answer (input and output) "
                    "and takes them off the credit written here. A new account has 100 million free tokens; to match the real balance, write "
                    "the one in Billing and reset the count. Its limit is {n} requests per minute. To turn Inception off, remove the key.",
                    n=service["rate_per_minute"])).grid(row=9, column=0, sticky="ew", pady=(px(4), 0))


def modulo(app, form):
    """The form for a new service: from a known one, or by hand."""
    p = app.programma
    app.cloud_new_vars = {k: tk.StringVar() for k in ("id", "label", "base_url", "decision_model", "chat_models", "api_key",
                                                      "parallel", "rate_per_minute", "context_limit")}
    new = app.cloud_new_vars
    presets = [s for s in p.cloud_provider_presets() if s["id"] != "inception"]
    chosen = tk.StringVar()
    box, preset = campo(form, t("Start from a known provider"), chosen, values=[s["label"] for s in presets], readonly=True, width=24)
    box.grid(row=0, column=0, sticky="w")

    def fill(_event=None):
        s = presets[preset.current()]
        for key in ("id", "label", "base_url"):
            new[key].set(s[key])
        for key in ("parallel", "rate_per_minute"):
            new[key].set(str(s[key] or ""))
    preset.bind("<<ComboboxSelected>>", fill)
    fields = (("label", t("Name"), None), ("id", t("Short name, for the models"), t("e.g. openrouter")), ("base_url", t("API address"), None),
              ("api_key", t("API key"), None), ("chat_models", t("Chat models"), t("separated by commas")),
              ("decision_model", t("Decision model"), t("only for System One APIs")),
              ("parallel", t("Parallel requests"), t("empty = no limit")), ("rate_per_minute", t("Requests per minute"), t("empty = no limit")),
              ("context_limit", t("Context (tokens)"), t("empty = no limit")))
    grid = ttk.Frame(form)
    grid.grid(row=1, column=0, sticky="ew", pady=(px(10), 0))
    for i, (key, label, note) in enumerate(fields):
        grid.columnconfigure(i % 2, weight=1, uniform="new")
        campo(grid, label, new[key], show="•" if key == "api_key" else "", hint=note)[0].grid(
            row=i // 2, column=i % 2, sticky="new", padx=(px(12) if i % 2 else 0, 0), pady=(0, px(10)))
    tasti(form, (t("Add the service"), app._add_cloud_provider, "Primary.TButton"))[0].grid(row=2, column=0, sticky="w", pady=(px(2), 0))
