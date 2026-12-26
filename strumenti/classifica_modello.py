"""The models of the Classify block (models/zero_shot_image_classification/CLASSIFICA): they say how much a photo matches
each label written in words, without training (zero-shot). SigLIP 2 by Google (Apache 2.0), multilingual: the labels
can be written in Italian too. It is not a block: classifica.py uses it.

    siglip2_base    86 M + text, 224 px: very fast
    siglip2_large   300 M + text, 256 px: more accurate

The labels are turned into vectors only once (cache): one photo after another costs only the image.
Classificatori(folder).punteggi(photo, labels, variant, sentence) -> [probability 0..1 per label] (sigmoid: each one on
its own, they do not add up to 1)."""
import threading
from collections import OrderedDict

from lingua import N_, t

from . import gestore_pc

__all__ = ["VARIANTI", "FRASE", "Classificatori"]

_FILE = ("config.json", "model.safetensors", "preprocessor_config.json", "tokenizer_config.json")
VARIANTI = {"siglip2_base": _FILE, "siglip2_large": _FILE}
FRASE = N_("a photo of {}.")       # the sentence around each label (SigLIP learned from captions)
CACHE_MAX = 64                      # sets of labels kept ready


def _carica_vero(cartella, variante):
    import torch
    from transformers import AutoModel, AutoProcessor
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    processore = AutoProcessor.from_pretrained(str(cartella))
    modello = AutoModel.from_pretrained(str(cartella), dtype=torch.float16 if dispositivo == "cuda" else torch.float32)
    return (processore, modello.to(dispositivo).eval(), dispositivo), dispositivo


def _testo_vero(caricato, frasi):
    import torch
    processore, modello, dispositivo = caricato
    x = processore(text=frasi, padding="max_length", max_length=64, return_tensors="pt").to(dispositivo)
    with torch.inference_mode():
        t = modello.get_text_features(**x)
        t = getattr(t, "pooler_output", t)
    return torch.nn.functional.normalize(t.float(), dim=-1)


def _immagini_vere(caricato, foto):
    import torch
    processore, modello, dispositivo = caricato
    x = processore(images=[f.convert("RGB") for f in foto], return_tensors="pt").to(dispositivo)
    x = {k: (v.to(modello.dtype) if v.is_floating_point() else v) for k, v in x.items()}
    with torch.inference_mode():
        v = modello.get_image_features(**x)
        v = getattr(v, "pooler_output", v)
    return torch.nn.functional.normalize(v.float(), dim=-1)


def _punteggi_veri(caricato, img, testo):
    import torch
    _, modello, _ = caricato
    with torch.inference_mode():
        logit = img @ testo.T * modello.logit_scale.exp().float() + modello.logit_bias.float()
    return torch.sigmoid(logit).cpu().tolist()


class Classificatori(gestore_pc.Gestore):
    def __init__(self, cartella, log=lambda t: None, carica=_carica_vero, testo_fn=_testo_vero,
                 immagini_fn=_immagini_vere, punteggi_fn=_punteggi_veri, **k):
        super().__init__(N_("Classify"), cartella, VARIANTI, carica, log=log, **k)
        self._testo, self._immagini, self._punteggi = testo_fn, immagini_fn, punteggi_fn
        self._cache, self._cache_lock = OrderedDict(), threading.Lock()

    def scarica(self):
        with self._cache_lock:
            self._cache.clear()  # the vectors are on the GPU with the model
        super().scarica()

    def _vettori(self, caricato, variante, etichette, frase):
        chiave = (variante, frase, tuple(etichette))
        with self._cache_lock:
            if chiave in self._cache:
                self._cache.move_to_end(chiave)
                return self._cache[chiave]
        vettori = self._testo(caricato, [frase.format(e) if "{}" in frase else f"{frase} {e}".strip() for e in etichette])
        with self._cache_lock:
            self._cache[chiave] = vettori
            while len(self._cache) > CACHE_MAX:
                self._cache.popitem(last=False)
        return vettori

    def punteggi(self, foto, etichette, variante="siglip2_base", frase=None):
        """For each photo (one or a list) the list of the probabilities, one per label (0..1, independent)."""
        sola = not isinstance(foto, (list, tuple))
        foto, frase = [foto] if sola else list(foto), frase or t(FRASE)

        def calcola(caricato):
            testo = self._vettori(caricato, variante, etichette, frase)
            return self._punteggi(caricato, self._immagini(caricato, foto), testo)
        risultato = self.usa(variante, calcola)
        return risultato[0] if sola else risultato
