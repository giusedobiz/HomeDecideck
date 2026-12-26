"""Calibration of the decision models of LM Studio: the cost profile of a loaded model, measured once with LM
Studio idle (10-25 s) and then used to decide without measuring every module.

Why: the speed of the modules (servizio.py) measures every module the first time it runs (3-20 s more of GPU after the
real evaluation) and on this PC it always finds out "one call". The profile knows it beforehand: if for the model splitting
the questions cannot be faster (the reading of the text does not overlap between calls together), no measurement. And it
says up to where the questions fit together in the context (capienza.py), so not even the first long text fails.

The tests (requests sent straight to /v1/systemone, synthetic text of testo_prova.py, a different salt for every test so
the prompt cache does not distort them, except where it is measured):
    sveglia     a small call: the first one after a pause can take 3-10 s (span-02 10.5 s on Oct 26)
    lettura     1 question on ~12% and ~45% of the context: ms per 1,000 tokens of text and fixed cost
    domande     10 questions on the short text: ms for every extra question
    parallelo   k calls together on the short text (k = min(4, slots)): efficiency = k x one / time of all
                (1 = no gain, k = perfect)
    cache       the same text just read with another question: time / cold time (span-02 ~0.1, d1-3b ~1)
    capienza    2 questions on long texts right after another long text (the worst case: the cache takes
                context): the longest one that fits, at most MAX_PROVE_CAPIENZA tests
The tests see the rest of LM Studio (sonda: attivi, presi on all the models): with other evaluations running the
calibration stops ("occupato") and is made again later. The profile is valid as long as the model stays loaded with the same
parallel requests and the same context, for GIORNI_VALIDO days.

    misura_profilo(model, limiti, chiama, ...) -> profile        the tests
    prevedi_ms(profilo, token, domande, gruppi) -> ms             the cost model
    conviene(profilo, token, domande, slot) -> (bool, gain, groups)
    profilo_valido(profilo, limiti) -> bool
    Profili(path)                                                 the profiles on disk (taratura.json)
    da_tarare(caricati, profili, rimandati, ora) -> model|None    which one to calibrate (the automatic calibration)
    Taratore                                                      Calibrate now and the automatic calibration"""
import json
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lingua import N_, carry, t

from . import testo_prova
from .diario import registra
from .divisioni import fmt_int, fmt_ms, fmt_num
from .esecuzione import testo_errore

__all__ = ["VERSIONE_PROFILO", "GIORNI_VALIDO", "GUADAGNO", "MAX_PROVE_CAPIENZA", "BUDGET_S", "Occupato",  # it: names
           "misura_profilo",
           "prevedi_ms", "efficienza", "conviene", "profilo_valido", "verdetto", "Profili", "da_tarare", "riassunto_profilo",
           "Taratore"]

VERSIONE_PROFILO = 1
GIORNI_VALIDO = 30
GUADAGNO = 0.10           # splitting "pays" if the forecast is at least 10% faster
MAX_PROVE_CAPIENZA = 5
BUDGET_S = 90             # a calibration never takes longer than this
CORTO, LUNGO = 0.12, 0.45  # shares of the context of the test texts (without a known context: 4,096 and 12,000 tokens)
PIENO = ("Context size has been exceeded", "exceeds the available context size")  # shared one full, or alone
GRIGLIA = ((1000, 4), (1000, 8), (4000, 8), (4000, 16), (12000, 8))  # (tokens, questions) for the verdict


class Occupato(Exception):
    """The calibration stopped before the end: stop says why ("occupato" | "interrotta" | "tempo" | "errore")."""

    def __init__(self, stop, motivo):
        super().__init__(motivo)
        self.stop, self.motivo = stop, motivo


