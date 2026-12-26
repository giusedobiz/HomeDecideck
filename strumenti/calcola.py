"""Calculate block: a formula with the names of the inputs (+ - * / %, parentheses, min max media somma arrotonda abs).

No free code: the formula is read with ast and evaluated only if it contains the allowed parts; even from the
page reachable from the Internet nothing else can be run. Output: risultato (number)."""
import ast
import math

from lingua import N_, t

from . import comune

TYPE, TITLE = "calc", "calcola"  # it: stored name
LENIENT = BRANCHES = False
FORMULA_MAX = 500
FUNCS = {"min": (1, None), "max": (1, None), "media": (1, None), "somma": (1, None),  # it: names used in the formulas
         "arrotonda": (1, 2), "abs": (1, 1)}
OPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
       ast.Div: lambda a, b: a / b, ast.Mod: lambda a, b: a % b}
HELP = N_("use + - * / %, parentheses, numbers, the names of the inputs and min max media (average) somma (sum) "
          "arrotonda (round) abs")


def clean(n):
    return {"inputs": comune.names(n.get("inputs"), t("Calculate: inputs")),
            "formula": str(n.get("formula") or "")[:FORMULA_MAX * 4],
            "values": comune.fixed_values(n.get("values"), t("Calculate"))}


def inputs(node):
    return node["inputs"]


def outputs(node, sources):
    return {"risultato": ("number", None)}  # it: output name


def analyze(formula, names):
    """Errors of the formula (texts for the user) and names of the inputs it uses."""
    if not formula.strip():
        return [t("write the formula, for example urgency * 2 + refund")], set()
    if len(formula) > FORMULA_MAX:
        return [t("the formula is too long (at most {n} characters)", n=FORMULA_MAX)], set()
    try:
        tree = ast.parse(formula.strip(), mode="eval")
    except SyntaxError as exc:
        return [t("the formula is not written correctly ({error}, character {at})", error=exc.msg,
                  at=exc.offset or '?')], set()
    errors, used = [], set()

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            return visit(node.left), visit(node.right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return visit(node.operand)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return None
        if isinstance(node, ast.Name):
            if node.id in FUNCS:
                errors.append(t("{name} is a function: write it with the parentheses, e.g. {name}(a, b)", name=node.id))
            elif node.id not in names:
                errors.append(t('"{name}" is not an input of the block (inputs: {inputs})', name=node.id,
                                inputs=', '.join(names) or t("none##inputs")))
            else:
                used.add(node.id)
            return None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCS:
            low, high = FUNCS[node.func.id]
            if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
                errors.append(t("{name}: write only the values in the parentheses, separated by commas",
                                name=node.func.id))
            elif len(node.args) < low or (high is not None and len(node.args) > high):
                quanti = low if low == high else t("{low} to {high}", low=low, high=high) if high else \
                    t("at least {n}", n=low)
                errors.append(t("{name} needs {n} value", name=node.func.id, n=quanti) if (high or low) == 1 else
                              t("{name} needs {n} values", name=node.func.id, n=quanti))
            for a in node.args:
                visit(a)
            return None
        what = ast.get_source_segment(formula.strip(), node) or type(node).__name__
        errors.append(t('"{what}" is not allowed: {help}', what=what[:40], help=t(HELP)))
        return None
    visit(tree)
    return errors, used


def evaluate(formula, numbers):
    """Value of the formula (already checked with analyze) with the inputs as numbers."""
    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.BinOp):
            a, b = ev(node.left), ev(node.right)
            if isinstance(node.op, (ast.Div, ast.Mod)) and b == 0:
                raise ValueError(t("division by zero"))
            return OPS[type(node.op)](a, b)
        if isinstance(node, ast.UnaryOp):
            return -ev(node.operand) if isinstance(node.op, ast.USub) else ev(node.operand)
        if isinstance(node, ast.Constant):
            return float(node.value)
        if isinstance(node, ast.Name):
            return numbers[node.id]
        args = [ev(a) for a in node.args]
        name = node.func.id
        if name == "arrotonda":  # it: name used in the formulas
            return float(round(args[0], int(args[1]) if len(args) > 1 else 0))
        if name == "abs":
            return abs(args[0])
        if name == "media":
            return sum(args) / len(args)
        return {"min": min, "max": max, "somma": sum}[name](args)  # it: names used in the formulas
    try:
        value = ev(ast.parse(formula.strip(), mode="eval"))
    except OverflowError:
        raise ValueError(t("the result is too large")) from None
    if not math.isfinite(value):
        raise ValueError(t("the result is too large"))
    return int(value) if value.is_integer() and abs(value) < 1e15 else round(value, 10)


def check(node, title, sources, fixed, fields):
    result = []
    comune.check_names(node["inputs"], title, result)
    errors, used = analyze(node["formula"], [n for n in node["inputs"] if comune.NAME_RE.match(n)])
    result += [("error", f"{title}: {e}") for e in errors]
    comune.check_sources(node["inputs"], title, sources, fixed, fields, result)
    for name in node["inputs"]:
        kind = sources.get(name, ("text", None))[0]
        if kind == "choice":
            result.append(("error", t("{name}: {input} receives a choice, not a number (use Transform text with a table "
                                      "to give it a value)", name=title, input=name)))
        elif name in sources and kind == "text":
            result.append(("info", t("{name}: {input} receives a text: it must contain a number (3.5 or 3,5)", name=title,
                                     input=name)))
        if not errors and name not in used and comune.NAME_RE.match(name):
            result.append(("warning", t("{name}: the input {input} is not used in the formula", name=title, input=name)))
        elif name not in sources and str(fixed.get(name, "")).strip():
            try:
                comune.numero(fixed[name], name)
            except ValueError as exc:
                result.append(("error", f"{title}: {exc}"))
    if not errors:
        result.append(("info", t("{name}: result = {formula}", name=title, formula=node["formula"].strip())))
    return result


def run(node, arrived, sources):
    errors, used = analyze(node["formula"], node["inputs"])
    if errors:
        raise ValueError(errors[0])
    numeri = {name: comune.numero(arrived.get(name), name) for name in used}
    return {"risultato": evaluate(node["formula"], numeri)}  # it: output name


def row(node, title, res):
    return {f"{title}.stato": comune.stato(res),
            f"{title}.risultato": (res.get("outputs") or {}).get("risultato", "")}  # it: output name
