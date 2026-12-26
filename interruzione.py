"""Work interrupted by whoever asked for it: the page was closed, Stop was pressed or the network went down.

Interruzione is used like a threading.Event (is_set, set, wait) and it also closes the connections to LM Studio entrusted to
it: a generation of minutes ends right away and frees the slot, instead of running to the end for nobody. Whoever was waiting
for the answer receives Interrotto (a ValueError: for a flow it is the error of that block)."""
import contextlib
import socket
import threading

from lingua import N_, t

MOTIVO = N_("interrupted by whoever asked for it (page closed or Stop)")


class Interrotto(ValueError):
    def __init__(self):
        super().__init__(t(MOTIVO))


class Interruzione:
    def __init__(self):
        self._evento, self._lock, self._prese = threading.Event(), threading.Lock(), set()
        self.is_set, self.wait = self._evento.is_set, self._evento.wait

    def set(self):
        with self._lock:
            self._evento.set()
            prese = list(self._prese)
        for presa in prese:
            with contextlib.suppress(OSError):
                presa.shutdown(socket.SHUT_RDWR)  # wakes up whoever is reading; they do the closing

    @contextlib.contextmanager
    def tiene(self, conn):
        """with fermo.tiene(conn): request and answer. conn is an http.client.HTTPConnection not yet opened."""
        if self.is_set():
            raise Interrotto()
        conn.connect()
        presa = conn.sock
        with self._lock:
            self._prese.add(presa)
            tardi = self.is_set()  # stopped while it was opening
        try:
            if tardi:
                raise Interrotto()
            yield
        except Exception:
            if self.is_set():  # we closed the connection ourselves: it is not LM Studio failing to respond
                raise Interrotto() from None
            raise
        finally:
            with self._lock:
                self._prese.discard(presa)
