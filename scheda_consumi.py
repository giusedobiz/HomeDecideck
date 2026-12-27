"""«Usage» view of the program: requests, tokens (real and estimated apart) and measured energy of the GPU, side by side for the
session, today, the month and all time; under it the same by model, for the period chosen in the heading. It reads
Contatore.summary() (consumi.py) every REFRESH_MS, only while the view is shown. Only tkinter."""
import tkinter as tk
from tkinter import messagebox, ttk

import lingua
from finestra.parti import Testo, barra
from finestra.stile import Lettere, px
from lingua import N_, t

REFRESH_MS = 3000
PERIODS = (("session", N_("Session")), ("today", N_("Today")), ("month", N_("This month")), ("all", N_("All time")))
COLUMNS = (("model", N_("Model"), 100, "w"), ("provider", N_("Where"), 74, "w"), ("requests", N_("Requests"), 64, "e"),
           ("errors", N_("Errors"), 46, "e"), ("tok_in", N_("Tokens in"), 74, "e"), ("tok_out", N_("Tokens out"), 70, "e"),
           ("tok_in_est", N_("Estimated in"), 76, "e"), ("tok_out_est", N_("Estimated out"), 82, "e"),
           ("source", N_("Source##tokens"), 68, "w"))
FIGURES = (("requests", N_("Requests")), ("errors", N_("With errors")), ("tok_in", N_("Real tokens in")), ("tok_out", N_("Real tokens out")),
           ("estimated", N_("Estimated tokens")), ("energy", N_("Energy of the GPU")), ("power", N_("Average power")),
           ("coverage", N_("Measured for")), ("pc", N_("Whole PC (estimate)")))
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


def figures(view):
    """The figures of a period, already written: {name of FIGURES: text}."""
    tot = view["totals"]
    out = {"requests": fmt_int(tot["requests"]), "errors": fmt_int(tot["errors"]), "tok_in": fmt_int(tot["tok_in"]), "tok_out": fmt_int(tot["tok_out"]),
           "estimated": fmt_int(tot["tok_in_est"] + tot["tok_out_est"]), "energy": "—", "power": "—", "coverage": "—", "pc": "—"}
    if view["gpu_wh"] is not None and view["sampled_s"]:
        out.update(energy=fmt_wh(view["gpu_wh"]), power=f"{fmt_dec(view['gpu_wh'] * 3600 / view['sampled_s'])} W",
                   coverage=f"{fmt_span(view['sampled_s'])} ({fmt_dec(view['coverage_pct'], 0)}%)")
    if view.get("pc_wh_est") is not None:
        out["pc"] = fmt_wh(view["pc_wh_est"])
    return out


