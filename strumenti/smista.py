"""Switch block: one branch for every value. The branches are the written cases, or (without cases) the options of the
source: the choices of a question, sì/no, the levels. Plus the altro branch, when no case matches.
In every run only one branch is activated; the blocks connected to the others are skipped."""
from lingua import port, t

from . import comune

TYPE, TITLE = "switch", "smista"  # it: stored name
LENIENT = False
BRANCHES = True
INPUT, OTHER = "valore", "altro"  # it: input and output names
MAX_CASES = 100


def clean(n):
    cases = n.get("cases") or []
    if not isinstance(cases, list) or len(cases) > MAX_CASES:
        raise ValueError(t("Switch: the cases are a list of values (at most {n})", n=MAX_CASES))
    return {"cases": [str(c).strip() for c in cases if str(c).strip()]}


def inputs(node):
    return [INPUT]


def cases_of(node, sources):
    """Written cases, otherwise the possible values of the source (empty if the source is free)."""
    if node["cases"]:
        return list(node["cases"])
    kind, domain = comune.wire_kind(*sources.get(INPUT, ("text", None)))
    return [d for d in domain or [] if comune.norm(d) != OTHER]  # an "altro" option already goes to the altro branch


def outputs(node, sources):
    return {**{c: ("gate", None) for c in cases_of(node, sources)}, OTHER: ("gate", None)}


def check(node, title, sources, fixed, fields):
    result = []
    if INPUT not in sources:
        return [("error", t("{name}: connect the output to sort to {input}", name=title, input=port(INPUT)))]
    kind, domain = comune.wire_kind(*sources[INPUT])
    cases = cases_of(node, sources)
    if not cases:
        result.append(("error", t("{name}: write the values of the branches (with a choice, a yes/no or a level they "
                                  "fill in by themselves)", name=title)))
    for i, case in enumerate(cases):
        if "{{" in case and "}}" in case:
            result.append(("error", t('{name}: the case "{case}" is not a value (options with {{{{variable}}}} change at '
                                      "every run): write the possible values", name=title, case=case)))
        elif comune.norm(case) == OTHER:
            result.append(("error", t('{name}: "{case}" is not needed as a value, {other} is already the branch for all '
                                      "the other values", name=title, case=case, other=port(OTHER))))
        elif any(comune.stesso(case, c) for c in cases[:i]):
            result.append(("error", t('{name}: the value "{case}" is repeated', name=title, case=case)))
        elif domain and not any(comune.uguali(case, d) for d in domain):
            result.append(("error", t('{name}: the value that arrives cannot be "{case}" (it can be {values})', name=title,
                                      case=case, values=", ".join(_valore(d, kind) for d in domain))))
    for d in domain or []:
        if not any(comune.uguali(d, c) for c in cases):
            result.append(("info", t('{name}: with "{value}" the branch {other} is taken', name=title,
                                     value=_valore(d, kind), other=port(OTHER))))
    if cases:
        result.append(("info", t("{name}: branches {branches} and {other}", name=title, other=port(OTHER),
                                 branches=", ".join(cases if node["cases"] else [_valore(c, kind) for c in cases]))))
    return result


def _valore(value, kind):
    """A possible value of the source for a message: sì/no in the language of the reader, the options as they are."""
    return port(value) if kind == "bool" else value


def run(node, arrived, sources):
    value = arrived.get(INPUT)
    cases = cases_of(node, sources)
    branch = next((c for c in cases if comune.stesso(value, c)), None) or next(
        (c for c in cases if comune.uguali(value, c)), OTHER)  # yes or true for sì only if no case is written like the value
    return {"branch": branch, "value": comune.testo(value) if isinstance(value, dict) else value}


def row(node, title, res):
    if res.get("status") == "done":
        return {title: res.get("branch", "")}
    return {title: "saltata" if res.get("status") == "skipped" else f"errore: {res.get('reason', '')}"}  # it: stored value
