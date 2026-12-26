"""The thresholds of the flows that use the module: a proposal must not move an answer to the other side of a
condition (for example "≥ 0.5" on a yes/no, "= billing" on a choice), even if the difference stays small.
Pure functions. The answers are in the System One format (noul, choice, score)."""
from lingua import t

__all__ = ["OP_TESTO", "dei_flussi", "valore_di", "lato", "cambio", "modelli_dei_flussi"]  # it: names

OP_TESTO = {"gte": "≥", "lt": "<", "eq": "=", "ne": "≠"}


def dei_flussi(flussi, modulo):
    """{question: [(op, value)]} of the conditions wired ("valore" input) to an output of a module block with
    this module, in the given flows (those of the same area)."""
    out = {}
    for fl in flussi or []:
        if not isinstance(fl, dict):
            continue
        nodi = {n.get("id"): n for n in fl.get("nodes") or [] if isinstance(n, dict)}
        moduli = {nid for nid, n in nodi.items() if n.get("type") == "module" and n.get("template") == modulo}
        for lk in fl.get("links") or []:
            if not isinstance(lk, dict) or lk.get("from") not in moduli or lk.get("input") != "valore":  # it: stored value
                continue
            c = nodi.get(lk.get("to")) or {}
            if c.get("type") != "condition" or not lk.get("output"):
                continue
            soglia = (c.get("op") or "gte", c.get("value", 0.5))
            lista = out.setdefault(lk["output"], [])
            if soglia not in lista:
                lista.append(soglia)
    return out


def valore_di(a):
    """The value a condition looks at: probability of yes, chosen option or score."""
    if not isinstance(a, dict):
        return None
    if a.get("type") == "noul":
        return a.get("noul") or 0
    if a.get("type") == "choice":
        return a.get("choice")
    return a.get("score") or 0


def _numero(x):
    if isinstance(x, str) and "," in x and "." not in x:
        x = x.replace(",", ".")
    return float(x)


def lato(op, valore, p):
    """On which side of the condition p is (like compare of the program)."""
    if op in ("eq", "ne"):
        try:
            uguale = _numero(p) == _numero(valore)
        except (TypeError, ValueError):
            uguale = str(p).strip() == str(valore).strip()
        return uguale if op == "eq" else not uguale
    try:
        x, limite = _numero(p), _numero(valore)
    except (TypeError, ValueError):
        return False
    return x >= limite if op == "gte" else x < limite


def cambio(rif, ris, soglie, instabili=()):
    """(question, reason) if in this example an answer moves to the other side of a threshold, otherwise None.
    instabili: the questions that already in the two reference evaluations were on different sides (it does not count there)."""
    for q, lista in (soglie or {}).items():
        if q in instabili:
            continue
        a, b = (rif or {}).get(q), (ris or {}).get(q)
        if not isinstance(a, dict) or not isinstance(b, dict):
            continue
        for op, v in lista:
            if lato(op, v, valore_di(a)) != lato(op, v, valore_di(b)):
                return q, t("{name}: it moves to the other side of the threshold {op} {value} of a flow", name=q,
                            op=OP_TESTO.get(op, op), value=v)
    return None


def modelli_dei_flussi(flussi, modulo):
    """The models chosen by the module blocks with this module in the flows ("" = the module's or the default one)."""
    out = set()
    for fl in flussi or []:
        for n in (fl.get("nodes") or []) if isinstance(fl, dict) else []:
            if isinstance(n, dict) and n.get("type") == "module" and n.get("template") == modulo:
                out.add(str(n.get("model") or ""))
    return out
