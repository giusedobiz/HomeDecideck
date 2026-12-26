"""The proposals of the LLM: batches of texts per call, values of the prompt (System flow "accorcia_prompt"), answers
read and filtered by the constraints, proposals by unit and level, feedback for the second round.

A proposal is a level of a unit (the instructions and the yes/no texts of a question, its descriptions, the text
of the input) with all its parts:
    {"id": "p7", "unita": "q:executes_code", "livello": "forte",
     "parti": [{"dove": [...], "elemento": "e3", "prima": "...", "dopo": "...", "diff": [["=", "..."], ...]}],
     "caratteri_tolti": 123, "token_stimati": 31}
The LLM gets the questions as d1, d2... WITHOUT names: the decision model does not see them, the short instructions must
stay clear on their own."""
import itertools
import json
from concurrent.futures import ThreadPoolExecutor

from lingua import N_, carry, t

from . import prompt as P
from .elementi import NOMI_PARTE, TIPI, differenze, unita_di
from .guadagni import token_di
from .vincoli import controlla

__all__ = ["LIVELLI", "CARATTERI_LOTTO", "LLM_INSIEME", "TEMPERATURE", "RISCONTRO_MAX", "lotti", "max_token",
           "chiedi", "da_risposta", "per_unita", "singola", "riscontro", "ids"]  # it: names

LIVELLI = ("forte", "media", "leggera")
CARATTERI_LOTTO = 4000   # characters of text per call to the LLM (local LLMs have 4-8k of context)
LLM_INSIEME = 4          # calls to the LLM together
TEMPERATURE = (None, 0, 0.2)  # attempts on a batch: the flow's one, then 0, then a little (measured on Oct 27: mercury-2
                              # gave two unreadable answers in a row once, then always readable ones)
RISCONTRO_MAX = 3000
INPUT_MAX = 1500         # characters of the input shown to the LLM as context


def ids(inizio=1):
    """A counter of ids of the proposals: p1, p2..."""
    conta = itertools.count(inizio)
    return lambda: f"p{next(conta)}"


def lotti(elementi):
    """[[element]]: the text of the input in a batch on its own, then whole questions (never a question split between two
    batches, unless on its own it is over CARATTERI_LOTTO) up to CARATTERI_LOTTO characters per batch."""
    out = [[e] for e in elementi if e["parte"] == "testo"]  # it: stored value
    per_domanda = {}
    for e in elementi:
        if e["parte"] != "testo":  # it: stored value
            per_domanda.setdefault(e["domanda"], []).append(e)  # it: key
    corrente, caratteri = [], 0
    for gruppo in per_domanda.values():
        peso = sum(len(e["testo"]) for e in gruppo)  # it: key
        if corrente and caratteri + peso > CARATTERI_LOTTO:
            out.append(corrente)
            corrente, caratteri = [], 0
        if peso > CARATTERI_LOTTO:  # a question that is too long: its texts in batches
            for e in gruppo:
                if corrente and caratteri + len(e["testo"]) > CARATTERI_LOTTO:  # it: key
                    out.append(corrente)
                    corrente, caratteri = [], 0
                corrente.append(e)
                caratteri += len(e["testo"])  # it: key
            continue
        corrente += gruppo
        caratteri += peso
    if corrente:
        out.append(corrente)
    return out


def _id_domande(template):
    return {q["name"]: f"d{i + 1}" for i, q in enumerate(template.get("questions") or [])}


def valori_prompt(template, lotto, testo_riscontro=""):
    """{"modulo", "elementi", "riscontro"} of the "accorcia_prompt" flow, compact JSON without the names of the questions."""
    ids_d = _id_domande(template)
    domande = []
    for q in template.get("questions") or []:
        d = {"id": ids_d[q["name"]], "tipo": t(TIPI[q["type"]]) if q.get("type") in TIPI else None}
        if q.get("type") == "choice":
            d["scelte"] = [c.get("value") for c in q.get("choices") or []]
        elif q.get("type") == "score":
            d["livelli"] = [lv.get("label") for lv in q.get("levels") or []]
        domande.append(d)
    solo_testo = all(e["parte"] == "testo" for e in lotto)  # it: stored value
    valore = template.get("input")
    testo_input = valore if isinstance(valore, str) else json.dumps(valore, ensure_ascii=False)
    if solo_testo:
        testo_input = t("(it is the text to shorten, below)")
    elif len(testo_input) > INPUT_MAX:
        testo_input = testo_input[:INPUT_MAX] + "…"
    modulo = {"descrizione": str(template.get("description") or "")[:600], "formato": template.get("state_format"),
              "input": testo_input, "domande": domande}  # it: key
    elementi = []
    for e in lotto:
        voce = {"id": e["id"]}
        if e.get("domanda"):  # it: key
            voce["domanda"] = ids_d.get(e["domanda"])  # it: key
        parte = t(NOMI_PARTE[e["parte"]])
        voce["parte"] = parte if e["parte"] != "descrizione" else t('{part} of the answer "{value}"', part=parte,
                                                                    value=e["valore"])  # it: key
        voce["testo"] = e["testo"]  # it: key
        elementi.append(voce)
    return {"modulo": json.dumps(modulo, ensure_ascii=False, separators=(",", ":")),  # it: key
            "elementi": json.dumps(elementi, ensure_ascii=False, separators=(",", ":")),
            "riscontro": testo_riscontro or ""}


