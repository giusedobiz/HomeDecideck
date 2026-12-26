"""The check: the decision model of the module evaluates the examples with the original and with the short versions, and only
what does not change the answers is kept. The ANSWERS are compared (ottimizza.confronta: yes/no, choice with the margin,
fractional score), never a judgement of the LLM on the meaning.

    tolleranza  0.02 + the noise of the model (two evaluations of the original; the largest among the checked questions:
                with 12 examples the noise of a single question is underestimated), at most TOLLERANZA_MAX. A question
                noisier than RUMORE_MAX is not shortened but stays watched with ITS noise (0.02 + its
                noise): before, a single noisy question (remote_execution_risk ±0.24 on Inception, measured on Oct 27)
                stopped the whole module. An almost even choice that flips between two identical evaluations counts
                as the noise of the probabilities, not 1.0
    media       with a noisy local model every evaluation can be the mean of several calls (ripeti): on d1-3b
                with the mean of 4 the noise drops below 0.05 in 4 modules out of 5 (Oct 27)
    giudica     confronta, plus two things for noisy models: the examples that failed because of a difference that noise
                alone can give are evaluated again (riprove) and the mean of all the calls counts, because among hundreds
                of comparisons some always fails by chance; and the average shift over all the examples (deriva.py), which
                sees a harmful change even where the tolerance of a watched question is wide
    confronta   every question of every example within the tolerance, no DECISION changed (yes/no at 0.5, the leading
                option, the rounded level: the implicit thresholds of whoever uses the answer without a Condition block) and
                no answer on the other side of a threshold of a flow (except where the reference itself was on
                different sides)
    Valutatore  the examples in parallel (on the PC the slots of the model, the Throttle of the program does the rest; in
                the cloud cloud_rete adapts), it counts calls and tokens, it stops with fermato() and with the budget; in the
                automatic mode also a cap on calls together and a pace of tokens per minute (Ritmo)
    gara        one proposal alone: first ONDATA fragile examples, then the others; it stops at the first difference
    blocco      all the proposals of a level together; those of the questions that change go back and it is tried again
    finale      the module with all the changes evaluates all the examples twice (also those kept aside); the units to
                blame are withdrawn
The variants are always tried inside the whole module, not as extra questions in the same request: on d1-3b the
questions of a request influence each other (splitting them shifts the probabilities by 0.03-0.06, measured on Oct 25)."""
import collections
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from lingua import carry, t
from ottimizza.confronto import TOLLERANZA, confronta as confronta_risposte, differenza, valore_testo
from ottimizza.divisioni import fmt_num

from . import soglie as S
from .elementi import domanda_di_unita

__all__ = ["TOLLERANZA_MAX", "RUMORE_MAX", "ONDATA", "TENTATIVI_BLOCCO", "TENTATIVI_FINALE", "DECISIONE",  # it: names
           "Fermato",
           "Budget", "Ritmo", "Valutatore", "tolleranza", "tolleranze", "efficace", "decisione", "vicine", "rumore",
           "rumori",
           "media_risposte", "fondi", "confronta", "giudica", "risposte_di", "gara", "blocco", "finale"]  # it: names

TOLLERANZA_MAX, RUMORE_MAX = 0.05, 0.05
ONDATA = 4
TENTATIVI_BLOCCO, TENTATIVI_FINALE = 4, 2
DUBBI_MAX = 0.5  # if more than half of the examples fail it is not chance: rejected without evaluating again
DECISIONE = "decisione"  # instabili: (example, question) = threshold of a flow, (example, question, DECISIONE) = decision


class Fermato(Exception):
    """Stop from the page or page closed: it ends without saving anything."""


class Budget:
    """Tokens the run can spend in the cloud (None = no limit); riserva = cost of the final check, kept
    aside from the start."""

    def __init__(self, limite=None):
        self.limite, self.riserva, self.spesi = limite, 0, 0
        self._lock = threading.Lock()

    def spendi(self, token):
        with self._lock:
            self.spesi += int(token or 0)

    def finito(self):
        with self._lock:
            return self.limite is not None and self.spesi >= self.limite - self.riserva


