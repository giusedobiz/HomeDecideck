"""Extraction of the frames with ffmpeg, separate from the orchestrator of the rounds (loop_orchestratore).

Small functions: valida_sorgente and costruisci_argomenti are pure (they can be tested without a process);
the runner starts ffmpeg with the list of the arguments (never a shell: a file name with spaces or
quotes stays one argument), drains stderr in a thread (no stall on a full buffer)
and kills the whole tree when canceled. UltimoFotogramma is the policy of real time:
it keeps only the last frame and counts the skipped ones, never a queue that piles up delay."""
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from lingua import carry, t

from . import processi_win

MODI = ("tutti", "ogni_n", "ogni_t")  # it: key
SCHEMI_RETE = ("http", "https", "rtsp", "rtmp", "rtmps", "udp", "rtp")
SCHEMA_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TIMEOUT_RETE_US = 15_000_000  # 15 s without data from the network: a silent URL does not hang ffmpeg
OPZIONE_TIMEOUT = {"rtsp": "-timeout", "udp": "-timeout", "rtp": "-timeout"}  # the other protocols: -rw_timeout
GUARDA_S, GUARDA_SUBITO_S = 0.2, 0.02  # how often to look for a new frame: often if someone is waiting for it
#                                       (with 0.2 s live at most 5 frames per second were analyzed)
SILENZIO_S = 30  # ffmpeg that writes nothing (no frames, no progress) for this long is stuck: it is closed


def _dentro(base, percorso):
    try:
        Path(percorso).resolve().relative_to(Path(base).resolve())
        return True
    except ValueError:
        return False


def valida_sorgente(sorgente, cartella_assets):
    """Allowed source -> (type, value for ffmpeg). File: only inside assets/ (name or relative
    path); network: http/https (HLS .m3u8 too), rtsp, rtmp, udp, rtp; webcam: "webcam:Name".
    All the rest (file:, concat:, paths outside assets/, commands) is refused."""
    s = str(sorgente or "").strip()
    if not s:
        raise ValueError(t("Video: write the source (a file in assets/, an http address or a stream)"))
    if s.casefold().startswith("webcam:"):
        nome = s.split(":", 1)[1].strip()
        if not nome:
            raise ValueError(t("Video: for the webcam write webcam: followed by the name of the device"))
        return "webcam", nome
    m = SCHEMA_RE.match(s)
    if m and len(m.group(1)) > 1:  # a real scheme (not the "C:" of a Windows path)
        schema = m.group(1).casefold()
        if schema not in SCHEMI_RETE:
            raise ValueError(t('Video: protocol "{scheme}:" not allowed (only {allowed} or a file in assets/)',
                               scheme=schema, allowed=', '.join(SCHEMI_RETE)))
        parti = urlsplit(s)
        if not parti.hostname:  # udp/rtp too: without a host ffmpeg would keep listening to nothing
            raise ValueError(t("Video: address without a valid host name"))
        return "rete", s  # it: key
    percorso = Path(s)
    candidato = percorso if percorso.is_absolute() else Path(cartella_assets) / percorso
    if not _dentro(cartella_assets, candidato):
        raise ValueError(t('Video: the files must be in the assets/ folder of the program ("{file}" is outside)', file=s))
    return "file", str(candidato.resolve())


def e_diretta(tipo, valore):
    """True for live streams (no known end: last-frame policy)."""
    if tipo in ("webcam",):
        return True
    if tipo != "rete":  # it: key
        return False
    schema = urlsplit(valore).scheme.casefold()
    return schema in ("rtsp", "rtmp", "rtmps", "udp", "rtp") or valore.casefold().split("?")[0].endswith(".m3u8")


def filtro_fotogrammi(modo, n=10, t_secondi=1.0, lato_max=0):
    """Pure -vf chain: selection (all / one every N / one every T seconds) and resize on the longest side."""
    pezzi = []
    if modo == "ogni_n":  # it: key
        pezzi.append(f"select='not(mod(n\\,{max(1, int(n))}))'")
    elif modo == "ogni_t":  # it: key
        pezzi.append(f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,{max(0.01, float(t_secondi)):g})'")
    elif modo != "tutti":  # it: key
        raise ValueError(t('Video: the frames are "tutti" (all), "ogni_n" (one every N) or "ogni_t" (one every T '
                           "seconds)"))
    if lato_max:
        lato = max(16, int(lato_max))
        pezzi.append(f"scale=w=min(iw\\,{lato}):h=min(ih\\,{lato}):force_original_aspect_ratio=decrease:"
                     "force_divisible_by=2")
    return ",".join(pezzi)


