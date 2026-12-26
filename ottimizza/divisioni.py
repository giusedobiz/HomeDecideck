"""Splits of the questions of a module into groups (one call per group) and the limits of the model.

    catena       the sequence asked for by the user: 8 -> 7 + 1 -> 6 + 1 + 1 -> ... -> 8 x 1 (the most expensive
                 questions go alone first)
    bilanciata   g groups of similar cost (LPT assignment: the most expensive question to the lightest group)
    max_gruppi   how many calls fit together: parallel slots of the model and shared context
All pure: no call to LM Studio."""
import json
import math

import pezzi
from lingua import number, t

__all__ = ["EXTRA_OPZIONE", "PARALLEL_IGNOTO", "PER_TOKEN", "costi", "caratteri", "frazione_domande",  # it: names
           "token_stimati",
           "max_gruppi", "bilanciata", "catena", "divisioni", "riduci", "nome_divisione", "forma", "fmt_int", "fmt_ms",
           "fmt_num"]

EXTRA_OPZIONE = 40   # extra characters for every option or level: every option is a probability to compute
PARALLEL_IGNOTO = 4  # parallel requests when LM Studio does not tell them
PER_TOKEN = 3.5      # characters per token when the answer does not carry the usage


def _dumps(value):
    return json.dumps(value, ensure_ascii=False)


def fmt_int(n):
    """Thousands separated the way the language of the program does: 8,192 in English, 8.192 in Italian."""
    return number(f"{int(round(n)):,}")


def fmt_num(x, decimali=1, segno=""):
    """Decimal point in English, comma in Italian. segno "+": the sign also on positive numbers."""
    return number(f"{x:{segno}.{decimali}f}")


def fmt_ms(ms):
    if ms is None:
        return "?"
    return f"{round(ms)} ms" if ms < 1000 else fmt_num(ms / 1000) + " s"


def costi(req):
    """{name: estimated cost} of the System One questions: characters of the question (instructions and criteria) plus
    EXTRA_OPZIONE for every option or level."""
    out = {}
    for nome, q in ((req or {}).get("questions") or {}).items():
        q = q if isinstance(q, dict) else {}
        criteri = q.get("criteria")
        opzioni = len(criteri) if q.get("type") in ("choice", "score") and isinstance(criteri, (dict, list)) else 0
        out[nome] = len(_dumps({nome: q})) + EXTRA_OPZIONE * opzioni
    return out


def caratteri(req):
    """Characters of the request without the images (the text the model reads again in every call)."""
    return len(_dumps({k: v for k, v in (req or {}).items() if k != "images"}))


def frazione_domande(req):
    """Share of the request taken by the questions (the one that is split among the groups)."""
    totale = caratteri(req)
    return min(1.0, len(_dumps((req or {}).get("questions") or {})) / totale) if totale else 0.0


def token_stimati(req, risultato=None):
    """(tokens of a request, characters per token). System One declares the text once per question (measured on
    d1-3b: 8 questions -> 26,320 input tokens = 8 x 3,290; span-02 the same), so the tokens of ONE request are
    input_tokens / questions; if the program has already corrected them (consumi.usage_reale: there is
    input_tokens_dichiarati) they are right as they are. Without usage or with an odd value: characters / PER_TOKEN."""
    car = caratteri(req)
    usage = (risultato or {}).get("usage") if isinstance(risultato, dict) else None
    n = len((req or {}).get("questions") or {}) or 1
    tok = (usage or {}).get("input_tokens") if isinstance(usage, dict) else None
    if isinstance(tok, (int, float)) and not isinstance(tok, bool) and tok > 0:
        uno = tok if "input_tokens_dichiarati" in usage else tok / n
        per = car / uno
        if 1.5 <= per <= 8:
            return uno, per
    return car / PER_TOKEN, PER_TOKEN


def max_gruppi(n, limiti, token, frazione, pezzi_=False):
    """(how many calls together at most, why). The text (and the images) is repeated in every group, the questions
    are split; the context of LM Studio is shared among the running requests (pezzi.FILL of margin)."""
    limiti = limiti or {}
    slot = limiti.get("parallel") or PARALLEL_IGNOTO
    contesto = limiti.get("context")
    g_ctx, ctx_pieno, consiglio = n, "", ""
    if contesto and pezzi_:
        g_ctx = max(1, min(pezzi.PARALLEL, round(contesto / pezzi.PIECE_TOKENS)))
        ctx_pieno = t("text split into pieces: in the context of {ctx} tokens the requests together are at most {n}",
                      n=g_ctx, ctx=fmt_int(contesto))
    elif contesto and token:
        testo = max(1.0, token * (1 - frazione))
        domande = token * frazione
        g_ctx = max(0, math.floor((contesto * pezzi.FILL - domande) / testo))
        ctx_pieno = (t("limited by the shared context: {n} requests of ~{tok} tokens in {ctx}", n=g_ctx, tok=fmt_int(token),
                       ctx=fmt_int(contesto)) if g_ctx >= 2 else
                     t("the text (~{tok} tokens) takes almost the whole shared context ({ctx}): one request at a time",
                       tok=fmt_int(token), ctx=fmt_int(contesto)))
        voluti = min(n, slot)
        if g_ctx < voluti:
            serve = 1 << max(0, math.ceil(math.log2((testo * voluti + domande) / pezzi.FILL)))
            consiglio = t("; with context {ctx} there would be room for {n} calls together (Model settings)",
                          ctx=fmt_int(serve), n=voluti)
    g = max(1, min(n, slot, g_ctx))
    if n < 2:
        perche = t("only one question: nothing to split")
    elif g >= n:
        perche = t("{n} questions, {slot} parallel requests, enough context", n=n, slot=slot)
    elif g_ctx < min(n, slot):
        perche = ctx_pieno + consiglio
    elif slot < 2:
        perche = t("the model accepts one request at a time (parallel requests 1)")
    else:
        perche = t("limited by the parallel requests of the model ({slot})", slot=slot)
    return g, perche


