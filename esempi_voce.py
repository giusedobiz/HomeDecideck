"""The examples of the Speech and Call blocks (Voxtral Realtime) in the "Speech" area: a module that understands what
a spoken sentence asks for, four Speech flows, from the simplest one (dictation into a CSV) to voice commands sentence by
sentence while you speak (a body flow run at every sentence, like the frames of the Video), and two calls in a loop (an LLM
that replies with the history of the conversation; a switchboard made with the module, Transform and a CSV per turn) and
three combinations with many blocks: a voice calculator (Transform, Switch, four Calculate, Merge), the sentences
sorted by the module into different CSVs with an LLM for the questions, the sentences as a real JSON list sent to a service.
New names: the ones already in the area are not touched. Written once per VERSIONE by the program
(esempi_area.semina, mark "voce"), when speech is allowed. Texts and names in English here, translated by lingue/<code>/data;
frase, numero and storia are the names the two blocks give to what they pass to their body flow."""
import esempi_area
from crea_flusso.bozza import disponi
from lingua import N_

__all__ = ["VERSIONE", "SEME", "semina"]  # and `AREA`, `MODULI`, `FLUSSI`: see __getattr__

VERSIONE, SEME = 3, "voce"  # 2: the calls; 3: the combinations with many blocks
_AREA = "Speech"


def _filo(da, uscita, a, ingresso):
    return {"from": da, "output": uscita, "to": a, "input": ingresso}


def _voce(**campi):
    return {"id": "v1", "type": "voce", "title": "speech", "silenzio_s": 3, "durata_max": 120, "inputs": [],
            "body_flow": "", "body_output": "", "values": {}, **campi}


_MODULI = [
    {"name": "voice_command", "model": "", "state_format": "text",
     "description": "Understands what a spoken sentence asks for: a reminder, a question, a note or something else, "
                    "and whether it is urgent",
     "input": "Spoken sentence (transcribed, it can have small mistakes): {{sentence}}",
     "questions": [
         {"type": "choice", "name": "action", "instructions": "What does the sentence ask for?",
          "choices": [{"value": "reminder", "description": "to remember something later"},
                      {"value": "question", "description": "a question that wants an answer"},
                      {"value": "note", "description": "a piece of information to write down"},
                      {"value": "other", "description": "none of these"}]},
         {"type": "predicate", "name": "urgent", "instructions": "Is it urgent (today, at once, now)?"}]},
]


def _flusso(nome, descrizione, ingressi, nodi, fili):
    nodi = [{"id": "start", "type": "start"}] + nodi
    return {"name": nome, "description": descrizione, "inputs": ingressi, "nodes": disponi(nodi, fili), "links": fili}


