"""The network of ffmpeg for the Video block, with the same rule as the HTTP block. Checking only the address written in
the block is not enough: ffmpeg resolves the name again, follows the redirects and opens by itself the segments of an HLS
playlist, and any server can send it to a camera or to the home router.

So http, https and rtmps go through a small local proxy (FiltroHTTP, given to ffmpeg with the http_proxy variable):
every connection, also after a redirect or for a segment, is checked like the first one and goes to the IP just checked.
rtsp and rtmp do not use proxies: the address is checked first (rete.controlla_url in video.py) and, if the rtsp server
sends elsewhere, the new address is read from the log of ffmpeg (rimando_vietato). udp and rtp only listen."""
import os
import re
import socket
from urllib.parse import urlsplit

from lingua import t

from . import browser_rete, rete

SCHEMI_PROXY = ("http", "https", "rtmps")
TESTA_MAX = 64 * 1024
RIMANDO_RE = re.compile(r"Redirecting to (\S+)", re.I)
CONNESSIONE_RE = re.compile(rb"(?im)^(?:proxy-connection|connection|proxy-authorization)[ \t]*:.*\r\n")


class FiltroHTTP(browser_rete.Filtro):
    """The filter of the Browser (check, connection to the checked IP, copy of the data) that speaks HTTP instead of SOCKS:
    GET http://host/... or CONNECT host:port. One request per connection: the response closes it and ffmpeg opens
    another one, which is checked again."""

    def _cliente(self, c):
        up = None
        try:
            c.settimeout(browser_rete.CONNECT_TIMEOUT)
            testa = b""
            while b"\r\n\r\n" not in testa:
                pezzo = c.recv(65536)
                if not pezzo or len(testa) > TESTA_MAX:
                    return
                testa += pezzo
            riga, _, resto = testa.partition(b"\r\n")
            intestazioni, _, dopo = resto.partition(b"\r\n\r\n")
            metodo, indirizzo, versione = riga.decode("latin-1").split(" ", 2)
            tunnel = metodo.upper() == "CONNECT"
            parti = urlsplit(f"//{indirizzo}" if tunnel else indirizzo)
            if not parti.hostname or not (tunnel or parti.scheme.casefold() == "http"):
                return self._risponde(c, 400, t("invalid request"))
            host, porta = parti.hostname, parti.port or (443 if tunnel else 80)
            ips, rifiuto = browser_rete.controlla(host, porta, self.allow_local, self.deny_ports, pagina=False)
            if not rifiuto and porta in self._sempre and any(not ip.is_global for ip in ips):
                rifiuto = (0, lambda: t("port {port} belongs to this program", port=porta))
            if rifiuto:
                self._ricorda(host, rifiuto[1])
                return self._risponde(c, 403, t("forbidden"))
            up, _ = browser_rete.collega(ips, porta)  # only the IPs already checked
            if up is None:
                self._ricorda(host, lambda: t("the server does not respond ({address})", address=f"{host}:{porta}"))
                return self._risponde(c, 502, t("the server does not respond"))
            up.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if tunnel:
                c.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
            else:
                percorso = (parti.path or "/") + (f"?{parti.query}" if parti.query else "")
                up.sendall(f"{metodo} {percorso} {versione}\r\nConnection: close\r\n".encode("latin-1")
                           + CONNESSIONE_RE.sub(b"", intestazioni + b"\r\n") + b"\r\n")
            if dopo:
                up.sendall(dopo)
            self._ponte(c, up)
        except (OSError, ValueError, UnicodeError):
            pass
        finally:
            for s in (c, up):
                if s is not None:
                    try:
                        s.close()
                    except OSError:
                        pass

    @staticmethod
    def _risponde(c, codice, motivo):
        c.sendall(f"HTTP/1.1 {codice} {motivo}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode("ascii", "replace"))

    def ultimo_motivo(self):
        """The reason of the last refusal, of any address, or "" if there was none."""
        with self._lock:
            return max(self.rifiuti.values(), key=lambda m: m[1])[0]() if self.rifiuti else ""


class Passaggio:
    """The network of one extraction: environment for ffmpeg (None if the proxy is not needed) and reason of a refusal. Used
    with "with"."""

    def __init__(self, tipo, valore, allow_local, deny_ports):
        self._regola = bool(allow_local), frozenset(deny_ports or ())
        self._schema = urlsplit(valore).scheme.casefold() if tipo == "rete" else ""  # it: key
        self._filtro, self.ambiente, self._rimando = None, None, ""

    def __enter__(self):
        if self._schema in SCHEMI_PROXY:
            self._filtro = FiltroHTTP(*self._regola, set())
            # without no_proxy: an exception written on the PC would bypass the filter
            self.ambiente = {k: v for k, v in os.environ.items() if k.casefold() not in ("http_proxy", "no_proxy")}
            self.ambiente["http_proxy"] = f"http://127.0.0.1:{self._filtro.porta}"
        return self

    def __exit__(self, *_):
        if self._filtro:
            self._filtro.chiudi()

    def riga(self, testo):
        """A line of the log of ffmpeg: True if it says it is going where it must not (rtsp sent into the home network)."""
        m = RIMANDO_RE.search(testo) if self._schema == "rtsp" else None
        if m and not self._rimando:
            try:
                rete.controlla_url(m.group(1), *self._regola)
            except ValueError as exc:
                self._rimando = str(exc)
        return bool(self._rimando)

    @property
    def motivo(self):
        return self._rimando or (self._filtro.ultimo_motivo() if self._filtro else "")
