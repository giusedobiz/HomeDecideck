"""Network to the cloud APIs: connections kept open and as many requests together as the provider can take.

Measured on 26/10/2026 on Inception (api.inceptionlabs.ai, behind CloudFront), requests of ~1,000 tokens:
- a new connection for each call (urllib, as before) 760 ms median, on the same connection 604 ms;
- 8, 16 and 32 requests together go through; right after, another 32 and 50 come back as 429 "Request or spending limit
  exceeded", without Retry-After or limit headers, and it unblocks by itself in 40-60 s (on 25/10, with ~480,000 tokens
  per minute, in about 2 minutes);
- the server works 0.5-1.3 s (x-process-time header), the network adds 0.3-0.4 s.
So:
    Connessioni  HTTP(S) connections kept open and used again, per host (no TLS handshake at each call)
    Limite       requests together towards a provider, adaptive: it starts from the declared maximum (the provider's
                 parallel requests); on a 429 it halves and pauses ALL the provider's requests (2 s, then
                 double at each 429 in a row, up to 30 s), then it goes up again: fast up to where it worked, slow beyond;
                 plus the declared requests per minute. A Retry-After stops only the model that got it
    invia        one request with its retries: a 429 does not make it fail while the wait stays within ATTESA_429_MAX_S
                 (it waits for the pause and starts again; if the provider asks for more it leaves at once). The time in
                 the queue does not count while the provider answers; 500/502/503 are tried again RIPROVE_5XX times
    limite       the Limite of a provider (one per id, for the whole process)
No dependency on the program: it is tested with a fake server."""
import contextlib
import http.client
import json
import math
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque

from lingua import t

__all__ = ["VITA_S", "MAX_LIBERE", "PAUSA_429_S", "ATTESA_429_MAX_S", "RIPROVE_5XX", "Connessioni", "Limite", "invia",
           "limite", "limiti"]

VITA_S = 25.0               # a connection idle for longer than this is closed (servers close it after ~60 s of silence)
MAX_LIBERE = 64             # free connections kept per host
PAUSA_429_S = (2.0, 30.0)   # pause after a 429: the first one, then double at each 429 in a row, up to this
ATTESA_429_MAX_S = 150      # a request refused with 429 tries again for at most this long, then leaves with the 429
CODA_MAX_S = 600            # in the queue behind others the provider serves: beyond this, whoever asked no longer waits
PAUSA_MAX_S = 600           # a longer Retry-After (daily quota finished) is still tried again after 10 minutes
RIPROVE_5XX = 3             # 500/502/503: waits of 1, 2 and 4 seconds
CONGESTIONE = (502, 503)    # under load the provider answers this way too: the limit goes down, without long pauses
_STALE = (http.client.RemoteDisconnected, http.client.BadStatusLine, ConnectionResetError, BrokenPipeError,
          ConnectionAbortedError)


