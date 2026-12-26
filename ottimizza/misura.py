"""Measurement of the splits of a module: cold times (with the "salt"), accuracy without salt, decision.

The time of R (the single call WITHOUT salt, which gives the reference answers) never enters the comparison: it can
be warm (the same text already evaluated, for example Evaluate and then Optimize now, or "Remove plan" and Evaluate
again: prefix cache, span-02 8 questions 0.42 -> 0.13 s) or slow (the first one after loading). The base is
only the single calls with the salt; R is for the answers and, in quick mode, for the first budget.
"rapida" mode (automatic, the first evaluation; budget 3 x the cold single call, from 3 to 20 s):
    R = the real evaluation (outside of here) -> the single call with the salt (the base) -> S2 = 2 balanced groups: if
    it does not gain at least 10% it stops there ("splitting is not faster": with more groups it gets worse, every extra
    call reads the whole text again) -> S_max -> accuracy of the best -> S_mezzo, second samples, the single call
    again, final check.
"completa" mode (Optimize now, at most 120 s):
    R without salt -> the single call with the salt -> round 1: the user's chain (7 + 1, 6 + 1 + 1, ..., n x 1) and the
    balanced ones, once each, with the early stop of a family when two steps in a row are over 1.5 times the
    best and growing -> elimination (over 1.5 times the best, or not faster than the single call) ->
    accuracy of the remaining ones and noise of the single call -> rounds 2 and 3 of the 3 best plus the single call, in
    rotated order.
Measured on this PC (RTX 5090, Oct 25): d1-3b and span-02 read the text again in every call and calls made together
do not shorten the reading (d1-3b, 3,300 tokens: 1, 2, 4, 8, 16 calls together = 0.16 / 0.29 / 0.57 / 1.05 / 2.09 s),
so on long texts the single call almost always wins: the measurement finds it out at the first step and stops.
d1-3b moreover does not always give the same probabilities with the same input (±0.019 measured), and splitting the
questions shifts them by 0.03-0.06: the 0.02 tolerance finds it out and keeps the single call."""
import itertools
import math
import time

from lingua import t

from .confronto import TOLLERANZA, al_centro, confronta
from .divisioni import (bilanciata, caratteri, costi, divisioni, fmt_ms, fmt_num, forma, frazione_domande, max_gruppi,
                        token_stimati)
from .esecuzione import esegui, sala, testo_errore

__all__ = ["TOLLERANZA", "RUMORE_MAX", "GUADAGNO_MIN", "GUADAGNO_MIN_MS", "PARI", "ELIMINA", "FINALISTI",  # it: names
           "RIPETIZIONI", "BUDGET_RAPIDA", "BUDGET_COMPLETA_S", "ATTESA_LIBERO_S", "RIPROVE_DISTURBO", "SALE",
           "mediana", "misura", "budget_rapida"]

RUMORE_MAX = 0.02            # completa: if the repeated single call differs by more than this, no plan
GUADAGNO_MIN, GUADAGNO_MIN_MS = 0.10, 30   # a split wins if at least 10% (and 30 ms) faster
PARI = 0.03                  # within 3% the one with fewer calls wins (fewer tokens)
ELIMINA = 1.5                # completa: slower than 1.5 times the best -> not repeated
FINALISTI, RIPETIZIONI = 3, 3                # completa: the 3 best (plus the single call) measured 3 times
BUDGET_RAPIDA = (3.0, 3.0, 20.0)             # 3 x single call, at least 3 s, at most 20 s
BUDGET_COMPLETA_S = 120
ATTESA_LIBERO_S = 10         # completa: before every test it waits for the model to be idle for up to 10 s
RIPROVE_DISTURBO = 2         # completa: a sample disturbed by other requests is made again at most 2 times
SALE = True                  # cold timed tests; False only for debugging

_SALI = itertools.count(int(time.time() * 10) % 10_000_000)  # never the same salt between one measurement and the next


def mediana(valori):
    v = sorted(x for x in valori or () if x is not None)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


