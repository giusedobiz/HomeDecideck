"""Forecast block (Timestral): predicts the next values of a time series with the Timestral model on the PC
(timestral_modello.py), without training. It receives the series on "serie" (numbers as text, CSV or JSON: read by
timestral_serie.py) and, if needed, other series that go with it (past covariates, one per input: promotions, temperature,
volume...). Outputs: previsione (median, JSON list), basso and alto (the chosen band), prossimo, finale, ultimo, variazione
%, tendenza (sale, scende, stabile), prob_sale (0-1: at the end of the horizon above the last value), incertezza %, punti
(history values used).

It is used only if the program allows it: Timestral among the models allowed on the page (Models > Allowed on the page)
and the model in its folder. The program says so with configura(stato, prevedi); without it the check of the flow gives a
clear error and the block does not run."""
import math

from lingua import N_, port, t, tn

from . import comune
from . import timestral_serie as S

TYPE, TITLE = "timestral", "previsione"
LENIENT = BRANCHES = False
THREADED = True                    # the first use loads the model (seconds): in the thread pool, like Browser
INPUT = "serie"
BANDE = {"80": (0.1, 0.9), "90": (0.05, 0.95), "98": (0.01, 0.99)}
ORIZZONTE_MAX, CONTESTO_MIN, CONTESTO_MAX = 1024, 32, 32768
ORIZZONTE_DEFAULT, CONTESTO_DEFAULT, SOGLIA_DEFAULT = 12, 2048, 1.0
NUMERI = ("prossimo", "finale", "ultimo", "variazione", "prob_sale", "incertezza", "punti")
_NON_CONFIGURATO = N_("Timestral is not configured in the program")
_stato, _prevedi = (lambda: (False, t(_NON_CONFIGURATO))), None


def configura(stato, prevedi):
    """From the program: stato() -> (allowed, reason) and prevedi(history, horizon, covariates) -> (quantiles, levels)."""
    global _stato, _prevedi
    _stato, _prevedi = stato, prevedi


def stato():
    return _stato()


def voce_gpu(node):
    """The item of the GPU plan for this block (a model that runs in the program)."""
    return "pc:timestral"


def _intero(v, default, minimo, massimo):
    try:
        return min(max(int(float(v)), minimo), massimo) if v not in (None, "") else default
    except (TypeError, ValueError, OverflowError):
        return default


def clean(n):
    banda = str(n.get("banda") or "80").strip().rstrip("%")
    if banda not in BANDE:
        raise ValueError(t("Forecast: invalid band (80, 90 or 98)"))
    try:
        soglia = float(str(n.get("soglia") if n.get("soglia") not in (None, "") else SOGLIA_DEFAULT).replace(",", "."))
    except ValueError:
        raise ValueError(t('Forecast: the threshold of "stable" is a number (e.g. 1 = ±1%)')) from None
    if not math.isfinite(soglia) or not 0 <= soglia <= 100:
        raise ValueError(t('Forecast: the threshold of "stable" goes from 0 to 100 (%)'))
    covariate = comune.names(n.get("inputs"), t("Forecast: covariates"))
    return {"orizzonte": _intero(n.get("orizzonte"), ORIZZONTE_DEFAULT, 1, ORIZZONTE_MAX), "banda": banda,
            "soglia": soglia, "log": comune.flag(n.get("log")) if n.get("log") is not None else False,
            "contesto": _intero(n.get("contesto"), CONTESTO_DEFAULT, CONTESTO_MIN, CONTESTO_MAX),
            "campo": str(n.get("campo") or "").strip()[:100], "inputs": covariate,
            "values": comune.fixed_values(n.get("values"), t("Forecast"))}


def inputs(node):
    return [INPUT] + [c for c in node["inputs"] if c != INPUT]


def outputs(node, sources):
    return {"previsione": ("text", None), "basso": ("text", None), "alto": ("text", None),
            **{k: ("number", None) for k in NUMERI}, "tendenza": ("choice", list(S.TENDENZE))}


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato()
    if not ok:
        result.append(("error", f"{title}: {motivo}"))
    if INPUT in node["inputs"]:
        result.append(("error", t('{title}: "{input}" is already the input of the series: give the covariate another name',
                                  title=title, input=INPUT)))
    comune.check_names(node["inputs"], title, result)
    comune.check_sources(inputs(node), title, sources, fixed, fields, result, fissi=(INPUT,))
    for name in inputs(node):
        shown = port(name) if name == INPUT else name
        kind = sources.get(name, ("text", None))[0]
        if name in sources and (kind in ("choice", "bool", "predicate", "score", "gate", "image")
                                or (name == INPUT and kind == "number")):
            result.append(("error", t("{title}: {input} receives {what}, not a series of numbers (connect a text with the "
                                      "numbers: a field, the HTTP response, a CSV)", title=title, input=shown,
                                      what=t("a branch") if kind == "gate" else t("a single value"))))
        elif name not in sources and str(fixed.get(name, "")).strip():
            try:
                S.leggi(fixed[name], node["campo"], S.MIN_PUNTI if name == INPUT else 1)
            except ValueError as exc:
                result.append(("error", f"{title}: {shown}: {exc}"))
    lo, hi = BANDE[node["banda"]]
    quante = len(node["inputs"])
    result.append(("info", t("{title}: predicts {n} steps with Timestral, band {low}-{high}", title=title,
                             n=node["orizzonte"], low=f"{lo:g}", high=f"{hi:g}")
                           + (tn(", {n} covariate", ", {n} covariates", quante) if quante else "")
                           + (t(", on a logarithmic scale") if node["log"] else "")))
    return result


def _vicino(livelli, q):
    return min(range(len(livelli)), key=lambda i: abs(livelli[i] - q))


def run(node, arrived, sources, ctx=None):
    ok, motivo = _stato()
    if not ok or _prevedi is None:
        raise ValueError(motivo if not ok else t(_NON_CONFIGURATO))
    if INPUT not in arrived:
        raise ValueError(t("the series did not arrive"))
    storia = S.leggi(arrived[INPUT], node["campo"])[-node["contesto"]:]
    covariate = []
    for name in node["inputs"]:
        if name in arrived and name != INPUT:
            try:
                covariate.append(S.allinea(S.leggi(arrived[name], node["campo"], 1), len(storia)))
            except ValueError as exc:
                raise ValueError(t("covariate {name}: {error}", name=name, error=exc)) from None
    if node["log"]:
        if any(v <= 0 for v in storia if not math.isnan(v)):
            raise ValueError(t("logarithmic scale: the series must have only values above zero (remove the check mark)"))
        modello_in = [math.log(v) if not math.isnan(v) else math.nan for v in storia]
    else:
        modello_in = storia
    quantili, livelli = _prevedi(modello_in, node["orizzonte"], covariate or None)
    if node["log"]:
        quantili = [[math.exp(v) for v in riga] for riga in quantili]
    lo, hi = BANDE[node["banda"]]
    i_med, i_lo, i_hi = _vicino(livelli, 0.5), _vicino(livelli, lo), _vicino(livelli, hi)
    mediana = [riga[i_med] for riga in quantili]
    basso, alto = [riga[i_lo] for riga in quantili], [riga[i_hi] for riga in quantili]
    return {"previsione": S.elenco(mediana), "basso": S.elenco(basso), "alto": S.elenco(alto),
            **S.riassunto(storia, mediana, basso, alto, quantili[-1], livelli, node["soglia"]), "punti": len(storia)}


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), **{f"{title}.{k}": out.get(k, "")
                                                    for k in ("finale", "variazione", "tendenza", "prob_sale")}}
