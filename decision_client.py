"""Client for the decision models of LM Studio, through HomeDecideck.

Everything travels encrypted end-to-end (AES-256-GCM): the tunnel service (zrok, ngrok, cloudflare) sees neither the
questions nor the answers. The encryption happens here, on your computer.

A decision model does not generate text: it evaluates an input and answers questions with probabilities.

Input (the "state" to evaluate):
    text             "You charged me twice!"
    JSON             {"order": 1234, "message": "..."}             (object or list, read as JSON)
    conversation     [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]
    images           images=["photo.jpg", ...]                     (also without text: state=None)

Questions:
    predicate(name, text, if_true=None, if_false=None)   yes/no      -> probability (0-1)
    choice(name, text, options)                          2-255 opt.  -> choice, probabilities, confidence
    score(name, text, levels)                            2-10 lev.   -> score (0..n-1), probabilities, confidence

As a library:
    from decision_client import DecisionClient, predicate, choice, score
    dc = DecisionClient("https://xxxx.shares.zrok.io", "password")
    print(dc.is_true("You charged me twice!", "Is the customer angry?"))      # 0.86
    answers = dc.ask({"order": 1234, "text": "broken parcel"},
                     [predicate("damage", "Is the product damaged?"),
                      choice("department", "Who takes care of it?", ["shipping", "support"])])

Saved modules (fixed input with {{variables}} + questions, created on the page or with save_template):
    answers = dc.run("customer_support", customer="Mario Rossi", plan="Basic", message="You charged me twice!")

Speed of the modules (the questions divided into parallel calls, if it is faster with the same answers):
    final = dc.optimize_template("customer_support", customer="Mario", plan="Basic", message="...")  # saves the fastest one
    dc.set_optimization("customer_support", auto=False)                 # no automatic measurements
    dc.set_optimization("customer_support", clear=True)                 # removes the measured plans

Shorter prompt (an LLM shortens instructions, yes/no, descriptions and fixed text; the decision model verifies on the examples
that the answers do not change; nothing is saved until you apply it):
    report = dc.shorten_template("php_static_audit", name="a.php", summary="...", extract="...")
    print(report["totali"]["token_prima"], "->", report["totali"]["token_dopo"])
    dc.apply_shortening("php_static_audit", report=report["id"])            # all the verified ones
    dc.apply_shortening("php_static_audit", ["p7", "p9"], report=report["id"])  # only these (verified again)
    dc.apply_shortening("php_static_audit", original=True)                  # back to the original text
    dc.apply_shortening("php_static_audit", auto=True)                      # shortens by itself (None = config)

Flows (modules, conditions and HTTP requests linked together; the independent blocks run in parallel):
    final = dc.run_flow("example_routing", customer="Mario", plan="Basic", message="...")
    block = http_node("h1", "https://api.example.com/ticket", "POST", body={"department": "{{department}}"},
                      extract={"number": "ticket.id"})
    read = parse_node("p1", {"queue": "ticket.queue", "id": "ticket.id"})   # wire h1.risposta -> p1.testo
    # outputs: valido, formato, queue, queue_esiste, id, id_esiste (the program's own names are Italian; yes/no: YES, NO)

Results saved on the PC ("Save results" block: one row per run in risultati/<file>.csv or .jsonl):
    save = output_node("o1", ["department", "urgency"], file="routing")     # columns = inputs to link
    dc.outputs()                                   # [{"name": "routing.csv", "size", "rows", "modified"}]
    text = dc.read_output("routing.csv")           # content; rows=True -> list of dicts

From the terminal:
    python decision_client.py --server URL --list
    python decision_client.py --server URL --input "text" --predicate "Is the customer angry?"
    python decision_client.py --server URL --input "text" --choice "Department?" --options billing,technical,sales
    python decision_client.py --server URL --input "text" --score "Urgency?" --levels low,medium,high
    python decision_client.py --server URL --input '{"order": 12}' --json-input --predicate "Is there an order number?"
    python decision_client.py --server URL --templates
    python decision_client.py --server URL --run customer_support --var customer="Mario Rossi" --var plan=Basic --var message="..."
    python decision_client.py --server URL --run customer_support --csv customers.csv     (writes customers_risultati.csv)
    python decision_client.py --server URL --flow example_routing --csv customers.csv --workers 8
    python decision_client.py --server URL --optimize customer_support --var customer=Mario --var plan=Basic --var message="..."   (table of the trials)
    python decision_client.py --server URL --optimize-auto customer_support=no
    python decision_client.py --server URL --optimize-clear customer_support
    python decision_client.py --server URL --shorten customer_support --var customer=Mario --var plan=Basic --var message="..."  (table before/after and totals)
    python decision_client.py --server URL --shorten-apply customer_support=r-3f9a1c2b:p7,p9   (or :all)
    python decision_client.py --server URL --shorten-original customer_support
    python decision_client.py --server URL --shorten-auto customer_support=yes|no|config
    (--image photo.jpg, also several times, --json for the full answer)

Requires: pip install cryptography
Password: --password, environment variable LMSNET_PASSWORD, or asked for in the terminal.
"""
import argparse
import base64
import csv
import getpass
import hashlib
import io
import json
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# skip_zrok_interstitial: skips the warning page that free zrok shows to browsers
HEADERS = {"Content-Type": "text/plain", "skip_zrok_interstitial": "1", "User-Agent": "lmsnet-decision-client/2"}


class DecisionError(Exception):
    pass


YES, NO = "sì", "no"  # it: stored value (what the yes/no outputs of the blocks of a flow contain)
_NIENTE = object()  # apply_shortening: auto not given


# ---------------------------------------------------------------- builders of questions and inputs
def predicate(name, instructions, if_true=None, if_false=None):
    """Yes/no question: the answer is the probability that it is true. if_true / if_false describe
    (optionally) what true and false mean, for nuanced questions."""
    q = {"type": "predicate", "name": name, "instructions": instructions}
    if if_true:
        q["if_true"] = if_true
    if if_false:
        q["if_false"] = if_false
    return q


def choice(name, instructions, choices):
    """One among 2 to 255 options. choices: list of values or dict {value: description or None}."""
    items = choices.items() if isinstance(choices, dict) else ((c, None) for c in choices)
    return {"type": "choice", "name": name, "instructions": instructions,
            "choices": [{"value": v, "description": d} for v, d in items]}


def score(name, instructions, levels):
    """From 2 to 10 levels, from the lowest to the highest. levels: list of labels or dict {label: description}."""
    items = levels.items() if isinstance(levels, dict) else ((lv, None) for lv in levels)
    return {"type": "score", "name": name, "instructions": instructions,
            "levels": [{"label": label, "description": d} for label, d in items]}


def _check_limits(q):
    """Limits of the decision models: 2-255 options for choice, 2-10 levels for score."""
    if q["type"] == "choice" and not 2 <= len(q["choices"]) <= 255:
        raise DecisionError(f"question '{q['name']}': from 2 to 255 options are needed")
    if q["type"] == "score" and not 2 <= len(q["levels"]) <= 10:
        raise DecisionError(f"question '{q['name']}': from 2 to 10 levels are needed")


def http_node(id, url, method="GET", *, params=None, headers=None, body=None, body_type=None, extract=None,
              title=None, timeout=20, x=0, y=0):
    """"HTTP request" block for a flow: the request starts from the PC, with the {{variables}} replaced in the address,
    parameters, headers and body (each variable is an input of the block).
    params, headers: {name: value}. body: dict/list (JSON), text, or {field: value} with body_type="form".
    extract: {output: path in the JSON of the response}, e.g. {"id": "ticket.id", "first": "list[0].name"}.
    Outputs: status (number), ok (YES/NO, 2xx response), risposta (text) and those of extract."""
    if body_type is None:
        body_type = "text" if isinstance(body, str) else "json"
    node = {"id": id, "type": "http", "method": method.upper(), "url": url, "params": params or {},
            "headers": headers or {}, "body_type": body_type, "extract": extract or {}, "timeout": timeout, "x": x, "y": y}
    if body_type == "form":
        node["form"] = body or {}
    elif body is not None:
        node["body"] = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
    if title:
        node["title"] = title
    return node


