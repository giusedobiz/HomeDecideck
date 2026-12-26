"""Text to 3D block: from a sentence to a 3D object (.glb with its colors, opens in Blender, Windows 3D Viewer, in the
browser) and its preview, with TRELLIS-text on the PC (testo3d_modello.py: a separate process that stays on). TRELLIS
understands only English: write in English ("a red wooden chair") or put an LLM that translates before it (there is an
example). The sentence comes from the field of the block, from a fixed value or from a wire on "testo".

Quality: bassa (~4 s, light mesh), media (~7 s), alta (~8 s, denser mesh). Same seed and same sentence: the same object;
different seeds: variants (a Loop that changes the seed at every round).

Outputs: anteprima (image of the object at three quarters: it goes to a module, to Classify, to Mask), glb (the .glb file
saved in risultati/3d), vertici, facce, secondi, seme.

It is used only if the program allows it (Text to 3D among the allowed ones and the model in the TRELLIS folder):
configura(stato, genera, salvataggi)."""
import base64
import re
import time
import uuid
from pathlib import Path

from lingua import N_, port, t

from . import comune

TYPE, TITLE = "testo3d", "3d"  # it: stored value
LENIENT = BRANCHES = False
THREADED = True                       # seconds or minutes (the first use starts the model): in the thread pool
INPUT = "testo"  # it: input name
QUALITA = {"bassa": N_("low##quality"), "media": N_("medium##quality"), "alta": N_("high##quality")}
SEME_MAX = 2 ** 31 - 1
_ITALIANO = re.compile(r"\b(una?|il|lo|la|gli|le|di|del|della|con|per|rosso|rossa|verde|blu|giallo|bianco|nero|"  # it: words
                       r"legno|vecchi[oa]|piccol[oa]|grande|sedia|tavolo|casa|macchina)\b", re.I)  # it: words
_NON_CONFIGURATO = N_("Text to 3D is not configured in the program")
_stato = lambda: (False, t(_NON_CONFIGURATO))  # noqa: E731
_genera, _salvataggi = None, (lambda: ".")


def configura(stato, genera, salvataggi):
    """From the program: stato() -> (allowed, reason); genera(prompt, seed, quality, output, name, progress, cancelled) ->
    "fatto" event of the worker; salvataggi() -> folder of the .glb files (risultati/3d)."""
    global _stato, _genera, _salvataggi
    _stato, _genera, _salvataggi = stato, genera, salvataggi


def stato():
    return _stato()


def voce_gpu(node):
    return "pc:testo3d"  # it: key


def clean(n):
    qualita = str(n.get("qualita") or "media").strip().lower()
    if qualita not in QUALITA:
        raise ValueError(t("Text to 3D: invalid quality (bassa = low, media = medium, alta = high)"))
    try:
        seme = int(float(str(n.get("seme") if n.get("seme") not in (None, "") else 42).replace(",", ".")))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(t("Text to 3D: the seed is a whole number")) from None
    if not 0 <= seme <= SEME_MAX:
        raise ValueError(t("Text to 3D: the seed goes from 0 to {max}", max=SEME_MAX))
    return {"descrizione": " ".join(str(n.get("descrizione") or "").split())[:400], "qualita": qualita, "seme": seme,
            "nome": re.sub(r"[^A-Za-z0-9_-]+", "_", str(n.get("nome") or "").strip())[:40],
            "values": comune.fixed_values(n.get("values"), t("Text to 3D"))}


def inputs(node):
    return [INPUT, "seme"]  # testo and seme: a wire or a fixed value wins over the field (the seed from the round of a Loop)


def outputs(node, sources):
    return {"anteprima": ("image", None), "glb": ("text", None), "vertici": ("number", None),
            "facce": ("number", None), "secondi": ("number", None), "seme": ("number", None)}  # it: output names


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato()
    if not ok:
        result.append(("error", f"{title}: {motivo}"))
    for nome in (INPUT, "seme"):
        if nome in sources and sources[nome][0] in ("gate", "image"):
            cosa = t("a branch") if sources[nome][0] == "gate" else t("an image")
            result.append(("error", t("{title}: {input} receives {what}, not a text", title=title, input=port(nome),
                                      what=cosa)))
    if "seme" in sources and sources["seme"][0] == "choice":  # like Calculate: a choice is not a number
        result.append(("error", t("{title}: the seed receives a choice, not a number (use the round of a Loop or a number)",
                                  title=title)))
    fisso = str(fixed.get(INPUT, "")).strip() or node["descrizione"]
    if INPUT in sources or INPUT in fields:
        result.append(("info", t("{title}: the description arrives on text (in English: TRELLIS understands only English)",
                                 title=title)))
    elif not fisso:
        result.append(("error", t("{title}: write the description of the object, in English (e.g. a red wooden chair)",
                                  title=title)))
    elif _ITALIANO.search(fisso):
        result.append(("warning", t("{title}: the description looks Italian: TRELLIS understands only English (translate "
                                    "it, or put an LLM that translates before it: there is an example)", title=title)))
    result.append(("info", t("{title}: a 3D object in {quality} quality (the .glb in risultati/3d)", title=title,
                             quality=t(QUALITA[node["qualita"]]))))
    return result


def run(node, arrived, sources, ctx=None):
    ctx = ctx or {}
    ok, motivo = _stato()
    if not ok or _genera is None:
        raise ValueError(motivo if not ok else t(_NON_CONFIGURATO))
    testo = arrived.get(INPUT)
    testo = " ".join(comune.testo(testo).split()) if testo not in (None, "") else node["descrizione"]
    if not testo:
        raise ValueError(t("Text to 3D: the description of the object is empty"))
    seme = arrived.get("seme")
    seme = int(comune.numero(seme, t("Text to 3D: the seed"))) % (SEME_MAX + 1) if seme not in (None, "") else node["seme"]
    cartella = Path(_salvataggi())
    nome = f"{node['nome'] or 'oggetto'}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
    log = ctx.get("log") or (lambda t: None)
    fatto = _genera(testo[:400], seme, node["qualita"], cartella, nome, lambda ev: None,
                    ctx.get("is_cancelled") or (lambda: False))
    anteprima = Path(fatto.get("anteprima") or "")
    url = ("data:image/png;base64," + base64.b64encode(anteprima.read_bytes()).decode()) if anteprima.is_file() else ""
    log(t("[flow] Text to 3D: {n} faces in {s} s", n=fatto.get("facce"), s=fatto.get("tempi", {}).get("totale")))
    return {"anteprima": url, "glb": str(fatto.get("glb") or ""), "vertici": fatto.get("vertici"),
            "facce": fatto.get("facce"), "secondi": (fatto.get("tempi") or {}).get("totale"), "seme": seme}  # it: names


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res),
            **{f"{title}.{k}": out.get(k, "") for k in ("glb", "facce", "secondi")}}  # it: output names
