"""Network filter of the Browser block: a local SOCKS5 proxy for every policy, given to every context of Chrome
(Target.createBrowserContext with proxyServer and proxyBypassList "<-loopback>": ALL the traffic of the pages
goes through here, 127.0.0.1 and localhost too, with the subframes, the fetches, the WebSockets and the redirects).

The rule is the same as the HTTP block (http_fetch in the program, with the same messages): the
addresses of this PC and of the home network only with allow_local, and never on the ports of LM Studio and of the
program; besides, the DevTools port of our Chrome and the ports of the filters are always denied. The connection goes to
the IP already checked (no DNS rebinding between check and connection)."""
import ipaddress
import selectors
import socket
import struct
import threading
import time

from lingua import t

IDLE_CONN = 120          # seconds: a connection idle for this long is closed
CONNECT_TIMEOUT = 10
PASSO_IP = 0.25          # seconds: if the first IP does not answer yet the next one is tried too (as Chrome does)
PASSO_LOOPBACK = 0.05    # ... and if it is an address of this PC (::1, 127.0.0.1)
RIFIUTI_MAX = 500        # reasons of the refusals remembered (by host) to explain the error of the page
REP_OK, REP_FAIL, REP_REGOLE, REP_HOST, REP_RIFIUTATA, REP_COMANDO, REP_INDIRIZZO = 0, 1, 2, 4, 5, 7, 8


def controlla(host, port, allow_local, deny_ports, pagina=True):
    """(ips, None) if the destination is allowed, otherwise (None, (rep, motivo)). Same rule as http_fetch. motivo is a
    function: the text is made when it is read, in the language of whoever reads it (the threads of the filter serve every
    request). pagina: the message for a page of the Browser; False: for the source of a Video."""
    def inesistente():
        return t("page not reachable: address not found ({host})", host=host) if pagina else \
            t("address not found ({host})", host=host)
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return None, (REP_HOST, inesistente)
    ips = []
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0].split("%")[0])
        except ValueError:
            continue
        if ip not in ips:
            ips.append(ip)
    if not ips:
        return None, (REP_HOST, inesistente)
    if any(not ip.is_global for ip in ips):
        if not allow_local:
            return None, (REP_REGOLE, lambda: t(
                '{host} is an address of this PC or of the home network: to {action} turn on "HTTP requests to the home '
                'network" in the program', host=host, action=t("open it") if pagina else t("read it")))
        if port in deny_ports:
            return None, (REP_REGOLE, lambda: _porta_vietata(port))
    return ips, None


def _porta_vietata(port):
    return t("port {port} belongs to LM Studio or to this program: in the flows the decision models are used with the "
             "modules", port=port)


def collega(ips, port, timeout=CONNECT_TIMEOUT):
    """Connection to the first of the already checked IPs that answers ("happy eyeballs", like Chrome without a proxy): it
    starts from the first and, if after PASSO_IP seconds it has not answered yet, the next one is tried too, without stopping
    the attempts in progress. On Windows a closed port on ::1 says "refused" only after 2 s: localhost (::1, then
    127.0.0.1) towards an IPv4-only server would cost 2 s for every connection. Returns (socket, None) or (None, error)."""
    sel = selectors.DefaultSelector()
    coda, prese, errore = list(ips), [], None
    fine = time.monotonic() + timeout
    prossimo = time.monotonic()
    try:
        while coda or prese:
            now = time.monotonic()
            if now >= fine:
                break
            if coda and (now >= prossimo or not prese):
                ip = coda.pop(0)
                s = socket.socket(socket.AF_INET6 if ip.version == 6 else socket.AF_INET, socket.SOCK_STREAM)
                s.setblocking(False)
                err = s.connect_ex((str(ip), port))
                if err in (0, 10035, 115, 36):  # done at once, or in progress (WSAEWOULDBLOCK, EINPROGRESS)
                    sel.register(s, selectors.EVENT_WRITE)  # on Windows the error too arrives as "writable"
                    prese.append(s)
                else:
                    errore = OSError(err, t("connection failed"))
                    s.close()
                prossimo = now + (PASSO_LOOPBACK if ip.is_loopback else PASSO_IP)  # on this PC it answers in less than 1 ms
                continue
            limite = min(fine, prossimo) if coda else fine
            for key, _ in sel.select(max(0.0, limite - now)):
                s = key.fileobj
                sel.unregister(s)
                prese.remove(s)
                err = s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if err == 0:
                    s.setblocking(True)
                    return s, None
                errore = OSError(err, t("connection failed"))  # 10061/111: ConnectionRefusedError
                s.close()
        return None, errore or TimeoutError(t("the server does not respond"))
    finally:
        for s in prese:
            s.close()
        sel.close()


