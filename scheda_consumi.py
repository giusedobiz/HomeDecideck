"""«Usage» tab of the program: tokens by model (real and estimated in separate columns) and measured energy of the GPU,
for the session, today, the month and all time, with the coverage of the sensor. It reads Contatore.summary() (consumi.py)
every REFRESH_MS, only while the tab is visible. Only tkinter."""
import tkinter as tk
from tkinter import messagebox, ttk

import lingua
from lingua import N_, t

REFRESH_MS = 3000
PERIODS = (("session", N_("Session")), ("today", N_("Today")), ("month", N_("This month")), ("all", N_("All time")))
COLUMNS = (("model", N_("Model"), 230, "w"), ("provider", N_("Where"), 90, "w"), ("requests", N_("Requests"), 80, "e"),
           ("errors", N_("Errors"), 60, "e"), ("tok_in", N_("Tokens in"), 95, "e"), ("tok_out", N_("Tokens out"), 90, "e"),
           ("tok_in_est", N_("Estimated in"), 90, "e"), ("tok_out_est", N_("Estimated out"), 90, "e"),
           ("source", N_("Source##tokens"), 70, "w"))
SOURCES = {"mista": N_("mixed##tokens"), "reali": N_("real##tokens"), "stimati": N_("estimated##tokens")}  # it: stored
ERROR_FG = "#b3261e"


def _figure(text):
    """1,234.5 as it is written in the language of the program (1.234,5 in Italian)."""
    return text.translate({44: ".", 46: ","}) if lingua.language() == "it" else text


def fmt_int(n):
    return _figure(f"{int(n or 0):,}")


def fmt_dec(x, digits=1):
    return _figure(f"{x:,.{digits}f}")


def source_text(source):
    """Where the tokens of a row come from, in words (consumi._source gives the stored value)."""
    return t(SOURCES.get(source, source))


def fmt_wh(wh):
    if wh is None:
        return "—"
    return f"{fmt_dec(wh / 1000, 2)} kWh" if wh >= 1000 else f"{fmt_dec(wh, 2 if wh < 10 else 1)} Wh"


