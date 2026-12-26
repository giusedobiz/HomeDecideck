"""Running in groups: one /v1/systemone request per group of questions, all together, and the answers put back together
IN THE ORIGINAL ORDER and in the same format as the single call (whoever reads the answer does not notice).
The extra fields are only additions: "groups": {"count", "sizes", "fallback"?}."""
import copy
import itertools
import json
from concurrent.futures import ThreadPoolExecutor

from lingua import carry, t

__all__ = ["richieste", "riunisci", "esegui", "sala", "testo_errore"]  # it: names


def richieste(req, gruppi):
    """One request per group: same model, state and images, only the questions of the group."""
    domande = req.get("questions") or {}
    return [{**req, "questions": {nome: domande[nome] for nome in gruppo}} for gruppo in gruppi]


def testo_errore(risultato):
    """The error message of an answer (also {"error": {"message": ...}})."""
    errore = risultato.get("error", risultato) if isinstance(risultato, dict) else risultato
    errore = errore.get("message", errore) if isinstance(errore, dict) else errore
    return str(errore if errore not in (None, "") else t("invalid answer"))


def riunisci(req, risultati, gruppi):
    """One System One answer from the answers of the groups: answers in the order of the questions of the request, usage
    summed, the other fields from the first group, the pieces merged, plus "groups"."""
    domande = req.get("questions") or {}
    trovate, altre = {}, {}
    for r, gruppo in itertools.zip_longest(risultati, gruppi):
        risposte = (r or {}).get("answers") or {}
        for nome in gruppo or ():  # of every question the answer of ITS group: never another one's with the same name
            if nome in risposte:
                trovate[nome] = risposte[nome]
        for nome, risposta in risposte.items():
            if nome not in domande:
                altre.setdefault(nome, risposta)
    answers = {nome: trovate[nome] for nome in domande if nome in trovate}
    answers.update(altre)
    usage = {}
    for r in risultati:
        for k, v in ((r or {}).get("usage") or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                usage[k] = usage.get(k, 0) + v
    primo = risultati[0] if risultati else {}
    out = {**{k: v for k, v in primo.items() if k not in ("answers", "usage", "pieces", "groups")},
           "answers": answers, "usage": usage}
    a_pezzi = [r["pieces"] for r in risultati if isinstance((r or {}).get("pieces"), dict)]
    if a_pezzi:
        per_domanda = {}
        for p in a_pezzi:
            per_domanda.update(p.get("by_question") or {})
        out["pieces"] = {"count": max(int(p.get("count") or 1) for p in a_pezzi),
                         "labels": list(a_pezzi[0].get("labels") or []), "by_question": per_domanda}
    out["groups"] = {"count": len(gruppi), "sizes": [len(g) for g in gruppi]}
    return out


def _uno(chiama, sotto, quota):
    try:
        return chiama(sotto, quota)
    except Exception as exc:  # noqa: BLE001 - the error of one group must not lose the others
        return 502, {"error": str(exc)}


def _fallito(status, risultato, nomi=()):
    """Why a group is not good (error, invalid answer, or one of its questions without an answer: it would be lost
    when the groups are put back together), or None if it is fine."""
    if status >= 400 or not isinstance(risultato, dict):
        return testo_errore(risultato)
    if not isinstance(risultato.get("answers"), dict):
        return t("invalid answer")
    mancanti = [nome for nome in nomi if nome not in risultato["answers"]]
    return t("answer without the questions {names}", names=", ".join(mancanti))[:200] if mancanti else None


def esegui(req, gruppi, chiama, ripiego=True):
    """The questions in groups, in parallel: chiama(sub_request, quota) -> (status, JSON), with quota = number of
    groups together (the pieces of a long text share the context). Only one group: chiama(req, 1).
    If a group fails and ripiego is true the usual single call is made again (errors included) and the answer carries
    groups.fallback; with ripiego false the first error comes back (a group that answers 200 without one of its questions
    is a 502 error: the measurement must neither time nor compare half an answer)."""
    gruppi = [g for g in gruppi if g]
    if len(gruppi) <= 1:
        return chiama(req, 1)
    sotto = richieste(req, gruppi)
    with ThreadPoolExecutor(max_workers=len(gruppi)) as pool:
        risultati = list(pool.map(carry(lambda r: _uno(chiama, r, len(gruppi))), sotto))
    errore = next(((s, r, m) for (s, r), g in zip(risultati, gruppi) if (m := _fallito(s, r, g)) is not None), None)
    if errore is None:
        return 200, riunisci(req, [r for _, r in risultati], gruppi)
    if not ripiego:
        status, risultato, motivo = errore
        return (status, risultato) if status >= 400 else (502, {"error": motivo})
    status, risultato = chiama(req, 1)  # outside the try: today's errors stay today's errors
    if status < 400 and isinstance(risultato, dict):
        risultato = {**risultato, "groups": {"count": 1, "fallback": errore[2][:200]}}
    return status, risultato


def sala(req, n):
    """Copy of the request with a small prefix that differs for every timed test: LM Studio cannot reuse the
    prompt it has already seen (prefix cache, measured on span-02: 0.33 s -> 0.04 s), so the test is cold like
    a new row of a CSV. The original request does not change."""
    sale = f"[{n}]"
    stato = req.get("state")
    if isinstance(stato, str) and stato:
        nuovo = f"{sale}\n{stato}"
    elif isinstance(stato, dict):
        nuovo = {"_prova": n, **copy.deepcopy(stato)}
    elif isinstance(stato, list) and stato and all(isinstance(m, dict) and "role" in m for m in stato):
        nuovo = copy.deepcopy(stato)
        nuovo[0] = {**nuovo[0], "content": f"{sale}\n{nuovo[0].get('content') or ''}"}
    elif isinstance(stato, list):
        nuovo = [sale, *copy.deepcopy(stato)]
    elif stato in (None, ""):
        nuovo = sale
    else:
        nuovo = f"{sale}\n{json.dumps(stato, ensure_ascii=False)}"
    return {**req, "state": nuovo}
