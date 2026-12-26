"""TRIBE v2 on the PC (Meta, "brain encoding": from video, audio and text the predicted activity of the cortex of an average
subject, 20,484 points per second), in the folder models/brain_encoding/TRIBEV2 with its own Python 3.12 (.venv). It is not
a block: tribe.py uses it.

The program runs with another Python: every analysis is a separate process (tribe_lavoratore.py) that loads the encoders
(V-JEPA2, Wav2Vec-BERT, Llama 3.2, whisperx) and TRIBE, analyzes and closes, so the GPU memory is free again. The process is
in the program's job (processi_win): if the program closes or crashes, Windows stops it.
One analysis at a time (a lock that can be given up if the flow is cancelled while it waits). Before starting, the program
checks the room on the GPU (prima(), configurable). The result stays in a cache by file: fingerprint of the content, of
how it is analyzed and of the CODE of the analysis (tribe_singolo and worker): when the code changes, it is done again.
Progress, time limit and cancelling are followed line by line from the worker; if the worker has finished but does not
close, after CHIUSURA_S it is stopped and the result is good.

The messages for the page do not contain paths of the PC (the page is reachable from the Internet): the details go to the
log of the program.

    disponibile() -> (True, "") | (False, reason)   best.ckpt, config.yaml, _code, tribe_singolo, atlas, .venv
    analizza(file, tipo, ...) -> report (dict: records, verdicts, composites, tempo, punti_deboli, trascrizione...)
    stato() -> {"in_corso", "memoria_mib", "ultima_s"}   memory measured after the first use"""
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from lingua import language, port, t

from . import gpu_pc, messaggi, processi_win

__all__ = ["FILE_MODELLO", "CARTELLE_CODICE", "CODICE_ANALISI", "TEMPO_MAX_S", "CHIUSURA_S", "CACHE",  # it: names
           "CACHE_MAX", "CARTELLA_PAGINA", "python_di", "impronta", "versione_codice", "Modello"]  # it: names

FILE_MODELLO = ("best.ckpt", "config.yaml")
CARTELLE_CODICE = ("_code", "tribe_singolo", "atlas")
CODICE_ANALISI = ("tribe_singolo", "tribe_metrics.py", "atlas")  # they change the result: they are part of the fingerprint
TEMPO_MAX_S = 1800          # 30 minutes: a video of a few minutes takes 10-15 on an RTX 5090
CHIUSURA_S = 20             # after "fatto", the worker has 20 s to close; then it is stopped and the result is good
CACHE = "risultati_cache"   # inside the model's folder
CACHE_MAX = 200             # analyses kept (the oldest are removed)
CARTELLA_PAGINA = "models/brain_encoding/TRIBEV2"  # what the page calls the folder (never the real path)
LAVORATORE = Path(__file__).with_name("tribe_lavoratore.py")
_CONTROLLO_S = 30
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def python_di(cartella):
    """The Python of TRIBE's venv."""
    base = Path(cartella) / ".venv"
    return base / "Scripts" / "python.exe" if sys.platform == "win32" else base / "bin" / "python"


def versione_codice(cartella):
    """Fingerprint of the code that decides the result: tribe_singolo, tribe_metrics, atlas and worker."""
    h = hashlib.sha256(LAVORATORE.read_bytes() if LAVORATORE.exists() else b"")
    for nome in CODICE_ANALISI:
        p = Path(cartella) / nome
        file = sorted(x for x in p.rglob("*") if x.is_file() and "__pycache__" not in x.parts) if p.is_dir() else [p]
        for f in file:
            if f.is_file():
                h.update(f.name.encode() + f.read_bytes())
    return h.hexdigest()[:16]


def impronta(percorso, tipo, durata_foto, aggancio_s, codice=""):
    """Key of the cache: content of the file + how it is analyzed + version of the code of the analysis."""
    h = hashlib.sha256()
    with open(percorso, "rb") as f:
        for pezzo in iter(lambda: f.read(1 << 20), b""):
            h.update(pezzo)
    h.update(f"|{tipo}|{float(durata_foto):g}|{float(aggancio_s):g}|{codice}".encode())
    return h.hexdigest()[:24]


def _lancia_vero(comando, cwd, log):
    """The worker in the program's job: stdout in JSON lines for us (UTF-8: -X utf8 works with -I too), stderr (log of the
    libraries) to a file, without a window."""
    return processi_win.popen_legato(
        comando, cwd=str(cwd), stdout=subprocess.PIPE, stderr=log, stdin=subprocess.DEVNULL, text=True,
        encoding="utf-8", errors="replace", bufsize=1, creationflags=_NO_WINDOW,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})