class _Prove:
    def __init__(self, model, limiti, chiama, sonda, avviso, fermato, orologio, domande, budget_s):
        self.model, self.chiama, self.sonda = model, chiama, sonda
        self.avviso, self.fermato, self.orologio = avviso or (lambda ev: None), fermato or (lambda: False), orologio
        self.limiti = limiti or {}
        self.contesto = self.limiti.get("context")
        self.slot = self.limiti.get("parallel") or 4
        self.elenco = list(domande or testo_prova.elenco_domande())
        self.inizio, self.budget_s = orologio(), budget_s
        self.prove, self.n = [], 0
        self.per_token = testo_prova.PER_TOKEN_TESTO

    # ------------------------------------------------------------ one test
    def _libero(self):
        if self.fermato():
            raise Occupato("interrotta", t("calibration interrupted"))
        if self.orologio() - self.inizio > self.budget_s:
            raise Occupato("tempo", t("calibration over {s} s", s=self.budget_s))
        if self.sonda is not None and self.sonda.attivi() > 0:
            raise Occupato("occupato", t("other evaluations running on LM Studio"))

    def _req(self, token, n, sale=True, stato=None):
        self.n += 1
        return {"model": self.model, "questions": testo_prova.domande(n, self.elenco),
                "state": stato if stato is not None else testo_prova.testo(
                    token, t("calibration {n}", n=self.n) if sale else "", self.per_token)}

    def prova(self, nome, reqs, accetta_pieno=False):
        """reqs: a request or a list (together). (ms, [(status, result)]). An error of LM Studio stops the
        calibration (except "context full" with accetta_pieno); other requests arrived meanwhile: Occupato."""
        self._libero()
        lista = reqs if isinstance(reqs, list) else [reqs]
        p0 = self.sonda.presi() if self.sonda is not None else 0
        t0 = self.orologio()
        if len(lista) == 1:
            esiti = [self._uno(lista[0])]
        else:
            with ThreadPoolExecutor(len(lista)) as pool:
                esiti = list(pool.map(carry(self._uno), lista))
        ms = (self.orologio() - t0) * 1000
        if self.sonda is not None and (self.sonda.presi() - p0 > len(lista) or self.sonda.attivi() > 0):
            raise Occupato("occupato", t("other evaluations running on LM Studio"))
        for status, risultato in esiti:
            pieno = status >= 400 and any(t in testo_errore(risultato) for t in PIENO)
            if status >= 400 and not (accetta_pieno and pieno):
                raise Occupato("errore", f"{nome}: LM Studio {status} {testo_errore(risultato)[:200]}")  # it: stored value
        voce = {"nome": nome, "ms": round(ms, 1), "status": max(s for s, _ in esiti), "chiamate": len(lista),
                "domande": len(lista[0]["questions"]),  # it: key
                "caratteri": len(json.dumps(lista[0]["state"], ensure_ascii=False))}
        self.prove.append(voce)
        self.avviso({"event": "passo", **voce, "fatte": len(self.prove)})
        return ms, esiti

    def _uno(self, req):
        try:
            return self.chiama(req)
        except Exception as exc:  # noqa: BLE001 - LM Studio down: the calibration stops with the reason
            return 502, {"error": str(exc)}

    def _token(self, risultato, req):
        """Real tokens of the text of an answer to one question (corrected usage), or the estimate from the characters."""
        usage = (risultato or {}).get("usage") if isinstance(risultato, dict) else None
        tok = (usage or {}).get("input_tokens") if isinstance(usage, dict) else None
        caratteri = len(json.dumps(req["state"], ensure_ascii=False))
        if isinstance(tok, (int, float)) and not isinstance(tok, bool) and tok > 0:
            n = len(req["questions"])
            tok = tok if n < 2 or "input_tokens_dichiarati" in usage else tok / n
            if 1.5 <= caratteri / tok <= 8:
                return tok, caratteri / tok
        return caratteri / self.per_token, self.per_token

    # ------------------------------------------------------------ the tests
    def tutte(self):
        corto = int((self.contesto or 34000) * CORTO)
        lungo = int((self.contesto or 26600) * LUNGO)
        self.avviso({"event": "start", "model": self.model, "limiti": self.limiti, "totale": 9 + 2 * MAX_PROVE_CAPIENZA})
        ms_sveglia, _ = self.prova(t("wake-up"), self._req(50, 1))
        r = self._req(corto, 1)
        ms_corto, esiti = self.prova(t("short reading"), r)
        t_corto, self.per_token = self._token(esiti[0][1], r)
        r = self._req(corto, 1)
        ms_corto2, _ = self.prova(t("short reading, again"), r)
        ms_corto = min(ms_corto, ms_corto2)  # the first one after the wake-up can still pay some warming up
        ms_dieci, _ = self.prova(t("10 questions"), self._req(corto, 10))
        ms_dieci = min(ms_dieci, self.prova(t("10 questions, again"), self._req(corto, 10))[0])  # two samples: less noise
        k = max(1, min(4, self.slot))
        ms_insieme, _ = self.prova(t("{n} calls together", n=k), [self._req(corto, 1) for _ in range(k)])
        r = self._req(lungo, 1)
        ms_lungo, esiti = self.prova(t("long reading"), r)
        t_lungo, _ = self._token(esiti[0][1], r)
        nome0 = self.elenco[0][0]
        rc = {**r, "questions": testo_prova.domande(2, self.elenco)}
        rc["questions"] = {k2: v for k2, v in rc["questions"].items() if k2 != nome0}  # same text, another question
        ms_cache, _ = self.prova(t("cache: same text, another question"), rc)
        # fixed cost and reading from the two texts; every extra question from the short text with 10 questions
        lettura = max(0.0, (ms_lungo - ms_corto) / max(1.0, t_lungo - t_corto))  # ms per token
        base = max(0.0, ms_corto - lettura * t_corto)
        domanda = max(0.0, (ms_dieci - ms_corto) / 9)
        eff = min(float(k), k * ms_corto / ms_insieme) if k > 1 and ms_insieme > 0 else 1.0  # noise: never over k
        capienza = self._capienza() if self.contesto else {"ko": None, "ok": None, "prove": 0}
        profilo = {"v": VERSIONE_PROFILO, "modello": self.model, "parallel": self.limiti.get("parallel"),  # it: key
                   "context": self.contesto, "tipo": self.limiti.get("tipo"),
                   "quando": time.strftime("%Y-%m-%d %H:%M:%S"),  # it: key
                   "durata_ms": round((self.orologio() - self.inizio) * 1000, 1), "per_token": round(self.per_token, 3),
                   "sveglia_ms": round(ms_sveglia, 1), "base_ms": round(base, 1),
                   "lettura_ms_1k": round(lettura * 1000, 2), "domanda_ms": round(domanda, 2),  # it: key
                   "parallelo": {"k": k, "efficienza": round(eff, 3), "una_ms": round(ms_corto, 1),  # it: key
                                 "insieme_ms": round(ms_insieme, 1)},
                   "cache": round(ms_cache / ms_lungo, 3) if ms_lungo > 0 else None,
                   "capienza": capienza, "prove": self.prove}
        profilo["verdetto"] = verdetto(profilo)
        return profilo

    def _capienza(self):
        """The longest text that fits in the context with 2 questions in the worst case: right after another long request
        with more questions (measured on span-02 on Oct 26: 6 questions on 25,000 tokens go through after a small request,
        the same 6 on another text right after do not; with just one question in between it stays like that). Every test is
        a pair: two requests with 2 questions on the same length, different texts; it fits if both go through. First almost
        the whole context, then halfway through the interval."""
        lo, hi, ok, ko, prove = 0.30, 0.88, None, None, 0
        frazione = hi
        while prove < MAX_PROVE_CAPIENZA:
            token = int(self.contesto * frazione) - 60
            prove += 1
            esiti = []
            for volta in (t("first##test"), t("second##test")):
                r = self._req(token, 2)
                _, e = self.prova(t("capacity: 2 questions, ~{tok} tokens ({which})", tok=fmt_int(token), which=volta), r,
                                  accetta_pieno=True)
                esiti.append((r, *e[0]))
                if e[0][0] >= 400:
                    break
            if all(status < 400 for _, status, _ in esiti):
                vero, _ = self._token(esiti[-1][2], esiti[-1][0])
                ok = max(ok or 0, round(vero))
                if frazione >= hi:
                    break  # almost the whole context fits even like this: no limit to remember
                lo = frazione
            else:
                r = esiti[-1][0]
                stima = round(len(json.dumps(r["state"], ensure_ascii=False)) / self.per_token)
                ko = stima if ko is None else min(ko, stima)
                hi = frazione
            if hi - lo < 0.05:
                break
            frazione = (lo + hi) / 2
        return {"ko": ko, "ok": ok, "prove": prove}


