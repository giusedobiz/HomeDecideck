"""The models of the Mask block (models/image_segmentation/MASCHERA): they separate the subject from the background and give
the mask (alpha, 0 background … 255 subject). It is not a block: maschera.py uses it, through the shared manager.

    birefnet        BiRefNet (MIT, 0.2 B): objects, products, animals, people; fine edges (hair, nets); 1024×1024
    birefnet_lite   BiRefNet lite (MIT, 44 M): the same, faster and a little less precise
    modnet          MODNet (Apache 2.0, ONNX on the CPU): portraits of people, very fast

Maschere(folder).maschera(photo, variant) -> "L" image as large as the photo."""
from lingua import N_

from . import gestore_pc

__all__ = ["VARIANTI", "Maschere"]

_BIREFNET = ("config.json", "model.safetensors", "birefnet.py", "BiRefNet_config.py")
VARIANTI = {"birefnet": _BIREFNET, "birefnet_lite": _BIREFNET, "modnet": ("onnx/model.onnx", "preprocessor_config.json")}
LATO_BIREFNET = 1024        # BiRefNet works at 1024×1024
LATO_MODNET = 512           # MODNet: the short side at 512, multiples of 32
_MEDIA, _DEV = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)


def _carica_vero(cartella, variante):
    if variante == "modnet":
        import onnxruntime as ort
        opzioni = ort.SessionOptions()
        opzioni.log_severity_level = 3
        sessione = ort.InferenceSession(str(cartella) + "/onnx/model.onnx", opzioni, providers=["CPUExecutionProvider"])
        return ("modnet", sessione, "cpu"), "cpu"
    import torch
    from transformers import AutoModelForImageSegmentation
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    torch.set_float32_matmul_precision("high")
    # the model's code is in its folder (downloaded once, fixed): trust_remote_code reads it from there
    modello = AutoModelForImageSegmentation.from_pretrained(str(cartella), trust_remote_code=True)
    modello = modello.to(dispositivo).eval()
    if dispositivo == "cuda":
        modello = modello.half()
    return ("birefnet", modello, dispositivo), dispositivo


def _maschera_birefnet(caricato, foto):
    import numpy as np
    import torch
    from PIL import Image
    _, modello, dispositivo = caricato
    x = np.asarray(foto.convert("RGB").resize((LATO_BIREFNET, LATO_BIREFNET), Image.BILINEAR), dtype=np.float32) / 255
    x = (x - np.array(_MEDIA, dtype=np.float32)) / np.array(_DEV, dtype=np.float32)
    t = torch.from_numpy(x.transpose(2, 0, 1)).unsqueeze(0).to(dispositivo)
    t = t.half() if dispositivo == "cuda" else t
    with torch.inference_mode():
        pred = modello(t)[-1].sigmoid().float()
        pred = torch.nn.functional.interpolate(pred, size=(foto.height, foto.width), mode="bilinear", align_corners=False)
    return Image.fromarray((pred[0, 0].clamp(0, 1).cpu().numpy() * 255).round().astype("uint8"), "L")


def _maschera_modnet(caricato, foto):
    import numpy as np
    from PIL import Image
    _, sessione, _ = caricato
    scala = LATO_MODNET / min(foto.width, foto.height)
    larghezza = max(32, int(foto.width * scala) // 32 * 32)
    altezza = max(32, int(foto.height * scala) // 32 * 32)
    x = np.asarray(foto.convert("RGB").resize((larghezza, altezza), Image.BILINEAR), dtype=np.float32) / 255
    x = ((x - 0.5) / 0.5).transpose(2, 0, 1)[None]
    alpha = sessione.run(None, {sessione.get_inputs()[0].name: x})[0][0, 0]
    piccola = Image.fromarray((np.clip(alpha, 0, 1) * 255).round().astype("uint8"), "L")
    return piccola.resize((foto.width, foto.height), Image.BILINEAR)


def _maschera_vera(caricato, foto):
    return _maschera_modnet(caricato, foto) if caricato[0] == "modnet" else _maschera_birefnet(caricato, foto)


class Maschere(gestore_pc.Gestore):
    def __init__(self, cartella, log=lambda t: None, carica=_carica_vero, maschera_fn=_maschera_vera, **k):
        super().__init__(N_("Mask"), cartella, VARIANTI, carica,
                         librerie=("torch", "transformers", "numpy", "PIL", "timm", "kornia", "einops", "onnxruntime"),
                         log=log, installa="python -m pip install transformers timm kornia einops onnxruntime", **k)
        self._maschera = maschera_fn

    def maschera(self, foto, variante="birefnet"):
        """The mask of the subject (Pillow "L", as large as the photo: 255 subject, 0 background)."""
        return self.usa(variante, lambda caricato: self._maschera(caricato, foto))
