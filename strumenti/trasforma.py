"""Transform text block: one operation on the text it receives (extract, replace, upper case, clean, truncate,
conversion table). Outputs: testo (the result) and trovato (sì/no: the expression or the table found
something; for the other operations, the text has changed)."""
import functools
import re

from lingua import N_, t, tn

from . import comune

try:  # the regex module releases the GIL and accepts a maximum time: a slow expression does not block the program
    import regex as RE_ENGINE
    HAS_TIMEOUT = True
except ImportError:  # without it: re of the standard library, and the check refuses the risky expressions
    RE_ENGINE, HAS_TIMEOUT = re, False
REGEX_TIMEOUT = 2.0  # seconds for a search or a replacement
# a group with a quantifier inside and one right after, like (a+)+ or (\w+\s?)*: with re it may never end
NESTED_RE = re.compile(r"\((?:[^()\\]|\\.)*[+*}](?:[^()\\]|\\.)*\)[+*{]")

TYPE, TITLE = "transform", "trasforma"  # it: stored name
LENIENT = BRANCHES = False
INPUT = "testo"  # it: input name
OPS = ("extract", "replace", "upper", "lower", "title", "clean", "truncate", "map")
OP_TEXT = {"extract": N_("extract"), "replace": N_("replace"), "upper": N_("upper case"), "lower": N_("lower case"),
           "title": N_("capitalize each word"), "clean": N_("clean spaces"), "truncate": N_("truncate"),
           "map": N_("conversion table")}
FALLBACKS = ("empty", "original")
PATTERN_MAX = 500
DEFAULT_LENGTH = 200


def clean(n):
    op = str(n.get("op") or "").lower()
    if op not in OPS:
        raise ValueError(t("Transform text: invalid operation ({ops})", ops=', '.join(OPS)))
    try:
        length = int(float(n.get("length") or DEFAULT_LENGTH))
        length = min(max(length, 1), comune.TEXT_MAX)
    except (TypeError, ValueError, OverflowError):  # "inf" and 1e999 too
        length = DEFAULT_LENGTH
    table = n.get("table") or []
    if isinstance(table, dict):
        table = list(table.items())
    if not isinstance(table, list) or not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in table) or len(table) > 500:
        raise ValueError(t("Transform text: the table is a list of pairs [value, result] (at most 500)"))
    fallback = n.get("fallback") if n.get("fallback") in FALLBACKS else "empty"
    return {"op": op, "pattern": str(n.get("pattern") or ""), "regex": comune.flag(n.get("regex")),
            "ignore_case": comune.flag(n.get("ignore_case")), "replacement": str(n.get("replacement") or ""),
            "length": length, "table": [[str(k), str(v)] for k, v in table], "fallback": fallback,
            "values": comune.fixed_values(n.get("values"), t("Transform text"))}


def inputs(node):
    return [INPUT]


def outputs(node, sources):
    return {"testo": ("text", None), "trovato": comune.BOOL}  # it: output names


def _uses_regex(node):
    return node["op"] == "extract" or (node["op"] == "replace" and node["regex"])


def _compile(pattern, ignore_case):
    return _compile_with(RE_ENGINE, pattern, ignore_case)


@functools.lru_cache(maxsize=256)
def _compile_with(engine, pattern, ignore_case):
    return engine.compile(pattern, engine.I if ignore_case else 0)


REGEX_ERRORS = tuple({re.error, getattr(RE_ENGINE, "error", re.error)})


def _timed(call, pattern, *args):
    """Search or replacement with the maximum time (with the regex module): beyond it, an error of the block."""
    try:
        return call(*args, timeout=REGEX_TIMEOUT) if HAS_TIMEOUT else call(*args)
    except TimeoutError:
        raise ValueError(t('the expression "{pattern}" takes more than {s} s on this text: simplify it (avoid repeated '
                           "groups like (a+)+)", pattern=pattern[:60], s=f"{REGEX_TIMEOUT:g}")) from None


def _capitalize(text):
    """Capital letters only after a space: "l'ordine" stays "L'ordine" (not "L'Ordine" like str.title)."""
    return re.sub(r"\S+", lambda m: m.group(0)[:1].upper() + m.group(0)[1:].lower(), text)