# ---------------------------------------------------------------- connections kept open
class Connessioni:
    """HTTP(S) connections used again per host: the last free one is taken (the warmest), one idle for more than vita_s is
    closed, at most max_libere per host. A reused connection that the server had already closed is made new once (it
    happens before the request arrives). With a system proxy (HTTPS_PROXY) it goes through urllib."""

    def __init__(self, vita_s=VITA_S, max_libere=MAX_LIBERE, orologio=time.monotonic, contesto_ssl=None):
        self.vita_s, self.max_libere, self.orologio = vita_s, max_libere, orologio
        self._ssl = contesto_ssl or ssl.create_default_context()
        self._libere, self._lock = {}, threading.Lock()
        self.aperte = self.riusate = 0  # since the start: for the tests and the measurements

    def _prendi(self, chiave, timeout):
        scadute = []
        with self._lock:
            pila = self._libere.get(chiave) or []
            while pila:
                conn, quando = pila.pop()
                if self.orologio() - quando <= self.vita_s:
                    self.riusate += 1
                    break
                scadute.append(conn)
            else:
                conn = None
            if conn is None:
                self.aperte += 1
        for vecchia in scadute:
            vecchia.close()
        if conn is not None:
            conn.timeout = timeout
            if conn.sock is not None:
                conn.sock.settimeout(timeout)
            return conn, True
        schema, host, porta = chiave
        if schema == "https":
            return http.client.HTTPSConnection(host, porta, timeout=timeout, context=self._ssl), False
        return http.client.HTTPConnection(host, porta, timeout=timeout), False

    def _rendi(self, chiave, conn):
        with self._lock:
            pila = self._libere.setdefault(chiave, [])
            if len(pila) < self.max_libere:
                pila.append((conn, self.orologio()))
                return
        conn.close()

    def libere(self, host=None):
        with self._lock:
            return sum(len(p) for k, p in self._libere.items() if host is None or k[1] == host)

    def chiudi(self):
        with self._lock:
            tutte = [c for pila in self._libere.values() for c, _ in pila]
            self._libere.clear()
        for conn in tutte:
            conn.close()

    _proxy = (-math.inf, {})  # (when, system proxies): on Windows getproxies reads the registry, not at each call

    def _con_proxy(self, parti):
        quando, proxy = Connessioni._proxy
        if self.orologio() - quando > 60:
            proxy = urllib.request.getproxies()
            Connessioni._proxy = (self.orologio(), proxy)
        return bool(proxy.get(parti.scheme)) and not urllib.request.proxy_bypass(parti.hostname or "")

    def richiesta(self, metodo, url, corpo=None, intestazioni=None, timeout=120):
        """(status, body in bytes, headers {lowercase name: value}). Network errors: OSError/HTTPException."""
        parti = urllib.parse.urlsplit(url)
        if parti.scheme not in ("http", "https") or not parti.hostname:
            raise ValueError(t("address not valid: {url}", url=url))
        if self._con_proxy(parti):
            return self._urllib(metodo, url, corpo, intestazioni, timeout)
        chiave = (parti.scheme, parti.hostname, parti.port or (443 if parti.scheme == "https" else 80))
        percorso = (parti.path or "/") + (f"?{parti.query}" if parti.query else "")
        for tentativo in range(2):
            conn, riusata = self._prendi(chiave, timeout)
            try:
                conn.request(metodo, percorso, body=corpo, headers=intestazioni or {})
                resp = conn.getresponse()
                raw = resp.read()
            except _STALE:
                conn.close()
                if riusata and tentativo == 0:
                    continue  # the server had closed it while it was idle: a new one
                raise
            except BaseException:
                conn.close()
                raise
            testa = {k.lower(): v for k, v in resp.getheaders()}
            if resp.will_close:
                conn.close()
            else:
                self._rendi(chiave, conn)
            return resp.status, raw, testa
        raise ConnectionError(t("connection closed by the server"))  # never reached

    @staticmethod
    def _urllib(metodo, url, corpo, intestazioni, timeout):
        req = urllib.request.Request(url, data=corpo, headers=intestazioni or {}, method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read(), {k.lower(): v for k, v in resp.headers.items()}
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), {k.lower(): v for k, v in (exc.headers or {}).items()}


