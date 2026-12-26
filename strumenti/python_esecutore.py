"""What runs the functions of the Python block: a few python_lavoratore.py processes already there (they start at the first
use and stay alive), so a call costs only the function. Each call goes to a free worker (up to PROCESSI_MAX together); if a
function goes over the time limit or the flow is stopped, its worker is stopped and another one is started. Only the
answer with the number of the request counts: if a line comes that nobody asked for, it is discarded and that worker is
replaced once the call is over (better 100 ms than the result of someone else). It is not a block.

    Esecutore(cartella, python).esegui(function: python_funzioni.Funzione, arguments, tempo_max, annullato)
        -> {output: value}
    ferma() -> closes the workers (when the program closes or the folder changes)"""
import itertools
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from lingua import t

from . import messaggi, processi_win

__all__ = ["PROCESSI_MAX", "TEMPO_MAX_S", "Esecutore", "interprete"]

PROCESSI_MAX = 4          # functions together (the parallel branches of a flow, the rows of a CSV)
TEMPO_MAX_S = 30.0
AVVIO_S = 20.0
_GIRO_S = 0.25            # how often it checks whether the flow has been stopped
LAVORATORE = Path(__file__).with_name("python_lavoratore.py")
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def _python_installati():
    """The python.exe files of this PC, newest first: the registry (where every installer writes them), then the PATH."""
    trovati = []
    if sys.platform == "win32":
        import winreg
        for radice in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(radice, r"Software\Python\PythonCore") as chiave:
                    versioni = [winreg.EnumKey(chiave, i) for i in range(winreg.QueryInfoKey(chiave)[0])]
                    for v in versioni:
                        try:
                            cartella = Path(winreg.QueryValue(chiave, v + r"\InstallPath"))
                        except OSError:
                            continue
                        numeri = [int(n) for n in v.split("-")[0].split(".") if n.isdigit()]
                        trovati.append((numeri, str(cartella / "python.exe")))
            except OSError:
                continue
    trovati.sort(key=lambda t: t[0], reverse=True)
    return [p for _, p in trovati] + [p for n in ("python", "python3") if (p := shutil.which(n))]


def interprete(scelto="", installati=_python_installati):
    """The Python that runs the functions: the chosen one (funzioni_python in config.json) or the program's. Inside the exe
    the program's one is the exe itself, which cannot run a script: an installed one is looked for."""
    if scelto:
        return str(scelto)
    if not getattr(sys, "frozen", False):
        return sys.executable
    for p in installati():
        # the empty python.exe of WindowsApps only opens the Microsoft Store
        if Path(p).is_file() and Path(p).stat().st_size and Path(p) != Path(sys.executable):
            return p
    raise ValueError(t("Python: no Python found on this PC (the functions need it). Install it from python.org, or write "
                       "the path of python.exe in config.json (funzioni_python)"))


def _lancia_vero(python, cartella):
    return processi_win.popen_legato(
        [python, "-I", "-X", "utf8", str(LAVORATORE), str(cartella)], cwd=str(cartella), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", bufsize=1,
        creationflags=_NO_WINDOW, env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})


def _termina_vero(proc):
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=_NO_WINDOW)
    else:
        proc.kill()


class _Annullato(Exception):
    """The flow was stopped while the function was running."""


class _Lavoratore:
    def __init__(self, proc):
        self.proc, self.righe = proc, queue.Queue()
        self.sporco = False         # it wrote lines nobody asked for: once the call is over it is replaced
        threading.Thread(target=self._leggi, daemon=True).start()

    def _leggi(self):
        try:
            for riga in self.proc.stdout:
                self.righe.put(riga)
        finally:
            self.righe.put(None)  # the process has ended

    def risposta(self, tempo_max, id_=None, annullato=lambda: False):
        """The answer to the request id_ (None: the first line, "pronto"); queue.Empty after tempo_max seconds in all."""
        fine = time.monotonic() + tempo_max
        while True:
            if annullato():
                raise _Annullato
            resta = fine - time.monotonic()
            if resta <= 0:
                raise queue.Empty
            try:
                riga = self.righe.get(timeout=min(_GIRO_S, resta))
            except queue.Empty:
                continue
            if riga is None:
                raise EOFError
            try:
                dati = json.loads(riga)
            except ValueError:
                dati = None
            if isinstance(dati, dict) and (dati.get("pronto") if id_ is None else dati.get("id") == id_):  # it: protocol
                return dati
            self.sporco = self.sporco or id_ is not None  # before "pronto" the startup of Python may write something


