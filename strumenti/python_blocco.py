"""Python block: runs a Python function written in a file of the funzioni/ folder of the PC. On the page it is chosen and
connected; writing or changing it from the page is possible only after approval with the password (python_codice.py). The
parameters of the function are the inputs of the block, its return the outputs (python_funzioni.py says how); it runs in a
separate process that is already there (python_esecutore.py), with a time limit.

A parameter with a default value is optional: without a wire or a fixed value, the default is used. The outputs have the
type of the annotation: a number goes to Calculate or to a Condition, yes/no to a Condition, an image to the images dot of
a module or to Mask, a list or a dict as JSON (Merge, Read the response, HTTP).

An image parameter (Image.Image) without a wire or a value receives the photo of the run (uploaded in Run or passed by the
API); a value that is a file in assets or an address becomes the image.

The program sets it up with configura(registro, esegui, stato, assets)."""
import json

from lingua import N_, t

from . import comune
from . import profondita_immagini as I

TYPE, TITLE = "python", "python"
LENIENT = BRANCHES = False
THREADED = True                       # the function can take seconds: in the thread pool
TEMPO = (1, 600, 30)                  # maximum seconds: minimum, maximum, default
_TIPO = {"number": ("number", None), "bool": comune.BOOL, "image": ("image", None)}
_NON_CONFIGURATO = N_("The Python block is not configured in the program")
_registro = None
_esegui = None
_stato = lambda: (False, t(_NON_CONFIGURATO))  # noqa: E731
_assets = lambda: "."  # noqa: E731


def configura(registro, esegui, stato=lambda: (True, ""), assets=lambda: "."):
    """From the program: registro (python_funzioni.Registro), esegui(function, arguments, tempo_max, annullato) ->
    {output: value}, stato() -> (usable, reason), assets() -> the folder of the files read by name (the images)."""
    global _registro, _esegui, _stato, _assets
    _registro, _esegui, _stato, _assets = registro, esegui, stato, assets


def stato():
    return _stato()


def IMMAGINI(node):  # noqa: N802 - like the IMMAGINI tuple of the other blocks, but it depends on the chosen function
    """The inputs that accept an image wire: the Image parameters of the function."""
    f = _funzione(node)
    return tuple(p.nome for p in f.parametri if p.tipo == "image") if f else ()


def _funzione(node):
    return _registro.get(node.get("funzione")) if _registro else None


def clean(n):
    try:
        tempo = int(float(str(n.get("tempo_max") if n.get("tempo_max") not in (None, "") else TEMPO[2]).replace(",", ".")))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(t("Python: the time limit is a number of seconds")) from None
    if not TEMPO[0] <= tempo <= TEMPO[1]:
        raise ValueError(t("Python: the time limit goes from {min} to {max} seconds", min=TEMPO[0], max=TEMPO[1]))
    funzione = str(n.get("funzione") or "").strip()[:160]
    if funzione and (funzione.count(".") != 1 or not all(p.isidentifier() for p in funzione.split("."))):
        raise ValueError(t("Python: the function is written file.name (e.g. calcoli.sconto)"))
    return {"funzione": funzione, "tempo_max": tempo, "values": comune.fixed_values(n.get("values"), "Python")}


def inputs(node):
    f = _funzione(node)
    return [p.nome for p in f.parametri] if f else []


