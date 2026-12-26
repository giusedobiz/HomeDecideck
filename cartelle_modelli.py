"""Where the models that run inside the program (not in LM Studio) are: models/<category>/<MODEL>, one subfolder per
category with the names of the Hugging Face tasks. To add one, a line in MODELLI is enough.

    models/timeseries_forecasting/TIMESTRAL   Timestral-209M (Forecast block)
    models/depth_estimation/DEPTH             Depth Anything V2 Metric, interni/ and esterni/ (Depth block)
    models/brain_encoding/TRIBEV2             TRIBE v2 by Meta with its own Python (Brain activity block)
    models/automatic_speech_recognition/VOXTRAL_REALTIME   Voxtral Mini 4B Realtime (Speech block)
    models/image_segmentation/MASCHERA             BiRefNet, BiRefNet lite, MODNet (Mask block)
    models/zero_shot_object_detection/RILEVA       omdet_turbo (fast) and llmdet_tiny (accurate) (Detect block)
    models/zero_shot_image_classification/CLASSIFICA   SigLIP 2 base and large (Classify block)
    models/text_to_3d/TRELLIS                      TRELLIS-text xlarge with its own Python (Text to 3D block)
    models/text_to_audio/YUE2                      YuE2-3B and its VAE with its own Python (Music block)

The old folders next to the program (TIMESTRAL, DEPTH) still work as long as the new one is not there: nothing breaks if they
have not been moved. In config.json "timestral_cartella", "depth_cartella" and "tribe_cartella" replace them."""
from pathlib import Path

__all__ = ["MODELS", "MODELLI", "cartella", "elenco"]  # it: function names

MODELS = "models"
# key (as in Allowed on the page) -> (category, folder of the model)
MODELLI = {
    "timestral": ("timeseries_forecasting", "TIMESTRAL"),
    "profondita": ("depth_estimation", "DEPTH"),
    "tribe": ("brain_encoding", "TRIBEV2"),
    "voce": ("automatic_speech_recognition", "VOXTRAL_REALTIME"),
    "maschera": ("image_segmentation", "MASCHERA"),
    "rileva": ("zero_shot_object_detection", "RILEVA"),
    "classifica": ("zero_shot_image_classification", "CLASSIFICA"),
    "testo3d": ("text_to_3d", "TRELLIS"),  # it: stored value
    "musica": ("text_to_audio", "YUE2"),
}


def cartella(chiave, app_dir):
    """The model's folder: models/<category>/<MODEL>, or the old one next to the program if the new one is not there yet."""
    categoria, nome = MODELLI[chiave]
    nuova = Path(app_dir) / MODELS / categoria / nome
    vecchia = Path(app_dir) / nome
    return vecchia if not nuova.exists() and vecchia.exists() else nuova


def elenco(app_dir):
    """All the models of the program: for each key, a dictionary with "categoria", "cartella" and "presente"."""
    out = {}
    for chiave, (categoria, _) in MODELLI.items():
        dove = cartella(chiave, app_dir)
        out[chiave] = {"categoria": categoria, "cartella": str(dove), "presente": dove.is_dir()}  # it: result keys
    return out
