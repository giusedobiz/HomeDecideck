"""Program language. English is the source language: texts are written in English in the code, and every other language
is a folder of catalogues, lingue/<code>/*.json, that map the English text to its translation.

    from lingua import t, tn, N_
    t("Model loaded.")                                  a plain text: braces have no special meaning
    t("{name}: loaded in {s} s", name=name, s=s)        with values: str.format fields, literal braces doubled
    tn("{n} row", "{n} rows", n)                        singular or plural, n is always available
    TITLE = N_("Load a model")  ...  t(TITLE)           a constant: marked here, translated where it is shown
    t("Open##verb")                                     same English, different meanings: the part after ## is never shown

A text missing from the catalogue is shown in English. The language is the one of the program (config "language", see
initial()); a request can use another one (request(code), carried to worker threads by carry())."""
import contextvars
import functools
import json
import os
import threading
from pathlib import Path

__all__ = ["LANGUAGES", "t", "tn", "N_", "deep", "port", "language", "set_language", "initial", "request", "carry", "catalogue",
           "number"]

LANGUAGES = {"en": "English", "it": "Italiano"}
FOLDER = Path(__file__).resolve().parent / "lingue"
ENV = "LMSNET_LANGUAGE"  # wins over the configuration: tests, and trying a language without changing anything
_program = [None]
_request = contextvars.ContextVar("lmsnet_language", default=None)
_catalogues, _lock = {}, threading.Lock()


def _valid(code):
    code = str(code or "").strip().lower()[:2]
    return code if code in LANGUAGES else None


def initial(cfg, existing):
    """The language of an installation: the one in its configuration, otherwise English. An installation older than the
    translation (its config.json exists and has no "language") was in Italian and stays in Italian."""
    return _valid((cfg or {}).get("language")) or ("it" if existing else "en")


def set_language(code):
    _program[0] = _valid(code) or "en"
    return _program[0]


def language():
    return _request.get() or _valid(os.environ.get(ENV)) or _program[0] or "en"


class request:
    """with request(code): the texts produced in this thread use that language (None or unknown: the program's)."""

    def __init__(self, code):
        self.code = _valid(code)

    def __enter__(self):
        self.token = _request.set(self.code)
        return self

    def __exit__(self, *exc):
        _request.reset(self.token)


def carry(fn):
    """fn for another thread, with the language of the request that starts it."""
    code = _request.get()
    if code is None:
        return fn

    @functools.wraps(fn)
    def run(*args, **kwargs):
        with request(code):
            return fn(*args, **kwargs)
    return run


def catalogue(code):
    """{English: translation} of a language, from all its files (read once)."""
    with _lock:
        if code not in _catalogues:
            merged = {}
            for p in sorted((FOLDER / code).glob("*.json")) if code != "en" else ():
                merged.update(json.loads(p.read_text(encoding="utf-8")))
            _catalogues[code] = merged
        return _catalogues[code]


def _lookup(text):
    code = language()
    found = catalogue(code).get(text) if code != "en" else None
    return found if found is not None else text.split("##", 1)[0]


def t(text, /, **values):
    out = _lookup(text)
    return out.format(**values) if values else out


def tn(one, many, n, /, **values):
    return _lookup(one if n == 1 else many).format(n=n, **values)


def N_(text):
    return text


def deep(data, name):
    """Example data (modules, flows, areas) written in English -> the same data in the current language, from the file
    lingue/<code>/data/<name>.json. Every string equal to an entry is replaced, dictionary keys included: names, variables
    and links stay consistent because each one is always the same string."""
    code = language()
    if code == "en":
        return data
    with _lock:
        key = (code, name)
        if key not in _catalogues:
            _catalogues[key] = json.loads((FOLDER / code / "data" / f"{name}.json").read_text(encoding="utf-8"))
        words = _catalogues[key]

    def walk(x):
        if isinstance(x, str):
            return words.get(x, x)
        if isinstance(x, dict):
            return {walk(k): walk(v) for k, v in x.items()}
        return type(x)(walk(v) for v in x) if isinstance(x, (list, tuple)) else x
    return walk(data)


def port(name):
    """What to show for an input or output of a built-in block. Their names are stored in flows and results, and are
    Italian ("testo", "risposta"): in English they are shown with the word in lingue/ports.json, never changed."""
    if language() == "it":
        return name
    with _lock:
        if "ports" not in _catalogues:
            _catalogues["ports"] = json.loads((FOLDER / "ports.json").read_text(encoding="utf-8"))
        return _catalogues["ports"].get(name, name)


def number(text):
    """A number already formatted the English way ("1,234.5") -> written as the language does ("1.234,5" in Italian)."""
    return text.translate(_SWAPPED) if language() == "it" else text


_SWAPPED = str.maketrans(",.", ".,")