_FLUSSI = [
    _flusso("speech_dictation",
            "The simplest one: press Talk in Run (Microphone section) and dictate; after 3 seconds of silence (or with "
            "Stop) the text, the sentences and the duration go to speech_dictation.csv.",
            [], [_voce(), {"id": "o1", "type": "output", "file": "speech_dictation", "format": "csv", "values": {},
                           "columns": ["spoken_text", "sentences", "duration"]}],
            [_filo("v1", "testo", "o1", "spoken_text"), _filo("v1", "n_frasi", "o1", "sentences"),  # it: names of the blocks
             _filo("v1", "durata", "o1", "duration")]),
    _flusso("speech_summary",
            "Speak for a minute: at the end an LLM sums up what you said in three points. Text and summary in "
            "speech_summary.csv.",
            [], [_voce(durata_max=300),
                 {"id": "g1", "type": "llm", "title": "summary", "model": "", "system": "", "max_tokens": 300,
                  "temperature": 0.3, "reasoning": False, "values": {},
                  "prompt": "Sum up in three short points what I said (text transcribed from speech):\n{{spoken_text}}"},
                 {"id": "o1", "type": "output", "file": "speech_summary", "format": "csv", "values": {},
                  "columns": ["spoken_text", "summary"]}],
            [_filo("v1", "testo", "g1", "spoken_text"), _filo("v1", "testo", "o1", "spoken_text"),  # it: names of the blocks
             _filo("g1", "testo", "o1", "summary")]),  # it: names of the blocks
    # the body: run at every sentence while you speak
    _flusso("speech_command_sentence",
            "The body of speech_commands: a sentence (with its number) goes to the module voice_command and the decision to "
            "speech_commands.csv, one row per sentence. You can try it on its own by writing a sentence.",
            ["frase", "numero"],  # it: stored value
            [{"id": "m1", "type": "module", "template": "voice_command", "model": "", "values": {}},
             {"id": "o1", "type": "output", "file": "speech_commands", "format": "csv", "values": {},
              "columns": ["number", "sentence", "action", "urgent"]}],
            [_filo("start", "frase", "m1", "sentence"), _filo("start", "numero", "o1", "number"),  # it: names of the blocks
             _filo("start", "frase", "o1", "sentence"), _filo("m1", "action", "o1", "action"),
             _filo("m1", "urgent", "o1", "urgent")]),
    _flusso("speech_commands",
            "Voice commands in real time: while you speak every complete sentence runs speech_command_sentence (the module "
            "decides whether it is a reminder, a question or a note and whether it is urgent) without waiting for the end. "
            "The decisions one per row in speech_commands.csv, the whole text in speech_commands_text.csv.",
            [], [_voce(body_flow="speech_command_sentence", body_output="m1.action", durata_max=300),
                 {"id": "o1", "type": "output", "file": "speech_commands_text", "format": "csv", "values": {},
                  "columns": ["spoken_text", "actions"]}],
            [_filo("v1", "testo", "o1", "spoken_text"), _filo("v1", "risultati", "o1", "actions")]),  # it: names of the blocks
    _flusso("speech_file",
            "An audio or video file (in the assets folder, e.g. audio/riunione.mp3, or an https address) transcribed "
            "in full; the text in speech_file.csv.",
            ["audio"], [_voce(), {"id": "o1", "type": "output", "file": "speech_file", "format": "csv", "values": {},
                                  "columns": ["spoken_text", "duration"]}],
            [_filo("start", "audio", "v1", "audio"), _filo("v1", "testo", "o1", "spoken_text"),  # it: names of the blocks
             _filo("v1", "durata", "o1", "duration")]),
]


def _chiamata(**campi):
    return {"id": "c1", "type": "chiamata", "title": "call", "pausa_s": 1.2, "silenzio_s": 60, "durata_max": 600,
            "saluto": "", "parole_fine": "hang up, end call, end the call", "inputs": [], "body_flow": "",
            "body_output": "", "values": {}, **campi}


