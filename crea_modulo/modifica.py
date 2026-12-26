""""Edit with the LLM": the answer of the LLM on a module that already exists -> the changed module. Unlike bozza.py
(a new module, everything to be tidied up) here the starting point is the previous module and ONLY what the LLM
rewrote changes: the rest stays identical, letter by letter, because other flows and API calls already use those names and
those values (with an LLM that copied the module without touching it, 14 real modules out of 58 changed: "1" -> "v_1",
accents lost in the values, the JSON input -> "{{testo}}", the model removed; with save=True on top of the original).

    stays as it was  format of the input, model, name, and every text, question name, value, label and {{variable}} that
                     the LLM repeats (even without accents or capitals) or forgets to write
    changes          the rewritten texts; questions, options and levels added, removed (with a note) or in another order; only
                     the new names are tidied up as in bozza.py
    is refused       a change to the input of a JSON or conversation module: the LLM sees it as text and cannot rebuild it,
                     it is changed by hand in the editor; an input left without any of its variables
Pure functions. Returns (module, example, notes) like bozza.da_risposta; ValueError with the reason."""
import json

from lingua import N_, t

from .bozza import (DOMANDE_MAX, NOME_MAX, OPZIONI_MAX, TESTO_MAX, _TIPI, _VAR_GREZZA, _domanda, _primo, _testo,
                    snake, unico, variabili)

__all__ = ["da_modifica"]

_FORMATI = {"json": N_("a JSON object"), "messages": N_("a conversation")}
_CRITERI = (("if_true", "se_vero", ("se_vero", "if_true", "vero")),
            ("if_false", "se_falso", ("se_falso", "if_false", "falso")))


def _uguali(a, b):
    return " ".join(str(a).split()) == " ".join(str(b).split())


def _riscritto(nuovo, vecchio, massimo=TESTO_MAX):
    """The text of the LLM, or the previous one (with its line breaks) if it was only copied. A long text is not cut."""
    if vecchio and _uguali(nuovo, vecchio):
        return vecchio
    massimo = max(massimo, len(vecchio or "") + 200)
    if vecchio and "\n" in vecchio:
        return str(nuovo).strip()[:massimo].rstrip()
    return _testo(nuovo, massimo)


def _c_e(d, chiavi):
    return any(k in d for k in chiavi)


def _abbina(grezze, vecchie):
    """[(question written by the LLM, the previous one or None)]: by name, then without accents and capitals, then by text."""
    libere, out = list(vecchie), []
    for prova in (lambda g, q: str(_primo(g, "nome", "name")) == q["name"],
                  lambda g, q: _primo(g, "nome", "name") is not None and snake(_primo(g, "nome",
                                                                                      "name")) == snake(q["name"]),
                  lambda g, q: _primo(g, "nome", "name") is None
                  and _uguali(_primo(g, "domanda", "instructions", "testo", "question") or "",  # it: stored value
                              q["instructions"])):
        for i, g in enumerate(grezze):
            if any(j == i for j, _ in out):
                continue
            q = next((q for q in libere if prova(g, q)), None)
            if q is not None:
                libere.remove(q)
                out.append((i, q))
    prese = dict(out)
    return [(g, prese.get(i)) for i, g in enumerate(grezze)], libere