class Esecutore:
    def __init__(self, cartella, python=sys.executable, processi_max=PROCESSI_MAX, lancia=_lancia_vero,
                 termina=_termina_vero):
        self.cartella = cartella if callable(cartella) else (lambda: cartella)
        self.python = python if callable(python) else (lambda: python)
        self.processi_max, self._lancia, self._termina = processi_max, lancia, termina
        self._liberi, self._tutti, self._lock = [], [], threading.Lock()
        self._posti = threading.Semaphore(processi_max)
        self._ids = itertools.count(1)
        self._dove = None

    def _nuovo(self):
        cartella = Path(self.cartella()).resolve()  # the worker starts inside the folder: the full path
        proc = self._lancia(self.python(), cartella)
        lav = _Lavoratore(proc)
        try:
            lav.risposta(AVVIO_S)
        except (queue.Empty, EOFError):
            self._termina(proc)
            raise ValueError(t("Python: the process of the functions does not start (check the Python "
                               "interpreter)")) from None
        with self._lock:
            self._tutti.append(lav)
        return lav

    def _prendi(self):
        dove = str(self.cartella()), str(self.python())
        with self._lock:
            if dove != self._dove:  # folder or interpreter changed: the old workers use the previous ones
                vecchi, self._liberi, self._tutti, self._dove = self._tutti, [], [], dove
            else:
                vecchi = []
            while self._liberi:
                lav = self._liberi.pop()
                if lav.proc.poll() is None:
                    break
            else:
                lav = None
        for v in vecchi:
            self._termina(v.proc)
        return lav or self._nuovo()

    def _rimetti(self, lav):
        with self._lock:
            if lav in self._tutti and lav.proc.poll() is None:
                self._liberi.append(lav)

    def _butta(self, lav):
        self._termina(lav.proc)
        with self._lock:
            if lav in self._tutti:
                self._tutti.remove(lav)

    def esegui(self, funzione, argomenti, tempo_max=TEMPO_MAX_S, annullato=lambda: False):
        """The outputs of the function ({name: value}); a readable ValueError for errors, time limit and Stop."""
        richiesta = {"id": next(self._ids), "file": funzione.file, "funzione": funzione.funzione,
                     "argomenti": argomenti, "tipi": {p.nome: p.tipo for p in funzione.parametri},
                     "uscite": [[n, t] for n, t in funzione.uscite], "tupla": funzione.tupla}  # it: protocol
        riga = json.dumps(richiesta, ensure_ascii=True, default=str) + "\n"
        while not self._posti.acquire(timeout=_GIRO_S):  # all busy: it can be stopped while it waits
            if annullato():
                raise ValueError(t("Python: {function} cancelled", function=funzione.nome))
        try:
            lav = self._prendi()
            try:
                lav.proc.stdin.write(riga)
                lav.proc.stdin.flush()
                risposta = lav.risposta(tempo_max, richiesta["id"], annullato)
            except _Annullato:
                self._butta(lav)
                raise ValueError(t("Python: {function} cancelled", function=funzione.nome)) from None
            except queue.Empty:
                self._butta(lav)
                raise ValueError(t("Python: {function} did not finish in {s} seconds (stopped)", function=funzione.nome,
                                   s=f"{tempo_max:g}")) from None
            except (EOFError, OSError):
                self._butta(lav)
                raise ValueError(t("Python: the process closed during {function}", function=funzione.nome)) from None
            (self._butta if lav.sporco else self._rimetti)(lav)
        finally:
            self._posti.release()
        if not risposta.get("ok"):
            errore = str(messaggi.tradotto(risposta, "errore") or t("error"))[:500]  # it: protocol
            raise ValueError(f"Python, {funzione.nome}: {errore}")
        return risposta.get("uscite") or {}  # it: protocol

    def ferma(self):
        with self._lock:
            tutti, self._tutti, self._liberi = self._tutti, [], []
        for lav in tutti:
            try:
                lav.proc.stdin.write(json.dumps({"cmd": "esci"}) + "\n")
                lav.proc.stdin.flush()
            except OSError:
                pass
            self._termina(lav.proc)