def max_token(lotto):
    caratteri = sum(len(e["testo"]) for e in lotto)  # it: key
    return int(min(8000, 300 + 0.5 * caratteri + 40 * len(lotto)))


def _uguale(a, b):
    return " ".join(str(a).split()) == " ".join(str(b).split())


def da_risposta(dati, lotto, template):
    """({element id: {level: text}}, dropped): it removes the variants equal to the original or to a stronger level and
    passes the others through the constraints; dropped = [{"id", "elemento", "unita", "livello", "testo", "motivo"}]."""
    per_elemento, scartate = {}, []
    for e in lotto:
        voce = dati.get(e["id"]) if isinstance(dati, dict) else None
        if not isinstance(voce, dict):
            continue
        tenute = {}
        for livello in LIVELLI:
            testo = voce.get(livello)
            if not isinstance(testo, str) or not testo.strip():
                continue
            testo = testo.strip()
            if _uguale(testo, e["testo"]) or any(_uguale(testo, x) for x in tenute.values()):  # it: key
                continue
            motivo = controlla(e, testo, template)
            if motivo:
                scartate.append({"id": f"{e['id']}/{livello}", "elemento": e["id"], "unita": unita_di(e),
                                 "livello": livello, "testo": testo, "motivo": motivo})  # it: key
                continue
            tenute[livello] = testo
        if tenute:
            per_elemento[e["id"]] = tenute
    return per_elemento, scartate


def _voci(dati, lotto):
    """How many texts of the batch have an entry (an object) in the answer."""
    return sum(1 for e in lotto if isinstance(dati, dict) and isinstance(dati.get(e["id"]), dict))


def _chiedi_lotto(genera, nodo, template, lotto, testo_riscontro, modello, costruisci, diviso=False):
    """(per_elemento, dropped, tokens, note) of a batch. Only an answer with the entries of the texts of the batch (e1..en) is
    valid: unreadable JSON or without entries -> again, up to TEMPERATURE; cut answer (max_tokens) -> the whole entries
    written before the cut, with the note. Still nothing and more than one text: the batch split in two (only once)."""
    valori = valori_prompt(template, lotto, testo_riscontro)
    token, tagliata = 0, None
    for temperatura in TEMPERATURE:
        req = P.richiesta(nodo, valori, modello, costruisci, max_token(lotto), temperatura)
        try:
            r = genera(req)
        except ValueError as exc:
            if tagliata:
                break
            return {}, [], token, f"LLM {modello}: {exc}"
        meta = r.get("meta") or {}
        token += int(meta.get("tokens_in") or 0) + int(r.get("token") or 0)
        dati = P.leggi_json(r.get("testo"))  # it: key
        if _voci(dati, lotto):
            per_el, scartate = da_risposta(dati, lotto, template)
            return per_el, scartate, token, None
        parte = P.leggi_tagliato(r.get("testo"))  # it: key
        if _voci(parte, lotto) > _voci(tagliata, lotto):
            tagliata = parte
    if tagliata:
        per_el, scartate = da_risposta(tagliata, lotto, template)
        return per_el, scartate, token, t("answer of the LLM cut: read the proposals of {n} of {tot} texts",
                                          n=_voci(tagliata, lotto), tot=len(lotto))
    if not diviso and len(lotto) > 1:  # a smaller request: less text to rewrite, less to get wrong
        meta = len(lotto) // 2
        per_el, scartate, note = {}, [], []
        for parte in (lotto[:meta], lotto[meta:]):
            pe, sc, tk, nota = _chiedi_lotto(genera, nodo, template, parte, testo_riscontro, modello, costruisci, True)
            per_el.update(pe)
            scartate += sc
            token += tk
            if nota:
                note.append(nota)
        if per_el or scartate:
            return per_el, scartate, token, (t("answer of the LLM not readable: batch split in two ({notes})",
                                               notes="; ".join(note)) if note else
                                             t("answer of the LLM not readable: batch split in two"))
        return {}, [], token, t("answer of the LLM not readable (it is not JSON with the requested texts), not even with "
                                "half a batch")
    return {}, [], token, t("answer of the LLM not readable (it is not JSON with the requested texts)")


