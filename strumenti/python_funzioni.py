"""The Python functions of the Python block: .py files in the funzioni/ folder of the PC (never written by the page). Here
they are READ with ast, without running them: every public function (its name does not begin with _) becomes
"file.function", its parameters are the inputs of the block and the return its outputs. It is not a block: python_blocco.py
and the page use it.

Types (from the annotations): int, float -> number; bool -> yes/no; str -> text; list, dict, tuple, set -> JSON (text);
Immagine, Image, Image.Image, PIL.Image.Image -> image; no annotation -> text (the value arrives as it is).

The outputs:
    -> Class           a TypedDict or NamedTuple defined in the same file: one output per field, with its type
    -> tuple[a, b]     one output per item: risultato_1, risultato_2 …
    return {"a": …}    if every return is a dict with the same keys written out: one output per key
    otherwise          a single output, "risultato", with the type of the return (a list goes as JSON)

Registro(folder).funzioni() -> {"file.name": Funzione}; a file is read again only when it changes."""
import ast
from dataclasses import dataclass, field
from pathlib import Path

from lingua import deep, language, t

__all__ = ["TIPI", "Parametro", "Funzione", "leggi", "Registro", "tipo_di"]

TIPI = {"int": "number", "float": "number", "bool": "bool", "str": "text", "list": "json", "dict": "json",
        "tuple": "json", "set": "json", "List": "json", "Dict": "json", "Tuple": "json", "Immagine": "image",  # it: type
        "Image": "image", "Image.Image": "image", "PIL.Image.Image": "image", "Any": "any", "None": "any"}
FILE_MAX = 1_000_000          # a larger file is not read


@dataclass
class Parametro:
    nome: str
    tipo: str = "any"
    facoltativo: bool = False
    predefinito: str = ""      # as it is written in the code (for the page)


@dataclass
class Funzione:
    nome: str                  # file.function
    file: str                  # the name of the file (without .py)
    funzione: str
    parametri: list = field(default_factory=list)
    uscite: list = field(default_factory=list)      # [(name, type)]
    tupla: bool = False         # the return is a tuple to split into risultato_1, risultato_2 …
    doc: str = ""
    riga: int = 0

    def per_pagina(self):
        return {"nome": self.nome, "doc": deep(self.doc, "functions"), "riga": self.riga,  # it: keys
                "uscite": [[n, t] for n, t in self.uscite],  # it: key
                "parametri": [{"nome": p.nome, "tipo": p.tipo, "facoltativo": p.facoltativo,
                               "predefinito": p.predefinito} for p in self.parametri]}


def tipo_di(nodo, classi=None):
    """The type of the block from an ast annotation (strings included: "list[int]")."""
    if nodo is None:
        return "any"
    if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
        try:
            return tipo_di(ast.parse(nodo.value, mode="eval").body, classi)
        except SyntaxError:
            return "any"
    if isinstance(nodo, ast.Subscript):          # list[int], Optional[int], tuple[…]
        base = ast.unparse(nodo.value)
        if base in ("Optional", "typing.Optional"):
            return tipo_di(nodo.slice, classi)
        return TIPI.get(base.split(".")[-1], "json" if base.endswith(("list", "dict", "tuple", "set")) else "any")
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.BitOr):   # int | None
        a, b = tipo_di(nodo.left, classi), tipo_di(nodo.right, classi)
        return b if a == "any" else a
    testo = ast.unparse(nodo)
    if classi and testo in classi:
        return "json"
    return TIPI.get(testo, TIPI.get(testo.split(".")[-1], "any"))


def _classi(albero):
    """{name: [(field, type)]} of the TypedDict and NamedTuple of the file (the outputs with a name)."""
    out = {}
    for n in albero.body:
        if isinstance(n, ast.ClassDef) and any(ast.unparse(b).split(".")[-1] in ("TypedDict", "NamedTuple") for b in n.bases):
            campi = [(c.target.id, tipo_di(c.annotation)) for c in n.body
                     if isinstance(c, ast.AnnAssign) and isinstance(c.target, ast.Name)]
            if campi:
                out[n.name] = campi
    return out


