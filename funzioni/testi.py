"""Sample functions for the Python block: texts and dates. Every public function is a block (parameters = inputs, return =
outputs). The functions whose name begins with _ are helpers and are not shown on the page."""
import re
from collections import Counter
from datetime import date

_VUOTE = set("il lo la i gli le un una uno di a da in con su per tra fra e o ma che non è sono del della dei "  # it: words
             "delle al alla ai alle nel nella nei nelle come anche più se mi ti si ci vi ne "  # it: words
             "the an of to at on by for from with and or but that this these those is are was were be been it its as not no "
             "i you he she we they my your his her our their".split())


def _parole(testo):
    return re.findall(r"[a-zàèéìòù0-9']+", str(testo).lower())  # it: accented letters


def parole_chiave(testo: str, quante: int = 5) -> list:
    """The most frequent words of a text, without articles and prepositions (Italian and English): a JSON list."""
    conta = Counter(p for p in _parole(testo) if p not in _VUOTE and len(p) > 2)
    return [p for p, _ in conta.most_common(max(1, quante))]


def conta_parole(testo: str):
    """How many words, sentences and characters a text has: three outputs (the keys of the dict)."""
    frasi = [f for f in re.split(r"[.!?…]+", str(testo)) if f.strip()]
    return {"parole": len(_parole(testo)), "frasi": len(frasi), "caratteri": len(str(testo))}


def giorni_tra(da: str, a: str) -> int:
    """The days between two dates written YYYY-MM-DD or DD/MM/YYYY (negative if the second one comes first)."""
    def leggi(t):
        t = str(t).strip()
        if "/" in t:
            g, m, y = (int(x) for x in t.split("/"))
            return date(y, m, g)
        return date.fromisoformat(t[:10])
    return (leggi(a) - leggi(da)).days


def email_valida(email: str) -> bool:
    """Yes if the email address is written correctly (it does not check that it exists)."""
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}", str(email).strip()))
