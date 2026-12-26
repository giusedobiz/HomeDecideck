"""Accuracy: the answers of a split compared with those of the single call (System One format).

    noul     |p - p_ref|
    choice   the largest difference between the probabilities of the options; if the chosen option changes and in the
             reference the first was ahead of the second by more than the tolerance: 1.0 (a tie that flips does not count)
    score    the largest of the differences per level and |score - score_ref| / (levels - 1)
Different types, or an answer refused or missing on one side only: 1.0.

al_centro measures the same shift as if the answer were close to 0.5: a plan is measured on ONE text and then applies
to the others, and an easy text (answers close to 0 or to 1) hides a shift that on a borderline text changes the
decisions (0.993 -> 0.991 is the same step as 0.525 -> 0.463)."""
import math

from lingua import t

from .divisioni import fmt_num

__all__ = ["TOLLERANZA", "differenza", "al_centro", "confronta", "valore_testo"]  # it: names

TOLLERANZA = 0.02
ESTREMO = 0.002  # closer than this to 0 or to 1 the shift cannot be measured (the answers are rounded)


def _f(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return 0.0
    return x if math.isfinite(x) else 0.0


def _rifiuto(a):
    return not isinstance(a, dict) or a.get("type") in (None, "refusal")


def _probabilita(a):
    probs = a.get("probabilities")
    if isinstance(probs, dict) and probs:
        return {str(k): _f(v) for k, v in probs.items()}
    if a.get("type") == "choice" and a.get("choice") is not None:
        return {str(a["choice"]): _f(a.get("confidence"))}
    return {}


def differenza(a_rif, a, tol=TOLLERANZA):
    """How far the answer a moves away from the reference answer (0 = the same, 1 = different)."""
    if _rifiuto(a_rif) or _rifiuto(a):
        return 0.0 if _rifiuto(a_rif) and _rifiuto(a) else 1.0
    tipo = a_rif.get("type")
    if tipo != a.get("type"):
        return 1.0
    if tipo == "noul":
        return abs(_f(a.get("noul")) - _f(a_rif.get("noul")))
    if tipo not in ("choice", "score"):
        return 0.0 if a == a_rif else 1.0
    p_rif, p = _probabilita(a_rif), _probabilita(a)
    diff = max((abs(p.get(k, 0.0) - p_rif.get(k, 0.0)) for k in set(p_rif) | set(p)), default=0.0)
    if tipo == "choice":
        if str(a.get("choice")) != str(a_rif.get("choice")):
            ordinate = sorted(p_rif.values(), reverse=True)
            margine = ordinate[0] - ordinate[1] if len(ordinate) > 1 else 1.0
            if margine > tol:
                return 1.0
        return diff
    livelli = max(len(set(p_rif) | set(p)), 2)
    return max(diff, abs(_f(a.get("score")) - _f(a_rif.get("score"))) / (livelli - 1))


def al_centro(a_rif, a):
    """The shift of the answer brought back to 0.5: difference of the logits divided by 4 (the slope of the probability
    there), the largest among the options or the levels. 0 for refusals and different types: differenza sees those."""
    if _rifiuto(a_rif) or _rifiuto(a) or a_rif.get("type") != a.get("type"):
        return 0.0
    if a_rif.get("type") == "noul":
        coppie = [(_f(a_rif.get("noul")), _f(a.get("noul")))]
    else:
        p, q = _probabilita(a_rif), _probabilita(a)
        coppie = [(p.get(k, 0.0), q.get(k, 0.0)) for k in set(p) | set(q)]

    def logit(x):
        x = min(max(x, ESTREMO), 1 - ESTREMO)
        return math.log(x / (1 - x))
    return max((abs(logit(x) - logit(y)) / 4 for x, y in coppie), default=0.0)


def valore_testo(a):
    """The answer in short for the reasons, ONLY numbers: 0.61 · choice at 0.52 · level 1.40 · no answer.
    Never the label of an option: choices can come from the {{variables}} or from dynamic options (input
    data) and the reason ends up in the plan saved in the module."""
    if _rifiuto(a):
        return t("no answer")
    if a.get("type") == "noul":
        return fmt_num(_f(a.get("noul")), 2)
    if a.get("type") == "choice":
        return t("choice at {p}", p=fmt_num(_f(a.get("confidence")), 2))
    if a.get("type") == "score":
        return t("level {n}", n=fmt_num(_f(a.get("score")), 2))
    return str(a.get("type"))[:20]


def confronta(risposte_rif, risposte, nomi, tol=TOLLERANZA):
    """(largest difference, worst question, text "urgency 0.61 instead of 0.58") over all the questions."""
    risposte_rif = risposte_rif if isinstance(risposte_rif, dict) else {}
    risposte = risposte if isinstance(risposte, dict) else {}
    peggiore, diff_max = None, 0.0
    for nome in nomi:
        d = differenza(risposte_rif.get(nome), risposte.get(nome), tol)
        if peggiore is None or d > diff_max:
            peggiore, diff_max = nome, d
    if peggiore is None:
        return 0.0, None, ""
    a, a_rif = risposte.get(peggiore), risposte_rif.get(peggiore)
    testo = t("{name} {new} instead of {old}", name=peggiore, new=valore_testo(a), old=valore_testo(a_rif))
    if not _rifiuto(a) and not _rifiuto(a_rif) and a.get("type") == a_rif.get("type") == "choice":
        if str(a.get("choice")) != str(a_rif.get("choice")):
            testo = t("{name}: another option chosen ({new} instead of {old})", name=peggiore,
                      new=fmt_num(_f(a.get("confidence")), 2), old=fmt_num(_f(a_rif.get("confidence")), 2))
        else:
            testo = t("{name}: same option, probabilities differ by up to {d}", name=peggiore, d=fmt_num(_f(diff_max), 2))
    return diff_max, peggiore, testo
