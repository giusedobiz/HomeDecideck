"""The "Shorter prompt" service: accorcia and applica, as generators of events (one JSON line per event, like
Optimize now). Everything that touches LM Studio, the cloud, the LLM and the stores comes from outside (it can be tested
without the program):
    chiama(req) -> (status, JSON)          the System One evaluation of the program (_systemone: adaptive limit,
                                           pieces, capacity, usage, cloud), direct: no speed measurement
    genera(request) -> {"testo", "token", "model", "meta"}   the LLM block of the program (_generate); ValueError
    costruisci(node, values) -> request    llm_build of the program
    prepara(module, variables) -> (state, System One questions)   fill_template + to_systemone
    limiti(model) -> {"parallel", "context"} | None; profilo(model, limiti) -> profile of the calibration | None
    registro (ottimizza.REGISTRO: one measurement at a time on the GPU); cloud(model) -> bool; log(text); storico(entry)
    flusso_system(name) -> flow | None; flussi_area() -> flows of the area; csv_dir; cfg() -> dict
    caricati_llm() -> [id]; consentito(model) -> bool; chiave_cloud() -> bool; copie(module) -> [areas] (optional)

A run of accorcia (events start, esempi, riferimento, copertura, proposte, scartata, blocco, prova, finale, done|error):
examples -> reference (the USER's text twice: noise and tolerance; if the module is already shortened it is the text of
prompt_originale with the edits made by hand, so the shifts do not add up from one run to the next) -> examples aimed at
the answers that do not come out -> proposals of the LLM (constraints of the code, then the whole module normalized as when
saving) -> check in blocks (instructions and yes/no from forte to leggera, text of the input in a race, descriptions
last, single elements, one round of feedback to the LLM; a text already rejected through its own fault is not retried) ->
double final check -> gains.
The check uses the requested decision model (usually the one the module runs with: modello_modulo); if it is another one the
report says so and nothing is applied, neither on its own nor with Apply. In the cloud the CSVs in csv/ are not used (they
belong to all the modules and all the areas), unless csv_cloud: true is asked for on purpose, and never in the automatic
mode. The automatic mode applies only with the final check on at least ESEMPI_MIN examples.
Noise per question: a question that the model does not repeat the same (over RUMORE_MAX) is not shortened but stays
watched; with a noisy local model every evaluation becomes the mean of RIPETI_LOCALE calls, the reference
(measured once and compared with everything) up to RIPETI_RIFERIMENTO, and the examples that failed by little are evaluated
again (verifica.giudica): with 0.03 of error per call, without it, out of 7 harmless changes 0.1 were left on average; with a
model that keeps the prompt in its cache (calibration) one evaluation at a time, always in the same order. In the cloud the
tokens before and after are measured cold (FREDDI examples, a salt per request): Inception's prompt cache counts less the
texts already seen and the check sends the same ones several times (on Oct 27 the report said −465 tokens, cold they were −306).
Limits: TEMPO_MAX_S per run, in the cloud a budget of tokens (the final check is kept aside from the start); on the
PC the run takes the registry; one run at a time per module (CORSE, also in the cloud). In the background in the cloud
fewer calls together and a pace of tokens per minute. Stop or page closed: it ends without saving anything. The texts of the
proposals and the values of the examples are only in the report in memory (RAPPORTI) and in the events, never in the log nor
in the history."""
import json
import queue
import threading
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import lingua
import sistema
from lingua import N_, carry, t

from . import elementi as E
from . import esempi as X
from .deriva import Deriva
from . import guadagni as G
from . import llm
from . import originale as O
from . import prompt as P
from . import proposte as PR
from . import soglie as S
from . import verifica as V
from . import vincoli
from ottimizza.diario import registra
from ottimizza.divisioni import fmt_num
from ottimizza.esecuzione import sala

__all__ = ["TEMPO_MAX_S", "RAPPORTO_TTL_S", "ATTESA_OCCUPATO_S", "INSIEME_CLOUD", "INSIEME_CLOUD_SOTTOFONDO",
           "TOKEN_MINUTO_SOTTOFONDO", "BUDGET_TOKEN", "PREZZI", "CAMBIATO", "GIA_IN_CORSO", "Rapporti", "RAPPORTI",
           "Corse", "CORSE", "Accorciatore"]

TEMPO_MAX_S = 600
RAPPORTO_TTL_S = 3600
ATTESA_OCCUPATO_S = 15
INSIEME_CLOUD = 16
BUDGET_TOKEN = 1_000_000          # in the cloud: the free limit of one minute on Inception
PREZZI = {"inception": 0.02}      # $ per million input tokens
MODIFICHE_MAX = 150               # entries in the table of the report
GARE_INSIEME = 4                  # single elements tried together
RIPETI_LOCALE = 4                 # noisy local model: every evaluation is the mean of this many calls
RIPETI_RIFERIMENTO = (1, 4, 8, 16)  # and the reference (twice as many), until the noise drops below RUMORE_MAX
RIPROVE_LOCALE = 2                # doubtful examples evaluated again: calls doubled at most twice
FREDDI = 3                        # in the cloud: examples of the cold measurement of the tokens, before and after
CACHE_UNA_ALLA_VOLTA = 0.5        # cache of the calibration profile below this: one evaluation at a time
INSIEME_CLOUD_SOTTOFONDO = 4      # automatic mode in the cloud: calls together over the whole run
TOKEN_MINUTO_SOTTOFONDO = BUDGET_TOKEN // 2  # and tokens per minute: half of Inception's free limit
CAMBIATO = N_("the module has changed or the report has expired: run Shorten prompt again")
INTERROTTO = N_("shortening interrupted: nothing was saved")
GIA_IN_CORSO = N_("Shorten prompt is already running on this module: wait for it to finish")
CSV_CLOUD = N_("in the cloud the CSVs saved on the PC (csv/) are not used: they belong to all the modules and all the "
               "areas. Examples come from the values of Evaluate and from the CSV loaded in the page (from the API also "
               "csv_cloud: true)")
NUDO = ("prompt_originale", "ottimizzazione", "prompt_ripristinato")  # keys that do not count for the check


def _ora_testo(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(epoch))


def _num(x, cifre=2):
    return fmt_num(x, cifre)


class Rapporti:
    """The reports in memory for "Apply": {(area, module): entry}, they expire after RAPPORTO_TTL_S."""

    def __init__(self, orologio=time.monotonic):
        self.orologio, self._d, self._lock = orologio, {}, threading.Lock()

    def metti(self, chiave, voce):
        with self._lock:
            ora = self.orologio()
            for k in [k for k, v in self._d.items() if v["scadenza"] < ora]:
                del self._d[k]
            self._d[chiave] = {**voce, "scadenza": ora + RAPPORTO_TTL_S}

    def prendi(self, chiave, rid):
        with self._lock:
            v = self._d.get(chiave)
            if not v or v["scadenza"] < self.orologio() or (rid is not None and v["rapporto"].get("id") != rid):
                return None
            return v

    def togli(self, chiave):
        with self._lock:
            self._d.pop(chiave, None)

    def azzera(self):
        with self._lock:
            self._d.clear()


RAPPORTI = Rapporti()


class Corse:
    """The runs in progress, one per (area, module), also in the cloud (on the PC there is the registry too): the second one
    gets GIA_IN_CORSO at once, without spending calls. A background run (automatic mode) steps aside as soon as real work
    arrives: whoever comes from the page or from the API waits up to ATTESA_OCCUPATO_S for it to finish."""

    def __init__(self):
        self._d, self._cond = {}, threading.Condition()

    def prendi(self, chiave, sottofondo=False, attesa=None):
        with self._cond:
            if self._d.get(chiave) is True and not sottofondo:
                self._cond.wait_for(lambda: chiave not in self._d, ATTESA_OCCUPATO_S if attesa is None else attesa)
            if chiave in self._d:
                return False
            self._d[chiave] = bool(sottofondo)
            return True

    def lascia(self, chiave):
        with self._cond:
            self._d.pop(chiave, None)
            self._cond.notify_all()


CORSE = Corse()


def _nudo(template):
    return {k: v for k, v in template.items() if k not in NUDO}


def _errore(messaggio, rapporto=None):
    ev = {"event": "error", "message": messaggio}
    if rapporto is not None:
        ev["rapporto"] = rapporto
    return ev


