"""The requests refused by the proxy (without a password, wrong password, malformed) in the program's log: whoever does not
have the password must not be able to fill it. A burst of requests with paths of 60 KB blocked the window for tens of
seconds. The first SUBITO of each period are written one by one, the others in a single line at the end of the period."""
import threading
import time

from lingua import t, tn

SUBITO, PERIODO_S = 5, 60
CHI_MAX, COSA_MAX = 60, 160


def breve(testo, n):
    """At most n characters, without control characters (path and X-Forwarded-For are written by the caller)."""
    testo = "".join(c if c.isprintable() else "?" for c in str(testo)[:n + 1])
    return testo if len(testo) <= n else testo[:n - 1] + "…"


class Rifiuti:
    def __init__(self, log, subito=SUBITO, periodo=PERIODO_S):
        self.log, self.subito, self.periodo = log, subito, periodo
        self._lock = threading.Lock()
        self._inizio, self._quanti, self._ultimo = -periodo, 0, ""

    def segna(self, chi, cosa):
        riga = f"{breve(cosa, COSA_MAX)} ({breve(chi, CHI_MAX)})"
        with self._lock:
            ora = time.monotonic()
            if ora - self._inizio >= self.periodo and self._quanti <= self.subito:
                self._inizio, self._quanti = ora, 0
            self._quanti += 1
            self._ultimo = riga
            if self._quanti == self.subito + 1:  # from the next one on they are only counted: the summary comes at the end
                sveglia = threading.Timer(max(0.0, self._inizio + self.periodo - ora), self._riepilogo)
                sveglia.daemon = True
                sveglia.start()
            if self._quanti > self.subito:
                return
        self.log(t("[public] {text}", text=riga))

    def _riepilogo(self):
        with self._lock:
            altri, ultimo = self._quanti - self.subito, self._ultimo
            self._inizio, self._quanti = time.monotonic(), 0
        self.log(tn("[public] {n} more request refused in {s} s; the last one: {last}",
                    "[public] {n} more requests refused in {s} s; the last one: {last}", altri, s=round(self.periodo),
                    last=ultimo))