def outputs(node, sources):
    f = _funzione(node)
    if not f:
        return {"risultato": ("text", None)}
    return {nome: _TIPO.get(tipo, ("text", None)) for nome, tipo in f.uscite}


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato()
    if not ok:
        return [("error", f"{title}: {motivo}")]
    if not node["funzione"]:
        return [("error", t("{title}: choose the function to run (file.name of the funzioni folder)", title=title))]
    f = _funzione(node)
    if not f:
        _, errori = _registro.funzioni() if _registro else ({}, [])
        file = node["funzione"].split(".")[0]
        legato = next((e for e in errori if f"{file}.py" in e), None)
        mancante = t("the function {function} is no longer in the funzioni folder", function=node["funzione"])
        return [("error", f"{title}: {legato or mancante}")]
    for p in f.parametri:
        if p.nome in sources:
            kind = sources[p.nome][0]
            if kind == "gate":
                result.append(("error", t("{title}: {input} is connected to a branch, not to a value", title=title,
                                          input=p.nome)))
            elif p.tipo == "image" and kind not in ("image", "text", "choice"):  # a choice: the file it chose
                result.append(("error", t("{title}: {input} needs an image", title=title, input=p.nome)))
            elif p.tipo == "number" and kind in ("image", "choice"):  # like Calculate: yes/no and levels become numbers
                cosa = t("an image") if kind == "image" else t("a choice (use Transform text with a table)")
                result.append(("error", t("{title}: {input} needs a number, not {what}", title=title,
                                          input=p.nome, what=cosa)))
        elif str(fixed.get(p.nome, "")).strip() or p.nome in fields:
            continue
        elif p.tipo == "image":
            result.append(("info", t("{title}: {input} uses the photo of the run (uploaded on the page or from the API)",
                                     title=title, input=p.nome)))
        elif not p.facoltativo:
            result.append(("error", t("{title}: the parameter {input} receives no value (connect an output, write a fixed "
                                      "value or add the field to the input)", title=title, input=p.nome)))
    uscite = ", ".join(n for n, _ in f.uscite)
    result.append(("info", t("{title}: runs {function} ({parameters}) → {outputs}", title=title, function=f.nome,
                             parameters=", ".join(p.nome for p in f.parametri) or t("no parameters"), outputs=uscite)))
    return result


def run(node, arrived, sources, ctx=None):
    ok, motivo = _stato()
    if not ok or _esegui is None:
        raise ValueError(motivo if ok is False else t(_NON_CONFIGURATO))
    f = _funzione(node)
    if not f:
        raise ValueError(t("Python: the function {function} is not in the funzioni folder",
                           function=node["funzione"] or t("(none)")))
    ctx = ctx or {}
    argomenti = {}
    for p in f.parametri:
        v = arrived.get(p.nome)
        if p.tipo == "number" and v is not None and str(v).strip() != "":
            v = comune.numero(v, t("Python: the parameter {input}", input=p.nome))  # like Calculate: yes/no 1/0, "3,5"
            v = int(v) if v.is_integer() else v  # 5 stays 5 (an int: range, indexes, most_common), 2.5 stays 2.5
        elif isinstance(v, dict) and "type" in v:  # the response of a module (yes/no, choice, level) as a variable
            v = comune.testo(v)
        if p.tipo == "image" and isinstance(v, dict):  # the choice of a module: the file it chose
            v = comune.testo(v)
        if p.tipo == "image":
            if v is None or not str(v).strip():  # no wire and no value: the photo of the run
                v = next(iter(ctx.get("immagini") or []), None)  # it: key
            if v is not None and str(v).strip() and not str(v).startswith("data:image/"):
                v = I.originale(v, _assets(), bool(ctx.get("allow_local")), ctx.get("deny_ports") or ())
        if v is not None and (p.tipo != "image" or str(v).strip()):
            argomenti[p.nome] = v
        elif not p.facoltativo:
            raise ValueError(t("Python: the parameter {input} has not received a value", input=p.nome)
                             + (t(" (no photo: upload it in Run or connect an image)") if p.tipo == "image" else ""))
    uscite = _esegui(f, argomenti, node["tempo_max"], ctx.get("is_cancelled") or (lambda: False))
    out = {}
    for nome, tipo in f.uscite:
        v = uscite.get(nome)
        if tipo == "bool":
            v = comune.SI if v is True or str(v).strip().lower() in ("sì", "si", "yes", "true", "1") else comune.NO
        elif isinstance(v, (list, dict)):
            v = json.dumps(v, ensure_ascii=False)
        out[nome] = v
    return out


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), **{f"{title}.{k}": str(v)[:300] for k, v in list(out.items())[:6]
                                                    if not str(v).startswith("data:image/")}}