def misura_profilo(model, limiti, chiama, *, sonda=None, avviso=None, fermato=None, domande=None,
                   orologio=time.monotonic, budget_s=BUDGET_S):
    """The tests of the calibration (see the comment of the module). chiama(req) -> (status, JSON) straight to LM Studio
    (without pieces and without splitting the questions); sonda: attivi(), presi() on the whole LM Studio. Returns the
    profile; Occupato if it stops."""
    return _Prove(model, limiti, chiama, sonda, avviso, fermato, orologio, domande, budget_s).tutte()


# ---------------------------------------------------------------- the cost model
def efficienza(profilo, gruppi):
    """How much `gruppi` calls together yield (1 = like one after the other), from the test with k together."""
    par = (profilo or {}).get("parallelo") or {}
    k, e = par.get("k") or 1, par.get("efficienza") or 1.0
    if gruppi <= 1 or k <= 1:
        return 1.0
    return max(0.5, 1 + (e - 1) * min(gruppi - 1, k - 1) / (k - 1))


def prevedi_ms(profilo, token, domande, gruppi=1):
    """ms expected for `domande` questions on a text of `token` tokens in `gruppi` calls together: every call
    reads the text again, the readings together yield what was measured (efficienza), the fixed cost overlaps."""
    base, lettura = profilo.get("base_ms") or 0.0, (profilo.get("lettura_ms_1k") or 0.0) / 1000
    domanda = profilo.get("domanda_ms") or 0.0  # it: key
    gruppi = max(1, min(int(gruppi), int(domande) or 1))
    return base + gruppi * lettura * token / efficienza(profilo, gruppi) + domanda * math.ceil(domande / gruppi)


