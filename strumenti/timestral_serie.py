"""The series of the Forecast block (Timestral): reading the numbers from what arrives on a wire and summing up the forecast
in the outputs. It is not a block (it serves timestral.py) and does not use the model: pure functions, tested without a GPU.

What can be read (leggi):
    text on one line      1, 2, 3   or   1 2 3   or   1;2;3   (with a decimal comma: 1,5 2,5 3,5)
    text on more lines    one number per line, or rows of a CSV (separator ; or tab: decimal comma; separator ,:
                          decimal point): the values are the last column that contains numbers, the same for all the rows;
                          rows without numbers (headers) are skipped
    JSON                  [1, 2, 3]; [[t, v], ...] (the last column with numbers, or the column campo: 4 = the fifth);
                          [{...}, ...] (the chosen field, otherwise the last one that contains numbers);
                          {"serie"|"valori"|"values"|"data": [...]} or the only list of an object ({"prices": [[t, v], ...]})
    empty                 "", nan, null, na, -, or a text in the column of the values: missing values (the model handles
                          them), they count as gaps and never become the number of the column before
Summary (riassunto): last observed value, next and final of the median, change % (if the last one is 0, relative to the mean
of the series without sign), trend (sale, scende, stabile with the threshold), probability of being above the last observed
value at the end of the horizon (from the quantiles), uncertainty %."""
import json
import math
import re
from collections import Counter

from lingua import t

__all__ = ["MIN_PUNTI", "TENDENZE", "leggi", "allinea", "riassunto", "arrotonda", "elenco"]

MIN_PUNTI = 8                     # observed values needed for a forecast
TENDENZE = ("sale", "scende", "stabile")  # it: stored values
_VUOTI = {"", "nan", "null", "none", "na", "n/a", "-"}
_NUM = re.compile(r"[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?\Z")
_CHIAVI = ("serie", "valori", "values", "data", "dati")  # it: words accepted


def _numero(t, virgola=True):
    """The number of a piece of text (decimal comma if virgola), nan if it is empty, None if it is not a number."""
    if isinstance(t, bool):
        return None
    if isinstance(t, (int, float)):
        return float(t) if math.isfinite(t) else math.nan
    t = str(t if t is not None else "").strip().strip("\"'")
    if t.lower() in _VUOTI:
        return math.nan
    t = t.replace("−", "-").replace("_", "")
    if "," in t and "." in t:  # thousands: 1.234,5 (decimals with the comma) or 1,234.5 (with the point)
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif virgola and t.count(",") == 1:
        t = t.replace(",", ".")
    if not _NUM.match(t) or "," in t:
        return None
    try:
        v = float(t)
    except ValueError:
        return None
    return v if math.isfinite(v) else math.nan


def _colonna(righe):
    """The column of the values of a table, one for all the rows ([{column: number | nan | None (text)}]): the last one that
    contains numbers. Columns missing from more than half of the rows do not count, nor do those with more texts than numbers
    and those with a number only now and then (fewer than one every five rows: a note). None if none is good."""
    numeri, testi, presenti = Counter(), Counter(), {}
    for r in righe:
        for c, n in r.items():
            presenti[c] = presenti.get(c, 0) + 1
            if n is None:
                testi[c] += 1
            elif not math.isnan(n):
                numeri[c] += 1
    scelte = [c for c in presenti if numeri[c] and numeri[c] >= testi[c] and numeri[c] * 5 >= len(righe)
              and presenti[c] * 2 > len(righe)]
    return scelte[-1] if scelte else None


def _campi(riga):
    """(fields, decimal comma, separated) of a row; separated: with ; tab or comma, not with spaces."""
    if ";" in riga or "\t" in riga:
        return re.split(r"[;\t]", riga), True, True
    if "," in riga:
        return riga.split(","), False, True
    return riga.split(), True, False


