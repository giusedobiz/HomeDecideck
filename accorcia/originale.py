"""The user's text kept in the module to go back, key "prompt_originale" of decision_templates.json:
    {"quando", "input", "questions", "struttura", "applicati": {path: fingerprint}, "utente": {path: text},
     "ultimo": {...}}
It is written at the FIRST application and not overwritten later: "Back to the original" always goes back to the user's
text. "ultimo" (the compact report of the last application) changes at every application.
applicati: for every shortened text (the path "dove" in JSON) the fingerprint of the text written by the program; if the
text of the module no longer has that fingerprint the user has edited it by hand and it stays theirs. utente: the user's
text where it differs from the one of the record (edited by hand between two applications). dell_utente(module) = the
user's text. struttura = fingerprint of format, variables and, for every question, name, type, values or labels: if the
user changes the structure by hand the original is no longer valid (it is removed when saving); if only the texts change it
stays. firma = fingerprint of format, input and questions (all the texts): it tells whether the module changed after a report.
"prompt_ripristinato" of the module = the signature of the module just put back as it was: the automatic mode does not
shorten it again until the text changes (also after the program is restarted)."""
import copy
import hashlib
import json

from lingua import t

from .elementi import applica, testo_in, variabili_di

__all__ = ["MAX_MODIFICHE", "MAX_TESTO", "MAX_APPLICATI", "struttura", "firma", "impronta", "chiave", "record",  # it: names
           "con_ultimo", "con_applicati", "compatto", "pulisci", "riduzioni", "dell_utente", "ritoccati",  # it: names
           "ripristina"]

MAX_MODIFICHE = 40
MAX_TESTO = 2000
MAX_APPLICATI = 1000
CAMPI_ULTIMO = ("quando", "modello", "modello_llm", "auto", "token_prima", "token_dopo", "esempi", "firma",  # it: stored value
                "rapporto", "modifiche")


