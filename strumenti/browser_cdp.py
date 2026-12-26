"""Chrome DevTools Protocol client with the standard library only (it goes into the exe without new dependencies).

WebSocket written by hand (RFC 6455, client side: handshake without Origin, masked frames) and a reader thread
that sorts the messages: the responses to whoever waits for them (by id), the events in the queue of their session
("flatten" sessions: only one connection for the whole browser). A handler per session, called in the reader thread,
answers at once the events that must not wait (requests to block, alert windows): so no page stays
stuck while another thread waits for a response."""
import base64
import hashlib
import itertools
import json
import os
import queue
import re
import socket
import struct
import threading

from lingua import t

MAX_MESSAGGIO = 64 * 1024 * 1024    # screenshots and long texts are well below
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
CHIUSA = "__chiusa__"               # event put in every queue when the connection drops
_ID_RE = re.compile(rb'\s*\{\s*"id"\s*:\s*(\d+)')   # id of a response, read from the start of the message


class CDPErrore(Exception):
    """Error returned by Chrome for a command (code and message of the protocol)."""
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class Chiusa(ConnectionError):
    """The connection with Chrome is gone (Chrome closed, killed or crashed)."""


def _maschera(data, mask):
    """XOR of the bytes with the 4-byte mask, done on a single integer: fast also for messages of several MB."""
    n = len(data)
    if not n:
        return b""
    chiave = (mask * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "little") ^ int.from_bytes(chiave, "little")).to_bytes(n, "little")


class _Attesa:
    """Response awaited for a command: the reader thread fills it in."""
    __slots__ = ("evento", "messaggio", "metodo", "conn", "id")

    def __init__(self, conn, mid, metodo):
        self.evento, self.messaggio, self.metodo, self.conn, self.id = threading.Event(), None, metodo, conn, mid

    def risultato(self, timeout=10):
        if not self.evento.wait(timeout):
            self.conn._abbandona(self.id)
            raise TimeoutError(t("{method}: no response within {s} s", method=self.metodo, s=f"{timeout:g}"))
        m = self.messaggio
        if m is None:
            raise Chiusa(t("Chrome closed"))
        if "error" in m:
            err = m["error"] or {}
            raise CDPErrore(err.get("code"), str(err.get("message") or err))
        return m.get("result") or {}


