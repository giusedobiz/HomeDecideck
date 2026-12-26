"""Parts shared by the tool blocks: shape of the values that travel on the wires, numbers, comparisons, names.

The values arrive "raw" from the engine: answers of the modules (dict with type predicate/choice/score), numbers
(HTTP code, tokens, fields that were read), texts (input fields, HTTP responses, written texts)."""
import math
import re

from lingua import port, t

NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\Z")     # names of the inputs (like the {{variables}})
TEXT_MAX = 1024 * 1024                                    # characters handled by a block (like the HTTP response, 1 MB)
SI, NO = "sì", "no"  # it: stored values
SCRITTI = {"sì": SI, "yes": SI, "true": SI, "no": NO, "false": NO}  # it: a yes/no as people write it
BOOL = ("bool", [SI, NO])
MAX_INPUTS = 100


def testo(value):
    """Value as a variable receives it: yes/no answer, chosen option, nearest level; the rest as text."""
    if isinstance(value, dict):
        kind = value.get("type")
        if kind == "predicate":  # without the probability there is no answer: empty, not "no"
            return "" if value.get("probability") is None else SI if value["probability"] >= 0.5 else NO
        if kind == "choice":
            return str(value.get("choice") or "")
        if kind == "score" and value.get("score") is not None:
            probs = value.get("probabilities") or []
            i = round(value.get("score") or 0)
            return str(probs[i]["label"]) if 0 <= i < len(probs) else ""
        return ""
    if value is None:
        return ""
    if isinstance(value, bool):
        return SI if value else NO
    if isinstance(value, float) and value.is_integer():
        return str(int(value))  # like as_text of the engine: 2.0 is "2" in every block
    return str(value)


# 1.500.000 or 1,500,000 (the same separator several times) and 1 500 000 (also with non-breaking spaces): thousands
MIGLIAIA_RE = re.compile(r"[+-]?\d{1,3}([.,])\d{3}(?:\1\d{3})+\Z")
SPAZI_MIGLIAIA_RE = re.compile(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))")


