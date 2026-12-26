"""The answer of the LLM -> a module that the program saves as it is (TemplateStore.validate), with the corrections
that do not change the meaning and a note for each one. Pure functions.

    nome       snake_case (letters, digits, _), at most NOME_MAX characters, different from the modules of the area (_2, _3...)
    input      text; badly written variables ({{ Var Name }}) become snake_case; without any variable {{text}} is added
               at the end (a module without variables always evaluates the same text)
    domande    at most DOMANDE_MAX; tipo among si_no / scelta / livello (also the English names and those of the program);
               unique snake_case names; without text it is removed; a choice with fewer than 2 options or a level question with
               fewer than 2 levels is removed (with the note); at most OPZIONI_MAX options and LIVELLI_MAX levels
    esempio    one value (text) for every variable of the input, empty if missing
Returns (module, example, notes); ValueError if no module is left (no valid question).
in_breve does the opposite: a module of the program in the format of the answer, to ask the LLM to edit it."""
import re
import unicodedata
from lingua import t

__all__ = ["NOME_MAX", "DOMANDE_MAX", "OPZIONI_MAX", "LIVELLI_MAX", "TESTO_MAX", "snake", "unico", "variabili",  # it: names
           "da_risposta", "in_breve"]  # it: names

NOME_MAX, DOMANDE_MAX, OPZIONI_MAX, LIVELLI_MAX = 40, 12, 12, 10
TESTO_MAX = 600  # characters of a question, of a yes/no text or of a description (long texts are paid at every call)
_TIPI = {"si_no": "predicate", "sì_no": "predicate", "si/no": "predicate", "sì/no": "predicate",  # it: words
         "sino": "predicate", "predicate": "predicate", "noul": "predicate", "boolean": "predicate", "bool": "predicate",
         "yes_no": "predicate", "yes/no": "predicate",
         "scelta": "choice", "choice": "choice", "categoria": "choice", "classe": "choice",  # it: words
         "category": "choice", "class": "choice",
         "livello": "score", "livelli": "score", "score": "score", "scala": "score", "punteggio": "score",
         "level": "score", "levels": "score", "scale": "score"}
_VAR_GREZZA = re.compile(r"\{\{([^{}]*)\}\}")
_VAR = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_]*)\}\}")


