"""The examples of the Brain activity block (TRIBE v2) in the "TRIBE" area: a module that judges an ad from the summary
of TRIBE and three flows, from the simplest one (the signals in CSV and JSON) to those with the decision model (an ad, a
photo). New names: the modules and the flows already in the area are not touched. Written only once by the program
(esempi_area.semina, mark "tribe"), when TRIBE is allowed and the folder of the model is there. Texts and names in English
here, translated by lingue/<code>/data."""
import esempi_area
from crea_flusso.bozza import disponi
from lingua import N_

__all__ = ["VERSIONE", "SEME", "semina"]  # and `AREA`, `MODULI`, `FLUSSI`: see __getattr__

VERSIONE, SEME = 1, "tribe"
_AREA = "TRIBE"


def _filo(da, uscita, a, ingresso):
    return {"from": da, "output": uscita, "to": a, "input": ingresso}


def _tribe(nome, media="auto", salva=True):
    return {"id": "t1", "type": "tribe", "title": "brain", "media": media, "formato": "entrambi",
            "durata_foto": 5,  # it: key
            "aggancio_s": 3, "tempo_max": 30, "salva": salva, "nome": nome, "values": {}}  # it: key


_MODULI = [
    {"name": "tribe_ad_judgment", "model": "", "state_format": "text",
     "description": "Judges an ad (video, audio or photo) from the summary of TRIBE v2: hook, drops, persuasion. "
                    "It reads a few lines, not the video",
     "input": "Predicted brain analysis of the ad (TRIBE v2, average subject):\n{{summary}}\n\n"
              "Drops of the key constructs: {{weak_points}}",
     "questions": [
         {"type": "predicate", "name": "hooks", "instructions": "Does the ad hook the viewer in the first seconds?",
          "if_true": "engagement or persuasion_index above zero in the first seconds",
          "if_false": "it starts flat or below the typical cortex"},
         {"type": "predicate", "name": "holds", "instructions": "Does it hold attention to the end, without strong drops?"},
         {"type": "predicate", "name": "to_cut", "instructions": "Is there a weak point to cut or redo?",
          "if_true": "a strong drop of engagement or attention at a precise moment"},
         {"type": "score", "name": "effectiveness", "instructions": "How effective is it as an ad, judging from the "
          "predicted brain?",
          "levels": [{"label": "low", "description": "it does not hook and does not persuade"},
                     {"label": "medium", "description": "something works"},
                     {"label": "high", "description": "it hooks, holds and persuades"},
                     {"label": "very high", "description": "strong on all the key indexes"}]}]},
]

_SEGNALI_COLONNE = ["file", "valence", "approach", "engagement", "persuasion_index", "weak_points", "saved"]
_GIUDIZIO_COLONNE = ["valence", "engagement", "hooks", "holds", "to_cut", "effectiveness"]


def _flusso(nome, descrizione, ingressi, nodi, fili):
    nodi = [{"id": "start", "type": "start"}] + nodi
    return {"name": nome, "description": descrizione, "inputs": ingressi, "nodes": disponi(nodi, fili), "links": fili}


def _giudizio(nome, descrizione, ingressi, tribe, primo, colonna):
    """primo = (block, output) of the first column, colonna its name: the file of the ad, or the duration
    where there is no file (the photo loaded in Run: its duration used to end up in a "file" column)."""
    modulo = {"id": "m1", "type": "module", "template": "tribe_ad_judgment", "model": "", "values": {}}
    uscita = {"id": "o1", "type": "output", "file": nome, "format": "csv", "values": {},
              "columns": [colonna, *_GIUDIZIO_COLONNE]}
    fili = ([_filo("start", "file", "t1", "file")] if "file" in ingressi else []) + [
        _filo("t1", "riassunto", "m1", "summary"), _filo("t1", "punti_deboli", "m1", "weak_points"),
        _filo(*primo, "o1", colonna), _filo("t1", "valenza", "o1", "valence"),
        _filo("t1", "engagement", "o1", "engagement"), _filo("m1", "hooks", "o1", "hooks"),
        _filo("m1", "holds", "o1", "holds"), _filo("m1", "to_cut", "o1", "to_cut"),
        _filo("m1", "effectiveness", "o1", "effectiveness")]
    return _flusso(nome, descrizione, ingressi, [tribe, modulo, uscita], fili)


_FLUSSI = [
    _flusso("tribe_signals",
            "The simplest one: a video, an audio or a photo (a file in assets/, e.g. video/spot.mp4, or an https "
            "address) goes through TRIBE v2; the signals per second and the table of the 18 constructs are saved in "
            "risultati/tribe in CSV and JSON, and a row with verdicts and weak points goes to tribe_signals.csv.",
            ["file"],
            [_tribe("signals"),
             {"id": "o1", "type": "output", "file": "tribe_signals", "format": "csv", "values": {},
              "columns": _SEGNALI_COLONNE}],
            [_filo("start", "file", "t1", "file"), _filo("start", "file", "o1", "file"),
             _filo("t1", "valenza", "o1", "valence"), _filo("t1", "approach", "o1", "approach"),
             _filo("t1", "engagement", "o1", "engagement"), _filo("t1", "persuasion_index", "o1", "persuasion_index"),
             _filo("t1", "punti_deboli", "o1", "weak_points"), _filo("t1", "file", "o1", "saved")]),
    _giudizio("tribe_ad_judgment",
              "An ad (file in assets/ or address) goes through TRIBE v2 and the module tribe_ad_judgment reads only the "
              "summary and the weak points: does it hook? does it hold? where to cut? One row per ad in tribe_ad_judgment.csv.",
              ["file"], _tribe("ad"), ("start", "file"), "file"),
    _giudizio("tribe_photo",
              "A photo loaded in Run (or passed by the API) becomes a 5-second still video for TRIBE v2; the "
              "module tribe_ad_judgment judges it like a poster. One row in tribe_photo.csv.",
              [], _tribe("photo", media="foto", salva=False), ("t1", "durata"), "duration"),  # it: stored value
]


def __getattr__(nome):
    return esempi_area.letto(__name__, nome, AREA=_AREA, MODULI=_MODULI, FLUSSI=_FLUSSI)


def semina(areas, log=lambda testo: None):
    """Adds the example module and flows to the "TRIBE" area, once per VERSIONE; the id of the area or None."""
    return esempi_area.semina(areas, _AREA, SEME, VERSIONE, _MODULI, _FLUSSI, log, N_("Brain activity examples"), __name__)