def leggi_numero(scritto):
    """The number written in a text, None if it is not one. One rule for Calculate, Condition, Switch and Loop: a
    separator alone is the decimal one (3,5 and 3.5: so 1.500 is one and a half, not one thousand five hundred); with both,
    the last one is the decimal one (1.500,00 and 1,500.00); the same one repeated separates the thousands (1.500.000)."""
    s = SPAZI_MIGLIAIA_RE.sub("", str(scritto).strip())
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif MIGLIAIA_RE.match(s):
        s = s.replace(",", "").replace(".", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def leggi_percorso(dati, percorso):
    """Value in a JSON with a path like ticket.id, rows.0.state or rows[0].state, rows[-1]: (found, value). One rule for
    the HTTP request, Read the response and the signal of the Loop."""
    cur = dati
    for pezzo in [p for p in re.sub(r"\[(-?\d+)\]", r".\1", str(percorso or "")).split(".") if p]:
        if isinstance(cur, dict) and pezzo in cur:
            cur = cur[pezzo]
        elif isinstance(cur, (list, tuple)) and re.fullmatch(r"-?\d+", pezzo) and -len(cur) <= int(pezzo) < len(cur):
            cur = cur[int(pezzo)]
        else:
            return False, None
    return True, cur


def numero(value, nome):
    """Number for Calculate: yes/no answer of a module -> probability, level -> index (0 the lowest),
    sì/no -> 1/0, text with a decimal comma (3,5 or 1.234,56). Otherwise a readable ValueError."""
    if isinstance(value, dict):
        kind = value.get("type")
        campo = {"predicate": "probability", "score": "score"}.get(kind)
        if campo and value.get(campo) is not None:
            return float(value[campo])
        if kind == "choice":
            raise ValueError(t('{name} is a choice ("{choice}"), not a number', name=nome, choice=value.get('choice')))
        raise ValueError(t("{name} is not a number", name=nome))
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        raw = "" if value is None else str(value)
        s = raw.strip().replace(" ", "")
        if s.casefold() in ("sì", "si", "yes", "vero", "true"):  # it: accepted values
            return 1.0
        if s.casefold() in ("no", "falso", "false"):  # it: accepted values
            return 0.0
        number = leggi_numero(s)
        if number is None:
            raise ValueError(t('{name} is not a number: "{text}"', name=nome, text=raw[:60]))
    if not math.isfinite(number):
        raise ValueError(t("{name} is not a finite number", name=nome))
    return number


def norm(value):
    """To compare texts: without spaces at the ends and without a difference between upper and lower case."""
    return testo(value).strip().casefold()


def si_no(value):
    """SI or NO for a yes/no written in one of the accepted ways (SCRITTI), otherwise None."""
    return SCRITTI.get(norm(value))


def stesso(a, b):
    """Are two values the same value? Between numbers the value counts (200 = 200.0), otherwise the normalized text."""
    ta, tb = testo(a).strip(), testo(b).strip()
    x, y = leggi_numero(ta), leggi_numero(tb)
    if x is not None and y is not None and math.isfinite(x) and math.isfinite(y):
        return x == y
    return ta.casefold() == tb.casefold()


def uguali(a, b):
    """Like stesso, and a stored sì/no is also equal to yes/no and true/false."""
    ta, tb = norm(a), norm(b)
    return stesso(a, b) or SCRITTI.get(ta) == tb or SCRITTI.get(tb) == ta


def wire_kind(kind, domain):
    """Type of an output as it arrives at a text input: a yes/no answer becomes sì/no, a level its name."""
    if kind == "predicate":
        return BOOL
    if kind == "score":
        return ("choice", list(domain or []))
    return (kind, list(domain) if domain else None)


def names(value, what):
    """List of names (inputs of Merge and Calculate) as they are written: the check looks at names and repetitions."""
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_INPUTS:
        raise ValueError(t("{what}: a list of names (at most {n})", what=what, n=MAX_INPUTS))
    return [str(v).strip() for v in value if str(v).strip()]


def fixed_values(value, what):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(t("{what}: the fixed values must be written as {{name: value}}", what=what))
    return {str(k): str(v) for k, v in value.items()}


def flag(value):
    return value in (True, "true", "yes", "sì", "si", 1, "1")  # it: accepted values


def stato(res):
    """State column of the CSV: run, skipped or the error."""
    return {"done": "eseguito", "skipped": "saltato"}.get(res.get("status"),  # it: stored values
                                                          f"errore: {res.get('reason', '')}")  # it: stored value


def check_names(inputs, title, result):
    """Names of the inputs: valid and different from each other."""
    seen = set()
    for name in inputs:
        if not NAME_RE.match(name):
            result.append(("error", t('{name}: the name "{input}" of an input must have only letters, numbers and _, '
                                      "without spaces and without a number at the start", name=title, input=name)))
        elif name in seen:
            result.append(("error", t("{name}: there are two inputs {input}, the names must be different", name=title,
                                      input=name)))
        seen.add(name)


def check_sources(inputs, title, sources, fixed, fields, result, fissi=()):
    """Every input receives a wire, has a fixed value or takes the input field with the same name. fissi: the inputs whose
    name belongs to the block (not written by the user), shown in the language of the reader."""
    for name in inputs:
        if name in sources:
            continue
        shown = port(name) if name in fissi else name
        if str(fixed.get(name, "")).strip():
            result.append(("info", t('{name}: {input} has the fixed value "{value}"', name=title, input=shown,
                                     value=fixed[name])))
        elif name in fields:
            result.append(("info", t("{name}: {input} takes the input field with the same name", name=title, input=shown)))
        else:
            result.append(("error", t("{name}: the input {input} receives no value (connect an output, write a fixed value "
                                      "or add the field to the input)", name=title, input=shown)))
