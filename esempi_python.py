"""The examples of the Python block in the "Python" area: the example functions of the folder funzioni/ (numeri.py,
testi.py, immagini.py) combined with the other blocks: a quote (iva + sconto + Merge in a JSON), the
statistics of the numbers coming from an HTTP request with a Condition on the mean, the keywords of a text
with a Condition on the yes/no of another function, the color and the light of the photo of Run together with Classify.
New names: the ones that are already there are not touched. Written once per VERSIONE (esempi_area.semina, mark
"python"). Texts and names in English here, translated by lingue/<code>/data; functions, parameters and outputs are those
of funzioni/."""
import esempi_area
from crea_flusso.bozza import disponi
from lingua import N_

__all__ = ["VERSIONE", "SEME", "semina"]  # and `AREA`, `MODULI`, `FLUSSI`: see __getattr__

VERSIONE, SEME = 1, "python"
_AREA, _MODULI = "Python", []


def _filo(da, uscita, a, ingresso):
    return {"from": da, "output": uscita, "to": a, "input": ingresso}


def _flusso(nome, descrizione, ingressi, nodi, fili):
    nodi = [{"id": "start", "type": "start"}] + nodi
    return {"name": nome, "description": descrizione, "inputs": ingressi, "nodes": disponi(nodi, fili), "links": fili}


def _py(id_, funzione, titolo, **valori):
    return {"id": id_, "type": "python", "title": titolo, "funzione": funzione, "tempo_max": 30,
            "values": {k: str(v) for k, v in valori.items()}}


def _salva(id_, file, colonne):
    return {"id": id_, "type": "output", "file": file, "format": "csv", "values": {}, "columns": colonne}


# output of `numeri.statistiche` -> column
_STATISTICHE = (("n", "n"), ("media", "mean"), ("minimo", "minimum"), ("massimo", "maximum"), ("mediana", "median"))

_FLUSSI = [
    _flusso("python_quote",
            "A quote: numeri.iva computes VAT and total of the taxable amount, numeri.sconto takes the given percentage off "
            "the total; Merge puts everything in a JSON and the row goes to python_quotes.csv.",
            ["taxable_amount", "discount"],
            [_py("p1", "numeri.iva", "vat"), _py("p2", "numeri.sconto", "discount"),  # it: stored value
             {"id": "u1", "type": "merge", "title": "quote", "mode": "json",
              "inputs": ["taxable_amount", "vat", "total", "discounted"], "values": {}, "template": ""},
             _salva("o1", "python_quotes", ["taxable_amount", "total", "discounted", "quote"])],
            [_filo("start", "taxable_amount", "p1", "imponibile"), _filo("p1", "risultato_2", "p2", "prezzo"),
             _filo("start", "discount", "p2", "percentuale"), _filo("start", "taxable_amount", "u1", "taxable_amount"),
             _filo("p1", "risultato_1", "u1", "vat"), _filo("p1", "risultato_2", "u1", "total"),
             _filo("p2", "risultato", "u1", "discounted"), _filo("start", "taxable_amount", "o1", "taxable_amount"),
             _filo("p1", "risultato_2", "o1", "total"), _filo("p2", "risultato", "o1", "discounted"),
             _filo("u1", "json", "o1", "quote")]),
    _flusso("python_http_statistics",
            "An HTTP request gets a list of numbers (here httpbin.org, which sends back the ones it receives: "
            "put your own service there), numeri.statistiche computes mean, minimum, maximum and median; if the mean is "
            "over the threshold the row goes to python_alerts.csv (numeri.sopra_soglia + Condition).",
            ["threshold"],
            [{"id": "h1", "type": "http", "title": "numbers", "method": "POST", "url": "https://httpbin.org/post",
              "params": {}, "headers": {}, "body_type": "json", "body": "{\"numbers\": [12, 15, 9, 22, 30, 18]}",
              "timeout": 20, "extract": {"numbers": "json.numbers"}},
             _py("p1", "numeri.statistiche", "statistics"),  # it: stored value
             _py("p2", "numeri.sopra_soglia", "over the threshold"),  # it: stored value
             {"id": "c1", "type": "condition", "op": "eq", "value": "sì"},
             _salva("o1", "python_statistics", [colonna for _, colonna in _STATISTICHE]),
             _salva("o2", "python_alerts", ["mean", "threshold"])],
            [_filo("h1", "numbers", "p1", "numeri"), _filo("p1", "media", "p2", "valore"),  # it: names of the blocks
             _filo("start", "threshold", "p2", "soglia"), _filo("p2", "risultato", "c1", "valore"),  # it: names of the blocks
             *[_filo("p1", uscita, "o1", colonna) for uscita, colonna in _STATISTICHE],
             _filo("c1", "vero", "o2", "@attiva"), _filo("p1", "media", "o2", "mean"),
             _filo("start", "threshold", "o2", "threshold")]),
    _flusso("python_text",
            "A text (a review, an email): testi.parole_chiave gives the 5 most important words, testi.conta_parole "
            "words and sentences, testi.email_valida checks the sender; if the email is not valid the row goes to "
            "python_wrong_emails.csv, always to python_texts.csv.",
            ["message", "sender"],
            [_py("p1", "testi.parole_chiave", "key words", quante=5), _py("p2", "testi.conta_parole", "counts"),  # it: stored value
             _py("p3", "testi.email_valida", "valid email"),  # it: stored value
             {"id": "c1", "type": "condition", "op": "eq", "value": "no"},
             _salva("o1", "python_texts", ["sender", "keywords", "words", "sentences"]),
             _salva("o2", "python_wrong_emails", ["sender"])],
            [_filo("start", "message", "p1", "testo"), _filo("start", "message", "p2", "testo"),  # it: names of the blocks
             _filo("start", "sender", "p3", "email"), _filo("p3", "risultato", "c1", "valore"),  # it: names of the blocks
             _filo("start", "sender", "o1", "sender"), _filo("p1", "risultato", "o1", "keywords"),
             _filo("p2", "parole", "o1", "words"), _filo("p2", "frasi", "o1", "sentences"),
             _filo("c1", "vero", "o2", "@attiva"), _filo("start", "sender", "o2", "sender")]),
    _flusso("python_photo",
            "The photo loaded in Run (or a screenshot, a cutout): immagini.colore_medio and immagini.luminosita "
            "tell color and light, immagini.miniatura makes a small version; everything in python_photo.csv. With Vision "
            "allowed you can add Classify on the thumbnail.",
            [],
            [_py("p1", "immagini.colore_medio", "color"), _py("p2", "immagini.luminosita", "light level"),  # it: stored value
             _py("p3", "immagini.miniatura", "thumbnail", lato=256),  # it: stored value
             _salva("o1", "python_photo", ["color", "brightness", "red", "green", "blue"])],
            [_filo("p1", "esadecimale", "o1", "color"), _filo("p2", "risultato", "o1", "brightness"),
             _filo("p1", "rosso", "o1", "red"), _filo("p1", "verde", "o1", "green"), _filo("p1", "blu", "o1", "blue")]),
]


def __getattr__(nome):
    return esempi_area.letto(__name__, nome, AREA=_AREA, MODULI=_MODULI, FLUSSI=_FLUSSI)


def semina(areas, log=lambda testo: None):
    """Adds the example flows to the "Python" area, once per VERSIONE; the id of the area or None."""
    return esempi_area.semina(areas, _AREA, SEME, VERSIONE, _MODULI, _FLUSSI, log,
                              N_("examples of the Python block"), __name__)