class Filtro:
    """SOCKS5 proxy on 127.0.0.1 (port chosen by the system) with a fixed policy. rifiuti[host] = (motivo, time) of the most
    recent refusal: when Chrome says only ERR_SOCKS_CONNECTION_FAILED the block explains why."""

    def __init__(self, allow_local, deny_ports, sempre_negate):
        self.allow_local, self.deny_ports = bool(allow_local), frozenset(deny_ports or ())
        self._sempre = sempre_negate          # shared set: current DevTools port and ports of the filters
        self.rifiuti = {}
        self._lock = threading.Lock()
        self._prese = set()
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(128)
        self.porta = self._srv.getsockname()[1]
        self._sempre.add(self.porta)
        self.aperto = True
        threading.Thread(target=self._accetta, name=f"filtro-{self.porta}", daemon=True).start()

    def _accetta(self):
        while self.aperto:
            try:
                c, _ = self._srv.accept()
            except OSError:
                break
            threading.Thread(target=self._cliente, args=(c,), daemon=True).start()

    def _ricorda(self, host, motivo):
        with self._lock:
            if len(self.rifiuti) >= RIFIUTI_MAX:
                for vecchio in sorted(self.rifiuti, key=lambda h: self.rifiuti[h][1])[:RIFIUTI_MAX // 2]:
                    self.rifiuti.pop(vecchio, None)
            self.rifiuti[host.lower()] = (motivo, time.monotonic())

    def motivo(self, host, dopo=0.0):
        """Reason of the last refusal for host after the time dopo (monotonic), or None."""
        with self._lock:
            m = self.rifiuti.get((host or "").lower())
        return m[0]() if m and m[1] >= dopo else None

    @staticmethod
    def _esatti(c, n):
        data = b""
        while len(data) < n:
            pezzo = c.recv(n - len(data))
            if not pezzo:
                raise ConnectionError(t("closed##connection"))
            data += pezzo
        return data

    @staticmethod
    def _rispondi(c, rep):
        c.sendall(b"\x05" + bytes([rep]) + b"\x00\x01" + bytes(6))

    def _cliente(self, c):
        up = None
        try:
            c.settimeout(CONNECT_TIMEOUT)
            ver, nmetodi = self._esatti(c, 2)
            self._esatti(c, nmetodi)
            if ver != 5:
                return
            c.sendall(b"\x05\x00")  # no authentication: it listens only on 127.0.0.1
            ver, cmd, _, atyp = self._esatti(c, 4)
            if atyp == 1:
                host = socket.inet_ntoa(self._esatti(c, 4))
            elif atyp == 3:
                host = self._esatti(c, self._esatti(c, 1)[0]).decode("ascii")  # Chrome sends the names in punycode
            elif atyp == 4:
                host = socket.inet_ntop(socket.AF_INET6, self._esatti(c, 16))
            else:
                return self._rispondi(c, REP_INDIRIZZO)
            port = struct.unpack(">H", self._esatti(c, 2))[0]
            if cmd != 1:  # only CONNECT
                return self._rispondi(c, REP_COMANDO)
            ips, rifiuto = controlla(host, port, self.allow_local, self.deny_ports)
            if not rifiuto and port in self._sempre and any(not ip.is_global for ip in ips):
                rifiuto = (REP_REGOLE, lambda: _porta_vietata(port))
            if rifiuto:
                self._ricorda(host, rifiuto[1])
                return self._rispondi(c, rifiuto[0])
            up, errore = collega(ips, port)  # only the IPs already checked: no second resolution
            if up is None:
                rifiutata = isinstance(errore, ConnectionRefusedError)
                self._ricorda(host, lambda: t(
                    "page not reachable: {why} ({detail})", detail=f"{host}:{port}",
                    why=t("connection refused") if rifiutata else t("the server does not respond")))
                return self._rispondi(c, REP_RIFIUTATA if rifiutata else REP_HOST)
            self._rispondi(c, REP_OK)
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

    def _ponte(self, a, b):
        """Copies the data both ways until one side closes (or they stay idle for IDLE_CONN seconds)."""
        with self._lock:
            if not self.aperto:
                return
            self._prese.update((a, b))
        try:
            for s in (a, b):
                s.settimeout(IDLE_CONN)
            altro = {a: b, b: a}
            sel = selectors.DefaultSelector()
            for s in (a, b):
                sel.register(s, selectors.EVENT_READ)
            aperte = 2
            while aperte:
                pronti = sel.select(IDLE_CONN)
                if not pronti:
                    break  # idle for too long
                for key, _ in pronti:
                    s = key.fileobj
                    data = s.recv(65536)
                    if data:
                        altro[s].sendall(data)
                        continue
                    sel.unregister(s)  # that side has finished sending: the other one is told
                    aperte -= 1
                    try:
                        altro[s].shutdown(socket.SHUT_WR)
                    except OSError:
                        aperte = 0
            sel.close()
        except OSError:
            pass
        finally:
            with self._lock:
                self._prese.difference_update((a, b))

    def chiudi(self):
        self.aperto = False
        self._sempre.discard(self.porta)
        try:
            self._srv.close()
        except OSError:
            pass
        with self._lock:
            prese, self._prese = list(self._prese), set()
        for s in prese:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def filtro(allow_local, deny_ports, sempre_negate):
    return Filtro(allow_local, deny_ports, sempre_negate)
