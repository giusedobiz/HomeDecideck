"""The photos of the Depth block: opening them (from a wire, from a file in assets/, from an address), making them smaller,
coloring the depth map, summing it up in the outputs and saving it on request. It is not a block (it serves profondita.py)
and does not use the model: it can be tested without a GPU. Pillow and numpy are imported at the first use.

Where the photo comes from (apri):
    data:image/...;base64,...   a screenshot of the Browser, a frame of the Video, the photo uploaded with the run
    https://... or http://...   downloaded by the PC with the home network rule (as in the HTTP block), redirects included
    foto/nome.jpg, nome.png     a file in the assets folder next to the program (never outside: no .. and no absolute
                                paths, the page is reachable from the Internet)
It is always opened upright and without transparency (foto_rgb.py). originale() gives the bytes as they were, for those who
open it themselves. Summary in meters (riassunto): vicino and lontano (2nd and 98th percentile: one wrong pixel does not
count), media, al_punto (median around the chosen point), sinistra, centro and destra (medians of the thirds), griglia 8×8
(medians, JSON)."""
import base64
import io
import json
import math
import re
import time
from pathlib import Path

from lingua import t

from . import foto_rgb, rete

__all__ = ["BYTE_MAX", "PIXEL_MAX", "GRIGLIA", "FORMATI", "Assente", "apri", "originale",  # it: names
           "riduci", "colora", "data_url", "riassunto", "salva"]  # it: names

BYTE_MAX = 30 * 1024 * 1024          # a larger photo is not opened (not even from an address)
PIXEL_MAX = 60_000_000               # against decompression "bombs"
GRIGLIA = 8
FORMATI = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff")
_DATA_RE = re.compile(r"data:image/[a-zA-Z0-9.+-]+;base64,(.*)\Z", re.S)
# "turbo" colors (Google, Apache 2.0 license): 9 points to interpolate from, from blue (far) to red (near)
_TURBO = ((48, 18, 59), (70, 107, 227), (40, 188, 235), (50, 241, 151), (164, 252, 60), (237, 208, 58),
          (251, 128, 34), (211, 51, 3), (122, 4, 3))


class Assente(ValueError):
    """The file asked for is not in assets: for the check only a warning, it can still arrive."""

def _pil():
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = PIXEL_MAX
    return Image