def _hash(dati):
    return hashlib.sha1(json.dumps(dati, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def struttura(template):
    """16 hexadecimal characters: format, variables, and for every question name, type, values or labels."""
    domande = []
    for q in template.get("questions") or []:
        q = q if isinstance(q, dict) else {}
        if q.get("type") == "choice":
            valori = [o.get("value") for o in q.get("choices") or [] if isinstance(o, dict)]
        elif q.get("type") == "score":
            valori = [o.get("label") for o in q.get("levels") or [] if isinstance(o, dict)]
        else:
            valori = []
        domande.append([q.get("name"), q.get("type"), valori])
    return _hash([template.get("state_format") or "text",
                  variabili_di([template.get("input"), template.get("questions") or []]), domande])


def firma(template):
    """16 hexadecimal characters of format, input and questions with all the texts."""
    return _hash([template.get("state_format") or "text", template.get("input"), template.get("questions") or []])


def impronta(testo):
    """16 hexadecimal characters of a text (for applicati)."""
    return _hash(testo)


def chiave(dove):
    """The path of a text as a key of applicati and utente."""
    return json.dumps(list(dove), ensure_ascii=False)


def _dove(k):
    """The path of a key, or None if it is not a path."""
    try:
        dove = json.loads(k) if isinstance(k, str) else None
    except ValueError:
        return None
    if not isinstance(dove, list) or not dove or \
            not all(isinstance(d, (str, int)) and not isinstance(d, bool) for d in dove):
        return None
    return dove


def _testo(modulo, dove):
    try:
        return testo_in(modulo, dove)
    except ValueError:
        return None


def record(template_prima, quando):
    """The record of the original, from the module before the first application."""
    return {"quando": str(quando), "input": copy.deepcopy(template_prima.get("input")),  # it: key
            "questions": copy.deepcopy(template_prima.get("questions")), "struttura": struttura(template_prima)}


def _corto(testo):
    testo = str(testo or "")
    return testo if len(testo) <= MAX_TESTO else testo[:MAX_TESTO - 1] + "…"


def compatto(rapporto, scelte=None, auto=False, quando=None, firma_dopo=None, token_dopo=None):
    """The last application in short: who, when, tokens before and after, examples and the changes (at most
    MAX_MODIFICHE, texts of at most MAX_TESTO characters). scelte: the applied proposals (by default the accepted ones)."""
    rapporto = rapporto or {}
    tot = rapporto.get("totali") or {}
    if scelte is None:
        scelte = [m for m in rapporto.get("modifiche") or [] if m.get("esito") == "accettata"]
    modifiche = []
    for m in scelte:
        for p in m.get("parti") or []:
            if len(modifiche) >= MAX_MODIFICHE:
                break
            modifiche.append({"dove": list(p.get("dove") or []), "prima": _corto(p.get("prima")),
                              "dopo": _corto(p.get("dopo")),  # it: key
                              "token": m.get("token_tolti", m.get("token_stimati"))})
    return {"quando": str(quando or rapporto.get("quando") or ""), "modello": rapporto.get("modello"),  # it: key
            "modello_llm": rapporto.get("modello_llm"), "auto": bool(auto),  # it: key
            "token_prima": tot.get("token_prima"),
            "token_dopo": tot.get("token_dopo") if token_dopo is None else token_dopo,  # it: key
            "esempi": (rapporto.get("esempi") or {}).get("finale"), "firma": firma_dopo, "rapporto": rapporto.get("id"),
            "modifiche": modifiche}


def con_ultimo(rec, ultimo):
    """The record with the last application (compatto) in place of the previous one."""
    return {**{k: v for k, v in rec.items() if k != "ultimo"}, "ultimo": ultimo}


def con_applicati(rec, prima, cambi):
    """The record after an application of the changes {tuple(path): new text} to the module prima: the fingerprint of
    every new text in applicati and, where the previous text was the user's (not written by the program) but different from
    the one of the record (edited by hand after an application), the user's text in utente."""
    app, ut = dict(rec.get("applicati") or {}), dict(rec.get("utente") or {})
    base = {"input": rec.get("input"), "questions": rec.get("questions") or []}
    for dove, dopo in cambi.items():
        k = chiave(dove)
        testo = _testo(prima, list(dove))
        if testo is not None and app.get(k) != impronta(testo):  # the current text is the user's
            if _testo(base, list(dove)) == testo:
                ut.pop(k, None)
            else:
                ut[k] = testo
        app[k] = impronta(dopo)
    return {**rec, "applicati": app, "utente": ut}


def _numero(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _ultimo(u):
    if not isinstance(u, dict):
        return None
    out = {}
    for k in ("quando", "modello", "modello_llm", "firma", "rapporto"):  # it: stored value
        if isinstance(u.get(k), str):
            out[k] = u[k][:200]
    out["auto"] = u.get("auto") is True
    for k in ("token_prima", "token_dopo", "esempi"):  # it: stored value
        if _numero(u.get(k)) is not None:
            out[k] = u[k]
    mods = []
    for m in u.get("modifiche") or [] if isinstance(u.get("modifiche"), list) else []:
        if isinstance(m, dict) and isinstance(m.get("dove"), list) and len(mods) < MAX_MODIFICHE:
            mods.append({"dove": [d for d in m["dove"] if isinstance(d, (str, int)) and not isinstance(d, bool)],
                         "prima": _corto(m.get("prima")), "dopo": _corto(m.get("dopo")),  # it: key
                         "token": _numero(m.get("token"))})
    if "modifiche" in u:
        out["modifiche"] = mods
    return out


def _input_del_formato(valore, formato):
    if formato == "text":
        return isinstance(valore, str)
    if formato == "json":
        return isinstance(valore, (dict, list))
    return isinstance(valore, list) and all(isinstance(m, dict) for m in valore)


def pulisci(rec, template, normalizza=None):
    """The record with only the known fields, if it is valid for this module (same structure), otherwise None.
    normalizza(question) -> normalized question (normalize_question of the program), ValueError if not valid."""
    if not isinstance(rec, dict) or not isinstance(rec.get("struttura"), str):
        return None
    if rec["struttura"] != struttura(template):
        return None
    formato = template.get("state_format") or "text"
    domande, valore = rec.get("questions"), rec.get("input")
    if not isinstance(domande, list) or not domande or not _input_del_formato(valore, formato):
        return None
    if normalizza:
        try:
            domande = [normalizza(q) for q in domande]
        except (ValueError, TypeError, KeyError, AttributeError):
            return None
    if struttura({"state_format": formato, "input": valore, "questions": domande}) != rec["struttura"]:
        return None
    out = {"quando": str(rec.get("quando") or "")[:40], "input": copy.deepcopy(valore), "questions": domande,  # it: key
           "struttura": rec["struttura"]}
    if isinstance(rec.get("applicati"), dict):
        out["applicati"] = {k: v for k, v in list(rec["applicati"].items())[:MAX_APPLICATI]
                            if _dove(k) and isinstance(v, str) and len(v) == 16}
        ut = rec.get("utente") if isinstance(rec.get("utente"), dict) else {}
        out["utente"] = {k: v for k, v in list(ut.items())[:MAX_APPLICATI] if k in out["applicati"] and isinstance(v, str)}
    ultimo = _ultimo(rec.get("ultimo"))
    if ultimo is not None:
        out["ultimo"] = ultimo
    return out


def riduzioni(rec):
    """The whole record, then without the changes of the last application, then without the last application: the
    first one that fits in the size limit of the module is kept."""
    out = [rec]
    ultimo = rec.get("ultimo")
    if isinstance(ultimo, dict) and ultimo.get("modifiche"):
        out.append({**rec, "ultimo": {k: v for k, v in ultimo.items() if k != "modifiche"}})
    if "ultimo" in rec:
        out.append({k: v for k, v in rec.items() if k != "ultimo"})
    return out


def dell_utente(template):
    """The module with the user's text, without prompt_originale: where the text is still the one written by the program
    (fingerprint in applicati) the user's one comes back (utente, otherwise the original of the record); the texts changed by
    hand later stay. Without a record: the module as it is. Record older than applicati: input and questions of the original."""
    rec = template.get("prompt_originale")
    nuovo = {k: copy.deepcopy(v) for k, v in template.items() if k != "prompt_originale"}
    if not isinstance(rec, dict):
        return nuovo
    if not isinstance(rec.get("applicati"), dict):
        nuovo["input"], nuovo["questions"] = copy.deepcopy(rec.get("input")), copy.deepcopy(rec.get("questions"))
        return nuovo
    base = {"input": rec.get("input"), "questions": rec.get("questions") or []}
    ut = rec.get("utente") if isinstance(rec.get("utente"), dict) else {}
    cambi = {}
    for k, h in rec["applicati"].items():
        dove = _dove(k)
        ora = _testo(nuovo, dove) if dove else None
        if ora is None or impronta(ora) != h:
            continue  # edited by hand after the shortening (or gone): it stays as it is
        testo = ut.get(k) if isinstance(ut.get(k), str) else _testo(base, dove)
        if testo is not None:
            cambi[tuple(dove)] = testo
    return applica(nuovo, cambi) if cambi else nuovo


def ritoccati(template):
    """The paths of the texts shortened by the program and then changed by hand: "Back to the original" leaves them as the
    user wrote them."""
    rec = template.get("prompt_originale")
    app = rec.get("applicati") if isinstance(rec, dict) and isinstance(rec.get("applicati"), dict) else {}
    out = []
    for k, h in app.items():
        dove = _dove(k)
        ora = _testo(template, dove) if dove else None
        if ora is not None and impronta(ora) != h:
            out.append(dove)
    return out


def ripristina(template):
    """The module with the user's text (dell_utente), without prompt_originale, with prompt_ripristinato = its
    signature: the automatic mode does not shorten it again until the text changes. The rest (like prompt_auto) stays."""
    if not isinstance(template.get("prompt_originale"), dict):
        raise ValueError(t("the module has no saved original: it was never shortened"))
    nuovo = dell_utente(template)
    nuovo["prompt_ripristinato"] = firma(nuovo)
    return nuovo