def fmt_span(seconds):
    minutes = int(seconds // 60)
    return f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min" if minutes else f"{int(seconds)} s"


def period_text(view):
    """Lines of a box: requests, real and estimated tokens, energy with the coverage of the sensor."""
    tot = view["totals"]
    real, est = tot["tok_in"] + tot["tok_out"], tot["tok_in_est"] + tot["tok_out_est"]
    n, errors = fmt_int(tot["requests"]), fmt_int(tot["errors"])
    lines = [t("Requests: {n}, with errors: {errors}", n=n, errors=errors) if tot["errors"] else t("Requests: {n}", n=n),
             t("{n} real tokens ({input} in, {output} out)", n=fmt_int(real), input=fmt_int(tot["tok_in"]),
               output=fmt_int(tot["tok_out"]))]
    if est:
        lines.append(t("{n} estimated tokens", n=fmt_int(est)))
    if view["gpu_wh"] is not None and view["sampled_s"]:
        avg = view["gpu_wh"] * 3600 / view["sampled_s"]
        lines.append(t("GPU {energy} · average {watts} W", energy=fmt_wh(view["gpu_wh"]), watts=fmt_dec(avg)))
        lines.append(t("measured for {time} ({share}%)", time=fmt_span(view["sampled_s"]),
                       share=fmt_dec(view["coverage_pct"])))
    else:
        lines.append(t("GPU: no measurement"))
    if view.get("pc_wh_est") is not None:
        lines.append(t("Whole PC (estimate) {energy}", energy=fmt_wh(view["pc_wh_est"])))
    return "\n".join(lines)


class ConsumiTab:
    def __init__(self, parent, contatore, get_config, log=None):
        self.parent, self.contatore, self.get_config, self.log = parent, contatore, get_config, log or (lambda m: None)
        self.period = tk.StringVar(value="today")
        self.power_var, self.problem_var = tk.StringVar(), tk.StringVar()
        self.cards = {}
        self._build()
        self._cycle()

    def _build(self):
        tab = self.parent
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(4, weight=1)
        head = ttk.Frame(tab)
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(1, weight=1)
        ttk.Label(head, text=t("Usage##tokens"), style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(head, textvariable=self.power_var).grid(row=0, column=1, sticky="e")
        ttk.Label(tab, textvariable=self.problem_var, foreground=ERROR_FG, wraplength=660,
                  justify="left").grid(row=1, column=0, sticky="w")

        cards = ttk.Frame(tab)
        cards.grid(row=2, column=0, sticky="ew", pady=(8, 14))
        for i, (key, title) in enumerate(PERIODS):
            cards.columnconfigure(i, weight=1, uniform="cards")
            box = ttk.LabelFrame(cards, text=t(title), padding=(10, 6))
            box.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            var = tk.StringVar()
            ttk.Label(box, textvariable=var, justify="left").pack(anchor="w")
            self.cards[key] = (box, var)

        bar = ttk.Frame(tab)
        bar.grid(row=3, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(bar, text=t("By model"), style="Section.TLabel").pack(side="left")
        for key, title in PERIODS:
            ttk.Radiobutton(bar, text=t(title), value=key, variable=self.period,
                            command=self.refresh).pack(side="left", padx=(12, 0))
        ttk.Button(bar, text=t("Reset##usage"), command=self.reset).pack(side="right")

        table = ttk.Frame(tab)
        table.grid(row=4, column=0, sticky="nsew")
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=[c[0] for c in COLUMNS], show="headings", height=7)
        for key, title, width, anchor in COLUMNS:
            self.tree.heading(key, text=t(title), anchor=anchor)
            self.tree.column(key, width=width, anchor=anchor, stretch=key == "model")
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        ttk.Label(tab, style="Hint.TLabel", wraplength=660, justify="left", text=(
            t("Every call to a model, from page, API, flows and CSV, local (LM Studio) or cloud: also the repeated "
              "attempts and every piece of a split text. Real tokens = declared by the model; estimated = from the "
              "characters, when the model does not declare them. GPU = power read from the NVIDIA driver and added up "
              "over time: the coverage says for how much of the period it was measured. Session = since the program was "
              "opened. Files: consumi.json and the consumi folder.")
        )).grid(row=5, column=0, sticky="w", pady=(8, 0))

    def refresh(self):
        """Draws again now (a click on a period): the round of updates stays only one, that of _cycle."""
        try:
            if self.parent.winfo_ismapped() or not self.tree.get_children():
                self._show(self.contatore.summary(self.get_config()))
        except tk.TclError:  # window closed
            pass

    def _cycle(self):
        self.refresh()
        try:
            self.parent.after(REFRESH_MS, self._cycle)
        except tk.TclError:
            pass

    def _show(self, s):
        if s["power_w"] is not None:
            self.power_var.set(t("GPU now: {watts} W ({sensor})",
                                 watts=fmt_dec(s['power_w']), sensor=s.get('sensor') or t("sensor")))
        else:
            self.power_var.set(t("GPU: NVIDIA sensor not available, only the tokens are counted"))
        self.problem_var.set(s.get("problem") or "")
        for key, title in PERIODS:
            box, var = self.cards[key]
            view = s[key]
            if key == "session":
                box.configure(text=t("Session (since {time})", time=view['started']))
            elif key == "all" and s.get("since"):
                box.configure(text=t("All time (since {date})", date=s['since'][:10]))
            var.set(period_text(view))
        rows = s[self.period.get()]["models"]
        self.tree.delete(*self.tree.get_children())
        for name, row in rows.items():
            self.tree.insert("", "end", values=(
                name, "LM Studio" if row["provider"] == "lmstudio" else row["provider"].capitalize(),
                *(fmt_int(row[k]) for k in ("requests", "errors", "tok_in", "tok_out", "tok_in_est", "tok_out_est")),
                source_text(row["source"])))
        if not rows:
            self.tree.insert("", "end", values=(t("no calls in this period"), *[""] * (len(COLUMNS) - 1)))

    def reset(self):
        if not messagebox.askyesno(t("Reset the usage"), t("Reset all the saved usage (tokens and energy, of every "
                                                         "day)?\nThe calibration of the estimates stays."), parent=self.parent):
            return
        self.contatore.reset()
        self.log(t("Usage reset."))
        self._show(self.contatore.summary(self.get_config()))