def _freddi(chiama, req_di, prima, dopo, esempi, indici, n=FREDDI):
    """Cold tokens in the cloud of the module before and after, on the same examples: every request with its own salt at the
    top of the state (ottimizza.esecuzione.sala), so none finds the prompt in the cache. (mean before, mean after, calls,
    tokens) or None if a call fails."""
    marca = uuid.uuid4().hex[:4]
    pp, dd, chiamate, token = [], [], 0, 0
    for k, i in enumerate(list(indici)[:n]):
        for modulo, lista, lettera in ((prima, pp, "a"), (dopo, dd, "b")):
            try:
                status, r = chiama(sala(req_di(modulo, esempi[i]), f"{marca}{lettera}{k}"))
            except Exception:  # noqa: BLE001 - a failed measurement: back to the estimate
                return None
            chiamate += 1
            usage = r.get("usage") if isinstance(r, dict) else None
            tok = usage.get("input_tokens") if isinstance(usage, dict) else None
            if status >= 400 or not isinstance(tok, (int, float)) or isinstance(tok, bool):
                return None
            token += int(tok)
            lista.append(tok)
    if not pp:
        return None
    return G.media(pp), G.media(dd), chiamate, token


def _voce_modifica(p):
    """A row of the table of the report (without the internal fields)."""
    return {"id": p["id"], "unita": p["unita"], "livello": p.get("livello"),
            "parti": [{k: x.get(k) for k in ("dove", "elemento", "parte", "prima", "dopo",  # it: stored value
                                             "diff")} for x in p["parti"]],
            "token_tolti": p.get("token_stimati"), "diff": p.get("diff"), "esempi": p.get("esempi"),
            "esito": p.get("esito") or "non_provata", "motivo": p.get("motivo") or "",
            "scelta": p.get("esito") == "accettata"}  # it: key


