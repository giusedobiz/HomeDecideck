"""The examples of the PHP analysis block in the "php" area (the one of the user's PHP modules: if it is not there it is
created): a module that judges a PHP file from the static analysis (summary and flagged lines, not the whole file) and two
flows, with the code pasted in (or from a CSV) and with the code downloaded from an address. New names: the modules and the
flows already in the area are not touched. Written only once by the program (esempi_area.semina, mark "php_audit").

In the flows a CLEAN file does not go to the decision model (no call, no token): the row is saved with the verdict
of the analysis; from REVIEW up the module judges it. Texts and names in English here, translated by lingue/<code>/data."""
import esempi_area
from crea_flusso.bozza import disponi
from lingua import N_

__all__ = ["VERSIONE", "SEME", "semina"]  # and `AREA`, `MODULI`, `FLUSSI`: see __getattr__

VERSIONE, SEME = 1, "php_audit"
_AREA = "php"


def _filo(da, uscita, a, ingresso):
    return {"from": da, "output": uscita, "to": a, "input": ingresso}


_MODULI = [
    {"name": "php_audit_static", "model": "", "state_format": "text",
     "description": "Judges a PHP file from the static analysis (dangerous functions, obfuscation, input, webshell) and "
                    "from the flagged lines only: it reads little, it answers quickly",
     "input": "PHP file: {{file_name}}\nStatic analysis made before you (heuristic, on the tokens):\n{{summary}}\n\n"
              "Flagged lines, with the line number:\n{{excerpt}}",
     "questions": [
         {"type": "predicate", "name": "webshell", "instructions": "Is it a webshell or a backdoor?",
          "if_true": "it runs code or commands received from outside, often hidden or decoded",
          "if_false": "normal application code"},
         {"type": "predicate", "name": "runs_input", "instructions": "Does it run commands or code built with data "
          "of the user (GET, POST, cookies, uploaded files)?"},
         {"type": "predicate", "name": "obfuscated", "instructions": "Does it hide what it does (base64, gzinflate, chr, "
          "encoded strings, function names in variables)?"},
         {"type": "predicate", "name": "false_positive", "instructions": "Are the flagged functions used in a "
          "legitimate and controlled way?", "if_true": "e.g. a plugin that writes its own files or calls a known API",
          "if_false": "used in a dangerous way or without checks"},
         {"type": "score", "name": "risk", "instructions": "How risky is it to keep it on a public server?",
          "levels": [{"label": "low", "description": "no real problem"},
                     {"label": "medium", "description": "to be checked"},
                     {"label": "high", "description": "dangerous"},
                     {"label": "critical", "description": "to be removed at once"}]}]},
]

_ANALISI = {"id": "a1", "type": "php_audit", "title": "analysis", "soglia_review": 15, "soglia_sospetto": 40,
            "contesto": 1, "max_righe": 80, "values": {}}  # it: key
_MODULO = {"id": "m1", "type": "module", "template": "php_audit_static", "model": "", "values": {}}
_SE_DA_RIVEDERE = {"id": "c1", "type": "condition", "op": "ne", "value": "CLEAN"}
_TUTTI = {"id": "o1", "type": "output", "file": "php_audit_static", "format": "csv", "values": {},
          "columns": ["file_name", "verdict", "audit_score", "static_webshell", "lines"]}
_GIUDIZIO = {"id": "o2", "type": "output", "file": "php_audit_judgment", "format": "csv", "values": {},
             "columns": ["file_name", "verdict", "webshell", "runs_input", "risk"]}
_FILI_COMUNI = [
    _filo("a1", "verdetto", "c1", "valore"), _filo("c1", "vero", "m1", "@attiva"),  # it: names of the blocks
    _filo("a1", "riassunto", "m1", "summary"), _filo("a1", "estratto", "m1", "excerpt"),
    _filo("a1", "verdetto", "o1", "verdict"), _filo("a1", "punteggio", "o1", "audit_score"),
    _filo("a1", "webshell", "o1", "static_webshell"), _filo("a1", "righe", "o1", "lines"),  # it: names of the blocks
    _filo("a1", "verdetto", "o2", "verdict"), _filo("m1", "webshell", "o2", "webshell"),
    _filo("m1", "runs_input", "o2", "runs_input"), _filo("m1", "risk", "o2", "risk"),
]


def _flusso(nome, descrizione, ingressi, nodi, fili):
    nodi = [{"id": "start", "type": "start"}] + nodi
    return {"name": nome, "description": descrizione, "inputs": ingressi, "nodes": disponi(nodi, fili), "links": fili}


_FLUSSI = [
    _flusso("php_audit_static",
            "PHP analysis before the decision model: the code (pasted in, or from a CSV with the columns file_name and "
            "code) goes through the static analysis; every file ends up in php_audit_static.csv with its verdict, and only "
            "those to review (REVIEW or SUSPICIOUS) go to the module, which reads the summary and the flagged lines.",
            ["file_name", "code"],
            [_ANALISI, _SE_DA_RIVEDERE, _MODULO, _TUTTI, _GIUDIZIO],
            [_filo("start", "code", "a1", "codice"), _filo("start", "file_name", "a1", "nome"),
             _filo("start", "file_name", "m1", "file_name"), _filo("start", "file_name", "o1", "file_name"),
             _filo("start", "file_name", "o2", "file_name"),
             *_FILI_COMUNI]),
    _flusso("php_audit_static_url",
            "Like php_audit_static, with the code downloaded from an address (for example a raw file on GitHub). Try it "
            "with url = https://raw.githubusercontent.com/php/php-src/master/run-tests.php",
            ["url"],
            [{"id": "h1", "type": "http", "title": "download", "method": "GET", "url": "{{url}}", "params": [],
              "headers": [], "body_type": "json", "body": "", "form": [], "extract": [], "values": {}, "timeout": 30},
             {"id": "c0", "type": "condition", "op": "eq", "value": "sì"},
             _ANALISI, _SE_DA_RIVEDERE, _MODULO, _TUTTI, _GIUDIZIO],
            [_filo("start", "url", "h1", "url"), _filo("h1", "ok", "c0", "valore"),  # it: names of the blocks
             _filo("c0", "vero", "a1", "@attiva"),
             _filo("h1", "risposta", "a1", "codice"), _filo("start", "url", "a1", "nome"),  # it: names of the blocks
             _filo("start", "url", "m1", "file_name"), _filo("start", "url", "o1", "file_name"),
             _filo("start", "url", "o2", "file_name"),
             *_FILI_COMUNI]),
]


def __getattr__(nome):
    return esempi_area.letto(__name__, nome, AREA=_AREA, MODULI=_MODULI, FLUSSI=_FLUSSI)


def semina(areas, log=lambda testo: None):
    """Adds the example module and flows to the "php" area, once per VERSIONE; the id of the area or None."""
    return esempi_area.semina(areas, _AREA, SEME, VERSIONE, _MODULI, _FLUSSI, log,
                              N_("examples of the PHP analysis"), __name__)
