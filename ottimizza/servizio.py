"""The service of the speed of the modules: for every evaluation of a module it decides "one call", "plan" (questions in
parallel groups) or "measure" (the first time, automatic), and it runs Optimize now with events. Everything that touches
LM Studio, the proxy and the history comes from outside (it can be tested without a proxy):
    chiama(req, quota=1) -> (status, JSON)     the evaluation of the proxy (_systemone: adaptive limit, pieces, usage)
    limiti(model) -> {"parallel", "context", "tipo"} | None
    throttle(model) -> adaptive limit of the model (.active .presi .limit .wait_idle(s) .restore(l))
    carico() -> (running evaluations, places taken since the start) on ALL the models of LM Studio (optional): there is
               one GPU, so a measurement also sees the requests to the other models (a CSV on span-02 while d1-3b is
               measured would distort the times)
    log(text); storico(entry); cloud(model) -> bool; pezzi_noti(req) -> message | None
    in_fila(req) -> bool (optional): the questions do not fit together in the context (capienza.py), they go one at a
               time in any case: no plan and no measurement
    profilo(model, limiti) -> profile | None (optional): the calibration of the model (taratura.py); if it foresees that
               splitting cannot speed up this module, no automatic measurement (Optimize now remains)"""
import queue
import threading
import time

from lingua import N_, carry, t

from .diario import registra
from .divisioni import PER_TOKEN, caratteri, costi, fmt_ms, fmt_num, frazione_domande, max_gruppi, riduci
from .esecuzione import esegui
from .misura import misura
from .piano import condizioni, con_piano, firma, piano_da, riassunto, valido
from .registro import MAX_INCOMPLETE, PAUSA_DOPO_S, REGISTRO
from .taratura import conviene

__all__ = ["Sonda", "Servizio"]


class Sonda:
    """The adaptive limit of the model as the measurement sees it: who else is using LM Studio, how many places were
    taken. With carico (all the models) it also counts the requests to the other loaded models: same GPU."""

    ATTESA_PASSO_S = 0.05

    def __init__(self, throttle, carico=None):
        self.t, self.carico = throttle, carico

    def attivi(self):
        return self.carico()[0] if self.carico else self.t.active

    def presi(self):
        return self.carico()[1] if self.carico else getattr(self.t, "presi", 0)

    def limite(self):
        return self.t.limit

    def ripristina(self, limite):
        self.t.restore(limite)

    def aspetta_libero(self, secondi):
        """Waits for LM Studio to be idle (this model and, with carico, the others too) for at most secondi."""
        fine = time.monotonic() + secondi
        if not self.t.wait_idle(secondi):
            return False
        while self.carico and self.carico()[0] > 0:
            resta = fine - time.monotonic()
            if resta <= 0:
                return False
            time.sleep(min(self.ATTESA_PASSO_S, resta))
        return True