class Ritmo:
    """Tokens per minute (the automatic mode in the cloud stays below a share of the provider's limit): before every
    call it waits until the tokens of the last minute are below al_minuto."""

    def __init__(self, al_minuto, orologio=time.monotonic, dormi=time.sleep):
        self.al_minuto, self.orologio, self.dormi = int(al_minuto), orologio, dormi
        self._fatti, self._lock = collections.deque(), threading.Lock()

    def _spesi(self, ora):
        while self._fatti and self._fatti[0][0] <= ora - 60:
            self._fatti.popleft()
        return sum(n for _, n in self._fatti)

    def aspetta(self, fermato=None):
        while True:
            with self._lock:
                ora = self.orologio()
                if self._spesi(ora) < self.al_minuto:
                    return
                attesa = self._fatti[0][0] + 60 - ora
            if fermato and fermato():
                return
            self.dormi(min(max(attesa, 0.05), 1.0))

    def segna(self, token):
        with self._lock:
            self._fatti.append((self.orologio(), int(token or 0)))


def tolleranza(rumore_):
    return min(TOLLERANZA + rumore_, TOLLERANZA_MAX)


def efficace(per_domanda):
    """{question: noise to use}: the questions within RUMORE_MAX the largest among them (robust estimate); the watched ones
    TWICE theirs (at most 1): the largest seen over a dozen pairs underestimates what such a noisy question does
    between any two evaluations (fake ±0.3: seen 0.34, then 0.51 in the final check)."""
    verificate = [r for r in per_domanda.values() if r <= RUMORE_MAX]
    comune = max(verificate, default=0.0)
    return {q: min(1.0, 2 * r) if r > RUMORE_MAX else comune for q, r in per_domanda.items()}


def tolleranze(per_domanda, sorvegliate=None, scala=1.0):
    """{question: tolerance}: the checked ones 0.02 + the common noise (efficace), at most TOLLERANZA_MAX; the watched ones
    (noise over RUMORE_MAX, their texts are not shortened) 0.02 + their noise, without a cap: it is only checked that
    they do not shift more than they do on their own. scala: how much noisier the tests are than the reference (which can
    be the mean of several calls)."""
    eff = {q: r * scala for q, r in efficace(per_domanda).items()}
    sorvegliate = {q for q, r in per_domanda.items() if r > RUMORE_MAX} if sorvegliate is None else set(sorvegliate)
    return {q: min(TOLLERANZA + eff[q], 1.0) if q in sorvegliate else tolleranza(eff[q]) for q in per_domanda}


def _tol(tol, q):
    """The tolerance of a question: tol is a number (the same for all) or {question: tolerance}."""
    if isinstance(tol, dict):
        return tol.get(q, max(tol.values(), default=TOLLERANZA))
    return tol


def _r(rumore_, q):
    if isinstance(rumore_, dict):
        return rumore_.get(q, max(rumore_.values(), default=0.0))
    return rumore_


