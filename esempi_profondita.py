"""The examples of the Depth block in the "Depth" area: a module that looks at the photo and its depth map, a
flow on a photo (depth_obstacles) and, since version 2, a video measured frame by frame: depth_video (the
Video block runs depth_frame on every frame, then an LLM tells what happens in the video). The program writes it only once,
when depth is allowed (at the first start or at the first page after allowing it), with esempi_area.semina: if you delete the
area or the example, they do not come back.

The module uses d1-3b, the decision model that sees images (span-02 does not): it reads the measured distances and looks at the
colored map (on the images dot) together with the photo loaded in Run. The positions on the canvas are computed by
crea_flusso.bozza.disponi (in columns, along the wires). Texts and names in English here, translated by lingue/<code>/data."""
import esempi_area
from crea_flusso.bozza import disponi
from lingua import N_

__all__ = ["VERSIONE", "SEME", "semina"]  # and `AREA`, `MODULI`, `FLUSSI`: see __getattr__

VERSIONE, SEME = 2, "profondita"
_AREA = "Depth"
MODELLO_VISIONE = "d1-3b"  # it sees images: the photo and the map


def _filo(da, uscita, a, ingresso):
    return {"from": da, "output": uscita, "to": a, "input": ingresso}


_MODULI = [
    {"name": "rate_space", "model": MODELLO_VISIONE, "state_format": "text",
     "description": "Looks at a photo and its depth map (red near, blue far) with the measured distances: "
                    "obstacle ahead, where there is room, how cluttered the scene is",
     "input": "A photo and its depth map: red near, blue far.\nMeasured distances: {{distances}}",
     "questions": [
         {"type": "predicate", "name": "obstacle_ahead", "instructions": "Is there an obstacle close by, right ahead?",
          "if_true": "something less than about one meter away, in the center",
          "if_false": "the way ahead is clear for at least one meter"},
         {"type": "choice", "name": "free_space", "instructions": "On which side is there more free space to pass?",
          "choices": [{"value": "left", "description": "on the left the objects are farther away"},
                      {"value": "center", "description": "straight ahead is the clearest way"},
                      {"value": "right", "description": "on the right the objects are farther away"}]},
         {"type": "score", "name": "clutter", "instructions": "How cluttered is the scene?",
          "levels": [{"label": "clear", "description": "few objects, room to move"},
                     {"label": "some_objects", "description": "you can pass if you are careful"},
                     {"label": "very_cluttered", "description": "objects close by on all sides"}]}]},
]

# output of the Depth block -> variable of the summary
_DISTANZE = (("al_punto", "at_point"), ("vicino", "nearest"), ("sinistra", "left"), ("centro", "center"),
             ("destra", "right"), ("lontano", "farthest"))
_NODI = [
    {"id": "start", "type": "start"},
    {"id": "pr", "type": "profondita", "title": "distances", "scena": "interni", "punto": [50, 60], "colori": "turbo",
     "salva": False, "nome": "", "lato_max": 1024, "values": {}},  # it: key
    {"id": "u1", "type": "merge", "title": "summary", "mode": "text", "inputs": [], "values": {},
     "template": "at the point {{at_point}} m, the nearest part {{nearest}} m, on the left {{left}} m, ahead "
                 "{{center}} m, on the right {{right}} m, the farthest {{farthest}} m"},
    {"id": "m1", "type": "module", "template": "rate_space", "model": "", "values": {}},
    {"id": "c1", "type": "condition", "op": "gte", "value": 0.5},
    {"id": "o1", "type": "output", "file": "depth_obstacles", "format": "csv", "values": {},
     "columns": ["at_point", "nearest", "free_space", "clutter"]},
]
_FILI = [
    *[_filo("pr", uscita, "u1", nome) for uscita, nome in _DISTANZE],
    _filo("u1", "testo", "m1", "distances"), _filo("pr", "mappa", "m1", "@immagini"),  # it: names of the blocks
    _filo("m1", "obstacle_ahead", "c1", "valore"), _filo("c1", "vero", "o1", "@attiva"),  # it: names of the blocks
    _filo("pr", "al_punto", "o1", "at_point"), _filo("pr", "vicino", "o1", "nearest"),
    _filo("m1", "free_space", "o1", "free_space"), _filo("m1", "clutter", "o1", "clutter"),
]

_FLUSSI = [
    {"name": "depth_obstacles",
     "description": "Load a photo of a room in Run: Depth measures the distances, the module rate_space "
                    "looks at photo and map and says whether there is an obstacle ahead and where there is room; if there "
                    "is an obstacle it writes it down in depth_obstacles.csv.",
     "inputs": [], "nodes": disponi(_NODI, _FILI), "links": _FILI},
]


