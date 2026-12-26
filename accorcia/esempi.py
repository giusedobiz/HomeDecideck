"""The examples on which it is checked that the answers do not change: first the real ones (values of Evaluate, rows of the
CSV loaded in the page, CSVs in csv/ with the columns of the variables), then those written by the LLM (System flow
"esempi_prova"), also aimed at the answers that never come out. Pure functions (da_csv only reads).

An example: {"variabili": {name: value}, "fonte": "valuta" | "pagina" | "csv/<file>" | "llm" | "fisso", "scopo"?}.
The check "the answers do not change" is the invariance test of CheckList; the almost identical pairs on the two sides of a
border (contrast sets) are the most sensitive examples; with 0 changes on n examples the real rate is up to ~3/n."""
import csv
import io
import json
import re
from collections import Counter
from pathlib import Path

from lingua import t

from .elementi import TIPI, VAR_RE

__all__ = ["ESEMPI_MIN", "ESEMPI_MAX", "ESEMPI_FINALE_MAX", "MIRATI_MAX", "LUNGO_MAX", "SIMILI", "quanti", "da_csv",
           "dal_corpo", "dalla_pagina", "da_llm", "unici", "con_creati", "etichette_di", "etichetta",  # it: names
           "copertura", "mancanti", "margine", "fragili", "vero",
           "testo_mancanti"]  # `scegli`, `valori_prompt`: esempi.X (llm, proposte have theirs)  # it: names

ESEMPI_MIN, ESEMPI_MAX, ESEMPI_FINALE_MAX = 8, 24, 72
MIRATI_MAX = 8            # examples aimed at the answers that never come out
RIGHE_MAX = 200           # rows read from a CSV (page or csv/)
LUNGO_MAX = 60_000        # a longer real example (characters of all the variables) is skipped: it would go in pieces and
                          # make the check slow
LLM_MAX = 8_000           # characters of every variable written by the LLM
SIMILI = 0.9              # near duplicates: words in common (Jaccard) from here up
CAMPIONE = 32             # near duplicates: first one word out of CAMPIONE is compared (chosen by the fingerprint of the word,
CAMPIONE_MIN, CAMPIONE_SIMILI = 16, 0.7  # the same in all the examples); below CAMPIONE_SIMILI the Jaccard is not computed
FILE_MAX = 20 * 1024 * 1024
FILE_LETTI = 300          # the most recent CSVs


def vero(esempio):
    return esempio.get("fonte") != "llm"


def _si_no():
    """The two answers of a yes/no question as they are shown and given to the LLM."""
    return [t("yes"), t("no")]


def etichette_di(q):
    """The possible answers of a question (None if the choices come from the {{variables}})."""
    if q.get("type") == "predicate":
        return _si_no()
    if q.get("type") == "choice":
        valori = [c.get("value") for c in q.get("choices") or []]
        return None if any(VAR_RE.search(str(v)) for v in valori) else valori
    return [lv.get("label") for lv in q.get("levels") or []]


def quanti(template):
    """How many examples the search needs: two for every possible answer, from ESEMPI_MIN to ESEMPI_MAX. Without
    {{variables}} only one: the input is always that."""
    if not template.get("variables"):
        return 1
    etichette = sum(len(etichette_di(q) or [None, None]) for q in template.get("questions") or [])
    return min(ESEMPI_MAX, max(ESEMPI_MIN, 2 * etichette))