def _numero(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def decisione(a):
    """The decision of a System One answer, as the blocks after the module read it (answer_text of the program):
    yes/no (p ≥ 0.5), the chosen option, the rounded level. None if there is no answer."""
    if not isinstance(a, dict):
        return None
    if a.get("type") == "noul":
        return _numero(a.get("noul")) >= 0.5
    if a.get("type") == "choice":
        if a.get("choice") is not None:
            return str(a.get("choice"))
        probs = a.get("probabilities") or {}
        return max(probs, key=lambda k: _numero(probs[k])) if isinstance(probs, dict) and probs else None
    if a.get("type") == "score":
        return round(_numero(a.get("score")))
    return None


def _margine(a):
    """How far the answer is from changing decision, in the measure of the difference (ottimizza.confronto): yes/no
    from 0.5; choice half the gap between the first two; score from the half level, divided by the levels minus one."""
    if not isinstance(a, dict):
        return 1.0
    if a.get("type") == "noul":
        return abs(_numero(a.get("noul")) - 0.5)
    probs = a.get("probabilities") if isinstance(a.get("probabilities"), dict) else {}
    if a.get("type") == "choice":
        p = sorted((_numero(v) for v in probs.values()), reverse=True)
        return (p[0] - p[1]) / 2 if len(p) > 1 else 1.0
    if a.get("type") == "score":
        return abs(_numero(a.get("score")) % 1 - 0.5) / (max(len(probs), 2) - 1)
    return 1.0


def _decisione_testo(d):
    if isinstance(d, bool):
        return t("yes") if d else t("no")
    if isinstance(d, int):
        return t("level {n}", n=d)
    return str(d)


def risposte_di(risultati):
    """{i: answers} from the results of Valutatore.tutti (None where the evaluation failed)."""
    return {i: (r or {}).get("risposte") for i, r in risultati.items()}  # it: key


def vicine(rif, nomi, rumore_):
    """{(example, question, DECISIONE)} of the answers as close to a change of decision as the noise (a number or
    {question: noise}): for the examples with the reference from one evaluation only (the reserve of the final check)."""
    rumore_ = efficace(rumore_) if isinstance(rumore_, dict) else rumore_
    return {(i, q, DECISIONE) for i, a in rif.items() if a is not None for q in nomi
            if _margine(a.get(q)) <= _r(rumore_, q)}


def _diff_rumore(a, b):
    """The difference between two IDENTICAL evaluations of an answer. An almost even choice that flips (the margin
    between the first two within twice the difference of the probabilities) is noise of the probabilities, not 1.0: measured
    on Oct 27 on a module with 8 questions, two outcomes at 0.500 and 0.492 swapped places and stopped everything."""
    d = differenza(a, b, TOLLERANZA)
    if d < 1.0 or not isinstance(a, dict) or a.get("type") != "choice" or not isinstance(b, dict):
        return d
    probabilita = differenza(a, b, 1.0)  # with tolerance 1 the flip does not count: only the probabilities
    # almost even: the probabilities shift little (within RUMORE_MAX) and in both the gap between the first two
    # (2 x _margine) is within twice that shift; a clear flip (0.7/0.2 -> 0.2/0.7) stays 1.0
    if probabilita <= RUMORE_MAX and max(_margine(a), _margine(b)) <= probabilita:
        return probabilita
    return d


def rumori(rif_a, rif_b, nomi, soglie=None):
    """({question: largest difference between two evaluations of the original}, instabili: {(example, question)} that already
    there were on different sides of a threshold of a flow and {(example, question, DECISIONE)} that already there changed
    decision or were as close to it as the noise (efficace: there a change of decision can come from the noise))."""
    per_domanda, instabili = {q: 0.0 for q in nomi}, set()
    coppie = [(i, a, rif_b.get(i)) for i, a in rif_a.items() if a is not None and rif_b.get(i) is not None]
    for _, a, b in coppie:
        for q in nomi:
            per_domanda[q] = max(per_domanda[q], _diff_rumore(a.get(q), b.get(q)))
    eff = efficace(per_domanda)
    for i, a, b in coppie:
        for q in nomi:
            if decisione(a.get(q)) != decisione(b.get(q)) or \
                    min(_margine(a.get(q)), _margine(b.get(q))) <= eff[q]:
                instabili.add((i, q, DECISIONE))
        for q, lista in (soglie or {}).items():
            va, vb = S.valore_di(a.get(q)), S.valore_di(b.get(q))
            if any(S.lato(op, v, va) != S.lato(op, v, vb) for op, v in lista):
                instabili.add((i, q))
    return per_domanda, instabili


def rumore(rif_a, rif_b, nomi, soglie=None):
    """(the largest difference over all the questions, instabili): like rumori, in a single number."""
    per_domanda, instabili = rumori(rif_a, rif_b, nomi, soglie)
    return max(per_domanda.values(), default=0.0), instabili


def _media(valori):
    return sum(valori) / len(valori) if valori else 0.0


def media_risposte(lista):
    """The System One answers of several evaluations of the same input, averaged question by question: yes/no the mean
    probability; choice and levels the mean probabilities (choice = the most likely, level = the mean score). If a
    question is missing or changes type in one evaluation the one of the first stays."""
    lista = [r for r in lista if isinstance(r, dict)]
    if len(lista) <= 1:
        return lista[0] if lista else {}
    out = {}
    for q, a in lista[0].items():
        tutte = [r.get(q) for r in lista]
        if not isinstance(a, dict) or any(not isinstance(x, dict) or x.get("type") != a.get("type") for x in tutte):
            out[q] = a
            continue
        tipo = a.get("type")
        if tipo == "noul":
            out[q] = {**a, "noul": _media([_numero(x.get("noul")) for x in tutte])}
            continue
        if tipo not in ("choice", "score"):
            out[q] = a
            continue
        chiavi = []
        for x in tutte:
            chiavi += [k for k in (x.get("probabilities") or {}) if k not in chiavi]
        probs = {k: _media([_numero((x.get("probabilities") or {}).get(k)) for x in tutte]) for k in chiavi}
        if tipo == "choice":
            scelta = max(probs, key=probs.get) if probs else a.get("choice")
            out[q] = {**a, "choice": scelta, "confidence": probs.get(scelta, _numero(a.get("confidence"))),
                      "probabilities": probs}
        else:
            out[q] = {**a, "score": _media([_numero(x.get("score")) for x in tutte]),
                      "confidence": _media([_numero(x.get("confidence")) for x in tutte]), "probabilities": probs}
    return out


def fondi(a, b):
    """Two results of the same example in one: the mean of all the calls (usage of the first). If one is missing, the other."""
    if not a or not b:
        return a or b
    tutte = (a.get("tutte") or [a["risposte"]]) + (b.get("tutte") or [b["risposte"]])  # it: key
    return {**a, "risposte": media_risposte(tutte), "tutte": tutte, "volte": len(tutte)}  # it: key


def confronta(rif, ris, nomi, tol, soglie=None, instabili=frozenset()):
    """Outcome of the comparison of ris with the reference, on all the examples of ris:
    {"esito": "accettata" | "cambia" | "soglia" | "errore", "diff", "domanda", "esempio", "motivo", "cattive",
     "cambiati", "valori", "errori", "caduti"}. cattive = questions over the tolerance, with the decision changed or with a
    change of threshold in at least one example; errori = examples without an answer; caduti = {example: {bad questions}}."""
    peggiore = {"diff": 0.0, "domanda": None, "esempio": None, "motivo": "", "valori": None}  # it: key
    cattive, cambiati, tipi, errori, decise, caduti = set(), set(), set(), 0, None, {}
    oltre = False  # at least one difference over the tolerance
    for i in sorted(ris):
        b, a = ris[i], rif.get(i)
        if b is None or a is None:
            cattive |= set(nomi)
            cambiati.add(i)
            caduti[i] = set(nomi)
            tipi.add("errore")  # it: stored value
            errori += 1
            if peggiore["diff"] < 1.0:
                peggiore.update(diff=1.0, domanda=None, esempio=i, motivo=t("the decision model did not answer"),
                                valori=None)
            continue
        inst_dec = {x[1] for x in instabili if x[0] == i and len(x) == 3}
        for q in nomi:
            tq = _tol(tol, q)
            d = differenza(a.get(q), b.get(q), tq)
            if d > tq:
                cattive.add(q)
                cambiati.add(i)
                caduti.setdefault(i, set()).add(q)
                tipi.add("cambia")
                oltre = True
            if d > peggiore["diff"] or (peggiore["domanda"] is None and peggiore["esempio"] is None):  # it: key
                peggiore.update(diff=d, domanda=q, esempio=i, motivo=confronta_risposte(a, b, [q], tq)[2],
                                valori=(valore_testo(b.get(q)), valore_testo(a.get(q))))
            da, db = decisione(a.get(q)), decisione(b.get(q))
            if q not in inst_dec and da is not None and db is not None and da != db:
                cattive.add(q)
                cambiati.add(i)
                caduti.setdefault(i, set()).add(q)
                tipi.add("cambia")
                if decise is None:
                    decise = (i, q, t("{name}: the decision changes ({new} instead of {old})", name=q,
                                      new=_decisione_testo(db), old=_decisione_testo(da)),
                              (valore_testo(b.get(q)), valore_testo(a.get(q))))
        inst = {x[1] for x in instabili if x[0] == i and len(x) == 2}
        c = S.cambio(a, b, soglie or {}, inst)
        if c:
            cattive.add(c[0])
            cambiati.add(i)
            caduti.setdefault(i, set()).add(c[0])
            tipi.add("soglia")
            if "cambia" not in tipi and "errore" not in tipi:  # it: key
                peggiore.update(domanda=c[0], esempio=i, motivo=c[1],
                                valori=(valore_testo(b.get(c[0])), valore_testo(a.get(c[0]))))
    if decise is not None and not oltre and "errore" not in tipi:  # within the tolerance but the decision changes  # it: key
        peggiore.update(esempio=decise[0], domanda=decise[1], motivo=decise[2], valori=decise[3])
    esito = ("accettata" if not cattive else "errore" if "errore" in tipi and len(tipi) == 1 else  # it: key
             "cambia" if "cambia" in tipi or "errore" in tipi else "soglia")  # it: key
    return {"esito": esito, **peggiore, "diff": round(peggiore["diff"], 4), "cattive": sorted(cattive),
            "cambiati": len(cambiati), "errori": errori, "caduti": caduti}  # it: key


def _dubbi(c, ris, rif, nomi, tol, deriva):
    """The examples that failed because of a difference that noise alone can give (within 3 errors over the tolerance), to
    be evaluated again; [] if one failed clearly, without an answer, or too many: there trying again does not change it."""
    caduti = c.get("caduti") or {}
    if c["errori"] or not caduti or len(caduti) > max(2, DUBBI_MAX * len(ris)):  # it: key
        return []
    una = deriva.tipico([q for q in nomi if _tol(tol, q) <= TOLLERANZA_MAX] or nomi)
    if una <= 0:  # the model repeats itself: the difference comes from the change
        return []
    for i, domande in caduti.items():
        errore = una * (1 / max(1, deriva.volte.get(i, 1)) + 1 / max(1, ris[i].get("volte") or 1)) ** 0.5
        for q in domande:  # with tolerance 1 an option that flips is not worth 1.0: the probabilities count
            if differenza(rif[i].get(q), ris[i]["risposte"].get(q), 1.0) > _tol(tol, q) + 3 * errore:  # it: key
                return []
    return sorted(caduti)


def giudica(valutatore, candidato, ris, rif, tol, nomi, esempi, soglie=None, instabili=frozenset(), deriva=None):
    """The outcome of a candidate already evaluated (ris, updated with the repeated evaluations): confronta, then the average
    shift, then, if the evaluator has retries, the doubtful examples evaluated again doubling their calls every time."""
    for giro in range(valutatore.riprove + 1):
        c = confronta(rif, risposte_di(ris), nomi, tol, soglie, instabili)
        if deriva is None:
            return c
        m = None if c["errori"] else deriva.controlla(rif, ris)  # it: key
        if m:  # already significant now: evaluating a few examples again does not remove it
            return {**c, "esito": "cambia", "diff": round(max(c["diff"], abs(m["spostamento"])), 4),
                    "domanda": m["domanda"],  # it: key
                    "motivo": t("{name}: the answers shift on average by {d} on {n} examples",
                                name=m["domanda"],  # it: key
                                d=fmt_num(m["spostamento"], 2, "+"), n=m["esempi"]),
                    "cattive": sorted({*c["cattive"], m["domanda"]}),  # it: key
                    "cambiati": max(c["cambiati"], m["esempi"])}
        dubbi = _dubbi(c, ris, rif, nomi, tol, deriva) if giro < valutatore.riprove else []
        if not dubbi:
            return c
        for _ in range(2 ** giro):
            nuovi = valutatore.tutti(candidato, esempi, dubbi)
            ris.update({i: fondi(ris[i], nuovi.get(i)) for i in dubbi})


class Valutatore:
    """chiama(req) -> (status, JSON) of the decision model; req_di(module, example) -> System One request.
    insieme: evaluations in parallel. It counts calls, tokens (usage.input_tokens) and time.
    tetto: calls together at most over the WHOLE run (also with several races or two passes in parallel); ritmo: Ritmo
    of the tokens per minute. Both only in the automatic mode in the cloud (None = no extra limit).
    ripeti: every evaluation is the mean of that many calls (media_risposte; usage the one of a single call).
    riprove: how many times giudica can evaluate the doubtful examples again (0 = never, as in the cloud: calls cost there)."""

    def __init__(self, chiama, req_di, insieme=4, fermato=None, budget=None, orologio=time.monotonic, tetto=None,
                 ritmo=None, ripeti=1, riprove=0):
        self.chiama, self.req_di, self.insieme = chiama, req_di, max(1, int(insieme or 1))
        self.ripeti, self.riprove = max(1, int(ripeti or 1)), max(0, int(riprove or 0))
        self.fermato, self.budget, self.orologio = fermato, budget or Budget(), orologio
        self.tetto = threading.BoundedSemaphore(int(tetto)) if tetto else None
        self.ritmo = ritmo
        self.chiamate, self.token, self.errori, self.pezzi = 0, 0, [], 0
        self._lock = threading.Lock()

    def _ferma(self):
        return bool(self.fermato and self.fermato())

    def uno(self, modulo, esempio):
        """The answers and the usage of the call, or {"errore"}: with ripeti > 1 the mean of the answers of that many calls."""
        if self.ripeti == 1:
            return self._una(modulo, esempio)
        tutte = []
        for _ in range(self.ripeti):
            r = self._una(modulo, esempio)
            if "errore" in r:  # it: key
                return r
            tutte.append(r)
        risposte = [r["risposte"] for r in tutte]  # it: key
        return {"risposte": media_risposte(risposte), "usage": tutte[0]["usage"], "tutte": risposte,  # it: key
                "volte": len(tutte)}

    def _una(self, modulo, esempio):
        if self._ferma():
            return {"errore": t("stopped##run"), "fermato": True}  # it: key
        if self.ritmo is not None:
            self.ritmo.aspetta(self._ferma)
            if self._ferma():
                return {"errore": t("stopped##run"), "fermato": True}  # it: key
        if self.tetto is not None:
            self.tetto.acquire()
        try:
            status, r = self.chiama(self.req_di(modulo, esempio))
        except ValueError as exc:
            status, r = 400, {"error": str(exc)}
        except Exception as exc:  # noqa: BLE001 - network down or broken answer: one example in error, the run goes on
            status, r = 502, {"error": t("not reachable: {e}", e=exc)}
        finally:
            if self.tetto is not None:
                self.tetto.release()
        usage = r.get("usage") if isinstance(r, dict) and isinstance(r.get("usage"), dict) else {}
        token = usage.get("input_tokens") if isinstance(usage.get("input_tokens"), (int, float)) else 0
        if self.ritmo is not None:
            self.ritmo.segna(token)
        with self._lock:
            self.chiamate += 1
            self.token += int(token or 0)
            if isinstance(r, dict) and r.get("pieces"):
                self.pezzi += 1
        self.budget.spendi(token)
        if status >= 400 or not isinstance(r, dict) or not isinstance(r.get("answers"), dict):
            err = r.get("error") if isinstance(r, dict) else r
            err = err.get("message", err) if isinstance(err, dict) else err
            with self._lock:
                self.errori.append(str(err)[:300])
            return {"errore": str(err)[:300]}  # it: key
        return {"risposte": r["answers"], "usage": usage}  # it: key

    def tutti(self, modulo, esempi, indici):
        """{i: result} of the given examples, in parallel. Fermato if fermato() during the evaluation."""
        indici = list(indici)
        if self._ferma():
            raise Fermato()
        if not indici:
            return {}
        uno = carry(self.uno)
        with ThreadPoolExecutor(min(self.insieme, len(indici))) as pool:
            futuri = {i: pool.submit(uno, modulo, esempi[i]) for i in indici}
            out = {i: f.result() for i, f in futuri.items()}
        if self._ferma():
            raise Fermato()
        return {i: (None if "errore" in r else r) for i, r in out.items()}  # it: key


def gara(valutatore, candidato, ordine, rif, tol, nomi, esempi, soglie=None, instabili=frozenset(), ondata=ONDATA,
         deriva=None):
    """One proposal alone on top of the best: first the first `ondata` examples (the most fragile), then the others together; it
    stops at the first difference. Returns the outcome of giudica with "esempi" (how many evaluated) and "risultati"."""
    primi, resto = list(ordine[:ondata]), list(ordine[ondata:])
    r1 = valutatore.tutti(candidato, esempi, primi)
    c = giudica(valutatore, candidato, r1, rif, tol, nomi, esempi, soglie, instabili, deriva)
    if c["esito"] != "accettata" or not resto:
        return {**c, "esempi": len(primi), "risultati": r1}
    r2 = valutatore.tutti(candidato, esempi, resto)
    tutti = {**r1, **r2}
    c = giudica(valutatore, candidato, tutti, rif, tol, nomi, esempi, soglie, instabili, deriva)
    return {**c, "esempi": len(primi) + len(resto), "risultati": tutti}


def _domanda(p):
    return domanda_di_unita(p["unita"])


def _segna(p, c, esito, esempi, motivo=None):
    p.update(esito=esito, diff=c.get("diff"), esempi=esempi, motivo=motivo if motivo is not None else c.get("motivo"),
             cambiati=c.get("cambiati"), valori=c.get("valori"), domanda=c.get("domanda"),  # it: key
             esempio=c.get("esempio"))
    return p


def _da_ritirare(attive, cattive):
    """The proposals to withdraw: those of the bad questions; if a bad question has no proposal in the candidate
    (effect of another question, or of the text of the input) also the half that saves the least."""
    proprie = {_domanda(p) for p in attive}
    via = [p for p in attive if _domanda(p) in cattive]
    if any(q not in proprie for q in cattive) or not via:
        testo = [p for p in attive if p["unita"] == "testo" and p not in via]  # it: stored value
        if testo:  # the text of the input touches all the questions: it goes away first
            return via + testo
        for p in sorted(attive, key=lambda x: (x.get("token_stimati") or 0, x["id"]))[:max(1, len(attive) // 2)]:
            if p not in via:
                via.append(p)
    return via


def blocco(valutatore, costruisci, migliori, proposte, rif, tol, nomi, esempi, indici, soglie=None,
           instabili=frozenset(), avviso=None, livello="", tentativi=TENTATIVI_BLOCCO, limite=None, deriva=None):
    """The proposals of a level all together on top of those already accepted (migliori). costruisci(proposals) -> module.
    Returns (accepted, rejected, results of the accepted candidate or None). The rejected ones go to the next level."""
    attive, respinte = list(proposte), []
    for tentativo in range(1, tentativi + 1):
        if not attive:
            break
        if limite and limite():
            for p in attive:
                _segna(p, {}, "non_provata", 0, t("out of time or budget"))
            return [], respinte + attive, None
        candidato = costruisci(migliori + attive)
        ris = valutatore.tutti(candidato, esempi, indici)
        c = giudica(valutatore, candidato, ris, rif, tol, nomi, esempi, soglie, instabili, deriva)
        passa = c["esito"] == "accettata"
        if avviso:
            avviso({"event": "blocco", "livello": livello, "tentativo": tentativo,  # it: stored value
                    "unita": [p["unita"] for p in attive],
                    "esito": "passa" if passa else c["esito"], "cattive": c["cattive"], "diff": c["diff"]})
        if passa:
            for p in attive:
                _segna(p, c, "accettata", len(indici), "")
            return attive, respinte, ris
        via = _da_ritirare(attive, set(c["cattive"]))
        for p in via:
            proprio = _domanda(p) in c["cattive"]
            esito = c["esito"] if proprio and c["esito"] != "errore" else "cambia"  # the outcomes of the report  # it: stored value
            _segna(p, c, esito, len(indici), c["motivo"] if proprio else
                   t("withdrawn: {why}", why=c["motivo"]) if c.get("motivo") else t("withdrawn"))
            # rejected through its own fault (its question changes, without errors of the model): the same text is not retried
            p["propria"] = proprio and c["esito"] in ("cambia", "soglia") and not c.get("errori")  # it: key
        respinte += via
        attive = [p for p in attive if p not in via]
    for p in attive:
        _segna(p, {}, "cambia", len(indici), t("attempts of the block finished"))
    return [], respinte + attive, None


def finale(valutatore, costruisci, accettate, rif, tol, nomi, esempi, indici, soglie=None, instabili=frozenset(),
           avviso=None, tentativi=TENTATIVI_FINALE, deriva=None):
    """Double final check: the module with all the accepted ones evaluates all the examples twice; both within the
    tolerance from the reference, and the average shift also on the two together (half the error). If not, the units of the
    bad questions are withdrawn and it is done again (at most `tentativi`).
    Returns (accepted left, withdrawn, outcome {"passaggi", "diff", "esempi", "esito", "risultati"})."""
    attive, ritirate, passaggio = list(accettate), [], 0
    for _ in range(tentativi):
        if not attive:
            break
        candidato = costruisci(attive)
        risultati, peggio, cattive, ok = [], 0.0, set(), True
        for _volta in range(2):
            passaggio += 1
            ris = valutatore.tutti(candidato, esempi, indici)
            c = giudica(valutatore, candidato, ris, rif, tol, nomi, esempi, soglie, instabili, deriva)
            if risultati and deriva is not None and c["esito"] == "accettata":
                insieme = {i: fondi(risultati[0].get(i), r) for i, r in ris.items()}
                c2 = giudica(valutatore, candidato, insieme, rif, tol, nomi, esempi, soglie, instabili, deriva)
                c = c if c2["esito"] == "accettata" else c2
            risultati.append(ris)
            peggio = max(peggio, c["diff"])
            if avviso:
                avviso({"event": "finale", "passaggio": passaggio, "esempi": len(indici), "diff": c["diff"],
                        "esito": c["esito"] == "accettata"})
            if c["esito"] != "accettata":
                ok, cattive = False, set(c["cattive"])
                break
        if ok:
            return attive, ritirate, {"passaggi": passaggio, "diff": round(peggio, 4), "esempi": len(indici),
                                      "esito": True, "risultati": risultati}
        via = _da_ritirare(attive, cattive)
        for p in via:
            _segna(p, c, "ritirata", len(indici),
                   t("withdrawn by the final check: {why}", why=c.get("motivo") or "").rstrip(": "))
        ritirate += via
        attive = [p for p in attive if p not in via]
    for p in attive:
        _segna(p, {}, "ritirata", len(indici), t("the final check does not pass"))
    return [], ritirate + attive, {"passaggi": passaggio, "diff": None, "esempi": len(indici), "esito": False,
                                   "risultati": []}
