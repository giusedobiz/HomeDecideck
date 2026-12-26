"""The gains of the shortening (pure functions, except testo_lmstudio which makes two calls).

Real tokens against declared ones: LM Studio declares the text once per question (declared = questions × (text +
prompt) + questions) but reads it once. The real saving comes out exact from the declared ones, the model of the prompt
cancels out:
    saving = (d_before − d_after) − (n − 1) × Δtext
with d_* the mean of input_tokens_dichiarati on the SAME examples and Δtext = 0 if the text of the input does not change.
The total before: real = declared − (n − 1) × (text + prompt), with text = d(state, q1) − d("", q1) and
prompt = d("", probe) − SONDA_TOKEN (largest error (n − 1) × 2 tokens). In the cloud Inception already counts the real
tokens: mean of usage.input_tokens.
The potential (before spending calls) is an estimate made of rules ("True if" prefixes, fillers, repeated sentences,
excess over the typical length), with the characters per token measured on d1-3b on Oct 26."""
import json
import math
import re

from .elementi import VAR_RE, estrai, fisso

__all__ = ["CARATTERI_PER_TOKEN", "POTENZIALE_MIN", "SONDA_TOKEN", "SONDA", "FISSO_DOMANDA", "FISSO_OPZIONE",  # it: names
           "potenziale", "ripaga", "stima_chiamata", "token_di", "testo_lmstudio", "veri_lmstudio",  # it: names
           "delta_lmstudio", "medi_cloud", "media", "ms", "totali", "pareggio"]

CARATTERI_PER_TOKEN = {"testo": 3.3, "istruzioni": 3.8, "se_vero": 3.5, "se_falso": 3.5, "descrizione": 5.1}  # it: key
POTENZIALE_MIN = {"token": 10, "percento": 3.0}  # below one of the two the check does not pay off: it stops (unless forced)
SONDA_TOKEN = 20  # the question "?" measured on d1-3b
SONDA = {"type": "noul", "instructions": "?"}
FISSO_DOMANDA, FISSO_OPZIONE = 18, 6.3  # cost that cannot be removed: per question and per choice or level

# estimate of the potential (from scratchpad/accorcia/ridondanze.py, tried on the 51 modules of Oct 26)
PREFISSI_VERITA = re.compile(r"^\s*(vero|falso|true|false)\b[\s,:.\-–]*(se|if|quando|when)?\s*", re.IGNORECASE)
RIEMPITIVI = ("per esempio", "ad esempio", "for example", "true only if", "true if",  # it: words of the texts
              "in qualsiasi", "this php code", "at least one of", "almeno uno di")  # it: words of the texts
SOGLIA = {"istruzioni": 100, "criterio": 60, "descrizione": 50,
          "testo": 60}  # characters beyond which it is wordy  # it: key
QUOTA_PROLISSO, QUOTA_ECO, TETTO, MIN_PAROLE_FRASE = 0.30, 0.6, 0.5, 4


def _parole(testo):
    return re.findall(r"[\wÀ-ÿ$'(]+", (testo or "").lower())


def _eco(testo, riferimento):
    rif = set(_parole(riferimento))
    return sum(len(p) + 1 for p in _parole(testo) if p in rif and len(p) > 3)


def _frasi_ripetute(testi, minimo=MIN_PAROLE_FRASE):
    viste = {}
    for i, t in enumerate(testi):
        w = _parole(t)
        for n in range(minimo, min(len(w), 12) + 1):
            for j in range(len(w) - n + 1):
                viste.setdefault(" ".join(w[j:j + n]), set()).add(i)
    rip = {f: len(s) for f, s in viste.items() if len(s) >= 2}
    return {f: v for f, v in rip.items() if not any(f != g and f in g and rip[g] >= v for g in rip)}


def _togliibili(el, istruzioni):
    """Characters that can be removed from an element (never more than half)."""
    parte = el["parte"]
    testo = VAR_RE.sub(" ", el["testo"]) if parte == "testo" else el["testo"]  # it: key
    tipo = "criterio" if parte in ("se_vero", "se_falso") else parte
    tot = 0
    if tipo == "criterio":
        m = PREFISSI_VERITA.match(testo)
        tot += len(m.group(0)) if m and m.group(0).strip() else 0
        e = _eco(testo, istruzioni)
        if e >= 0.4 * len(testo) and e > 12:
            tot += round(QUOTA_ECO * e)
    if tipo == "descrizione":
        tot += _eco(testo, str(el.get("valore") or "").replace("_", " "))  # it: key
    basso = testo.lower()
    tot += sum(len(r) for r in RIEMPITIVI if r in basso)
    eccesso = len(testo) - SOGLIA[tipo]
    if eccesso > 0:
        tot += round(QUOTA_PROLISSO * eccesso)
    return min(tot, int(TETTO * len(testo)))


def token_di(caratteri, parte):
    return caratteri / CARATTERI_PER_TOKEN.get(parte, 3.8)


def stima_chiamata(template, stato=None):
    """Tokens of a call estimated without calls: the text (the given one, or only the fixed text) plus the questions."""
    testo = stato if isinstance(stato, str) or stato is None else json.dumps(stato, ensure_ascii=False)
    if testo is None:
        testo = sum(fisso(e["testo"]) for e in estrai(template) if e["parte"] == "testo")  # it: key
        caratteri_testo = testo
    else:
        caratteri_testo = len(testo)
    tot = caratteri_testo / CARATTERI_PER_TOKEN["testo"]  # it: key
    for q in template.get("questions") or []:
        tot += FISSO_DOMANDA + len(q.get("instructions") or "") / CARATTERI_PER_TOKEN["istruzioni"]
        for k in ("if_true", "if_false"):
            tot += len(q.get(k) or "") / CARATTERI_PER_TOKEN["se_vero"]
        for o in q.get("choices") or q.get("levels") or []:
            tot += FISSO_OPZIONE + len(o.get("description") or "") / CARATTERI_PER_TOKEN["descrizione"]
    return max(1, round(tot))


