"""The prompt that creates the flows, as a flow of the System 🔒 area written by the program (like the one of Create
module): it can be seen and copied from the page, not edited, and it is the SOURCE of the prompt (if it is missing or broken
the copy written here is used; a new version of the program rewrites it). No variables written as an example in the text: the
LLM block would take them as its own.

The catalog of the blocks (catalogo.py), the modules and the flows of the area (contesto.py) arrive as values of the
variables: they change with the program and with the area, the prompt does not. The LLM replies with one action at a time:
crea_moduli (the program creates them with Create module and tells it names, variables and outputs) or flusso (the program
checks it and sends it back the errors until it is right)."""
import re

from accorcia.prompt import Tradotti
from crea_modulo.prompt import _essenza, _nodo
from lingua import N_, t

__all__ = ["VERSIONE_FLUSSO", "FLUSSO_FLUSSO", "FLUSSI_FLUSSO", "INGRESSI", "nodo_flusso", "da_scrivere_flusso"]  # it: names

VERSIONE_FLUSSO = 1
FLUSSO_FLUSSO = "crea_flusso"  # it: stored value
_VAR = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
INGRESSI = ("richiesta", "esempio", "blocchi", "moduli", "flussi", "storia")  # it: stored value

SYSTEM = N_("You design flows for HomeDecideck: blocks connected by wires, as in n8n, that use decision models, LLMs and "
            "web services. You only know the blocks of the catalog and the listed modules. Reply only with a valid JSON "
            "object, without comments and without text before or after.")

PROMPT = N_("""What the flow must do (request of the user):
{{richiesta}}

An example of the data the flow will receive (it can be missing):
{{esempio}}

{{blocchi}}

Modules that are in this area:
{{moduli}}

Flows saved in this area:
{{flussi}}

What has happened so far:
{{storia}}

Reply with ONE of these two actions. The keys of the JSON stay in Italian, as written here.

A. If modules are needed that are not there (a module asks yes/no, choice or level questions about a text):
{"azione": "crea_moduli", "moduli": [{"descrizione": "what it must understand, with the questions and the options", "esempio": "an example text"}]}
At most 4 modules. The program creates them and tells you names, variables and outputs: then write the flow with those.

B. The flow (nome = name, descrizione = description, ingressi = inputs, blocchi = blocks, fili = wires, esempio = example):
{"azione": "flusso", "nome": "snake_case", "descrizione": "one sentence", "ingressi": ["email"], "blocchi": [{"id": "classify", "tipo": "module", "template": "sort_email"}, {"id": "if_refund", "tipo": "condition", "op": "gte", "value": 0.5}, {"id": "reply", "tipo": "llm", "prompt": "..."}], "fili": ["start.email -> classify.email", "classify.refund -> if_refund.valore", "if_refund.vero -> reply.@attiva"], "esempio": {"email": "a realistic value for every input"}}

Rules:
1. Write in the same language as the request (English if in doubt).
2. Use only the types and the fields of the catalog, and the modules with their exact names, variables and outputs. The
   inputs and the outputs of the blocks keep their Italian names (valore, testo, vero, @attiva...).
3. Every id in snake_case and different from the others; start is already there, do not put it among the blocks.
4. The simplest flow that does everything the request asks for: no blocks that are not needed.
5. If the story lists errors, correct them all and reply again with the whole flow.""")


def _flusso():
    nodi = [{"id": "start", "type": "start", "x": 40.0, "y": 80.0},
            {"id": "g1", "type": "llm", "x": 380.0, "y": 80.0, "title": t("design of the flow"), "model": "",
             "system": t(SYSTEM), "prompt": t(PROMPT), "max_tokens": 8000, "temperature": 0.2, "reasoning": False,
             "values": {}}]
    return {"name": FLUSSO_FLUSSO,
            "description": t("Create flow with the LLM (version {v}): the program uses it to have the local LLM design a "
                             "flow from the description written in the Flows tab (blocks, wires and modules to "
                             "create, in JSON).",
                             v=VERSIONE_FLUSSO),
            "inputs": list(INGRESSI), "nodes": nodi,
            "links": [{"from": "start", "output": v, "to": "g1", "input": v} for v in INGRESSI]}


FLUSSI_FLUSSO = Tradotti({FLUSSO_FLUSSO: _flusso})


def nodo_flusso(flusso):
    """(LLM block, "system" | "codice"): the one of the flow saved in System if it has all the variables it needs,
    otherwise the copy in the code."""
    n = _nodo(flusso)
    if n:
        presenti = set(_VAR.findall(str(n.get("system") or "") + "\n" + str(n.get("prompt") or "")))
        if set(INGRESSI) <= presenti:
            return n, "system"
    return _nodo(FLUSSI_FLUSSO[FLUSSO_FLUSSO]), "codice"


def da_scrivere_flusso(salvato):
    """The flow of the program must be written (again) in System: it is missing or differs from the one of this version."""
    return _essenza(salvato) != _essenza(FLUSSI_FLUSSO[FLUSSO_FLUSSO])