def _ordina(gruppi, nomi):
    """Names in the original order inside every group, groups sorted by the first question, no empty groups."""
    pos = {nome: i for i, nome in enumerate(nomi)}
    gruppi = [sorted(g, key=pos.__getitem__) for g in gruppi if g]
    return sorted(gruppi, key=lambda g: pos[g[0]])


def _per_costo(nomi, costi_):
    """From the most expensive question; with equal cost the original order stays."""
    return sorted(nomi, key=lambda nome: -costi_.get(nome, 0))


def bilanciata(nomi, costi_, g):
    """g groups of similar cost (LPT): every question, from the most expensive, goes to the group that costs less so far."""
    nomi = list(nomi)
    g = max(1, min(int(g), len(nomi)))
    gruppi, peso = [[] for _ in range(g)], [0] * g
    for nome in _per_costo(nomi, costi_):
        i = min(range(g), key=lambda k: (peso[k], k))
        gruppi[i].append(nome)
        peso[i] += costi_.get(nome, 0)
    return _ordina(gruppi, nomi)


def catena(nomi, costi_, g_max):
    """[(j, groups)] of the user's chain: the j most expensive questions alone, the others together
    (7 + 1, 6 + 1 + 1, ..., n x 1). It stops when the calls go over g_max."""
    nomi = list(nomi)
    ordine = _per_costo(nomi, costi_)
    out = []
    for j in range(1, len(nomi)):
        if j + 1 > g_max:
            break
        sole, resto = ordine[:j], [x for x in nomi if x not in ordine[:j]]
        out.append((j, _ordina([resto] + [[x] for x in sole], nomi)))
    return out


def forma(gruppi):
    """Canonical form (the same split written in another order = the same form)."""
    return tuple(sorted(tuple(sorted(g)) for g in gruppi))


def nome_divisione(gruppi, tipo):
    """"one call", "7 + 1", "8 × 1", "4 groups (2+2+2+2)"."""
    if tipo == "una" or len(gruppi) <= 1:  # it: stored value
        return t("one call")
    misure = sorted((len(g) for g in gruppi), reverse=True)
    if all(m == 1 for m in misure):
        return f"{len(misure)} × 1"
    if tipo == "catena":
        return " + ".join(str(m) for m in misure)
    return t("{n} groups ({sizes})", n=len(misure), sizes="+".join(str(m) for m in misure))


def divisioni(nomi, costi_, g_max):
    """[one call, chain..., balanced...] without duplicates (with the same form the first stays). Every candidate is
    {"id", "nome", "tipo": "una"|"catena"|"bilanciata", "chiamate", "gruppi"}."""
    nomi = list(nomi)
    proposte = [("una", [list(nomi)])]  # it: stored value
    proposte += [("catena", gruppi) for _, gruppi in catena(nomi, costi_, g_max)]
    proposte += [("bilanciata", bilanciata(nomi, costi_, g)) for g in range(2, min(g_max, len(nomi)) + 1)]
    out, viste = [], set()
    for tipo, gruppi in proposte:
        f = forma(gruppi)
        if f in viste:
            continue
        viste.add(f)
        out.append({"id": len(out), "nome": nome_divisione(gruppi, tipo), "tipo": tipo, "chiamate": len(gruppi),
                    "gruppi": gruppi})
    return out


def riduci(gruppi, massimo, costi_):
    """At most `massimo` groups: the two groups that cost less are merged, again and again. The original order of the
    questions is the one of costi_ (built from the request)."""
    gruppi = [list(g) for g in gruppi if g]
    ordine = list(costi_) + [n for g in gruppi for n in g if n not in costi_]
    if massimo >= len(gruppi):
        return gruppi
    if massimo <= 1:
        return _ordina([[n for g in gruppi for n in g]], ordine)
    while len(gruppi) > massimo:
        pesi = sorted(range(len(gruppi)), key=lambda i: (sum(costi_.get(n, 0) for n in gruppi[i]), i))
        a, b = sorted(pesi[:2])
        gruppi[a] = gruppi[a] + gruppi[b]
        del gruppi[b]
    return _ordina(gruppi, ordine)
