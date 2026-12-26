"""The prompt that creates the modules, as a flow of the System 🔒 area written by the program (like those of the shorter
prompt): it can be seen, run and copied from the page, not edited. It is the SOURCE of the prompt: the program reads system,
prompt, max_tokens and temperature of the LLM block; if the flow is missing or broken it uses the copy written here. A
new version of the program rewrites the flow (da_scrivere). In the text the variables are called "in double braces"
without writing them: the LLM block would take the ones written as an example as its own too.

The rules of the prompt come from what we measured on decision models (System One): they do not see the name of the
question (the text must stand on its own), one thing per question, options that cover all the cases without
overlapping, levels from the lowest to the highest, short texts (in the cloud every character is paid at every call)."""
import json
import re

from accorcia.prompt import Tradotti
from lingua import N_, t

__all__ = ["VERSIONE_CREA", "FLUSSO_CREA", "FLUSSI_CREA", "nodo_crea", "da_scrivere_crea"]  # it: names

VERSIONE_CREA = 1
FLUSSO_CREA = "crea_modulo"  # it: stored value
_VAR = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")

SYSTEM = N_("You design modules for a decision model (System One). The decision model reads a text and answers questions: "
            "yes/no (a probability), a choice among options, or a level on a scale. It does not write text and does not see "
            "the names of the questions. Reply only with a valid JSON object, without comments and without text before or "
            "after.")

PROMPT = N_("""What the module must do (request of the user):
{{descrizione}}

An example of the input the module will read (it can be missing):
{{esempio}}

Names of the modules that already exist in this area (not to be used again): {{esistenti}}

Design the best module for this request. The keys of the JSON and the values of "tipo" stay in Italian, as written here.
- "nome" (name): in snake_case, short and clear (at most 40 characters).
- "descrizione" (description): one sentence on what it does.
- "input": the text the decision model reads. The parts that change at every evaluation are variables written in
  double braces, with names in snake_case (for example the label "Customer message:" followed by the variable
  message in double braces). Few variables, only the ones needed. No instructions in the input: only the
  labels of the data.
- "domande" (questions): from 1 to 12. Each one with:
  - "nome": snake_case, different from the others;
  - "tipo" (type): "si_no" (yes/no), "scelta" (choice) or "livello" (level);
  - "domanda" (question): short and clear on its own (the decision model does not see the name), one thing per question;
  - for "si_no", if they help in doubtful cases, "se_vero" and "se_falso": when the answer is yes and when no;
  - for "scelta": "opzioni", from 2 to 8, each one {"valore": snake_case, "descrizione": short}; they must cover all the
    cases without overlapping (add "other" if needed);
  - for "livello": "livelli", from 2 to 5, each one {"etichetta": short, "descrizione": short}, from the lowest to the highest.
- "esempio" (example): a realistic value for every variable of the input, to try the module at once.

Rules:
1. Write in the same language as the request (English if in doubt).
2. Short and precise texts: every word is paid at every evaluation. No meta-instructions ("answer yes or no").
3. Use "si_no" when the answer is binary, "scelta" when the classes exclude each other, "livello" for intensity,
   urgency, severity or quality.
4. Negations only if needed, and written clearly. No question that repeats another one.
5. If the request names precise things (keywords, codes, function names, thresholds), write them the same.
{{correzione}}
Reply like this: {"nome": "...", "descrizione": "...", "input": "...", "domande": [{"nome": "...", "tipo": "si_no", "domanda": "..."}], "esempio": {"variable": "value"}}""")


def _flusso():
    ingressi = ("descrizione", "esempio", "esistenti", "correzione")
    nodi = [{"id": "start", "type": "start", "x": 40.0, "y": 80.0},
            {"id": "g1", "type": "llm", "x": 380.0, "y": 80.0, "title": t("design of the module"), "model": "",
             "system": t(SYSTEM), "prompt": t(PROMPT), "max_tokens": 4000, "temperature": 0.3, "reasoning": False,
             "values": {}}]
    return {"name": FLUSSO_CREA,
            "description": t("Create module with the LLM (version {v}): the program uses it to have the local LLM design a "
                             "module from the description written in the Modules tab (name, input, questions, options and "
                             "example, in JSON).", v=VERSIONE_CREA),
            "inputs": list(ingressi), "nodes": nodi,
            "links": [{"from": "start", "output": v, "to": "g1", "input": v} for v in ingressi]}


FLUSSI_CREA = Tradotti({FLUSSO_CREA: _flusso})


def _nodo(flusso):
    for n in (flusso or {}).get("nodes") or [] if isinstance(flusso, dict) else []:
        if isinstance(n, dict) and n.get("type") == "llm" and str(n.get("prompt") or "").strip():
            return n
    return None


def nodo_crea(flusso):
    """(LLM block, "system" | "codice"): the one of the flow saved in System if it has all the variables it needs,
    otherwise the copy in the code."""
    n = _nodo(flusso)
    if n:
        presenti = set(_VAR.findall(str(n.get("system") or "") + "\n" + str(n.get("prompt") or "")))
        if set(FLUSSI_CREA[FLUSSO_CREA]["inputs"]) <= presenti:
            return n, "system"
    return _nodo(FLUSSI_CREA[FLUSSO_CREA]), "codice"


def _essenza(flusso):
    if not isinstance(flusso, dict):
        return None
    nodi = [{k: n.get(k) for k in ("id", "type", "title", "model", "system", "prompt", "max_tokens", "temperature",
                                    "reasoning")} for n in flusso.get("nodes") or [] if isinstance(n, dict)]
    return json.dumps([flusso.get("description"), flusso.get("inputs"), nodi, flusso.get("links")], sort_keys=True,
                      ensure_ascii=False)


def da_scrivere_crea(salvato):
    """The flow of the program must be written (again) in System: it is missing or differs from the one of this version."""
    return _essenza(salvato) != _essenza(FLUSSI_CREA[FLUSSO_CREA])
