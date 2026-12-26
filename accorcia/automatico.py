"""The automatic mode: the changes that pass the final check are applied on their own, the original stays to go
back and the report stays in the module to be read (prompt_originale.ultimo, with auto = true).
    attivo    prompt_auto of the module if there is one; otherwise prompt_auto of the configuration, but only for the decision
              models of the PC (in the cloud the check costs tokens: the checkbox of the module is needed)
    da_fare   attivo, area other than System, module changed since the last FINISHED run (also without changes), not put
              back as it was by the user (prompt_ripristinato = its signature), potential above the minimum, no attempt with
              this signature in the last RIPROVA_H hours (a failed run, for example without an LLM, is made again after
              those hours: it used to count as finished and was not tried again until the restart), not postponed
    Automatico  a round every OGNI_S seconds, only with LM Studio and the page idle for ATTESA_FERMO_S (load unchanged,
              like the calibration: evaluations on LM Studio and requests of the page and of the API, also those in the
              cloud) and no measurement running; one module per round; it never loads models (decision model and LLM only if
              already loaded, or in the cloud). The run stops (fermato) as soon as real work arrives or with ferma(): nothing
              saved and the module is tried again after RIMANDA_S, like the calibration."""
import threading
import time

import lingua
import sistema
from lingua import t

from . import guadagni, originale

__all__ = ["ATTESA_FERMO_S", "OGNI_S", "RIPROVA_H", "RIMANDA_S", "attivo", "da_fare", "Automatico"]  # it: names

ATTESA_FERMO_S, OGNI_S, RIPROVA_H, RIMANDA_S = 20, 60, 24, 600


def attivo(template, cfg, cloud):
    v = template.get("prompt_auto")
    if isinstance(v, bool):
        return v
    return (cfg or {}).get("prompt_auto") is True and not cloud


def da_fare(template, area, cfg, cloud, provati, ora, potenziale=None):
    """(yes/no, reason). provati: {(area, module): {"ultima": signature of the last finished run, "quando": {signature: epoch
    of the last attempt}, "fino": epoch}}."""
    if sistema.is_locked(area):
        return False, t("System area")
    if not attivo(template, cfg, cloud):
        return False, t("automatic shortening off")
    f = originale.firma(template)
    ultimo = (template.get("prompt_originale") or {}).get("ultimo") or {}
    if ultimo.get("firma") == f:
        return False, t("already shortened like this")
    if template.get("prompt_ripristinato") == f:
        return False, t("put back as it was by the user: it is shortened again when the text changes")
    prova = provati.get((area, template.get("name"))) or {}
    if (prova.get("fino") or 0) > ora:
        return False, t("postponed: real work had arrived")
    if prova.get("ultima") == f:
        return False, t("already tried like this")
    quando = (prova.get("quando") or {}).get(f)  # it: key
    if quando is not None and ora - quando < RIPROVA_H * 3600:
        return False, t("already tried in the last {n} hours", n=RIPROVA_H)
    pot = potenziale if potenziale is not None else guadagni.potenziale(template)
    if not guadagni.ripaga(pot):
        return False, t("nothing to shorten that would pay for the check (estimate −{n} tokens)", n=pot["token"])
    return True, ""


