"""Rule of the home network for the blocks that open connections to the outside (the Video, which makes ffmpeg read an
http, rtsp or rtmp address: see also video_rete.py for the hops it makes by itself): the same as the HTTP block
(http_fetch in the program) and the Browser (browser_rete). The addresses of this PC and of the home network only with
"HTTP requests to the home network" on, and never on the ports of LM Studio and of the program. udp and rtp do not count:
there ffmpeg only listens, it calls nobody.

The parts (ammessi, connessione, Guardia...) are used by http_fetch too. scarica_get() serves the blocks that download a
file (Depth, Brain activity): it connects to the IP just checked (no second DNS resolution between check and connection:
"DNS rebinding" does not get through), follows the redirects checking every hop, has a TOTAL maximum time, stops if the
flow is canceled and refuses a body shorter than the Content-Length (truncated file)."""
import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
from urllib.parse import quote, urljoin, urlsplit

from lingua import carry, t

from . import browser_rete

PORTE = {"http": 80, "https": 443, "rtsp": 554, "rtmp": 1935, "rtmps": 443}  # protocols that connect to a server


def indirizzi(host, port):
    """IPs the name leads to (pure with respect to the network only for the tests: the DNS resolution can be injected)."""
    return [ipaddress.ip_address(info[4][0].split("%")[0])
            for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def ammessi(url, allow_local, deny_ports=(), risolvi=indirizzi, per=None):
    """The IPs a connection can be made to for an address, all already checked (localhost is ::1 and 127.0.0.1: a service
    can listen on only one of them). Readable ValueError if the address is not allowed; [] for udp/rtp and the other schemes.
    per: what the address is for, as the message says it (default "read it")."""
    parti = urlsplit(str(url))
    schema = parti.scheme.casefold()
    if schema not in PORTE:
        return []
    host, port = parti.hostname, parti.port or PORTE[schema]
    try:
        ips = list(dict.fromkeys(risolvi(host, port)))
    except (OSError, UnicodeError, ValueError):
        raise ValueError(t("address not found ({host})", host=host)) from None
    if any(not ip.is_global for ip in ips):
        if not allow_local:
            raise ValueError(t('{host} is an address of this PC or of the home network: to {action} turn on "HTTP '
                               'requests to the home network" in the program', host=host, action=per or t("read it")))
        if port in set(deny_ports or ()):
            raise ValueError(t("port {port} belongs to LM Studio or to this program: in the flows the decision models "
                               "are used with the modules", port=port))
    return ips


def controlla_url(url, allow_local, deny_ports=(), risolvi=indirizzi):
    """Raises ValueError (readable) if the address is not allowed; for udp/rtp and the other schemes it does nothing.
    Returns the first checked IP (text) or None."""
    ips = ammessi(url, allow_local, deny_ports, risolvi)
    return str(ips[0]) if ips else None


def percorso_richiesta(parti):
    """Path and query of an address (urlsplit) ready for the request: accents and spaces written by hand (?q=a b) are
    encoded, all the rest, also what is already encoded (%20), stays as it is."""
    percorso = (parti.path or "/") + (f"?{parti.query}" if parti.query else "")
    return re.sub(r"[^\x21-\x7e]+", lambda m: quote(m.group()), percorso)


def rimando(url, location):
    """The address of a redirect. The headers arrive in latin-1: a Location with accents in UTF-8 is read again."""
    try:
        location = location.encode("latin-1").decode("utf-8")
    except UnicodeError:
        pass
    return urljoin(url, location)


class _Fissata(http.client.HTTPConnection):
    """Connection to the IPs already checked, the first one that answers (no second DNS resolution). presa stays also
    when http.client forgets its sock (response with Connection: close): Guardia needs it to close the connection."""

    def __init__(self, host, port, ips, timeout, **k):
        super().__init__(host, port, timeout=timeout, **k)
        self._ips, self.presa = ips, None

    def connect(self):
        presa, errore = browser_rete.collega(self._ips, self.port, self.timeout)
        if presa is None:
            if isinstance(errore, ConnectionRefusedError):
                raise ConnectionRefusedError(t("connection refused: no program answers on {address}",
                                               address=f"{self.host}:{self.port}"))
            raise errore
        presa.settimeout(self.timeout)
        presa.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sock = self.presa = presa


class _FissataS(_Fissata, http.client.HTTPSConnection):
    def __init__(self, host, port, ips, timeout):
        super().__init__(host, port, ips, timeout, context=ssl.create_default_context())

    def connect(self):
        _Fissata.connect(self)
        self.sock = self.presa = self._context.wrap_socket(self.sock, server_hostname=self.host,  # certificate checked
                                                           do_handshake_on_connect=False)         # against the name
        self.sock.do_handshake()


def connessione(parti, ips, timeout):
    """http(s) connection to the IPs given by ammessi() for that address (urlsplit)."""
    classe = _FissataS if parti.scheme.casefold() == "https" else _Fissata
    return classe(parti.hostname, parti.port or PORTE[parti.scheme.casefold()], ips, timeout)


class Guardia:
    """TOTAL maximum time and Stop of a request. The timeout of the socket applies to every read: a server that sends
    a byte now and then renews it forever. A thread closes the socket when "secondi" have passed or annullato() becomes
    true: the current read ends at once and motivo says why (whoever reads looks at it, also without an exception), fermata
    that it was canceled.

        with Guardia(120, annullato) as guardia:
            guardia.segui(conn)     # for every connection, also after a redirect"""
    OGNI = 0.2

    def __init__(self, secondi, annullato=None):
        self.secondi, self.motivo, self.fermata = secondi, "", False
        self._annullato, self._conn = annullato or (lambda: False), None
        self._fine, self._finito = time.monotonic() + secondi, threading.Event()

    def __enter__(self):
        threading.Thread(target=carry(self._veglia), daemon=True).start()
        return self

    def __exit__(self, *_):
        self._finito.set()

    def segui(self, conn):
        self._conn = conn
        self._guarda()
        if self.motivo:
            raise ValueError(self.motivo)

    def _guarda(self):
        if not self.motivo:
            self.fermata = bool(self._annullato())
            self.motivo = t("canceled##request") if self.fermata else \
                t("stopped: more than {s} s in all", s=f"{self.secondi:g}") if time.monotonic() > self._fine else ""

    def _veglia(self):
        while not self._finito.wait(max(0.0, min(self.OGNI, self._fine - time.monotonic())) if not self.motivo else 0.05):
            self._guarda()
            presa = getattr(self._conn, "presa", None)
            if self.motivo and presa is not None:
                try:
                    socket.socket.shutdown(presa, socket.SHUT_RDWR)  # the socket under the TLS: it wakes up the reader
                except (OSError, ValueError):
                    pass


def scarica_get(url, scrivi, *, allow_local=False, deny_ports=(), byte_max, tempo_max=300.0, timeout=30.0,
                annullato=lambda: False, redirect_max=3, accept="*/*", risolvi=indirizzi, orologio=time.monotonic):
    """GET of an http(s) file: passes the pieces to scrivi(bytes) and returns the Content-Type. Readable ValueError for
    every problem: address not allowed, HTTP error, too large, too slow, canceled, truncated."""
    with Guardia(tempo_max, annullato) as guardia:
        try:
            return _scarica(url, scrivi, guardia, allow_local, deny_ports, byte_max, tempo_max, timeout, annullato,
                            redirect_max, accept, risolvi, orologio)
        except ValueError:
            if guardia.fermata:  # stopped during a read: that is the reason, not the missing piece
                raise ValueError(t("download canceled")) from None
            if guardia.motivo:
                raise ValueError(t("download too slow (more than {s} s)", s=f"{tempo_max:g}")) from None
            raise


def _scarica(url, scrivi, guardia, allow_local, deny_ports, byte_max, tempo_max, timeout, annullato, redirect_max, accept,
             risolvi, orologio):
    fine = orologio() + tempo_max
    for _ in range(redirect_max + 1):
        parti = urlsplit(url)
        if parti.scheme not in ("http", "https") or not parti.hostname:
            raise ValueError(t("the address must start with http:// or https://"))
        conn = connessione(parti, ammessi(url, allow_local, deny_ports, risolvi), timeout)
        guardia.segui(conn)
        try:
            conn.request("GET", percorso_richiesta(parti), headers={"User-Agent": "HomeDecideck", "Accept": accept})
            r = conn.getresponse()
            if r.status in (301, 302, 303, 307, 308) and r.getheader("Location"):
                url = rimando(url, r.getheader("Location"))
                continue
            if r.status >= 400:
                raise ValueError(t("the address gives error {code}", code=r.status))
            atteso = r.getheader("Content-Length")
            atteso = int(atteso) if atteso and atteso.isdigit() else None
            if atteso is not None and atteso > byte_max:
                raise ValueError(t("file too large (more than {mb} MB)", mb=byte_max // 2 ** 20))
            letti = 0
            while True:
                if annullato():
                    raise ValueError(t("download canceled"))
                if orologio() > fine:
                    raise ValueError(t("download too slow (more than {s} s)", s=f"{tempo_max:g}"))
                # read1: the bytes already arrived (up to 1 MB) without waiting for the whole piece, so maximum time and
                # cancellation are checked also with a server that sends one byte at a time
                pezzo = r.read1(1 << 20) if atteso is None else r.read1(min(1 << 20, max(atteso - letti, 1)))
                if not pezzo:
                    break
                letti += len(pezzo)
                if letti > byte_max:
                    raise ValueError(t("file too large (more than {mb} MB)", mb=byte_max // 2 ** 20))
                scrivi(pezzo)
                if atteso is not None and letti >= atteso:
                    break
            if atteso is not None and letti < atteso:
                raise ValueError(t("truncated file ({n} bytes of {total})", n=letti, total=atteso))
            return r.getheader("Content-Type") or ""
        except (OSError, http.client.HTTPException) as exc:
            raise ValueError(t("file not downloaded: {error}", error=type(exc).__name__)) from None
        finally:
            conn.close()
    raise ValueError(t("too many redirects##download"))
