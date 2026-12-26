"""The parts of a module that can be shortened ("elements"), the changes applied to a copy, the word by word differences and
the warnings on badly written values. Pure functions: the module is the one cleaned by the program (TemplateStore.validate).

An element is a text that can be shortened without touching the structure:
    testo        the fixed text of the input (outside the {{variables}}): ["input"], ["input", key, ...] for the text
                 leaves of a JSON, ["input", i, "content"] for a conversation
    istruzioni   ["domande", name, "instructions"]
    se_vero      ["domande", name, "if_true"]   (yes/no)
    se_falso     ["domande", name, "if_false"]  (yes/no)
    descrizione  ["domande", name, "choices"|"levels", value or label, "description"]
The path ("dove") is a list of keys, never a text to interpret. Names, types, values, labels, variables and
order are not elements: they are never touched. Texts below MIN_CARATTERI characters (outside the {{variables}}), empty
descriptions and questions with choices given on the fly (dinamiche) are not extracted."""
import copy
import difflib
import re

from lingua import N_, t

__all__ = ["VAR_RE", "MIN_CARATTERI", "PARTI", "TIPI", "NOMI_PARTE", "estrai", "unita_di", "domanda_di_unita",  # it: names
           "testo_in", "applica", "differenze", "avvisi", "variabili_di", "fisso"]  # it: names

VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")  # as in the program
MIN_CARATTERI = 12
PARTI = ("testo", "istruzioni", "se_vero", "se_falso", "descrizione")  # it: stored value
TIPI = {"predicate": N_("yes/no"), "choice": N_("choice"), "score": N_("score")}
CAMPI = {"istruzioni": "instructions", "se_vero": "if_true", "se_falso": "if_false"}
NOMI_PARTE = {"testo": N_("text of the input"), "istruzioni": N_("instructions"),  # it: key
              "se_vero": N_("when it is yes"), "se_falso": N_("when it is no"), "descrizione": N_("description")}
VALORE_LUNGO = 40  # a longer choice value, with spaces, looks like a description


def fisso(testo):
    """Characters of the text outside the {{variables}}."""
    return len(VAR_RE.sub("", testo or "").strip())


def variabili_di(valore, nomi=None):
    """The {{variables}} in nested strings, lists and objects, in the order they appear (as in the program)."""
    nomi = [] if nomi is None else nomi
    if isinstance(valore, str):
        nomi.extend(n for n in VAR_RE.findall(valore) if n not in nomi)
    elif isinstance(valore, list):
        for v in valore:
            variabili_di(v, nomi)
    elif isinstance(valore, dict):
        for v in valore.values():
            variabili_di(v, nomi)
    return nomi


def _foglie_input(valore, formato):
    """[(path, text)] of the texts of the input that can be shortened."""
    if formato == "messages":
        return [(["input", i, "content"], m.get("content")) for i, m in enumerate(valore or [])
                if isinstance(m, dict) and isinstance(m.get("content"), str)]
    if formato != "json":
        return [(["input"], valore)] if isinstance(valore, str) else []
    out = []

    def giro(v, dove):
        if isinstance(v, str):
            out.append((dove, v))
        elif isinstance(v, dict):
            for k, x in v.items():
                giro(x, dove + [k])
        elif isinstance(v, list):
            for i, x in enumerate(v):
                giro(x, dove + [i])
    giro(valore, ["input"])
    return out


def _opzioni(q):
    """(key, field) of the options of a question: ("choices", "value"), ("levels", "label") or (None, None)."""
    if q.get("type") == "choice":
        return "choices", "value"
    if q.get("type") == "score":
        return "levels", "label"
    return None, None


def estrai(template, dinamiche=()):
    """The elements of the module, in order: text of the input, then for every question instructions, yes/no, descriptions."""
    out = []

    def nuovo(dove, parte, testo, domanda=None, indice=None, tipo=None, valore=None):
        out.append({"id": f"e{len(out) + 1}", "dove": list(dove), "parte": parte, "domanda": domanda,  # it: key
                    "indice": indice, "tipo": tipo, "valore": valore, "testo": testo})  # it: key
    for dove, testo in _foglie_input(template.get("input"), template.get("state_format") or "text"):
        if fisso(testo) >= MIN_CARATTERI:
            nuovo(dove, "testo", testo)  # it: stored value
    for i, q in enumerate(template.get("questions") or []):
        if not isinstance(q, dict) or q.get("name") in dinamiche:
            continue
        tipo = t(TIPI[q["type"]]) if q.get("type") in TIPI else None
        for parte, campo in CAMPI.items():
            testo = q.get(campo)
            if isinstance(testo, str) and fisso(testo) >= MIN_CARATTERI:
                nuovo(["domande", q["name"], campo], parte, testo, q["name"], i, tipo)  # it: stored value
        chiave, campo = _opzioni(q)
        for o in q.get(chiave) or [] if chiave else []:
            d, v = o.get("description"), o.get(campo)
            if isinstance(d, str) and fisso(d) >= MIN_CARATTERI and isinstance(v, str) and not VAR_RE.search(v):
                nuovo(["domande", q["name"], chiave, v, "description"], "descrizione", d, q["name"], i, tipo, v)  # it: stored value
    return out


