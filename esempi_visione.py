"""The examples of the Mask, Detect and Classify blocks in the "Vision" area: from the simplest one (cutout of a photo)
to the combinations with the other blocks: Classify that sorts the photos with a Switch into different CSVs, Detect that passes
the cutout of the object to Classify (what color the car is), Mask + Classify + Merge for the card of a
product, Detect on every frame of a Video (a body), Classify on the screenshot of the Browser. The photos: the one
loaded in Run (or passed by the API), a file in assets or an address. New names: the ones already in the area are not
touched. Written once per VERSIONE by the program (esempi_area.semina, mark "visione"). Texts and names in English here,
translated by lingue/<code>/data."""
import esempi_area
from crea_flusso.bozza import disponi
from lingua import N_

__all__ = ["VERSIONE", "SEME", "semina"]  # and `AREA`, `MODULI`, `FLUSSI`: see __getattr__

VERSIONE, SEME = 1, "visione"
_AREA, _MODULI = "Vision", []


def _filo(da, uscita, a, ingresso):
    return {"from": da, "output": uscita, "to": a, "input": ingresso}


def _flusso(nome, descrizione, ingressi, nodi, fili):
    nodi = [{"id": "start", "type": "start"}] + nodi
    return {"name": nome, "description": descrizione, "inputs": ingressi, "nodes": disponi(nodi, fili), "links": fili}


def _salva(id_, file, colonne):
    return {"id": id_, "type": "output", "file": file, "format": "csv", "values": {}, "columns": colonne}


def _maschera(id_="k1", **campi):
    return {"id": id_, "type": "maschera", "title": "cutout", "modello": "oggetti", "sfondo": "trasparente",  # it: key
            "soglia": 0, "lato_max": 1536, "salva": False, "nome": "", "values": {}, **campi}  # it: key


def _rileva(id_="r1", etichette="person, car, bicycle, dog", **campi):
    return {"id": id_, "type": "rileva", "title": "objects", "modello": "veloce", "etichette": etichette,  # it: key
            "soglia": 30,
            "max": 50, "lato_max": 1280, "values": {}, **campi}


def _classifica(id_="c1", etichette="", **campi):
    return {"id": id_, "type": "classifica", "title": "kind", "modello": "veloce", "modo": "una", "soglia": 50,  # it: key
            "frase": "a photo of {}.", "etichette": etichette, "lato_max": 1024, "values": {}, **campi}


