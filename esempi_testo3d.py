"""The examples of the Text to 3D block (TRELLIS) in the "3D" area: an object from a sentence in English; a sentence in another
language translated first by an LLM (TRELLIS only understands English); three variants of the same object with a Loop that
changes the seed at every round (a body); a catalog from a list of objects, with Read the response taking the first one. The
objects (.glb) in risultati/3d, the data in CSV. New names: the ones that are already there are not touched. Written once
per VERSIONE (esempi_area.semina, mark "testo3d"). Texts and names in English here, translated by lingue/<code>/data."""
import esempi_area
from crea_flusso.bozza import disponi
from lingua import N_

__all__ = ["VERSIONE", "SEME", "semina"]  # and `AREA`, `MODULI`, `FLUSSI`: see __getattr__

VERSIONE, SEME = 1, "testo3d"  # it: stored value
_AREA, _MODULI = "3D", []


def _filo(da, uscita, a, ingresso):
    return {"from": da, "output": uscita, "to": a, "input": ingresso}


def _flusso(nome, descrizione, ingressi, nodi, fili):
    nodi = [{"id": "start", "type": "start"}] + nodi
    return {"name": nome, "description": descrizione, "inputs": ingressi, "nodes": disponi(nodi, fili), "links": fili}


def _oggetto(id_="d1", **campi):
    return {"id": id_, "type": "testo3d", "title": "object", "descrizione": "", "qualita": "media", "seme": 42,  # it: stored value
            "nome": "", "values": {}, **campi}


def _salva(id_, file, colonne):
    return {"id": id_, "type": "output", "file": file, "format": "csv", "values": {}, "columns": colonne}


_TRADUCI = ("Translate this description of an object into short, concrete English for a 3D model generator (shape, "
            "material, color). Reply with the English description only, no quotes:\n{{object_description}}")

_FLUSSI = [
    _flusso("text3d_object",
            "The simplest one: write the object in English (e.g. a red wooden chair) and TRELLIS makes the 3D model: the "
            ".glb goes to risultati/3d (it opens with Blender or 3D Viewer), faces and seconds in text3d_objects.csv.",
            ["object_description"],
            [_oggetto(nome="object"), _salva("o1", "text3d_objects", ["object_description", "glb", "faces", "seconds"])],
            [_filo("start", "object_description", "d1", "testo"),  # it: names of the blocks
             _filo("start", "object_description", "o1", "object_description"),
             _filo("d1", "glb", "o1", "glb"), _filo("d1", "facce", "o1", "faces"),
             _filo("d1", "secondi", "o1", "seconds")]),  # it: names of the blocks
    _flusso("text3d_any_language",
            'Write in any language ("una vecchia lanterna da campeggio verde"): an LLM translates it into '  # it: any language
            "English, TRELLIS makes the object. Sentence, translation and file in text3d_any_language.csv.",
            ["object_description"],
            [{"id": "g1", "type": "llm", "title": "translation", "model": "", "system": "", "max_tokens": 80,
              "temperature": 0.1, "reasoning": False, "values": {}, "prompt": _TRADUCI},
             _oggetto(nome="translated"), _salva("o1", "text3d_any_language", ["object_description", "english", "glb"])],
            [_filo("start", "object_description", "g1", "object_description"),
             _filo("g1", "testo", "d1", "testo"),  # it: names of the blocks
             _filo("start", "object_description", "o1", "object_description"),
             _filo("g1", "testo", "o1", "english"),  # it: names of the blocks
             _filo("d1", "glb", "o1", "glb")]),
    # the body of the Loop: a variant with the seed of the round (giro: the name the Loop gives it)
    _flusso("text3d_variant",
            "The body of text3d_variants: the same object with the seed of the round (a different seed, a variant). The "
            "file in text3d_variants.csv.",
            ["object_description", "giro"],
            [_oggetto(nome="variant", qualita="bassa"), _salva("o1", "text3d_variants", ["round", "glb", "faces"])],
            [_filo("start", "object_description", "d1", "testo"), _filo("start", "giro", "d1", "seme"),  # it: names of the blocks
             _filo("start", "giro", "o1", "round"), _filo("d1", "glb", "o1", "glb"), _filo("d1", "facce", "o1", "faces")]),
    _flusso("text3d_variants",
            "Three variants of the same object (in English) to choose from: a Loop runs text3d_variant three times with "
            "different seeds, low quality to be quick. One row per variant in text3d_variants.csv.",
            ["object_description"],
            [{"id": "l1", "type": "loop", "title": "variants", "inputs": ["object_description"], "values": {},
              "body_flow": "text3d_variant", "body_output": "d1.glb", "max_giri": 3, "terminatore": "json",
              "campo": "status", "errori": "ferma"},  # it: key
             _salva("o1", "text3d_summary", ["object_description", "rounds", "last"])],
            [_filo("start", "object_description", "l1", "object_description"),
             _filo("start", "object_description", "o1", "object_description"),
             _filo("l1", "giri", "o1", "rounds"), _filo("l1", "ultimo", "o1", "last")]),
    _flusso("text3d_catalog",
            "From a JSON list of objects (e.g. [\"a blue ceramic mug\", \"a wooden stool\"]) Read the response takes "
            "the first one and TRELLIS makes it in high quality; in text3d_catalog.csv the name and the file.",
            ["object_list"],
            [{"id": "p1", "type": "parse", "title": "first", "format": "json", "fields": [["first", "0"]], "values": {}},
             _oggetto(nome="catalog", qualita="alta"), _salva("o1", "text3d_catalog", ["object", "glb", "faces"])],
            [_filo("start", "object_list", "p1", "testo"), _filo("p1", "first", "d1", "testo"),  # it: names of the blocks
             _filo("p1", "first", "o1", "object"), _filo("d1", "glb", "o1", "glb"), _filo("d1", "facce", "o1", "faces")]),
]


def __getattr__(nome):
    return esempi_area.letto(__name__, nome, AREA=_AREA, MODULI=_MODULI, FLUSSI=_FLUSSI)


def semina(areas, log=lambda testo: None):
    """Adds the example flows to the "3D" area, once per VERSIONE; the id of the area or None."""
    return esempi_area.semina(areas, _AREA, SEME, VERSIONE, _MODULI, _FLUSSI, log,
                              N_("examples of the Text to 3D block"), __name__)
