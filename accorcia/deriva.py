"""The average shift: a change that moves the answers all in the same direction shows in the MEAN over the examples
even when the noise of the model hides it example by example. It costs no calls: it uses the evaluations already made.

Why: a question that the model does not repeat the same ("watched") has a wide tolerance (0.02 + twice its
noise) and the decision changes inside that band are excused; shortening the text of the input touches all the questions,
and in the cloud (only one call per example) a real answer moved from 0.75 to 0.40 on ALL the examples was accepted in
43 fake runs out of 100 with noise 0.10 (prove/accorcia/test_rumore.py).

    segnali     for every question the mean over the examples of
                  media    the probability of yes, of every option, the score (divided by the levels minus one)
                  propria  the probability of the answer the reference gave there: it drops when the question loses its
                           meaning and everything goes towards the middle, even if yes going down and no going up average zero
    soglia      TOLLERANZA (0.02, as for every example) + k errors of the mean. The error comes from the two evaluations of
                the reference, from how many calls every answer has and from how many examples there are; k = 3.3 +
                14 / pairs: with few pairs the noise is badly estimated (like Student's t at one false alarm in a thousand)
With a model that repeats itself the error is zero and 0.02 remains: it rejects nothing that confronta would have accepted."""
import math

from ottimizza.confronto import TOLLERANZA

__all__ = ["Deriva"]


def _num(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return 0.0
    return x if math.isfinite(x) else 0.0


def _probabilita(a):
    p = a.get("probabilities")
    return {str(k): _num(v) for k, v in p.items()} if isinstance(p, dict) else {}


def _segnali(rif, a, vicino=0.0):
    """{signal: shift} of an answer from the reference. vicino: below this margin the reference itself does not know
    which one its answer is and the "propria" signal is skipped (taking the higher of two equal ones inflates it)."""
    if not isinstance(rif, dict) or not isinstance(a, dict) or rif.get("type") != a.get("type"):
        return {}
    tipo = rif.get("type")
    if tipo == "noul":
        p, d = _num(rif.get("noul")), _num(a.get("noul")) - _num(rif.get("noul"))
        return {"media": d, **({"propria": d if p >= 0.5 else -d} if abs(p - 0.5) > vicino else {})}
    if tipo not in ("choice", "score"):
        return {}
    p, q = _probabilita(rif), _probabilita(a)
    if not p:
        return {}
    if tipo == "choice":
        out = {f"={k}": q.get(k, 0.0) - v for k, v in p.items()}
    else:
        out = {"media": (_num(a.get("score")) - _num(rif.get("score"))) / (max(len(p), 2) - 1)}
    ordinate = sorted(p.values(), reverse=True)
    if len(ordinate) > 1 and (ordinate[0] - ordinate[1]) / 2 > vicino:
        prima = max(p, key=p.get)
        out["propria"] = q.get(prima, 0.0) - p[prima]
    return out


class Deriva:
    """The noise of one call, from the pairs of evaluations of the reference (aggiungi), and the check (controlla).
    volte: {example: how many calls are behind the reference answer}."""

    def __init__(self, nomi):
        self.nomi, self.volte = list(nomi), {}
        self._quadrati = {q: {} for q in self.nomi}  # {signal: [squared deviations, for one single call]}

    def aggiungi(self, i, rif, a, b, volte):
        """The two evaluations a and b of the reference on example i, each the mean of `volte` calls; rif their mean."""
        self.volte[i] = 2 * volte
        for q in self.nomi:
            sa, sb = _segnali(rif.get(q), a.get(q)), _segnali(rif.get(q), b.get(q))
            for s in sa.keys() & sb.keys():
                self._quadrati[q].setdefault(s, []).append((sa[s] - sb[s]) ** 2 / 2 * volte)

    def errore(self, q, segnale=None):
        """The deviation of ONE call for that signal (without a signal: the largest among those of the question)."""
        per = self._quadrati.get(q) or {}
        voci = [per.get(segnale) or []] if segnale is not None else list(per.values())
        return max((math.sqrt(sum(v) / len(v)) for v in voci if v), default=0.0)

    def tipico(self, nomi):
        """The deviation of one call among those questions (the largest)."""
        return max((self.errore(q) for q in nomi), default=0.0)

    def controlla(self, rif, ris):
        """None, or {"domanda", "spostamento", "soglia", "esempi"} of the question that shifts the most beyond its
        threshold. ris: {example: result of Valutatore} (risposte and how many calls, "volte")."""
        peggio = None
        buoni = [i for i, r in ris.items() if r and rif.get(i)]
        for q in self.nomi:
            liste, pesi, sq = {}, {}, self.errore(q)
            for i in buoni:
                inverso = 1 / max(1, self.volte.get(i, 1)), 1 / max(1, ris[i].get("volte") or 1)
                for s, d in _segnali(rif[i].get(q), ris[i]["risposte"].get(q),  # it: key
                                     2 * sq * math.sqrt(inverso[0])).items():
                    liste.setdefault(s, []).append(d)
                    pesi[s] = pesi.get(s, 0.0) + sum(inverso)
            for s, d in liste.items():
                coppie = len(self._quadrati[q].get(s) or ()) or 1
                medio = sum(d) / len(d)
                soglia = TOLLERANZA + (3.3 + 14 / coppie) * self.errore(q, s) * math.sqrt(pesi[s]) / len(d)
                if abs(medio) > soglia and (peggio is None or abs(medio) - soglia > peggio["oltre"]):
                    peggio = {"domanda": q, "spostamento": medio, "soglia": soglia, "esempi": len(d),  # it: key
                              "oltre": abs(medio) - soglia}
        return peggio
