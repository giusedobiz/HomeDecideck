"""The models of the Detect block (models/zero_shot_object_detection/RILEVA): they find in the photo the objects written in
words (zero-shot, no training) and give a label, a score and a box for each. It is not a block: rileva.py uses it. The
labels must be in English (the models read English): the block translates the most common Italian ones by itself.

    veloce   OmDet-Turbo (Apache 2.0, Swin-T): made for real time
    preciso  LLMDet tiny (Apache 2.0, Swin-T): Grounding DINO trained with an LLM, more accurate

Rilevatori(folder).rileva(photo, labels, variant, threshold) -> [{"etichetta", "punteggio", "riquadro": [x0, y0,
x1, y1] in pixels}] from the most certain."""
from lingua import N_

from . import gestore_pc

__all__ = ["VARIANTI", "Rilevatori"]

_FILE = ("config.json", "model.safetensors", "preprocessor_config.json")
VARIANTI = {"veloce": _FILE, "preciso": _FILE}
SOTTOCARTELLE = {"veloce": "omdet_turbo", "preciso": "llmdet_tiny"}  # the folders have the name of the model


def _carica_vero(cartella, variante):
    import torch
    from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    processore = AutoProcessor.from_pretrained(str(cartella))
    modello = AutoModelForZeroShotObjectDetection.from_pretrained(str(cartella)).to(dispositivo).eval()
    return (variante, processore, modello, dispositivo), dispositivo


def _rileva_vero(caricato, foto, etichette, soglia):
    import torch
    variante, processore, modello, dispositivo = caricato
    foto = foto.convert("RGB")
    dimensioni = [(foto.height, foto.width)]
    if variante == "veloce":  # OmDet-Turbo: the classes as a plain list
        x = processore(images=foto, text=list(etichette), return_tensors="pt").to(dispositivo)
        with torch.inference_mode(), torch.autocast(dispositivo, dtype=torch.float16, enabled=dispositivo == "cuda"):
            uscite = modello(**x)
        r = processore.post_process_grounded_object_detection(uscite, text_labels=[list(etichette)], threshold=soglia,
                                                              nms_threshold=0.3, target_sizes=dimensioni)[0]
    else:  # Grounding DINO (LLMDet): one list of classes per photo
        x = processore(images=foto, text=[list(etichette)], return_tensors="pt").to(dispositivo)
        with torch.inference_mode(), torch.autocast(dispositivo, dtype=torch.float16, enabled=dispositivo == "cuda"):
            uscite = modello(**x)
        r = processore.post_process_grounded_object_detection(uscite, x["input_ids"], threshold=soglia,
                                                              text_threshold=soglia, target_sizes=dimensioni)[0]
    nomi = r.get("text_labels") or r.get("labels")
    oggetti = []
    for box, punteggio, nome in zip(r["boxes"].float().cpu().tolist(), r["scores"].float().cpu().tolist(), nomi):
        nome = nome if isinstance(nome, str) else etichette[int(nome)]
        if not nome:  # Grounding DINO sometimes does not know which label a box belongs to: it is discarded
            continue
        x0, y0, x1, y1 = (max(0.0, min(float(v), lim)) for v, lim in zip(box, (foto.width, foto.height) * 2))
        oggetti.append({"etichetta": nome, "punteggio": round(float(punteggio), 4),
                        "riquadro": [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)]})
    return sorted(oggetti, key=lambda o: -o["punteggio"])


class Rilevatori(gestore_pc.Gestore):
    def __init__(self, cartella, log=lambda t: None, carica=_carica_vero, rileva_fn=_rileva_vero, **k):
        super().__init__(N_("Detect"), cartella, VARIANTI, carica, log=log, sottocartelle=SOTTOCARTELLE, **k)
        self._rileva = rileva_fn

    def rileva(self, foto, etichette, variante="veloce", soglia=0.3):
        """The objects found, from the most certain: [{"etichetta", "punteggio", "riquadro": [x0, y0, x1, y1] px}]."""
        return self.usa(variante, lambda caricato: self._rileva(caricato, foto, list(etichette), float(soglia)))