_FLUSSI += [
    # the bodies: they reply to a turn
    _flusso("call_llm_reply",
            "The body of call_assistant: an LLM replies to a spoken sentence, briefly and as in speech, taking the history "
            "of the conversation into account. You can try it on its own by writing frase and storia.",
            ["frase", "storia"],  # `numero` arrives but it is not needed
            [{"id": "g1", "type": "llm", "title": "reply", "model": "", "max_tokens": 200, "temperature": 0.5,
              "reasoning": False, "values": {},
              "system": "You are an assistant on the phone. Reply in English, in one or two short, natural sentences to "
                        "say aloud: no lists, no symbols, no markdown.",
              "prompt": "Conversation so far:\n{{history}}\n\nThe user has just said: {{sentence}}\nReply."}],
            [_filo("start", "storia", "g1", "history"), _filo("start", "frase", "g1", "sentence")]),
    _flusso("call_router",
            "The body of call_switchboard: the module voice_command understands what the turn asks for, Transform chooses "
            "the sentence to reply with and the turn ends up in call_switchboard.csv. You can try it on its own.",
            ["frase", "numero"],  # it: stored value
            [{"id": "m1", "type": "module", "template": "voice_command", "model": "", "values": {}},
             {"id": "t1", "type": "transform", "title": "reply", "op": "map", "pattern": "", "regex": False,
              "ignore_case": True, "replacement": "", "length": 200, "fallback": "empty", "values": {},
              "table": [["reminder", "All right, I'll write it down and remind you."],
                        ["question", "Good question: I'll pass it on to a colleague who will call you back."],
                        ["note", "Noted."],
                        ["other", "I didn't get that, can you say it again?"]]},
             {"id": "o1", "type": "output", "file": "call_switchboard", "format": "csv", "values": {},
              "columns": ["number", "sentence", "action", "urgent", "reply"]}],
            [_filo("start", "frase", "m1", "sentence"), _filo("m1", "action", "t1", "testo"),  # it: names of the blocks
             _filo("start", "numero", "o1", "number"), _filo("start", "frase", "o1", "sentence"),  # it: names of the blocks
             _filo("m1", "action", "o1", "action"), _filo("m1", "urgent", "o1", "urgent"),
             _filo("t1", "testo", "o1", "reply")]),  # it: names of the blocks
    _flusso("call_assistant",
            "A phone call with an LLM: in Run press Call (Microphone section) and speak; at every pause "
            'call_llm_reply replies and the reply is read aloud. Hang up or say "end call". The '
            "whole conversation in call_assistant.csv.",
            [], [_chiamata(saluto="Hi, I'm the assistant. Go ahead.", body_flow="call_llm_reply",
                           body_output="g1.testo"),  # it: stored value
                 {"id": "o1", "type": "output", "file": "call_assistant", "format": "csv", "values": {},
                  "columns": ["transcript", "turns", "duration"]}],
            [_filo("c1", "trascrizione", "o1", "transcript"), _filo("c1", "n_turni", "o1", "turns"),
             _filo("c1", "durata", "o1", "duration")]),
    _flusso("call_switchboard",
            "A switchboard without a generative LLM: at every turn the module voice_command decides (reminder, question, "
            "note, urgent) and the reply is a ready-made sentence (call_router). One row per turn in "
            "call_switchboard.csv; how many requests and the reason of the end in call_switchboard_end.csv.",
            [], [_chiamata(saluto="Switchboard, good morning. How can I help you?", body_flow="call_router",
                           body_output="t1.testo"),  # it: stored value
                 {"id": "o1", "type": "output", "file": "call_switchboard_end", "format": "csv", "values": {},
                  "columns": ["turns", "reason"]}],
            [_filo("c1", "n_turni", "o1", "turns"), _filo("c1", "motivo", "o1", "reason")]),
]


def _trasforma(id_, titolo, op, **campi):
    return {"id": id_, "type": "transform", "title": titolo, "op": op, "pattern": "", "regex": False, "ignore_case": True,
            "replacement": "", "length": 200, "fallback": "empty", "table": [], "values": {}, **campi}


def _calcola(id_, operazione, formula):
    return {"id": id_, "type": "calc", "title": operazione, "inputs": ["a", "b"], "formula": formula, "values": {}}