def _da_riga(campi, virgola):
    """The last number of a row that is not part of a table (None if there is none: a header)."""
    for c in reversed(campi):
        v = _numero(c, virgola)
        if v is not None and not (math.isnan(v) and not c.strip()):
            return v
    return None


def _da_righe(righe):
    """One value per row. A table (almost all the rows with the same number of separated fields) has a single column of
    values: where it is empty there is a gap."""
    lette = [_campi(r) for r in righe]
    larga = Counter(len(c) if separati else 1 for c, _, separati in lette).most_common(1)[0][0]
    colonna = _colonna([{i: _numero(c, virgola) for i, c in enumerate(campi)} for campi, virgola, separati in lette
                        if separati and len(campi) == larga]) if larga > 1 else None
    if colonna is None:
        return [v for v in (_da_riga(c, virgola) for c, virgola, _ in lette) if v is not None]
    out = []
    for campi, virgola, separati in lette:
        celle = [_numero(c, virgola) for c in campi]
        if not any(n is not None and c.strip() for n, c in zip(celle, campi)):  # without numbers: header or empty row
            continue
        if separati and any(c.strip() for c in campi[larga:]):  # wider than the others: the column could be anywhere
            v = _da_riga(campi, virgola)
        else:
            v = celle[colonna] if separati and colonna < len(celle) else None
        if v is None and not out and len(campi) > 1:  # before the values: a title or a header with a number in it
            continue
        out.append(math.nan if v is None else v)
    return out


def _da_testo(testo):
    righe = [r for r in testo.splitlines() if r.strip()]
    if len(righe) >= 2:
        return _da_righe(righe)
    riga = righe[0].strip() if righe else ""
    pezzi = [p for p in re.split(r"[\s;]+", riga) if p]
    if len(pezzi) == 1:
        pezzi = pezzi[0].split(",")
        virgola = False
    else:
        pezzi, virgola = [p.strip(",") for p in pezzi], True
    out = []
    for p in pezzi:
        v = _numero(p, virgola)
        if v is None:
            raise ValueError(t('"{text}" is not a number (the series is a list of numbers: 1, 2, 3 or one per line)',
                               text=p[:30]))
        out.append(v)
    return out


def _colonne_json(lista):
    """(column of the rows [t, v], field of the objects {..}) of the values in a JSON list; None if it cannot be told."""
    return (_colonna([dict(enumerate(map(_numero, x))) for x in lista if isinstance(x, (list, tuple))]),
            _colonna([{k: _numero(v) for k, v in x.items()} for x in lista if isinstance(x, dict)]))


def _valore(x, campo, colonna=None, chiave=None):
    """The number of an item of a JSON list: a number, [t, v] (the column campo or the one of the values), {..} (the field or
    the key of the values); without a column shared by the whole list, the last number of the item."""
    if isinstance(x, (list, tuple)):
        i = int(campo) if campo.isdigit() else colonna
        n = next((n for n in map(_numero, reversed(x)) if n is not None), None) if i is None \
            else _numero(x[i]) if i < len(x) else None
    elif isinstance(x, dict):
        k = campo or chiave
        n = _numero(x.get(k)) if k is not None else next(
            (n for n in map(_numero, reversed(list(x.values()))) if n is not None and not math.isnan(n)), None)
    else:
        n = _numero(x)
    return math.nan if n is None else n


def _lista(dati, campo):
    """(list, field for the items) from a JSON: the list itself, or the one under campo or under a known key."""
    if isinstance(dati, list):
        return dati, campo
    if isinstance(dati, dict):
        if isinstance(dati.get(campo), list):
            return dati[campo], ""
        chiave = next((k for k in _CHIAVI if isinstance(dati.get(k), list)), None)
        liste = [k for k, v in dati.items() if isinstance(v, list)]
        if chiave or len(liste) == 1:  # a known key, or the only list of the object ({"prices": [...]})
            return dati[chiave or liste[0]], campo
    raise ValueError(t('JSON without a list of values ([1, 2, 3] or {"values": [...]} is needed)'))