def budget_rapida(t_rif_ms):
    fattore, minimo, massimo = BUDGET_RAPIDA
    return min(max(fattore * t_rif_ms / 1000, minimo), massimo)


class _Stop(Exception):
    def __init__(self, stop, motivo):
        super().__init__(motivo)
        self.stop, self.motivo = stop, motivo


class _Misura:
    def __init__(self, req, chiama, limiti, modo, sonda, avviso, fermato, orologio, budget_s, pezzi):
        self.req, self.chiama, self.modo, self.sonda = req, chiama, modo, sonda
        self.avviso, self.fermato, self.orologio = avviso or (lambda ev: None), fermato or (lambda: False), orologio
        self.limiti, self.pezzi = limiti or {}, bool(pezzi)
        self.nomi = list(req.get("questions") or {})
        self.costi = costi(req)
        self.inizio = orologio()
        self.budget_ms = None if budget_s is None else budget_s * 1000
        self.budget_auto = False  # rapida without a given budget: 3 x the single call, computed again on the cold one
        self.fatte, self.totale, self.troncata = 0, 0, False
        self.rif, self.t_rif, self.rumore, self.tol = None, None, 0.0, TOLLERANZA
        self.tol_centro = TOLLERANZA  # the same tolerance for the shift brought back to 0.5 (al_centro)
        self.token, self.per_token = token_stimati(req)
        self.g_max, self.perche = 1, ""
        self.cand = []

    # ------------------------------------------------------------ candidates
    def _prepara(self, risultato_rif):
        if risultato_rif is not None:
            self.token, self.per_token = token_stimati(self.req, risultato_rif)
        self.pezzi = self.pezzi or (isinstance(risultato_rif, dict) and "pieces" in risultato_rif)
        self.g_max, self.perche = max_gruppi(len(self.nomi), self.limiti, self.token, frazione_domande(self.req),
                                             self.pezzi)
        self.cand = [{**c, "campioni": [], "diff": None, "valida": None, "motivo": None, "fuori": False,
                      "scelta": False, "provata": False, "errore": False, "diverse": None}  # it: key
                     for c in divisioni(self.nomi, self.costi, self.g_max)]
        una = self.cand[0]
        una.update(valida=True, diff=0.0)
        return una

    @property
    def una(self):
        return self.cand[0]

    def _bil(self, g):
        """The candidate with the form of the balanced one with g groups (in the list it can have the name of the chain)."""
        f = forma(bilanciata(self.nomi, self.costi, g))
        return next(c for c in self.cand if forma(c["gruppi"]) == f)

    @staticmethod
    def _med(c):
        return mediana(c["campioni"])

    def _stima(self, c):
        return c["campioni"][-1] if c["campioni"] else self._base() or 0

    def _resta(self, stima_ms):
        if self.budget_ms is None:
            return True
        return (self.orologio() - self.inizio) * 1000 + stima_ms <= self.budget_ms

    # ------------------------------------------------------------ events
    def _pubblica(self, c):
        # the single call with the time used to decide (with fewer than 3 samples the lowest)
        med = self._base() if c is self.una else self._med(c)
        return {"id": c["id"], "nome": c["nome"], "tipo": c["tipo"], "chiamate": c["chiamate"], "gruppi": c["gruppi"],
                "ms": None if med is None else round(med, 1), "campioni": [round(x, 1) for x in c["campioni"]],
                "diff": None if c["diff"] is None else round(c["diff"], 4), "valida": c["valida"],
                "scelta": c["scelta"], "fuori": c["fuori"], "motivo": c["motivo"]}  # it: key

    def _evento(self, c, fase, ms):
        self.avviso({"event": "prova", "id": c["id"], "fase": fase, "campione": len(c["campioni"]),
                     "ms": round(ms, 1), "campioni": [round(x, 1) for x in c["campioni"]],
                     "diff": None if c["diff"] is None else round(c["diff"], 4), "valida": c["valida"],
                     "motivo": c["motivo"], "fatte": self.fatte, "totale": max(self.totale, self.fatte)})

    def _scarta(self, c, motivo, errore=False):
        """errore: the reason is an error of LM Studio (see _passeggero), not the split."""
        c["valida"], c["motivo"], c["errore"] = False, motivo, errore  # it: key
        self.avviso({"event": "scartata", "id": c["id"], "motivo": motivo})

    def _fuori(self, c, motivo):
        c["fuori"], c["motivo"] = True, c["motivo"] or motivo
        self.avviso({"event": "scartata", "id": c["id"], "motivo": motivo})

    # ------------------------------------------------------------ one test
    def _prova(self, c, salata, fase):
        """(ms, answer) of a test, or None if the candidate must be dropped. _Stop if the measurement stops."""
        if self.fermato():
            raise _Stop("interrotta", t("interrupted##measurement"))
        s = self.sonda
        if s is not None and s.attivi() > 0:
            if self.modo == "rapida" or not s.aspetta_libero(ATTESA_LIBERO_S):
                raise _Stop("occupato", t("other evaluations running"))
        if s is not None and s.limite() < c["chiamate"]:
            self._scarta(c, t("adaptive limit below the calls: context full recently"))
            return None
        c["provata"] = True
        for tentativo in range(RIPROVE_DISTURBO + 1):
            r = sala(self.req, next(_SALI)) if salata else self.req
            l0, p0 = (s.limite(), s.presi()) if s is not None else (None, 0)
            t0 = self.orologio()
            try:
                status, res = esegui(r, c["gruppi"], self.chiama, ripiego=False)
            except Exception as exc:  # noqa: BLE001 - LM Studio down or else: the candidate is void, the measurement is not
                status, res = 502, {"error": str(exc)}
            ms = (self.orologio() - t0) * 1000
            self.fatte += 1
            if s is not None and s.limite() < l0:
                s.ripristina(l0)  # a candidate that fills the context is dropped: the others must not be slowed down
                self._scarta(c, t("context full with {n} calls together: the shared context is not enough", n=c["chiamate"]))
                return None
            if s is not None and fase in ("tempo", "riferimento") and status < 400:
                a_pezzi = isinstance(res, dict) and "pieces" in res
                if s.attivi() > 0 or (not a_pezzi and s.presi() - p0 > c["chiamate"]):
                    if self.modo == "rapida" or tentativo == RIPROVE_DISTURBO:
                        raise _Stop("occupato", t("other evaluations running"))
                    if not s.aspetta_libero(ATTESA_LIBERO_S):
                        raise _Stop("occupato", t("other evaluations running"))
                    continue  # disturbed sample: made again
            if status >= 400 or not isinstance(res, dict) or not isinstance(res.get("answers"), dict):
                if c is self.una:
                    raise _Stop("errore", t("error of the single call: {e}", e=testo_errore(res)[:200]))  # it: stored value
                self._scarta(c, t("error: {e}", e=testo_errore(res)[:200]), errore=True)
                return None
            return ms, res
        raise _Stop("occupato", t("other evaluations running"))

    def _al_centro(self, res):
        """(shift, question) of the question that on a less clear-cut text would shift the most."""
        rif, risposte = self.rif[1].get("answers") or {}, res.get("answers") or {}
        return max(((al_centro(rif.get(q), risposte.get(q)), q) for q in self.nomi), default=(0.0, ""))

    def _giudica(self, c, res):
        d, _, testo = confronta(self.rif[1].get("answers"), res.get("answers"), self.nomi, self.tol)
        c["diff"] = d
        centro, domanda = self._al_centro(res)
        if d <= self.tol and centro > self.tol_centro:  # the plan will apply to texts more uncertain than this one too
            d, testo = centro, t("{name} on a text less clear-cut than this one would shift by {d}", name=domanda,
                                 d=fmt_num(centro, 2))
        if d > self.tol or centro > self.tol_centro:
            c["valida"], c["motivo"], c["diverse"] = False, t("different answers: {what}", what=testo), testo
            self.avviso({"event": "scartata", "id": c["id"], "motivo": c["motivo"]})
        else:
            c["valida"] = True

    def _tempo(self, c):
        """A time sample (with the salt). Returns the ms or None."""
        fuori = self._prova(c, SALE, "tempo")
        if fuori is None:
            return None
        ms, res = fuori
        c["campioni"].append(ms)
        if not SALE and c is not self.una and self.rif is not None:
            self._giudica(c, res)
        self._evento(c, "tempo", ms)
        return ms

    def _verifica(self, c):
        """The accuracy, without salt: exactly the same input as the reference call."""
        if not SALE and c["valida"] is not None:
            return
        fuori = self._prova(c, False, "precisione")
        if fuori is None:
            return
        ms, res = fuori
        self._giudica(c, res)
        self._evento(c, "precisione", ms)

    def _riferimento(self, riferimento):
        if riferimento is not None:
            ms, (status, res) = riferimento
            if status >= 400 or not isinstance(res, dict) or not isinstance(res.get("answers"), dict):
                raise _Stop("errore", t("error of the single call: {e}", e=testo_errore(res)[:200]))  # it: stored value
            self.rif, self.t_rif = (status, res), ms  # the time of R is not a sample (see _base)
            una = self._prepara(res)
            una["provata"] = True
            return
        # completa without a reference: R without salt, with the model idle
        self._prepara(None)
        fuori = self._prova(self.una, False, "riferimento")
        if fuori is None:
            raise _Stop("errore", t("the single call fails: {e}", e=self.una["motivo"]))  # it: stored value
        ms, res = fuori
        self.rif, self.t_rif = (200, res), ms
        self._prepara(res)
        self.una["provata"] = True

    # ------------------------------------------------------------ decision
    def _base(self):
        """Time of the single call: median of the samples with the salt (cold), but with fewer than 3 the lowest
        (cautious: a split wins only if it also beats the fastest single call seen). The time of R, without
        salt, only as long as there is no sample: it can be warm (prefix cache) or the first one after loading."""
        v = self.una["campioni"]
        if not v:
            return self.t_rif
        return mediana(v) if len(v) >= 3 else min(v)

    def _fredda(self):
        """A sample of the single call with the salt; in rapida the budget is computed again on this one (R can be
        warm and make the single call look much shorter than it is with a new text)."""
        ms = self._tempo(self.una)
        if ms is not None and self.budget_auto:
            self.budget_ms = max(self.budget_ms, budget_rapida(ms) * 1000)
        return ms

    @staticmethod
    def _passeggero(c):
        """Candidate dropped because of an error of LM Studio (500, half an answer, LM Studio down), not because of the
        split: in rapida it decides nothing (a full context does: with that text the groups do not fit)."""
        return c["valida"] is False and c["errore"]  # it: key

    def _guadagna(self, c, base=None):
        med = self._med(c)
        base = self._base() if base is None else base
        return (med is not None and c["valida"] is not False and med <= base * (1 - GUADAGNO_MIN)
                and base - med >= GUADAGNO_MIN_MS)

    def _rapporto(self, esito, motivo, stop=None, vince=None):
        base = self._base()
        for c in self.cand:
            c["scelta"] = esito is not None and c is (vince if esito == "diviso" else self.una)  # it: key
        piano_ms = self._med(vince) if esito == "diviso" else base
        prove = [self._pubblica(c) for c in self.cand
                 if self.modo == "completa" or c is self.una or c["provata"] or c["motivo"]]
        return {"esito": esito, "motivo": motivo, "stop": stop, "gruppi": vince["gruppi"] if esito == "diviso" else None,
                "una_ms": None if base is None else round(base, 1),  # it: key
                "piano_ms": None if piano_ms is None else round(piano_ms, 1),
                "guadagno": round(base / piano_ms, 3) if base and piano_ms else None,
                "diff": round(vince["diff"], 4) if esito == "diviso" else 0.0, "tolleranza": round(self.tol, 4),
                "rumore": round(self.rumore, 4), "max_gruppi": self.g_max, "perche": self.perche, "modo": self.modo,
                "durata_ms": round((self.orologio() - self.inizio) * 1000, 1), "completa": not self.troncata,
                "token": round(self.token, 1), "per_token": round(self.per_token, 3), "pezzi": self.pezzi,
                "prove": prove, "riferimento": self.rif}

    def _decidi(self):
        base = self._base()
        tempi = [c for c in self.cand[1:] if c["campioni"]]
        validi = [c for c in tempi if c["valida"] is True]
        veloci = [c for c in tempi if self._guadagna({**c, "valida": None}, base)]  # faster ones, valid or not
        if validi:
            vince = min(validi, key=self._med)
            for c in sorted(validi, key=lambda c: (c["chiamate"], self._med(c))):
                if c["chiamate"] < vince["chiamate"] and self._med(c) <= self._med(vince) * (1 + PARI):
                    vince = c
                    break
            soglia = GUADAGNO_MIN * (2 if len(vince["campioni"]) < 2 else 1)  # only one sample: double gain
            med = self._med(vince)
            if base - med >= max(soglia * base, GUADAGNO_MIN_MS):
                return self._rapporto("diviso", t("{n} calls together: {x} times faster ({old} → {new}), same answers "
                                                  "(largest difference {d})", n=vince["chiamate"], x=fmt_num(base / med),
                                                  old=fmt_ms(base), new=fmt_ms(med), d=fmt_num(vince["diff"] or 0, 3)),
                                      vince=vince)
        if not tempi:
            motivi = sorted({c["motivo"] for c in self.cand[1:] if c["motivo"]})
            return self._rapporto("una", t("no possible split: {why}",  # it: stored value
                                           why="; ".join(motivi)) if motivi else self.perche)
        if any(c["valida"] is None for c in veloci):  # faster but the accuracy was not checked in time
            self.troncata = True
            return self._rapporto(None, t("out of time"), "tempo")
        sbagliate = [c for c in veloci if c["diverse"] is not None]
        if sbagliate:
            return self._rapporto("una", t("different answers when splitting: {what}",  # it: stored value
                                           what=sbagliate[0]["diverse"]))
        v = min(validi or tempi, key=self._med)
        return self._rapporto("una", t("splitting is not faster: {new} against {old}", new=fmt_ms(self._med(v)),  # it: stored value
                                       old=fmt_ms(base)))

    # ------------------------------------------------------------ the two modes
    def rapida(self):
        if self.g_max < 2:
            return self._rapporto("una", self.perche)  # it: stored value
        s2 = self._bil(2)
        s_max = self._bil(self.g_max)
        s_mezzo = self._bil(math.ceil(self.g_max / 2))
        # the base is the single call with the salt: R can be warm (the same text already evaluated) or slow (the first
        # one after loading, measured on d1-3b: 487 ms, then 225 ms)
        if not self._resta(self._base()):
            self.troncata = True
            return self._rapporto(None, t("out of time"), "tempo")
        self._fredda()
        if not self._resta(self._stima(s2)):
            self.troncata = True
            return self._rapporto(None, t("out of time"), "tempo")
        self._tempo(s2)
        if self._passeggero(s2):  # an error of LM Studio says nothing about the split: it is measured again later
            return self._rapporto(None, t("measurement not completed: {why}", why=s2["motivo"]), "errore")  # it: stored value
        if s2["valida"] is False:  # 2 groups are not possible (context full): neither are more
            return self._rapporto("una", t("splitting is not possible: {why}", why=s2["motivo"]))  # it: stored value
        if not self._guadagna(s2):  # early stop: every extra group reads the text again, it only gets worse
            return self._rapporto("una", t("splitting is not faster: {new} against {old}",  # it: stored value
                                           new=fmt_ms(self._med(s2)), old=fmt_ms(self._base())))
        if s_max is not s2 and self._resta(self._stima(s_max)):
            self._tempo(s_max)
        misurate = sorted([c for c in (s2, s_max) if c["campioni"] and c["valida"] is not False], key=self._med)
        for c in misurate:
            if not self._resta(self._stima(c)):
                break
            self._verifica(c)
            if c["valida"]:
                break
        if misurate and all(c["valida"] is False for c in misurate):
            errore = next((c for c in misurate if self._passeggero(c)), None)
            if errore is not None:  # accuracy not checked because of an error: it does not mean different answers
                return self._rapporto(None, t("measurement not completed: {why}", why=errore["motivo"]),
                                      "errore")  # it: stored value
            what = misurate[0]["motivo"].split(": ", 1)[-1]  # the reason after its title (every reason here has one)
            return self._rapporto("una", t("different answers when splitting: {what}", what=what))  # it: stored value
        if s_mezzo not in (s2, s_max) and self._resta(self._stima(s_mezzo)):
            self._tempo(s_mezzo)
        primi = sorted([c for c in self.cand[1:] if c["campioni"] and c["valida"] is not False], key=self._med)[:2]
        for c in primi:
            if self._resta(self._stima(c)):
                self._tempo(c)
        if primi and self._resta(self._stima(self.una)):  # the single call again: a slow first one must not give
            self._fredda()                                 # the splits an advantage
        vivi = [c for c in self.cand[1:] if c["campioni"] and c["valida"] is not False]
        if vivi:
            migliore = min(vivi, key=self._med)
            if migliore["valida"] is None and self._resta(self._stima(migliore)):
                self._verifica(migliore)
        return self._decidi()

    def completa(self):
        una = self.una
        if self.g_max < 2:
            return self._rapporto("una", self.perche)  # it: stored value
        if self._resta(self._base()):  # the cold base before round 1: R can be warm (Evaluate just done)
            self._fredda()
        altri = self.cand[1:]
        for famiglia in ("catena", "bilanciata"):
            fermo, prec = False, None
            for c in [c for c in altri if c["tipo"] == famiglia]:
                if fermo:
                    self._fuori(c, t("not tried: with fewer calls it was already over 1.5 times the best and slower and "
                                     "slower (early stop)"))
                    continue
                if not self._resta(self._stima(c)):
                    self.troncata = True
                    self._fuori(c, t("not tried: out of time"))
                    continue
                self._tempo(c)
                if not c["campioni"]:
                    continue
                migliore = min(self._med(x) for x in self.cand if x["campioni"] and x["valida"] is not False)
                lenta = self._med(c) > migliore * ELIMINA
                if lenta and prec is not None and self._med(prec) > migliore * ELIMINA and self._med(c) >= self._med(prec):
                    fermo = True
                prec = c
        misurate = [c for c in altri if c["campioni"] and c["valida"] is not False]
        if not misurate:
            return self._decidi()
        migliore, base = min(self._med(c) for c in [una, *misurate]), self._base()
        for c in misurate:
            if self._med(c) > migliore * ELIMINA:
                self._fuori(c, t("slower than 1.5 times the best: not repeated"))
            elif self._med(c) >= base:  # already slower than the single call: accuracy and repetitions wasted
                self._fuori(c, t("not faster than the single call: not repeated"))
        vivi = sorted([c for c in misurate if not c["fuori"]], key=self._med)
        if vivi:
            if self._resta(self._stima(una)):  # noise of the model: the single call repeated, without salt
                fuori = self._prova(una, False, "precisione")
                if fuori is not None:
                    d, _, _ = confronta(self.rif[1].get("answers"), fuori[1].get("answers"), self.nomi)
                    self.rumore = d
                    self._evento(una, "precisione", fuori[0])
                    if d > RUMORE_MAX:
                        return self._rapporto("una",  # it: stored value
                                              t("the model does not always give the same answers (±{d}): the "
                                                       "accuracy cannot be checked", d=fmt_num(d, 2)))
                    self.tol_centro = TOLLERANZA + min(self._al_centro(fuori[1])[0], RUMORE_MAX)
            self.tol = TOLLERANZA + self.rumore
            for c in vivi:
                if self._resta(self._stima(c)):
                    self._verifica(c)
                else:
                    self.troncata = True
                    self._fuori(c, t("accuracy not checked: out of time"))
            if not any(c["valida"] is True for c in vivi):  # the best ones give different answers: look at the others
                for c in sorted([c for c in misurate if c["fuori"] and self._guadagna(c, self._base())], key=self._med):
                    if not self._resta(self._stima(c)):
                        break
                    c["fuori"], c["motivo"] = False, None
                    self._verifica(c)
                    if c["valida"] is True:
                        vivi.append(c)
                        break
        finalisti = sorted([c for c in vivi if c["valida"] is True], key=self._med)[:FINALISTI]
        for giro in range(1, RIPETIZIONI if finalisti else 1):
            ordine = [una, *finalisti]
            k = giro % len(ordine)
            for c in ordine[k:] + ordine[:k]:  # rotated order: nobody always starts first
                if self._resta(self._stima(c)):
                    self._tempo(c)
                else:
                    self.troncata = True
        return self._decidi()


