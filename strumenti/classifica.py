"""Classify block: says which of the labels written in words a photo matches (zero-shot classification: no training) with
SigLIP 2 on the PC (classifica_modello.py), multilingual: the labels can be written in English or in Italian ("receipt,
invoice, product photo, landscape"). The photo arrives on "immagine" as in Depth; the labels from the field of the block,
from a fixed value or from a wire.

Modes: one (stored as "una": the best label among those written, the relative probabilities add up to 1) or several
(stored with the second word of MODI: all the labels above the threshold, each on its own, for tags).

Outputs: classe (the best label: a choice among those written, it can go to Switch), punteggio (its relative
probability, 0-1), certezza (how much the photo really matches the class, 0-1, independent of the others), punteggi
(JSON {label: relative probability}), classi (JSON list: in mode several those above the threshold, otherwise the class),
trovato (yes/no: at least one above the threshold).

It is used only if the program allows it (Vision among the allowed ones and the model in the CLASSIFICA folder):
configura(stato, punteggi, assets)."""
import json
import math

from lingua import N_, t

from . import comune
from . import visione as V

TYPE, TITLE = "classifica", "classifica"
LENIENT = BRANCHES = False
THREADED = True
INPUT, ETICHETTE = V.INPUT, "etichette"
IMMAGINI = (INPUT,)
MODELLI = {"veloce": "siglip2_base", "preciso": "siglip2_large"}
MODI = ("una", "più")  # it: stored values
FRASE = N_("a photo of {}.")
LATO_DEFAULT = 1024
_NON_CONFIGURATO = N_("Classify is not configured in the program")
_stato = lambda variante="siglip2_base": (False, t(_NON_CONFIGURATO))  # noqa: E731
_punteggi, _assets = None, (lambda: ".")


def configura(stato, punteggi, assets):
    """From the program: stato(variant) -> (allowed, reason); punteggi(photo, labels, variant, sentence) ->
    [independent probabilities 0..1]; assets() -> folder of the files read by name."""
    global _stato, _punteggi, _assets
    _stato, _punteggi, _assets = stato, punteggi, assets


def stato(variante="siglip2_base"):
    return _stato(variante)


def voce_gpu(node):
    return f"pc:classifica/{MODELLI.get(node.get('modello'), 'siglip2_base')}"  # it: key


def clean(n):
    modello = str(n.get("modello") or "veloce").strip().lower()  # it: stored value
    if modello not in MODELLI:
        raise ValueError(t("Classify: invalid model (veloce = fast, preciso = accurate)"))
    modo = str(n.get("modo") or "una").strip().lower().replace("piu", "più")  # it: stored values
    if modo not in MODI:
        raise ValueError(t("Classify: invalid mode (una = one, più = several)"))
    try:
        soglia = int(float(str(n.get("soglia") if n.get("soglia") not in (None, "") else 50).replace(",", ".")))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(t("Classify: the threshold is a number from 1 to 99")) from None
    if not 1 <= soglia <= 99:
        raise ValueError(t("Classify: the threshold goes from 1 to 99 (%)"))
    frase = " ".join(str(n.get("frase") or t(FRASE)).split())[:120]
    testo = n.get(ETICHETTE)
    return {"modello": modello, "modo": modo, "soglia": soglia, "frase": frase,  # it: keys
            "etichette": ", ".join(V.etichette(testo, t("Classify"))) if testo not in (None, "") else "",
            "lato_max": V.lato(n, LATO_DEFAULT), "values": comune.fixed_values(n.get("values"), t("Classify"))}


def inputs(node):
    return [INPUT, ETICHETTE]  # etichette: a wire or a fixed value wins over the field of the block


def _scelte(node, sources):
    if ETICHETTE in (sources or {}):
        return None
    try:
        return V.etichette(str((node.get("values") or {}).get(ETICHETTE, "")).strip() or node["etichette"]) or None
    except ValueError:
        return None


def outputs(node, sources):
    scelte = _scelte(node, sources)
    return {"classe": ("choice", scelte) if scelte else ("text", None), "punteggio": ("number", None),
            "certezza": ("number", None), "punteggi": ("text", None), "classi": ("text", None),  # it: output names
            "trovato": comune.BOOL}  # it: output name


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato(MODELLI[node["modello"]])  # it: key
    if not ok:
        result.append(("error", f"{title}: {motivo}"))
    result += V.check_immagine(node, title, sources, fixed, fields, _assets())
    scritte = _scelte(node, sources)
    if ETICHETTE in sources or ETICHETTE in fields:
        result.append(("info", t("{title}: the labels arrive on labels", title=title)))
    elif not scritte:
        result.append(("error", t("{title}: write at least two labels to choose from (e.g. cat, dog)", title=title)))
    elif node["modo"] == "una" and len(scritte) < 2:  # it: stored value
        result.append(("warning", t("{title}: with a single label in mode one the class is always that one: add others or "
                                    "use the mode several (yes/no with the threshold)", title=title)))
    else:
        una = node["modo"] == "una"  # it: stored value
        quali = t("the best") if una else t("those above {threshold}%", threshold=node["soglia"])
        result.append(("info", t("{title}: {which} among {names}", title=title, which=quali,
                                 names=", ".join(scritte[:12]) + ("…" if len(scritte) > 12 else ""))))
    return result


def relative(probabilita):
    """The relative probabilities (softmax of the logits): they add up to 1, to choose among the labels."""
    logit = [math.log(max(p, 1e-9)) - math.log(max(1 - p, 1e-9)) for p in probabilita]
    alto = max(logit)
    e = [math.exp(x - alto) for x in logit]
    return [x / sum(e) for x in e]


def run(node, arrived, sources, ctx=None):
    ctx = ctx or {}
    variante = MODELLI[node["modello"]]  # it: key
    ok, motivo = _stato(variante)
    if not ok or _punteggi is None:
        raise ValueError(motivo if not ok else t(_NON_CONFIGURATO))
    arrivate = arrived.get(ETICHETTE)
    nomi = V.etichette(arrivate if arrivate not in (None, "") else node["etichette"], t("Classify"))
    if not nomi:
        raise ValueError(t("Classify: no labels to choose from"))
    foto = V.foto(arrived.get(INPUT), sources, ctx, _assets(), t("Classify"), node["lato_max"])
    assolute = _punteggi(foto, nomi, variante, node["frase"])
    rel = relative(assolute)
    i = max(range(len(nomi)), key=lambda k: assolute[k])
    soglia = node["soglia"] / 100
    if node["modo"] == "più":  # it: stored value
        classi = [n for n, p in sorted(zip(nomi, assolute), key=lambda c: -c[1]) if p >= soglia]
        trovato = bool(classi)
    else:
        classi, trovato = [nomi[i]], rel[i] >= soglia
    return {"classe": nomi[i], "punteggio": round(rel[i], 4), "certezza": round(assolute[i], 4),
            "punteggi": json.dumps({n: round(p, 4) for n, p in sorted(zip(nomi, rel), key=lambda c: -c[1])},
                                   ensure_ascii=False),
            "classi": json.dumps(classi, ensure_ascii=False),
            "trovato": comune.SI if trovato else comune.NO}  # it: output name


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), **{f"{title}.{k}": out.get(k, "") for k in ("classe", "punteggio")}}
