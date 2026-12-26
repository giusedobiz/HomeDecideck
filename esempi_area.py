"""An area of examples written by the program (Time series, Depth...): it is created if missing (or the one with the same
name is used), the modules and flows that are not there are added and the mark goes in aree.json (semi), not in the area: if
you delete the area or an example they do not come back. A new version of the examples only adds the missing ones, without
touching the existing ones (perhaps edited).

The examples are written in English in the esempi_*.py modules and translated here: every module has its file of words,
lingue/<code>/data/<module>.json (lingua.deep). They are written in the language of the program, once; changing the language
later neither rewrites nor duplicates them."""
import threading

import lingua
import modelli_pc
from lingua import N_, t

__all__ = ["semina", "letto"]

_LOCK = threading.Lock()


def letto(modulo, nome, **dati):
    """For the __getattr__ of an examples module: AREA, MODULI and FLUSSI in the language of the program, when they are
    read (at import the language is not known yet)."""
    if nome not in dati:
        raise AttributeError(f"module {modulo!r} has no attribute {nome!r}")
    return lingua.deep(dati[nome], modulo)


def _nomi(area, modulo):
    """The names of the area, the one of the language in use first: it may have been created in another language."""
    out = []
    for codice in (None, *lingua.LANGUAGES) if modulo else ():
        with lingua.request(codice):
            out.append(lingua.deep(area, modulo))
    return list(dict.fromkeys(out)) or [area]


def _trova(areas, nomi):
    presenti = areas.list()
    return next((a for n in nomi for a in presenti if a["name"].casefold() == n.casefold()), None)


def _lingua(areas, area, flussi, modulo):
    """The language of the examples already in the area (written by a previous version), or None: the new ones must be in the
    same one, or the examples that are already there would be added again under the names of the other language."""
    trovata = _trova(areas, _nomi(area, modulo))
    for codice in dict.fromkeys([lingua.language(), *lingua.LANGUAGES]) if trovata else ():
        with lingua.request(codice):
            nomi = lingua.deep([f["name"] for f in flussi], modulo)
        if any(areas.stores(trovata["id"])[1].get(n) for n in nomi):
            return codice
    return None


def semina(areas, nome_area, seme, versione, moduli, flussi, log=lambda testo: None, cosa=N_("examples"), modulo=None):
    """The id of the area if it wrote it now, None if it was already done (for this version). modulo: the name of the examples
    module, when nome_area, moduli and flussi are its English ones and must be translated; cosa: what is written, for the
    log (marked with N_)."""
    with _LOCK, lingua.request(None):  # they stay in the owner's files: the program's language, not the page's
        if areas.seminato(seme) >= versione:
            return None
        nomi = _nomi(nome_area, modulo) if modulo else modelli_pc.nomi_area(nome_area)
        if modulo:
            with lingua.request(_lingua(areas, nome_area, flussi, modulo) if areas.seminato(seme) else None):
                moduli, flussi = lingua.deep([moduli, flussi], modulo)
        area = _trova(areas, nomi) or areas.create(nomi[0])
        store_moduli, store_flussi = areas.stores(area["id"])
        nuovi = 0
        for m in moduli:
            if not store_moduli.get(m["name"]):
                store_moduli.save(m)
                nuovi += 1
        for f in flussi:
            if not store_flussi.get(f["name"]):
                store_flussi.save(f)
                nuovi += 1
        areas.segna_seme(seme, versione)
        log(t("{area} area: {what} written: {n}", area=area["name"], n=nuovi, what=t(cosa)))
        return area["id"]
