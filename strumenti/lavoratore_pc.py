"""One manager for the models that run in a separate process with their own Python (Text to 3D, Music): the process
starts at the first request, stays on with the model loaded and does one request at a time; after `inattivo_s` without
work it stops (frees GPU and RAM) and the next request starts it again. It is not a block: testo3d_modello.py and
musica_modello.py use it, and only say where the model is and what the worker is called.

Protocol of the workers (JSON lines): on stdin {"cmd": "genera", "id", …}, {"cmd": "annulla", "id"},
{"cmd": "esci"}; on stdout {"evento": "pronto"}, {"evento": "progresso", "id", "fase", "pct"}, {"evento": "fatto",
"id", …}, {"evento": "errore", "id", "messaggio", "template", "values"} and {"evento": "uscito"} (added by the manager when
the process ends). The message of an error is in English and without paths of the PC; "template" and "values" are the same
message in two parts, to show it in the language of the program (messaggi.py).

    Lavoratore(nome, cartella, script, controlla, avvio_s, inattivo_s, prima, dove)
        controlla(folder) -> None | reason why the model cannot be used (without paths of the PC)
        prima() -> before every job: room on the GPU (ValueError if there is none); the request is in .richiesta
        dove: the folder as the page calls it, to say where the model goes
    disponibile() -> (True, "") | (False, reason)
    esegui(request, progress, cancelled, tempo_max_s) -> the "fatto" event
    stato() -> {"acceso", "in_corso", "memoria_mib" (the peak), "ferma_mib" (how much it holds between jobs),
                "caricamento_s"}
    spegni();  spegni_se_libero() -> only if it is not working"""
import itertools
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

from lingua import language, t

from . import gpu_pc, messaggi, processi_win

__all__ = ["ANNULLO_S", "Lavoratore", "python_di"]

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_CONTROLLO_S = 30
ANNULLO_S = 20            # after "annulla" the worker stops by itself at the next step; if it does not, it is shut down
_GIRO_S = 0.5             # how often Stop and the time limit are checked


def python_di(cartella):
    """The Python of the .venv in the model's folder."""
    return Path(cartella) / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def _lancia_vero(comando, cwd, log):
    return processi_win.popen_legato(
        comando, cwd=str(cwd), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8",
        errors="replace", bufsize=1, creationflags=_NO_WINDOW,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})


def _termina_vero(proc):
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=_NO_WINDOW)
    else:
        proc.kill()