class Servizio:
    ATTESA_OCCUPATO_S = 15  # Optimize now waits at most this long for the model to be free

    def __init__(self, *, chiama, limiti, throttle, log, storico, cloud, pezzi_noti, carico=None, registro=REGISTRO,
                 orologio=time.monotonic, in_fila=None, profilo=None):
        self.chiama, self.limiti, self.throttle, self.log, self.carico = chiama, limiti, throttle, log, carico
        self.in_fila, self.profilo = in_fila, profilo
        self.storico, self.cloud, self.pezzi_noti = storico, cloud, pezzi_noti
        self.registro, self.orologio = registro, orologio

    # ------------------------------------------------------------ the decision
    def azione(self, req, template, area):
        """("una" | "piano" | "misura", information): what valuta() would do with this request, without doing it."""
        model = req.get("model")
        domande = req.get("questions") if isinstance(req.get("questions"), dict) else {}
        nome = template.get("name") if isinstance(template, dict) else None
        info = {"model": model, "chiave": (area or "generale", nome, model), "piano": None}
        if not isinstance(template, dict) or len(domande) < 2:
            return "una", {**info, "motivo": t("one question: nothing to split")}  # it: stored value
        if set(domande) != {q.get("name") for q in template.get("questions") or []}:
            return "una", {**info, "motivo": t("questions different from those of the saved module")}  # it: stored value
        if self.cloud(model):
            return "una", {**info, "motivo": t("model in the cloud: it is not split")}  # it: stored value
        if self.in_fila and self.in_fila(req):
            return "una", {**info,  # it: stored value
                           "motivo": t("the questions do not fit together in the context: one at a time")}
        limiti = self.limiti(model)
        if limiti is None:
            return "una", {**info, "motivo": t("the model is not loaded in LM Studio")}  # it: stored value
        rec = template.get("ottimizzazione") if isinstance(template.get("ottimizzazione"), dict) else {}
        cond = condizioni(req, limiti, firma(template["questions"]), bool(self.pezzi_noti(req)))
        piano = (rec.get("piani") or {}).get(model)
        ok, motivo = valido(piano, cond)
        info.update(limiti=limiti, cond=cond, piano=piano if ok else None, motivo=motivo, nome=nome)
        if ok:
            if piano["esito"] == "una":  # it: stored value
                return "una", info  # it: stored value
            if self.registro.sospeso(info["chiave"]):
                return "una", {**info, "motivo": t("plan suspended after errors of the groups")}  # it: stored value
            return "piano", info
        if rec.get("auto") is False:
            return "una", {**info, "motivo": t("automatic measurement off")}  # it: stored value
        prevista = self._prevista(req, limiti, len(domande), cond)
        if prevista:
            return "una", {**info, "motivo": prevista, "taratura": True}  # it: stored value
        if not self.registro.puo_misurare(info["chiave"]):
            return "una", {**info, "motivo": t("measurement postponed")}  # it: stored value
        if self._sonda(model).attivi() > 0 or self.registro.in_corso(model):
            return "una", {**info, "motivo": t("model busy with other evaluations")}  # it: stored value
        return "misura", info

    def _prevista(self, req, limiti, n, cond):
        """The reason if the calibration of the model foresees that splitting does not speed up this module, otherwise None
        (also without a profile, with images or text in pieces: there the profile does not say enough, the measurement
        decides)."""
        if not self.profilo or cond.get("immagini") or cond.get("pezzi"):  # it: key
            return None
        p = self.profilo(req.get("model"), limiti)
        if not p:
            return None
        si, guadagno, gruppi = conviene(p, caratteri(req) / (p.get("per_token") or PER_TOKEN), n, limiti.get("parallel"))
        if si:
            return None
        return t("calibration of the model: splitting is not faster (expected at best {x} times with {n} groups)",
                 x=fmt_num(guadagno, 2), n=gruppi)

    def _sonda(self, model):
        return Sonda(self.throttle(model), self.carico)

    def valuta(self, req, template, store, area, gruppo=None, insieme=1):
        """The evaluation of a module: (status, JSON) in the same format as the single call. gruppo: the CSV of the
        row (the one the page sends for the history): the rows of a CSV in parallel are not split.
        insieme: the evaluations started with this one (the module and LLM blocks of a flow that run together): with more
        than one, no groups and no measurement. The first block would find the model idle and take the slots, the
        others would read the texts again in the queue behind its groups (fake "user", 4 modules together: 0.65 s with
        the plan against 0.59 s without)."""
        with self.registro.riga(gruppo) as da_sola:
            return self._valuta(req, template, store, area, da_sola and (insieme or 1) <= 1)

    def dimentica(self, nome, area, model=None):
        """After "Remove optimization" or the changed checkbox: no pauses for the module, it is measured again at once."""
        self.registro.dimentica(area, nome, model)

    def _valuta(self, req, template, store, area, da_sola):
        try:
            tipo, info = self.azione(req, template, area)
        except Exception as exc:  # noqa: BLE001 - the speed must never make an evaluation fail
            registra(self.log, N_("[public] speed of the modules: {e}"), e=exc)
            return self.chiama(req, 1)
        if tipo == "piano":
            return self._con_piano(req, info) if da_sola else self.chiama(req, 1)
        # the measurement only outside the CSVs in parallel: the other rows would disturb it (and it would slow them down)
        if tipo == "misura" and da_sola and self.registro.inizia(info["model"]):
            try:
                return self._misura_auto(req, template, store, info)
            finally:
                self.registro.fine(info["model"])
        return self.chiama(req, 1)

    def _con_piano(self, req, info):
        """The questions in groups according to the plan, reduced by the free slots and by the context for THIS text."""
        model, piano, limiti = info["model"], info["piano"], info["limiti"]
        try:
            c = costi(req)
            token = caratteri(req) / piano["per_token"]
            g_ctx, _ = max_gruppi(len(c), limiti, token, frazione_domande(req), info["cond"]["pezzi"] or piano["pezzi"])
            # idle = no evaluation on the WHOLE LM Studio (with carico): the GPU is one, the plan is measured like that
            prenota = self.registro.prenota(model, len(piano["gruppi"]), limiti.get("parallel"),
                                            self._sonda(model).attivi())
        except Exception as exc:  # noqa: BLE001
            registra(self.log, N_("[public] speed of the modules: {e}"), e=exc)
            return self.chiama(req, 1)
        with prenota as presi:
            gruppi = riduci(piano["gruppi"], min(presi, g_ctx), c)
            status, res = esegui(req, gruppi, self.chiama)
        if len(gruppi) > 1:
            fallback = isinstance(res, dict) and (res.get("groups") or {}).get("fallback")
            if self.registro.esito_gruppi(info["chiave"], ok=not fallback):
                registra(self.log, N_("[public] module {name} on {model}: speed plan suspended for 10 minutes after 3 "
                                      "errors of the groups"), name=info["nome"], model=model)
        return status, res

    # ------------------------------------------------------------ the automatic measurement
    def _misura_auto(self, req, template, store, info):
        model, chiave, nome = info["model"], info["chiave"], template["name"]
        th = self.throttle(model)
        sonda = self._sonda(model)
        if sonda.attivi() > 0:  # someone arrived between the decision and now: no measurement today
            return self.chiama(req, 1)
        limite0, p0 = th.limit, sonda.presi()
        t0 = self.orologio()
        R = self.chiama(req, 1)  # the real evaluation: its answer is the one returned, whatever happens next
        ms = (self.orologio() - t0) * 1000
        try:
            status, res = R
            if status >= 400 or not isinstance(res, dict) or not isinstance(res.get("answers"), dict):
                self.registro.rimanda(chiave)
                return R
            a_pezzi = "pieces" in res or info["cond"]["pezzi"]
            if (not a_pezzi and sonda.presi() - p0 > 1) or sonda.attivi() > 0:
                self.registro.rimanda(chiave)
                registra(self.log, N_("[public] module {name} on {model}: speed measurement postponed (other "
                                      "evaluations running)"), name=nome, model=model)
                return R
            try:
                rapporto = misura(req, self.chiama, info["limiti"], modo="rapida", riferimento=(ms, R),
                                  sonda=sonda, orologio=self.orologio, pezzi=a_pezzi)
            finally:
                th.restore(limite0)  # a candidate that filled the context must not slow the others down
            if rapporto["esito"] is None:
                if rapporto.get("stop") not in ("tempo", "errore"):  # it: stored value
                    self.registro.rimanda(chiave)
                    registra(self.log, N_("[public] module {name} on {model}: speed measurement postponed ({why})"),
                             name=nome, model=model, why=rapporto["motivo"])
                    return R
                # out of time, or an error of LM Studio during the tests: it does not say that splitting does not pay, it
                # is measured again (after an error in 2 minutes); at the third time the single call is kept
                volte = self.registro.incompleta(chiave)
                if volte < MAX_INCOMPLETE:
                    if rapporto.get("stop") == "errore":  # it: stored value
                        self.registro.rimanda(chiave)
                    registra(self.log, N_("[public] module {name} on {model}: speed measurement not completed ({why}, "
                                          "{n} of {max})"), name=nome, model=model, why=rapporto["motivo"], n=volte,
                             max=MAX_INCOMPLETE)
                    return R
                rapporto = {**rapporto, "esito": "una",  # it: stored value
                            "motivo": t("automatic measurement not completed: try Optimize now")}
            self.registro.conclusa(chiave)
            self.registro.rimanda(chiave, PAUSA_DOPO_S)  # no bursts of measurements (texts of different lengths)
            cond = condizioni(req, info["limiti"], info["cond"]["firma"], a_pezzi)
            piano = piano_da(rapporto, cond, req, res)
            store.set_optimization(nome, lambda r: con_piano(r, model, piano))
            registra(self.log, N_("[public] module {name} on {model}: speed measured, {why}"), name=nome, model=model,
                     why=piano["motivo"])
            self._voce(nome, model, rapporto)
            return status, {**res, "ottimizzazione": riassunto(piano)}
        except Exception as exc:  # noqa: BLE001 - the measurement must never make the real evaluation fail
            registra(self.log, N_("[public] optimization: {e}"), e=exc)
            return R

    def _voce(self, nome, model, rapporto):
        """The measurement in the history: one step per split tried (outside the groups of the CSVs)."""
        passi = []
        for p in rapporto.get("prove") or []:
            if p.get("ms") is None and p.get("valida") is not False:
                continue
            passo = {"type": "decision", "title": p["nome"], "model": model, "ms": p.get("ms"), "groups": p["chiamate"],
                     "status": "error" if p.get("valida") is False else "done"}
            if p.get("valida") is False and p.get("motivo"):
                passo["error"] = p["motivo"]
            passi.append(passo)
        try:
            self.storico({"kind": "module", "name": nome, "source": "ottimizzazione",
                          "ms": rapporto.get("durata_ms") or 0, "status": "ok", "steps": passi[:40],
                          "group": None, "row": None})
        except Exception as exc:  # noqa: BLE001
            registra(self.log, N_("[public] history: {e}"), e=exc)

    # ------------------------------------------------------------ Optimize now
    def ottimizza_ora(self, req, template, store, area, modo="completa", fermato=None):
        """Events: start, riferimento, prova..., scartata..., then done ({"ottimizzazione", "piano", "rapporto",
        "risposte": System One answers of the single call}) or error."""
        model, nome = req.get("model"), template["name"]
        limiti = self.limiti(model)
        if limiti is None:
            yield {"event": "error", "message": t("the model is not loaded in LM Studio")}
            return
        th, sonda = self.throttle(model), self._sonda(model)
        if not sonda.aspetta_libero(self.ATTESA_OCCUPATO_S) or \
                not self.registro.inizia(model, attesa=self.ATTESA_OCCUPATO_S):
            yield {"event": "error", "message": t("the model is busy with other evaluations: try again when they are done")}
            return
        limite0, basta, coda, esito = th.limit, threading.Event(), queue.Queue(), {}
        pezzi_ = bool(self.pezzi_noti(req))

        def ferma():
            return basta.is_set() or bool(fermato and fermato())

        def lavoro():
            try:
                esito["r"] = misura(req, self.chiama, limiti, modo=modo, sonda=sonda, avviso=coda.put,
                                    fermato=ferma, orologio=self.orologio, pezzi=pezzi_)
            except Exception as exc:  # noqa: BLE001
                esito["e"] = exc
            finally:
                coda.put(None)
        filo = threading.Thread(target=carry(lavoro), daemon=True)
        try:
            filo.start()
            while (ev := coda.get()) is not None:
                yield ev
            r = esito.get("r")
            if r is None:
                yield {"event": "error", "message": t("measurement failed: {e}", e=esito.get("e"))}
                return
            pubblico = {k: v for k, v in r.items() if k != "riferimento"}
            if r["esito"] is None:
                testi = {"interrotta": t("measurement interrupted: nothing was saved"),
                         "occupato": t("the model is busy with other evaluations: try again when they are done"),
                         "tempo": t("out of time before checking a split: try again (or with a shorter text)")}
                yield {"event": "error", "message": testi.get(r.get("stop"), r["motivo"]), "rapporto": pubblico}
                return
            cond = condizioni(req, limiti, firma(template["questions"]), r.get("pezzi") or pezzi_)
            piano = piano_da(r, cond, req, r["riferimento"][1])
            record = store.set_optimization(nome, lambda x: con_piano(x, model, piano))
            self.registro.conclusa((area or "generale", nome, model))
            registra(self.log, N_("[public] module {name} on {model}: Optimize now in {time}, {why}"), name=nome,
                     model=model, time=fmt_ms(r["durata_ms"]), why=piano["motivo"])
            self._voce(nome, model, r)
            yield {"event": "done", "ottimizzazione": record, "piano": piano, "rapporto": pubblico,
                   "risposte": r["riferimento"][1].get("answers")}  # it: key
        finally:
            basta.set()
            if filo.is_alive():
                filo.join(timeout=30)
            self.registro.fine(model)
            th.restore(limite0)