def _chiavi_dei_return(funzione):
    """The keys if every return of the function (not of those inside it) is a dict with the same keys written out."""
    chiavi = None

    def visita(nodo):
        nonlocal chiavi
        for figlio in ast.iter_child_nodes(nodo):
            if isinstance(figlio, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                continue
            if isinstance(figlio, ast.Return):
                v = figlio.value
                if not isinstance(v, ast.Dict) or not all(isinstance(k, ast.Constant) and isinstance(k.value, str)
                                                          for k in v.keys):
                    chiavi = False
                else:
                    queste = [k.value for k in v.keys]
                    chiavi = queste if chiavi is None or chiavi == queste else False
            visita(figlio)
    visita(funzione)
    return chiavi or None


def _uscite(f, classi):
    r = f.returns
    if r is not None and ast.unparse(r) in classi:
        return classi[ast.unparse(r)], False
    if isinstance(r, ast.Subscript) and ast.unparse(r.value).split(".")[-1] in ("tuple", "Tuple"):
        elementi = r.slice.elts if isinstance(r.slice, ast.Tuple) else [r.slice]
        if elementi and not (len(elementi) == 2 and isinstance(elementi[1], ast.Constant) and elementi[1].value is ...):
            return [(f"risultato_{i}", tipo_di(e, classi)) for i, e in enumerate(elementi, 1)], True
    chiavi = _chiavi_dei_return(f)
    if chiavi:
        return [(k, "any") for k in chiavi], False
    return [("risultato", tipo_di(r, classi))], False


def leggi(percorso):
    """{"file.name": Funzione} of the public functions of a file; a readable ValueError if it cannot be read."""
    percorso = Path(percorso)
    testo = percorso.read_bytes()
    if len(testo) > FILE_MAX:
        raise ValueError(t("Python: {file} is too large", file=percorso.name))
    try:
        albero = ast.parse(testo.decode("utf-8-sig"), filename=percorso.name)
    except (SyntaxError, UnicodeDecodeError) as exc:
        riga = getattr(exc, "lineno", "")
        raise ValueError(t("Python: {file} cannot be read (line {line}: {error})", file=percorso.name, line=riga,
                           error=getattr(exc, "msg", exc))) from None
    classi, out = _classi(albero), {}
    for f in albero.body:
        if not isinstance(f, ast.FunctionDef) or f.name.startswith("_"):
            continue
        a = f.args
        posizionali = a.posonlyargs + a.args
        predefiniti = [None] * (len(posizionali) - len(a.defaults)) + list(a.defaults)
        parametri = [Parametro(p.arg, tipo_di(p.annotation, classi), d is not None, ast.unparse(d) if d is not None else "")
                     for p, d in zip(posizionali, predefiniti)]
        parametri += [Parametro(p.arg, tipo_di(p.annotation, classi), d is not None, ast.unparse(d) if d is not None else "")
                      for p, d in zip(a.kwonlyargs, a.kw_defaults)]
        uscite, tupla = _uscite(f, classi)
        nome = f"{percorso.stem}.{f.name}"
        out[nome] = Funzione(nome, percorso.stem, f.name, parametri, uscite, tupla,
                             (ast.get_docstring(f) or "").strip().split("\n\n")[0][:300], f.lineno)
    return out


class Registro:
    """The functions of the folder; a file is read again only when it changes (date and size)."""

    def __init__(self, cartella):
        self.cartella = cartella if callable(cartella) else (lambda: cartella)
        self._cache = {}       # path -> ((mtime, size, language), functions | error)

    def _dir(self):
        return Path(self.cartella() or "")

    def funzioni(self):
        """({"file.name": Funzione}, [errors of the files that cannot be read])."""
        cartella, tutte, errori = self._dir(), {}, []
        if not cartella.is_dir():
            return {}, []
        viste = set()
        for p in sorted(cartella.glob("*.py")):
            if p.name.startswith("_"):
                continue
            viste.add(str(p))
            st = p.stat()
            firma = (st.st_mtime_ns, st.st_size, language())
            prima = self._cache.get(str(p))
            if not prima or prima[0] != firma:
                try:
                    prima = (firma, leggi(p))
                except (OSError, ValueError) as exc:
                    prima = (firma, str(exc))
                self._cache[str(p)] = prima
            if isinstance(prima[1], str):
                errori.append(prima[1])
            else:
                tutte.update(prima[1])
        for k in [k for k in self._cache if k not in viste]:
            del self._cache[k]
        return tutte, errori

    def get(self, nome):
        return self.funzioni()[0].get(str(nome or ""))
