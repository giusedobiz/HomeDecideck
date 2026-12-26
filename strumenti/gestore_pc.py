"""One manager for the models that run INSIDE the program (Mask, Detect, Classify, Timestral, Depth): a family of models
with several variants, each in a subfolder (e.g. models/image_segmentation/MASCHERA/birefnet), or a single one. It is
not a block: the *_modello.py modules use it and only say how a variant is loaded. Speech has its own
(voce_modello.py): streaming sessions keep the model busy for minutes with a lock of their own.

    Gestore(nome, cartella, varianti, carica, librerie, sottocartelle, dove)
        varianti: {variant: (files that must be in the subfolder, ...)}
        sottocartelle: {variant: subfolder name} when it is not called like the variant (e.g. veloce -> omdet_turbo)
        carica(variant_folder, variant) -> (object, device)   (at the first use, under gpu_pc.LAVORO)
        dove: the folder as the page calls it (e.g. models/depth_estimation/DEPTH), to say where the model goes
    disponibile(variant) -> (True, "") | (False, reason for the page, without paths of the PC)
    usa(variant, function) -> function(object): under the shared lock, with the GPU measurements
    stato() -> {"caricati", "dispositivo", "memoria_mib": {variant: MiB}}
    scarica() -> takes every variant out of memory (they load again by themselves at the next use)

Each variant is loaded at its first use (on the GPU if there is one) and after INATTIVO_S seconds without work they are all
unloaded. The libraries are imported only at the first use: the program starts just the same without them."""
import importlib.util
import json
import re
import struct
import threading
import time
from pathlib import Path

from lingua import language, port, t

from . import gpu_pc

__all__ = ["INATTIVO_S", "Gestore", "libera_cuda", "safetensors_completo", "senza_percorsi"]  # it: names

INATTIVO_S = 900          # 15 minutes without work: they are unloaded
_CONTROLLO_S = 30         # the folder check is repeated every 30 s at most
_RIGUARDA_S = 60          # idle time over while another model is working: look again after this long


