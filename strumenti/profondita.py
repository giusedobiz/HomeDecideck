"""Depth block: measures how far every point of a photo is, in meters, with Depth Anything V2 on the PC
(profondita_modello.py: a model for indoor and one for outdoor scenes). The photo arrives on "immagine": a screenshot of the
Browser, a frame of the Video, another map, a file in assets/ (e.g. foto/cucina.jpg) or an address; without a wire or a
value, the first photo of the run (uploaded on the page or passed by the API). Outputs: mappa (colored image: red near,
blue far), vicino, lontano, media, al_punto (the distance at the chosen point), sinistra, centro, destra (medians of the
thirds), griglia (8×8 in meters, JSON), larghezza, altezza, file (where it is saved, if it is saved). The photo is just
used (temporary) or saved with the map and the numbers in risultati/profondita.

It is used only if the program allows it: Depth Anything among the models allowed on the page and the models in the DEPTH
folder. The program says so with configura(stato, stima, assets, salvataggi); without it the check gives a clear error."""
import re

from lingua import N_, port, t

from . import comune
from . import profondita_immagini as I

TYPE, TITLE = "profondita", "profondità"  # it: stored value
LENIENT = BRANCHES = False
THREADED = True                     # the first use loads the model (seconds): in the thread pool, like Browser
INPUT = "immagine"  # it: input name
IMMAGINI = (INPUT,)                # inputs that accept an image wire (screenshot, frame, map)
SCENE = ("interni", "esterni")
COLORI = ("turbo", "grigio")
LATO_MIN, LATO_MAX, LATO_DEFAULT = 256, 4096, 1024
NUMERI = ("vicino", "lontano", "media", "al_punto", "sinistra", "centro", "destra", "larghezza", "altezza")
_NON_CONFIGURATO = N_("Depth is not configured in the program")
_stato = lambda scena="interni": (False, t(_NON_CONFIGURATO))  # noqa: E731
_stima, _assets, _salvataggi = None, (lambda: "."), (lambda: ".")


def configura(stato, stima, assets, salvataggi):
    """From the program: stato(scene) -> (allowed, reason); stima(photo, scene) -> meters; assets() and salvataggi() ->
    folders (the photos to read by name and where to save)."""
    global _stato, _stima, _assets, _salvataggi
    _stato, _stima, _assets, _salvataggi = stato, stima, assets, salvataggi


def stato(scena="interni"):
    return _stato(scena)


def voce_gpu(node):
    """The item of the GPU plan: the model of the chosen scene."""
    return f"pc:profondita/{node.get('scena') or 'interni'}"


def _punto(v):
    """[x, y] in percent from "50,50", "30;70", [30, 70]; a readable ValueError."""
    if isinstance(v, (list, tuple)):
        parti = list(v)
    else:
        testo = str(v or "50,50").strip()
        # "30;70" or "30,5 70" (decimal comma): split at ; or spaces; otherwise "30,70" at the comma
        parti = [p.strip(",") for p in re.split(r"[;\s]+", testo) if p.strip(",")] if re.search(r"[;\s]", testo) \
            else testo.split(",")
    if len(parti) != 2:
        raise ValueError(t('Depth: the point is "x, y" in percent (e.g. 50, 50 = the center)'))
    try:
        x, y = (float(str(p).strip().rstrip("%").replace(",", ".")) for p in parti)
    except (TypeError, ValueError):
        raise ValueError(t('Depth: the point is "x, y" in percent (e.g. 50, 50 = the center)')) from None
    if not (0 <= x <= 100 and 0 <= y <= 100):
        raise ValueError(t("Depth: the point goes from 0 to 100 in width and in height (%)"))
    return [x, y]