class Automatico:
    """Dependencies:
        moduli() -> [(area, store)] of the areas where to look (System excluded in any case)
        accorcia(template, store, area, modello) -> events (servizio.Accorciatore.accorcia with auto and without loading)
        modello(template) -> decision model of the module if already loaded or in the cloud, otherwise None
        carico() -> (running evaluations, places taken since the start): LM Studio plus the requests of the page and of the API;
        registro (ottimizza.REGISTRO); cfg() -> dict; cloud(modello) -> bool; log(text);
        lavoro() -> (running requests of the page and of the API, arrived since the start), optional: the run stops
        as soon as one arrives (accorcia passes self.fermato to them)."""

    def __init__(self, *, moduli, accorcia, modello, carico, registro, cfg, cloud, log=lambda testo: None,
                 orologio=time.monotonic, ora=time.time, lavoro=None):
        self.moduli, self.accorcia, self.modello, self.carico = moduli, accorcia, modello, carico
        self.registro, self.cfg, self.cloud, self.log = registro, cfg, cloud, log
        self.orologio, self.ora, self.lavoro = orologio, ora, lavoro
        self.provati = {}
        self._presi, self._lavoro = None, orologio()
        self._filo, self._stop = None, threading.Event()
        self._corsa, self._base, self._occupato = threading.Event(), None, False
        self.ultimo = None  # the last outcome, for the tests and for the log

    def avvia(self):
        if self._filo is None:
            self._filo = threading.Thread(target=self._ciclo, daemon=True, name="accorcia")
            self._filo.start()

    def ferma(self):
        """No more rounds, and the running run stops (without saving)."""
        self._stop.set()
        self._corsa.set()

    def fermato(self):
        """For the background run (Accorciatore.accorcia): True with ferma() or as soon as real work arrives after the
        start (then the module is postponed by RIMANDA_S)."""
        if self._corsa.is_set():
            return True
        if self.lavoro is None or self._base is None:
            return False
        in_corso, arrivate = self.lavoro()
        if in_corso or arrivate != self._base:
            self._occupato = True
            return True
        return False

    def _ciclo(self):
        while not self._stop.wait(OGNI_S):
            try:
                self.giro()
            except Exception as exc:  # noqa: BLE001 - the automatic mode must never stop the program
                self.log(t("[public] automatic shortening: {e}", e=exc))

    def libero(self):
        """True if LM Studio has been idle for ATTESA_FERMO_S seconds and no measurement is running."""
        attivi, presi = self.carico()
        adesso = self.orologio()
        if attivi or presi != self._presi:
            self._presi, self._lavoro = presi, adesso
            return False
        return adesso - self._lavoro >= ATTESA_FERMO_S and not self.registro.in_corso()

    def _segna(self, area, template, finita=False):
        """The attempt that starts (finita: the run got to the end, it is not repeated until the text changes)."""
        f = originale.firma(template)
        voce = self.provati.setdefault((area, template.get("name")), {"ultima": None, "quando": {}})  # it: key
        if finita:
            voce["ultima"] = f
        else:
            voce["quando"][f] = self.ora()  # it: key

    def _rimanda(self, area, template):
        """The run was stopped by real work: it does not count as tried, it is tried again after RIMANDA_S."""
        f = originale.firma(template)
        voce = self.provati.setdefault((area, template.get("name")), {"ultima": None, "quando": {}})  # it: key
        voce["ultima"] = None
        voce["quando"].pop(f, None)  # it: key
        voce["fino"] = self.ora() + RIMANDA_S

    def giro(self):
        """A check: the first module to shorten, if LM Studio is idle. Returns (area, module, outcome) or None."""
        cfg = self.cfg() or {}
        if not self.libero():
            return None
        for area, store in self.moduli():
            if sistema.is_locked(area):
                continue
            try:
                moduli = store.list()
            except ValueError:  # broken store of the modules: the page says so, here there is nothing to shorten
                continue
            for t in moduli:
                if not isinstance(t.get("prompt_auto"), bool) and cfg.get("prompt_auto") is not True:
                    continue  # off, without asking LM Studio anything
                modello = self.modello(t)
                if not modello:
                    continue
                si, _ = da_fare(t, area, cfg, self.cloud(modello), self.provati, self.ora())
                if not si:
                    continue
                self._segna(area, t)
                self._corsa = threading.Event()
                self._base = self.lavoro()[1] if self.lavoro else None
                self._occupato = False
                fine = None
                try:
                    for ev in self.accorcia(t, store, area, modello):
                        if ev.get("event") in ("done", "error"):
                            fine = ev
                finally:
                    self._base = None
                self._presi = None  # the tests took places: the count starts again from now
                if self._occupato and (not fine or fine.get("event") == "error"):
                    self._rimanda(area, t)
                    self.log(lingua.t("[public] module {name}: automatic shortening stopped, work arrived from the page or "
                                      "from the API (nothing saved): it is tried again in {n} minutes", name=t["name"],
                                      n=RIMANDA_S // 60))
                    esito = "rimandato"
                else:
                    esito = self._esito(t, fine)
                    if esito != "errore":  # it: stored value
                        self._segna(area, t, finita=True)
                self.ultimo = (area, t["name"], esito)
                return self.ultimo
        return None

    def _esito(self, t, fine):
        nome = t["name"]
        if not fine or fine.get("event") == "error":
            motivo = (fine or {}).get("message") or lingua.t("interrupted##run")
            self.log(lingua.t("[public] module {name}: automatic shortening failed ({why})", name=nome, why=motivo))
            return "errore"  # it: stored value
        r = fine.get("rapporto") or {}
        if fine.get("applicato"):
            tot = r.get("totali") or {}
            self.log(lingua.t("[public] module {name}: shortened on its own, {old} → {new} tokens (−{pct}%), {n} examples",
                              name=nome, old=tot.get("token_prima"), new=tot.get("token_dopo"),  # it: key
                              pct=tot.get("percento"), n=(r.get("esempi") or {}).get("finale")))
            return "applicato"
        self.log(lingua.t("[public] module {name}: automatic shortening without changes ({why})", name=nome,
                          why="; ".join(r.get("note") or [])[:200] or lingua.t("no checked change")))
        return "niente"  # it: stored value