def _opzioni(grezze, vecchie, chiave, nome, note):
    """The options (or levels) rewritten: the previous ones stay with their exact value, the new ones are tidied up
    only if all of them already were (among "1", "2" a new "3" stays "3")."""
    libere, out, presi = list(vecchie), [], set()
    ordinati = chiave == "value" and all(o[chiave] == snake(o[chiave], 60) for o in vecchie)
    for g in grezze:
        grezzo = _primo(g, chiave, "valore", "value", "etichetta", "label", "nome", "name") if isinstance(g,  # it: stored value
                                                                                                          dict) else g
        if grezzo in (None, ""):
            continue
        valore = str(grezzo).strip()
        prima = next((o for o in libere if o[chiave] == valore), None) or \
            next((o for o in libere if snake(o[chiave], 60) == snake(valore, 60)), None)
        if prima:
            libere.remove(prima)
            voce = dict(prima)
        else:
            variabile = _VAR_GREZZA.fullmatch(valore)  # an option taken from a {{variable}}: it stays a variable
            voce = {chiave: "{{" + snake(variabile.group(1), 40, t("option##default name")) + "}}" if variabile
                    else snake(valore, 60) if ordinati else _testo(valore, 60)}
        if voce[chiave] in presi:
            continue
        presi.add(voce[chiave])
        if isinstance(g, dict) and _c_e(g, ("descrizione", "description")):
            voce["description"] = _riscritto(_primo(g, "descrizione", "description") or "", voce.get("description")) or None
        out.append(voce)
    if len(out) > len(vecchie) + OPZIONI_MAX:  # the cap of a new module applies to the additions, not to the existing ones
        out = out[:len(vecchie) + OPZIONI_MAX]
        note.append(t("{name}: kept the first {n} options", name=nome, n=len(out)))
    tolte = [o[chiave] for o in vecchie if o[chiave] not in {v[chiave] for v in out}]
    if tolte:
        note.append(t("{name}: removed {list}", name=nome, list=", ".join(t('"{value}"', value=v) for v in tolte)))
    return out


def _cambiata(g, prima, note):
    """The previous question with what the LLM rewrote."""
    nome = prima["name"]
    q = json.loads(json.dumps(prima))
    testo = _primo(g, "domanda", "instructions", "testo", "question")  # it: stored value
    if testo is not None:
        q["instructions"] = _riscritto(testo, prima["instructions"])
    scritto = _primo(g, "tipo", "type")
    tipo = prima["type"] if scritto is None else _TIPI.get(str(scritto).strip().lower().replace(" ", "_"))
    if tipo is None:
        raise ValueError(t('question {name}: unknown type "{type}"', name=nome, type=scritto))
    if tipo != prima["type"]:  # another type: the previous options or criteria are no longer valid
        nuova = _domanda({**g, "nome": "x", "domanda": q["instructions"]}, set(), note)  # it: key
        if nuova is None:
            raise ValueError(t('question {name}: it became "{type}" but without at least 2 options', name=nome,
                               type=scritto))
        note.append(t("{name}: type of the question changed", name=nome))
        return {**nuova, "name": nome, "instructions": q["instructions"]}
    if tipo == "predicate":
        for chiave, detto, alias in _CRITERI:
            if _c_e(g, alias):  # written empty = removed; not written = stays (LLMs gladly skip the unchanged fields)
                nuovo = _riscritto(_primo(g, *alias) or "", prima.get(chiave))
                q.pop(chiave, None)
                if nuovo:
                    q[chiave] = nuovo
            elif prima.get(chiave):
                note.append(t('{name}: "{field}" stays as before (the LLM did not rewrite it)', name=nome, field=detto))
        return q
    chiave, campo, alias = ("value", "choices", ("opzioni", "choices", "scelte")) if tipo == "choice" \
        else ("label", "levels", ("livelli", "levels"))
    if _c_e(g, alias):
        grezze = _primo(g, *alias)
        q[campo] = _opzioni(grezze if isinstance(grezze, list) else [], prima.get(campo) or [], chiave, nome, note)
        if len(q[campo]) < 2:
            raise ValueError(t("question {name}: at least 2 options are needed", name=nome) if tipo == "choice"
                             else t("question {name}: at least 2 levels are needed", name=nome))
    return q


