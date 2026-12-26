"""PHP analysis block: static security analysis of a PHP file before the decision model (php_lessico + php_analisi, only
Python: PHP is not needed). It receives the code on "codice" (and, if there is one, the name of the file on "nome"),
counts the sensitive functions on the tokens (strings and comments excluded), recognizes the patterns of webshells and
gives a heuristic verdict: CLEAN, REVIEW or SUSPICIOUS (high score = to be reviewed by hand, not "it is malware"). For the
module after it, it prepares the summary and only the flagged lines with a little context: the decision model reads those
instead of the whole file (faster and fewer tokens, in the cloud too). Always available: it uses no models."""
from lingua import port, t

from . import comune
from . import php_analisi as A

TYPE, TITLE = "php_audit", "analisi_php"
LENIENT = BRANCHES = False
THREADED = True   # a huge obfuscated file takes time: in the thread pool of the engine, like Browser
INPUT, NOME = "codice", "nome"
NUMERI = ("punteggio", "critiche", "decoder", "dinamiche", "file_rete", "input", "flag")  # it: output names
_CONTA = {"critiche": "critico", "decoder": "decoder", "dinamiche": "dinamico",
          "file_rete": "file_rete", "input": "input", "flag": "flag"}  # it: output names


def _intero(v, default, minimo, massimo):
    try:
        return min(max(int(float(v)), minimo), massimo) if v not in (None, "") else default
    except (TypeError, ValueError, OverflowError):
        return default


def clean(n):
    review = _intero(n.get("soglia_review"), A.SOGLIA_REVIEW, 1, 1000)
    sospetto = _intero(n.get("soglia_sospetto"), A.SOGLIA_SOSPETTO, 1, 1000)
    if sospetto <= review:
        raise ValueError(t("PHP analysis: the SUSPICIOUS threshold must be higher than the REVIEW one"))
    return {"soglia_review": review, "soglia_sospetto": sospetto, "contesto": _intero(n.get("contesto"), 1, 0, 10),
            "max_righe": _intero(n.get("max_righe"), 80, 5, 1000),  # it: key
            "values": comune.fixed_values(n.get("values"), t("PHP analysis"))}


def inputs(node):
    return [INPUT, NOME]


def outputs(node, sources):
    return {"verdetto": ("choice", list(A.VERDETTI)), **{k: ("number", None) for k in NUMERI},
            "webshell": comune.BOOL, "riassunto": ("text", None), "estratto": ("text", None),
            "righe": ("text", None),  # it: output name
            "json": ("text", None)}


def check(node, title, sources, fixed, fields):
    result = []
    if INPUT not in sources and not str(fixed.get(INPUT, "")).strip() and INPUT not in fields:
        result.append(("error", t("{title}: it receives no code (connect an output, for example the response of an HTTP "
                                  'request, or add the field "codice" to the input)', title=title)))
    for nome in (INPUT, NOME):
        kind = sources.get(nome, ("text", None))[0]
        if nome in sources and kind in ("gate", "image"):
            result.append(("error", t("{title}: {input} receives {what}, not a text", title=title, input=port(nome),
                                      what=t("a branch") if kind == "gate" else t("an image##php"))))
    result.append(("info", t("{title}: REVIEW from {review}, SUSPICIOUS from {suspicious}; the model gets the flagged lines "
                             "(±{around}, at most {max})", title=title, review=node["soglia_review"],
                             suspicious=node["soglia_sospetto"], around=node["contesto"],
                             max=node["max_righe"])))  # it: key
    return result


def _json_entro(rapporto):
    """The report in JSON within TEXT_MAX: if it is too long, fewer occurrences are kept (and it says so), valid JSON."""
    testo = A.in_json(rapporto)
    occ = list(rapporto.get("occorrenze") or [])
    tieni = len(occ)
    while len(testo) > comune.TEXT_MAX and tieni > 0:
        tieni //= 2
        testo = A.in_json({**rapporto, "occorrenze": occ[:tieni], "occorrenze_tolte": len(occ) - tieni})
    return testo


def run(node, arrived, sources, ctx=None):
    codice = comune.testo(arrived.get(INPUT))
    if not codice.strip():
        raise ValueError(t("PHP analysis: the code is empty"))
    nome = comune.testo(arrived.get(NOME)).strip()
    r = A.analizza(codice, node["soglia_review"], node["soglia_sospetto"])
    righe = ", ".join(f"{o['nome']}:{o['riga']}" for o in r["occorrenze"]  # it: keys
                      if o["categoria"] in ("critico", "dinamico", "decoder"))
    return {"verdetto": r["verdetto"], "punteggio": r["punteggio"],
            **{uscita: r["conteggi"][cat] for uscita, cat in _CONTA.items()},
            "webshell": comune.SI if r["webshell"] else comune.NO,
            "riassunto": A.riassunto(r, nome),
            "estratto": A.estratto(codice, r, node["contesto"], node["max_righe"]),  # it: key
            "righe": righe[:2000], "json": _json_entro({**r, "nome": nome})}  # it: output names


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), **{f"{title}.{k}": out.get(k, "")
                                                    for k in ("verdetto", "punteggio", "webshell", "righe")}}  # it: names