def costruisci_argomenti(exe, tipo, valore, cartella_uscita, config):
    """Arguments of ffmpeg as a list, a pure function. config has the fields modo, n, t_secondi, inizio, durata,
    max_fotogrammi, resize and hwaccel. The frames come out in cartella_uscita with the names frame-%06d.jpg."""
    args = [str(exe), "-hide_banner", "-nostdin", "-y"]
    if config.get("hwaccel"):
        args += ["-hwaccel", "auto"]
    inizio = float(config.get("inizio") or 0)
    if inizio > 0 and tipo == "file":
        args += ["-ss", f"{inizio:g}"]  # fast seek before the input, only on files
    if tipo == "rete":  # it: key
        # IO timeout (input option, before -i), in microseconds: rtsp, udp and rtp
        # have "timeout", the other protocols "rw_timeout"
        chiave = OPZIONE_TIMEOUT.get(urlsplit(valore).scheme.casefold(), "-rw_timeout")
        args += [chiave, str(TIMEOUT_RETE_US)]
    if tipo == "webcam":
        args += ["-f", "dshow", "-i", f"video={valore}"]
    else:
        args += ["-i", str(valore)]
    if inizio > 0 and tipo != "file":
        args += ["-ss", f"{inizio:g}"]
    durata = float(config.get("durata") or 0)
    if durata > 0:
        args += ["-t", f"{durata:g}"]
    filtro = filtro_fotogrammi(config.get("modo") or "tutti", config.get("n") or 10,  # it: key
                               config.get("t_secondi") or 1.0, config.get("resize") or 0)  # it: key
    if filtro:
        args += ["-vf", filtro]
    # every frame comes out once, with its time: without this, a video with a variable frame rate (phone, screen
    # recording) fills up with duplicates up to the maximum rate, and every duplicate costs one run of the body
    args += ["-fps_mode", "vfr"]
    massimo = int(config.get("max_fotogrammi") or 0)
    if massimo > 0:
        args += ["-frames:v", str(massimo)]
    args += ["-q:v", "3", "-atomic_writing", "1",  # the file appears already whole: nobody reads half of it
             str(Path(cartella_uscita) / "frame-%06d.jpg")]
    return args


class UltimoFotogramma:
    """Policy of real time (pure): keeps only the last frame; the ones replaced
    before being consumed count as skipped. Never a queue, never a growing delay."""

    def __init__(self):
        self._cond = threading.Condition()
        self._corrente = None
        self._finito = False
        self.arrivati = 0
        self.saltati = 0
        self.consumati = 0

    def metti(self, fotogramma):
        with self._cond:
            self.arrivati += 1
            if self._corrente is not None:
                self.saltati += 1
            self._corrente = fotogramma
            self._cond.notify()

    def prendi(self):
        with self._cond:
            fotogramma, self._corrente = self._corrente, None
            if fotogramma is not None:
                self.consumati += 1
            return fotogramma

    def chiudi(self):
        """End of the arrivals: whoever waits in prendi_attendendo wakes up and, once the frames
        are over, receives None (the closing signal of live consumption)."""
        with self._cond:
            self._finito = True
            self._cond.notify_all()

    def prendi_attendendo(self):
        """The last frame, waiting for it to arrive: it is the consumption interleaved with
        the extraction (the body runs while ffmpeg works, without piling up a queue).
        None only when the source is closed and no frame is left."""
        with self._cond:
            while self._corrente is None and not self._finito:
                self._cond.wait()
            fotogramma, self._corrente = self._corrente, None
            if fotogramma is not None:
                self.consumati += 1
            return fotogramma


def _uccidi_albero(proc):
    """Kills ffmpeg and its children (taskkill /T on Windows), then waits for it to disappear."""
    if proc.poll() is not None:
        return
    try:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       capture_output=True, timeout=15, creationflags=NO_WINDOW)
    except Exception:  # noqa: BLE001 - if taskkill is not there, at least the direct process
        proc.kill()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()