def unita_di(elemento):
    """The unit of the check: "testo" for the input, "q:<name>" for instructions and yes/no, "d:<name>" for the descriptions."""
    if elemento["parte"] == "testo":  # it: stored value
        return "testo"  # it: stored value
    return ("d:" if elemento["parte"] == "descrizione" else "q:") + str(elemento["domanda"])  # it: key


def domanda_di_unita(unita):
    """The question of a unit (None for the text of the input, which touches all the questions)."""
    return unita.split(":", 1)[1] if ":" in unita else None


def _nodo(template, dove):
    """(container, key) of the text at the path; ValueError if the path does not exist."""
    try:
        if dove[0] == "input":
            if len(dove) == 1:
                return template, "input"
            cont = template["input"]
            for k in dove[1:-1]:
                cont = cont[k]
            if not isinstance(cont, (dict, list)):
                raise TypeError
            cont[dove[-1]]  # noqa: B018 - it must exist
            return cont, dove[-1]
        if dove[0] == "domande":  # it: stored value
            q = next(q for q in template["questions"] if q.get("name") == dove[1])
            if len(dove) == 3 and dove[2] in CAMPI.values():
                q[dove[2]]  # noqa: B018
                return q, dove[2]
            if len(dove) == 5 and dove[4] == "description":
                chiave, campo = _opzioni(q)
                if chiave != dove[2]:
                    raise KeyError(dove[2])
                return next(o for o in q[chiave] if o.get(campo) == dove[3]), "description"
    except (KeyError, IndexError, TypeError, StopIteration):
        pass
    raise ValueError(t("path not found in the module: {path}", path=dove))


def testo_in(template, dove):
    """The text at the path."""
    cont, k = _nodo(template, list(dove))
    testo = cont[k]
    if not isinstance(testo, str):
        raise ValueError(t("there is no text at the path {path}", path=list(dove)))
    return testo


def applica(template, cambi):
    """A copy of the module with the changes {tuple(path): new text}; ValueError if a path does not exist or is not a
    text (nothing is ever added: an if_true that was not there stays absent)."""
    nuovo = copy.deepcopy(template)
    for dove, testo in cambi.items():
        cont, k = _nodo(nuovo, list(dove))
        if not isinstance(cont[k], str) or not isinstance(testo, str):
            raise ValueError(t("there is no text at the path {path}", path=list(dove)))
        cont[k] = testo
    return nuovo


def _pezzi(testo):
    return re.findall(r"\s+|[^\s]+", testo or "")


def differenze(prima, dopo):
    """[[op, text]] word by word (spaces included): "=" equal, "-" removed, "+" added."""
    a, b = _pezzi(prima), _pezzi(dopo)
    out = []

    def metti(op, testo):
        if not testo:
            return
        if out and out[-1][0] == op:
            out[-1][1] += testo
        else:
            out.append([op, testo])
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            metti("=", "".join(a[i1:i2]))
        else:
            metti("-", "".join(a[i1:i2]))
            metti("+", "".join(b[j1:j2]))
    return out


def _sembra_descrizione(valore):
    """The piece to show if the value of a choice looks like a description (spaces and more than VALORE_LUNGO characters,
    or with "se"/"if" inside), otherwise None."""
    m = re.search(r"\s(se|if|quando|when)\s", valore, re.IGNORECASE)  # it: words of the texts
    if m:
        return valore[:m.end()].rstrip() + "…"
    if len(valore) > VALORE_LUNGO and " " in valore:
        return valore[:VALORE_LUNGO].rstrip() + "…"
    return None


def avvisi(template):
    """Things to fix by hand that the shortening cannot touch (the values never change)."""
    out = []
    for q in template.get("questions") or []:
        nome = q.get("name")
        chiave, campo = _opzioni(q)
        for o in q.get(chiave) or [] if chiave else []:
            v, d = str(o.get(campo) or ""), o.get("description")
            pezzo = _sembra_descrizione(v) if chiave == "choices" else None
            if pezzo:
                out.append(t('{name}: the value "{value}" looks like a description: fix it by hand (it costs tokens at '
                             "every call and the values are not shortened)", name=nome, value=pezzo))
            elif isinstance(d, str) and d.strip().lower() == v.strip().lower():
                out.append(t('{name}: the description of "{value}" repeats the value: you can remove it by hand', name=nome,
                             value=v))
        if q.get("type") == "predicate" and bool(q.get("if_true")) != bool(q.get("if_false")):
            c = "if_true" if q.get("if_true") else "if_false"
            out.append(t('{name}: there is only {field}, the other side starts as "true"/"false"', name=nome, field=c))
    return out