class Lavoratore:
    def __init__(self, nome, cartella, script, controlla=lambda c: None, avvio_s=240, inattivo_s=600,
                 log=lambda t: None, lancia=_lancia_vero, termina=_termina_vero, orologio=time.monotonic,
                 prima=lambda: None, argomenti=(), dove=""):
        self._nome, self.script, self.controlla, self.dove = nome, Path(script), controlla, dove
        self.cartella = cartella if callable(cartella) else (lambda: cartella)
        self.avvio_s, self.inattivo_s, self.argomenti = avvio_s, inattivo_s, tuple(argomenti)
        self.log, self._lancia, self._termina, self.orologio, self.prima = log, lancia, termina, orologio, prima
        self._lock = threading.Lock()          # one request at a time
        self._proc, self._eventi, self._log_file = None, None, None
        self._in_corso, self._memoria, self._caricamento = False, None, None
        self._ferma = 0                        # MiB on the GPU with the model loaded (0: between jobs it stays in RAM)
        self.richiesta = {}                    # the one in progress, for prima()
        self._timer, self._ids = None, itertools.count(1)
        self._controllo = (None, 0.0, None)

    @property
    def nome(self):
        return t(self._nome)

    def _dir(self):
        return Path(self.cartella() or "")

    def disponibile(self):
        cartella = self._dir()
        prima, quando, esito = self._controllo
        chiave = str(cartella), language()
        if prima == chiave and self.orologio() - quando < _CONTROLLO_S:
            return esito
        motivo = self.controlla(cartella) if str(cartella) and cartella.is_dir() else \
            t("model not installed ({folder} is missing)", folder=self.dove) if self.dove else t("model not installed")
        if not motivo and not python_di(cartella).is_file():
            motivo = t("its Python is missing (.venv in the model folder)")
        esito = (False, f"{self.nome}: {motivo}") if motivo else (True, "")
        self._controllo = (chiave, self.orologio(), esito)
        return esito

    def stato(self):
        acceso = bool(self._proc and self._proc.poll() is None)
        return {"acceso": acceso, "in_corso": self._in_corso, "memoria_mib": self._memoria,  # it: keys
                "ferma_mib": self._ferma + gpu_pc.CONTESTO_CUDA_MIB if acceso else 0,  # it: key
                "caricamento_s": self._caricamento}

    def _leggi(self, proc, eventi):
        try:
            for riga in proc.stdout:
                riga = riga.strip()
                if riga.startswith("{"):
                    try:
                        eventi.put(json.loads(riga))
                    except ValueError:
                        pass
        finally:
            eventi.put({"evento": "uscito"})

    def _avvia(self, progresso, annullato):
        cartella = self._dir()
        self._log_file = open(cartella / "lavoratore.log", "a", encoding="utf-8", errors="replace")  # noqa: SIM115
        comando = [str(python_di(cartella)), "-I", "-X", "utf8", str(self.script), str(cartella), *self.argomenti]
        self._proc = self._lancia(comando, cartella, self._log_file)
        self._eventi = queue.Queue()
        threading.Thread(target=self._leggi, args=(self._proc, self._eventi), daemon=True).start()
        t0, limite = self.orologio(), self.orologio() + self.avvio_s
        while True:
            if annullato() or self.orologio() > limite:  # while it loads it does not listen yet: the process is stopped
                self.spegni(subito=True)
                raise ValueError(f"{self.nome}: " + (t("cancelled while loading") if annullato()
                                                     else t("the model did not load in time")))
            try:
                ev = self._eventi.get(timeout=_GIRO_S)
            except queue.Empty:
                continue
            if ev.get("evento") == "progresso":
                progresso({"fase": "caricamento", "pct": ev.get("pct", 0)})
            elif ev.get("evento") == "pronto":  # it: protocol
                self._memoria, self._ferma = ev.get("vram_mib") or self._memoria, int(ev.get("vram_mib") or 0)
                self._caricamento = round(self.orologio() - t0, 1)
                self.log(t("{name}: model loaded in {s} s", name=self.nome, s=self._caricamento))
                return
            elif ev.get("evento") in ("errore", "uscito"):  # it: protocol
                self.spegni()
                raise ValueError(f"{self.nome}: {messaggi.tradotto(ev) or t('the process closed while loading')}")

    def _rimanda_spegnimento(self):
        if self._timer:
            self._timer.cancel()
        if self.inattivo_s:
            self._timer = threading.Timer(self.inattivo_s, self.spegni_se_libero)
            self._timer.daemon = True
            self._timer.start()

    def spegni_se_libero(self):
        """Shuts down only if it is not working; a request that comes meanwhile waits until the process is closed (and its
        memory is free) before looking for room on the GPU."""
        if self._lock.acquire(blocking=False):
            try:
                self.spegni()
            finally:
                self._lock.release()

    def spegni(self, subito=False):
        """Closes the process (GPU and RAM free); the next request starts it again. subito: without waiting for it to
        finish what it is doing."""
        proc, self._proc = self._proc, None
        if proc and proc.poll() is None:
            if not subito:
                try:
                    proc.stdin.write(json.dumps({"cmd": "esci"}) + "\n")
                    proc.stdin.flush()
                    proc.wait(timeout=10)
                except (OSError, subprocess.TimeoutExpired, ValueError):
                    pass
            self._termina(proc)
            self.log(t("{name}: process shut down", name=self.nome))
        if self._log_file:
            self._log_file.close()
            self._log_file = None

    def _manda(self, comando):
        self._proc.stdin.write(json.dumps(comando, ensure_ascii=True) + "\n")
        self._proc.stdin.flush()

    def esegui(self, richiesta, progresso=lambda ev: None, annullato=lambda: False, tempo_max_s=600):
        """Sends {"cmd": "genera", …request} to the worker (which starts if needed) and returns the "fatto" event;
        a readable ValueError for errors, cancelling and the time limit."""
        ok, motivo = self.disponibile()
        if not ok:
            raise ValueError(motivo)
        while not self._lock.acquire(timeout=0.5):  # one request at a time; it can be cancelled while it waits
            if annullato():
                raise ValueError(t("{name}: cancelled", name=self.nome))
        try:
            self._in_corso, self.richiesta = True, richiesta
            if annullato():
                raise ValueError(t("{name}: cancelled", name=self.nome))
            self.prima()  # room on the GPU (from the program), even when already on: a clear ValueError if there is none
            if not (self._proc and self._proc.poll() is None):
                self._avvia(progresso, annullato)
            id_ = f"r{next(self._ids)}"
            self._manda({"cmd": "genera", "id": id_, **richiesta})
            limite, annullata = self.orologio() + tempo_max_s, None
            while True:  # Stop and time limit at every turn: with many progress events the queue is never empty
                if annullata is None and annullato():
                    self._manda({"cmd": "annulla", "id": id_})  # it: protocol
                    annullata = self.orologio()
                if annullata is not None and self.orologio() - annullata > ANNULLO_S:
                    self.spegni(subito=True)
                    raise ValueError(t("{name}: cancelled", name=self.nome))
                if self.orologio() > limite:
                    self.spegni(subito=True)
                    raise ValueError(t("{name}: not finished in {s} seconds", name=self.nome, s=tempo_max_s))
                try:
                    ev = self._eventi.get(timeout=_GIRO_S)
                except queue.Empty:
                    continue
                if ev.get("evento") == "uscito":
                    self._proc = None
                    raise ValueError(t("{name}: the process closed during the job", name=self.nome))
                if ev.get("id") != id_:
                    continue
                if ev.get("evento") == "progresso":
                    progresso({k: v for k, v in ev.items() if k not in ("evento", "id")})
                elif ev.get("evento") == "errore":  # it: protocol
                    if ev.get("riavvia"):  # GPU in a state that cannot be recovered: the worker closes by itself
                        self.spegni()
                    raise ValueError(f"{self.nome}: {messaggi.tradotto(ev) or t('error')}")
                elif ev.get("evento") == "fatto":  # it: protocol
                    picco = ev.get("picco_vram_mib") or ev.get("picco_mib")
                    if picco:
                        self._memoria = max(self._memoria or 0, int(picco))
                    return ev
        except OSError:  # the process died a moment before the request was sent
            self.spegni(subito=True)
            raise ValueError(t("{name}: the process has closed, try again", name=self.nome)) from None
        finally:
            self._in_corso = False
            self._lock.release()
            self._rimanda_spegnimento()