def output_node(id, columns, file=None, format="csv", *, values=None, title=None, x=0, y=0):
    """"Save results" block for a flow: at each run it adds a row to risultati/<file>.<format> on the PC (first column
    "quando", date and time). columns: names of the columns, each one is an input of the block (link an output to it with a
    wire, e.g. {"from": "m1", "output": "department", "to": "o1", "input": "department"}) or has a fixed value in
    values={column: value}. file: name without extension (default: the name of the flow).
    format: "csv" (separator ;, UTF-8 for Excel) or "jsonl" (one JSON object per line).
    With a wire from the branch of a condition to the input "@attiva" it saves only in that case."""
    node = {"id": id, "type": "output", "columns": list(columns), "format": format, "values": dict(values or {}),
            "x": x, "y": y}
    if file:
        node["file"] = file
    if title:
        node["title"] = title
    return node


def parse_node(id, fields=None, format="auto", *, text=None, title=None, x=0, y=0):
    """"Read the response" block for a flow: reads a text as JSON or as key=value and gives out the chosen fields. The text
    arrives at the input "testo" with a wire (usually the response of an HTTP block:
    {"from": "h1", "output": "risposta", "to": "p1", "input": "testo"}) or is fixed: text="...".
    fields: {output: path}, e.g. {"id": "ticket.id", "first": "list[0].name", "last": "list[-1]", "all": ""} (empty path =
    the whole text read). format: "auto" (JSON if it is an object or a list, otherwise key=value), "json" or "form" (a=1&b=2
    or one pair per line).
    Outputs: valido (YES/NO), formato (json, form or testo), each field (texts, numbers as numbers, objects and lists in JSON;
    empty if missing) and <field>_esiste (YES/NO, a null value counts as missing)."""
    node = {"id": id, "type": "parse", "format": format, "fields": dict(fields or {}), "values": {}, "x": x, "y": y}
    if text is not None:
        node["values"]["testo"] = text  # it: input name
    if title:
        node["title"] = title
    return node


def llm_node(id, prompt, model="", *, system="", max_tokens=512, temperature=0.7, reasoning=False, values=None,
             title=None, x=0, y=0):
    """"LLM" block for a flow: a language model writes a text from the prompt. The {{variables}} of the prompt and of system
    are inputs like those of a module (wires, fixed values in values or fields with the same name in the Input). model: an LLM
    of LM Studio (e.g. "qwen3-1.7b"), a model of Inception ("inception/mercury-2") or "" for the loaded or default one on the
    PC. reasoning=True lets the models that do it reason (Qwen3, intern-decision...): slower, hundreds of tokens more.
    Outputs: testo (up to 20,000 characters) and token."""
    node = {"id": id, "type": "llm", "model": model, "system": system, "prompt": prompt, "max_tokens": max_tokens,
            "temperature": temperature, "reasoning": reasoning, "values": dict(values or {}), "x": x, "y": y}
    if title:
        node["title"] = title
    return node


def _tool(node, title):
    if title:
        node["title"] = title
    return node


def merge_node(id, inputs=None, mode="first", *, template="", values=None, title=None, x=0, y=0):
    """"Merge" block for a flow: puts several values together or joins the branches of a condition or of Switch.
    inputs: names of the inputs (link them with a wire, e.g. {"from": "m2", "output": "method", "to": "u1", "input": "method"},
    or give a fixed value in values={name: value}: it is always available and acts as a spare).
    mode: "first" (the first input, in order, that arrived from a block that was run), "text" (template with the {{variables}},
    that are the inputs) or "json" (an object {name: value}; the skipped branches are null).
    It runs if at least one input arrives. Outputs: valore and da (first), testo (text), json (json)."""
    return _tool({"id": id, "type": "merge", "mode": mode, "inputs": list(inputs or []), "template": template,
                  "values": dict(values or {}), "x": x, "y": y}, title)


def switch_node(id, cases=None, *, title=None, x=0, y=0):
    """"Switch" block for a flow: one branch for each value of what arrives at "valore". cases: the values of the branches;
    without cases the options of the source are used (choices of a question, YES/NO, levels). Comparison without upper case and
    spaces at the sides, numbers as numbers. Link a branch to the input "@attiva" of a block:
    {"from": "s1", "output": "billing", "to": "m2", "input": "@attiva"}.
    Outputs: one branch per case and the branch "altro" (no case matches); only one is activated."""
    return _tool({"id": id, "type": "switch", "cases": list(cases or []), "x": x, "y": y}, title)


def transform_node(id, op, *, pattern="", regex=False, ignore_case=False, replacement="", length=200, table=None,
                   fallback="empty", text=None, title=None, x=0, y=0):
    """"Transform text" block for a flow: one operation on the text that arrives at "testo" (wire, fixed text text="..." or
    input field testo). op: "extract" (regular expression pattern; group 1 comes out if there is one), "replace" (pattern ->
    replacement; regex=True for a regular expression), "upper", "lower", "title", "clean" (spaces and line breaks), "truncate"
    (first length characters), "map" (table {value: result}; without a match fallback "empty" or "original"). ignore_case:
    upper case = lower case in extract and replace.
    Outputs: testo (the result) and trovato (YES/NO: something was found, or the text changed)."""
    table = list((table or {}).items()) if isinstance(table, dict) else [list(p) for p in table or []]
    return _tool({"id": id, "type": "transform", "op": op, "pattern": pattern, "regex": regex, "ignore_case": ignore_case,
                  "replacement": replacement, "length": length, "table": table, "fallback": fallback,
                  "values": {} if text is None else {"testo": text}, "x": x, "y": y}, title)  # it: input name


def calc_node(id, formula, inputs=None, *, values=None, title=None, x=0, y=0):
    """"Calculate" block for a flow: formula with the names of the inputs, + - * / %, parentheses and min max media somma
    arrotonda abs (e.g. "urgency * 2 + refund", "arrotonda(price * quantity * 1.22, 2)"). inputs: names of the inputs, with a
    wire or a fixed value in values. A yes/no answer of a module is worth its probability, a level its position (0 the
    lowest), YES/NO 1 or 0, a text like 3,5 is worth 3.5.
    Outputs: risultato (number); if it cannot be calculated the block gives an error and the following ones are skipped."""
    return _tool({"id": id, "type": "calc", "formula": formula, "inputs": list(inputs or []), "values": dict(values or {}),
                  "x": x, "y": y}, title)


def browser_node(id, url, *, wait="load", wait_selector="", wait_ms=1000, timeout=30, actions=None, extract=None,
                 text=True, html=False, js="", screenshot="", light=True, values=None, title=None, x=0, y=0):
    """"Browser" block for a flow: opens the page in Chrome on the PC (minimized window, temporary profile, without your
    session; a clean context for each run). url: http:// or https://, with {{variables}} (inputs of the block: {{q}} encoded
    for the URL, {{base}} at the beginning as it is, {{q|raw}} never encoded).
    wait: "load", "idle" (network quiet), "selector" (wait_selector appears) or "ms" (wait_ms). timeout: 1-120 s.
    actions: list of {"do": "click"|"type"|"key"|"scroll"|"wait", "selector", "text", "key" (Enter, Tab,
    Escape...), "ms", "to": "pagina"|"fondo"}, e.g. [{"do": "type", "selector": "#q", "text": "{{query}}"},
    {"do": "key", "key": "Enter"}]. extract: {name: CSS selector} or {name: (selector, attribute)} with
    attribute "" (text), "html", "value", "href", "src" or another one; for all the elements as a JSON list use
    [{"name", "selector", "attr", "all": True}]. js: expression run in the page (it receives "valori").
    screenshot: "", "viewport" or "full" (jpeg data URL, to be taken to the input "@immagini" of a module).
    light: no images, fonts and videos when the screenshot is not needed. values: fixed values of the variables.
    Outputs: status, ok, titolo, url, testo, html, js, screenshot and one for each extraction."""
    if isinstance(extract, dict):
        extract = [{"name": k, "selector": v[0], "attr": v[1] if len(v) > 1 else ""} if isinstance(v, (list, tuple))
                   else {"name": k, "selector": v, "attr": ""} for k, v in extract.items()]
    return _tool({"id": id, "type": "browser", "url": url, "wait": wait, "wait_selector": wait_selector, "wait_ms": wait_ms,
                  "timeout": timeout, "actions": list(actions or []), "extract": list(extract or []), "text": text,
                  "html": html, "js": js, "screenshot": screenshot, "light": light, "values": dict(values or {}),
                  "x": x, "y": y}, title)


def image_url(image):
    """Path of an image file -> data: URL (data: URLs stay unchanged)."""
    image = str(image)
    if image.startswith("data:"):
        return image
    mime = mimetypes.guess_type(image)[0] or "image/png"
    return f"data:{mime};base64,{base64.b64encode(Path(image).read_bytes()).decode()}"