class _Corsa:
    """A run of accorcia: the state shared among the phases."""

    def __init__(self, acc, template, store, area, opz, ferma, avviso):
        self.acc, self.t, self.store, self.area, self.opz = acc, template, store, area, opz
        self.ferma, self._avviso = ferma, avviso
        self.nome, self.nomi = template["name"], [q["name"] for q in template["questions"]]
        self.t0 = acc.orologio()
        self.cfg = acc.cfg() or {}
        self.model = opz.get("model")
        self.cloud = bool(self.model and acc.cloud(self.model))
        self.immagini = [i for i in opz.get("immagini") or [] if isinstance(i, str)]  # it: key
        self.senza_caricare = bool(opz.get("senza_caricare"))  # it: key
        self.sottofondo = bool(opz.get("sottofondo"))  # the automatic mode of the program (Automatico)
        self.t_nudo = _nudo(template)
        # the reference is the user's text: if the module is already shortened, the one of prompt_originale (with the edits
        # made by hand); then the tokens "before" of the gains are measured apart on the current module
        self.base = O.dell_utente(template)
        self.base_diverso = O.firma(self.base) != O.firma(template)
        self.modulo_gira = None  # the decision model the module runs with (`modello_modulo`), if known
        self.respinti = set()  # (unit, texts) already rejected through their own fault: not tried again
        self.note, self.provate, self.accettate, self.scartate = [], [], [], []
        self.token_llm, self.extra = 0, {"chiamate": 0, "token": 0}
        self.nuovo_id = PR.ids()
        self.limiti = self.llm_id = self.val = self.finale = self.misura = None
        self.fatte, self.totale = 0, 0
        self.esempi, self.ricerca, self.riserva, self.creati, self.dopo = [], [], [], 0, {}
        self.saltate = set()
        self.rumore_q, self.sorvegliate = {}, set()  # noise per question; questions that are too noisy (not shortened)
        self.ripeti_rif, self.deriva = 1, Deriva(self.nomi)  # calls of every evaluation of the reference; average shift
        self.una_alla_volta = False  # model with a prompt cache: never two evaluations together, not even among races

    # ------------------------------------------------------------ helpers
    def avviso(self, ev):
        if ev.get("event") in ("blocco", "prova"):  # it: stored value
            ev = {**ev, "fatte": self.fatte, "totale": max(self.totale, self.fatte)}
        self._avviso(ev)

    def limite(self):
        return self.acc.orologio() - self.t0 > TEMPO_MAX_S or self.val.budget.finito()

    def genera(self, req):
        if self.senza_caricare and not self.acc.cloud(self.llm_id) and self.llm_id not in self.acc.caricati_llm():
            raise ValueError(t("the LLM {llm} is no longer loaded (the automatic mode does not load models)",
                               llm=self.llm_id))
        return self.acc.genera(req)

    def req_di(self, modulo, esempio):
        state, domande = self.acc.prepara(modulo, esempio["variabili"])
        req = {"model": self.model, "state": state if state is not None else "", "questions": domande}
        if self.immagini:
            req["images"] = list(self.immagini)
        return req

    def _insieme(self, lavori):
        """Several evaluations of the examples [(module, indexes)]: in the cloud together (less time), on the PC one after
        the other (the second one warm: on span-02 the cache of the text, and the slots stay for the real evaluations)."""
        if not self.cloud:
            return [self.val.tutti(m, self.esempi, idx) for m, idx in lavori]
        with ThreadPoolExecutor(len(lavori)) as pool:
            futuri = [pool.submit(carry(self.val.tutti), m, self.esempi, idx) for m, idx in lavori]
            return [f.result() for f in futuri]

    def _due(self, modulo, indici, ripeti=None):
        """Two evaluations of the same examples, each the mean of `ripeti` calls (None = as many as the evaluator makes)."""
        prima = self.val.ripeti
        self.val.ripeti = ripeti or prima
        try:
            a, b = self._insieme([(modulo, indici), (modulo, indici)])
        finally:
            self.val.ripeti = prima
        return a, b

    def _riferisci(self, i, a, b):
        """The reference of an example is the mean of its two evaluations (more precise than one of the two, already there)."""
        media = V.media_risposte([a["risposte"], b["risposte"]])  # it: key
        self.deriva.aggiungi(i, media, a["risposte"], b["risposte"], a.get("volte") or 1)  # it: key
        return media

    def costruisci(self, proposte_):
        """The module with the proposals, normalized as when saving (TemplateStore.validate): what is checked is exactly
        what would be saved (a description equal to the value, for example, would be removed by the program)."""
        nuovo = self.acc.normalizza(E.applica(self.t_nudo, {tuple(p["dove"]): p["dopo"] for a in proposte_  # it: key
                                                            for p in a["parti"]}))
        motivo = vincoli.controlla_modulo(self.t_nudo, nuovo)
        if motivo:  # it does not happen: every variant is already checked on its own (_filtra)
            raise ValueError(t("change refused: {why}", why=motivo))
        return nuovo

    def _motivo_modulo(self, cambi):
        """Why the module with these changes (normalized as when saving) is not good, or None."""
        try:
            nuovo = self.acc.normalizza(E.applica(self.t_nudo, cambi))
        except ValueError as exc:
            return str(exc)[:200]
        return vincoli.controlla_modulo(self.t_nudo, nuovo)

    def _filtra(self, per_el, scartate):
        """The variants that, put in the whole module, change its structure or make a text disappear go among the
        dropped ones (outcome vincoli) before a call is spent."""
        per_id = {e["id"]: e for e in self.els}
        for eid in list(per_el):
            e = per_id.get(eid)
            for livello, testo in list((per_el[eid] or {}).items()) if e else []:
                motivo = self._motivo_modulo({tuple(e["dove"]): testo})
                if motivo:
                    del per_el[eid][livello]
                    scartate.append({"id": f"{eid}/{livello}", "elemento": eid, "unita": E.unita_di(e),
                                     "livello": livello, "testo": testo, "motivo": motivo})  # it: key
            if not e or not per_el[eid]:
                del per_el[eid]
        return per_el, scartate

    @staticmethod
    def _chiave(p):
        return p["unita"], tuple((x["elemento"], x["dopo"]) for x in p["parti"])  # it: key

    def _nuove(self, props):
        """Without the proposals with the same texts as one already rejected through its own fault (a level without variants
        that falls back on the next one, the text of the input alone, the LLM proposing a dropped version again)."""
        return [p for p in props if self._chiave(p) not in self.respinti]

    def cambiati(self):
        return {p["elemento"] for a in self.accettate for p in a["parti"]}

    def unita_accettate(self):
        return {a["unita"] for a in self.accettate}

    # ------------------------------------------------------------ the run
    def avvia(self):
        """The final event (done or error); the others go to avviso."""
        acc, t = self.acc, self.t
        if sistema.is_locked(self.area):
            return _errore(lingua.t(sistema.MESSAGE))
        if not self.model:
            return _errore(lingua.t("no decision model to check with"))
        if not self.cloud:
            self.limiti = acc.limiti(self.model)
            if self.limiti is None:
                return _errore(lingua.t("the model is not loaded in LM Studio"))
        self.llm_id, _, perche = llm.scegli(self.cfg, self.opz.get("modello_llm"), acc.caricati_llm(),  # it: key
                                            acc.consentito, acc.chiave_cloud(), acc.cloud, self.senza_caricare)
        self.modulo_gira = acc.gira(t)
        self.els = E.estrai(t)
        valuta = X.dalla_pagina(t, self.opz.get("variabili"))
        stato = None
        if valuta or not t.get("variables"):
            try:
                stato = acc.prepara(t, valuta[0]["variabili"] if valuta else {})[0]
            except ValueError:
                stato = None
        self.pot = G.potenziale(t, G.stima_chiamata(t, stato) if stato is not None else None)
        self.rapporto = {"id": "r-" + uuid.uuid4().hex[:8], "modulo": self.nome, "area": self.area,  # it: key
                         "quando": _ora_testo(acc.ora()), "modello": self.model, "modello_llm": self.llm_id,  # it: key
                         "modello_modulo": self.modulo_gira, "cloud": self.cloud, "firma_prima": O.firma(t),  # it: key
                         "potenziale": self.pot,
                         "avvisi": E.avvisi(t), "note": self.note, "modifiche": [], "totali": None, "finale": None}
        self.avviso({"event": "start", "modulo": self.nome, "modello": self.model, "modello_llm": self.llm_id,  # it: key
                     "potenziale": {"token": self.pot["token"], "percento": self.pot["percento"]},
                     "elementi": len(self.els)})
        if not self.els:
            self.note.append(lingua.t("nothing to shorten: no text is long enough (instructions, yes/no, descriptions or "
                                      "text of the input)"))
            return {"event": "done", "rapporto": self.rapporto, "applicato": False, "modulo": None}  # it: key
        if not G.ripaga(self.pot) and not self.opz.get("forza"):
            self.note.append(lingua.t("nothing to shorten that would pay for the check (estimate −{n} tokens, {pct}%): it "
                                      "can be forced", n=self.pot["token"], pct=_num(self.pot["percento"], 1)))
            return {"event": "done", "rapporto": self.rapporto, "applicato": False, "modulo": None}  # it: key
        if not self.llm_id:
            return _errore(perche, self.rapporto)
        if self.cloud:
            return self._corri()
        if not acc.registro.inizia(self.model, attesa=ATTESA_OCCUPATO_S):
            return _errore(lingua.t("the model is busy with other measurements (Optimize now, the calibration or another "
                                    "shortening): try again when they are done"), self.rapporto)
        try:
            return self._corri()
        finally:
            acc.registro.fine(self.model)

    def _corri(self):
        piano = self.cloud and self.sottofondo  # in the background in the cloud: cap on calls and pace of tokens per minute
        if self.cloud:
            insieme = INSIEME_CLOUD_SOTTOFONDO if piano else INSIEME_CLOUD
        else:
            insieme = max(1, min(int((self.limiti or {}).get("parallel") or 4), 32))
            prof = self.acc.profilo(self.model, self.limiti)
            cache = (prof or {}).get("cache")
            if isinstance(cache, (int, float)) and not isinstance(cache, bool) and cache <= CACHE_UNA_ALLA_VOLTA:
                insieme = 1  # span-02: reference and tests from the same state of the cache (measured on Oct 27)
                self.una_alla_volta = True
                self.note.append(t("the model keeps the prompt in its cache (calibration): one evaluation at a time, always "
                                   "in the same order, so the reference and the tests start from the same state"))
        budget = V.Budget(int(self.cfg.get("accorcia_budget_token") or BUDGET_TOKEN) if self.cloud else None)
        self.val = V.Valutatore(self.acc.chiama, self.req_di, insieme, self.ferma, budget, self.acc.orologio,
                                tetto=insieme if piano else None, ritmo=V.Ritmo(TOKEN_MINUTO_SOTTOFONDO) if piano else None)
        fine = self._esempi()
        if fine:
            return fine
        fine = self._riferimento()
        if fine:
            return fine
        self._copertura()
        fine = self._proposte()
        if fine:
            return fine
        self._verifica()
        return self._chiudi()

    # ------------------------------------------------------------ examples
    def _crea_esempi(self, quanti, manc=()):
        """Examples written by the LLM (System flow "esempi_prova"), always with a note if they are missing. Only an answer
        with the "esempi" list is valid: unreadable -> again (PR.TEMPERATURE: the flow's one, 0, a little); cut -> the
        examples written whole before the cut."""
        nodo, _ = P.nodo_per(self.acc.flusso_system(P.FLUSSO_ESEMPI), P.FLUSSO_ESEMPI)
        valori = X.valori_prompt(self.t, quanti, manc)
        tagliati = []
        for temperatura in PR.TEMPERATURE:
            try:
                r = self.genera(P.richiesta(nodo, valori, self.llm_id, self.acc.costruisci, None, temperatura))
            except ValueError as exc:
                if tagliati:
                    break
                self.note.append(t("examples of the LLM not written: {e}", e=str(exc)[:200]))
                return []
            self.token_llm += int((r.get("meta") or {}).get("tokens_in") or 0) + int(r.get("token") or 0)
            dati = P.leggi_json(r.get("testo"))  # it: key
            if isinstance(dati, dict) and isinstance(dati.get("esempi"), list):
                esempi = X.da_llm(dati, self.t)
                if dati["esempi"] and not esempi:
                    self.note.append(t("examples of the LLM without all the variables of the module: none used"))
                return esempi[:max(quanti, 0)]
            parte = X.da_llm(P.leggi_tagliato(r.get("testo")) or {}, self.t)  # it: key
            if len(parte) > len(tagliati):
                tagliati = parte
        if tagliati:
            self.note.append(t("examples of the LLM: answer cut, used the {n} written whole", n=len(tagliati)))
        else:
            self.note.append(t("examples of the LLM not readable (the answer is not JSON or it is cut)"))
        return tagliati[:max(quanti, 0)]

    def _csv_si(self):
        """The CSVs in csv/ are used on the PC; in the cloud only with csv_cloud: true asked on purpose, never automatically."""
        return not self.cloud or (self.opz.get("csv_cloud") is True and not self.opz.get("auto"))

    def _esempi(self):
        t, opz = self.t, self.opz
        if not t.get("variables"):
            veri = [{"variabili": {}, "fonte": "fisso"}]
            n = 1
            self.note.append(lingua.t("the module has no variables: only one example, the input is always that"))
        else:
            n = X.quanti(t)
            if opz.get("max_esempi"):
                n = max(1, min(n, int(opz["max_esempi"])))
            veri = X.dalla_pagina(t, opz.get("variabili")) + X.dal_corpo(t, opz.get("righe"))  # it: key
            # from the CSVs only the rows that are needed, with a margin for duplicates: search plus those of the final check
            resta = 2 * (n + (n if self.cloud else X.ESEMPI_FINALE_MAX)) - len(veri)
            if not self._csv_si():
                self.note.append(lingua.t(CSV_CLOUD))
            elif resta > 0:
                veri += X.da_csv(t, self.acc.csv_dir, resta)
            # the rows of the CSV are counted before removing the duplicates: the saving applies to all of them
            self.righe_csv = max(Counter(e["fonte"] for e in veri if e["fonte"].startswith("csv/")).values(), default=0)
            veri = X.unici(veri)
        self.fonti_veri = Counter(e["fonte"] for e in veri)
        creati = []
        if t.get("variables") and len(veri) < min(X.ESEMPI_MIN, n):
            creati = self._crea_esempi(n - len(veri))
        tutti = X.con_creati(veri, creati)  # the real ones are already unique: the comparisons are not made again
        scelti, resto = X.scegli(tutti, n)
        riserva_max = len(scelti) if self.cloud else max(0, X.ESEMPI_FINALE_MAX - len(scelti))
        riserva = resto[:riserva_max]
        if not scelti:
            return _errore(lingua.t("no example for the check: evaluate the module in the page, load a CSV with its "
                                    "variables or choose an LLM to write them"), self.rapporto)
        self.esempi = scelti + riserva
        self.ricerca = list(range(len(scelti)))
        self.ricerca_tutti = list(self.ricerca)
        self.riserva = list(range(len(scelti), len(self.esempi)))
        self.creati = sum(1 for e in self.esempi if not X.vero(e))
        fonti = sorted({e["fonte"] for e in self.esempi})
        self.avviso({"event": "esempi", "veri": len(self.esempi) - self.creati, "creati": self.creati,
                     "totale": len(scelti), "riserva": len(riserva), "fonti": fonti})
        return None

    # ------------------------------------------------------------ reference
    def _riferimento(self):
        self.soglie = S.dei_flussi(self.acc.flussi_area() or [], self.nome)
        t0 = self.acc.orologio()
        lavori = [(self.base, self.ricerca), (self.base, self.ricerca)]
        if self.base_diverso:  # the module already shortened once: its tokens for the gains
            lavori.append((self.t, self.ricerca))
        ris = self._insieme(lavori)
        a, b = ris[0], ris[1]
        ms = (self.acc.orologio() - t0) * 1000 / (1 if self.cloud else len(lavori))
        validi = [i for i in self.ricerca if a.get(i) and b.get(i)]
        if not validi:
            errore = (self.val.errori or [t("no answer")])[0]
            return _errore(t("the decision model did not answer on the examples: {e}", e=errore), self.rapporto)
        if len(validi) < len(self.ricerca):
            self.note.append(t("examples removed because the decision model gave an error: {n}",
                               n=len(self.ricerca) - len(validi)))
        self.ricerca = validi
        adesso = ris[2] if self.base_diverso else a
        self.prima = {i: adesso[i] for i in validi if adesso.get(i)}  # the current module: tokens before of the gains

        def rumori():
            return V.rumori({i: a[i]["risposte"] for i in validi}, {i: b[i]["risposte"] for i in validi},  # it: key
                            self.nomi, self.soglie)
        per, self.instabili = rumori()
        if not self.cloud and any(r > V.RUMORE_MAX for r in per.values()):
            # noisy local model (d1-3b ±0.05-0.16 on Oct 27): every evaluation becomes the mean of RIPETI_LOCALE
            # calls; the reference adds more until it is enough (those already made stay in the mean). Not in the cloud (it
            # costs tokens): the noisy questions are watched
            visto = max(per.values())
            for volte in RIPETI_RIFERIMENTO[1:]:
                a2, b2 = self._due(self.base, validi, volte - self.ripeti_rif)
                a, b = {i: V.fondi(a[i], a2.get(i)) for i in validi}, {i: V.fondi(b[i], b2.get(i)) for i in validi}
                self.ripeti_rif = volte
                per, self.instabili = rumori()
                if all(r <= V.RUMORE_MAX for r in per.values()):
                    break
            self.val.ripeti = min(RIPETI_LOCALE, self.ripeti_rif)
            self.note.append(t("the model does not repeat the same answers (±{d}): every evaluation is the mean of {n} calls",
                               d=_num(visto), n=self.val.ripeti)
                             + (t(", those of the starting text of {n}", n=self.ripeti_rif)
                                if self.ripeti_rif > self.val.ripeti else "") + t(" (slower, more precise)"))
            if self.base_diverso:  # the current module too, with the precision of the tests
                self.prima = {i: V.fondi(self.prima[i], r) for i, r in
                              self.val.tutti(self.t, self.esempi, list(self.prima)).items()}
        self.val.riprove = 0 if self.cloud or self.una_alla_volta else RIPROVE_LOCALE
        self.rif = {i: self._riferisci(i, a[i], b[i]) for i in validi}  # the answers of the user's text
        self.rumore_q = per
        self.sorvegliate = {q for q, r in per.items() if r > V.RUMORE_MAX}
        self._aggiorna_tolleranze()
        self.avviso({"event": "riferimento", "esempi": len(validi), "ms": round(ms, 1), "rumore": round(self.rumore, 4),
                     "tolleranza": self.rapporto["tolleranza"], "sorvegliate": sorted(self.sorvegliate),
                     "ripeti": self.val.ripeti})
        if len(self.sorvegliate) == len(self.nomi):
            return _errore(t("the model does not always give the same answers (±{d}) on any question: the accuracy cannot "
                             "be checked", d=_num(max(per.values()))), self.rapporto)
        if self.sorvegliate:
            self.note.append(t("questions that the model does not repeat the same (over ±{max}): {list}. Their texts are "
                               "not shortened; the check is that their answers do not shift more than they do on their own",
                               max=_num(V.RUMORE_MAX),
                               list=", ".join(f"{q} ±{_num(per[q])}" for q in self.nomi if q in self.sorvegliate)))
            self.els = [e for e in self.els if e.get("domanda") not in self.sorvegliate]  # it: key
            if not self.els:
                self.note.append(t("nothing to shorten: only texts of questions that the model does not repeat are left"))
                return {"event": "done", "rapporto": self._rapporto_finale(), "applicato": False,
                        "modulo": None}  # it: key
        if self.base_diverso:
            self.note.append(t("reference: the user's text (the saved original, with the edits made by hand), not the "
                               "module already shortened: the tolerance always applies to that one"))
            c = V.confronta(self.rif, {i: p["risposte"] for i, p in self.prima.items()}, self.nomi, self.tol,  # it: key
                            self.soglie, self.instabili)
            if c["esito"] != "accettata":
                self.note.append(t("the current module already gives answers different from the user's text ({why}): the "
                                   "new changes do not pass", why=c["motivo"]))
        # cost of the final check kept aside from the start: two passes on all the examples plus the reference
        # of the reserve examples
        per_chiamata = self.val.token / max(self.val.chiamate, 1)
        self.val.budget.riserva = int(per_chiamata * (2 * len(self.esempi) + len(self.riserva)))
        return None

    def _aggiorna_tolleranze(self):
        """Tolerances per question from the noise per question; in the report noise and tolerance of the checked questions (the
        largest) and the detail per question."""
        self.tol = V.tolleranze(self.rumore_q, self.sorvegliate, (self.ripeti_rif / self.val.ripeti) ** 0.5)
        verificate = [q for q in self.nomi if q not in self.sorvegliate]
        self.rumore = max((self.rumore_q.get(q, 0.0) for q in verificate), default=0.0)
        self.rapporto.update(
            rumore=round(self.rumore, 4),
            tolleranza=round(max((self.tol[q] for q in verificate), default=V.TOLLERANZA_MAX), 4),
            ripeti=self.val.ripeti,
            per_domanda={q: {"rumore": round(self.rumore_q.get(q, 0.0), 4), "tolleranza": round(self.tol.get(q, 0.0), 4),
                             "sorvegliata": q in self.sorvegliate} for q in self.nomi})

    def _copertura(self):
        t = self.t
        cop = X.copertura(t, list(self.rif.values()))
        manc = X.mancanti(t, cop)
        aggiunti = 0
        if manc and t.get("variables") and self.llm_id and not self.limite():
            nuovi = self._crea_esempi(X.MIRATI_MAX, manc)
            gia = {json.dumps(e["variabili"], sort_keys=True) for e in self.esempi}
            nuovi = [e for e in nuovi if json.dumps(e["variabili"], sort_keys=True) not in gia]
            if nuovi:
                inizio = len(self.esempi)
                self.esempi += nuovi
                idx = list(range(inizio, len(self.esempi)))
                a, b = self._due(self.base, idx, self.ripeti_rif)
                validi = [i for i in idx if a.get(i) and b.get(i)]
                r_per, inst = V.rumori({i: a[i]["risposte"] for i in validi},  # it: key
                                       {i: b[i]["risposte"] for i in validi},  # it: key
                                       self.nomi, self.soglie)
                verificate = [q for q in self.nomi if q not in self.sorvegliate]
                if validi and all(r_per[q] <= V.RUMORE_MAX for q in verificate):
                    for i in validi:
                        self.rif[i] = self._riferisci(i, a[i], b[i])
                        if not self.base_diverso:  # the tokens before only from the current module
                            self.prima[i] = a[i]
                    self.ricerca += validi
                    self.instabili |= inst
                    for q, r in r_per.items():
                        self.rumore_q[q] = max(self.rumore_q.get(q, 0.0), r)
                    self._aggiorna_tolleranze()
                    aggiunti = len(validi)
                    self.creati += aggiunti
                elif validi:
                    self.note.append(lingua.t("aimed examples removed: the model did not give the same answers twice"))
        self.avviso({"event": "copertura", "mancanti": manc, "aggiunti": aggiunti})
        self.cop = X.copertura(t, list(self.rif.values()))
        for q, e in X.mancanti(t, self.cop):
            self.note.append(lingua.t("{name} = {value} never comes out in the examples: the check is less sure on that answer",
                                      name=q, value=e))
        self.ordine = X.fragili({i: self.rif[i] for i in self.ricerca}, self.soglie)

    # ------------------------------------------------------------ proposals
    def _proposte(self):
        nodo, fonte = P.nodo_per(self.acc.flusso_system(P.FLUSSO_ACCORCIA), P.FLUSSO_ACCORCIA)
        self.nodo = nodo
        self.rapporto["prompt"] = t("System flow accorcia_prompt") if fonte == "system" else t("copy in the program")
        per_el, scartate, tok, note = PR.chiedi(self.genera, nodo, self.t, self.els, "", self.llm_id,
                                                self.acc.costruisci, self.ferma)
        self.token_llm += tok
        if self.ferma():
            raise V.Fermato()
        per_el, scartate = self._filtra(per_el, scartate)
        self._scartate(scartate)
        if not per_el and note:
            return _errore(t("the LLM did not write any proposal: {why}", why=note[0]), self._rapporto_finale())
        self.note += note
        self.per_el = per_el
        unita = {E.unita_di(e) for e in self.els if e["id"] in per_el}
        varianti = sum(len(v) for v in per_el.values())
        self.totale = sum(3 if u.startswith("q:") or u == "testo" else 2 for u in unita)  # it: stored value
        self.avviso({"event": "proposte", "totale": varianti, "unita": len(unita), "scartate": len(scartate)})
        return None

    def _scartate(self, scartate):
        per_id = {e["id"]: e for e in self.els}
        for s in scartate:
            e = per_id[s["elemento"]]
            self.scartate.append({"id": self.nuovo_id(), "unita": s["unita"], "livello": s["livello"],
                                  "parti": [{"dove": e["dove"], "elemento": e["id"], "parte": e["parte"],
                                             "prima": e["testo"], "dopo": s["testo"],  # it: key
                                             "diff": E.differenze(e["testo"], s["testo"])}],  # it: key
                                  "token_stimati": round(G.token_di(len(e["testo"]) - len(s["testo"]),  # it: key
                                                                    e["parte"])),
                                  "esito": "vincoli", "motivo": s["motivo"]})
            self.avviso({"event": "scartata", "id": s["id"], "unita": s["unita"], "motivo": s["motivo"]})

    # ------------------------------------------------------------ check
    def _blocco(self, proposte_, livello):
        if not proposte_:
            return
        acc_, resp, _ = V.blocco(self.val, self.costruisci, self.accettate, proposte_, self.rif, self.tol, self.nomi,
                                 self.esempi, self.ricerca, self.soglie, self.instabili, self.avviso, livello,
                                 limite=self.limite, deriva=self.deriva)
        self.respinti |= {self._chiave(p) for p in resp if p.get("propria")}
        self.accettate += acc_
        self.provate += acc_ + resp
        self.fatte += len(acc_) + len(resp)

    def _gara(self, p):
        e = V.gara(self.val, self.costruisci(self.accettate + [p]), self.ordine, self.rif, self.tol, self.nomi,
                   self.esempi, self.soglie, self.instabili, deriva=self.deriva)
        esito = e["esito"] if e["esito"] != "errore" else "cambia"  # it: stored value
        p.update(esito=esito, diff=e["diff"], esempi=e["esempi"], motivo="" if esito == "accettata" else e["motivo"],
                 cambiati=e["cambiati"], valori=e["valori"])  # it: key
        if e["esito"] in ("cambia",
                          "soglia") and not e.get("errori"):  # alone on top of the accepted ones: its own fault  # it: key
            self.respinti.add(self._chiave(p))
        return p

    def _avviso_prova(self, p):
        self.fatte += 1
        self.avviso({"event": "prova", "id": p["id"], "unita": p["unita"], "livello": p["livello"],
                     "esempi": p.get("esempi"), "diff": p.get("diff"), "esito": p["esito"], "motivo": p.get("motivo")})

    def _non_provate(self, props):
        """Out of time or budget: the units not tried stay in the report (only once per unit)."""
        for p in props:
            if p["unita"] not in self.saltate and p["unita"] not in self.unita_accettate():
                self.saltate.add(p["unita"])
                p.update(esito="non_provata", motivo=t("out of time or budget"))
                self.provate.append(p)

    def _livelli(self, per_el, elementi, livelli, tipo):
        """Blocks by level on the units of that type ("q:" or "d:") not accepted yet."""
        for livello in livelli:
            fatte = self.unita_accettate()
            props = self._nuove([p for p in PR.per_unita(per_el, elementi, livello, self.nuovo_id, self.cambiati())
                                 if p["unita"].startswith(tipo) and p["unita"] not in fatte])
            if self.limite():
                self._non_provate(props)
                return
            self._blocco(props, livello)

    def _testo(self, per_el, elementi):
        """The text of the input: alone (it changes all the questions), in a race from forte to leggera; the first that passes
        stays."""
        for livello in PR.LIVELLI:
            if "testo" in self.unita_accettate():  # it: key
                return
            props = self._nuove([p for p in PR.per_unita(per_el, elementi, livello, self.nuovo_id, self.cambiati())
                                 if p["unita"] == "testo"])  # it: stored value
            if self.limite():
                self._non_provate(props)
                return
            for p in props:
                self._gara(p)
                self.provate.append(p)
                self._avviso_prova(p)
                if p["esito"] == "accettata":
                    self.accettate.append(p)
                    return

    def _singoli(self):
        """The units still rejected: every element alone (lightest variant), racing in parallel; then a block with
        those that passed."""
        cambiati = self.cambiati()
        props = self._nuove([p for p in (PR.singola(self.per_el, e, self.nuovo_id) for e in self.els
                                         if e["id"] not in cambiati) if p])
        if not props or self.limite():
            return
        with ThreadPoolExecutor(1 if self.una_alla_volta else min(GARE_INSIEME, len(props))) as pool:
            fatti = list(pool.map(carry(self._gara), props))
        for p in fatti:
            self._avviso_prova(p)
        self.provate += [p for p in fatti if p["esito"] != "accettata"]
        passati = [p for p in fatti if p["esito"] == "accettata"]
        if len(passati) == 1:  # its race has already evaluated exactly this module on all the examples: it is accepted
            self.accettate += passati
            self.provate += passati
            return
        # those that pass alone are tried together on top of the best: the real outcome is the block's one
        for p in passati:
            p["esito"] = None
        self._blocco(passati, "singoli")

    def _riscontro(self):
        """A second round of the LLM on the elements still unchanged, with the feedback of the tests (only numbers)."""
        cambiati = self.cambiati()
        rimasti = [e for e in self.els if e["id"] not in cambiati]
        if not rimasti or self.limite():
            return
        testo = PR.riscontro(self.provate + self.scartate, self.els, self.t)
        per_el, scartate, tok, note = PR.chiedi(self.genera, self.nodo, self.t, rimasti, testo, self.llm_id,
                                                self.acc.costruisci, self.ferma)
        self.token_llm += tok
        self.note += [t("feedback, {note}", note=n) for n in note]
        per_el, scartate = self._filtra(per_el, scartate)
        self._scartate(scartate)
        if not per_el:
            return
        self._livelli(per_el, rimasti, PR.LIVELLI, "q:")
        self._testo(per_el, rimasti)
        self._livelli(per_el, rimasti, ("media", "leggera"), "d:")

    def _verifica(self):
        self._livelli(self.per_el, self.els, PR.LIVELLI, "q:")
        self._testo(self.per_el, self.els)
        self._livelli(self.per_el, self.els, ("media", "leggera"), "d:")  # the descriptions last, no "forte"
        self._singoli()
        self._riscontro()
        if self.limite():
            self.note.append(t("out of time or budget: checked what was accepted so far"))
        # the final check: reference of the reserve examples, then two passes on all of them
        self.finale = {"passaggi": 0, "diff": None, "esempi": 0, "esito": False}
        self.dopo = {}
        if not self.accettate:
            self.note.append(t("no change passes the check: the module stays as it is"))
            return
        r = {}
        if self.riserva and self.val.ripeti > 1:  # noisy local model: as precise as the other references
            a, b = self._due(self.base, self.riserva, self.ripeti_rif)
            r = {i: V.fondi(a.get(i), b.get(i)) for i in self.riserva}
        elif self.riserva:
            r = self.val.tutti(self.base, self.esempi, self.riserva)
        riserva = [i for i in self.riserva if r.get(i)]
        for i in riserva:
            self.rif[i], self.deriva.volte[i] = r[i]["risposte"], r[i].get("volte") or 1  # it: key
            if not self.base_diverso:  # the tokens before only from the current module
                self.prima[i] = r[i]
        # one evaluation only: the decisions as close to the border as the noise do not count (as in the search)
        self.instabili |= V.vicine({i: self.rif[i] for i in riserva}, self.nomi, self.rumore_q)
        self.tutti = self.ricerca + riserva
        finali, ritirate, esito = V.finale(self.val, self.costruisci, self.accettate, self.rif, self.tol, self.nomi,
                                           self.esempi, self.tutti, self.soglie, self.instabili, self.avviso,
                                           deriva=self.deriva)
        self.accettate = finali
        self.finale = {k: esito[k] for k in ("passaggi", "diff", "esempi", "esito")}
        if esito["esito"] and esito["risultati"]:
            self.dopo = esito["risultati"][0]
        if not esito["esito"]:
            self.note.append(t("the final check does not pass: no change"))

    # ------------------------------------------------------------ gains and report
    def _d(self, state, domanda):
        """Tokens declared by LM Studio for a call with one question (None if it fails)."""
        try:
            status, r = self.acc.chiama({"model": self.model, "state": state, "questions": {"q1": domanda}})
        except Exception:  # noqa: BLE001 - one measurement less: the total is estimated from the counter
            status, r = 502, None
        usage = r.get("usage") if isinstance(r, dict) else None
        self.extra["chiamate"] += 1
        if status >= 400 or not isinstance(usage, dict):
            return None
        self.extra["token"] += int(usage.get("input_tokens") or 0)
        v = usage.get("input_tokens_dichiarati", usage.get("input_tokens"))
        return v if isinstance(v, (int, float)) else None

    def _guadagni(self):
        indici = [i for i in getattr(self, "tutti", self.ricerca) if i in self.prima]  # it: stored value
        usi_prima = [self.prima[i].get("usage") or {} for i in indici]
        usi_dopo = [(self.dopo.get(i) or {}).get("usage") or {} for i in indici if self.dopo.get(i)]
        n = len(self.nomi)
        self.misura = {"cloud": self.cloud, "n": n, "delta_testo": 0}  # it: key
        if self.cloud:
            freddi = None
            if self.accettate and (self.finale or {}).get("esito") and indici:
                freddi = _freddi(self.acc.chiama, self.req_di, self.t, self.costruisci(self.accettate), self.esempi,
                                 indici)
            if freddi:
                prima, dopo, chiamate, token = freddi
                self.extra["chiamate"] += chiamate
                self.extra["token"] += token
                self.note.append(t("tokens measured cold on {n} examples (without the provider's prompt cache, which counts "
                                   "less the texts already seen)", n=min(FREDDI, len(indici))))
            else:
                prima = G.medi_cloud(usi_prima)
                dopo = G.medi_cloud(usi_dopo) if usi_dopo else prima
                if self.accettate:
                    self.note.append(t("tokens from the check: the provider's prompt cache can make the saving look larger"))
            self.misura.update(prima=prima)
        else:
            dich = lambda us: G.media([u.get("input_tokens_dichiarati", u.get("input_tokens")) for u in us])  # noqa: E731
            d_prima = dich(usi_prima)
            d_dopo = dich(usi_dopo) if usi_dopo else d_prima
            esempio = self.esempi[indici[0]] if indici else None
            delta_testo, prima = 0, None
            if esempio is not None and d_prima is not None:
                stato, domande = self.acc.prepara(self.t, esempio["variabili"])
                q1 = next(iter(domande.values()))
                t_stato, t_vuoto = self._d(stato, q1), self._d("", q1)
                sonda = self._d("", G.SONDA)
                if any(a.get("unita") == "testo" for a in self.accettate):  # it: stored value
                    t_dopo = self._d(self.acc.prepara(self.costruisci(self.accettate), esempio["variabili"])[0], q1)
                    delta_testo = (t_stato - t_dopo) if t_stato is not None and t_dopo is not None else 0
                if None not in (t_stato, t_vuoto, sonda):
                    prima = G.veri_lmstudio(d_prima, n, t_stato - t_vuoto, sonda - G.SONDA_TOKEN)
            if prima is None:
                prima = G.media([u.get("input_tokens") for u in usi_prima])
                self.note.append(t("real tokens estimated from the counter (the measurement calls failed)"))
            risparmio = G.delta_lmstudio(d_prima, d_dopo, n, delta_testo) if d_prima is not None else 0
            dopo = prima - risparmio if prima is not None else None
            self.misura.update(d_prima=d_prima, prima=prima, delta_testo=delta_testo)
        profilo = None if self.cloud else self.acc.profilo(self.model, self.limiti)
        ms_prima, ms_dopo = G.ms(profilo, prima, n), G.ms(profilo, dopo, n)
        if not self.cloud and not profilo:
            self.note.append(t("time not estimated: the model does not have the calibration profile yet"))
        righe = getattr(self, "righe_csv", 0)  # it: stored value
        prezzi = self.cfg.get("accorcia_prezzi") if isinstance(self.cfg.get("accorcia_prezzi"), dict) else PREZZI
        prezzo = prezzi.get(self.model.split("/", 1)[0]) if self.cloud else None
        spesa = {"chiamate": self.val.chiamate + self.extra["chiamate"], "token": self.val.token + self.extra["token"],
                 "token_llm": self.token_llm}
        return G.totali(prima, dopo, ms_prima, ms_dopo, righe, prezzo, spesa)

    def _note_finali(self):
        t = self.t
        tot = self.rapporto.get("totali") or {}
        if not self.cloud and self.accettate and tot.get("ms_prima") is not None and tot.get("ms_dopo") is not None:  # it: key
            self.note.append(lingua.t("on the PC the gain is time: about {ms} ms per call (in the cloud also the paid tokens)",
                                      ms=_num(tot["ms_prima"] - tot["ms_dopo"], 1)))  # it: key
        if self.accettate and t.get("ottimizzazione"):
            self.note.append(lingua.t("the speed plan is made again on its own at the next evaluation"))
        if self.val and self.val.pezzi:
            self.note.append(lingua.t("texts in pieces: the saving applies to every piece"))
        if not self.immagini:
            self.note.append(lingua.t("checked without images"))
        self.note.append(lingua.t("checked only on {model}", model=self.model))
        if self.modulo_gira and self.modulo_gira != self.model:
            self.note.append(lingua.t("the module runs on {runs} (API and flows without a chosen model): checked on "
                                      "{model}, so it is not applied, neither on its own nor with Apply; run Shorten prompt "
                                      "again on {runs}", runs=self.modulo_gira, model=self.model))
        altri = {m for m in S.modelli_dei_flussi(self.acc.flussi_area() or [], self.nome) if m and m != self.model}
        if altri:
            self.note.append(lingua.t("the module also runs on {models} in the flows: it can be done again on that model",
                                      models=", ".join(sorted(altri))))
        for area in self.acc.copie(t) if self.acc.copie else []:
            self.note.append(lingua.t("same copy in the area {area}: it does not change", area=area))

    def _rapporto_finale(self):
        voci = sorted(self.provate + self.scartate, key=lambda p: (p.get("esito") != "accettata", int(p["id"][1:])))
        accettate = {id(p) for p in self.accettate}
        righe = []
        for p in voci[:MODIFICHE_MAX]:
            v = _voce_modifica(p)
            v["scelta"] = id(p) in accettate  # it: key
            if p.get("esito") == "accettata" and id(p) not in accettate:
                v["esito"] = "ritirata"
            righe.append(v)
        self.rapporto["modifiche"] = righe
        self.rapporto["esempi"] = {"veri": len(self.esempi) - self.creati, "creati": self.creati,
                                   "fonti": sorted({e["fonte"] for e in self.esempi}),
                                   "finale": (self.finale or {}).get("esempi") or len(self.ricerca),
                                   "copertura": getattr(self, "cop", None)}
        return self.rapporto

    def _chiudi(self):
        if self.ferma():
            raise V.Fermato()
        self.rapporto["totali"] = self._guadagni()
        self.rapporto["finale"] = self.finale
        self._note_finali()
        self._rapporto_finale()
        if self.accettate and self.finale["esito"]:
            nuovo = self.costruisci(self.accettate)
            self.rapporto["proposto"] = {"input": nuovo["input"], "questions": nuovo["questions"]}
        ok = bool(self.accettate and self.finale["esito"])
        self.acc.rapporti.metti((self.area, self.nome), {
            "rapporto": self.rapporto, "firma": O.firma(self.t), "accettate": list(self.accettate) if ok else [],
            "esempi": self.esempi, "indici": list(getattr(self, "tutti", self.ricerca)), "rif": self.rif,  # it: stored value
            "tol": self.tol, "nomi": self.nomi, "soglie": self.soglie, "instabili": self.instabili,  # it: key
            "modello": self.model, "immagini": self.immagini, "misura": self.misura, "ripeti": self.val.ripeti,  # it: key
            "riprove": self.val.riprove, "deriva": self.deriva})
        applicato, modulo = False, None
        if ok and self.opz.get("auto"):
            perche = self._non_da_solo()
            if perche:
                self.note.append(t("not applied on its own: {why}", why=perche))
            else:
                if self.ferma():
                    raise V.Fermato()
                modulo = self.acc.salva(self.store, self.t, self.rapporto, self.accettate, auto=True)
                applicato = True
        self.acc.voce(self.nome, self.model, self.llm_id, (self.acc.orologio() - self.t0) * 1000, self.val,
                      self.token_llm, ok, bool(self.opz.get("auto")))
        return {"event": "done", "rapporto": self.rapporto, "applicato": applicato, "modulo": modulo}  # it: key

    def _non_da_solo(self):
        """Why the automatic mode must not apply on its own (None = it applies): checked on another model, or on
        fewer than ESEMPI_MIN examples (with 0 changes on n examples the real rate is up to ~3/n)."""
        if self.modulo_gira and self.modulo_gira != self.model:
            return t("checked on {model}, but the module runs on {runs}", model=self.model, runs=self.modulo_gira)
        minimo = X.ESEMPI_MIN if self.t.get("variables") else 1
        esempi = int((self.finale or {}).get("esempi") or 0)
        if esempi < minimo:
            return t("the final check has too few examples ({n}), at least {min} are needed (load a CSV with the variables "
                     "of the module); it can be applied by hand from the report", n=esempi, min=minimo)
        return None


