"""HTTP connection to LM Studio, a single one for the whole program (evaluations, LLMs, model lists, loading).

Measured on 26/12/2026 on Windows: opening a connection with socket.create_connection and a timeout costs 12-15 ms median
even towards 127.0.0.1 (in some processes, not in all); opened without a timeout, or as here (non-blocking connect and
waiting with select), 0.15 ms. An evaluation through the proxy goes from 15 to about 2 ms on top of the model.
LM Studio is usually on this PC, but it can be an address of the home network: the connection waits at most
CONNESSIONE_MAX_S, then the requested timeout applies (None = none, for loading).

Each request opens its own connection: using them again would save another 0.25 ms, but a connection closed by LM
Studio right while the request leaves does not say whether the evaluation was done or not."""
import http.client
import os
import select
import socket

from lingua import t

CONNESSIONE_MAX_S = 5.0


def _errore(codice):
    """The right exception for an error code of the connect (ConnectionRefusedError, TimeoutError...)."""
    if os.name == "nt":
        return OSError(None, t("connection failed"), None, codice)
    return OSError(codice, os.strerror(codice))


def apri(host, porta, timeout=None):
    """A TCP socket connected to host:porta, with the requested timeout for reads and writes."""
    attesa = CONNESSIONE_MAX_S if timeout is None else min(timeout, CONNESSIONE_MAX_S)
    ultimo = None
    for famiglia, tipo, proto, _, indirizzo in socket.getaddrinfo(host, porta, type=socket.SOCK_STREAM):
        presa = socket.socket(famiglia, tipo, proto)
        try:
            presa.setblocking(False)
            codice = presa.connect_ex(indirizzo)
            if codice:  # in progress: ready for writing = connected, among the exceptions = refused (Windows)
                _, pronta, rotta = select.select([], [presa], [presa], attesa)
                if not pronta and not rotta:
                    raise TimeoutError(t("{address} is not responding", address=f"{host}:{porta}"))
                codice = presa.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if codice:
                    raise _errore(codice)
            presa.settimeout(timeout)
            return presa
        except OSError as exc:
            presa.close()
            ultimo = exc
    raise ultimo or OSError(t("{host}: address not found", host=host))


class Connessione(http.client.HTTPConnection):
    """An HTTPConnection from http.client that opens its socket with the function above."""


    def connect(self):
        self.sock = apri(self.host, self.port, self.timeout)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
