"""Merge block: puts several values together or joins the branches of a condition or of Switch.

Modes: first (first available: the first input, in order, that arrived from a block that ran; outputs valore and da),
text (a text with the {{variables}}, which are the inputs; output testo), json (an object {name: value}; output json).
It runs if at least one input arrives (the engine decides it with LENIENT): the skipped branches count as empty in the
text and null in the JSON. An input without a wire but with a fixed value is always available (the fallback in first)."""
import json
import re

from lingua import t

from . import comune

TYPE, TITLE = "merge", "unisci"  # it: stored name
LENIENT = True
BRANCHES = False
MODES = ("first", "text", "json")
VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def clean(n):
    mode = str(n.get("mode") or "first").lower()
    if mode not in MODES:
        raise ValueError(t("Merge: invalid mode (first, text or json)"))
    return {"mode": mode, "inputs": comune.names(n.get("inputs"), t("Merge: inputs")),
            "template": str(n.get("template") or "")[:comune.TEXT_MAX],
            "values": comune.fixed_values(n.get("values"), t("Merge"))}


def inputs(node):
    if node["mode"] == "text":
        found = []
        for m in VAR_RE.finditer(node["template"]):
            if m.group(1) not in found:
                found.append(m.group(1))
        return found
    return node["inputs"]


def IMMAGINI(node):  # noqa: N802 - same name as the attribute of the other blocks, here a function of the node
    """In first mode every input accepts an image: Merge joins two branches that give a photo."""
    return tuple(node.get("inputs") or ()) if node.get("mode") == "first" else ()


def riserva(node):
    """In first mode an input that does not arrive (skipped branch, failed block) is expected: the next one goes on."""
    return node["mode"] == "first"


def _common(kinds):
    """Common type of several sources (after the conversion to text): same options -> kept, numbers -> number,
    all images -> image."""
    if kinds and all(k == "image" for k, _ in kinds):
        return ("image", None)
    if kinds and all(k == "number" for k, _ in kinds):
        return ("number", None)
    if kinds and all(k in ("choice", "bool") and d for k, d in kinds):
        union = []
        for _, d in kinds:
            union += [v for v in d if v not in union]
        return ("bool", union) if set(union) <= {comune.SI, comune.NO} else ("choice", union)
    return ("text", None)


# a written number: 12, -3,5, 1.234,56 (like mergeCommon in the page)
NUMERO_FISSO = re.compile(r"[+-]?(\d+([.,]\d+)?|\d{1,3}([.,]\d{3})+([.,]\d+)?)")


def outputs(node, sources):
    if node["mode"] == "text":
        return {"testo": ("text", None)}  # it: output name
    if node["mode"] == "json":
        return {"json": ("text", None)}
    kinds = []
    for name in node["inputs"]:
        if name in sources:
            kinds.append(comune.wire_kind(*sources[name]))
        elif str(node["values"].get(name, "")).strip():
            fisso = str(node["values"][name]).strip()
            # a numeric fixed value stays a number (Calculate accepts it), a text (sì/no too) is one more possible
            # value: the same rule as the page (mergeCommon in strumento-unisci.js)
            kinds.append(("number", None) if NUMERO_FISSO.fullmatch(fisso) else ("choice", [fisso]))
        else:
            kinds.append(("text", None))
    return {"valore": _common(kinds), "da": ("choice", list(node["inputs"]))}  # it: output names


def check(node, title, sources, fixed, fields):
    result = []
    names = inputs(node)
    if node["mode"] == "text":
        if not node["template"].strip():
            result.append(("error", t("{name}: write the text to compose, with the {{{{variables}}}}", name=title)))
        elif not names:
            result.append(("warning", t("{name}: the text has no {{{{variables}}}}, it always comes out the same",
                                        name=title)))
        for dentro in re.findall(r"\{\{(.*?)\}\}", node["template"]):
            nome = dentro.split("|", 1)[0].strip()
            if not comune.NAME_RE.match(nome):
                result.append(("error", t("{name}: {{{{{variable}}}}} is not a valid variable (letters, numbers and _, "
                                          "without spaces, not a number at the start)", name=title, variable=dentro)))
    elif not names:
        result.append(("error", t('{name}: no input: pull a wire onto the "new input" dot', name=title)))
    comune.check_names(names, title, result)
    comune.check_sources(names, title, sources, fixed, fields, result)
    if node["mode"] == "first" and len(names) == 1:
        result.append(("info", t("{name}: with only one input it passes that value on", name=title)))
    if node["mode"] == "first" and len(names) > 1:
        result.append(("info", t("{name}: it passes the first available among {names}", name=title,
                                 names=', '.join(names))))
    return result


def _json_value(value):
    if isinstance(value, bool):
        return comune.SI if value else comune.NO
    if isinstance(value, (int, float)):
        return value
    testo = comune.testo(value)
    pulito = testo.strip()
    if pulito[:1] in ("[", "{") and pulito[-1:] in ("]", "}"):  # the sentences of Speech, the turns of a Call...
        try:
            return json.loads(pulito)  # a real list or object, not its text
        except ValueError:
            pass
    return testo


def run(node, arrived, sources):
    if node["mode"] == "first":
        for name in node["inputs"]:
            if name in arrived:
                value = arrived[name]
                valore = value if isinstance(value, (int, float)) and not isinstance(value, bool) else comune.testo(value)
                return {"valore": valore, "da": name}  # it: output names
        return {"valore": "", "da": ""}  # it: output names
    if node["mode"] == "text":
        out = VAR_RE.sub(lambda m: comune.testo(arrived.get(m.group(1))), node["template"])
        return {"testo": out[:comune.TEXT_MAX]}  # it: output name
    obj = {name: _json_value(arrived[name]) if name in arrived else None for name in node["inputs"]}
    return {"json": json.dumps(obj, ensure_ascii=False)}


def row(node, title, res):
    outputs_ = res.get("outputs") or {}
    names = {"first": ("valore", "da"), "text": ("testo",), "json": ("json",)}[node["mode"]]  # it: output names
    return {f"{title}.stato": comune.stato(res), **{
        f"{title}.{k}": str(outputs_.get(k, ""))[:500] if k != "valore" else outputs_.get(k, "")  # it: output name
        for k in names}}
