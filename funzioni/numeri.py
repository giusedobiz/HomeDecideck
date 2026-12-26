"""Sample functions for the Python block: numbers and calculations. Every public function of this file is a block: its
parameters are the inputs, its return the outputs. They can be changed and added: the program reads them again by itself."""
from typing import NamedTuple, TypedDict


class Statistiche(TypedDict):
    """The outputs of statistiche: one per field."""
    n: int
    media: float
    minimo: float
    massimo: float
    mediana: float


def statistiche(numeri: list) -> Statistiche:
    """How many numbers, mean, minimum, maximum and median of a list (JSON or "1, 2, 3")."""
    valori = sorted(float(str(x).replace(",", ".")) for x in numeri if str(x).strip())
    if not valori:
        return {"n": 0, "media": 0.0, "minimo": 0.0, "massimo": 0.0, "mediana": 0.0}
    meta = len(valori) // 2
    mediana = valori[meta] if len(valori) % 2 else (valori[meta - 1] + valori[meta]) / 2
    return {"n": len(valori), "media": round(sum(valori) / len(valori), 4), "minimo": valori[0],
            "massimo": valori[-1], "mediana": mediana}


def sconto(prezzo: float, percentuale: float = 10) -> float:
    """The price discounted by the percentage (10% if you do not give it), with two decimals."""
    return round(prezzo * (1 - percentuale / 100), 2)


def iva(imponibile: float, aliquota: float = 22) -> tuple[float, float]:
    """The VAT and the total of a taxable amount (rate 22% if not given): two outputs, risultato_1 and risultato_2."""
    imposta = round(imponibile * aliquota / 100, 2)
    return imposta, round(imponibile + imposta, 2)


class Rata(NamedTuple):
    rata: float
    totale: float
    interessi: float


def mutuo(capitale: float, tasso_annuo: float, anni: int) -> Rata:
    """The monthly payment of a mortgage with constant payments, the total paid and the interest."""
    mesi, i = anni * 12, tasso_annuo / 100 / 12
    rata = capitale / mesi if i == 0 else capitale * i / (1 - (1 + i) ** -mesi)
    return Rata(round(rata, 2), round(rata * mesi, 2), round(rata * mesi - capitale, 2))


def sopra_soglia(valore: float, soglia: float) -> bool:
    """Yes if the value is above the threshold (it goes straight to a Condition)."""
    return valore > soglia
