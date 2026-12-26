"""The depth models on the PC (Depth Anything V2 Metric Large, folder models/depth_estimation/DEPTH): one for indoor scenes
(DEPTH/interni) and one for outdoor ones (DEPTH/esterni), which give the distance in meters of every pixel. It is not a
block: profondita.py uses it. A single manager for the program (Modelli): each model is loaded at its first use on the GPU
if there is one (CUDA), otherwise on the CPU; the estimates go one at a time (lock); after INATTIVO_S seconds without
estimates the models are unloaded and free the GPU memory.

The libraries (transformers, torch, numpy) are imported only at the first use: the program starts just the same without them.
    disponibile(scene) -> (True, "") | (False, reason)   folder with config.json, preprocessor_config.json and
                                                          model.safetensors; libraries installed
    stima(photo, scene) -> depth in meters (numpy, as high and as wide as the photo)
    stato() -> {"caricati", "dispositivo", "memoria_mib": {scene: MiB measured}}   (gpu_pc, after the first use)"""
from lingua import N_, t

from . import gestore_pc
from .gestore_pc import INATTIVO_S                # 15 minutes without estimates: they are unloaded

__all__ = ["SCENE", "INATTIVO_S", "FILE_MODELLO", "Modelli"]  # it: names

SCENE = ("interni", "esterni")                    # subfolders of DEPTH
FILE_MODELLO = ("config.json", "preprocessor_config.json", "model.safetensors")


def _carica_vero(cartella):
    """(processor, model, device) with the real libraries: GPU if there is one."""
    import torch
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    processore = AutoImageProcessor.from_pretrained(str(cartella))
    modello = AutoModelForDepthEstimation.from_pretrained(str(cartella)).to(dispositivo).eval()
    return processore, modello, dispositivo


def _stima_vera(caricato, foto):
    import torch
    processore, modello, dispositivo = caricato
    ingressi = processore(images=foto, return_tensors="pt").to(dispositivo)
    with torch.inference_mode():
        uscite = modello(**ingressi)
    finale = processore.post_process_depth_estimation(uscite, target_sizes=[(foto.height, foto.width)])
    return finale[0]["predicted_depth"].float().cpu().numpy()


class Modelli(gestore_pc.Gestore):
    def __init__(self, cartella, log=lambda t: None, inattivo_s=INATTIVO_S, carica=_carica_vero, stima_fn=_stima_vera, **k):
        super().__init__(N_("Depth"), cartella, dict.fromkeys(SCENE, FILE_MODELLO), carica, log=log,
                         inattivo_s=inattivo_s, dove="models/depth_estimation/DEPTH", **k)
        self._stima = stima_fn

    def _carica_variante(self, cartella, variante):
        caricato = self._carica(cartella)
        return caricato, caricato[-1]

    def disponibile(self, scena="interni"):
        """(True, "") if it can be used, otherwise (False, reason for the user)."""
        if scena not in SCENE:
            return False, t('Depth: unknown scene "{scene}" (interni = indoor, esterni = outdoor)', scene=scena)
        return super().disponibile(scena)

    def stima(self, foto, scena="interni"):
        """The depth in meters of every pixel of the photo (Pillow RGB): numpy height × width."""
        return self.usa(scena, lambda caricato: self._stima(caricato, foto))