# ---- version 2: a video, frame by frame. The body gets the frame as the image of the run (Depth without a wire uses it)
# plus "fotogramma" (1, 2, 3...) and "file_fotogramma", names given by the Video block, declared among its inputs.
_NODI_CORPO = [
    {"id": "start", "type": "start"},
    {"id": "pr", "type": "profondita", "title": "distances", "scena": "interni", "punto": [50, 60], "colori": "turbo",
     "salva": False, "nome": "", "lato_max": 768, "values": {}},  # it: key
    {"id": "u1", "type": "merge", "title": "summary", "mode": "text", "inputs": [], "values": {},
     "template": "at the point {{at_point}} m, the nearest part {{nearest}} m, on the left {{left}} m, ahead "
                 "{{center}} m, on the right {{right}} m"},
    {"id": "m1", "type": "module", "template": "rate_space", "model": "", "values": {}},
    {"id": "u2", "type": "merge", "title": "measure", "mode": "json", "values": {},
     "inputs": ["frame", "at_point", "nearest", "center", "obstacle", "space"]},
    {"id": "c1", "type": "condition", "op": "gte", "value": 0.5},
    {"id": "o1", "type": "output", "file": "depth_video_obstacles", "format": "csv", "values": {},
     "columns": ["frame", "frame_file", "at_point", "free_space"]},
]
_FILI_CORPO = [
    *[_filo("pr", uscita, "u1", nome) for uscita, nome in _DISTANZE[:-1]],
    _filo("u1", "testo", "m1", "distances"), _filo("pr", "mappa", "m1", "@immagini"),  # it: names of the blocks
    _filo("start", "fotogramma", "u2", "frame"), _filo("pr", "al_punto", "u2", "at_point"),
    _filo("pr", "vicino", "u2", "nearest"), _filo("pr", "centro", "u2", "center"),
    _filo("m1", "obstacle_ahead", "u2", "obstacle"), _filo("m1", "free_space", "u2", "space"),
    _filo("m1", "obstacle_ahead", "c1", "valore"), _filo("c1", "vero", "o1", "@attiva"),  # it: names of the blocks
    _filo("start", "fotogramma", "o1", "frame"), _filo("start", "file_fotogramma", "o1", "frame_file"),
    _filo("pr", "al_punto", "o1", "at_point"), _filo("m1", "free_space", "o1", "free_space"),
]
_NODI_VIDEO = [
    {"id": "start", "type": "start"},
    {"id": "v1", "type": "video", "title": "frames", "inputs": ["sorgente"], "values": {}, "sorgente": "",
     "modo": "ogni_t", "n": 10, "t_secondi": 1, "inizio": 0, "durata": 0, "max_fotogrammi": 30, "resize": 768,  # it: key
     "body_flow": "depth_frame", "body_output": "u2.json", "paralleli": 2, "tempo_reale": False, "hwaccel": False},
    {"id": "g1", "type": "llm", "title": "story", "model": "", "system": "", "max_tokens": 300, "temperature": 0.3,
     "reasoning": False, "values": {},
     "prompt": "These are the measurements of a video, one frame per second (distances in meters; obstacle = there is "
               "something close ahead):\n{{results}}\nTell in three sentences what is in front of the camera, when "
               "obstacles appear and on which side there is more room."},
    {"id": "o2", "type": "output", "file": "depth_video", "format": "csv", "values": {},
     "columns": ["frames", "folder", "story"]},
]
_FILI_VIDEO = [
    _filo("start", "video", "v1", "sorgente"), _filo("v1", "risultati", "g1", "results"),
    _filo("v1", "fotogrammi", "o2", "frames"), _filo("v1", "cartella", "o2", "folder"),  # it: names of the blocks
    _filo("g1", "testo", "o2", "story"),  # it: names of the blocks
]
_FLUSSI += [
    {"name": "depth_frame",
     "description": "Body of depth_video, one per frame: Depth on the frame, the module rate_space looks at "
                    "the map, the measurement comes out in JSON (u2.json); the frames with an obstacle ahead go to "
                    "depth_video_obstacles.csv.",
     "inputs": ["fotogramma", "file_fotogramma"], "nodes": disponi(_NODI_CORPO, _FILI_CORPO), "links": _FILI_CORPO},
    {"name": "depth_video",
     "description": "A video frame by frame: Video takes one frame per second (30 at most) and runs "
                    "depth_frame on each one, two together; then an LLM tells what is in front of the camera. "
                    "Try it with video = esempio.mp4 (a file in assets), an address or webcam:Name of the webcam.",
     "inputs": ["video"], "nodes": disponi(_NODI_VIDEO, _FILI_VIDEO), "links": _FILI_VIDEO},
]


def __getattr__(nome):
    return esempi_area.letto(__name__, nome, AREA=_AREA, MODULI=_MODULI, FLUSSI=_FLUSSI)


def semina(areas, log=lambda testo: None):
    """Writes the "Depth" area with the example, once per VERSIONE; returns the id of the area or None if already done."""
    return esempi_area.semina(areas, _AREA, SEME, VERSIONE, _MODULI, _FLUSSI, log, N_("Depth examples"), __name__)
