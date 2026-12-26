"""The body of a request to the proxy, read before knowing whether the sender knows the password: anybody with the address
can send one, so the memory grows only with the bytes that really arrived and it has a ceiling.

    lunghezza   Content-Length checked: a single number, not negative, within the maximum; no "chunked" bodies (the page and
                the Python client always send the length)
    leggi       the body in stretches of 64 KB: SILENZIO_S without a byte, or slower than RITMO_MIN, and it closes. In all,
                among the requests not yet decrypted, at most TETTO bytes: more than the 32 CSV rows together of the page
                even at 16 MB each, so whoever is working never meets the limit
    scarta      a refused body is read and thrown away (up to SCARTO_MAX): closing right away makes the client lose the
                error message, it only sees "connection interrupted"."""
import contextlib
import socket
import threading
import time

from lingua import t

TRATTO = 64 * 1024
SILENZIO_S = 120                  # from a phone with a poor network the bytes arrive slowly, but they arrive
INIZIO_S, RITMO_MIN = 300, 4096   # time in all: 5 minutes plus one second every 4 KB (16 MB: over an hour)
TETTO = 40 * 16 * 1024 * 1024
SCARTO_MAX, SCARTO_S = 64 * 1024 * 1024, 60


class NonValido(Exception):
    """The request is refused: status and reason for the client."""

    def __init__(self, status, motivo):
        super().__init__(motivo)
        self.status, self.motivo = status, motivo


def lunghezza(headers, massimo):
    if headers.get("Transfer-Encoding"):
        raise NonValido(411, t("Content-Length is needed: bodies in chunks (chunked) are not accepted"))
    valori = {v.strip() for v in headers.get_all("Content-Length") or []}
    if not valori:
        return 0
    testo = valori.pop()
    if valori or not (testo.isascii() and testo.isdigit()):
        raise NonValido(400, t("invalid Content-Length"))
    if len(testo) > 15 or int(testo) > massimo:
        raise NonValido(413, t("request too large: at most {mb} MB encrypted, about {images} MB of images",
                               mb=massimo // (1024 * 1024), images=massimo * 9 // 16 // (1024 * 1024)))
    return int(testo)


class Memoria:
    """The bytes of the bodies on their way in, all together."""

    def __init__(self, tetto=TETTO):
        self.tetto, self.usati, self._lock = tetto, 0, threading.Lock()

    def aggiungi(self, n):
        with self._lock:
            if self.usati + n > self.tetto:
                raise NonValido(503, t("too many large requests together: try again in a moment"))
            self.usati += n

    def togli(self, n):
        with self._lock:
            self.usati -= n


MEMORIA = Memoria()  # one for the program: the home page and the tunnel's one together


@contextlib.contextmanager
def leggi(rfile, presa, n, memoria=MEMORIA, orologio=time.monotonic):
    """with leggi(rfile, presa, n) as corpo: its bytes count in the memory until you leave the block."""
    corpo, prima, scadenza = bytearray(), presa.gettimeout(), orologio() + INIZIO_S + n / RITMO_MIN
    try:
        presa.settimeout(SILENZIO_S)
        while len(corpo) < n:
            tratto = rfile.read1(min(TRATTO, n - len(corpo)))
            if not tratto:
                raise NonValido(400, t("incomplete request"))
            memoria.aggiungi(len(tratto))
            corpo += tratto
            if orologio() > scadenza:
                raise NonValido(408, t("request too slow"))
        presa.settimeout(prima)
        yield corpo
    except TimeoutError:
        raise NonValido(408, t("request stopped halfway")) from None
    finally:
        memoria.togli(len(corpo))


def scarta(presa, massimo=SCARTO_MAX, secondi=SCARTO_S):
    """After the answer to an unread body: the writing side is closed and what is still arriving is thrown away."""
    fine, secchio = time.monotonic() + secondi, bytearray(TRATTO)
    with contextlib.suppress(OSError):
        presa.shutdown(socket.SHUT_WR)
        while massimo > 0 and (resta := fine - time.monotonic()) > 0:
            presa.settimeout(min(resta, 10))
            letti = presa.recv_into(secchio)
            if not letti:
                return
            massimo -= letti
