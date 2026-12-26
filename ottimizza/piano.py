"""The speed plan saved in the module, optional key "ottimizzazione":
    {"auto": true, "piani": {model: plan}}
One plan per model (at most MAX_MODELLI, the oldest goes away): outcome "diviso" with the groups, or "una"
(this one is saved too, so a module for which splitting does not pay is not measured again at every call).
The plan is valid as long as the questions (signature), the model, the parallel requests, the context, the pieces and
the number of images do not change, and as long as the text stays in its range (from half to double the measured tokens)."""
import hashlib
import json
import math
import time

from lingua import t

from .divisioni import PER_TOKEN, caratteri, fmt_int

__all__ = ["VERSIONE", "FASCIA", "MAX_MODELLI", "MAX_PROVE", "firma", "limiti_da_elenco", "condizioni",  # it: names
           "valido", "piano_da", "pulisci", "con_piano", "senza_piani", "con_auto", "senza_prove", "riassunto"]  # it: names

VERSIONE = 1
FASCIA = 2.0       # the plan is valid for texts from token/FASCIA to token*FASCIA
MAX_MODELLI = 4
MAX_PROVE = 40
ESITI = ("diviso", "una")  # it: stored value


def firma(domande_interne):
    """16 hexadecimal characters of the questions of the saved module (with the {{variables}}): name, type, instructions,
    options or levels or yes/no texts. A question changes -> the plan is no longer valid."""
    righe = []
    for q in domande_interne or []:
        q = q if isinstance(q, dict) else {}
        extra = q.get("choices") or q.get("levels") or [q.get("if_true"), q.get("if_false")]
        righe.append([q.get("name"), q.get("type"), q.get("instructions"), extra])
    testo = json.dumps(righe, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(testo.encode("utf-8")).hexdigest()[:16]


def _intero(x):
    try:
        return int(x) if x not in (None, "") and not isinstance(x, bool) else None
    except (TypeError, ValueError):
        return None


def limiti_da_elenco(elenco, model):
    """{"parallel", "context", "tipo"} of the loaded decision model, from GET /api/v1/models of LM Studio; None if the
    model is not loaded."""
    for m in (elenco or {}).get("models") or [] if isinstance(elenco, dict) else []:
        if not isinstance(m, dict) or m.get("type") != "decision":
            continue
        for inst in m.get("loaded_instances") or []:
            if isinstance(inst, dict) and (inst.get("id") == model or m.get("key") == model):
                cfg = inst.get("config") if isinstance(inst.get("config"), dict) else {}
                return {"parallel": _intero(cfg.get("parallel")), "context": _intero(cfg.get("context_length")),
                        "tipo": m.get("decision_type")}
    return None


def condizioni(req, limiti, firma_, pezzi):
    """What must stay the same for the plan to be valid, for this request."""
    limiti = limiti or {}
    return {"modello": req.get("model"), "firma": firma_, "parallel": limiti.get("parallel"),  # it: key
            "context": limiti.get("context"), "tipo": limiti.get("tipo"), "caratteri": caratteri(req),
            "pezzi": bool(pezzi), "immagini": len(req.get("images") or []),  # it: key
            "nomi": list(req.get("questions") or {})}  # it: key


def valido(piano, cond):
    """(is it valid, why it is not)."""
    if not isinstance(piano, dict):
        return False, t("not measured yet")
    if piano.get("v") != VERSIONE:
        return False, t("old format")
    if piano.get("firma") != cond.get("firma"):
        return False, t("questions of the module changed")
    if piano.get("modello") not in (None, cond.get("modello")):  # it: key
        return False, t("another model")
    if piano.get("parallel") != cond.get("parallel"):
        return False, t("model loaded again with {n} parallel requests instead of {old}", n=cond.get("parallel") or "?",
                        old=piano.get("parallel") or "?")
    if piano.get("context") != cond.get("context"):
        return False, t("context {n} instead of {old}", n=fmt_int(cond.get("context") or 0),
                        old=fmt_int(piano.get("context") or 0))
    stimati = cond["caratteri"] / (piano.get("per_token") or PER_TOKEN)
    token = piano.get("token") or 0
    if stimati > token * FASCIA:
        return False, t("text much longer than the measured one")
    if stimati < token / FASCIA:
        return False, t("text much shorter than the measured one")
    # in pieces: pezzi.known_too_long tells it, or (program just opened again) the estimate beyond the context
    pezzi_ora = cond.get("pezzi") or bool(cond.get("context") and stimati > cond["context"])
    if bool(piano.get("pezzi")) != pezzi_ora:
        return False, (t("now the text must be split into pieces") if pezzi_ora
                       else t("now the text is no longer split into pieces"))
    if (piano.get("immagini") or 0) != cond.get("immagini"):  # it: key
        return False, t("different number of images")
    if piano.get("esito") == "diviso":
        nomi = [n for g in piano.get("gruppi") or [] for n in g]
        if sorted(nomi) != sorted(cond.get("nomi") or []):  # it: key
            return False, t("different questions")
    return True, None


def _num(x, decimali=3):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        return None
    return round(float(x), decimali)


def _prova(raw):
    """A row of the table of the tests, cleaned (or None)."""
    if not isinstance(raw, dict):
        return None
    gruppi = _gruppi(raw.get("gruppi"), minimo=1)
    if gruppi is None or _intero(raw.get("id")) is None:
        return None
    campioni = [_num(x, 1) for x in raw.get("campioni") or [] if _num(x, 1) is not None][:10]
    return {"id": _intero(raw["id"]), "nome": str(raw.get("nome") or "")[:80], "tipo": str(raw.get("tipo") or "")[:20],
            "chiamate": len(gruppi), "gruppi": gruppi, "ms": _num(raw.get("ms"), 1), "campioni": campioni,
            "diff": _num(raw.get("diff"), 4), "valida": raw.get("valida") if isinstance(raw.get("valida"), bool) else None,
            "scelta": raw.get("scelta") is True, "fuori": raw.get("fuori") is True,  # it: key
            "motivo": str(raw["motivo"])[:300] if isinstance(raw.get("motivo"), str) else None}


def _gruppi(raw, minimo=2):
    """Valid groups: lists of names (texts), every name only once; None if not."""
    if not isinstance(raw, list) or len(raw) < minimo or len(raw) > 255:
        return None
    gruppi, visti = [], set()
    for g in raw:
        if not isinstance(g, list) or not g or not all(isinstance(n, str) and n for n in g):
            return None
        if visti & set(g) or len(set(g)) != len(g):
            return None
        visti |= set(g)
        gruppi.append(list(g))  # never cut: a shortened name is no longer the one of the question (the plan would
    return gruppi               # never be valid and would be measured again every 10 minutes); MAX_BYTES limits the size


def _piano(raw):
    """A cleaned plan (only the known fields, right types, finite numbers) or None if it is malformed."""
    if not isinstance(raw, dict) or raw.get("v") != VERSIONE or raw.get("esito") not in ESITI:
        return None
    f = raw.get("firma")
    if not isinstance(f, str) or len(f) != 16 or any(ch not in "0123456789abcdef" for ch in f):
        return None
    token, per_token = _num(raw.get("token"), 1), _num(raw.get("per_token"), 3)
    if not token or token <= 0 or not per_token or per_token <= 0 or not isinstance(raw.get("quando"), str):  # it: key
        return None
    piano = {"v": VERSIONE, "esito": raw["esito"], "firma": f}
    if raw["esito"] == "diviso":
        gruppi = _gruppi(raw.get("gruppi"))
        if gruppi is None:
            return None
        piano["gruppi"] = gruppi
    piano.update({"parallel": _intero(raw.get("parallel")), "context": _intero(raw.get("context")),
                  "tipo": str(raw["tipo"])[:40] if isinstance(raw.get("tipo"), str) else None,
                  "token": token, "per_token": per_token, "pezzi": raw.get("pezzi") is True,
                  "immagini": max(0, _intero(raw.get("immagini")) or 0),  # it: key
                  "una_ms": _num(raw.get("una_ms"), 1), "piano_ms": _num(raw.get("piano_ms"), 1),  # it: key
                  "guadagno": _num(raw.get("guadagno"), 3), "diff": _num(raw.get("diff"), 4),
                  "tolleranza": _num(raw.get("tolleranza"), 4), "max_gruppi": _intero(raw.get("max_gruppi")),
                  "perche": str(raw.get("perche") or "")[:400], "modo": str(raw.get("modo") or "")[:20],
                  "quando": raw["quando"][:19], "motivo": str(raw.get("motivo") or "")[:400]})  # it: key
    prove = [p for p in (_prova(x) for x in (raw.get("prove") or [])[:MAX_PROVE] if isinstance(raw.get("prove"), list)) if p]
    if prove:
        piano["prove"] = prove
    return piano


def pulisci(raw, firma=None):
    """The "ottimizzazione" field cleaned: only known fields, malformed plans dropped (and those with another signature,
    if given), at most MAX_MODELLI plans (the most recent). None if there is nothing left to keep (auto on and no plan)."""
    if not isinstance(raw, dict):
        return None
    auto = raw.get("auto") is not False
    piani = {}
    for modello, p in (raw.get("piani") or {}).items() if isinstance(raw.get("piani"), dict) else ():
        if not isinstance(modello, str) or not modello or len(modello) > 200:
            continue
        p = _piano(p)
        if p and (firma is None or p["firma"] == firma):
            piani[modello] = p
    if len(piani) > MAX_MODELLI:
        tenuti = sorted(piani, key=lambda m: piani[m]["quando"], reverse=True)[:MAX_MODELLI]  # it: key
        piani = {m: p for m, p in piani.items() if m in tenuti}
    if auto and not piani:
        return None
    return {"auto": auto, "piani": piani}


def con_piano(record, model, piano):
    record = record if isinstance(record, dict) else {}
    piani = dict(record.get("piani") or {}) if isinstance(record.get("piani"), dict) else {}
    piani[model] = piano
    return {"auto": record.get("auto") is not False, "piani": piani}


def senza_piani(record, model=None):
    record = record if isinstance(record, dict) else {}
    piani = dict(record.get("piani") or {}) if isinstance(record.get("piani"), dict) else {}
    if model is None:
        piani = {}
    else:
        piani.pop(model, None)
    return {"auto": record.get("auto") is not False, "piani": piani}


def con_auto(record, auto):
    record = record if isinstance(record, dict) else {}
    if auto is None:
        return record
    return {**record, "auto": bool(auto), "piani": record.get("piani") or {}}


def senza_prove(record):
    """The same record without the tables of the tests (if the module would become too large)."""
    if not isinstance(record, dict):
        return record
    return {**record, "piani": {m: {k: v for k, v in p.items() if k != "prove"}
                                for m, p in (record.get("piani") or {}).items()}}


def piano_da(rapporto, cond, req, risultato_rif=None):
    """The plan to save from the report of the measurement (§3 of the technical guide)."""
    piano = {"v": VERSIONE, "esito": rapporto["esito"], "firma": cond["firma"]}
    if rapporto["esito"] == "diviso":
        piano["gruppi"] = [list(g) for g in rapporto["gruppi"]]
    piano.update({"parallel": cond.get("parallel"), "context": cond.get("context"), "tipo": cond.get("tipo"),
                  "token": rapporto.get("token"), "per_token": rapporto.get("per_token"),
                  "pezzi": bool(rapporto.get("pezzi") or cond.get("pezzi")),
                  "immagini": cond.get("immagini") or 0,  # it: key
                  "una_ms": rapporto.get("una_ms"), "piano_ms": rapporto.get("piano_ms"),  # it: key
                  "guadagno": rapporto.get("guadagno"), "diff": rapporto.get("diff"),
                  "tolleranza": rapporto.get("tolleranza"), "max_gruppi": rapporto.get("max_gruppi"),
                  "perche": rapporto.get("perche") or "", "modo": rapporto.get("modo") or "",
                  "quando": time.strftime("%Y-%m-%d %H:%M:%S"), "motivo": rapporto.get("motivo") or "",  # it: key
                  "prove": (rapporto.get("prove") or [])[:MAX_PROVE]})
    return _piano(piano) or piano


def riassunto(piano):
    """{"esito", "chiamate", "guadagno", "una_ms", "piano_ms", "motivo"}: it goes in the answers and in the logs."""
    if not isinstance(piano, dict):
        return None
    return {"esito": piano.get("esito"),
            "chiamate": len(piano.get("gruppi") or []) if piano.get("esito") == "diviso" else 1,
            "guadagno": piano.get("guadagno"), "una_ms": piano.get("una_ms"), "piano_ms": piano.get("piano_ms"),  # it: key
            "motivo": piano.get("motivo")}
