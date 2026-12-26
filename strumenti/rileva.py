"""Detect block: finds in the photo the objects written in words (zero-shot detection: no training) with OmDet-Turbo
(veloce) or LLMDet (preciso) on the PC (rileva_modello.py). The labels can be written in English or in Italian ("persona,
cane, auto rossa"): the most common Italian ones are translated automatically (etichette_it.py), for the others write the
English word. The photo arrives on "immagine" as in Depth; the labels from the field of the block or from a wire.

Outputs: oggetti (JSON: label, score, box in pixels), n (how many), trovato (yes/no), etichette_trovate (JSON list without
duplicates), conteggi (JSON {label: how many}), migliore (the label of the most certain object: a choice among the
labels written, it can go to Switch), punteggio (its score, 0-1), centro_x, centro_y (% of the photo), ritaglio (the most
certain object cropped: it goes to Classify, Mask or a module), riquadri (the photo with the boxes drawn), larghezza,
altezza.

It is used only if the program allows it (Vision among the allowed ones and the model in the RILEVA folder):
configura(stato, rileva, assets)."""
import json

from lingua import N_, port, t

from . import comune, etichette_it
from . import visione as V

TYPE, TITLE = "rileva", "rileva"
LENIENT = BRANCHES = False
THREADED = True
INPUT, ETICHETTE = V.INPUT, "etichette"
IMMAGINI = (INPUT,)
MODELLI = ("veloce", "preciso")
LATO_DEFAULT = 1280
_COLORI = ((230, 25, 75), (60, 180, 75), (0, 130, 200), (245, 130, 48), (145, 30, 180), (70, 240, 240),
           (240, 50, 230), (210, 245, 60), (250, 190, 190), (0, 128, 128))
_NON_CONFIGURATO = N_("Detect is not configured in the program")
_stato = lambda variante="veloce": (False, t(_NON_CONFIGURATO))  # noqa: E731
_rileva, _assets = None, (lambda: ".")


def configura(stato, rileva, assets):
    """From the program: stato(variant) -> (allowed, reason); rileva(photo, english_labels, variant, threshold) ->
    [{"etichetta", "punteggio", "riquadro"}]; assets() -> folder of the files read by name."""
    global _stato, _rileva, _assets
    _stato, _rileva, _assets = stato, rileva, assets


def stato(variante="veloce"):
    return _stato(variante)


def voce_gpu(node):
    return f"pc:rileva/{node.get('modello') or 'veloce'}"  # it: key


def _numero(n, chiave, minimo, massimo, default, nome):
    v = n.get(chiave)
    try:
        v = int(float(str(v).replace(",", "."))) if v not in (None, "") else default
    except (TypeError, ValueError, OverflowError):
        raise ValueError(t("Detect: {field} is a number", field=nome)) from None
    if not minimo <= v <= massimo:
        raise ValueError(t("Detect: {field} goes from {low} to {high}", field=nome, low=minimo, high=massimo))
    return v


def clean(n):
    modello = str(n.get("modello") or "veloce").strip().lower()  # it: stored value
    if modello not in MODELLI:
        raise ValueError(t("Detect: invalid model (veloce = fast, preciso = accurate)"))
    testo = n.get(ETICHETTE)
    return {"modello": modello,  # it: key
            "etichette": ", ".join(V.etichette(testo, t("Detect"))) if testo not in (None, "") else "",
            "soglia": _numero(n, "soglia", 5, 95, 30, t("the threshold (%)")),
            "max": _numero(n, "max", 1, 300, 50, t("the maximum")),
            "lato_max": V.lato(n, LATO_DEFAULT), "values": comune.fixed_values(n.get("values"), t("Detect"))}


def inputs(node):
    return [INPUT, ETICHETTE]  # etichette: a wire or a fixed value wins over the field of the block


def _scelte(node, sources):
    """The labels written (field or fixed value): the choice "migliore" can go to Switch; None if they come from a wire."""
    if ETICHETTE in (sources or {}):
        return None
    try:
        return V.etichette(str((node.get("values") or {}).get(ETICHETTE, "")).strip() or node["etichette"]) or None
    except ValueError:
        return None