def _da_byte(dati, dove):
    if len(dati) > BYTE_MAX:
        raise ValueError(t("{where}: the photo is larger than {mb} MB", where=dove, mb=BYTE_MAX // (1024 * 1024)))
    Image = _pil()
    try:
        im = Image.open(io.BytesIO(dati))
        im.load()
    except Exception:  # Pillow raises different errors for each broken format
        raise ValueError(t("{where}: it is not a readable image (JPEG, PNG, WebP...)", where=dove)) from None
    return foto_rgb.rgb(im)


def scarica(url, allow_local=False, deny_ports=(), timeout=20):
    """The bytes of a photo from an http(s) address: rete.scarica_get (IP fixed after the check of the home network,
    redirects checked, time limit, files cut short refused)."""
    dati = bytearray()
    rete.scarica_get(url, dati.extend, allow_local=allow_local, deny_ports=deny_ports, byte_max=BYTE_MAX,
                     tempo_max=60.0, timeout=timeout, accept="image/*")
    return bytes(dati)


def _file(nome, cartella):
    """The path of a photo in assets/ (ValueError if it goes outside the folder or is not there)."""
    nome = str(nome).strip().replace("\\", "/")
    if not nome or nome.startswith("/") or re.match(r"[A-Za-z]:", nome) or ".." in nome.split("/"):
        raise ValueError(t("the photo is a file in the assets folder (e.g. foto/cucina.jpg), an address or an image"))
    base = Path(cartella).resolve()
    p = (base / nome).resolve()
    if base not in p.parents or p.suffix.lower() not in FORMATI:
        raise ValueError(t('"{name}": an image in the assets folder is needed ({formats})', name=nome,
                           formats=", ".join(FORMATI)))
    if not p.is_file():
        raise Assente(t('the photo "{name}" is not in the assets folder', name=nome))
    return p


def apri(valore, cartella_assets, allow_local=False, deny_ports=(), scaricatore=scarica):
    """The photo (Pillow, RGB) from what arrives on the wire: data URL, address or file in assets."""
    if valore is None or not str(valore).strip():
        raise ValueError(t("no photo arrived"))
    testo = str(valore).strip()
    m = _DATA_RE.match(testo)
    if m:
        try:
            dati = base64.b64decode(m.group(1), validate=False)
        except ValueError:
            raise ValueError(t("the image (data URL) is not valid base64")) from None
        return _da_byte(dati, t("image"))
    if testo.startswith("data:"):
        raise ValueError(t("an image is needed (data:image/...)"))
    return _da_byte(*_leggi(testo, cartella_assets, allow_local, deny_ports, scaricatore))


def _leggi(testo, cartella_assets, allow_local, deny_ports, scaricatore):
    """(bytes, where from) of an address or of a file in assets."""
    if re.match(r"https?://", testo, re.I):
        return scaricatore(testo, allow_local, deny_ports), testo[:80]
    p = _file(testo, cartella_assets)
    return p.read_bytes(), p.name


def originale(valore, cartella_assets, allow_local=False, deny_ports=(), scaricatore=scarica):
    """The photo of an address or of a file in assets as a data URL, with its own bytes: no recompression (a 12 MP JPEG made
    again as PNG costs more than a second). It only checks that it is an image and that it is not huge."""
    dati, dove = _leggi(str(valore).strip(), cartella_assets, allow_local, deny_ports, scaricatore)
    if len(dati) > BYTE_MAX:
        raise ValueError(t("{where}: the photo is larger than {mb} MB", where=dove, mb=BYTE_MAX // (1024 * 1024)))
    try:
        with _pil().open(io.BytesIO(dati)) as im:
            formato = im.format.lower()
    except Exception:  # as in _da_byte
        raise ValueError(t("{where}: it is not a readable image (JPEG, PNG, WebP...)", where=dove)) from None
    return f"data:image/{formato};base64," + base64.b64encode(dati).decode()


def riduci(im, lato_max):
    """The photo with its longest side at most lato_max (phone photos are huge: the model works at ~518 px)."""
    if max(im.size) <= lato_max:
        return im
    f = lato_max / max(im.size)
    return im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), _pil().Resampling.LANCZOS)


def colora(profondita, modo="turbo"):
    """The colored map: near warm (red) and far cold (blue), or gray (near is light). Scale between the 2nd and the 98th
    percentile, as in the summary."""
    import numpy as np
    d = np.asarray(profondita, dtype=np.float32)
    lo, hi = np.percentile(d, 2), np.percentile(d, 98)
    t = 1.0 - np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)  # 1 = near
    if modo == "grigio":
        rgb = np.repeat((t * 255).astype(np.uint8)[..., None], 3, axis=2)
    else:
        lut = np.asarray(_TURBO, dtype=np.float32)
        x = t * (len(lut) - 1)
        i = np.clip(np.floor(x).astype(int), 0, len(lut) - 2)
        f = (x - i)[..., None]
        rgb = (lut[i] * (1 - f) + lut[i + 1] * f).astype(np.uint8)
    return _pil().fromarray(rgb, "RGB")


def data_url(im, formato="JPEG", qualita=85):
    buf = io.BytesIO()
    im.save(buf, format=formato, **({"quality": qualita} if formato == "JPEG" else {}))
    tipo = "jpeg" if formato == "JPEG" else formato.lower()
    return f"data:image/{tipo};base64," + base64.b64encode(buf.getvalue()).decode()


def _r(x):
    return None if x is None or not math.isfinite(float(x)) else round(float(x), 3)


def riassunto(profondita, punto=(50.0, 50.0)):
    """The numeric outputs in meters (see the comment of the module)."""
    import numpy as np
    d = np.asarray(profondita, dtype=np.float32)
    h, w = d.shape
    x, y = (min(max(int(punto[0] / 100 * w), 0), w - 1), min(max(int(punto[1] / 100 * h), 0), h - 1))
    rx, ry = max(1, w // 40), max(1, h // 40)  # a window of 5% around the point
    terzi = [d[:, i * w // 3:(i + 1) * w // 3] for i in range(3)]
    griglia = [[_r(np.median(d[r * h // GRIGLIA:(r + 1) * h // GRIGLIA, c * w // GRIGLIA:(c + 1) * w // GRIGLIA]))
                for c in range(GRIGLIA)] for r in range(GRIGLIA)]
    return {"vicino": _r(np.percentile(d, 2)), "lontano": _r(np.percentile(d, 98)), "media": _r(d.mean()),
            "al_punto": _r(np.median(d[max(0, y - ry):y + ry + 1, max(0, x - rx):x + rx + 1])),
            "sinistra": _r(np.median(terzi[0])), "centro": _r(np.median(terzi[1])), "destra": _r(np.median(terzi[2])),
            "griglia": json.dumps(griglia), "larghezza": w, "altezza": h}


def salva(cartella, prefisso, foto, mappa, dati, orologio=time.time):
    """Photo, map and numbers in cartella (created if missing): <prefisso>-<date-time>_foto.jpg, _profondita.png and .json.
    Returns the path of the saved photo (the other files have the same name)."""
    cartella = Path(cartella)
    cartella.mkdir(parents=True, exist_ok=True)
    t = orologio()
    prefisso = prefisso or "foto"  # it: file name
    base = f"{re.sub(r'[^A-Za-z0-9_-]+', '_', prefisso)[:40]}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(t))}" \
           f"-{int(t * 1000) % 1000:03d}"
    foto.save(cartella / f"{base}_foto.jpg", format="JPEG", quality=92)  # it: file name
    mappa.save(cartella / f"{base}_profondita.png", format="PNG")
    (cartella / f"{base}.json").write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(cartella / f"{base}_foto.jpg")  # it: file name
