"""Models view: the list of what is on this PC and in the cloud, with what is in memory, and the load settings of the chosen model."""
import tkinter as tk
from tkinter import ttk

from finestra import stile
from finestra.panoramica import descrivi
from finestra.parti import Pieghevole, Suggerimento, campo, tasti
from finestra.stile import Lettere, px
from lingua import N_, number, t

# what each load setting does: name and explanation, main ones first
SETTING_HELP = {
    "context": (N_("Context (tokens)"),
                N_("How many tokens the model keeps in memory, shared by the running evaluations: text, questions and "
                   "images together. Automatic: 32768 (or the maximum of the model), so even many long requests fit "
                   "together; it costs little memory.")),
    "gpu": (N_("GPU"),
                N_("How much of the model is in the video card: max all of it (faster), off none (processor only, much "
                   "slower), 0.5 half. Automatic: LM Studio decides (all of it, if it fits). If you write it, the model "
                   "loads with 'lms load' and the batches stay those of LM Studio.")),
    "parallel": (N_("Parallel requests"),
                N_("How many evaluations the model does at the same time: the rows of a CSV and the blocks of a flow go "
                   "together. Automatic: 32 for small models (d1 from 44 to about 100 requests per second), 4 for large "
                   "ones (Clef: more does not speed it up, it only makes the wait longer).")),
    "ttl": (N_("Unload after (s)"),
                N_("If the model receives no evaluations for these seconds it is taken out of memory and frees the GPU; "
                   "at the next evaluation it loads again on its own (a few seconds of waiting). Empty: it stays loaded, "
                   "faster.")),
    "flash_attention": (N_("Flash attention"),
                N_("An optimized way to compute the attention of the model: faster and with less memory, same answers. "
                   "Automatic: on (LM Studio decides); set no only if a model gives errors.")),
    "kv_gpu": (N_("KV cache in the GPU"),
                N_("The KV cache is the working memory where the model keeps the context it has already read. Automatic: "
                   "in the GPU, faster and at full precision. no: in the RAM of the PC, it frees video memory but slows "
                   "down.")),
    "eval_batch": (N_("Evaluation batch"),
                N_("How many tokens of the input the model processes in one step. Automatic: same as the context (with d1 "
                   "about +28% speed compared with 4096); it costs no memory.")),
    "physical_batch": (N_("Physical batch"),
                N_("How many tokens reach the GPU in one go. Some models, such as Cloudflare Clef, read each input all at "
                   "once: with LM Studio's 512 they refuse texts longer than 512 tokens. Automatic: 8192 (texts up to "
                   "8192 tokens, 1-2 GB more memory).")),
}

ROW, HEAD, FOOT = 50, 56, 98  # of the list, at 100%