def check(node, title, sources, fixed, fields):
    result = []
    if INPUT not in sources:
        if str(fixed.get(INPUT, "")).strip():
            result.append(("info", t('{name}: it transforms the fixed text "{text}"', name=title,
                                     text=fixed[INPUT][:60])))
        elif INPUT in fields:
            result.append(("info", t("{name}: it transforms the input field {field}", name=title, field=INPUT)))
        else:
            result.append(("error", t("{name}: it receives no text (connect an output or write a fixed text)",
                                      name=title)))
    op = node["op"]
    if op in ("extract", "replace"):
        if not node["pattern"]:
            result.append(("error", t("{name}: write what to look for", name=title)))
        elif len(node["pattern"]) > PATTERN_MAX:
            result.append(("error", t("{name}: what to look for is too long (at most {n} characters)", name=title,
                                      n=PATTERN_MAX)))
        elif _uses_regex(node):
            try:
                compiled = _compile(node["pattern"], node["ignore_case"])
            except REGEX_ERRORS as exc:
                result.append(("error", t('{name}: the expression "{pattern}" is not valid ({error})', name=title,
                                          pattern=node['pattern'][:60], error=getattr(exc, 'msg', exc))))
            else:
                if not HAS_TIMEOUT and NESTED_RE.search(node["pattern"]):
                    result.append(("error", t('{name}: the expression "{pattern}" has a repeated group with another '
                                              "repetition inside (like (a+)+): on long texts it may never end. Simplify "
                                              "it, or install the regex module (python -m pip install regex)", name=title,
                                              pattern=node['pattern'][:60])))
                if op == "replace":
                    error = _replacement_error(compiled, node["replacement"])
                    if error:
                        result.append(("error", t('{name}: the replacement "{text}" is not valid ({error})', name=title,
                                                  text=node['replacement'][:60], error=error)))
    if op == "map":
        if not node["table"]:
            result.append(("error", t("{name}: the table is empty, add at least one row value → result", name=title)))
        seen = {}
        for key, _ in node["table"]:
            k = comune.norm(key)
            if not k:
                result.append(("error", t("{name}: a row of the table has no value to look for", name=title)))
            elif k in seen:
                result.append(("error", t('{name}: "{first}" and "{second}" in the table are the same value', name=title,
                                          first=seen[k], second=key)))
            seen.setdefault(k, key)
    result.append(("info", f"{title}: {t(OP_TEXT[op])}"))
    return result


def _replacement_error(compiled, replacement):
    """Error of the replacement template (\\2 without the second group, \\q...) without waiting for a text that matches."""
    groups, names = compiled.groups, set(compiled.groupindex)
    # octal codes (\0, \012, \101: for re and regex they are characters, not groups); \xhh \uhhhh \Uhhhhhhhh \N{name} only
    # with the regex module (HAS_TIMEOUT), which can replace them
    trovati = re.finditer(r"\\(?:g<([^>]*)>|(0[0-7]{0,2}|[0-7]{3})|(x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}"
                          r"|N\{[^}]+\})|(\d{1,2})|(.)|$)", replacement)
    for m in trovati:
        name, ottale, codice, number, other = m.groups()
        if ottale is not None:
            continue
        if codice is not None:
            if not HAS_TIMEOUT:
                return t("\\{code}: code not available here (write the character as it is)", code=codice[0])
            continue
        if name is not None:
            if not (name.isdigit() and int(name) <= groups) and name not in names:
                return t('the group "{group}" does not exist', group=name)
        elif number is not None:
            if int(number) > groups:
                return tn("\\{number}: the expression has {n} group", "\\{number}: the expression has {n} groups", groups,
                          number=number)
        elif other is None:
            return t("\\ at the end")
        elif other not in "\\nrtfvab":
            return t("\\{code} is not a valid code (write \\\\ for a backslash)", code=other)
    return None


def run(node, arrived, sources):
    text = comune.testo(arrived.get(INPUT, ""))[:comune.TEXT_MAX]
    op = node["op"]
    if op == "extract":
        compiled = _compile(node["pattern"], node["ignore_case"])
        m = _timed(compiled.search, node["pattern"], text)
        if not m:
            return {"testo": "", "trovato": comune.NO}  # it: output names
        return {"testo": (m.group(1) if m.re.groups else m.group(0)) or "", "trovato": comune.SI}  # it: output names
    if op == "replace":
        pattern = node["pattern"] if node["regex"] else re.escape(node["pattern"])
        replacement = node["replacement"] if node["regex"] else node["replacement"].replace("\\", "\\\\")
        try:
            out, count = _timed(_compile(pattern, node["ignore_case"]).subn, node["pattern"], replacement, text)
        except (*REGEX_ERRORS, IndexError) as exc:
            raise ValueError(t("invalid replacement ({error})", error=exc)) from None
        return {"testo": out[:comune.TEXT_MAX], "trovato": comune.SI if count else comune.NO}  # it: output names
    if op == "map":
        table = {comune.norm(k): v for k, v in reversed(node["table"])}  # with repeated keys the first one counts
        if comune.norm(text) in table:
            return {"testo": table[comune.norm(text)], "trovato": comune.SI}  # it: output names
        return {"testo": text if node["fallback"] == "original" else "", "trovato": comune.NO}  # it: output names
    out = {"upper": text.upper(), "lower": text.lower(), "title": _capitalize(text), "clean": " ".join(text.split()),
           "truncate": text[:node["length"]]}[op]
    return {"testo": out, "trovato": comune.SI if out != text else comune.NO}  # it: output names


def row(node, title, res):
    outputs_ = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), f"{title}.testo": str(outputs_.get("testo", ""))[:500],  # it: output names
            f"{title}.trovato": outputs_.get("trovato", "")}  # it: output name