def _termina_vero(proc):
    """Stops the worker with its children (whisperx runs in another process)."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=_NO_WINDOW)
    else:
        proc.kill()


class Modello:
    def __init__(self, cartella, log=lambda t: None, lancia=_lancia_vero, termina=_termina_vero,
                 orologio=time.monotonic, prima=lambda: None):
        self.cartella = cartella if callable(cartella) else (lambda: cartella)
        self.log, self._lancia, self._termina, self.orologio = log, lancia, termina, orologio
        self.prima = prima                      # from the program: frees / checks the GPU (ValueError if there is no room)
        self._lock = threading.Lock()
        self._in_corso, self._memoria, self._ultima = False, None, None
        self._controllo = (None, 0.0, None)

    def _dir(self):
        return Path(self.cartella() or "")

    def _pulito(self, testo):
        """The text without paths of the PC (for the page)."""
        testo = str(testo)
        for vero, finto in ((str(self._dir()), CARTELLA_PAGINA), (str(Path.home()), "~")):
            if vero and vero != ".":
                testo = testo.replace(vero, finto).replace(vero.replace("\\", "/"), finto)
        return re.sub(r"[A-Za-z]:[\\/][^\s'\"<>|]*", "…", testo)

    def disponibile(self):
        """(True, "") if it can be used, otherwise (False, reason for the page: without paths of the PC)."""
        cartella = self._dir()
        prima, quando, esito = self._controllo
        chiave = str(cartella), language()
        if prima == chiave and self.orologio() - quando < _CONTROLLO_S:
            return esito
        if not str(cartella) or not cartella.is_dir():
            esito = (False, t("TRIBE: model not installed ({folder} is missing)", folder=CARTELLA_PAGINA))
        elif any(not (cartella / f).is_file() for f in FILE_MODELLO):
            esito = (False, t("TRIBE: {folder} needs {files}", folder=CARTELLA_PAGINA, files=t(" and ").join(FILE_MODELLO)))
        elif any(not (cartella / d).is_dir() for d in CARTELLE_CODICE):
            esito = (False, t("TRIBE: {folder} needs the folders {names}", folder=CARTELLA_PAGINA,
                              names=", ".join(CARTELLE_CODICE)))
        elif not python_di(cartella).is_file():
            esito = (False, t("TRIBE: its Python is missing ({folder}/.venv): copy the .venv of the tribev2 project",
                              folder=CARTELLA_PAGINA))
        else:
            esito = (True, "")
        self._controllo = (chiave, self.orologio(), esito)
        return esito

    def stato(self):
        return {"in_corso": self._in_corso, "memoria_mib": self._memoria, "ultima_s": self._ultima}

    def _pulisci_cache(self, radice):
        cartelle = sorted((p for p in radice.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime)
        for vecchia in cartelle[:-CACHE_MAX] if len(cartelle) > CACHE_MAX else []:
            shutil.rmtree(vecchia, ignore_errors=True)

    def _dalla_cache(self, uscita):
        try:
            fatto = json.loads((uscita / "fatto.json").read_text(encoding="utf-8"))  # it: file name
            if fatto.get("ok"):
                rapporto = json.loads((uscita / "report.json").read_text(encoding="utf-8"))
                rapporto["da_cache"] = True
                return rapporto
        except (OSError, ValueError):
            pass
        return None

    def _attendi_turno(self, annullato):
        """TRIBE's lock; False if the flow is cancelled while it waits."""
        while not self._lock.acquire(timeout=0.5):
            if annullato():
                return False
        return True

    def analizza(self, file, tipo, durata_foto=5.0, aggancio_s=3.0, tempo_max_s=TEMPO_MAX_S,
                 progresso=lambda ev: None, annullato=lambda: False):
        """The report of TRIBE + tribe_singolo for a file (video, audio, photo or text)."""
        ok, motivo = self.disponibile()
        if not ok:
            raise ValueError(motivo)
        cartella = self._dir()
        radice = cartella / CACHE
        radice.mkdir(exist_ok=True)
        chiave = impronta(file, tipo, durata_foto, aggancio_s, versione_codice(cartella))
        rapporto = self._dalla_cache(radice / chiave)
        if rapporto is not None:
            progresso({"fase": "dalla cache", "pct": 100})  # it: protocol
            return rapporto
        if not self._attendi_turno(annullato):  # the GPU for one analysis at a time
            raise ValueError(t("TRIBE: analysis cancelled while it was waiting for its turn"))
        try:
            rapporto = self._dalla_cache(radice / chiave)  # perhaps another request like this one has just made it
            if rapporto is not None:
                return rapporto
            if annullato():
                raise ValueError(t("TRIBE: analysis cancelled"))
            self.prima()  # room on the GPU (a clear ValueError if there is none)
            self._in_corso = True
            return self._esegui(cartella, radice / chiave, file, tipo, durata_foto, aggancio_s, tempo_max_s,
                                progresso, annullato)
        finally:
            self._in_corso = False
            self._pulisci_cache(radice)  # under the lock: no run in progress to touch
            self._lock.release()

    def _esegui(self, cartella, finale, file, tipo, durata_foto, aggancio_s, tempo_max_s, progresso, annullato):
        # every run in a new folder: an old folder that is locked (log open) stops nothing; at the end the
        # successful run becomes the folder of the cache
        uscita = finale.parent / f"{finale.name}.{uuid.uuid4().hex[:8]}"
        uscita.mkdir(parents=True)
        richiesta = uscita / "richiesta.json"
        richiesta.write_text(json.dumps({"cartella": str(cartella), "file": str(Path(file).resolve()),  # it: protocol
                                         "tipo": tipo, "durata_foto": durata_foto,  # it: protocol
                                         "aggancio_s": aggancio_s, "uscita": str(uscita)}),  # it: protocol
                             encoding="utf-8")
        t0 = self.orologio()
        self.log(t("TRIBE: analyzing {file} ({type})", file=Path(file).name, type=port(tipo)))
        with open(uscita / "lavoratore.log", "w", encoding="utf-8", errors="replace") as log:
            proc = self._lancia([str(python_di(cartella)), "-I", "-X", "utf8", str(LAVORATORE), str(richiesta)],
                                cartella, log)
            righe = queue.Queue()

            def leggi():
                try:
                    for riga in proc.stdout:
                        righe.put(riga)
                finally:
                    righe.put(None)
            threading.Thread(target=leggi, daemon=True).start()
            fine, errore, perche, finito_da = None, None, None, None
            while True:
                try:
                    riga = righe.get(timeout=0.5)
                except queue.Empty:
                    riga = ""
                if riga is None:
                    break
                riga = (riga or "").strip()
                if riga.startswith("{"):
                    try:
                        ev = json.loads(riga)
                    except ValueError:
                        ev = None
                    if isinstance(ev, dict):
                        if ev.get("fatto"):  # it: protocol
                            fine, finito_da = ev, self.orologio()
                        elif ev.get("errore"):  # it: protocol
                            errore = messaggi.tradotto(ev, "errore")  # it: protocol
                        else:
                            progresso(ev)
                if fine is not None and self.orologio() - finito_da > CHIUSURA_S:
                    self.log(t("TRIBE: the worker has finished but does not close: it is stopped, the result is good"))
                    self._termina(proc)
                    break
                if fine is None and annullato():
                    perche = t("cancelled##analysis")
                elif fine is None and self.orologio() - t0 > tempo_max_s:
                    perche = t("more than {n} minutes", n=f"{tempo_max_s / 60:g}")
                if perche:
                    self._termina(proc)
                    break
            codice = proc.wait()
        shutil.rmtree(uscita / "feature", ignore_errors=True)  # the run's features (free now that the process is closed)
        secondi = round(self.orologio() - t0, 1)
        if perche:
            raise ValueError(t("TRIBE: analysis stopped ({reason})", reason=perche))
        if fine is None or (codice != 0 and not (uscita / "report.json").exists()):
            coda = (uscita / "lavoratore.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()[-3:]
            self.log(t("TRIBE: error ({code}): {details}", code=codice,  # details in the log of the program
                       details=errore or " | ".join(coda)))
            raise ValueError(f"TRIBE: {self._pulito(errore or t('the worker stopped (code {code})', code=codice))}")
        rapporto = json.loads((uscita / "report.json").read_text(encoding="utf-8"))
        if fine.get("picco_mib") is not None:
            self._memoria = round(fine["picco_mib"] + gpu_pc.CONTESTO_CUDA_MIB)  # plus the CUDA context of the process
        self._ultima = secondi
        (uscita / "fatto.json").write_text(json.dumps({"ok": True, "secondi": secondi,  # it: file name
                                                       "picco_mib": fine.get("picco_mib")}), encoding="utf-8")
        shutil.rmtree(finale, ignore_errors=True)
        try:
            uscita.rename(finale)
        except OSError:  # an old folder that is locked: the result is still good where it is, the cache is made again
            pass
        self.log(t("TRIBE: {file} analyzed in {s} s ({n} seconds of brain)", file=Path(file).name, s=secondi,
                   n=fine.get("segmenti")))
        rapporto["da_cache"] = False
        return rapporto