def _input(dati, base, note):
    """The previous input, or the text rewritten by the LLM with the previous {{variables}} written the same."""
    vecchio, formato = base.get("input"), base.get("state_format") or "text"
    nuovo = _primo(dati, "input", "testo_input", "state")  # it: stored value
    if nuovo is None:
        return vecchio
    if formato != "text":
        if isinstance(nuovo, str):
            try:
                nuovo = json.loads(nuovo)
            except ValueError:
                pass
        if nuovo != vecchio:
            raise ValueError(t("the input of this module is {kind} and the LLM cannot change it yet: repeat it as it is and "
                               "change only description and questions (the input is changed by hand in the editor)",
                               kind=t(_FORMATI[formato]) if formato in _FORMATI else formato))
        return vecchio
    if not isinstance(nuovo, str):
        raise ValueError(t("the input of this module is a text: rewrite it as text"))
    if nuovo.strip() == str(vecchio or "").strip():
        return vecchio
    note_nomi, prima = [], variabili(vecchio)

    def una(m):
        if m.group(0) in (vecchio or ""):  # written like this before too, variable or not (a text with braces of its own)
            return m.group(0)
        scritto = m.group(1).strip()
        nome = scritto if scritto in prima else snake(scritto, 40, t("text##variable name"))
        if nome != scritto:
            note_nomi.append(t('variable "{old}" written as {new}', old=scritto, new="{{" + nome + "}}"))
        return "{{" + nome + "}}"
    testo = _VAR_GREZZA.sub(una, nuovo).strip()
    note += note_nomi
    perse = [v for v in prima if v not in variabili(testo)]
    if prima and len(perse) == len(prima):
        raise ValueError(t("the input has lost its variables ({list}): keep them",
                           list=", ".join("{{" + v + "}}" for v in perse)))
    if perse:
        note.append(t("variables removed from the input: {list}", list=", ".join(perse)))
    return testo


def da_modifica(dati, base, esistenti=()):
    """(module, example, notes) from the JSON answer of the LLM on the module base (cleaned by the program); esistenti: the
    names of the area without the one of base."""
    if not isinstance(dati, dict):
        raise ValueError(t("the answer of the LLM is not a JSON object"))
    note, nome = [], str(base.get("name") or "")
    scritto = _primo(dati, "nome", "name")
    if scritto is not None and snake(scritto, 64) != snake(nome, 64):
        nome = unico(snake(scritto, NOME_MAX, t("new_module##default name")), set(esistenti))
        note.append(t("name changed: {name}", name=nome))
    vecchie = base.get("questions") or []
    grezze = _primo(dati, "domande", "questions")  # it: stored value
    grezze = [g for g in grezze if isinstance(g, dict)] if isinstance(grezze, list) else []
    if not grezze:
        raise ValueError(t("no valid question in the answer of the LLM"))
    if len(grezze) > len(vecchie) + DOMANDE_MAX:
        grezze = grezze[:len(vecchie) + DOMANDE_MAX]
        note.append(t("kept the first {n} questions", n=len(grezze)))
    coppie, tolte = _abbina(grezze, vecchie)
    presi, domande = {q["name"] for _, q in coppie if q}, []
    for g, prima in coppie:
        q = _cambiata(g, prima, note) if prima else _domanda(g, presi, note)
        if q:
            domande.append(q)
    if tolte:
        note.append(t("questions removed: {list}", list=", ".join(q["name"] for q in tolte)))
    if not domande:
        raise ValueError(t("no valid question in the answer of the LLM"))
    descrizione = base.get("description") or ""
    if _c_e(dati, ("descrizione", "description")):
        descrizione = _riscritto(_primo(dati, "descrizione", "description") or "", descrizione, 200)
    modulo = {"name": nome, "description": descrizione, "model": base.get("model") or "",
              "state_format": base.get("state_format") or "text", "input": _input(dati, base, note), "questions": domande}
    grezzo = _primo(dati, "esempio", "example", "esempi")
    grezzo = next((e for e in grezzo if isinstance(e, dict)), {}) if isinstance(grezzo, list) else grezzo
    grezzo = grezzo if isinstance(grezzo, dict) else {}
    esempio = {}
    for v in variabili(json.dumps([modulo["input"], domande], ensure_ascii=False)):
        x = grezzo.get(v)
        esempio[v] = "" if x is None else (x if isinstance(x, str) else str(x))[:5000]
    return modulo, esempio, note
