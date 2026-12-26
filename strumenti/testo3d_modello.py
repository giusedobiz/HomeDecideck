"""The manager of Text to 3D (TRELLIS-text by Microsoft, MIT license, folder models/text_to_3d/TRELLIS): the process
testo3d_lavoratore.py with the Python of the folder, on the shared manager lavoratore_pc.py (on as long as it is needed:
~7 GB on the GPU, peak ~15 GB for an object; shut down after INATTIVO_S without objects). It is not a block: testo3d.py
uses it.

    disponibile() -> (True, "") | (False, reason without paths of the PC)
    genera(prompt, seed, qualita, uscita, nome, progresso, annullato, tempo_max_s) -> the "fatto" event of the worker
        ({"glb", "anteprima", "vertici", "facce", "tempi", …})
    stato() -> {"acceso", "in_corso", "memoria_mib", "caricamento_s"};  spegni()"""
from pathlib import Path

from lingua import N_, t

from . import lavoratore_pc
from .lavoratore_pc import _lancia_vero, python_di  # noqa: F401  (the tests use the real launcher with a fake)

__all__ = ["INATTIVO_S", "TEMPO_MAX_S", "VARIANTE", "Modello", "python_di"]  # it: names

INATTIVO_S = 600          # 10 minutes without objects: the process shuts down and the GPU is free again
TEMPO_MAX_S = 300         # an object must not take longer than this (at high quality ~10 s)
AVVIO_S = 240             # loading the model (~22 s; the first time spconv compiles the kernels)
VARIANTE = "xlarge"
LAVORATORE = Path(__file__).with_name("testo3d_lavoratore.py")  # it: file name
CARTELLA_PAGINA = "models/text_to_3d/TRELLIS"


def _controlla(cartella):
    if not (cartella / "_code").is_dir() or not (cartella / "pesi").is_dir():
        return t("{folder} needs the folders _code and pesi", folder=CARTELLA_PAGINA)
    return None


class Modello(lavoratore_pc.Lavoratore):
    def __init__(self, cartella, inattivo_s=INATTIVO_S, variante=VARIANTE, **k):
        super().__init__(N_("Text to 3D"), cartella, LAVORATORE, _controlla, avvio_s=AVVIO_S, inattivo_s=inattivo_s,
                         argomenti=(variante,), dove=CARTELLA_PAGINA, **k)

    def genera(self, prompt, seed=42, qualita="media", uscita=".", nome="", progresso=lambda ev: None,
               annullato=lambda: False, tempo_max_s=TEMPO_MAX_S):
        Path(uscita).mkdir(parents=True, exist_ok=True)
        richiesta = {"prompt": prompt, "seed": int(seed), "qualita": qualita, "uscita": str(uscita)}  # it: protocol
        if nome:
            richiesta["nome"] = nome
        return self.esegui(richiesta, progresso, annullato, tempo_max_s)