class Connessione:
    """A WebSocket with the browser. invia() does not block, chiama() waits for the response; eventi(session) is the queue
    of the events of a tab, gestore(session, fn) answers at once the ones that cannot wait."""

    def __init__(self, porta, percorso, timeout=5):
        self._sock = socket.create_connection(("127.0.0.1", int(porta)), timeout)
        try:
            self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            key = base64.b64encode(os.urandom(16)).decode()
            self._sock.sendall((f"GET {percorso} HTTP/1.1\r\nHost: 127.0.0.1:{porta}\r\nUpgrade: websocket\r\n"
                                f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
            self._rf = self._sock.makefile("rb", buffering=1 << 16)
            stato = self._rf.readline(1024)
            intestazioni = []
            while True:
                riga = self._rf.readline(8192)
                if not riga:
                    raise Chiusa(t("Chrome closed the connection during the handshake"))
                if riga in (b"\r\n", b"\n"):
                    break
                intestazioni.append(riga.decode("latin-1").strip())
            if not stato.startswith(b"HTTP/1.1 101"):
                raise Chiusa(t("WebSocket handshake refused: {status}", status=stato.decode('latin-1').strip()))
            atteso = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
            accetta = next((h.split(":", 1)[1].strip() for h in intestazioni if h.lower().startswith("sec-websocket-accept:")), "")
            if accetta != atteso:
                raise Chiusa(t("invalid WebSocket handshake"))
            self._sock.settimeout(None)  # the reader waits without a limit; closing wakes it up
        except BaseException:
            self._sock.close()
            raise
        self._lock = threading.Lock()          # waits, queues and handlers
        self._lock_invio = threading.Lock()    # one frame at a time on the wire
        self._ids = itertools.count(1)
        self._attese = {}
        self._code = {}
        self._gestori = {}
        self.viva, self._finita = True, False
        self._lettore = threading.Thread(target=self._leggi, name="cdp-lettore", daemon=True)
        self._lettore.start()

    # ------------------------------------------------------------ invio
    def _frame(self, opcode, data):
        n = len(data)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            head += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        with self._lock_invio:
            self._sock.sendall(head + mask + _maschera(data, mask))

    def invia(self, method, params=None, session=None, risposta=True):
        """Sends a command without waiting. Returns the wait (.risultato(timeout)) or None with risposta=False."""
        if not self.viva:
            raise Chiusa(t("Chrome closed"))
        mid = next(self._ids)
        msg = {"id": mid, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        attesa = None
        if risposta:
            attesa = _Attesa(self, mid, method)
            with self._lock:
                if self._finita:
                    raise Chiusa(t("Chrome closed"))
                self._attese[mid] = attesa
        try:
            self._frame(0x1, json.dumps(msg, ensure_ascii=False).encode("utf-8"))
        except OSError as exc:
            self._abbandona(mid)
            self._chiusa()
            raise Chiusa(t("Chrome closed ({error})", error=exc)) from None
        return attesa

    def chiama(self, method, params=None, session=None, timeout=10):
        return self.invia(method, params, session).risultato(timeout)

    def _abbandona(self, mid):
        with self._lock:
            self._attese.pop(mid, None)

    # ------------------------------------------------------------ sessioni
    def eventi(self, session):
        """Queue of the events of a session (created when the response to Target.attachToTarget arrives)."""
        with self._lock:
            coda = self._code.get(session)
            if coda is None:
                coda = self._code[session] = queue.Queue()
                if self._finita:
                    coda.put({"method": CHIUSA})
            return coda

    def gestore(self, session, fn):
        """fn(event) in the reader thread, before the queue: True = event handled, it does not go into the queue. It must not
        block. With session None it receives the events of the browser (for example Target.targetCreated)."""
        with self._lock:
            self._gestori[session] = fn

    def dimentica(self, session):
        with self._lock:
            self._code.pop(session, None)
            self._gestori.pop(session, None)

    # ------------------------------------------------------------ lettura
    def _esatti(self, n):
        data = self._rf.read(n)
        if data is None or len(data) < n:
            raise Chiusa(t("connection closed"))
        return data

    def _salta(self, n):
        """Reads and throws away n bytes, in pieces (a message that is too large never goes whole into memory)."""
        while n > 0:
            k = min(n, 1 << 20)
            self._esatti(k)
            n -= k

    def _leggi(self):
        # scarta: id of the too large response being skipped (-1 if it is an event), None if there is none. A
        # message over MAX_MESSAGGIO makes only the command that awaited it fail: the connection (and the other
        # tabs that use it) goes on
        parti, totale, scarta = [], 0, None
        try:
            while True:
                b0, b1 = self._esatti(2)
                n = b1 & 0x7F
                if n == 126:
                    n = struct.unpack(">H", self._esatti(2))[0]
                elif n == 127:
                    n = struct.unpack(">Q", self._esatti(8))[0]
                mask = self._esatti(4) if b1 & 0x80 else None
                op = b0 & 0x0F
                if op >= 0x8:      # control frame: at most 125 bytes, also in the middle of a message in pieces
                    if n > 125:
                        raise Chiusa(t("invalid control frame"))
                    data = self._esatti(n) if n else b""
                    if mask:
                        data = _maschera(data, mask)
                    if op == 0x9:      # ping: pong with the same content
                        self._frame(0xA, data)
                    elif op == 0x8:    # closing: answer and leave
                        try:
                            self._frame(0x8, data[:2])
                        except OSError:
                            pass
                        break
                    continue           # pong and unknown controls
                if op in (0x1, 0x2):
                    parti, totale, scarta = [], 0, None
                elif op != 0x0:
                    self._salta(n)
                    continue
                if scarta is None and totale + n > MAX_MESSAGGIO:
                    testa = b"".join(p[:64] for p in parti)[:64]
                    if len(testa) < 64 and n:  # the id is at the start of the message: {"id":N,...}
                        pezzo = self._esatti(min(n, 64 - len(testa)))
                        n -= len(pezzo)
                        testa += _maschera(pezzo, mask) if mask else pezzo
                    m = _ID_RE.match(testa)
                    scarta, parti, totale = (int(m.group(1)) if m else -1), [], 0
                if scarta is not None:
                    self._salta(n)
                    if b0 & 0x80:
                        if scarta >= 0:
                            self._smista({"id": scarta, "error": {"code": -32000, "message": t(
                                "Chrome's response is too large (over {mb} MB): discarded",
                                mb=MAX_MESSAGGIO // (1024 * 1024))}})
                        scarta = None
                    continue
                data = self._esatti(n) if n else b""
                if mask:
                    data = _maschera(data, mask)
                parti.append(data)
                totale += len(data)
                if b0 & 0x80:      # FIN: complete message
                    testo, parti, totale = b"".join(parti), [], 0
                    try:
                        self._smista(json.loads(testo))
                    except ValueError:
                        continue
        except (OSError, ValueError, struct.error):
            pass
        finally:
            self._chiusa()

    def _smista(self, m):
        mid = m.get("id")
        if mid is not None:
            result = m.get("result")
            if isinstance(result, dict) and isinstance(result.get("sessionId"), str):  # Target.attachToTarget
                self.eventi(result["sessionId"])  # the queue exists before any event of the tab arrives
            with self._lock:
                attesa = self._attese.pop(mid, None)
            if attesa:
                attesa.messaggio = m
                attesa.evento.set()
            return
        session, method = m.get("sessionId"), m.get("method")
        if session is None:  # events of the browser: a detachment goes to its tab, the rest to the browser's handler
            if method != "Target.detachedFromTarget":
                with self._lock:
                    fn = self._gestori.get(None)
                if fn:
                    try:
                        fn(m)
                    except Exception:  # noqa: BLE001
                        pass
                return
            session = (m.get("params") or {}).get("sessionId")
        with self._lock:
            fn, coda = self._gestori.get(session), self._code.get(session)
        if fn:
            try:
                if fn(m):
                    return
            except Exception:  # noqa: BLE001 - a broken handler must not stop the reader
                pass
        if coda is not None:
            coda.put(m)

    def _chiusa(self):
        with self._lock:
            if self._finita:
                return
            self._finita, self.viva = True, False
            attese, self._attese = list(self._attese.values()), {}
            code = list(self._code.values())
        for a in attese:
            a.evento.set()  # message None: Chiusa
        for c in code:
            c.put({"method": CHIUSA})

    def chiudi(self):
        self.viva = False
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass
        self._chiusa()