def clean(n):
    scena = str(n.get("scena") or "interni").strip().lower()
    if scena not in SCENE:
        raise ValueError(t("Depth: invalid scene (interni = indoor, esterni = outdoor)"))
    colori = str(n.get("colori") or "turbo").strip().lower()
    if colori not in COLORI:
        raise ValueError(t("Depth: invalid colors (turbo or grigio = gray)"))
    try:
        lato = min(max(int(float(n.get("lato_max") or LATO_DEFAULT)), LATO_MIN), LATO_MAX)
    except (TypeError, ValueError, OverflowError):
        lato = LATO_DEFAULT
    return {"scena": scena, "punto": _punto(n.get("punto") if n.get("punto") not in (None, "") else "50,50"),
            "colori": colori,
            "salva": comune.flag(n.get("salva")) if n.get("salva") is not None else False,  # it: key
            "nome": re.sub(r"[^A-Za-z0-9_-]+", "_", str(n.get("nome") or "").strip())[:40], "lato_max": lato,
            "values": comune.fixed_values(n.get("values"), t("Depth"))}


def inputs(node):
    return [INPUT]


def outputs(node, sources):
    return {"mappa": ("image", None), **{k: ("number", None) for k in NUMERI}, "griglia": ("text", None),
            "file": ("text", None)}


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato(node["scena"])
    if not ok:
        result.append(("error", f"{title}: {motivo}"))
    kind = sources.get(INPUT, ("text", None))[0]
    if INPUT in sources and kind not in ("image", "text", "choice"):  # a choice: the file chosen by a module
        result.append(("error", t("{title}: image receives {what}, not a photo (connect a screenshot, a frame or a text "
                                  "with the file or the address)", title=title,
                                  what=t("a branch") if kind == "gate" else t("a value"))))
    elif INPUT not in sources and str(fixed.get(INPUT, "")).strip():
        fisso = str(fixed[INPUT]).strip()
        if not fisso.startswith("data:") and not re.match(r"https?://", fisso, re.I):
            try:
                I._file(fisso, _assets())
            except ValueError as exc:
                livello = "warning" if isinstance(exc, I.Assente) else "error"
                result.append((livello, f"{title}: {exc}"))
    elif INPUT not in sources and not str(fixed.get(INPUT, "")).strip() and INPUT not in fields:
        result.append(("info", t("{title}: uses the first photo of the run (uploaded on the page or passed by the API)",
                                 title=title)))
    result.append(("info", t("{title}: depth in meters, {scene} model", title=title, scene=port(node["scena"]))
                           + (t(", saves photo, map and numbers in risultati/profondita")
                              if node["salva"] else "")))  # it: key
    return result


def run(node, arrived, sources, ctx=None):
    ctx = ctx or {}
    ok, motivo = _stato(node["scena"])
    if not ok or _stima is None:
        raise ValueError(motivo if not ok else t(_NON_CONFIGURATO))
    valore = arrived.get(INPUT)
    if isinstance(valore, dict):  # the response of a module (choice): the value it chose
        valore = comune.testo(valore)
    if INPUT in sources and (valore is None or not str(valore).strip()):
        raise ValueError(t("Depth: no image arrived on the image wire (e.g. a discarded screenshot)"))
    if valore is None or not str(valore).strip():  # no wire and no value: the first photo of the run
        valore = next(iter(ctx.get("immagini") or []), None)  # it: key
    foto = I.riduci(I.apri(valore, _assets(), bool(ctx.get("allow_local")), ctx.get("deny_ports") or ()), node["lato_max"])
    profondita = _stima(foto, node["scena"])
    numeri = I.riassunto(profondita, node["punto"])
    mappa = I.colora(profondita, node["colori"])
    file = ""
    if node["salva"]:  # it: key
        file = I.salva(_salvataggi(), node["nome"] or TITLE, foto, mappa,
                       {**numeri, "griglia": numeri["griglia"], "scena": node["scena"], "punto": node["punto"], "metri": True})
    return {"mappa": I.data_url(mappa), **numeri, "file": file}


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), **{f"{title}.{k}": out.get(k, "")
                                                    for k in ("vicino", "al_punto", "media", "lontano", "file")}}