def safetensors_completo(percorso):
    """True if the .safetensors file is whole: its header says how far the tensors go and the file reaches that point
    (an interrupted download leaves a shorter file, which would give an obscure error when loaded)."""
    try:
        with open(percorso, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            if n <= 0 or n > 100_000_000:
                return False
            testa = json.loads(f.read(n))
        fine = max((v["data_offsets"][1] for k, v in testa.items() if k != "__metadata__"), default=0)
        return Path(percorso).stat().st_size >= 8 + n + fine
    except (OSError, ValueError, KeyError, TypeError, struct.error):
        return False


def senza_percorsi(testo, cartella=""):
    """An error message for the page (reachable from the Internet): without the model's folder, the user's one and the
    other paths of the PC."""
    testo = str(testo)
    for vero, finto in ((str(cartella or ""), t("the model folder")), (str(Path.home()), "~")):
        if len(vero) > 3:
            for forma in (vero, vero.replace("\\", "/"), vero.replace("\\", "\\\\")):
                testo = testo.replace(forma, finto)
    return re.sub(r"[A-Za-z]:[\\/][^\s'\"<>|]*", "…", testo)


def libera_cuda():
    """Gives back to the GPU the memory of the models taken out (after dropping the references)."""
    import gc
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except ImportError:
        pass


class Gestore:
    def __init__(self, nome, cartella, varianti, carica, librerie=("torch", "transformers", "numpy", "PIL"),
                 log=lambda t: None, inattivo_s=INATTIVO_S, libera=libera_cuda, orologio=time.monotonic, misure=None,
                 installa="python -m pip install transformers pillow", sottocartelle=None, dove=""):
        self._nome, self.varianti, self.librerie, self.installa = nome, dict(varianti), tuple(librerie), installa
        self.sottocartelle, self.dove = dict(sottocartelle or {}), dove
        self.cartella = cartella if callable(cartella) else (lambda: cartella)
        self.log, self.inattivo_s, self.orologio = log, inattivo_s, orologio
        self._carica, self._libera = carica, libera
        self.misure = misure or gpu_pc.Misure()   # real GPU memory of each variant (GPU plan of the flows)
        self._lock = gpu_pc.LAVORO                # shared by the models of the program: exact measurements
        self._m, self._dove, self._timer = {}, None, None   # variant -> (folder, object)
        self._controllo = {}                                # variant -> (folder and language, when, outcome)

    @property
    def nome(self):
        return t(self._nome)

    def _dir(self, variante):
        return Path(self.cartella() or "") / self.sottocartelle.get(variante, variante)

    def _di(self, variante):
        """" birefnet" in the messages; nothing if there is a single model."""
        return f" {port(variante)}" if len(self.varianti) > 1 else ""

    def _carica_variante(self, cartella, variante):
        return self._carica(cartella, variante)

    def disponibile(self, variante):
        """(True, "") if the variant can be used, otherwise (False, reason for the user)."""
        if variante not in self.varianti:
            return False, t('{name}: unknown model "{model}" ({names})', name=self.nome, model=variante,
                            names=", ".join(self.varianti))
        cartella = self._dir(variante)
        prima, chiave = self._controllo.get(variante), (str(cartella), language())
        if prima and prima[0] == chiave and self.orologio() - prima[1] < _CONTROLLO_S:
            return prima[2]
        quale = {"name": self.nome, "variant": self._di(variante)}
        if not cartella.is_dir():
            esito = (False, t("{name}: model{variant} is not installed", **quale) + (f" ({self.dove})" if self.dove else ""))
        elif any(not (cartella / f).is_file() for f in self.varianti[variante]):
            esito = (False, t("{name}: model{variant} is missing some files ({files})", **quale,
                              files=", ".join(self.varianti[variante])))
        elif any(not safetensors_completo(cartella / f) for f in self.varianti[variante] if f.endswith(".safetensors")):
            esito = (False, t("{name}: the file of model{variant} is incomplete (download interrupted or in progress)",
                              **quale))
        else:
            manca = [m for m in self.librerie if importlib.util.find_spec(m) is None]
            esito = (False, t("{name}: the library {libraries} is missing ({command})", name=self.nome,
                              libraries=", ".join(manca), command=self.installa)) if manca \
                else (True, "")
        self._controllo[variante] = (chiave, self.orologio(), esito)
        return esito

    def presenti(self):
        """The variants installed (folder and files in place)."""
        return [v for v in self.varianti if self.disponibile(v)[0]]

    def stato(self):
        memoria = {v: self.misure.memoria(v)[0] for v in self.varianti if self.misure.memoria(v)[0] is not None}
        return {"caricati": sorted(self._m), "dispositivo": self._dove, "memoria_mib": memoria}

    def _oggetto(self, variante):
        cartella = str(self._dir(variante))
        if variante in self._m and self._m[variante][0] == cartella:
            return self._m[variante][1]
        ok, motivo = self.disponibile(variante)
        if not ok:
            raise ValueError(motivo)
        t0, prima, rotto = self.orologio(), self.misure.prima_del_carico(), None
        try:
            oggetto, dove = self._carica_variante(cartella, variante)
        except Exception as exc:  # noqa: BLE001 - broken libraries or files: an error of the block, the program goes on
            rotto = t("{name}: model{variant} does not load ({type}: {error})", name=self.nome, variant=self._di(variante),
                      type=type(exc).__name__, error=senza_percorsi(exc, cartella)[:160])
        if rotto:  # outside the except: while the error is alive it holds the pieces of the model already on the GPU
            self._libera()
            raise ValueError(rotto)
        self._m[variante], self._dove = (cartella, oggetto), dove
        self.misure.dopo_il_carico(variante, prima)
        self.log(t("{name}: model{variant} loaded on {device} in {s} s", name=self.nome, variant=self._di(variante),
                   device=dove, s=f"{self.orologio() - t0:.1f}"))
        return oggetto

    def _rimanda_scarico(self, dopo=None):
        if self._timer:
            self._timer.cancel()
        if self.inattivo_s:
            timer = threading.Timer(dopo or self.inattivo_s, lambda: self._scarica_se_fermo(timer))
            timer.daemon = True
            self._timer = timer
            timer.start()

    def _scarica_se_fermo(self, timer):
        """Idle time over: no unloading if another use came in the meantime (it has already set its own timer).
        If the GPU belongs to another model, look again later instead of waiting in line."""
        if not self._lock.acquire(blocking=False):
            if self._timer is timer:
                self._rimanda_scarico(min(_RIGUARDA_S, self.inattivo_s))
            return
        try:
            if self._timer is timer:
                self.scarica()
        finally:
            self._lock.release()

    def scarica(self):
        """Takes the variants out of memory (off the GPU): the next use loads them again."""
        with self._lock:
            if not self._m:
                return
            self._m = {}
            self._libera()
            self.log(f"{self.nome}: {t('models unloaded') if len(self.varianti) > 1 else t('model unloaded')}")

    def usa(self, variante, funzione):
        """funzione(object) with the variant loaded, under the shared lock and with the memory measurements."""
        with self._lock:
            oggetto = self._oggetto(variante)
            prima = self.misure.prima_dell_uso()
            try:
                risultato = funzione(oggetto)
                self.misure.dopo_l_uso(variante, prima)
                return risultato
            except (RuntimeError, ValueError) as exc:
                raise ValueError(f"{self.nome}: {exc}") from None
            finally:
                self._rimanda_scarico()
