"""Mask block: separates the subject from the background of a photo (cutout) with BiRefNet or MODNet on the PC
(maschera_modello.py). The photo arrives on "immagine" as in Depth (screenshot, frame, crop from Detect, file in assets,
address; without a wire, the photo of the run).

Models: oggetti (BiRefNet: products, animals, people, fine edges), veloce (BiRefNet lite), ritratto (MODNet: people,
very fast on the CPU). Background of the cutout: trasparente (PNG), bianco, nero, grigio or sfocato.

Outputs: ritaglio (the photo with the background removed or changed), soggetto (only the box of the subject, to give to
Classify, Detect or a module), maschera (white = subject), copertura (% of the photo taken by the subject), riquadro
(JSON [x0, y0, x1, y1] in pixels), centro_x, centro_y (% of the photo), larghezza, altezza, file (with "salva").

It is used only if the program allows it (Vision among those allowed on the page and the model in the MASCHERA folder):
configura(stato, maschera, assets, salvataggi)."""
import json

from lingua import N_, port, t

from . import comune
from . import visione as V

TYPE, TITLE = "maschera", "maschera"
LENIENT = BRANCHES = False
THREADED = True                     # the first use loads the model (seconds): in the thread pool
INPUT = V.INPUT
IMMAGINI = (INPUT,)
MODELLI = {"oggetti": "birefnet", "veloce": "birefnet_lite", "ritratto": "modnet"}
SFONDI = {"trasparente": None, "bianco": (255, 255, 255), "nero": (0, 0, 0), "grigio": (128, 128, 128), "sfocato": "blur"}
LATO_DEFAULT = 1536
_NON_CONFIGURATO = N_("Mask is not configured in the program")
_stato = lambda variante="birefnet": (False, t(_NON_CONFIGURATO))  # noqa: E731
_maschera, _assets, _salvataggi = None, (lambda: "."), (lambda: ".")


def configura(stato, maschera, assets, salvataggi):
    """From the program: stato(variant) -> (allowed, reason); maschera(photo, variant) -> Pillow "L"; assets() and
    salvataggi() -> folders."""
    global _stato, _maschera, _assets, _salvataggi
    _stato, _maschera, _assets, _salvataggi = stato, maschera, assets, salvataggi


def stato(variante="birefnet"):
    return _stato(variante)


def voce_gpu(node):
    return f"pc:maschera/{MODELLI.get(node.get('modello'), 'birefnet')}"  # it: key


def clean(n):
    modello = str(n.get("modello") or "oggetti").strip().lower()  # it: stored value
    if modello not in MODELLI:
        raise ValueError(t("Mask: invalid model (oggetti = objects, veloce = fast, ritratto = portrait)"))
    sfondo = str(n.get("sfondo") or "trasparente").strip().lower()
    if sfondo not in SFONDI:
        raise ValueError(t("Mask: invalid background (trasparente = transparent, bianco = white, nero = black, "
                           "grigio = gray, sfocato = blurred)"))
    try:
        soglia = int(float(str(n.get("soglia") if n.get("soglia") not in (None, "") else 0).replace(",", ".")))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(t("Mask: the threshold is a number from 0 to 99")) from None
    if not 0 <= soglia <= 99:
        raise ValueError(t("Mask: the threshold goes from 0 (soft edges) to 99"))
    return {"modello": modello, "sfondo": sfondo, "soglia": soglia, "lato_max": V.lato(n, LATO_DEFAULT),  # it: keys
            "salva": comune.flag(n.get("salva")) if n.get("salva") is not None else False,  # it: key
            "nome": V.nome_file(n.get("nome"), "")[:40], "values": comune.fixed_values(n.get("values"), t("Mask"))}


def inputs(node):
    return [INPUT]