class ConsumiTab:
    def __init__(self, vista, contatore, get_config, log=None):
        self.vista, self.contatore, self.get_config, self.log = vista, contatore, get_config, log or (lambda m: None)
        self.period = tk.StringVar(value="today")
        self.power_var, self.problem_var = tk.StringVar(), tk.StringVar()
        self.cells, self.lines, self.since = {}, {}, {}  # {(period, figure): variable}, {figure: labels}, {period: when it starts}
        self._build()
        self._cycle()

    def _build(self):
        box = self.vista.sezione(t("In all"), wide=True)
        Testo(box, self.power_var, "Hint.TLabel").grid(row=0, column=0, sticky="ew")
        self.problem = Testo(box, self.problem_var, "Bad.TLabel")
        table = ttk.Frame(box)
        table.grid(row=2, column=0, sticky="ew", pady=(px(6), 0))
        for column, (key, title) in enumerate(PERIODS, 1):
            table.columnconfigure(column, weight=1, uniform="periods")
            self.since[key] = tk.StringVar(value=" ")
            ttk.Radiobutton(table, text=" " + t(title), value=key, variable=self.period, command=self.refresh).grid(row=0, column=column, sticky="e")
            ttk.Label(table, textvariable=self.since[key], style="Hint.TLabel").grid(row=1, column=column, sticky="e")
        ttk.Frame(table, style="Rule.TFrame", height=1).grid(row=2, column=0, columnspan=5, sticky="ew", pady=px(4))
        for row, (name, title) in enumerate(FIGURES, 3):
            self.lines[name] = [ttk.Label(table, text=t(title), style="Hint.TLabel")]
            for key, _title in PERIODS:
                self.cells[key, name] = tk.StringVar()
                self.lines[name].append(ttk.Label(table, textvariable=self.cells[key, name],
                                                  font=Lettere.strong if name == "requests" else Lettere.text))
            for column, label in enumerate(self.lines[name]):
                label.grid(row=row, column=column, sticky="e" if column else "w", padx=(0, 0 if column else px(16)), pady=px(2))

        models = self.vista.sezione(t("By model"), wide=True, note=t("For the period chosen above."), more=(t("How it is counted"), t(
            "Every call to a model, from page, API, flows and CSV, local (LM Studio) or cloud: also the repeated "
            "attempts and every piece of a split text. Real tokens = declared by the model; estimated = from the "
            "characters, when the model does not declare them. GPU = power read from the NVIDIA driver and added up "
            "over time: the coverage says for how much of the period it was measured. Session = since the program was "
            "opened. Files: consumi.json and the consumi folder.")))
        self.tree = ttk.Treeview(models, columns=[c[0] for c in COLUMNS], show="headings", height=6,
                                 displaycolumns=[c[0] for c in COLUMNS[:-1]])  # the source is said by the columns of the figures
        for key, title, width, anchor in COLUMNS:
            self.tree.heading(key, text=t(title), anchor=anchor)
            self.tree.column(key, width=px(width), minwidth=px(40), anchor=anchor, stretch=key == "model")
        self.tree.grid(row=0, column=0, sticky="nsew")
        barra(models, self.tree)
        ttk.Button(models, text=t("Reset##usage"), command=self.reset).grid(row=1, column=0, sticky="w", pady=(px(10), 0))

    def refresh(self):
        """Draws again now (a click on a period): the round of updates stays only one, that of _cycle."""
        try:
            if self.vista.winfo_ismapped() or not self.tree.get_children():
                self._show(self.contatore.summary(self.get_config()))
        except tk.TclError:  # window closed
            pass

    def _cycle(self):
        self.refresh()
        try:
            self.vista.after(REFRESH_MS, self._cycle)
        except tk.TclError:
            pass

    def _show(self, s):
        if s["power_w"] is not None:
            self.power_var.set(t("GPU now: {watts} W ({sensor})",
                                 watts=fmt_dec(s['power_w']), sensor=s.get('sensor') or t("sensor")))
        else:
            self.power_var.set(t("GPU: NVIDIA sensor not available, only the tokens are counted"))
        self.problem_var.set(s.get("problem") or "")
        if s.get("problem"):
            self.problem.grid(row=1, column=0, sticky="ew")
        else:
            self.problem.grid_remove()
        self.since["session"].set(t("since {time}", time=s["session"]["started"]))
        if s.get("since"):
            self.since["all"].set(t("since {time}", time=s["since"][:10]))
        for key, _title in PERIODS:
            for name, text in figures(s[key]).items():
                self.cells[key, name].set(text)
        for name, labels in self.lines.items():  # a figure that is not measured on this PC has no line
            empty = all(self.cells[key, name].get() == "—" for key, _title in PERIODS)
            for label in labels:
                (label.grid_remove if empty else label.grid)()
        rows = s[self.period.get()]["models"]
        self.tree.configure(height=max(2, min(10, len(rows))))
        self.tree.delete(*self.tree.get_children())
        for name, row in rows.items():
            self.tree.insert("", "end", values=(
                name, "LM Studio" if row["provider"] == "lmstudio" else row["provider"].capitalize(),
                *(fmt_int(row[k]) for k in ("requests", "errors", "tok_in", "tok_out", "tok_in_est", "tok_out_est")),
                source_text(row["source"])))
        if not rows:
            self.tree.insert("", "end", values=(t("no calls"), *[""] * (len(COLUMNS) - 1)))

    def reset(self):
        if not messagebox.askyesno(t("Reset the usage"), t("Reset all the saved usage (tokens and energy, of every "
                                                         "day)?\nThe calibration of the estimates stays."), parent=self.vista):
            return
        self.contatore.reset()
        self.log(t("Usage reset."))
        self._show(self.contatore.summary(self.get_config()))