# ---------------------------------------------------------------- requests together, adaptive
class Limite:
    """How many requests to send together to a provider (see the comment of the module). A single cut per wave: requests
    started before the last cut and refused after it do not cut again (with 50 in flight and 50 refused the limit goes to
    25, not to 1). After a cut it goes up by one at each good answer (double at each round) up to `soglia`, half of how
    many were in flight at the first 429 of the wave, then by one every `limite` good answers."""

    def __init__(self, massimo, al_minuto=None, orologio=time.monotonic):
        self.orologio = orologio
        self.cond = threading.Condition()
        self.massimo = self.limite = self.soglia = max(1, int(massimo))
        self.al_minuto = int(al_minuto) if al_minuto else None
        self.in_corso = self.buone = self.respinte = self.picco = 0
        self.pausa_fino, self.pausa_s, self.taglio = 0.0, 0.0, -math.inf
        self.pause_di = {}    # pause asked by the provider (Retry-After) for one model: the others go on
        self.di_fila = False  # the last outcome was a 429 (the pauses double)
        self.serie_da = 0.0   # since when it has answered only 429
        self._partenze = deque()

    def configura(self, massimo, al_minuto=None):
        """New declared values (Cloud tab): the limit adapts without losing the state of the pauses."""
        massimo = max(1, int(massimo))
        with self.cond:
            if massimo != self.massimo:
                salito = massimo > self.massimo
                self.massimo = massimo
                self.limite = massimo if salito and not self._in_pausa() else min(self.limite, massimo)
                self.soglia = min(max(self.soglia, 1), massimo)
            self.al_minuto = int(al_minuto) if al_minuto else None
            self.cond.notify_all()

    def _in_pausa(self):
        return self.orologio() < self.pausa_fino

    def entra(self, scadenza=None, attesa_max=None, chi=None):
        """Waits for a place: pause over (everyone's and that of the model `chi`), fewer than `limite` in flight, under the
        requests per minute. Returns the starting instant (for esce). TimeoutError if the place does not come by `scadenza`
        (also: pause beyond it). Without scadenza, attesa_max is how long to stay in the queue while the provider answers
        only 429; while it serves the others the turn is waited for, up to CODA_MAX_S."""
        with self.cond:
            arrivo, fissa = self.orologio(), scadenza
            while True:
                ora = self.orologio()
                attesa = None
                pausa = max(self.pausa_fino, self.pause_di.get(chi, 0.0))
                if fissa is None and attesa_max is not None:
                    scadenza = max(arrivo, self.serie_da) + attesa_max if self.di_fila else arrivo + max(CODA_MAX_S, attesa_max)
                    if pausa - ora > attesa_max:
                        raise TimeoutError(t("provider paused after too many requests"))
                if ora < pausa:
                    attesa = pausa - ora
                elif self.in_corso < self.limite:
                    while self._partenze and self._partenze[0] <= ora - 60:
                        self._partenze.popleft()
                    if not self.al_minuto or len(self._partenze) < self.al_minuto:
                        break
                    attesa = self._partenze[0] + 60 - ora
                if scadenza is not None:
                    resta = scadenza - ora
                    if resta <= 0 or (attesa is not None and attesa > resta):  # pause or minute beyond the deadline
                        raise TimeoutError(t("provider paused after too many requests"))
                    attesa = resta if attesa is None else attesa
                self.cond.wait(attesa)
            self.in_corso += 1
            self.picco = max(self.picco, self.in_corso)
            if self.al_minuto:
                self._partenze.append(ora)
            return ora

    def esce(self, partenza, status, ritardo=None, chi=None):
        """Outcome of the request started at `partenza`: 429 (refused), 502/503 (congestion), < 400 (good), other
        (an error that says nothing about the load, also 0 = network error). ritardo: Retry-After in seconds, for the model
        `chi` (None = for all)."""
        with self.cond:
            self.in_corso = max(0, self.in_corso - 1)
            ora = self.orologio()
            if status == 429 or status in CONGESTIONE:
                ondata = partenza >= self.taglio  # started after the last cut: the first refused one of a new wave
                if ondata:
                    # how many were really together: the peak since the last cut (at the exit the others may already have
                    # come back, and counting only those in flight would make the limit collapse)
                    volo = max(1, min(self.limite, self.picco))
                    if not self.di_fila:  # the first wave of a series: so far it worked, it goes back quickly up to half
                        self.soglia = max(1, volo // 2)
                    self.limite = max(1, volo // 2)
                    self.taglio, self.picco = ora, self.in_corso
                if status == 429:
                    self.respinte += 1
                    if ondata:
                        self.pausa_s = min(self.pausa_s * 2, PAUSA_429_S[1]) if self.di_fila else PAUSA_429_S[0]
                    if not self.di_fila:
                        self.di_fila, self.serie_da = True, ora
                    ritardo = min(ritardo or 0, PAUSA_MAX_S)
                    if chi is not None:
                        self.pause_di[chi] = max(self.pause_di.get(chi, 0.0), ora + ritardo)
                        ritardo = 0
                    self.pausa_fino = max(self.pausa_fino, ora + max(self.pausa_s, ritardo))
                self.buone = 0
            elif 0 < status < 400:
                self.di_fila = False
                self.buone += 1
                if self.limite < self.soglia:
                    self.limite, self.buone = self.limite + 1, 0
                elif self.buone >= self.limite and self.limite < self.massimo:
                    self.limite, self.buone = self.limite + 1, 0
            self.cond.notify_all()

    @contextlib.contextmanager
    def posto(self, scadenza=None):
        """with limite.posto() as esito: ...; esito["status"] = status (for the tests)."""
        esito = {"status": 0, "ritardo": None}
        partenza = self.entra(scadenza)
        try:
            yield esito
        finally:
            self.esce(partenza, esito["status"], esito["ritardo"])

    def stato(self):
        with self.cond:
            pausa = max(self.pausa_fino, *self.pause_di.values(), 0.0)
            return {"massimo": self.massimo, "limite": self.limite, "soglia": self.soglia, "in_corso": self.in_corso,
                    "respinte": self.respinte, "pausa_s": round(max(0.0, pausa - self.orologio()), 1),
                    "al_minuto": self.al_minuto}


_LIMITI, _LIMITI_LOCK = {}, threading.Lock()


def limite(chiave, massimo, al_minuto=None):
    """The Limite of provider `chiave` (one for the whole process), updated to the declared values."""
    with _LIMITI_LOCK:
        lim = _LIMITI.get(chiave)
        if lim is None:
            lim = _LIMITI[chiave] = Limite(massimo, al_minuto)
            return lim
    if lim.massimo != max(1, int(massimo)) or lim.al_minuto != (int(al_minuto) if al_minuto else None):
        lim.configura(massimo, al_minuto)
    return lim


def limiti():
    """{key: state} of all the providers used (for the tab and the logs)."""
    with _LIMITI_LOCK:
        tutti = dict(_LIMITI)
    return {k: v.stato() for k, v in tutti.items()}


def _secondi(valore):
    try:
        s = float(valore)
    except (TypeError, ValueError):
        return None
    return s if 0 < s < math.inf else None  # nan and inf: as if it were not there


def invia(connessioni, lim, metodo, url, corpo=None, intestazioni=None, timeout=120, su_riprova=None,
          attesa_max=ATTESA_429_MAX_S, riprove_5xx=RIPROVE_5XX, cancello=None, dormi=time.sleep,
          orologio=time.monotonic, chi=None):
    """One request to the provider: (status, body in bytes, headers). su_riprova(status) at each refused attempt
    (the usage counter counts them). cancello: optional ceiling on all the APIs (context manager). chi: the model,
    for the pauses that concern only it. attesa_max counts from the first 429 of this request.
    Network errors come out as OSError/HTTPException, like urllib."""
    scadenza, errori_5xx, ultimo = None, 0, None
    while True:
        try:
            partenza = lim.entra(scadenza=scadenza, attesa_max=attesa_max, chi=chi)
        except TimeoutError:
            if ultimo is not None:
                return ultimo
            message = t("too many requests to the provider: paused, try again shortly")
            return 429, json.dumps({"error": {"message": message}}, ensure_ascii=False).encode(), {}
        status, ritardo = 0, None
        try:
            with cancello or contextlib.nullcontext():
                status, raw, testa = connessioni.richiesta(metodo, url, corpo, intestazioni, timeout)
            ritardo = _secondi(testa.get("retry-after"))
        finally:
            lim.esce(partenza, status, ritardo, chi)
        ultimo = (status, raw, testa)
        if status == 429:
            ora = orologio()
            scadenza = scadenza or ora + attesa_max
            if ora >= scadenza or (ritardo or 0) > scadenza - ora:  # the provider asks for more than is waited
                return ultimo
            if su_riprova:
                su_riprova(status)
            continue  # entra() waits for the provider's pause
        if status in (500, 502, 503) and errori_5xx < riprove_5xx:
            errori_5xx += 1
            if su_riprova:
                su_riprova(status)
            dormi(min(ritardo or 2 ** (errori_5xx - 1), 10))
            continue
        return ultimo
