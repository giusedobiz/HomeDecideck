"""The GPU memory of the models that run inside the program (PyTorch: Timestral, Depth Anything, TRIBE v2 in its own
process), really measured while they are used: the weights when the model loads, the peak during a forecast or an estimate.
It serves the GPU plan of the flows (how much memory a flow needs, whether it fits with the LM Studio models). It is not a
block. Without torch or without a CUDA GPU the measurements are None and the program uses the estimates written here.

Estimates measured on 27/10/2026 on an RTX 5090 (MiB): used until the model has been loaded in this session."""
import threading

__all__ = ["CONTESTO_CUDA_MIB", "STIME_MIB", "LAVORO", "allocata", "azzera_picco", "picco", "Misure"]

# one job on the GPU at a time among the models of the program (load or use): the CUDA counters belong to the whole process,
# so the measurements of a model's weights and peak do not include those of another one working at the same moment
LAVORO = threading.RLock()

CONTESTO_CUDA_MIB = 563   # the first time the program uses the GPU (once for the whole program)
STIME_MIB = {"timestral": 900, "profondita/interni": 2000, "profondita/esterni": 2000,
             "tribe": 14300,
             "voce": 8700,
             # Vision (05/11): measured on the 5090, fp16 weights + peak
             "maschera/birefnet": 1700, "maschera/birefnet_lite": 900, "maschera/modnet": 0,
             "rileva/veloce": 600, "rileva/preciso": 1900,
             "classifica/siglip2_base": 800, "classifica/siglip2_large": 1750,
             "testo3d": 15100,  # it: key
             "musica/poca": 6300,  # "low memory": 5.6 GB of torch + the CUDA context of the process
             # testo3d: TRELLIS-text xlarge (05/11), ~7 GB when on, peak 15,100 MiB for one object (nvidia-smi)
             # voce: Voxtral Mini 4B Realtime (31/10), bf16 weights + peak, measured
             # tribe: TRIBE v2 (30/10), peak 13,756 MiB (V-JEPA2 giant encoder) + CUDA context of the process
             "musica": 11700}  # YuE2-3B (05/11): peak of the process 10-11.7 GB (nvidia-smi), ~5.6 GB with low_vram


def _cuda():
    try:
        import torch
    except ImportError:
        return None
    return torch if torch.cuda.is_available() else None


def allocata():
    """MiB allocated by PyTorch in this process (None without a GPU)."""
    torch = _cuda()
    return torch.cuda.memory_allocated() / 2 ** 20 if torch else None


def azzera_picco():
    torch = _cuda()
    if torch:
        torch.cuda.reset_peak_memory_stats()


def picco():
    torch = _cuda()
    return torch.cuda.max_memory_allocated() / 2 ** 20 if torch else None


class Misure:
    """The measurements of a model manager: weights loaded and peak during use, by key (timestral, interni...).
    memoria(key) -> (MiB, "misurata") after the first use, otherwise (None, None)."""

    def __init__(self, allocata=allocata, azzera_picco=azzera_picco, picco=picco):
        self._allocata, self._azzera, self._picco = allocata, azzera_picco, picco
        self.pesi, self.uso = {}, {}

    def prima_del_carico(self):
        return self._allocata()

    def dopo_il_carico(self, chiave, prima):
        dopo = self._allocata()
        if prima is not None and dopo is not None:
            self.pesi[chiave] = max(0.0, dopo - prima)

    def prima_dell_uso(self):
        self._azzera()
        return self._allocata()

    def dopo_l_uso(self, chiave, prima):
        top = self._picco()
        if prima is not None and top is not None:
            self.uso[chiave] = max(self.uso.get(chiave, 0.0), top - prima)

    def memoria(self, chiave):
        if chiave not in self.pesi:
            return None, None
        return round(self.pesi[chiave] + self.uso.get(chiave, 0.0)), "misurata"  # it: stored value