_NUMERO = r"(\d+(?:[.,]\d+)?)"
_OPERAZIONI = [("sum", "a + b"), ("difference", "a - b"), ("product", "a * b"), ("division", "a / b")]
_FLUSSI += [
    # the calculator: the body takes two numbers and an operation from a sentence and replies "That makes ..."
    _flusso("call_calculation",
            "The body of call_calculator, without an LLM: Transform extracts the first and the last number and the "
            "operation (plus, minus, times, divided by, also + - x /), Switch chooses the branch, one of the four "
            'Calculate does the sum, Merge brings the branches together and writes "That makes ..."; without numbers or an '
            'operation it replies with how to use it. You can try it on its own by writing a sentence, e.g. "what is 12 '
            'times 3".',
            ["frase"],
            [_trasforma("n1", "first number", "extract", pattern=_NUMERO, regex=True),
             _trasforma("n2", "last number", "extract", pattern=_NUMERO + r"\D*$", regex=True),
             _trasforma("op", "operation", "extract", regex=True,
                        pattern=r"(plus|add|minus|times|divided|(?<![a-z])x(?![a-z])|[-+×*/:])"),
             _trasforma("op_name", "name of the operation", "map",
                        table=[["plus", "sum"], ["add", "sum"], ["+", "sum"], ["minus", "difference"],
                               ["-", "difference"], ["times", "product"], ["x", "product"], ["×", "product"],
                               ["*", "product"], ["divided", "division"], ["/", "division"], [":", "division"]]),
             {"id": "s1", "type": "switch", "title": "which calculation", "cases": [o for o, _ in _OPERAZIONI]},
             *[_calcola(f"c{i}", o, f) for i, (o, f) in enumerate(_OPERAZIONI, 1)],
             {"id": "u1", "type": "merge", "title": "result", "mode": "first", "inputs": ["r1", "r2", "r3", "r4"],
              "values": {}, "template": ""},
             {"id": "u2", "type": "merge", "title": "sentence", "mode": "text", "inputs": [], "values": {},
              "template": "That makes {{result}}."},
             _trasforma("vg", "decimal point", "replace", pattern=r"(\d)\.(\d)", regex=True, replacement=r"\1.\2",
                        fallback="original"),
             {"id": "u3", "type": "merge", "title": "reply", "mode": "first", "inputs": ["calculation", "help"],
              "values": {"help": "I didn't get the calculation: give me two numbers and plus, minus, times or divided by, "
                                 "for example 12 times 3."}, "template": ""}],
            [_filo("start", "frase", "n1", "testo"), _filo("start", "frase", "n2", "testo"),  # it: names of the blocks
             _filo("start", "frase", "op", "testo"), _filo("op", "testo", "op_name", "testo"),  # it: names of the blocks
             _filo("op_name", "testo", "s1", "valore"),  # it: names of the blocks
             *[x for i, (o, _) in enumerate(_OPERAZIONI, 1) for x in (
                 _filo("s1", o, f"c{i}", "@attiva"), _filo("n1", "testo", f"c{i}", "a"),  # it: names of the blocks
                 _filo("n2", "testo", f"c{i}", "b"),  # it: names of the blocks
                 _filo(f"c{i}", "risultato", "u1", f"r{i}"))],
             _filo("u1", "valore", "u2", "result"), _filo("u2", "testo", "vg", "testo"),  # it: names of the blocks
             _filo("vg", "testo", "u3", "calculation")]),  # it: names of the blocks
    _flusso("call_calculator",
            'A calculator on the phone: press Call and say a calculation ("what is 12 times 3", "7 plus 5"); at every pause '
            'call_calculation replies "That makes ..." aloud. Hang up or say "end call". The conversation in '
            "call_calculator.csv.",
            [], [_chiamata(saluto="Calculator. Give me a calculation.", body_flow="call_calculation",
                           body_output="u3.valore"),  # it: stored value
                 {"id": "o1", "type": "output", "file": "call_calculator", "format": "csv", "values": {},
                  "columns": ["transcript", "calculations"]}],
            [_filo("c1", "trascrizione", "o1", "transcript"), _filo("c1", "n_turni", "o1", "calculations")]),
    # the sorted sentences: the module decides, Switch sends every kind to its CSV, the questions get an answer
    _flusso("speech_sort_sentence",
            "The body of speech_sorted: the module voice_command decides what the sentence asks for, Switch sends it to "
            "its CSV (speech_reminders, speech_notes, speech_other); a question goes to an LLM that replies briefly and "
            "question and reply end up in speech_questions.csv. You can try it on its own by writing a sentence.",
            ["frase", "numero"],  # it: stored value
            [{"id": "m1", "type": "module", "template": "voice_command", "model": "", "values": {}},
             {"id": "s1", "type": "switch", "title": "action", "cases": []},
             {"id": "o1", "type": "output", "file": "speech_reminders", "format": "csv", "values": {},
              "columns": ["number", "sentence", "urgent"]},
             {"id": "o2", "type": "output", "file": "speech_notes", "format": "csv", "values": {},
              "columns": ["number", "sentence"]},
             {"id": "o3", "type": "output", "file": "speech_other", "format": "csv", "values": {},
              "columns": ["number", "sentence"]},
             {"id": "g1", "type": "llm", "title": "reply", "model": "", "system": "", "max_tokens": 200,
              "temperature": 0.3, "reasoning": False, "values": {},
              "prompt": "Answer this spoken question in one or two sentences:\n{{sentence}}"},
             {"id": "o4", "type": "output", "file": "speech_questions", "format": "csv", "values": {},
              "columns": ["number", "question", "reply"]}],
            [_filo("start", "frase", "m1", "sentence"), _filo("m1", "action", "s1", "valore"),  # it: names of the blocks
             _filo("s1", "reminder", "o1", "@attiva"), _filo("start", "numero", "o1", "number"),  # it: names of the blocks
             _filo("start", "frase", "o1", "sentence"), _filo("m1", "urgent", "o1", "urgent"),
             _filo("s1", "note", "o2", "@attiva"), _filo("start", "numero", "o2", "number"),  # it: names of the blocks
             _filo("start", "frase", "o2", "sentence"),
             _filo("s1", "other", "o3", "@attiva"), _filo("start", "numero", "o3", "number"),  # it: names of the blocks
             _filo("start", "frase", "o3", "sentence"),
             _filo("s1", "question", "g1", "@attiva"), _filo("start", "frase", "g1", "sentence"),
             _filo("s1", "question", "o4", "@attiva"), _filo("start", "numero", "o4", "number"),  # it: names of the blocks
             _filo("start", "frase", "o4", "question"),
             _filo("g1", "testo", "o4", "reply")]),  # it: names of the blocks
    _flusso("speech_sorted",
            "Dictate freely: every sentence, while you speak, goes through speech_sort_sentence and ends up in the CSV of "
            "its kind (reminders, notes, questions with the reply of an LLM, other). At the end how many sentences in "
            "speech_sorted.csv.",
            [], [_voce(body_flow="speech_sort_sentence", durata_max=300),
                 {"id": "o1", "type": "output", "file": "speech_sorted", "format": "csv", "values": {},
                  "columns": ["sentences", "duration"]}],
            [_filo("v1", "n_frasi", "o1", "sentences"), _filo("v1", "durata", "o1", "duration")]),
    # the sentences as a real JSON list to a web service (here httpbin.org, which sends back what it receives)
    _flusso("speech_json_http",
            "Dictate and send: Merge puts text, sentences (as a real JSON list, not as text) and duration in a JSON, "
            "an HTTP request sends it to a service (httpbin.org/post sends back what it receives: put "
            "your own system there) and the response goes to speech_json_http.csv.",
            [], [_voce(),
                 {"id": "u1", "type": "merge", "title": "dictation", "mode": "json",
                  "inputs": ["spoken_text", "sentences", "duration"], "values": {}, "template": ""},
                 {"id": "h1", "type": "http", "title": "sending", "method": "POST", "url": "https://httpbin.org/post",
                  "params": {}, "headers": {}, "body_type": "json", "body": "{{json}}", "timeout": 20,
                  "extract": {"received_sentences": "json.sentences", "first_sentence": "json.sentences[0]"}},
                 {"id": "o1", "type": "output", "file": "speech_json_http", "format": "csv", "values": {},
                  "columns": ["response_status", "first_sentence", "received_sentences"]}],
            [_filo("v1", "testo", "u1", "spoken_text"), _filo("v1", "frasi", "u1", "sentences"),  # it: names of the blocks
             _filo("v1", "durata", "u1", "duration"),
             _filo("u1", "json", "h1", "json"), _filo("h1", "status", "o1", "response_status"),
             _filo("h1", "first_sentence", "o1", "first_sentence"),
             _filo("h1", "received_sentences", "o1", "received_sentences")]),
]


def __getattr__(nome):
    return esempi_area.letto(__name__, nome, AREA=_AREA, MODULI=_MODULI, FLUSSI=_FLUSSI)


def semina(areas, log=lambda testo: None):
    """Adds the example module and flows to the "Speech" area, once per VERSIONE; the id of the area or None."""
    return esempi_area.semina(areas, _AREA, SEME, VERSIONE, _MODULI, _FLUSSI, log,
                              N_("examples of the Speech block"), __name__)