def conviene(profilo, token, domande, slot=None):
    """(does splitting pay?, expected gain of the best split, how many groups)."""
    massimo = min(int(domande), int(slot or profilo.get("parallel") or 4))
    if massimo < 2:
        return False, 1.0, 1
    una = prevedi_ms(profilo, token, domande, 1)
    gruppi = min(range(2, massimo + 1), key=lambda g: prevedi_ms(profilo, token, domande, g))
    guadagno = una / max(prevedi_ms(profilo, token, domande, gruppi), 1e-6)
    return guadagno >= 1 + GUADAGNO, guadagno, gruppi


def verdetto(profilo):
    """{"dividere": bool, "motivo"}: on a grid of typical texts and questions, can splitting ever pay?"""
    casi = [(t, n, *conviene(profilo, t, n)) for t, n in GRIGLIA]
    si = [c for c in casi if c[2]]
    migliore = max(casi, key=lambda c: c[3])
    if not si:
        return {"dividere": False, "motivo": t("splitting the questions is not faster on this model (at best {x} times, "
                                               "with {n} questions on {tok} tokens): the modules are not measured",
                                               x=fmt_num(migliore[3], 2), n=migliore[1], tok=fmt_int(migliore[0]))}
    return {"dividere": True, "motivo": t("splitting can be faster (up to {x} times with {n} questions on {tok} tokens): "
                                          "the modules are measured", x=fmt_num(migliore[3], 2), n=migliore[1],
                                          tok=fmt_int(migliore[0]))}


def profilo_valido(profilo, limiti, ora=None):
    """The profile is valid for the model loaded like this (parallel requests and context) and is not too old."""
    if not isinstance(profilo, dict) or profilo.get("v") != VERSIONE_PROFILO or not isinstance(limiti, dict):
        return False
    if profilo.get("parallel") != limiti.get("parallel") or profilo.get("context") != limiti.get("context"):
        return False
    try:
        quando = time.mktime(time.strptime(profilo["quando"], "%Y-%m-%d %H:%M:%S"))  # it: key
    except (KeyError, TypeError, ValueError, OverflowError):
        return False
    return (ora or time.time()) - quando <= GIORNI_VALIDO * 86400