def image_input(text, *images):
    """Input with text and images in the format of /v1/decisions (OpenAI). With ask() use images=[...] instead."""
    parts = [{"type": "input_text", "text": text}] if text else []
    parts += [{"type": "input_image", "image_url": image_url(img)} for img in images]
    return [{"role": "user", "content": parts}]


def to_systemone(questions):
    """Questions -> questions object of /v1/systemone (same format used by the program on the PC)."""
    result = {}
    for q in questions:
        item = {"type": "noul" if q["type"] == "predicate" else q["type"], "instructions": q["instructions"]}
        if q["type"] == "predicate":
            if q.get("if_true") or q.get("if_false"):
                item["criteria"] = {"true": q.get("if_true") or "vero",  # it: stored value
                                    "false": q.get("if_false") or "falso"}
        elif q["type"] == "choice":
            item["criteria"] = {c["value"]: c.get("description") for c in q["choices"]}
        else:
            item["criteria"] = [f"{lv['label']}: {lv['description']}" if lv.get("description") else lv["label"]
                                for lv in q["levels"]]
        result[q["name"]] = item
    return result


def from_systemone(answers, questions):
    """Answers of /v1/systemone -> {name: answer} in the format of /v1/decisions."""
    answers = answers if isinstance(answers, dict) else {}
    result = {}
    for q in questions:
        a = answers.get(q["name"])
        if not isinstance(a, dict):
            result[q["name"]] = {"type": "refusal", "name": q["name"]}
        elif a.get("type") == "noul":
            result[q["name"]] = {"type": "predicate", "name": q["name"], "probability": a.get("noul")}
        elif a.get("type") == "choice":
            probs = a.get("probabilities") or {}
            result[q["name"]] = {"type": "choice", "name": q["name"], "choice": a.get("choice"),
                                 "confidence": a.get("confidence"),
                                 "probabilities": [{"value": c["value"], "probability": probs.get(c["value"], 0)}
                                                   for c in q["choices"]]}
        elif a.get("type") == "score":
            probs = a.get("probabilities") or {}
            result[q["name"]] = {"type": "score", "name": q["name"], "score": a.get("score"),
                                 "confidence": a.get("confidence"),
                                 "probabilities": [{"value": i, "label": lv["label"], "probability": probs.get(str(i), 0)}
                                                   for i, lv in enumerate(q["levels"])]}
        else:
            result[q["name"]] = {**a, "name": q["name"]}
    return result


def _to_openai(questions):
    """Questions -> format of /v1/decisions (OpenAI): no true/false descriptions, descriptions always present."""
    result = []
    for q in questions:
        item = {"type": q["type"], "name": q["name"], "instructions": q["instructions"]}
        if q["type"] == "choice":
            item["choices"] = [{"value": c["value"], "description": c.get("description") or c["value"]} for c in q["choices"]]
        elif q["type"] == "score":
            item["levels"] = [{"label": lv["label"], "description": lv.get("description") or lv["label"]} for lv in q["levels"]]
        result.append(item)
    return result


# ---------------------------------------------------------------- encrypted client
GIRI_MIN, GIRI_MAX = 600_000, 10_000_000  # accepted PBKDF2 rounds: few of them would make the password easy to guess