def chiedi(genera, nodo, template, elementi, testo_riscontro, modello, costruisci, fermato=None):
    """(per_elemento, dropped, token_llm, notes): the batches in parallel (LLM_INSIEME). notes: a text for every batch
    left without proposals (LLM down, JSON unreadable twice); errors = how many batches with the LLM in error."""
    gruppi = lotti(elementi)
    per_elemento, scartate, token, note = {}, [], 0, []
    if not gruppi:
        return per_elemento, scartate, token, note
    with ThreadPoolExecutor(min(LLM_INSIEME, len(gruppi))) as pool:
        chiedi_uno = carry(lambda g: (None if fermato and fermato() else
                                      _chiedi_lotto(genera, nodo, template, g, testo_riscontro, modello, costruisci)))
        futuri = [pool.submit(chiedi_uno, g)
                  for g in gruppi]
        for i, f in enumerate(futuri):
            esito = f.result()
            if esito is None:
                note.append(t("batch {n}: interrupted", n=i + 1))
                continue
            pe, sc, tk, nota = esito
            per_elemento.update(pe)
            scartate += sc
            token += tk
            if nota:
                note.append(t("batch {n}: {note}", n=i + 1, note=nota))
    return per_elemento, scartate, token, note


def _parte(e, dopo):
    return {"dove": list(e["dove"]), "elemento": e["id"], "parte": e["parte"], "prima": e["testo"],  # it: key
            "dopo": dopo,  # it: key
            "diff": differenze(e["testo"], dopo)}  # it: key


def _proposta(nuovo_id, unita, livello, parti):
    tolti = sum(len(p["prima"]) - len(p["dopo"]) for p in parti)  # it: key
    stimati = sum(token_di(len(p["prima"]) - len(p["dopo"]), p["parte"]) for p in parti)  # it: key
    return {"id": nuovo_id(), "unita": unita, "livello": livello, "parti": parti, "caratteri_tolti": tolti,
            "token_stimati": round(stimati)}


def per_unita(per_elemento, elementi, livello, nuovo_id=None, escludi=()):
    """One proposal per unit at that level: an element without that level takes the lightest valid level after
    it, otherwise it stays as it is. escludi: elements already changed (they are not touched twice)."""
    nuovo_id = nuovo_id or ids()
    da = LIVELLI.index(livello)
    per_u = {}
    for e in elementi:
        if e["id"] in escludi:
            continue
        varianti = per_elemento.get(e["id"]) or {}
        testo = next((varianti[lv] for lv in LIVELLI[da:] if lv in varianti), None)
        if testo is not None:
            per_u.setdefault(unita_di(e), []).append(_parte(e, testo))
    return [_proposta(nuovo_id, u, livello, parti) for u, parti in per_u.items()]


def singola(per_elemento, elemento, nuovo_id=None):
    """The proposal of one element alone, with its lightest variant (leggera, then media, then forte), or None."""
    varianti = per_elemento.get(elemento["id"]) or {}
    livello = next((lv for lv in reversed(LIVELLI) if lv in varianti), None)
    if livello is None:
        return None
    return _proposta(nuovo_id or ids(), unita_di(elemento), livello, [_parte(elemento, varianti[livello])])


def _breve(testo, n=160):
    testo = " ".join(str(testo).split())
    return testo if len(testo) <= n else testo[:n - 1] + "…"


PERCHE = {"cambia": N_("the answer changes"), "soglia": N_("an answer crosses a threshold of a flow"),
          "ritirata": N_("removed by the final check"), "vincoli": N_("it breaks a rule")}


def riscontro(esiti, elementi, template):
    """The text for the second round: the dropped proposals (which text, why, by how much: only numbers, never the texts
    of the examples) and the accepted ones with the saving. At most RISCONTRO_MAX characters."""
    ids_d = _id_domande(template)
    per_dove = {tuple(e["dove"]): e for e in elementi}
    scartate, accettate = [], []
    for p in esiti:
        for parte in p.get("parti") or []:
            e = per_dove.get(tuple(parte["dove"]))
            if not e:
                continue
            chi = t("{id} ({question} {part}, {level})", id=e["id"], question=ids_d.get(e["domanda"], "input"),  # it: key
                    part=t(NOMI_PARTE[e["parte"]]), level=p.get("livello"))
            if p.get("esito") == "accettata":
                accettate.append(t("{what}, −{n} tokens", what=chi, n=p.get("token_stimati") or 0))
            elif p.get("esito") in PERCHE:
                quanto = ""
                if p.get("cambiati"):
                    quanto += t(" on {n} examples", n=p["cambiati"])
                if p.get("valori"):  # it: key
                    quanto += t(" ({new} instead of {old})", new=p["valori"][0], old=p["valori"][1])  # it: key
                elif p.get("esito") == "vincoli" and p.get("motivo"):
                    quanto += f" ({p['motivo']})"
                scartate.append(t('{what} "{text}" → {why}', what=chi, text=_breve(parte["dopo"]),  # it: key
                                  why=t(PERCHE[p["esito"]]) + quanto))
    righe = [t("Results of the previous round (do not repeat the dropped versions, take the reason into account):")]
    if scartate:
        righe.append(t("Dropped: {list}.", list="; ".join(scartate)))
    if accettate:
        righe.append(t("Accepted: {list}.", list="; ".join(accettate)))
    testo = "\n".join(righe)
    return testo if len(testo) <= RISCONTRO_MAX else testo[:RISCONTRO_MAX - 1] + "…"
