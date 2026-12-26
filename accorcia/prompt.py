"""The prompts of the LLM, as flows of the System 🔒 area written by the program (like the "taratura" module): they can be
seen, run and copied from the page, not edited.
    accorcia_prompt  the three shorter rewrites (leggera, media, forte) of every text, in JSON
    esempi_prova     the examples for the check (every answer at least once, almost identical pairs at the borders)
They are the SOURCE of the prompts: the program reads from there system, prompt, max_tokens and temperature of the LLM
block; if the flow is missing or broken (without the variables it needs) it uses the copy written here. A new version of
the program rewrites its flows (da_scrivere). The model of the block is empty: llm.scegli chooses it, reasoning is off.
In the texts the variables are called "in double braces" without writing them: the LLM block would take the ones written
as an example as its own variables too. Prompts, descriptions and titles are in the language of the program; the names of
the flows, of their inputs and of the JSON keys never change."""
import json
import re
from collections.abc import Mapping

from lingua import N_, t

__all__ = ["VERSIONE", "FLUSSO_ACCORCIA", "FLUSSO_ESEMPI", "FLUSSI", "Tradotti", "nodo_llm", "nodo_per",  # it: names
           "da_scrivere", "richiesta", "leggi_json", "leggi_tagliato"]

VERSIONE = 2  # 2 (Oct 27): code names written the same and same language as the text, rules 2 and 7
FLUSSO_ACCORCIA, FLUSSO_ESEMPI = "accorcia_prompt", "esempi_prova"
_VAR = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")

SYSTEM_ACCORCIA = N_("You shorten the texts of the modules of a decision model without changing their meaning. The decision "
                     "model reads the instructions literally and does not see the names of the questions. Reply only with a "
                     "valid JSON object, without comments and without text before or after.")
PROMPT_ACCORCIA = N_("""Module (the questions are d1, d2...; the type of answer is already set by the module). Keys:
descrizione = description, formato = format, domande = questions, tipo = type, scelte = choices, livelli = levels:
{{modulo}}

Texts to shorten (parte = which text it is, testo = the text):
{{elementi}}

For every text write three shorter versions with the same meaning:
- "leggera" (light): remove only useless words (about a fifth less);
- "media" (medium): about 40% less;
- "forte" (strong): the minimum that stays clear on its own (about 60% less).

Rules:
1. Keep every negation (not, never, no, without, except, nor...) and every quantifier (only, at least, all, every...).
2. Keep numbers, variables in double braces, texts between backticks or quotes, the values or the labels of the
   choices quoted in the text and every code name (functions, variables with $, constants like CURLOPT_URL,
   Class::method, object->field, addresses like php://input), written the same: removing a name changes what is looked for.
3. Never change the meaning of yes and no, the scope or the strength of a rule.
4. Remove the meta-instructions ("answer yes or no", "choose among...", "True if" at the beginning): the type of answer
   is already given.
5. Remove the duplicates: what a yes/no criterion or a description repeats of the instructions of the same question.
6. Every text must stay clear on its own, without the name of the question.
7. Write in the SAME language as the original text (a text in Italian stays in Italian). Positive sentences when the
   meaning does not change.
8. If a text cannot be shortened, repeat it as it is.

{{riscontro}}

Reply like this: {"e1": {"leggera": "...", "media": "...", "forte": "..."}, "e2": {...}}""")

SYSTEM_ESEMPI = N_("You write realistic test texts to put a decision model to the test. Reply only with a valid JSON object.")
PROMPT_ESEMPI = N_("""Module to put to the test (input with the variables in double braces, questions with the possible answers).
Keys: descrizione = description, formato = format, variabili = variables, domande = questions, tipo = type, istruzioni =
instructions, risposte = answers, valore = value:
{{modulo}}

Write {{quanti}} examples, that is values for all the variables, so that:
- every possible answer of every question (yes and no, every choice, every level) comes out at least once;
- for every question there is at least one pair of almost identical texts that fall on the two sides of the border
  between two answers;
- length, style and cases are varied, as in real use; same language as the module; no real personal data.
{{mancanti}}

Reply like this: {"esempi": [{"variabili": {"variable_name": "value"}, "scopo": "which answer it is meant to bring out"}]}""")


class Tradotti(Mapping):
    """{name: flow} in the language of the program: every flow is built when it is read, because at import the language is
    not known yet. fai: {name: function without arguments -> flow}."""

    def __init__(self, fai):
        self._fai = fai

    def __getitem__(self, nome):
        return self._fai[nome]()

    def __iter__(self):
        return iter(self._fai)

    def __len__(self):
        return len(self._fai)


def _flusso(nome, descrizione, ingressi, titolo, system, prompt, max_tokens, temperature):
    """A flow in the form saved by FlowStore.validate: input, one LLM block, one wire for every variable."""
    nodi = [{"id": "start", "type": "start", "x": 40.0, "y": 80.0},
            {"id": "g1", "type": "llm", "x": 380.0, "y": 80.0, "title": titolo, "model": "", "system": system,
             "prompt": prompt, "max_tokens": max_tokens, "temperature": temperature, "reasoning": False, "values": {}}]
    fili = [{"from": "start", "output": v, "to": "g1", "input": v} for v in ingressi]
    return {"name": nome, "description": descrizione, "inputs": list(ingressi), "nodes": nodi, "links": fili}