class DecisionClient:
    """Same protocol as the page decisioni.html: key PBKDF2-SHA256(password, salt of the server)."""

    def __init__(self, server, password, timeout=300, area=None):
        self.server = server.rstrip("/")
        self.timeout = timeout
        self.area = area  # area (tab) of the modules and of the flows; None = Generale, the usual ones
        self.label = self.group = self.row = None  # name, group (a CSV) and row in the history, like the page
        self._csv = threading.local()  # group and row of the call in progress: the rows of a CSV run in different threads
        info = self._get_info()
        giri = info.get("iterations")
        if type(giri) is not int or not GIRI_MIN <= giri <= GIRI_MAX:  # /e2e/info arrives in the clear: the tunnel can change it
            raise DecisionError(f"the server asks for {giri} rounds for the key, fewer than the safe minimum ({GIRI_MIN}) or "
                                "too many: somebody in the middle may have changed the answer, nothing is sent")
        key = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(info["salt"]), giri, 32)
        self.aes = AESGCM(key)

    def _get_info(self):
        try:
            req = urllib.request.Request(self.server + "/e2e/info", headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except (urllib.error.URLError, ValueError) as exc:
            raise DecisionError(f"server cannot be reached or Internet access is off ({exc})") from None

    def _send(self, method, path, body):
        """Sends an encrypted request; returns (HTTP response to be read line by line, iv of the request)."""
        inner = {"ts": int(time.time() * 1000), "method": method, "path": path,
                 "body": None if body is None else json.dumps(body), "pad": ""}
        if self.area:
            inner["area"] = self.area
        for k in ("label", "group", "row"):
            valore = getattr(self._csv, k, None) or getattr(self, k, None)
            if valore:
                inner[k] = valore
        inner["pad"] = " " * (-len(json.dumps(inner).encode()) % 1024)  # hides the length of the request
        iv = os.urandom(12)
        data = base64.b64encode(iv + self.aes.encrypt(iv, json.dumps(inner).encode(), b"lmsnet-req"))
        req = urllib.request.Request(self.server + "/e2e", data=data, headers=HEADERS, method="POST")
        try:
            return urllib.request.urlopen(req, timeout=self.timeout), iv
        except urllib.error.HTTPError as exc:
            messages = {401: "wrong password (or the clock of the PC is wrong)",
                        403: "request not allowed: only decision models, saved modules and flows",
                        413: "request too large: at most 16 MB encrypted, about 9 MB of images"}
            raise DecisionError(messages.get(exc.code, f"server error {exc.code}")) from None
        except urllib.error.URLError as exc:
            raise DecisionError(f"server cannot be reached ({exc.reason})") from None

    def _stream(self, method, path, body=None):
        """Encrypted request with an answer made of events (one JSON line per event), read as they arrive."""
        resp, iv = self._send(method, path, body)
        buffer = ""
        for kind, part in self._frames(resp, iv):
            if kind != b"D":
                continue
            buffer += part.decode("utf-8")
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                if line.strip():
                    yield json.loads(line)

    def _request(self, method, path, body=None):
        """Encrypted request; returns the JSON answer of LM Studio (or of the program for /lmsnet/...)."""
        resp, iv = self._send(method, path, body)
        status, payload = None, b""
        for kind, part in self._frames(resp, iv):
            if kind == b"H":
                status = json.loads(part)["status"]
            elif kind == b"D":
                payload += part
        try:
            result = json.loads(payload)
        except ValueError:
            raise DecisionError(f"invalid response from LM Studio (HTTP {status})") from None
        if status is None or status >= 400:
            message = result.get("error", result) if isinstance(result, dict) else result
            if isinstance(message, dict):
                message = message.get("message", message)
            # the errors of the saved modules come from the program on the PC, those of Inception already start with its name
            # (a proper name: the same in every language of the program), the others come from LM Studio
            raise DecisionError(f"{message}" if path.startswith("/lmsnet/") and status != 502
                                or str(message).startswith("Inception") else f"LM Studio {status}: {message}")
        return result

    def _frames(self, resp, req_iv):
        """Encrypted lines: type H (heading), D (data), T (times), E (end, protects from truncation)."""
        index = 0
        with resp:
            for line in resp:
                line = line.strip()
                if not line:
                    continue
                raw = base64.b64decode(line)
                aad = b"lmsnet-res" + req_iv + index.to_bytes(4, "big")
                try:
                    plain = self.aes.decrypt(raw[:12], raw[12:], aad)
                except InvalidTag:
                    raise DecisionError("response tampered with or encrypted with another password") from None
                index += 1
                kind, length = plain[:1], int.from_bytes(plain[1:5], "big")
                if kind == b"E":
                    return
                yield kind, plain[5:5 + length]
        raise DecisionError("response interrupted before the end")

    # ---------- areas (tabs of the page, each with its own modules and flows)
    def areas(self):
        """[{"id", "name", "templates", "flows", ...}]: first Esempi, then Generale, then the created ones."""
        return self._request("GET", "/lmsnet/areas")["areas"]

    def create_area(self, name):
        return self._request("POST", "/lmsnet/areas", {"name": name})["area"]

    def rename_area(self, area_id, name):
        return self._request("POST", "/lmsnet/areas/rename", {"id": area_id, "name": name})["area"]

    def delete_area(self, area_id):
        """Deletes an area (not Generale); its files stay on the PC in aree/_eliminate."""
        return self._request("POST", "/lmsnet/areas/delete", {"id": area_id})["deleted"]

    def copy_to_area(self, kind, name, to):
        """Copies a module (kind "template") or a flow ("flow", with its modules and body flows) from this area to the area
        to."""
        return self._request("POST", "/lmsnet/areas/copy", {"kind": kind, "name": name, "to": to})

    def mark_area_seeded(self, area_id, version=None):
        return self._request("POST", "/lmsnet/areas/seeded", {"id": area_id, **({"version": version} if version else {})})

    # ---------- history of the runs (measurements only: times, tokens, pieces, models, outcome; never the texts)
    def history(self, filters=None, limit=200, before=None):
        """{"entries": [{"id", "at", "kind", "name", "area", "ms", "status", "tokens_in", "tokens_out", "chain", "steps"}],
        "more", "totals"}, from the most recent. filters: {"area", "kind" (flow/module/api), "model", "errors", "text"};
        before = id of the last entry seen, for the next page."""
        return self._request("POST", "/lmsnet/history", {"filters": filters or {}, "limit": limit, "before": before})

    def clear_history(self):
        return self._request("POST", "/lmsnet/history/clear", {})

    # ---------- models
    def models(self):
        """Decision models loaded in LM Studio, plus Inception's one (id "inception/...", decision_type "inception") if the PC
        has the API key: [{"id", "name", "decision_type", "vision"}]."""
        result = []
        for m in self._request("GET", "/api/v1/models").get("models", []):
            if m.get("type") != "decision":
                continue
            for inst in m.get("loaded_instances") or []:
                result.append({"id": inst["id"], "name": m.get("display_name", inst["id"]),
                               "decision_type": m.get("decision_type"), "vision": bool(m.get("has_vision_adapter"))})
        return result

    def plan(self, flow=None, *, template=None, model=None):
        """GPU memory and requests together for a flow (name or dict) or for a module (template and/or model):
        {"models": [{"id", "kind", "uses", "memory_mib", "memory_source", "slots", "max_rows", ...}], "needed_mib",
        "gpu": {"total_mib", "available_mib", ...}, "fits", "max_rows", "bottleneck", "notes"}. max_rows is how many rows
        of a CSV it is worth running together (workers of run_flow_csv)."""
        body = {"flow": flow} if flow is not None else {"template": template, "model": model}
        return self._request("POST", "/lmsnet/plan", body)["plan"]

    def usage(self):
        """Tokens used with Inception and what is left of the credit written in the program on the PC: {"configured", "model",
        "used_tokens", "input_tokens", "output_tokens", "requests", "credit_tokens", "remaining_tokens", "exhausted", ...}.
        remaining_tokens is None if the credit is not set; exhausted becomes True after an error 402 (credit used up)."""
        return self._request("GET", "/lmsnet/usage")["inception"]

    def model_settings(self):
        """Settings saved on the PC: {"profiles": {model: {"context", "parallel", ...}}, "inception": {"parallel"},
        "limits": {...}}. Missing field = automatic (the fastest values for that model and that GPU)."""
        return self._request("GET", "/lmsnet/model_settings")

    def set_model_settings(self, model, parallel=None, context=None):
        """Changes parallel requests and context of a model (None = automatic). If it is in memory the PC loads it again in
        the background: returns {"model", "settings", "reloading"}. For Inception only parallel counts."""
        body = {"model": model, "parallel": "" if parallel is None else parallel}
        if context is not None:
            body["context"] = context
        return self._request("POST", "/lmsnet/model_settings", body)

    @staticmethod
    def _with_model(body, model):
        """Without a model the program on the PC chooses: the loaded one or the default, that it loads if needed."""
        if model:
            body["model"] = model
        return body

    # ---------- direct decisions
    def ask(self, state, questions, images=(), model=None):
        """Native API (System One): all the structures.
        state: text, JSON object/list, conversation [{"role", "content"}] or None (images only).
        images: file paths or data: URLs. Returns {question_name: answer}.
        Note: Cloudflare Clef evaluates the questions together, the other models one by one."""
        questions = list(questions)
        for q in questions:
            _check_limits(q)
        # images only: LM Studio wants an empty string, not null
        body = self._with_model({"state": "" if state is None else state, "questions": to_systemone(questions)}, model)
        if images:
            body["images"] = [image_url(i) for i in images]
        return from_systemone(self._request("POST", "/v1/systemone", body).get("answers"), questions)

    def decide(self, input, questions, model=None):
        """OpenAI-compatible API (/v1/decisions). input: text or messages with input_text/input_image.
        The true/false descriptions of the yes/no questions are not supported here (use ask)."""
        result = self._request("POST", "/v1/decisions",
                               self._with_model({"input": input, "questions": _to_openai(questions)}, model))
        return {a["name"]: a for a in result.get("answers", [])}

    def is_true(self, state, instructions, model=None, images=(), if_true=None, if_false=None):
        """Probability (0-1) that the statement/question is true for this input."""
        return self.ask(state, [predicate("q", instructions, if_true, if_false)], images, model)["q"]["probability"]

    def choose(self, state, instructions, choices, model=None, images=()):
        """Chooses an option. Returns (choice, {option: probability}, confidence)."""
        a = self.ask(state, [choice("q", instructions, choices)], images, model)["q"]
        return a["choice"], {p["value"]: p["probability"] for p in a["probabilities"]}, a.get("confidence")

    def rate(self, state, instructions, levels, model=None, images=()):
        """Rates on a scale. Returns (score 0..n-1, {label: probability}, confidence)."""
        a = self.ask(state, [score("q", instructions, levels)], images, model)["q"]
        return a["score"], {p["label"]: p["probability"] for p in a["probabilities"]}, a.get("confidence")

    # ---------- modules saved on the PC: fixed input with {{variables}} + questions and choices
    def templates(self):
        """Saved modules: [{"name", "description", "model", "state_format", "input", "questions", "variables"}]."""
        return self._request("GET", "/lmsnet/templates")["templates"]

    def save_template(self, name, input, questions, description="", model="", state_format=None):
        """Creates or updates a module. input: text, JSON (object/list) or conversation [{"role", "content"}];
        the {{variables}} work everywhere, in the questions and in the descriptions of the options too."""
        if state_format is None:
            is_chat = isinstance(input, list) and input and all(isinstance(m, dict) and "role" in m for m in input)
            state_format = "text" if isinstance(input, str) else "messages" if is_chat else "json"
        return self._request("POST", "/lmsnet/templates", {
            "name": name, "input": input, "state_format": state_format, "questions": list(questions),
            "description": description, "model": model})["template"]

    def delete_template(self, name):
        self._request("POST", "/lmsnet/templates/delete", {"name": name})

    def run(self, template, variables=None, *, images=(), options=None, model=None, **kw_variables):
        """Runs a saved module. Variables as a dict and/or keyword arguments:
            dc.run("customer_support", customer="Mario", plan="Basic", message="...")
        options = {question_name: new choices/levels} to change the options only in this call.
        Returns {question_name: answer} like ask()."""
        body = {"template": template, "variables": {**(variables or {}), **kw_variables},
                "images": [image_url(i) for i in images], "options": options or {}}
        if model:
            body["model"] = model
        result = self._request("POST", "/lmsnet/run", body)
        return {a["name"]: a for a in result.get("answers", [])}

    def optimize_template(self, name, variables=None, *, images=(), options=None, model=None, mode="completa",
                          on_event=None, **kw_variables):
        """Measures the divisions of the module's questions with this input and saves the fastest one (guide, Speed of the
        modules). on_event receives the trials as they are made. Returns the final event: piano, ottimizzazione, rapporto,
        answers (dict by name, like run())."""
        body = {"name": name, "variables": {**(variables or {}), **kw_variables},
                "images": [image_url(i) for i in images], "options": options or {}, "modo": mode}
        if model:
            body["model"] = model
        for event in self._stream("POST", "/lmsnet/templates/optimize", body):
            if on_event:
                on_event(event)
            if event["event"] == "error":
                raise DecisionError(event["message"])
            if event["event"] == "done":
                return {**event, "answers": {a["name"]: a for a in event.get("answers") or []}}
        raise DecisionError("the measurement was interrupted before the end")

    def set_optimization(self, name, *, auto=None, clear=False, model=None):
        """auto=False: no automatic measurements; clear=True: removes the plans (of all the models or of model).
        Returns the field "ottimizzazione" of the module (None if nothing is left)."""
        body = {"name": name}
        if auto is not None:
            body["auto"] = bool(auto)
        if clear:
            body["clear"] = True
        if model:
            body["model"] = model
        return self._request("POST", "/lmsnet/templates/optimize/set", body)["ottimizzazione"]

    # ---------- shorter prompt: texts of the module shortened, verified on the answers of the decision model
    def shorten_template(self, name, variables=None, *, rows=None, images=(), model=None, llm=None, auto=False,
                         force=False, max_examples=None, csv_cloud=False, on_event=None, **kw_variables):
        """Shortens the prompt of the module: an LLM proposes shorter texts, the decision model verifies them on the examples
        (variables of this call, rows = rows of a CSV, the saved CSVs and, if needed, examples written by the LLM).
        model: usually none (the one the module runs with); with another one the report cannot be applied. In the cloud the
        CSVs saved on the PC are used only with csv_cloud=True (never with auto). on_event receives the progress. Returns the
        report (id, modifiche, totali, finale, note...) with "applicato" (auto=True: the verified changes are applied right
        away, with at least 8 examples) and "salvato" (the saved module, if applied).
        Nothing is saved without auto or apply_shortening."""
        body = {"name": name, "variables": {**(variables or {}), **kw_variables},
                "righe": list(rows or []),  # it: key
                "images": [image_url(i) for i in images], "auto": bool(auto), "forza": bool(force)}
        if csv_cloud:
            body["csv_cloud"] = True
        if model:
            body["model"] = model
        if llm:
            body["modello_llm"] = llm  # it: key
        if max_examples:
            body["max_esempi"] = int(max_examples)
        for event in self._stream("POST", "/lmsnet/templates/accorcia", body):
            if on_event:
                on_event(event)
            if event["event"] == "error":
                raise DecisionError(event["message"])
            if event["event"] == "done":
                return {**(event.get("rapporto") or {}), "applicato": bool(event.get("applicato")),
                        "salvato": event.get("modulo")}  # it: key
        raise DecisionError("the shortening was interrupted before the end")

    def apply_shortening(self, name, choices=None, *, report=None, original=False, auto=_NIENTE, on_event=None):
        """Applies a report of shorten_template: choices = ids of the changes (None = all the verified ones; a subset is
        verified again on the PC). original=True goes back to the original text; auto=True/False/None turns the automatic
        shortening of the module on, off or back to the configuration. Returns the saved module."""
        if original:
            body = {"name": name, "originale": True}
        elif auto is not _NIENTE:
            body = {"name": name, "auto": auto}
        else:
            if not report:
                raise DecisionError("report: the id of the report of shorten_template (e.g. r-3f9a1c2b)")
            body = {"name": name, "rapporto": report,
                    "scelte": list(choices) if choices is not None else "tutte"}  # it: stored value
        for event in self._stream("POST", "/lmsnet/templates/accorcia/applica", body):
            if on_event:
                on_event(event)
            if event["event"] == "error":
                raise DecisionError(event["message"])
            if event["event"] == "done":
                return event.get("modulo")  # it: key
        raise DecisionError("the application was interrupted before the end")

    # ---------- create a module with the PC's LLM: from the description in words to a draft of a module (not saved)
    def module_llms(self):
        """{"predefinito": the LLM of Create module (flint if not chosen), "llm": [{"id", "caricato", "consentito"}]}."""
        return self._request("GET", "/lmsnet/templates/crea/opzioni")

    def create_template_with_llm(self, description, example="", llm=None, *, base=None, change="", save=False,
                                 on_event=None):
        """An LLM of the PC (LM Studio; default flint) designs a module from a description in words. Returns
        {"modulo", "esempio" (test values of the variables), "note", "llm", "token", "ms"}; with save=True it also saves the
        module (in the client's area). base (a module) and change (what to change, in words): the LLM touches up base instead
        of starting from zero and what does not change stays identical (the input of a JSON or conversation module cannot be
        changed this way: DecisionError). on_event receives the steps."""
        body = {"descrizione": description, "esempio": example or "", "llm": llm or ""}
        if base is not None:
            body.update(base=base, modifica=change or "")
        for event in self._stream("POST", "/lmsnet/templates/crea", body):
            if on_event:
                on_event(event)
            if event["event"] == "error":
                raise DecisionError(event["message"])
            if event["event"] == "done":
                if save:
                    m = event["modulo"]  # it: key
                    self.save_template(m["name"], m["input"], m["questions"], m.get("description", ""), m.get("model", ""),
                                       m.get("state_format"))
                return event
        raise DecisionError("the creation was interrupted before the end")

    # ---------- calibration of the decision models (System area): the profile of the costs of each loaded model
    def calibration(self):
        """The state of the calibration, what is loaded now and what was measured: {"attiva", "auto", "predefinito", "stato",
        "modelli": [{"modello", "limiti", "valido"}], "profili": [...]}."""
        return self._request("GET", "/lmsnet/taratura")

    def calibrate(self, model=None, *, load_default=False, on_event=None):
        """Calibrate now: measures the profile of model (or of the first loaded decision model; with load_default=True and no
        model loaded it loads the default one, span-02). on_event receives the trials. Returns the profile."""
        body = {"model": model, "carica": bool(load_default)}  # it: key
        for event in self._stream("POST", "/lmsnet/taratura/ora", body):  # it: key
            if on_event:
                on_event(event)
            if event["event"] == "error":
                raise DecisionError(event["message"])
            if event["event"] == "done":
                return event["profilo"]
        raise DecisionError("the calibration was interrupted before the end")

    # ---------- flows: modules linked together (output of a module -> variable of another), with conditions
    def flows(self):
        """Saved flows, each with its consistency check ("check": errors, warnings, infos)."""
        return self._request("GET", "/lmsnet/flows")["flows"]

    def save_flow(self, flow):
        """Saves a flow (dict with name, inputs, nodes, links). Returns (saved flow, check)."""
        result = self._request("POST", "/lmsnet/flows", flow)
        return result["flow"], result["check"]

    def create_flow_with_llm(self, description, example="", llm=None, *, base=None, change="", save=False,
                             on_event=None):
        """An LLM of the PC (the same as create_template_with_llm; default flint) designs a flow from a description in words:
        it creates and SAVES the missing modules in the client's area, then verified blocks and wires. Returns
        {"flusso", "esempio" (test values of the inputs), "moduli" (the new ones, saved), "errori" (left after the
        corrections), "avvisi", "note", "llm", "token", "ms"}; with save=True it also saves the flow. base (a flow) and change
        (what to change, in words): the LLM touches up base instead of starting from zero. on_event receives the steps."""
        body = {"descrizione": description, "esempio": example or "", "llm": llm or ""}
        if base is not None:
            body.update(base=base, modifica=change or "")
        for event in self._stream("POST", "/lmsnet/flows/crea", body):
            if on_event:
                on_event(event)
            if event["event"] == "error":
                raise DecisionError(event["message"])
            if event["event"] == "done":
                if save:
                    self.save_flow(event["flusso"])  # it: key
                return event
        raise DecisionError("the creation was interrupted before the end")

    def delete_flow(self, name):
        self._request("POST", "/lmsnet/flows/delete", {"name": name})

    def check_flow(self, flow):
        """Checks a flow without saving it: incompatible outputs and inputs, variables without a value,
        impossible conditions, cycles. Returns {"errors", "warnings", "infos", ...}."""
        return self._request("POST", "/lmsnet/flows/check", flow)["check"]

    # ---------- files of the Save results blocks (folder risultati on the PC)
    def outputs(self):
        """Files saved by the Save results blocks: [{"name", "size" (bytes), "rows", "modified"}], from the most recent."""
        return self._request("GET", "/lmsnet/outputs")["files"]

    def read_output(self, name, rows=False):
        """Content of a saved file (e.g. "routing.csv") as text; with rows=True a list of dicts,
        one per row (CSV with ; or JSONL)."""
        content = self._request("POST", "/lmsnet/outputs/read", {"name": name})["content"]
        if not rows:
            return content
        if name.endswith(".jsonl"):
            return [json.loads(line) for line in content.splitlines() if line.strip()]
        return list(_lettore_csv(content, ";"))

    def delete_output(self, name):
        """Deletes a saved file from the folder risultati of the PC."""
        self._request("POST", "/lmsnet/outputs/delete", {"name": name})

    def run_flow(self, flow, inputs=None, *, images=(), on_event=None, parallel=None, **kw_inputs):
        """Runs a saved flow (by name) or a draft (dict). on_event receives each step:
        {"event": "node", "id", "status": running|done|skipped|error, ...}. Returns the final event
        {"event": "done", "nodes": {...}, "row": {column: value}}.
        parallel: how many independent blocks to run together (default 4 on the PC, 1 = one at a time)."""
        body = {"flow": flow, "inputs": {**(inputs or {}), **kw_inputs}, "images": [image_url(i) for i in images]}
        if parallel:
            body["parallel"] = parallel
        for event in self._stream("POST", "/lmsnet/run_flow", body):
            if on_event:
                on_event(event)
            if event["event"] == "error":
                raise DecisionError(event["message"])
            if event["event"] == "done":
                return event
        raise DecisionError("the flow was interrupted before the end")

    def run_flow_csv(self, flow, csv_path, out_path=None, *, images=(), progress=None, workers=4):
        """Runs a flow on each row of a CSV (one column per input field) and writes the results
        (columns of the CSV + outcome of each module, condition and HTTP request). workers rows at a time:
        LM Studio evaluates them together in the parallel slots of the model. Returns (results, path of the file)."""
        columns, rows, delimiter = _read_csv(csv_path)

        def one(row):
            try:
                return {"row": row, "result": self.run_flow(flow, row, images=images)["row"]}
            except DecisionError as exc:
                return {"row": row, "error": str(exc)}
        results = _run_rows(self._come_csv(one, csv_path), rows, workers, progress)
        out = Path(out_path) if out_path else Path(csv_path).with_name(f"{Path(csv_path).stem}_risultati.csv")
        extra = []
        for r in results:
            extra += [k for k in (r.get("result") or {}) if k not in columns and k not in extra]
        with open(out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh, delimiter=delimiter)
            writer.writerow([_cella(c) for c in (*columns, *extra, "errore")])  # it: column of the results file
            for r in results:
                res = r.get("result") or {}
                cells = [r["row"].get(c, "") for c in columns]
                for k in extra:
                    v = res.get(k, "")
                    cells.append(str(v).replace(".", ",") if delimiter == ";" and isinstance(v, float) else v)
                writer.writerow([_cella(c) for c in (*cells, r.get("error", ""))])
        return results, out

    def _come_csv(self, one, csv_path):
        """one(row, number) for _run_rows: each call carries the group of the CSV and the number of the row, as from the page.
        In the history the rows stay together and the program knows they are in parallel (it does not divide their questions)."""
        gruppo = self.group or f"csv:{Path(csv_path).name}:{int(time.time() * 1000)}"

        def con_riga(row, numero):
            self._csv.group, self._csv.row = gruppo, numero
            try:
                return one(row)
            finally:
                self._csv.group = self._csv.row = None
        return con_riga

    def run_csv(self, template, csv_path, out_path=None, *, images=(), options=None, model=None, progress=None, workers=4):
        """Runs a saved module on each row of a CSV (one column per variable, separator ; , or tab)
        and writes the file of the results: the columns of the CSV plus, for each question, result, confidence and
        probabilities (same format as the page). workers rows at a time (1 = one at a time). A missing cell counts as
        empty; in the file a text that Excel would read as a formula starts with an apostrophe.
        Returns (rows of results, path of the written file)."""
        path = Path(csv_path)
        columns, rows, delimiter = _read_csv(path)
        info = next((t for t in self.templates() if t["name"] == template), None)
        if not info:
            raise DecisionError(f"module '{template}' not found")
        missing = [v for v in info["variables"] if v not in columns]
        if missing:
            raise DecisionError(f"the CSV lacks the columns {', '.join(missing)}")
        def one(row):
            try:
                return {"row": row, "answers": self.run(template, row, images=images, options=options, model=model)}
            except DecisionError as exc:
                return {"row": row, "error": str(exc)}
        results = _run_rows(self._come_csv(one, path), rows, workers, progress)
        out = Path(out_path) if out_path else path.with_name(f"{path.stem}_risultati.csv")
        _write_results(out, columns, info["questions"], results, delimiter)
        return results, out


def _run_rows(one, rows, workers, progress):
    """Runs one(row, number from 1) on all the rows, workers at a time; the results stay in the order of the CSV."""
    results, finished = [None] * len(rows), 0
    with ThreadPoolExecutor(max_workers=max(1, int(workers or 1))) as pool:
        jobs = {pool.submit(one, row, i + 1): i for i, row in enumerate(rows)}
        for job in as_completed(jobs):
            results[jobs[job]] = job.result()
            finished += 1
            if progress:
                progress(finished, len(rows), results[jobs[job]])
    return results


def _lettore_csv(text, delimiter, **opzioni):
    """csv.DictReader without the limit of 131,072 characters per cell (a code file exceeds it and stopped everything)."""
    csv.field_size_limit(min(max(csv.field_size_limit(), len(text) + 1), 2 ** 31 - 1))
    return csv.DictReader(io.StringIO(text), delimiter=delimiter, **opzioni)


def _cella(value):
    """Value for a cell of the CSV, with the program's rule: a text starting with = + - @ would be run by Excel as a formula
    (the answers and the rows can come from whoever writes the message). Numbers, negative ones too, stay as they are."""
    if isinstance(value, (int, float)):
        return value
    text = "" if value is None else str(value)
    if text[:1] in ("=", "@", "\t", "\r") or (text[:1] in ("+", "-") and not re.fullmatch(r"[+-]\d+(?:[.,]\d+)?", text)):
        return "'" + text
    return text


def _read_csv(path):
    """Reads a CSV (UTF-8 or Excel's Windows-1252; separator ; , or tab). Returns (columns, rows, separator). A shorter row has
    its missing cells empty: with null the server would evaluate the word "None"."""
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")  # CSV saved by an Italian Excel
    first = text.split("\n", 1)[0]
    delimiter = max(";,\t", key=first.count)  # only the separator: quotes and "" follow the CSV standard
    reader = _lettore_csv(text, delimiter, restval="")
    rows = list(reader)
    return reader.fieldnames or [], rows, delimiter


def _output_columns(questions):
    """Columns of the results: (heading, question, reading from the answer, numeric)."""
    cols = []
    for q in questions:
        n = q["name"]
        if q["type"] == "predicate":
            cols.append((n, n, lambda a: a.get("probability"), True))
        elif q["type"] == "choice":
            cols += [(n, n, lambda a: a.get("choice"), False),
                     (f"{n}_confidenza", n, lambda a: a.get("confidence"), True)]  # it: column of the results file
            if len(q["choices"]) <= 10:
                cols += [(f"{n}_{c['value']}", n, lambda a, i=i: a["probabilities"][i]["probability"], True)
                         for i, c in enumerate(q["choices"])]
        else:
            cols += [(n, n, lambda a: a.get("score"), True),
                     (f"{n}_livello", n, lambda a: a["probabilities"][round(a.get("score") or 0)]["label"], False),  # it: column
                     (f"{n}_confidenza", n, lambda a: a.get("confidence"), True)]  # it: column of the results file
            cols += [(f"{n}_{lv['label']}", n, lambda a, i=i: a["probabilities"][i]["probability"], True)
                     for i, lv in enumerate(q["levels"])]
    return cols


def _write_results(out, columns, questions, results, delimiter):
    cols = _output_columns(questions)

    def fmt(value, numeric):
        if not numeric or not isinstance(value, (int, float)):
            return "" if value is None else value
        text = str(round(value, 4))
        return text.replace(".", ",") if delimiter == ";" else text  # Italian Excel: ; and decimal comma
    with open(out, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, delimiter=delimiter)
        writer.writerow([_cella(c) for c in (*columns, *(c[0] for c in cols), "errore")])  # it: column of the results file
        for r in results:
            answers = r.get("answers") or {}
            cells = [r["row"].get(c, "") for c in columns]
            for _, qname, pick, numeric in cols:
                try:
                    value = pick(answers[qname]) if qname in answers else ""
                except (KeyError, IndexError, TypeError):
                    value = ""
                cells.append(fmt(value, numeric))
            writer.writerow([_cella(c) for c in (*cells, r.get("error", ""))])


# ---------------------------------------------------------------- terminal
def _short(a):
    """Answer in short: 87% yes, billing, 1.76 high."""
    if a.get("type") == "predicate":
        return f"{a['probability']:.0%} yes"
    if a.get("type") == "choice":
        return str(a.get("choice"))
    if a.get("type") == "score":
        probs = a.get("probabilities") or []
        i = round(a.get("score") or 0)
        return f"{a['score']:.2f} {probs[i]['label'] if 0 <= i < len(probs) else ''}".strip()
    return a.get("type", "")


def _print_answer(name, a):
    if a.get("type") == "predicate":
        print(f"{name}: {a['probability']:.0%} yes")
    elif a.get("type") == "choice":
        options = ", ".join(f"{p['value']} {p['probability']:.0%}" for p in a["probabilities"])
        print(f"{name}: {a['choice']}  (confidence {a.get('confidence') or 0:.0%}; {options})")
    elif a.get("type") == "score":
        levels = ", ".join(f"{p['label']} {p['probability']:.0%}" for p in a["probabilities"])
        print(f"{name}: {a['score']:.2f} on 0-{len(a['probabilities']) - 1}  "
              f"(confidence {a.get('confidence') or 0:.0%}; {levels})")
    else:
        print(f"{name}: {a}")


# words of the report of the shorter prompt (it: stored values), as they are printed
_WORDS = {"forte": "strong", "media": "medium", "leggera": "light", "singoli": "single",  # it: stored values
          "accettata": "accepted", "cambia": "changes", "soglia": "threshold", "vincoli": "constraints",  # it: stored values
          "errore": "error", "ritirata": "withdrawn", "non_provata": "not tried", "passa": "passes",  # it: stored values
          "esempi": "examples", "riferimento": "reference", "finale": "final check", "veri": "real",  # it: stored values
          "creati": "created", "totale": "total", "riserva": "spare", "fonti": "sources", "rumore": "noise",  # it: stored values
          "tolleranza": "tolerance", "sorvegliate": "watched", "ripeti": "repeats", "passaggi": "passes",  # it: stored values
          "esito": "outcome"}  # it: stored values


def _word(value):
    return _WORDS.get(value, value) or ""


def _print_shortening(report):
    """The table before/after and the totals of a report of shorten_template."""
    for m in report.get("modifiche") or []:
        segno = "x" if m.get("scelta") else " "  # it: key
        print(f"[{segno}] {m['id']:5} {m['unita'][:30]:30} {_word(m.get('livello')):8} {_word(m.get('esito')):11} "
              f"−{m.get('token_tolti') or 0} tokens" + (f"  ({m['motivo']})" if m.get("motivo") else ""))
        for parte in m.get("parti") or []:
            print(f"      before: {parte['prima']}")
            print(f"      after:  {parte['dopo']}")  # it: key
    t = report.get("totali") or {}
    if t:
        print(f"Tokens per call: {t.get('token_prima')} -> {t.get('token_dopo')} (−{t.get('percento')}%)"  # it: keys
              + (f", time {t['ms_prima']} -> {t['ms_dopo']} ms" if t.get("ms_prima") is not None else ""))  # it: key
        v = t.get("verifica") or {}
        print(f"Check: {v.get('chiamate')} calls, {v.get('token')} tokens of the decision model, {v.get('token_llm')} "
              f"of the LLM; it pays for itself after {v.get('pareggio') or '-'} calls")
    f = report.get("finale") or {}
    print(f"Final check: {'passed' if f.get('esito') else 'not passed'} on {f.get('esempi') or 0} examples"
          + ("; changes applied" if report.get("applicato") else ""))
    if f.get("esito") and not report.get("applicato"):
        print(f"Report {report.get('id')}: to apply it "
              f"--shorten-apply {report.get('modulo')}={report.get('id')}:all")  # it: key
    for n in (report.get("avvisi") or []) + (report.get("note") or []):
        print(f"- {n}")


def main():
    for stream in (sys.stdout, sys.stderr):  # a console that cannot print ≥ or ≠ must not make the program fail
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description="LM Studio decision models via HomeDecideck (end-to-end encrypted)")
    p.add_argument("--server", required=True, help="public address, e.g. https://xxxx.shares.zrok.io")
    p.add_argument("--password", help="encryption password (better LMSNET_PASSWORD or the question in the terminal)")
    p.add_argument("--list", action="store_true", help="lists the loaded decision models")
    p.add_argument("--model", help="decision model to use (default: the first loaded one)")
    p.add_argument("--input", help="input to evaluate (if missing it is read from stdin; empty with --image = images only)")
    p.add_argument("--json-input", action="store_true", help="reads --input as JSON (object or list)")
    p.add_argument("--image", action="append", default=[], help="image to evaluate (can be repeated)")
    p.add_argument("--predicate", action="append", default=[], metavar="QUESTION", help="yes/no question (can be repeated)")
    p.add_argument("--choice", metavar="QUESTION", help="choice question, with --options")
    p.add_argument("--options", help="options separated by commas for --choice")
    p.add_argument("--score", metavar="QUESTION", help="score question, with --levels")
    p.add_argument("--levels", help="levels from the lowest to the highest, separated by commas, for --score")
    p.add_argument("--templates", action="store_true", help="lists the saved modules")
    p.add_argument("--run", metavar="MODULE", help="runs a saved module (variables with --var)")
    p.add_argument("--var", action="append", default=[], metavar="NAME=VALUE", help="variable for --run (can be repeated)")
    p.add_argument("--flows", action="store_true", help="lists the saved flows with their consistency check")
    p.add_argument("--flow", metavar="FLOW", help="runs a saved flow (input fields with --var, or --csv)")
    p.add_argument("--csv", metavar="FILE", help="with --run or --flow: runs on each row of the CSV (one column per variable)")
    p.add_argument("--out", metavar="FILE", help="with --csv: file of the results (default FILE_risultati.csv)")
    p.add_argument("--workers", type=int, default=4, help="with --csv: rows run together (default 4, 1 = one at a time)")
    p.add_argument("--optimize", metavar="MODULE", help="speed of the module: tries the divisions of the questions into "
                   "parallel calls with this input (--var, --image, --model) and saves the fastest one")
    p.add_argument("--optimize-auto", metavar="MODULE=yes|no", help="automatic measurement of the speed on or off")
    p.add_argument("--optimize-clear", metavar="MODULE", help="removes the measured speed plans of the module")
    p.add_argument("--shorten", metavar="MODULE", help="shorter prompt: an LLM shortens the texts of the module and the "
                   "decision model verifies them (--var, --model, --llm, --auto, --force); prints before/after and the totals")
    p.add_argument("--llm", help="with --shorten: the LLM that writes the proposals (default: the program's one)")
    p.add_argument("--auto", action="store_true", help="with --shorten: applies the verified changes right away")
    p.add_argument("--force", action="store_true", help="with --shorten: tries even if the estimated gain is small")
    p.add_argument("--shorten-apply", metavar="MODULE=REPORT:p7,p9|all",
                   help="applies the changes of a report of --shorten (a subset is verified again)")
    p.add_argument("--shorten-original", metavar="MODULE", help="goes back to the original text of the module")
    p.add_argument("--shorten-auto", metavar="MODULE=yes|no|config", help="automatic shortening of the module")
    p.add_argument("--json", action="store_true", help="prints the full answers as JSON")
    a = p.parse_args()

    # names of the answers in --json (Italian: whoever reads them keeps finding them), printed in English
    questions = [predicate(f"domanda_{i + 1}" if len(a.predicate) > 1 else "domanda", q)  # it: names of the answers
                 for i, q in enumerate(a.predicate)]
    printed = {"scelta": "choice", "punteggio": "score",  # it: names of the answers
               **{q["name"]: q["name"].replace("domanda", "question") for q in questions}}  # it: names of the answers
    if a.choice:
        if not a.options:
            p.error("--choice needs --options")
        questions.append(choice("scelta", a.choice, [o.strip() for o in a.options.split(",") if o.strip()]))  # it: name
    if a.score:
        if not a.levels:
            p.error("--score needs --levels")
        questions.append(score("punteggio", a.score, [lv.strip() for lv in a.levels.split(",") if lv.strip()]))  # it: name
    if not (a.list or a.templates or a.run or a.flows or a.flow or a.optimize or a.optimize_auto or a.optimize_clear
            or a.shorten or a.shorten_apply or a.shorten_original or a.shorten_auto or questions):
        p.error("give --list, --templates, --run, --flows, --flow, --optimize, --optimize-auto, --optimize-clear, "
                "--shorten, --shorten-apply, --shorten-original, --shorten-auto or at least one question (--predicate, "
                "--choice, --score)")
    apply_name = apply_report = apply_choices = None
    if a.shorten_apply:
        apply_name, sep, rest = a.shorten_apply.partition("=")
        apply_report, sep2, scelte = rest.partition(":")
        if not sep or not apply_report.strip():
            p.error("--shorten-apply wants MODULE=REPORT:p7,p9 or MODULE=REPORT:all")
        scelte = scelte.strip()
        apply_choices = None if not sep2 or scelte in ("", "all", "tutte") else [  # it: accepted value
            c.strip() for c in scelte.split(",") if c.strip()]
    short_auto_name, short_auto = None, None
    if a.shorten_auto:
        short_auto_name, sep, value = a.shorten_auto.partition("=")
        value = value.strip().lower()
        if not sep or value not in ("yes", "si", "sì", "no", "config", "true", "false"):  # it: accepted values
            p.error("--shorten-auto wants MODULE=yes, MODULE=no or MODULE=config")
        yes = value in ("yes", "si", "sì", "true")  # it: accepted values
        short_auto = True if yes else False if value in ("no", "false") else None
    auto_name, auto_value = None, None
    if a.optimize_auto:
        auto_name, sep, value = a.optimize_auto.partition("=")
        if not sep or value.strip().lower() not in ("yes", "si", "sì", "no", "true", "false", "1", "0"):  # it: accepted values
            p.error("--optimize-auto wants MODULE=yes or MODULE=no")
        auto_value = value.strip().lower() in ("yes", "si", "sì", "true", "1")  # it: accepted values
    variables = {}
    for item in a.var:
        name, sep, value = item.partition("=")
        if not sep:
            p.error(f"--var wants NAME=VALUE, not '{item}'")
        variables[name.strip()] = value

    password = a.password or os.environ.get("LMSNET_PASSWORD") or getpass.getpass("Encryption password: ")

    def show(answers, labels=None):
        if a.json:
            print(json.dumps(answers, indent=2, ensure_ascii=False))
        else:
            for name, answer in answers.items():
                _print_answer((labels or {}).get(name, name), answer)
    try:
        dc = DecisionClient(a.server, password)
        if a.list:
            for m in dc.models() or [{"id": "(no decision model loaded)", "decision_type": "", "vision": False}]:
                print(f"{m['id']}  {m['decision_type'] or ''}{'  vision' if m['vision'] else ''}")
        if a.templates:
            for t in dc.templates() or [{"name": "(no saved module)", "variables": [], "description": ""}]:
                variables_text = f"  variables: {', '.join(t['variables'])}" if t["variables"] else ""
                print(f"{t['name']}{'  — ' + t['description'] if t['description'] else ''}{variables_text}")
        if a.flows:
            for fl in dc.flows() or []:
                c = fl["check"]
                state = "ok" if not c["errors"] else f"{len(c['errors'])} errors"
                print(f"{fl['name']}  ({state}, {len(c['warnings'])} warnings)  input: {', '.join(fl['inputs']) or '-'}")
                for e in c["errors"]:
                    print(f"    error: {e['message']}")
                for w in c["warnings"]:
                    print(f"    warning: {w['message']}")
        if a.flow and a.csv:
            def flow_progress(i, total, result):
                print(f"row {i}/{total}" + (f"  error: {result['error']}" if "error" in result else ""), flush=True)
            results, out = dc.run_flow_csv(a.flow, a.csv, a.out, images=a.image, progress=flow_progress, workers=a.workers)
            print(f"Results written in {out} ({len(results)} rows)")
        elif a.flow:
            def step(event):
                if event["event"] != "node" or event["status"] == "running":
                    return
                if "result" in event:
                    detail = "true" if event["result"] else "false"
                elif event.get("reason"):
                    detail = event["reason"]
                elif "outputs" in event:  # HTTP request (with the request that was made) or Read the response
                    request = event.get("request")
                    detail = (f"{request['method']} {request['url']} -> " if request else "") + \
                        ", ".join(f"{k}: {str(v)[:60]}" for k, v in event["outputs"].items()
                                  if k != "risposta" or not request)  # it: output name
                else:
                    detail = ", ".join(f"{k}: {_short(v)}" for k, v in (event.get("answers") or {}).items())
                print(f"  {event['id']}: {event['status']}  {detail}", flush=True)
            final = dc.run_flow(a.flow, variables, images=a.image, on_event=None if a.json else step)
            if a.json:
                print(json.dumps(final, indent=2, ensure_ascii=False))
            else:
                for k, v in final["row"].items():
                    print(f"{k}: {v}")
        if a.run and a.csv:
            def progress(i, total, result):
                print(f"row {i}/{total}" + (f"  error: {result['error']}" if "error" in result else ""), flush=True)
            results, out = dc.run_csv(a.run, a.csv, a.out, images=a.image, model=a.model, progress=progress,
                                      workers=a.workers)
            errors = sum(1 for r in results if "error" in r)
            print(f"Results written in {out} ({len(results)} rows" + (f", {errors} with an error)" if errors else ")"))
        elif a.run:
            show(dc.run(a.run, variables, images=a.image, model=a.model))
        if a.optimize:
            def trial(event):
                if event["event"] == "start":
                    print(f"{event['domande']} questions, at most {event['limiti']['max_gruppi']} calls together "  # it: key
                          f"({event['limiti']['perche']}); {len(event['candidati'])} divisions", flush=True)
            final = dc.optimize_template(a.optimize, variables, images=a.image, model=a.model,
                                         on_event=None if a.json else trial)
            if a.json:
                print(json.dumps(final, indent=2, ensure_ascii=False))
            else:
                print(f"{'division':24} {'calls':>8} {'median':>9} {'samples':>8} {'difference':>10}  outcome")
                for r in final["rapporto"]["prove"]:
                    outcome = "chosen" if r.get("scelta") else ("not valid" if r.get("valida") is False else  # it: key
                                                                "not repeated" if r.get("fuori") else "")
                    ms = f"{r['ms']:.0f} ms" if r.get("ms") is not None else "-"
                    diff = f"{r['diff']:.3f}" if r.get("diff") is not None else "-"
                    print(f"{r['nome'][:24]:24} {r['chiamate']:>8} {ms:>9} {len(r.get('campioni') or []):>8} {diff:>10}"
                          f"  {outcome}{'  ' + r['motivo'] if r.get('motivo') else ''}")
                print(f"Outcome: {final['piano']['motivo']}")
        if a.shorten:
            def shorten_step(event):
                if event["event"] == "start":
                    pot = event.get("potenziale") or {}
                    print(f"{event['modulo']} on {event['modello']}, proposals by {event['modello_llm']}: "  # it: key
                          f"{event['elementi']} texts, estimate −{pot.get('token')} tokens ({pot.get('percento')}%)",
                          flush=True)
                elif event["event"] in ("esempi", "riferimento", "finale"):  # it: names of events
                    print(f"  {_word(event['event'])}: "
                          + ", ".join(f"{_word(k)} {v}" for k, v in event.items() if k != "event"), flush=True)
            report = dc.shorten_template(a.shorten, variables, images=a.image, model=a.model, llm=a.llm, auto=a.auto,
                                         force=a.force, on_event=None if a.json else shorten_step)
            if a.json:
                print(json.dumps(report, indent=2, ensure_ascii=False))
            else:
                _print_shortening(report)
        if a.shorten_apply:
            dc.apply_shortening(apply_name.strip(), apply_choices, report=apply_report.strip())
            print(f"{apply_name.strip()}: changes applied (the original stays: --shorten-original to go back)")
        if a.shorten_original:
            dc.apply_shortening(a.shorten_original, original=True)
            print(f"{a.shorten_original}: back to the original text")
        if a.shorten_auto:
            dc.apply_shortening(short_auto_name.strip(), auto=short_auto)
            print(f"{short_auto_name.strip()}: automatic shortening "
                  + ("on" if short_auto else "off" if short_auto is False else "as in the configuration"))
        if a.optimize_auto:
            dc.set_optimization(auto_name.strip(), auto=auto_value)
            print(f"{auto_name.strip()}: automatic measurement of the speed {'on' if auto_value else 'off'}")
        if a.optimize_clear:
            dc.set_optimization(a.optimize_clear, clear=True)
            print(f"{a.optimize_clear}: speed plans removed")
        if questions:
            text = a.input if a.input is not None else ("" if a.image else sys.stdin.read())
            if a.json_input:
                try:
                    state = json.loads(text)
                except ValueError:
                    p.error("--json-input: the input is not valid JSON")
            else:
                state = text if text.strip() else None
            show(dc.ask(state, questions, a.image, a.model), printed)
    except DecisionError as exc:
        sys.exit(f"Error: {exc}")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