def leggi(valore, campo="", minimo=MIN_PUNTI):
    """The series (list of floats, nan for the gaps) from what arrives on a wire; a clear ValueError if it is not a series or
    if it has fewer than minimo observed values."""
    campo = str(campo or "").strip()
    if isinstance(valore, (list, tuple)):
        colonne = _colonne_json(valore)
        serie = [_valore(x, campo, *colonne) for x in valore]
    else:
        testo = str(valore if valore is not None else "").strip()
        if not testo:
            raise ValueError(t("the series is empty"))
        dati = None
        if testo[:1] in "[{":
            try:
                dati = json.loads(testo)
            except ValueError:
                dati = None
        if dati is None:
            serie = _da_testo(testo)
        else:
            lista, campo_el = _lista(dati, campo)
            colonne = _colonne_json(lista)
            serie = [_valore(x, campo_el, *colonne) for x in lista]
    osservati = sum(1 for v in serie if not math.isnan(v))
    if osservati < minimo:
        raise ValueError(t("the series has {n} values: at least {min} are needed", n=osservati, min=minimo))
    return serie


def allinea(serie, lunghezza):
    """A covariate as long as the history: the last values, gaps (nan) in front if it is shorter."""
    serie = list(serie)[-lunghezza:]
    return [math.nan] * (lunghezza - len(serie)) + serie


def arrotonda(x, cifre=6):
    """A number with at most cifre significant digits (no 0.30000000000000004 in the outputs)."""
    if x is None or not math.isfinite(x):
        return None
    if x == 0:
        return 0
    v = round(x, cifre - 1 - int(math.floor(math.log10(abs(x)))))
    return int(v) if float(v).is_integer() and abs(v) < 1e15 else v


def elenco(valori):
    """A list of numbers as JSON text (for the wires: it is read by Read the response, an LLM or another Forecast)."""
    return json.dumps([arrotonda(float(v)) for v in valori])


def _prob_sopra(soglia, valori_q, livelli):
    """P(final value > threshold) from the quantiles of the final step (linear interpolation of the distribution)."""
    punti = sorted(zip(valori_q, livelli))
    if soglia <= punti[0][0]:
        return 1 - punti[0][1]
    if soglia >= punti[-1][0]:
        return 1 - punti[-1][1]
    for (v0, q0), (v1, q1) in zip(punti, punti[1:]):
        if v0 <= soglia <= v1:
            f = q0 if v1 == v0 else q0 + (q1 - q0) * (soglia - v0) / (v1 - v0)
            return 1 - f
    return 0.5


def riassunto(storia, mediana, basso, alto, quantili_finali, livelli, soglia_pct):
    """The numeric outputs and the trend (see the comment of the module)."""
    ultimo = next((v for v in reversed(storia) if not math.isnan(v)), math.nan)
    finale, prossimo = float(mediana[-1]), float(mediana[0])
    if ultimo:
        variazione = (finale - ultimo) / abs(ultimo) * 100
    else:  # from zero there is no percentage: the mean of the series is used (all zeros: 100% up or down)
        osservati = [abs(v) for v in storia if not math.isnan(v)]
        media = sum(osservati) / len(osservati) or abs(finale) or 1.0
        variazione = finale / media * 100
    tendenza = "sale" if variazione >= soglia_pct else "scende" if variazione <= -soglia_pct else "stabile"  # it: stored
    larghezza = float(alto[-1]) - float(basso[-1])
    return {"prossimo": arrotonda(prossimo), "finale": arrotonda(finale), "ultimo": arrotonda(ultimo),
            "variazione": arrotonda(variazione, 4), "tendenza": tendenza,
            "prob_sale": arrotonda(_prob_sopra(ultimo, [float(v) for v in quantili_finali], livelli), 3),
            "incertezza": arrotonda(larghezza / abs(finale) * 100, 4) if finale else None}