def _testo(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return str(v)
    return v if isinstance(v, str) else None


def _completo(template, valori, massimo=None):
    """{name: text} if all the variables are there, not empty (and none over massimo characters), otherwise None."""
    nomi = template.get("variables") or []
    if not isinstance(valori, dict) or not nomi:
        return None
    out = {}
    for n in nomi:
        testo = _testo(valori.get(n))
        if testo is None or not testo.strip() or (massimo and len(testo) > massimo):
            return None
        out[n] = testo
    return out if sum(len(x) for x in out.values()) <= LUNGO_MAX else None


def _separatore(testo):
    prima = (testo.splitlines() or [""])[0]
    return max((";", ",", "\t"), key=prima.count) if any(c in prima for c in ";,\t") else ","


def da_csv(template, cartella, limite=RIGHE_MAX):
    """The rows of the input CSVs (*_input.csv, from the most recent) that have the columns of all the variables of the module
    (the file name does not count: it is the one of the loaded CSV, not of the module). Rows with an empty variable skipped."""
    if not template.get("variables") or not cartella:
        return []
    try:
        files = sorted(Path(cartella).glob("*_input.csv"), key=lambda p: p.stat().st_mtime, reverse=True)[:FILE_LETTI]
    except OSError:
        return []
    out = []
    for f in files:
        try:
            if f.stat().st_size > FILE_MAX:
                continue
            testo = f.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        lettore = csv.DictReader(io.StringIO(testo), delimiter=_separatore(testo))
        colonne = {str(c).strip(): c for c in lettore.fieldnames or [] if c is not None}
        if not all(n in colonne for n in template["variables"]):
            continue
        try:
            for riga in lettore:
                valori = _completo(template, {n: riga.get(colonne[n]) for n in template["variables"]})
                if valori:
                    out.append({"variabili": valori, "fonte": f"csv/{f.name}"})
                    if len(out) >= limite:
                        return out
        except csv.Error:
            continue
    return out


def dal_corpo(template, righe):
    """The rows of the CSV loaded in the page (objects column -> value), at most RIGHE_MAX."""
    out = []
    for r in (righe or [])[:RIGHE_MAX] if isinstance(righe, list) else []:
        valori = _completo(template, r)
        if valori:
            out.append({"variabili": valori, "fonte": "pagina"})  # it: stored value
    return out


def dalla_pagina(template, variabili):
    """The values of Evaluate, if they are all there."""
    valori = _completo(template, variabili)
    return [{"variabili": valori, "fonte": "valuta"}] if valori else []


def da_llm(dati, template):
    """The examples of the LLM's answer {"esempi": [{"variabili": {...}, "scopo": "..."}]}: only those with all the
    variables as text, at most LLM_MAX characters each."""
    out = []
    elenco = dati.get("esempi") if isinstance(dati, dict) else None
    for e in elenco if isinstance(elenco, list) else []:
        valori = _completo(template, e.get("variabili") if isinstance(e, dict) else None, LLM_MAX)
        if valori:
            scopo = e.get("scopo")
            out.append({"variabili": valori, "fonte": "llm", "scopo": str(scopo)[:200] if isinstance(scopo, str) else ""})
    return out


def _parole(esempio):
    return set(re.findall(r"\w+", " ".join(esempio["variabili"].values()).lower()))


def _chiave(esempio):
    return json.dumps(esempio["variabili"], sort_keys=True, ensure_ascii=False)


def _campione(parole):
    return frozenset(p for p in parole if hash(p) % CAMPIONE == 0)


def _quasi(parole, campione, tenuti):
    """True if parole has at least SIMILI of Jaccard with one of the kept ones [(words, sample)]. The Jaccard does not reach
    SIMILI if the lengths are too different, and it is skipped if the samples (large enough) are far apart: long texts
    that are all different (code, emails) are no longer compared word by word in pairs."""
    n = len(parole)
    for p, c in tenuti:
        m = len(p)
        if min(n, m) < SIMILI * max(n, m):
            continue
        if len(campione) >= CAMPIONE_MIN and len(c) >= CAMPIONE_MIN \
                and len(campione & c) < CAMPIONE_SIMILI * len(campione | c):
            continue
        if len(parole & p) >= SIMILI * len(parole | p):
            return True
    return False


def unici(esempi):
    """Without duplicates; without near duplicates among the real examples (the repeated rows of a CSV). Among those of the
    LLM the almost identical ones stay: they are the pairs asked for on purpose on the two sides of a border."""
    visti, tenuti, out = set(), [], []
    for e in esempi:
        chiave = _chiave(e)
        if chiave in visti:
            continue
        if vero(e):
            parole = _parole(e)
            campione = _campione(parole)
            if parole and _quasi(parole, campione, tenuti):
                continue
            tenuti.append((parole, campione))
        visti.add(chiave)
        out.append(e)
    return out


def con_creati(veri, creati):
    """The real ones (already unique) plus the LLM's examples that are not exact duplicates: among the LLM's ones near
    duplicates are not looked for (as in unici), so the comparisons among the real ones are not made again."""
    visti, out = {_chiave(e) for e in veri}, list(veri)
    for e in creati:
        chiave = _chiave(e)
        if chiave not in visti:
            visti.add(chiave)
            out.append(e)
    return out


def _lunghezza(e):
    return sum(len(v) for v in e["variabili"].values())


def scegli(esempi, n):
    """(chosen, rest): the real ones first; among the real ones, if there are more than n, spread by length (quantiles); then
    the LLM's. The rest (real ones first) is for the final check."""
    veri = [e for e in esempi if vero(e)]
    creati = [e for e in esempi if not vero(e)]
    if len(veri) > n:
        ordine = sorted(range(len(veri)), key=lambda i: (_lunghezza(veri[i]), i))
        presi = []
        for k in range(n):
            i = ordine[round(k * (len(ordine) - 1) / max(n - 1, 1))]
            if i not in presi:
                presi.append(i)
        for i in ordine:  # equal quantiles (repeated lengths): filled with the closest ones
            if len(presi) >= n:
                break
            if i not in presi:
                presi.append(i)
        scelti = [veri[i] for i in sorted(presi)]
        resto = [e for i, e in enumerate(veri) if i not in presi] + creati
        return scelti, resto
    scelti = veri + creati[:max(0, n - len(veri))]
    return scelti, creati[max(0, n - len(veri)):]


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def etichetta(q, a):
    """The answer in short: yes/no (p ≥ 0.5), the leading choice, the rounded level."""
    if not isinstance(a, dict):
        return None
    if q.get("type") == "predicate":
        return _si_no()[0 if _f(a.get("noul")) >= 0.5 else 1]
    if q.get("type") == "choice":
        return None if a.get("choice") is None else str(a.get("choice"))
    livelli = [lv.get("label") for lv in q.get("levels") or []]
    if not livelli:
        return None
    return livelli[min(max(int(round(_f(a.get("score")))), 0), len(livelli) - 1)]


def copertura(template, risposte):
    """{question: {label: how many times it comes out}} on the answers (System One) of the original module."""
    out = {}
    for q in template.get("questions") or []:
        etichette = etichette_di(q)
        if etichette is None:
            continue
        conta = Counter(etichetta(q, (r or {}).get(q["name"])) for r in risposte)
        out[q["name"]] = {e: conta.get(e, 0) for e in etichette}
    return out


def mancanti(template, cop):
    """[[question, label]] of the answers that never come out, in the order of the module."""
    return [[q, e] for q, conta in cop.items() for e, c in conta.items() if c == 0]


def margine(risposta, soglie=()):
    """How far the answer is from a border: yes/no from 0.5 and from the thresholds of the flows; choice first − second;
    score from the half level."""
    a = risposta if isinstance(risposta, dict) else {}
    if a.get("type") == "noul":
        p = _f(a.get("noul"))
        m = abs(p - 0.5)
        for op, v in soglie or ():
            if op in ("gte", "lt"):
                try:
                    m = min(m, abs(p - float(str(v).replace(",", "."))))
                except ValueError:
                    pass
        return m
    if a.get("type") == "choice":
        probs = sorted((_f(v) for v in (a.get("probabilities") or {}).values()), reverse=True)
        return probs[0] - probs[1] if len(probs) > 1 else 1.0
    if a.get("type") == "score":
        return abs(_f(a.get("score")) % 1 - 0.5)
    return 1.0


def fragili(risposte_rif, soglie=None, cadute=None):
    """The indexes of the examples from the most fragile: first those that already made a proposal fail, then from the
    smallest margin (over all the questions)."""
    soglie, cadute = soglie or {}, cadute or {}

    def piu_piccolo(i):
        r = risposte_rif.get(i) or {}
        return min((margine(a, soglie.get(q)) for q, a in r.items()), default=1.0)
    return sorted(risposte_rif, key=lambda i: (-cadute.get(i, 0), piu_piccolo(i), i))


def testo_mancanti(template, manc):
    """"These answers are still missing: d2 = high, d5 = no. Write examples only for these." (empty if nothing is
    missing). The questions are d1, d2...: the decision model does not see the names."""
    if not manc:
        return ""
    ids = {q["name"]: f"d{i + 1}" for i, q in enumerate(template.get("questions") or [])}
    voci = ", ".join(f"{ids.get(q, q)} = {e}" for q, e in manc)
    return t("These answers are still missing: {list}. Write examples only for these.", list=voci)


def valori_prompt(template, quanti_, manc=()):
    """The variables of the "esempi_prova" flow: modulo (input and questions with the possible answers), quanti, mancanti."""
    domande = []
    for i, q in enumerate(template.get("questions") or []):
        d = {"id": f"d{i + 1}", "tipo": t(TIPI[q["type"]]) if q.get("type") in TIPI else None,
             "istruzioni": q.get("instructions")}
        if q.get("type") == "predicate":
            d["risposte"] = _si_no()  # it: key
            for k, nome in (("if_true", t("when it is yes")), ("if_false", t("when it is no"))):
                if q.get(k):
                    d[nome] = q[k]
        else:
            chiave, campo = ("choices", "value") if q.get("type") == "choice" else ("levels", "label")
            d["risposte"] = [{"valore": o.get(campo),  # it: key
                              **({"descrizione": o["description"]} if o.get("description") else {})}
                             for o in q.get(chiave) or []]
        domande.append(d)
    modulo = {"descrizione": str(template.get("description") or "")[:600], "formato": template.get("state_format"),
              "input": template.get("input"), "variabili": template.get("variables") or [], "domande": domande}  # it: key
    return {"modulo": json.dumps(modulo, ensure_ascii=False), "quanti": str(int(quanti_)),  # it: key
            "mancanti": testo_mancanti(template, manc)}
