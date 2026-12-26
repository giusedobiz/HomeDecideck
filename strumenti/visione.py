"""The parts shared by the blocks that look at a photo (Mask, Detect, Classify): the photo from a wire, from a value or
the photo of the run; the labels written in words; the check of the image input; saving in risultati/<block>. It is not a
block. Photos are opened as in Depth (profondita_immagini: a file in assets, an https address, a data URL, with the size
limits)."""
import json
import re
import time
from pathlib import Path

from lingua import t

from . import comune
from . import profondita_immagini as I

__all__ = ["INPUT", "ETICHETTE_MAX", "foto", "etichette", "check_immagine", "check_etichette", "lato", "png",  # it: names
           "jpeg", "salva", "nome_file"]  # it: names

INPUT = "immagine"  # it: input name
ETICHETTE_MAX = 100
LATO_MIN, LATO_MAX = 256, 4096


def foto(valore, sources, ctx, assets, nome, lato_max):
    """The photo (Pillow RGB, at most lato_max) from the wire or the value, otherwise the first one of the run."""
    if isinstance(valore, dict):  # the response of a module (choice): the file it chose
        valore = comune.testo(valore)
    if INPUT in sources and (valore is None or not str(valore).strip()):
        raise ValueError(t("{block}: no image arrived on the image wire (e.g. a discarded screenshot)", block=nome))
    if valore is None or not str(valore).strip():  # no wire and no value: the first photo of the run
        valore = next(iter(ctx.get("immagini") or []), None)  # it: key
    im = I.apri(valore, assets, bool(ctx.get("allow_local")), ctx.get("deny_ports") or ())
    return I.riduci(im.convert("RGB"), lato_max)


def etichette(valore, nome=None):
    """The labels from a text ("cat, dog" or one per line) or from a JSON list; no duplicates, in order."""
    if isinstance(valore, dict):
        valore = comune.testo(valore)
    if isinstance(valore, (list, tuple)):
        parti = [str(v) for v in valore]
    else:
        testo = str(valore if valore is not None else "").strip()  # 0 is a label, not "empty"
        parti = None
        if testo.startswith("["):
            try:
                dati = json.loads(testo)
                parti = [str(v) for v in dati] if isinstance(dati, list) else None
            except ValueError:
                parti = None
        if parti is None:
            parti = re.split(r"[,;\n]+", testo)
    visti, out = set(), []
    for p in parti:
        p = " ".join(p.split())[:80]
        if p and p.lower() not in visti:
            visti.add(p.lower())
            out.append(p)
    if len(out) > ETICHETTE_MAX:
        raise ValueError(t("{block}: at most {n} labels", block=nome or t("Labels"), n=ETICHETTE_MAX))
    return out


def check_immagine(node, title, sources, fixed, fields, assets):
    """The messages of the check for the image input (as in Depth)."""
    result = []
    kind = sources.get(INPUT, ("text", None))[0]
    if INPUT in sources and kind not in ("image", "text", "choice"):
        result.append(("error", t("{title}: image receives {what}, not a photo (connect a screenshot, a frame, a crop or a "
                                  "text with the file)", title=title, what=t("a branch") if kind == "gate" else t("a value"))))
    elif INPUT not in sources and str(fixed.get(INPUT, "")).strip():
        fisso = str(fixed[INPUT]).strip()
        if not fisso.startswith("data:") and not re.match(r"https?://", fisso, re.I):
            try:
                I._file(fisso, assets)
            except ValueError as exc:
                result.append(("warning" if isinstance(exc, I.Assente) else "error", f"{title}: {exc}"))
    elif INPUT not in sources and not str(fixed.get(INPUT, "")).strip() and INPUT not in fields:
        result.append(("info", t("{title}: uses the first photo of the run (uploaded on the page or passed by the API)",
                                 title=title)))
    return result


def check_etichette(node, title, sources, fixed, fields, campo="etichette"):
    """The labels come from a wire, from a value or from the field of the block: at least one."""
    if campo in sources or campo in fields:
        return []
    testo = str(fixed.get(campo, "")).strip() or node.get(campo, "")
    try:
        if not etichette(testo):
            return [("error", t("{title}: write at least one label (e.g. cat, dog, car)", title=title))]
    except ValueError as exc:
        return [("error", f"{title}: {exc}")]
    return []


def lato(n, default):
    try:
        return min(max(int(float(n.get("lato_max") or default)), LATO_MIN), LATO_MAX)
    except (TypeError, ValueError, OverflowError):
        return default


def png(im):
    return I.data_url(im, "PNG")


def jpeg(im, qualita=88):
    return I.data_url(im.convert("RGB"), "JPEG", qualita)


def nome_file(testo, predefinito):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(testo or "").strip())[:40] or predefinito


def salva(cartella, prefisso, immagini, dati, orologio=time.time):
    """The images ({suffix: (Pillow, "PNG"|"JPEG")}) and the JSON data in cartella (created if missing), with the same name
    <prefix>-<date-time>; returns the path of the first file."""
    cartella = Path(cartella)
    cartella.mkdir(parents=True, exist_ok=True)
    t = orologio()
    nome = nome_file(prefisso, "foto")  # it: file name
    base = f"{nome}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(t))}-{int(t * 1000) % 1000:03d}"
    primo = None
    for suffisso, (im, formato) in immagini.items():
        file = cartella / f"{base}_{suffisso}.{'png' if formato == 'PNG' else 'jpg'}"
        (im if formato == "PNG" else im.convert("RGB")).save(file, format=formato, **({"quality": 92} if formato == "JPEG" else {}))
        primo = primo or file
    (cartella / f"{base}.json").write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(primo or cartella / f"{base}.json")