def outputs(node, sources):
    scelte = _scelte(node, sources)
    return {"oggetti": ("text", None), "n": ("number", None), "trovato": comune.BOOL,  # it: output names
            "etichette_trovate": ("text", None),
            "conteggi": ("text", None), "migliore": ("choice", scelte) if scelte else ("text", None),
            "punteggio": ("number", None), "centro_x": ("number", None), "centro_y": ("number", None),
            "ritaglio": ("image", None), "riquadri": ("image", None), "larghezza": ("number", None),
            "altezza": ("number", None)}


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato(node["modello"])  # it: key
    if not ok:
        result.append(("error", f"{title}: {motivo}"))
    result += V.check_immagine(node, title, sources, fixed, fields, _assets())
    scritte = _scelte(node, sources)
    if ETICHETTE in sources or ETICHETTE in fields:
        result.append(("info", t("{title}: the objects to look for arrive on labels", title=title)))
    elif not scritte:
        result += V.check_etichette(node, title, sources, fixed, fields) or [
            ("error", t("{title}: write the objects to look for (e.g. person, dog, car)", title=title))]
    else:
        en, _ = etichette_it.in_inglese(scritte)
        result.append(("info", t("{title}: looks for {names} ({model} model, threshold {threshold}%)", title=title,
                                 names=", ".join(en), model=port(node["modello"]), threshold=node["soglia"])))  # it: keys
    return result


def disegna(foto, oggetti):
    """The photo with the boxes and the labels (one color per label)."""
    from PIL import ImageDraw
    im = foto.convert("RGB").copy()
    d = ImageDraw.Draw(im)
    spessore = max(2, max(im.size) // 300)
    colori = {}
    for o in oggetti:
        colore = colori.setdefault(o["etichetta"], _COLORI[len(colori) % len(_COLORI)])
        x0, y0, x1, y1 = o["riquadro"]
        d.rectangle([x0, y0, x1, y1], outline=colore, width=spessore)
        scritta = f"{o['etichetta']} {round(o['punteggio'] * 100)}%"
        l, t, r, b = d.textbbox((x0, y0), scritta)
        d.rectangle([x0, max(0, y0 - (b - t) - 4), x0 + (r - l) + 6, max(b - t + 4, y0)], fill=colore)
        d.text((x0 + 3, max(0, y0 - (b - t) - 3)), scritta, fill=(255, 255, 255))
    return im


def run(node, arrived, sources, ctx=None):
    ctx = ctx or {}
    ok, motivo = _stato(node["modello"])  # it: key
    if not ok or _rileva is None:
        raise ValueError(motivo if not ok else t(_NON_CONFIGURATO))
    arrivate = arrived.get(ETICHETTE)
    nomi = V.etichette(arrivate if arrivate not in (None, "") else node["etichette"], t("Detect"))
    if not nomi:
        raise ValueError(t("Detect: no objects to look for (the labels are empty)"))
    foto = V.foto(arrived.get(INPUT), sources, ctx, _assets(), t("Detect"), node["lato_max"])
    inglese, ritorno = etichette_it.in_inglese(nomi)
    trovati = _rileva(foto, inglese, node["modello"], node["soglia"] / 100)[:node["max"]]  # it: key
    oggetti = [{**o, "etichetta": ritorno.get(o["etichetta"], o["etichetta"])} for o in trovati]
    conteggi = {}
    for o in oggetti:
        conteggi[o["etichetta"]] = conteggi.get(o["etichetta"], 0) + 1
    primo = oggetti[0] if oggetti else None
    if primo:
        x0, y0, x1, y1 = primo["riquadro"]
        ritaglio = foto.crop((int(x0), int(y0), max(int(x0) + 1, int(round(x1))), max(int(y0) + 1, int(round(y1)))))
    return {"oggetti": json.dumps(oggetti, ensure_ascii=False), "n": len(oggetti),
            "trovato": comune.SI if oggetti else comune.NO,  # it: output name
            "etichette_trovate": json.dumps(list(conteggi), ensure_ascii=False),
            "conteggi": json.dumps(conteggi, ensure_ascii=False), "migliore": primo["etichetta"] if primo else "",
            "punteggio": primo["punteggio"] if primo else 0,
            "centro_x": round((primo["riquadro"][0] + primo["riquadro"][2]) / 2 / foto.width * 100, 1) if primo else None,
            "centro_y": round((primo["riquadro"][1] + primo["riquadro"][3]) / 2 / foto.height * 100, 1) if primo else None,
            "ritaglio": V.jpeg(ritaglio) if primo else "", "riquadri": V.jpeg(disegna(foto, oggetti)),
            "larghezza": foto.width, "altezza": foto.height}


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), **{f"{title}.{k}": out.get(k, "") for k in ("n", "migliore", "conteggi")}}