FLUSSI = Tradotti({
    FLUSSO_ACCORCIA: lambda: _flusso(
        FLUSSO_ACCORCIA,
        t("Shorter prompt (version {v}): the program uses it to have the LLM write three shorter versions (leggera, media, "
          "forte: light, medium, strong) of text, instructions and descriptions of a module. To try it, paste a JSON like "
          'the one of the program in "modulo" and "elementi".', v=VERSIONE),
        ("modulo", "elementi", "riscontro"), t("shorter rewrites"), t(SYSTEM_ACCORCIA), t(PROMPT_ACCORCIA),  # it: stored value
        4000, 0.3),
    FLUSSO_ESEMPI: lambda: _flusso(
        FLUSSO_ESEMPI,
        t("Test examples (version {v}): the program uses it to have the LLM write the examples on which it checks that the "
          "shortened module gives the same answers (every answer at least once, almost identical pairs).", v=VERSIONE),
        ("modulo", "quanti", "mancanti"), t("test examples"), t(SYSTEM_ESEMPI), t(PROMPT_ESEMPI), 6000, 0.8),  # it: stored value
})


def nodo_llm(flusso):
    """The first LLM block with a prompt, or None."""
    for n in (flusso or {}).get("nodes") or [] if isinstance(flusso, dict) else []:
        if isinstance(n, dict) and n.get("type") == "llm" and str(n.get("prompt") or "").strip():
            return n
    return None


def nodo_per(flusso, nome):
    """(LLM block, "system" | "codice"): the one of the flow saved in System if it has all the variables it needs,
    otherwise the copy in the code."""
    n = nodo_llm(flusso)
    if n:
        presenti = set(_VAR.findall(str(n.get("system") or "") + "\n" + str(n.get("prompt") or "")))
        if set(FLUSSI[nome]["inputs"]) <= presenti:
            return n, "system"
    return nodo_llm(FLUSSI[nome]), "codice"


def _essenza(flusso):
    if not isinstance(flusso, dict):
        return None
    nodi = [{k: n.get(k) for k in ("id", "type", "title", "model", "system", "prompt", "max_tokens", "temperature",
                                    "reasoning")} for n in flusso.get("nodes") or [] if isinstance(n, dict)]
    return json.dumps([flusso.get("description"), flusso.get("inputs"), nodi, flusso.get("links")], sort_keys=True,
                      ensure_ascii=False)


def da_scrivere(salvato, nome):
    """The flow of the program must be written (again) in System: it is missing or differs from the one of this version."""
    return _essenza(salvato) != _essenza(FLUSSI[nome])


def richiesta(nodo, valori, modello, costruisci, max_tokens=None, temperatura=None):
    """The chat request of the LLM block with the variables replaced (costruisci = llm_build of the program): the
    model is the chosen one, reasoning is always off."""
    n = {**nodo, "model": modello, "reasoning": False}
    if max_tokens:
        n["max_tokens"] = int(max_tokens)
    if temperatura is not None:
        n["temperature"] = temperatura
    return costruisci(n, valori)


def _chiusa(testo, inizio):
    """The index of the brace that closes the one at inizio (JSON strings included), or None."""
    livello, in_stringa, escape = 0, False, False
    for i in range(inizio, len(testo)):
        c = testo[i]
        if in_stringa:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                in_stringa = False
        elif c == '"':
            in_stringa = True
        elif c == "{":
            livello += 1
        elif c == "}":
            livello -= 1
            if livello == 0:
                return i
    return None


def _senza_recinti(testo):
    return re.sub(r"```(?:json)?", "", testo or "", flags=re.IGNORECASE)


def leggi_json(testo):
    """The first JSON object of the answer (also inside ```json ... ``` or with text around it), or None. Only the
    object that starts from a first-level "{" counts: if it does not close (answer cut by max_tokens) it is None, never an
    inner object; if it closes but is not JSON (text with braces) the "{" after its end is tried. A single pass
    over the text (the answers can be up to LLM_TEXT_MAX characters)."""
    pulito = _senza_recinti(testo)
    inizio = pulito.find("{")
    while inizio >= 0:
        fine = _chiusa(pulito, inizio)
        if fine is None:
            return None
        try:
            dati = json.loads(pulito[inizio:fine + 1])
        except ValueError:
            dati = None
        if isinstance(dati, dict):
            return dati
        inizio = pulito.find("{", fine + 1)
    return None


def leggi_tagliato(testo):
    """The cut answer (the first object does not close) closed after the last whole value: {"esempi": [{...},
    {...}, {...cut -> {"esempi": [{...}, {...}]}, {"e1": {...}, "e2": {...cut -> {"e1": {...}}. None if the
    answer is not cut or if nothing is whole. A single pass."""
    pulito = _senza_recinti(testo)
    inizio = pulito.find("{")
    if inizio < 0:
        return None
    pila, in_stringa, escape, ultimo = [], False, False, None
    for i in range(inizio, len(pulito)):
        c = pulito[i]
        if in_stringa:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                in_stringa = False
        elif c == '"':
            in_stringa = True
        elif c in "{[":
            pila.append(c)
        elif c in "}]":
            if not pila or pila.pop() != ("{" if c == "}" else "["):
                return None  # wrong braces: it is not JSON
            if not pila:
                return None  # closed: it is not cut (leggi_json reads it)
            ultimo = (i + 1, "".join("}" if p == "{" else "]" for p in reversed(pila)))
    if ultimo is None:
        return None
    try:
        dati = json.loads(pulito[inizio:ultimo[0]] + ultimo[1])
    except ValueError:
        return None
    return dati if isinstance(dati, dict) else None
