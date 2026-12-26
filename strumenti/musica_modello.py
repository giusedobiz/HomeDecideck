"""The manager of Music (YuE2-3B by m-a-p: songs from style + lyrics, 48 kHz stereo; weights CC BY-NC 4.0, non-commercial
use, code Apache 2.0; folder models/text_to_audio/YUE2): the process musica_lavoratore.py with the Python of the folder, on
the shared manager lavoratore_pc.py. The worker keeps the model in RAM (~9 GB) and brings it to the GPU only during a song
(peak ~12 GB, ~5.6 GB with low_vram); after INATTIVO_S without songs it shuts down. It is not a block: musica.py uses it.

    genera(stile, testo, uscita, seme, cot, max_secondi, low_vram, spartito, progresso, annullato) -> "fatto" event
        ({"file", "secondi", "troncata", "seed", "strumentale", "spartito", "tempi", …})"""
from pathlib import Path

from lingua import N_, t

from . import lavoratore_pc

__all__ = ["INATTIVO_S", "TEMPO_MAX_S", "Modello"]  # it: names

INATTIVO_S = 900          # 15 minutes without songs: the process shuts down (RAM and GPU free)
TEMPO_MAX_S = 900         # a 6-minute song takes ~3 minutes of computing: a wide margin
AVVIO_S = 180
LAVORATORE = Path(__file__).with_name("musica_lavoratore.py")
CARTELLA_PAGINA = "models/text_to_audio/YUE2"


def _controlla(cartella):
    if not (cartella / "weights" / "YuE2-3B").is_dir() or not (cartella / "weights" / "YuE2-Vae").is_dir():
        return t("{folder} needs weights/YuE2-3B and weights/YuE2-Vae", folder=CARTELLA_PAGINA)
    return None


class Modello(lavoratore_pc.Lavoratore):
    def __init__(self, cartella, inattivo_s=INATTIVO_S, **k):
        super().__init__(N_("Music"), cartella, LAVORATORE, _controlla, avvio_s=AVVIO_S, inattivo_s=inattivo_s,
                         dove=CARTELLA_PAGINA, **k)

    def genera(self, stile, testo="", uscita="canzone.wav", seme=None, cot="full", max_secondi=None, low_vram=False,
               spartito=None, progresso=lambda ev: None, annullato=lambda: False, tempo_max_s=TEMPO_MAX_S):
        Path(uscita).parent.mkdir(parents=True, exist_ok=True)
        richiesta = {"style": stile, "lyrics": testo or "", "cot": cot, "low_vram": bool(low_vram),
                     "uscita": str(Path(uscita).resolve())}  # it: protocol
        if seme is not None:
            richiesta["seed"] = int(seme)
        if max_secondi:
            richiesta["max_secondi"] = int(max_secondi)  # it: protocol
        if spartito:
            richiesta["abc"] = spartito
        return self.esegui(richiesta, progresso, annullato, tempo_max_s)
