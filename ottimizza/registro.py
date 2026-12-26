"""State in memory of the speed of the modules, for the whole process (the tunnel and the home page share it):
    - one measurement at a time on the whole PC (the models of LM Studio use the same GPU: two measurements together, even
      on different models, would distort each other's times);
    - the pause before measuring again (measurement postponed, or just done);
    - the automatic measurements left incomplete (at the third one "one call" is saved);
    - the suspension of a plan after errors of the groups;
    - the reserved slots: in groups only with LM Studio idle (32 rows of a CSV together: one call each);
    - the running rows of the CSVs: a CSV in parallel does not split the questions, one that goes a row at a time does."""
import threading
import time
from contextlib import contextmanager

__all__ = ["PAUSA_S", "PAUSA_DOPO_S", "MAX_INCOMPLETE", "ERRORI_SOSPENDONO", "SOSPENSIONE_S", "RIGHE_MAX",  # it: names
           "Registro", "REGISTRO"]

PAUSA_S = 120            # measurement postponed (other evaluations running): it is tried again after 2 minutes
PAUSA_DOPO_S = 600       # after an automatic measurement, never another one on the same module and model for 10 minutes
MAX_INCOMPLETE = 3
ERRORI_SOSPENDONO = 3    # fallbacks in a row that suspend a plan
SOSPENSIONE_S = 600
PARALLEL_IGNOTO = 4
RIGHE_MAX = 200          # CSVs remembered to know whether they go one row at a time (the most recent ones)


class Registro:
    def __init__(self, orologio=time.monotonic):
        self.orologio = orologio
        self.cond = threading.Condition()
        self.azzera()

    def azzera(self):
        """Everything from scratch (for the tests)."""
        with self.cond:
            self._misure, self._pause, self._incomplete = set(), {}, {}
            self._errori, self._sospesi, self._prenotati, self._righe = {}, {}, {}, {}
            self.cond.notify_all()

    # ------------------------------------------------------------ one measurement at a time (the GPU is one)
    def inizia(self, model, attesa=0):
        """True if this model can be measured (and from now on it is busy); it waits up to attesa seconds. One measurement
        at a time on ALL the models: d1-3b and span-02 loaded together share the same GPU, and measuring one
        while the other is measured would give distorted times to both."""
        with self.cond:
            if not self.cond.wait_for(lambda: not self._misure, attesa):
                return False
            self._misure.add(model)
            return True

    def fine(self, model):
        with self.cond:
            self._misure.discard(model)
            self.cond.notify_all()

    def in_corso(self, model=None):
        """True if a measurement is running on the PC (on any model: inizia allows only one)."""
        with self.cond:
            return bool(self._misure)

    # ------------------------------------------------------------ pauses and incomplete measurements
    def rimanda(self, chiave, secondi=PAUSA_S):
        with self.cond:
            self._pause[chiave] = self.orologio() + secondi

    def puo_misurare(self, chiave):
        with self.cond:
            fino = self._pause.get(chiave)
            if fino is not None and self.orologio() >= fino:
                del self._pause[chiave]
                fino = None
            return fino is None

    def dimentica(self, area, nome, model=None):
        """Pauses, incomplete measurements, errors and suspensions of the module (of one model or of all) removed: after
        "Remove optimization" the next evaluation measures again at once, as the page says."""
        voluta = lambda k: k[:2] == (area or "generale", nome) and (model is None or k[2] == model)  # noqa: E731
        with self.cond:
            for d in (self._pause, self._incomplete, self._errori, self._sospesi):
                for k in [k for k in d if voluta(k)]:
                    del d[k]

    def incompleta(self, chiave):
        """One more automatic measurement ended without a result because of the time: how many so far."""
        with self.cond:
            self._incomplete[chiave] = self._incomplete.get(chiave, 0) + 1
            return self._incomplete[chiave]

    def conclusa(self, chiave):
        with self.cond:
            self._incomplete.pop(chiave, None)

    # ------------------------------------------------------------ errors of the groups
    def esito_gruppi(self, chiave, ok):
        """Outcome of a run in groups. True if the plan is suspended right now (for the log)."""
        with self.cond:
            if ok:
                self._errori.pop(chiave, None)
                return False
            self._errori[chiave] = self._errori.get(chiave, 0) + 1
            if self._errori[chiave] >= ERRORI_SOSPENDONO:
                self._errori.pop(chiave, None)
                self._sospesi[chiave] = self.orologio() + SOSPENSIONE_S
                return True
            return False

    def sospeso(self, chiave):
        with self.cond:
            fino = self._sospesi.get(chiave)
            if fino is not None and self.orologio() >= fino:
                del self._sospesi[chiave]
                fino = None
            return fino is not None

    # ------------------------------------------------------------ slots
    @contextmanager
    def prenota(self, model, voluti, parallel, attivi):
        """How many groups this evaluation can send together: all the wanted ones (within the slots) only with LM Studio
        IDLE; with other evaluations running (attivi: on all the models), reserved, or a measurement running (on
        any model: the GPU is one), one call (1).
        The gain of the plan is measured with the model idle: under load (rows of a CSV together, blocks of a flow)
        the slots are already full, splitting reads the text again in more calls and fills the shared context (checked
        from the page with the fake "user", CSV of 10 rows: with the plan at free slots 1.9 s and 12 full contexts, without
        a plan 1.2 s and 0). It gives the places back at the end."""
        slot = parallel or PARALLEL_IGNOTO
        with self.cond:
            gia = self._prenotati.get(model, 0)
            # idle = nothing running, nothing reserved and no measurement on the WHOLE PC (same GPU for all the models:
            # a CSV on span-02 while d1-3b starts in groups would slow both down)
            occupato = int(attivi or 0) > 0 or any(v > 0 for v in self._prenotati.values()) or bool(self._misure)
            presi = 1 if occupato else max(1, min(int(voluti), slot))
            self._prenotati[model] = gia + presi
        try:
            yield presi
        finally:
            with self.cond:
                resto = self._prenotati.get(model, 0) - presi
                if resto > 0:
                    self._prenotati[model] = resto
                else:
                    self._prenotati.pop(model, None)

    def prenotati(self, model):
        with self.cond:
            return self._prenotati.get(model, 0)

    # ------------------------------------------------------------ rows of the CSVs
    @contextmanager
    def riga(self, gruppo):
        """A row of a CSV (the group the page sends for the history) running. It gives True if the CSV goes one row at a
        time: at least one row already finished and never two together. The rows of a CSV in parallel are not split, and
        neither is the first of every CSV (it is not known yet whether the others arrive together): the slots and the
        context are needed by the rows. Without a group (None) it always gives True."""
        if gruppo is None:
            yield True
            return
        with self.cond:
            r = self._righe.pop(gruppo, None) or {"in_corso": 0, "finite": 0, "insieme": False}
            self._righe[gruppo] = r  # at the end: the most recent
            while len(self._righe) > RIGHE_MAX:
                del self._righe[next(iter(self._righe))]
            r["in_corso"] += 1
            r["insieme"] = r["insieme"] or r["in_corso"] > 1
            sequenziale = r["finite"] > 0 and not r["insieme"]
        try:
            yield sequenziale
        finally:
            with self.cond:
                r["in_corso"] -= 1
                r["finite"] += 1


REGISTRO = Registro()