def snake(testo, massimo=NOME_MAX, vuoto="x"):
    """"Customer's Department!" -> "customer_s_department": without accents, lowercase, only letters, digits and _; it does
    not start with a digit."""
    s = unicodedata.normalize("NFKD", str(testo or "")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    s = re.sub(r"_+", "_", s)[:massimo].strip("_")
    if s and s[0].isdigit():
        s = ("v_" + s)[:massimo]
    return s or vuoto


def unico(nome, presi, massimo=NOME_MAX):
    """The name, or name_2, name_3... if it is already taken (presi: a set, updated)."""
    candidato, i = nome, 2
    while candidato in presi:
        coda = f"_{i}"
        candidato = nome[:massimo - len(coda)] + coda
        i += 1
    presi.add(candidato)
    return candidato


def variabili(testo):
    """The variables of the text, in order, without duplicates."""
    out = []
    for v in _VAR.findall(testo or ""):
        if v not in out:
            out.append(v)
    return out


def _testo(x, massimo=TESTO_MAX):
    s = " ".join(str(x).split()) if isinstance(x, (str, int, float)) and not isinstance(x, bool) else ""
    return s[:massimo].rstrip()


def _primo(d, *chiavi):
    for k in chiavi:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return None


def _input(grezzo, note):
    testo = grezzo if isinstance(grezzo, str) else ""
    rinominate = {}

    def una(m):
        nome = snake(m.group(1), 40, t("text##variable name"))
        if nome != m.group(1).strip():
            rinominate[m.group(1).strip()] = nome
        return "{{" + nome + "}}"
    testo = _VAR_GREZZA.sub(una, testo).strip()
    for prima, dopo in rinominate.items():
        note.append(t('variable "{old}" written as {new}', old=prima, new="{{" + dopo + "}}"))
    if not variabili(testo):
        nuova = "{{" + t("text##variable name") + "}}"
        testo = (testo + "\n" if testo else "") + nuova
        note.append(t("the input had no variables: added {var} at the end (the text to evaluate)", var=nuova))
    return testo, rinominate


def _opzioni(grezze, chiave, note, nome_domanda, massimo):
    out, presi = [], set()
    for o in grezze if isinstance(grezze, list) else []:
        if isinstance(o, dict):
            valore = _primo(o, chiave, "valore", "value", "etichetta", "label", "nome", "name")  # it: stored value
            descrizione = _testo(_primo(o, "descrizione", "description") or "")
        else:
            valore, descrizione = o, ""
        if valore in (None, ""):
            continue
        valore = snake(valore, 60) if chiave == "value" else _testo(valore, 60)
        if not valore or valore in presi:
            continue
        presi.add(valore)
        voce = {chiave: valore}
        if descrizione and descrizione != valore:
            voce["description"] = descrizione
        out.append(voce)
    if len(out) > massimo:
        note.append(t("{name}: kept the first {n} options out of {tot}", name=nome_domanda, n=massimo, tot=len(out)))
        out = out[:massimo]
    return out


def _domanda(g, presi, note):
    """A question in the format of the program, or None (with the note) if it cannot be kept."""
    if not isinstance(g, dict):
        return None
    tipo = _TIPI.get(str(_primo(g, "tipo", "type") or "si_no").strip().lower().replace(" ", "_"))
    testo = _testo(_primo(g, "domanda", "instructions", "testo", "question") or "")  # it: stored value
    nome = unico(snake(_primo(g, "nome", "name") or testo, NOME_MAX, t("question##default name")), presi)
    if not testo:
        note.append(t("question {name} without text: removed", name=nome))
        presi.discard(nome)
        return None
    if tipo is None:
        note.append(t('question {name}: unknown type "{type}", it becomes yes/no', name=nome,
                      type=_primo(g, "tipo", "type")))
        tipo = "predicate"
    q = {"type": tipo, "name": nome, "instructions": testo}
    if tipo == "predicate":
        for chiave, alias in (("if_true", ("se_vero", "if_true", "vero")), ("if_false", ("se_falso", "if_false", "falso"))):
            criterio = _testo(_primo(g, *alias) or "")
            if criterio:
                q[chiave] = criterio
    elif tipo == "choice":
        q["choices"] = _opzioni(_primo(g, "opzioni", "choices", "scelte"), "value", note, nome, OPZIONI_MAX)
        if len(q["choices"]) < 2:
            note.append(t("question {name}: a choice with fewer than 2 options, removed", name=nome))
            presi.discard(nome)
            return None
    else:
        q["levels"] = _opzioni(_primo(g, "livelli", "levels"), "label", note, nome, LIVELLI_MAX)
        if len(q["levels"]) < 2:
            note.append(t("question {name}: a level question with fewer than 2 levels, removed", name=nome))
            presi.discard(nome)
            return None
    return q


def da_risposta(dati, esistenti=()):
    """(module, example, notes) from the JSON answer of the LLM (see the comment of the module)."""
    if not isinstance(dati, dict):
        raise ValueError(t("the answer of the LLM is not a JSON object"))
    note = []
    nuovo_nome = t("new_module##default name")
    nome = unico(snake(_primo(dati, "nome", "name") or nuovo_nome, NOME_MAX, nuovo_nome), set(esistenti))
    if nome != snake(_primo(dati, "nome", "name") or nuovo_nome, NOME_MAX, nuovo_nome):
        note.append(t("name already used in the area: {name}", name=nome))
    testo, rinominate = _input(_primo(dati, "input", "testo_input", "state"), note)  # it: stored value
    grezze = _primo(dati, "domande", "questions") or []  # it: stored value
    grezze = grezze if isinstance(grezze, list) else []
    if len(grezze) > DOMANDE_MAX:
        note.append(t("kept the first {n} questions out of {tot}", n=DOMANDE_MAX, tot=len(grezze)))
        grezze = grezze[:DOMANDE_MAX]
    presi, domande = set(), []
    for g in grezze:
        q = _domanda(g, presi, note)
        if q:
            domande.append(q)
    if not domande:
        raise ValueError(t("no valid question in the answer of the LLM"))
    esempio_grezzo = _primo(dati, "esempio", "example", "esempi") or {}
    if isinstance(esempio_grezzo, list):
        esempio_grezzo = next((e for e in esempio_grezzo if isinstance(e, dict)), {})
    esempio_grezzo = esempio_grezzo if isinstance(esempio_grezzo, dict) else {}
    esempio = {}
    for v in variabili(testo):
        valore = esempio_grezzo.get(v)
        if valore is None:  # written with the previous name (the renamed variable)
            valore = next((esempio_grezzo[k] for k, nuovo in rinominate.items() if nuovo == v and k in esempio_grezzo), None)
        esempio[v] = "" if valore is None else (valore if isinstance(valore, str) else str(valore))[:5000]
    modulo = {"name": nome, "description": _testo(_primo(dati, "descrizione", "description") or "", 200), "model": "",
              "state_format": "text", "input": testo, "questions": domande}
    return modulo, esempio, note


_TIPI_BREVI = {"predicate": "si_no", "choice": "scelta", "score": "livello"}  # it: stored value


def in_breve(modulo, esempio=None):
    """A module of the program in the format the LLM writes (the one of the prompt): for "Edit with the LLM"."""
    domande = []
    for q in modulo.get("questions") or []:
        d = {"nome": q.get("name"), "tipo": _TIPI_BREVI.get(q.get("type"), q.get("type")),
             "domanda": q.get("instructions")}  # it: key
        if q.get("if_true"):
            d["se_vero"] = q["if_true"]
        if q.get("if_false"):
            d["se_falso"] = q["if_false"]
        if q.get("type") == "choice":
            d["opzioni"] = [{"valore": c.get("value"),  # it: key
                             "descrizione": c.get("description") or ""} for c in q.get("choices") or []]
        if q.get("type") == "score":
            d["livelli"] = [{"etichetta": lv.get("label"),
                             "descrizione": lv.get("description") or ""} for lv in q.get("levels") or []]
        domande.append(d)
    out = {"nome": modulo.get("name"), "descrizione": modulo.get("description") or "", "input": modulo.get("input") or "",
           "domande": domande}  # it: key
    if esempio:
        out["esempio"] = esempio
    return out