def misura(req, chiama, limiti, *, modo="rapida", riferimento=None, sonda=None, avviso=None, fermato=None,
           orologio=time.monotonic, budget_s=None, pezzi=False):
    """Measures the splits of the questions of req and returns the report (§4.9 of the technical guide):
        {"esito": "diviso"|"una"|None, "motivo", "stop", "gruppi", "una_ms", "piano_ms", "guadagno", "diff",
         "tolleranza", "rumore", "max_gruppi", "perche", "modo", "durata_ms", "completa", "token", "per_token",
         "pezzi", "prove", "riferimento": (status, JSON)}
    chiama(req, quota) -> (status, JSON); limiti {"parallel", "context"}; riferimento (ms, (status, JSON)) = the
    single call already made (the automatic measurement); without it, the measurement makes R (Optimize now, in rapida too);
    sonda: attivi(), presi(), limite(), ripristina(l), aspetta_libero(s) of the adaptive limit of the model;
    avviso(event) receives the events; fermato() -> True interrupts.
    It never raises because of LM Studio: an error makes the candidate void (or, on the single call, the measurement)."""
    m = _Misura(req, chiama, limiti, modo, sonda, avviso, fermato, orologio, budget_s, pezzi)
    if modo == "completa" and budget_s is None:
        m.budget_ms = BUDGET_COMPLETA_S * 1000
    try:
        m._riferimento(riferimento)
        if modo == "rapida" and budget_s is None:
            # 3 x the single call, on top of R: if the measurement made R (riferimento None) its time does not count
            m.budget_ms = budget_rapida(m.t_rif) * 1000 + (m.t_rif if riferimento is None else 0)
            m.budget_auto = True
        altri = len(m.cand) - 1
        m.fatte = max(m.fatte, 1)  # the reference single call
        m.totale = (1 + 1 + 3 + 2 + 1 + 2 + 1 + 1 if modo == "rapida" else
                    1 + 1 + altri + 1 + min(altri, FINALISTI + 1) + (RIPETIZIONI - 1) * (min(altri, FINALISTI) + 1))
        m.avviso({"event": "start", "model": req.get("model"), "domande": len(m.nomi),  # it: key
                  "limiti": {"parallel": m.limiti.get("parallel"), "context": m.limiti.get("context"),
                             "max_gruppi": m.g_max, "perche": m.perche},
                  "candidati": [{k: c[k] for k in ("id", "nome", "tipo", "chiamate", "gruppi")} for c in m.cand],
                  "modo": modo, "totale": m.totale})
        m.avviso({"event": "riferimento", "ms": round(m.t_rif, 1)})
        return m.rapida() if modo == "rapida" else m.completa()
    except _Stop as stop:
        if not m.cand:
            m._prepara(None)
        if stop.stop == "tempo":
            m.troncata = True
        return m._rapporto(None, stop.motivo, stop.stop)