def potenziale(template, token_chiamata=None):
    """{"token", "percento", "per_parte"}: how many tokens per call could be removed (estimate, without calls)."""
    els = estrai(template)
    istruzioni = {q.get("name"): q.get("instructions") or "" for q in template.get("questions") or []}
    per_parte = {"testo": 0.0, "istruzioni": 0.0, "sì/no": 0.0, "descrizioni": 0.0}  # it: keys of the report
    nome = {"testo": "testo", "istruzioni": "istruzioni", "se_vero": "sì/no", "se_falso": "sì/no",  # it: keys of the report
            "descrizione": "descrizioni"}
    caratteri = 0
    for el in els:
        c = _togliibili(el, istruzioni.get(el.get("domanda"), ""))  # it: key
        caratteri += c
        per_parte[nome[el["parte"]]] += token_di(c, el["parte"])
    ripetute = _frasi_ripetute([el["testo"] for el in els])  # it: key
    extra = sum(round(0.5 * (v - 1) * len(f)) for f, v in sorted(ripetute.items(), key=lambda x: -(x[1] - 1) * len(x[0]))[:8]
                if not any(r in f for r in RIEMPITIVI))
    tetto = TETTO * sum(len(el["testo"]) for el in els)  # it: key
    totale_c = min(caratteri + extra, tetto)
    token = sum(per_parte.values()) * (totale_c / caratteri if caratteri else 0)
    if not caratteri and extra:
        token = min(extra, tetto) / CARATTERI_PER_TOKEN["istruzioni"]
    chiamata = token_chiamata or stima_chiamata(template)
    return {"token": round(token), "percento": round(100 * token / max(chiamata, 1), 1),
            "per_parte": {k: round(v) for k, v in per_parte.items()}, "chiamata": round(chiamata)}


def ripaga(pot):
    """The potential pays off the check: at least POTENZIALE_MIN tokens and percent."""
    return pot["token"] >= POTENZIALE_MIN["token"] and pot["percento"] >= POTENZIALE_MIN["percento"]


def _dichiarati(risposta):
    usage = (risposta or {}).get("usage") if isinstance(risposta, dict) else None
    if not isinstance(usage, dict):
        return None
    v = usage.get("input_tokens_dichiarati", usage.get("input_tokens"))
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def testo_lmstudio(chiama, model, stato, domanda):
    """Tokens of the text read by LM Studio: d(state, q1) − d("", q1) (one question: declared = real). None if one of
    the two calls fails."""
    valori = []
    for s in (stato, ""):
        status, r = chiama({"model": model, "state": s, "questions": {"q1": domanda}})
        valori.append(_dichiarati(r) if status < 400 else None)
    return None if None in valori else valori[0] - valori[1]


def veri_lmstudio(dichiarati, n, testo, prompt):
    """Tokens really read for a call with n questions, from the declared ones."""
    return dichiarati - (n - 1) * (testo + prompt)


def delta_lmstudio(d_prima, d_dopo, n, delta_testo):
    """Real saving per call (exact)."""
    return (d_prima - d_dopo) - (n - 1) * delta_testo


def media(valori):
    valori = [v for v in valori if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return sum(valori) / len(valori) if valori else None


def medi_cloud(usages):
    """Mean of usage.input_tokens (Inception already counts the real tokens)."""
    return media([(u or {}).get("input_tokens") for u in usages])


def ms(profilo, token, domande, gruppi=1):
    """ms expected from the profile of the calibration, None without a profile (and in the cloud)."""
    if not profilo or token is None:
        return None
    from ottimizza.taratura import prevedi_ms  # noqa: PLC0415 - only here the package of the speed is needed
    return round(prevedi_ms(profilo, token, domande, gruppi), 1)


def pareggio(token_spesi, risparmio):
    """Calls needed to get back the cost of the check, None if nothing is saved."""
    if not risparmio or risparmio <= 0:
        return None
    return math.ceil(token_spesi / risparmio)


def totali(prima, dopo, ms_prima, ms_dopo, righe_csv, prezzo, spesa):
    """The box with the totals of the report. spesa = {"chiamate", "token", "token_llm"}; prezzo $ per million input
    tokens (None on the PC)."""
    prima = round(prima) if prima is not None else None
    dopo = round(dopo) if dopo is not None else None
    risparmio = (prima - dopo) if prima is not None and dopo is not None else 0
    out = {"token_prima": prima, "token_dopo": dopo,  # it: key
           "percento": round(100 * risparmio / prima, 1) if prima else 0.0,
           "ms_prima": ms_prima, "ms_dopo": ms_dopo, "ogni_1000": risparmio * 1000,  # it: key
           "csv": {"righe": righe_csv, "token": risparmio * righe_csv} if righe_csv else None,  # it: key
           "costo": None, "verifica": {"chiamate": spesa.get("chiamate", 0), "token": spesa.get("token", 0),
                        "token_llm": spesa.get("token_llm", 0), "pareggio": pareggio(spesa.get("token", 0), risparmio)}}
    if prezzo:
        out["costo"] = {"prezzo_milione": prezzo, "dollari_1000": round(risparmio * 1000 * prezzo / 1e6, 6),
                        "dollari_verifica": round(spesa.get("token", 0) * prezzo / 1e6, 6)}
    return out
