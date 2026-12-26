"""The process that runs the functions of the Python block, apart from the program (an error or an endless loop does not
touch it). It speaks in JSON lines: it reads from stdin {"id", "file", "funzione", "argomenti": {name: value}, "tipi": {name:
type}, "uscite": [[name, type]], "tupla"} and writes on stdout {"id", "ok": true, "uscite": {name: value}} or {"id", "ok":
false, "errore": text, "template", "values"} (the last two are the same error in two parts: strumenti/messaggi.py
translates it). It is not a block: python_esecutore.py starts it with
`python -I -X utf8 python_lavoratore.py <folder of the functions>`. A file is imported once and loaded again when it
changes, it or a helper module of the same folder: the calls after the first cost only the function. It uses only the
standard library (and Pillow for the images, if there is one).

The protocol goes through two private copies of stdin and stdout: the real ones become empty and log, so a program
launched by a function (os.system, subprocess) can neither write a fake answer nor eat a request."""
import base64
import importlib.util
import io
import json
import math
import os
import sys
import time
import traceback

CARTELLA = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
sys.path.insert(0, CARTELLA)       # the functions can import their helper modules from the same folder
_moduli = {}                       # file -> (signature, module)
_aiuti, _quanti = {}, 0            # modules imported from the folder: name -> (path, signature); how many in sys.modules
QUI = os.path.dirname(os.path.abspath(__file__))
_foto = None                       # the module foto_rgb, loaded at the first image it has to open
_SI = {"sì", "si", "true", "1", "yes", "vero", "y"}


def N_(text):
    """Marks a message: the program translates it (strumenti/messaggi.py)."""
    return text


def _riempi(template, values):
    """The message in English; a value can be a message too."""
    pieni = {k: _riempi(**v) if isinstance(v, dict) else v for k, v in values.items()}
    return template.format(**pieni) if values else template


def _parti(exc):
    """An error to put inside another message: its two parts if it is one of ours, otherwise its text."""
    return {"template": exc.template, "values": exc.values} if isinstance(exc, Errore) else str(exc)[:500]


class Errore(ValueError):
    """An error of this process with its template and its values apart, so that the program can show it in its language."""

    def __init__(self, template, **values):
        super().__init__(_riempi(template, values))
        self.template, self.values = template, values


def _firma(percorso):
    try:
        st = os.stat(percorso)
        return st.st_mtime_ns, st.st_size
    except OSError:  # removed
        return None


def _annota_aiuti(inizio):
    """After a call that began at `inizio` (ns): the modules of the folder it has imported, with their signature."""
    global _quanti
    if len(sys.modules) == _quanti:  # no new import
        return
    for nome, mod in list(sys.modules.items()):
        percorso = getattr(mod, "__file__", None)
        if nome not in _aiuti and isinstance(percorso, str) and percorso.startswith(CARTELLA + os.sep):
            firma = _firma(percorso)
            if firma and inizio <= firma[0] <= time.time_ns():  # written during the call: perhaps after the import
                firma = None
            _aiuti[nome] = (percorso, firma)
    _quanti = len(sys.modules)


def _controlla_aiuti():
    """A helper module has changed: everything that comes from the folder is forgotten (whoever imports it still has the
    previous one), and the functions load again by themselves."""
    global _quanti
    if any(_firma(percorso) != firma for percorso, firma in _aiuti.values()):
        for nome in _aiuti:
            sys.modules.pop(nome, None)
        _aiuti.clear()
        _moduli.clear()
        _quanti = 0
        importlib.invalidate_caches()


def _modulo(file):
    percorso = os.path.join(CARTELLA, f"{file}.py")
    if os.path.dirname(os.path.abspath(percorso)) != CARTELLA or not os.path.isfile(percorso):
        raise Errore(N_("the file {file}.py is not in the folder of the functions"), file=file)
    _controlla_aiuti()
    firma = _firma(percorso)
    prima = _moduli.get(file)
    if prima and prima[0] == firma:
        return prima[1]
    spec = importlib.util.spec_from_file_location(f"funzioni_{file}", percorso)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _moduli[file] = (firma, mod)
    return mod


def _foto_rgb():
    """foto_rgb.py of the program, from the file next to this one (the package strumenti is not here)."""
    global _foto
    if _foto is None:
        dove = os.path.join(QUI, "foto_rgb.py")  # it: file name
        spec = importlib.util.spec_from_file_location("lmsnet_foto_rgb", dove)  # it: module name
        _foto = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_foto)
    return _foto


def _immagine(valore):
    from PIL import Image
    testo = str(valore or "")
    if testo.startswith("data:image/") and ";base64," in testo[:80]:
        try:
            return _foto_rgb().rgb(Image.open(io.BytesIO(base64.b64decode(testo.split(",", 1)[1]))))
        except (OSError, SyntaxError) as exc:  # broken or cut short
            raise Errore(N_("it is not a readable image ({type})"), type=type(exc).__name__) from None
    raise Errore(N_("an image is needed (screenshot, frame, cutout…), not a text"))