class Accorciatore:
    """Besides the dependencies in the comment of the module: modello_modulo(module) -> the decision model the module runs
    with now (API and flows without a chosen model), None if unknown; normalizza(module) -> the module as the
    program saves it (TemplateStore.validate); corse (CORSE): one run at a time per module."""

    def __init__(self, *, chiama, genera, costruisci, prepara, limiti, profilo, registro, cloud, log, storico,
                 flusso_system, flussi_area, csv_dir, cfg, caricati_llm, consentito, chiave_cloud, copie=None,
                 orologio=time.monotonic, ora=time.time, rapporti=None, modello_modulo=None, normalizza=None,
                 corse=None):
        self.chiama, self.genera, self.costruisci, self.prepara = chiama, genera, costruisci, prepara
        self.limiti, self.profilo, self.registro, self.cloud = limiti, profilo, registro, cloud
        self.log, self.storico, self.flusso_system, self.flussi_area = log, storico, flusso_system, flussi_area
        self.csv_dir, self.cfg, self.caricati_llm, self.consentito = csv_dir, cfg, caricati_llm, consentito
        self.chiave_cloud, self.copie, self.orologio, self.ora = chiave_cloud, copie, orologio, ora
        self.rapporti = rapporti or RAPPORTI
        self.modello_modulo = modello_modulo or (lambda t: (t or {}).get("model") or None)
        self.normalizza = normalizza or (lambda t: t)
        self.corse = corse or CORSE

    def gira(self, template):
        """The decision model the module runs with now, or None if unknown (LM Studio off, nothing loaded)."""
        try:
            return self.modello_modulo(template) or None
        except Exception:  # noqa: BLE001 - not knowing the model must not stop anything
            return None

    # ------------------------------------------------------------ with events, in a separate thread
    def _eventi(self, lavoro, fermato):
        coda, stop, esito = queue.Queue(), threading.Event(), {}

        def ferma():
            return stop.is_set() or bool(fermato and fermato())

        def corpo():
            try:
                esito["fine"] = lavoro(ferma, coda.put)
            except V.Fermato:
                esito["fine"] = _errore(t(INTERROTTO))
            except ValueError as exc:
                esito["fine"] = _errore(str(exc))
            except Exception as exc:  # noqa: BLE001 - the error goes to the page, the program does not stop
                esito["fine"] = _errore(t("shortening failed: {e}", e=exc))
            finally:
                coda.put(None)
        filo = threading.Thread(target=carry(corpo), daemon=True, name="accorcia")
        try:
            filo.start()
            while (ev := coda.get()) is not None:
                yield ev
            fine = esito.get("fine") or _errore(t(INTERROTTO))
            if ferma() and fine.get("event") == "done" and not fine.get("applicato"):
                fine = _errore(t(INTERROTTO))
            yield fine
        finally:
            stop.set()
            if filo.is_alive():
                filo.join(timeout=30)

    def accorcia(self, template, store, area, opzioni, fermato=None):
        """Events of the run (see the comment of the module). opzioni, all optional but the first: model (already ready to be
        used), modello_llm, variabili, righe, immagini, auto, forza, max_esempi, senza_caricare."""
        area = area or "generale"
        opz = dict(opzioni or {})

        def lavoro(ferma, avviso):
            chiave = (area, template["name"])
            if not self.corse.prendi(chiave, opz.get("sottofondo")):
                return _errore(t(GIA_IN_CORSO))
            try:
                return _Corsa(self, template, store, area, opz, ferma, avviso).avvia()
            finally:
                self.corse.lascia(chiave)
        return self._eventi(lavoro, fermato)

    def applica(self, template, store, area, dati, fermato=None):
        """Events: finale (only if the check is made again), then done {modulo, prompt_originale} or error.
        dati: {"rapporto", "scelte"} | {"originale": true} | {"auto": true | false | null}."""
        area = area or "generale"
        return self._eventi(lambda ferma, avviso: self._applica(template, store, area, dict(dati or {}), ferma, avviso),
                            fermato)

    # ------------------------------------------------------------ applica
    def _applica(self, template, store, area, dati, ferma, avviso):
        nome = template["name"]
        if sistema.is_locked(area):
            return _errore(t(sistema.MESSAGE))
        if dati.get("originale") is True:
            if not template.get("prompt_originale"):
                return _errore(t("the module has no saved original: it was never shortened"))
            ritoccati = O.ritoccati(template)  # shortened and then changed by hand: they stay as the user wrote them
            salvato = store.set_accorciamento(nome, O.ripristina)
            self.rapporti.togli((area, nome))
            if ritoccati:
                registra(self.log, N_("[public] module {name}: back to the original text ({n} texts edited by hand stay as "
                                      "the user wrote them)"), name=nome, n=len(ritoccati))
            else:
                registra(self.log, N_("[public] module {name}: back to the original text"), name=nome)
            return {"event": "done", "modulo": salvato, "prompt_originale": None, "ritoccati": len(ritoccati)}  # it: key
        if dati.get("rapporto") is None and "auto" in dati:
            v = dati["auto"]
            if v not in (True, False, None):
                return _errore(t("auto: true, false or null (as in the configuration)"))
            salvato = store.set_accorciamento(nome, lambda x: _con_auto(x, v))
            registra(self.log, N_("[public] module {name}: automatic shortening on") if v
                     else N_("[public] module {name}: automatic shortening off") if v is False
                     else N_("[public] module {name}: automatic shortening as in the configuration"), name=nome)
            return {"event": "done", "modulo": salvato, "prompt_originale": salvato.get("prompt_originale")}  # it: key
        if not isinstance(dati.get("rapporto"), str) or not dati["rapporto"]:
            return _errore(t("rapporto: the id of the report of Shorten prompt (e.g. r-3f9a1c2b), or originale or auto"))
        voce = self.rapporti.prendi((area, nome), dati["rapporto"])
        if not voce or voce["firma"] != O.firma(template):
            return _errore(t(CAMBIATO))
        gira = self.gira(template)
        if gira and gira != voce["modello"]:  # it: key
            return _errore(t("checked on {model}, but the module runs on {runs}: run Shorten prompt again on {runs}",
                             model=voce["modello"], runs=gira))  # it: key
        accettate = voce["accettate"]
        ids_acc = [p["id"] for p in accettate]
        scelte = dati.get("scelte")
        if scelte in (None, "tutte"):  # it: stored value
            scelte = ids_acc
        if not isinstance(scelte, list) or not all(isinstance(s, str) for s in scelte):
            return _errore(t('scelte: a list of ids of the changes (e.g. ["p7", "p9"]) or "tutte"'))
        fuori = [s for s in scelte if s not in ids_acc]
        if fuori:
            return _errore(t("the change {id} is not checked: only the accepted ones are applied", id=fuori[0]))
        if not scelte:
            return _errore(t("no change chosen"))
        scelti = [p for p in accettate if p["id"] in set(scelte)]
        token_dopo = None
        if set(scelte) != set(ids_acc):
            esito = self._riverifica(template, voce, scelti, ferma, avviso)
            if isinstance(esito, dict) and esito.get("event") == "error":
                return esito
            token_dopo = esito
        if ferma():
            raise V.Fermato()
        salvato = self.salva(store, template, voce["rapporto"], scelti, auto=False, token_dopo=token_dopo)
        return {"event": "done", "modulo": salvato, "prompt_originale": salvato.get("prompt_originale")}  # it: key

    def _riverifica(self, template, voce, scelti, ferma, avviso):
        """The double final check of the chosen changes only. Returns the tokens after (or None) or an error."""
        model = voce["modello"]  # it: key
        cloud = bool(self.cloud(model))
        limiti = None if cloud else self.limiti(model)
        if not cloud and limiti is None:
            return _errore(t("the model is not loaded in LM Studio: the check cannot be made again"))

        def req_di(modulo, esempio):
            state, domande = self.prepara(modulo, esempio["variabili"])
            req = {"model": model, "state": state if state is not None else "", "questions": domande}
            if voce["immagini"]:  # it: key
                req["images"] = list(voce["immagini"])  # it: key
            return req
        insieme = INSIEME_CLOUD if cloud else max(1, min(int((limiti or {}).get("parallel") or 4), 32))
        val = V.Valutatore(self.chiama, req_di, insieme, ferma, None, self.orologio, ripeti=voce.get("ripeti") or 1,
                           riprove=voce.get("riprove") or 0)

        def costruisci(lista):  # like _Corsa.costruisci: the module as it will be saved
            return self.normalizza(E.applica(_nudo(template), {tuple(p["dove"]): p["dopo"] for a in lista  # it: key
                                                              for p in a["parti"]}))
        if not cloud and not self.registro.inizia(model, attesa=ATTESA_OCCUPATO_S):
            return _errore(t("the model is busy with other measurements: try again when they are done"))
        try:
            finali, _, esito = V.finale(val, costruisci, scelti, voce["rif"], voce["tol"], voce["nomi"],  # it: key
                                        voce["esempi"],
                                        voce["indici"], voce["soglie"], voce["instabili"], avviso, tentativi=1,
                                        deriva=voce.get("deriva"))
        finally:
            if not cloud:
                self.registro.fine(model)
        if not esito["esito"] or len(finali) != len(scelti):
            return _errore(t("the final check of the chosen changes does not pass: choose others or run Shorten prompt again"))
        m = voce.get("misura") or {}
        usi = [r.get("usage") or {} for r in (esito["risultati"][0] or {}).values() if r]
        if m.get("cloud"):
            freddi = _freddi(self.chiama, req_di, _nudo(template), costruisci(scelti), voce["esempi"], voce["indici"])
            if freddi and m.get("prima") is not None:  # as in the report: before cold, after cold
                return round(m["prima"] - (freddi[0] - freddi[1]))
            return G.medi_cloud(usi)
        d_dopo = G.media([u.get("input_tokens_dichiarati", u.get("input_tokens")) for u in usi])
        if m.get("prima") is None or m.get("d_prima") is None or d_dopo is None:
            return None
        delta = m.get("delta_testo", 0) if any(p["unita"] == "testo" for p in scelti) else 0  # it: key
        return round(m["prima"] - G.delta_lmstudio(m["d_prima"], d_dopo, m.get("n") or len(voce["nomi"]),  # it: key
                                                   delta))

    def salva(self, store, template_prima, rapporto, scelte, auto=False, token_dopo=None):
        """The chosen changes in the module, with the original (at the first application) and the last application in short.
        Under the lock of the store: if the module has changed meanwhile, nothing."""
        cambi = {tuple(p["dove"]): p["dopo"] for a in scelte for p in a["parti"]}  # it: key
        attesa = O.firma(template_prima)
        quando = _ora_testo(self.ora())
        voci = {m["id"]: m for m in rapporto.get("modifiche") or []}
        scelte_r = [voci.get(p["id"]) or _voce_modifica(p) for p in scelte]

        def cambia(clean):
            if O.firma(clean) != attesa:
                raise ValueError(t(CAMBIATO))
            nuovo = E.applica(clean, cambi)
            salvato = self.normalizza(_nudo(nuovo))  # as the store will write it: checks and signature on this
            motivo = vincoli.controlla_modulo(clean, salvato)
            if motivo:
                raise ValueError(t("change refused: {why}", why=motivo))
            rec = O.con_applicati(clean.get("prompt_originale") or O.record(clean, quando), clean, cambi)
            ultimo = O.compatto(rapporto, scelte_r, auto, quando, O.firma(salvato), token_dopo)
            nuovo["prompt_originale"] = O.con_ultimo(rec, ultimo)
            nuovo.pop("prompt_ripristinato", None)
            return nuovo
        salvato = store.set_accorciamento(template_prima["name"], cambia)
        self.rapporti.togli((rapporto.get("area") or "generale", template_prima["name"]))
        tot = rapporto.get("totali") or {}
        dopo = token_dopo if token_dopo is not None else tot.get("token_dopo")  # it: key
        registra(self.log,
                 N_("[public] module {name}: prompt shortened on its own (changes: {n}, {old} → {new} tokens)") if auto
                 else N_("[public] module {name}: prompt shortened (changes: {n}, {old} → {new} tokens)"),
                 name=template_prima["name"], n=len(scelte), old=tot.get("token_prima"), new=dopo)
        return salvato

    def voce(self, nome, model, llm_id, ms, val, token_llm, ok, auto):
        """The run in the history: times, calls and tokens, never texts."""
        try:
            self.storico({"kind": "module", "name": nome,
                          "source": "accorciamento automatico" if auto else "accorciamento",  # it: stored value
                          "ms": ms, "status": "ok",
                          "steps": [{"type": "llm", "title": t("proposals"), "model": llm_id, "tokens_in": token_llm,
                                     "status": "done"},
                                    {"type": "decision", "title": t("check ({n} calls)", n=val.chiamate if val else 0),
                                     "model": model, "tokens_in": val.token if val else 0, "ms": ms, "status": "done"}],
                          "group": None, "row": None})
        except Exception as exc:  # noqa: BLE001 - the history must never make the run fail
            registra(self.log, N_("[public] history: {e}"), e=exc)


def _con_auto(t, v):
    nuovo = dict(t)
    if v is None:
        nuovo.pop("prompt_auto", None)
    else:
        nuovo["prompt_auto"] = v
    if v is True:  # the checkbox turned on now: a module put back as it was can also be shortened again on its own
        nuovo.pop("prompt_ripristinato", None)
    return nuovo