class Elenco:
    """The list of the models on its pane of glass. For the program it is as the drop-down it took the place of: ["values"] holds the
    labels, current() the chosen row; what is shown comes from app.models."""

    def __init__(self, vista, app):
        self.vista, self.app, self.labels, self.chosen = vista, app, (), -1

    def __setitem__(self, _name, labels):
        self.labels = tuple(labels)
        self.chosen = min(self.chosen, len(self.labels) - 1)
        self.vista.presto()

    def __getitem__(self, _name):
        return self.labels

    def current(self, i=None):
        if i is None:
            return self.chosen
        self.chosen = i
        fit = self.vista.tops.get("fit", 6)
        top = self.vista.tops.get("models", 0)
        self.vista.tops["models"] = max(min(top, i), i - fit + 1, 0)  # in sight
        self.vista.presto()

    def scegli(self, i):
        self.current(i)
        self.app._on_model_selected()

    def righe(self):
        """[(mark, name, line under it, size, on the page)], one for each model."""
        app, p, out = self.app, self.app.programma, []
        for m in app.models:
            cloud = p.is_cloud(m["modelKey"], app.cfg)
            mark, words = ("on", t("in the cloud, always ready")) if cloud else descrivi(app, m)
            out.append((mark, m.get("displayName", m["modelKey"]), words, "" if cloud else number(f"{m.get('sizeBytes', 0) / 1e9:.1f} GB"),
                        p.model_allowed(app.cfg, m["modelKey"])))
        return out

    # ---------- drawing
    def disegna(self, tela, x, y, width, height):
        app, pad = self.app, px(18)
        rows = self.righe()
        fit = max(4, min(len(rows) or 4, 8, (height - px(HEAD + FOOT + 150)) // px(ROW)))
        tall = px(HEAD) + fit * px(ROW) + px(FOOT)
        tela.carta(x, y, width, tall)
        tela.testo(x + pad, y + px(28), t("Models of this PC and of the cloud"), Lettere.section)
        tela.tasto(x + width - pad + px(6), y + px(13), t("Refresh list"), lambda: app.task(app._refresh_all), "plain", right=True)
        tela.tops["fit"] = tela.elenco("models", x + px(8), y + px(HEAD), width - px(16), fit * px(ROW), list(enumerate(rows)), px(ROW),
                                       lambda _n, row, *place: self.riga(tela, *row, *place))
        if not rows:
            tela.testo(x + pad, y + px(HEAD) + px(20), t("No models: press Refresh list."), colour=stile.MUTED)
        low = y + tall - px(FOOT) + px(12)
        tela.linea(x + pad, low, x + width - pad)
        at = x + pad
        for text, command in ((app.allowed_text, app.show_allowed), (t("Unload all"), lambda: app.task(app._unload_all))):
            at += tela.tasto(at, low + px(12), text, command) + px(8)
        tela.leva(x + pad, low + px(64), app.multi_var.get(), self.insieme, "several models")
        tela.testo(x + pad + px(54), low + px(64), t("Several models together if the GPU memory is enough"), room=width - 2 * pad - px(54))
        tela.sfondo()
        return y + tall + px(16)

    def insieme(self):
        self.app.multi_var.set(not self.app.multi_var.get())
        self.app._save_config()
        self.vista.presto()

    def riga(self, tela, i, row, x, y, width):
        app, (mark, name, words, size, allowed) = self.app, row
        key, middle, pad = app.models[i]["modelKey"], y + px(ROW) // 2, px(10)
        tela.zona((x, y + px(1), x + width, y + px(ROW - 1)), lambda: self.scegli(i), "row " + key, i == self.chosen)
        tela.segno(x + pad, middle, mark)
        taken = pad
        if size and mark != "wait":
            loaded = key in app.stato.live
            taken += tela.tasto(x + width - pad, middle - px(16), t("Unload##model") if loaded else t("Load##model"),
                                (lambda: app.unload_this(key)) if loaded else (lambda: app.load_this(key)), "white" if i == self.chosen else "", right=True, over=True, name="do " + key, width=px(84))
        columns = px(96) + px(12)
        right = x + width - px(94) - px(14)
        tela.testo(right, middle, size, Lettere.small, stile.MUTED, "e")
        page = right - px(64)
        tela.testo(page, middle, t("on the page") if allowed else t("not on the page"), Lettere.small, stile.INK if allowed else stile.MUTED, "e")
        room = page - columns - x - pad - px(26)
        tela.testo(x + pad + px(26), middle - px(10), name, Lettere.strong if i == self.chosen else Lettere.text, room=room)
        tela.testo(x + pad + px(26), middle + px(10), words, Lettere.small, stile.MUTED, room=room)


def costruisci(vista, app):
    p = app.programma
    app.defaults_var, app.allowed_text, app.allowed_window = tk.StringVar(), "", None
    app.multi_var = tk.BooleanVar(value=app.cfg.get("multi_model", True))
    app.model_box = Elenco(vista, app)
    vista.disegno = app.model_box.disegna

    fields = vista.sezione(t("Load settings"), wide=True, note=app.defaults_var)
    app.setting_vars = {k: tk.StringVar() for k in p.SETTING_KEYS + p.ADVANCED_KEYS}
    app.auto_vars = {k: tk.StringVar() for k in app.setting_vars}
    gpu, yes_no = ("", "auto", "max", "off", "0.5"), ("", t("yes"), t("no"))  # saved as in YES_NO
    choices = {"gpu": gpu, "flash_attention": yes_no, "kv_gpu": yes_no}
    app.setting_fields = {}

    def group(parent, keys):
        line = ttk.Frame(parent)
        for i, key in enumerate(keys):
            line.columnconfigure(i, weight=1, uniform="fields")
            box, field = campo(line, t(SETTING_HELP[key][0]), app.setting_vars[key], values=choices.get(key), hint=app.auto_vars[key])
            box.grid(row=0, column=i, sticky="ew", padx=(px(12) if i else 0, 0))
            Suggerimento(field, t(SETTING_HELP[key][1]))
            app.setting_fields[key] = field
        return line
    group(fields, p.SETTING_KEYS).grid(row=0, column=0, sticky="ew")
    app.advanced = Pieghevole(fields, t("Advanced##settings"))
    app.advanced.grid(row=1, column=0, sticky="ew", pady=(px(10), 0))
    app.advanced.inside.configure(padding=(0, px(4), 0, px(4)))
    group(app.advanced.inside, p.ADVANCED_KEYS).grid(row=0, column=0, sticky="ew")
    tasti(fields, (t("Back to automatic"), app._clear_settings), (t("What do they do?"), app.show_setting_help))[0].grid(
        row=2, column=0, sticky="w", pady=(px(10), 0))
    app.setting_help = None  # window of the legend, opened with "What do they do?"


def legenda(app):
    """The window with what each load setting does."""
    win, body = stile.finestrella(app.root, t("What the load settings do"))
    win.transient(app.root)
    for column, title in enumerate((t("Main##settings"), t("Advanced##settings"))):
        ttk.Label(body, text=title, style="Section.TLabel").grid(row=0, column=column, sticky="w", padx=(0, px(24)), pady=(0, px(8)))
    for i, (title, text) in enumerate(SETTING_HELP.values()):
        item = ttk.Frame(body)
        item.grid(row=1 + i % 4, column=i // 4, sticky="nw", padx=(0, px(24)), pady=(0, px(12)))
        ttk.Label(item, text=t(title), font=Lettere.strong).pack(anchor="w")
        ttk.Label(item, text=t(text), style="Hint.TLabel", wraplength=px(350), justify="left").pack(anchor="w")
    ttk.Label(body, style="Hint.TLabel", wraplength=px(730), justify="left", text=(
        t("Empty field = automatic: the program chooses the fastest values for the model and the GPU (measured on an "
          "RTX 5090) and leaves GPU, flash attention and KV cache to LM Studio, which already sets them at their "
          "best. The model loads with LM Studio's API, the only one that accepts the batches; Unload after is applied "
          "by the program. Only if you write a share of GPU by hand (max, off, 0.5) and no advanced option, 'lms "
          "load' is used. Changes apply at the next load."))).grid(row=5, column=0, columnspan=2, sticky="w", pady=(px(4), px(12)))
    ttk.Button(body, text=t("Close"), command=win.destroy).grid(row=6, column=1, sticky="e")
    return win