class _Stderr:
    """Reads the stderr of ffmpeg in a thread (no stall on a full buffer): keeps the last lines for a readable
    error and the time of the last signal (the progress comes out every half second while it works).
    vietato: the network passage (video_rete.py) recognized in a line an address that is not allowed."""

    def __init__(self, flusso, passaggio=None):
        self.righe, self.ultimo, self.vietato, self._passaggio = [], time.monotonic(), False, passaggio
        self._thread = threading.Thread(target=carry(self._leggi), args=(flusso,), daemon=True)
        self._thread.start()

    def _leggi(self, flusso):
        resto = b""
        while pezzo := flusso.read1(4096) if hasattr(flusso, "read1") else flusso.read(4096):
            self.ultimo = time.monotonic()
            resto += pezzo
            *righe, resto = re.split(rb"[\r\n]", resto)
            nuove = [r.decode("utf-8", "replace").strip() for r in righe if r.strip()]
            if self._passaggio and any(self._passaggio.riga(r) for r in nuove):
                self.vietato = True
            self.righe += nuove
            del self.righe[:-30]

    def dettaglio(self):
        return next((r for r in reversed(self.righe) if r and not r.startswith(("frame=", "size="))), "")

    def chiudi(self):
        self._thread.join(timeout=5)


def _nuovi(cartella, visti):
    """Frames that appeared since the last time, in order (the names are numbered: frame-000001.jpg ...)."""
    nuovi = []
    while (p := cartella / f"frame-{len(visti) + len(nuovi) + 1:06d}.jpg").is_file() and p.stat().st_size > 0:
        nuovi.append(p)
    return nuovi


def esegui_estrazione(args, cartella_uscita, annullato=None, timeout=3600, su_fotogramma=None, silenzio=SILENZIO_S,
                      passaggio=None):
    """Starts ffmpeg (a list, never a shell) and collects the frames in order. su_fotogramma(path) is called at every
    new frame (real time). It stops by itself: annullato() true, over timeout seconds in all, or ffmpeg silent for
    silenzio seconds (a stream that stops sending data): in these two cases it keeps the frames that already arrived.
    Returns the paths; without any frame it raises a readable ValueError. passaggio: the network of ffmpeg
    (video_rete.Passaggio); if it takes it where it must not go everything stops and its frames do not count."""
    cartella = Path(cartella_uscita)
    cartella.mkdir(parents=True, exist_ok=True)
    # tied to the program: if the window is closed in the middle of a stream, ffmpeg does not stay on by itself
    proc = processi_win.popen_legato(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=NO_WINDOW,
                                     env=passaggio.ambiente if passaggio else None)
    err = _Stderr(proc.stderr, passaggio)
    visti, inizio, fermo = [], time.monotonic(), ""
    try:
        while True:
            try:
                codice = proc.wait(timeout=GUARDA_SUBITO_S if su_fotogramma else GUARDA_S)
                break
            except subprocess.TimeoutExpired:
                pass
            if annullato and annullato():
                _uccidi_albero(proc)
                raise ValueError(t("Video: extraction canceled"))
            if err.vietato:
                break
            nuovi = _nuovi(cartella, visti)
            visti += nuovi
            if su_fotogramma:
                for p in nuovi:
                    su_fotogramma(p)
            adesso = time.monotonic()
            if adesso - inizio > timeout:
                fermo = t("maximum time of {s} s reached", s=f"{timeout:g}")
            elif adesso - max(err.ultimo, inizio) > silenzio and not nuovi:
                fermo = t("no data from the source for {s} s", s=f"{silenzio:g}")
            if fermo:
                _uccidi_albero(proc)
                codice = proc.returncode
                break
    finally:
        if proc.poll() is None:
            _uccidi_albero(proc)
        err.chiudi()
    if err.vietato:
        raise ValueError(f"Video: {passaggio.motivo}")
    nuovi = _nuovi(cartella, visti)  # the last ones may have appeared after the last round
    visti += nuovi
    if su_fotogramma:
        for p in nuovi:
            su_fotogramma(p)
    if not visti:
        if fermo:
            raise ValueError(t("Video: {why} and no frame extracted", why=fermo))
        if passaggio and passaggio.motivo:  # a redirect or a playlist towards an address that is not allowed
            raise ValueError(f"Video: {passaggio.motivo}")
        motivo = err.dettaglio() or t("unknown error")
        raise ValueError(t("Video: no frame extracted: check the source, the start and the duration (ffmpeg: {error}, "
                           "code {code})", error=motivo[:300], code=codice))
    return visti