def _ingresso(valore, tipo):
    """The value as the parameter wants it (from its type)."""
    if tipo == "number":
        if isinstance(valore, (int, float)) and not isinstance(valore, bool):
            return valore
        testo = str(valore).strip().replace(" ", "")
        if "," in testo and "." in testo:
            testo = testo.replace(".", "").replace(",", ".")
        testo = testo.replace(",", ".")
        n = float(testo)
        return int(n) if n.is_integer() and "." not in str(valore) else n
    if tipo == "bool":
        return valore if isinstance(valore, bool) else str(valore).strip().lower() in _SI
    if tipo == "json":
        if isinstance(valore, (list, dict)):
            return valore
        testo = str(valore).strip()
        try:
            return json.loads(testo) if testo else []
        except ValueError:  # "1, 2, 3" or one per line: a list of texts
            return [p.strip() for p in testo.replace("\n", ",").split(",") if p.strip()]
    if tipo == "image":
        return _immagine(valore)
    if tipo == "text":
        return "" if valore is None else str(valore)
    return valore


def _semplice(valore):
    """A value that can go into JSON: numpy, sets, dates, objects… become numbers, lists or text."""
    if valore is None or isinstance(valore, (str, bool, int)):
        return valore
    if isinstance(valore, float):
        return valore if math.isfinite(valore) else None
    if hasattr(valore, "save") and hasattr(valore, "size") and hasattr(valore, "mode"):  # a Pillow image
        buf = io.BytesIO()
        valore.save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    if isinstance(valore, dict):
        return {str(k): _semplice(v) for k, v in valore.items()}
    if isinstance(valore, (list, tuple, set, frozenset)):
        return [_semplice(v) for v in valore]
    if hasattr(valore, "tolist"):           # numpy
        return _semplice(valore.tolist())
    if hasattr(valore, "_asdict"):          # NamedTuple
        return _semplice(valore._asdict())
    if hasattr(valore, "isoformat"):        # dates and times
        return valore.isoformat()
    return str(valore)


def _uscite(valore, uscite, tupla):
    nomi = [n for n, _ in uscite]
    if hasattr(valore, "_asdict"):
        valore = valore._asdict()
    if tupla:
        valori = list(valore) if isinstance(valore, (list, tuple)) else [valore]
        if len(valori) != len(nomi):
            raise Errore(N_("the return has {n} values, the function declares {expected}"), n=len(valori),
                         expected=len(nomi))
        return {n: _semplice(v) for n, v in zip(nomi, valori)}
    if nomi != ["risultato"]:
        if not isinstance(valore, dict):
            raise Errore(N_("the return should have been a dict with {names}"), names=", ".join(nomi))
        manca = [n for n in nomi if n not in valore]
        if manca:
            raise Errore(N_("{names} missing from the return"), names=", ".join(manca))
        return {n: _semplice(valore[n]) for n in nomi}
    return {"risultato": _semplice(valore)}


def _esegui(richiesta):
    mod = _modulo(richiesta["file"])
    f = getattr(mod, richiesta["funzione"], None)
    if not callable(f):
        raise Errore(N_("the function {function} is not in {file}.py"), function=richiesta["funzione"],
                     file=richiesta["file"])
    tipi = richiesta.get("tipi") or {}
    argomenti = {}
    for nome, valore in (richiesta.get("argomenti") or {}).items():
        try:
            argomenti[nome] = _ingresso(valore, tipi.get(nome, "any"))
        except (TypeError, ValueError) as exc:
            raise Errore(N_("the parameter {name} does not fit: {error}"), name=nome, error=_parti(exc)) from None
    uscite = richiesta.get("uscite") or [["risultato", "any"]]  # it: protocol
    return _uscite(f(**argomenti), uscite, bool(richiesta.get("tupla")))


def main():
    ingresso = os.fdopen(os.dup(0), "r", encoding="utf-8")  # the copies do not go to the programs launched by the functions
    uscita = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    vuoto = os.open(os.devnull, os.O_RDONLY)
    os.dup2(vuoto, 0)
    os.dup2(2, 1)
    sys.stdin, sys.stdout = open(0, encoding="utf-8", closefd=False), sys.stderr  # noqa: SIM115
    print(json.dumps({"pronto": True}), file=uscita, flush=True)  # it: protocol
    for riga in ingresso:
        if not riga.strip():
            continue
        try:
            richiesta = json.loads(riga)
        except ValueError:
            continue
        if richiesta.get("cmd") == "esci":
            break
        inizio = time.time_ns()
        try:
            risposta = {"id": richiesta.get("id"), "ok": True, "uscite": _esegui(richiesta)}  # it: protocol
        except Exception as exc:  # noqa: BLE001 - the error of the function goes back to the block, the process stays alive
            ultima = traceback.extract_tb(exc.__traceback__)[-1:] or [None]
            dove = Errore(N_(" (line {line} of {file})"), line=ultima[0].lineno,
                          file=os.path.basename(ultima[0].filename)) if ultima[0] else ""
            tipo = "ValueError" if isinstance(exc, Errore) else type(exc).__name__
            intero = Errore(N_("{type}: {error}{where}"), type=tipo, error=_parti(exc), where=_parti(dove))
            risposta = {"id": richiesta.get("id"), "ok": False,
                        "errore": str(intero)[:500], **_parti(intero)}  # it: protocol
        _annota_aiuti(inizio)
        print(json.dumps(risposta, ensure_ascii=True, allow_nan=False, default=str), file=uscita, flush=True)


if __name__ == "__main__":
    main()