def outputs(node, sources):
    return {"ritaglio": ("image", None), "soggetto": ("image", None), "maschera": ("image", None),
            **{k: ("number", None) for k in ("copertura", "centro_x", "centro_y", "larghezza", "altezza")},
            "riquadro": ("text", None), "file": ("text", None)}


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato(MODELLI[node["modello"]])  # it: key
    if not ok:
        result.append(("error", f"{title}: {motivo}"))
    result += V.check_immagine(node, title, sources, fixed, fields, _assets())
    result.append(("info", t("{title}: cutout with the {model} model, {background} background", title=title,
                             model=port(node["modello"]), background=port(node["sfondo"]))  # it: keys
                           + (t(", saves in risultati/maschera") if node["salva"] else "")))  # it: key
    return result


def componi(foto, alpha, sfondo):
    """The cutout: transparent RGBA, or the photo over a color or over itself blurred."""
    from PIL import Image, ImageFilter
    if SFONDI[sfondo] is None:
        out = foto.convert("RGBA")
        out.putalpha(alpha)
        return out
    fondo = foto.filter(ImageFilter.GaussianBlur(max(4, max(foto.size) // 60))) if SFONDI[sfondo] == "blur" \
        else Image.new("RGB", foto.size, SFONDI[sfondo])
    return Image.composite(foto, fondo, alpha)


def misure(alpha):
    """Coverage (%), box of the subject (pixels) and center (%) from the mask (subject = alpha ≥ 50%)."""
    import numpy as np
    a = np.asarray(alpha) >= 128
    h, w = a.shape
    if not a.any():
        return {"copertura": 0.0, "riquadro": None, "centro_x": None, "centro_y": None}
    righe, colonne = np.where(a.any(axis=1))[0], np.where(a.any(axis=0))[0]
    x0, x1, y0, y1 = int(colonne[0]), int(colonne[-1]) + 1, int(righe[0]), int(righe[-1]) + 1
    return {"copertura": round(float(a.mean()) * 100, 2), "riquadro": [x0, y0, x1, y1],
            "centro_x": round((x0 + x1) / 2 / w * 100, 1), "centro_y": round((y0 + y1) / 2 / h * 100, 1)}


def run(node, arrived, sources, ctx=None):
    ctx = ctx or {}
    variante = MODELLI[node["modello"]]  # it: key
    ok, motivo = _stato(variante)
    if not ok or _maschera is None:
        raise ValueError(motivo if not ok else t(_NON_CONFIGURATO))
    foto = V.foto(arrived.get(INPUT), sources, ctx, _assets(), t("Mask"), node["lato_max"])
    alpha = _maschera(foto, variante)
    if node["soglia"]:  # sharp edges: subject above the threshold, background below
        limite = round(node["soglia"] * 255 / 100)
        alpha = alpha.point(lambda v: 255 if v >= limite else 0)
    m = misure(alpha)
    ritaglio = componi(foto, alpha, node["sfondo"])
    soggetto = ritaglio.crop(m["riquadro"]) if m["riquadro"] else ritaglio
    trasparente = node["sfondo"] == "trasparente"
    file = ""
    if node["salva"]:  # it: key
        file = V.salva(_salvataggi(), node["nome"] or TITLE,
                       {"ritaglio": (ritaglio, "PNG" if trasparente else "JPEG"), "maschera": (alpha, "PNG")},
                       {**m, "modello": node["modello"], "sfondo": node["sfondo"]})  # it: keys
    return {"ritaglio": V.png(ritaglio) if trasparente else V.jpeg(ritaglio),
            "soggetto": V.png(soggetto) if trasparente else V.jpeg(soggetto), "maschera": V.png(alpha),
            "copertura": m["copertura"], "riquadro": json.dumps(m["riquadro"]) if m["riquadro"] else "",
            "centro_x": m["centro_x"], "centro_y": m["centro_y"], "larghezza": foto.width, "altezza": foto.height,
            "file": file}


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), **{f"{title}.{k}": out.get(k, "") for k in ("copertura", "riquadro", "file")}}