_FLUSSI = [
    _flusso("vision_cutout",
            "The simplest one: load a photo in Run; Mask removes the background (transparent PNG) and saves cutout and "
            "mask in risultati/maschera; how much space the subject takes goes to vision_cutout.csv.",
            [], [_maschera(salva=True, nome="cutout"), _salva("o1", "vision_cutout", ["coverage", "box", "file"])],
            [_filo("k1", "copertura", "o1", "coverage"), _filo("k1", "riquadro", "o1", "box"),
             _filo("k1", "file", "o1", "file")]),
    _flusso("vision_count",
            "Counts people, cars, bicycles and dogs in the photo of Run (Detect, fast); if there is at least one person "
            'the photo also goes to vision_people.csv (Condition on the yes/no "trovato" of a second Detect).',
            [], [_rileva(), _rileva("r2", "person", title="people"),
                 {"id": "c1", "type": "condition", "op": "eq", "value": "sì"},
                 _salva("o1", "vision_count", ["objects", "counts", "best"]),
                 _salva("o2", "vision_people", ["people", "score"])],
            [_filo("r1", "n", "o1", "objects"), _filo("r1", "conteggi", "o1", "counts"),
             _filo("r1", "migliore", "o1", "best"), _filo("r2", "trovato", "c1", "valore"),  # it: names of the blocks
             _filo("c1", "vero", "o2", "@attiva"), _filo("r2", "n", "o2", "people"),
             _filo("r2", "punteggio", "o2", "score")]),
    _flusso("vision_sort_photos",
            "Classifies the photo of Run (receipt, document, product or other photo) and Switch sends it to the CSV of its "
            "kind: vision_receipts, vision_documents, vision_products or vision_others. Every label has its own "
            'branch: "other photo" collects everything else (a label without a branch would make the photo disappear).',
            [], [_classifica(etichette="receipt, document, product, other photo"),
                 {"id": "s1", "type": "switch", "title": "kind of photo", "cases": []},
                 _salva("o1", "vision_receipts", ["score"]), _salva("o2", "vision_documents", ["score"]),
                 _salva("o3", "vision_products", ["score"]), _salva("o4", "vision_others", ["class", "scores"])],
            [_filo("c1", "classe", "s1", "valore"),  # it: names of the blocks
             _filo("s1", "receipt", "o1", "@attiva"), _filo("c1", "punteggio", "o1", "score"),
             _filo("s1", "document", "o2", "@attiva"), _filo("c1", "punteggio", "o2", "score"),
             _filo("s1", "product", "o3", "@attiva"), _filo("c1", "punteggio", "o3", "score"),
             _filo("s1", "other photo", "o4", "@attiva"), _filo("c1", "classe", "o4", "class"),
             _filo("c1", "punteggi", "o4", "scores")]),
    _flusso("vision_car_color",
            "Detect finds the most evident car in the photo of Run and passes its cutout to Classify, which says "
            "what color it is; if there is no car Classify does not run (Condition). Color and certainty in "
            "vision_car_color.csv.",
            [], [_rileva(etichette="car", title="car"),
                 {"id": "k1", "type": "condition", "op": "eq", "value": "sì"},
                 _classifica(etichette="red, blue, white, black, gray, green, yellow", title="color",
                             frase="a {} car."),
                 _salva("o1", "vision_car_color", ["color", "certainty", "car"])],
            [_filo("r1", "trovato", "k1", "valore"), _filo("k1", "vero", "c1", "@attiva"),  # it: names of the blocks
             _filo("k1", "vero", "o1", "@attiva"),
             _filo("r1", "ritaglio", "c1", "immagine"), _filo("c1", "classe", "o1", "color"),  # it: names of the blocks
             _filo("c1", "punteggio", "o1", "certainty"), _filo("r1", "punteggio", "o1", "car")]),
    _flusso("vision_product_card",
            "For an online shop: Mask puts the product of the photo of Run on a white background, Classify tells "
            "the category from the cutout of the subject alone, Merge puts everything in a JSON (category, certainty, how "
            "much space it takes) and the card goes to vision_cards.csv; the cutout is saved in risultati/maschera.",
            [], [_maschera(sfondo="bianco", salva=True, nome="product"),
                 _classifica(etichette="shoe, bag, t-shirt, watch, phone, mug, book, toy",
                             title="category"),
                 {"id": "u1", "type": "merge", "title": "card", "mode": "json",
                  "inputs": ["category", "certainty", "coverage", "photo"], "values": {}, "template": ""},
                 _salva("o1", "vision_cards", ["card"])],
            [_filo("k1", "soggetto", "c1", "immagine"), _filo("c1", "classe", "u1", "category"),  # it: names of the blocks
             _filo("c1", "punteggio", "u1", "certainty"), _filo("k1", "copertura", "u1", "coverage"),
             _filo("k1", "file", "u1", "photo"), _filo("u1", "json", "o1", "card")]),
    # the body of the Video: Detect on a frame (it arrives as the photo of the body's run; fotogramma: its number, the name the
    # Video gives it)
    _flusso("vision_frame",
            "The body of vision_video_people: Detect counts the people in the frame that the Video passes to it; the "
            "number goes to vision_video.csv with the frame. You can try it on its own with a photo in Run.",
            ["fotogramma"], [_rileva(etichette="person", title="people"),
                             _salva("o1", "vision_video", ["frame", "people"])],
            [_filo("start", "fotogramma", "o1", "frame"), _filo("r1", "n", "o1", "people")]),
    _flusso("vision_video_people",
            "How many people there are in a video, second by second: the Video takes one frame per second (up to "
            "30, two together) and runs vision_frame for each one; in vision_video.csv one row per frame. The "
            'video in "video": a file in assets (e.g. video/piazza.mp4) or an address.',
            ["video"], [{"id": "v1", "type": "video", "title": "frames", "inputs": ["sorgente"], "values": {},
                         "sorgente": "", "modo": "ogni_t", "n": 10, "t_secondi": 1, "inizio": 0, "durata": 0,  # it: key
                         "max_fotogrammi": 30, "resize": 768, "body_flow": "vision_frame",
                         "body_output": "r1.n", "paralleli": 2, "tempo_reale": False, "hwaccel": False},
                        _salva("o1", "vision_video_summary", ["frames", "counts"])],
            [_filo("start", "video", "v1", "sorgente"), _filo("v1", "fotogrammi", "o1", "frames"),
             _filo("v1", "risultati", "o1", "counts")]),
    _flusso("vision_web_page",
            "What kind of page is it? The Browser opens the address and takes the screenshot, Classify tells whether it is "
            "a shop, news, a blog, a login or an error; in vision_pages.csv address, title and kind.",
            ["address"], [{"id": "b1", "type": "browser", "title": "page", "url": "{{address}}", "wait": "load",
                           "wait_selector": "", "wait_ms": 1000, "timeout": 30, "actions": [], "extract": [],
                           "text": False, "html": False, "js": "", "screenshot": "viewport", "light": True,
                           "values": {}},
                          _classifica(etichette="online shop, news, blog, login page, error page",
                                      title="kind of page", frase="a screenshot of {}."),
                          _salva("o1", "vision_pages", ["address", "page_title", "kind", "certainty"])],
            [_filo("start", "address", "b1", "address"), _filo("b1", "screenshot", "c1", "immagine"),  # it: names of the blocks
             _filo("start", "address", "o1", "address"), _filo("b1", "titolo", "o1", "page_title"),
             _filo("c1", "classe", "o1", "kind"), _filo("c1", "punteggio", "o1", "certainty")]),
]


def __getattr__(nome):
    return esempi_area.letto(__name__, nome, AREA=_AREA, MODULI=_MODULI, FLUSSI=_FLUSSI)


def semina(areas, log=lambda testo: None):
    """Adds the example flows to the "Vision" area, once per VERSIONE; the id of the area or None."""
    return esempi_area.semina(areas, _AREA, SEME, VERSIONE, _MODULI, _FLUSSI, log, N_("Vision examples"), __name__)