def riassunto_profilo(p):
    """One line for the log."""
    cap = p.get("capienza") or {}
    par = p.get("parallelo") or {}
    testo_cap = (t("several questions together only below ~{tok} tokens of text", tok=fmt_int(cap["ko"])) if cap.get("ko")
                 else t("several questions together up to the context"))
    return t("reading {read} ms per {thousand} tokens, {question} ms per question, {k} together {x} times, cache {cache}, "
             "{capacity}; {verdict} ({time})", read=fmt_num(p.get("lettura_ms_1k") or 0, 1), thousand=fmt_int(1000),
             question=fmt_num(p.get("domanda_ms") or 0, 1), k=par.get("k"),  # it: key
             x=fmt_num(par.get("efficienza") or 1, 2),
             cache=fmt_num(p.get("cache") or 1, 2), capacity=testo_cap, verdict=p["verdetto"]["motivo"],
             time=fmt_ms(p.get("durata_ms")))


# ---------------------------------------------------------------- the profiles on disk
class Profili:
    """taratura.json: {"v": 1, "profili": {model: profile}}; at most MAX profiles (the oldest go away)."""
    MAX = 20

    def __init__(self, percorso):
        self.percorso, self.lock = Path(percorso), threading.Lock()
        self._dati = self._leggi()

    def _leggi(self):
        try:
            dati = json.loads(self.percorso.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        profili = dati.get("profili") if isinstance(dati, dict) else None
        return {m: p for m, p in (profili or {}).items() if isinstance(m, str) and isinstance(p, dict)
                and p.get("v") == VERSIONE_PROFILO}

    def tutti(self):
        with self.lock:
            return json.loads(json.dumps(self._dati))

    def get(self, model):
        with self.lock:
            p = self._dati.get(model)
            return json.loads(json.dumps(p)) if p else None

    def salva(self, profilo):
        with self.lock:
            self._dati[profilo["modello"]] = profilo  # it: key
            if len(self._dati) > self.MAX:
                for m in sorted(self._dati,
                                key=lambda x: self._dati[x].get("quando") or "")[:len(self._dati) - self.MAX]:  # it: key
                    del self._dati[m]
            testo = json.dumps({"v": VERSIONE_PROFILO, "profili": self._dati}, ensure_ascii=False, indent=1)
            self.percorso.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.percorso.with_suffix(".tmp")
            tmp.write_text(testo, encoding="utf-8")
            os.replace(tmp, self.percorso)


def da_tarare(caricati, profili, rimandati, ora):
    """The first loaded decision model without a valid profile and not postponed (after a stopped or failed attempt).
    caricati {model: limits}; profili {model: profile}; rimandati {model: until when (epoch)}."""
    for model, limiti in sorted((caricati or {}).items()):
        if rimandati.get(model, 0) > ora:
            continue
        if not profilo_valido(profili.get(model), limiti, ora):
            return model
    return None


# ---------------------------------------------------------------- the service: by hand (Calibrate now) and on its own
class _Sonda:
    def __init__(self, carico):
        self.carico = carico

    def attivi(self):
        return self.carico()[0]

    def presi(self):
        return self.carico()[1]


class Taratore:
    """Calibrates on request (tara) and on its own (avvia): when a loaded decision model does not have a valid profile and
    LM Studio has been idle for LIBERO_S seconds (no evaluation on any model, no speed measurement running). A
    calibration that was stopped (a real request arrives) or failed is made again after RIMANDA_S. One measurement at a time
    on the whole PC (registro.inizia, like the speed of the modules: the GPU is one).
    ambiente (for avvia): {"chiama": req -> (status, JSON), "caricati": () -> {model: limits}, "carico": () ->
    (running evaluations, places taken since the start), "attiva": () -> bool, "domande": () -> [(name, question)] | None}.
    su_profilo(profilo): after every successful calibration (the program passes the capacity to capienza.py)."""

    LIBERO_S, GIRO_S, RIMANDA_S = 20, 10, 600

    def __init__(self, profili, *, registro, log=lambda testo: None, su_profilo=None, orologio=time.monotonic,
                 ora=time.time):
        self.profili, self.registro, self.log, self.su_profilo = profili, registro, log, su_profilo
        self.orologio, self.ora = orologio, ora
        self.rimandati, self.applicati = {}, set()
        self.stato = {"in_corso": None, "ultimo": None, "errore": None}  # it: key
        self._lock = threading.Lock()
        self._filo, self._stop = None, threading.Event()
        self.ambiente = None
        self._presi, self._lavoro = None, orologio()

    def profilo(self, model, limiti):
        """The profile of the model if it is valid for the way it is loaded now, otherwise None."""
        p = self.profili.get(model)
        return p if profilo_valido(p, limiti, self.ora()) else None

    def tara(self, model, limiti, chiama, carico, avviso=None, fermato=None, attesa=0, domande=None):
        """The tests (misura_profilo), then the saved profile. Occupato if it is not possible or it stops."""
        if not self.registro.inizia(model, attesa=attesa):
            motivo = t("another measurement is running on the PC: try again shortly")
            with self._lock:
                self.stato["errore"] = {"modello": model, "motivo": motivo, "stop": "occupato",  # it: key
                                        "quando": time.strftime("%Y-%m-%d %H:%M:%S")}  # it: key
            raise Occupato("occupato", motivo)
        with self._lock:
            self.stato["in_corso"] = model
        try:
            p = misura_profilo(model, limiti, chiama, sonda=_Sonda(carico), avviso=avviso, fermato=fermato,
                               domande=domande, orologio=self.orologio)
            self.profili.salva(p)
            self.rimandati.pop(model, None)
            with self._lock:
                self.stato.update(ultimo={"modello": model, "quando": p["quando"]}, errore=None)  # it: key
            registra(self.log, N_("[public] calibration of {model}: {what}"), model=model, what=riassunto_profilo(p))
            if self.su_profilo:
                self.su_profilo(p)
            return p
        except Occupato as exc:
            with self._lock:
                self.stato["errore"] = {"modello": model, "motivo": exc.motivo, "stop": exc.stop,  # it: key
                                        "quando": time.strftime("%Y-%m-%d %H:%M:%S")}  # it: key
            raise
        finally:
            with self._lock:
                self.stato["in_corso"] = None
            self.registro.fine(model)

    # ------------------------------------------------------------ on its own
    def avvia(self, ambiente):
        """The automatic calibration, once per process (the calls after the first only update the environment)."""
        self.ambiente = ambiente
        if self._filo is None:
            self._filo = threading.Thread(target=self._ciclo, daemon=True, name="taratura")
            self._filo.start()

    def ferma(self):
        self._stop.set()

    def _ciclo(self):
        while not self._stop.wait(self.GIRO_S):
            try:
                self.giro()
            except Exception as exc:  # noqa: BLE001 - the automatic calibration must never stop the program
                self.log(t("[public] automatic calibration: {e}", e=exc))

    def libero(self):
        """True if LM Studio has been idle for LIBERO_S seconds (it updates the last work seen)."""
        attivi, presi = self.ambiente["carico"]()
        adesso = self.orologio()
        if attivi or presi != self._presi:
            self._presi, self._lavoro = presi, adesso
            return False
        return adesso - self._lavoro >= self.LIBERO_S and not self.registro.in_corso()

    def giro(self):
        """A check: if there is a model to calibrate and LM Studio is idle, it calibrates it. Returns the model or None."""
        a = self.ambiente
        if not a or not a["attiva"]() or not self.libero():
            return None
        caricati = a["caricati"]() or {}
        model = da_tarare(caricati, self.profili.tutti(), self.rimandati, self.ora())
        if not model:
            return None
        self.log(t("[public] calibration of {model}: LM Studio idle, measuring the cost profile", model=model))
        domande = a.get("domande")() if a.get("domande") else None  # it: key
        try:
            self.tara(model, caricati[model], a["chiama"], a["carico"], fermato=self._stop.is_set, domande=domande)
        except Occupato as exc:
            self.rimandati[model] = self.ora() + self.RIMANDA_S
            self.log(t("[public] calibration of {model} postponed by {n} minutes: {why}", model=model,
                       n=self.RIMANDA_S // 60, why=exc.motivo))
            return None
        except Exception:  # for example taratura.json that cannot be written: without a pause it was made again every 30 s
            self.rimandati[model] = self.ora() + self.RIMANDA_S
            raise
        finally:
            self._presi = None  # the tests took places: the count starts again from now
        return model
