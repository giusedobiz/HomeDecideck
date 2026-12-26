"""Texts longer than the model's context: automatic division into pieces and merging of the answers.

When LM Studio answers «request (N tokens) exceeds the available context size (M tokens)», the input does not fit even by
itself (d1-3b goes up to 32,768 tokens). Then the longest string of the input (the code, the text, the longest message of a
conversation) is divided by lines, with a few lines of overlap, each piece is evaluated and the answers are merged with
questions of the kind "is it anywhere in here?" in mind:
    yes/no   the highest probability among the pieces
    level    the highest level
    choice   the option with the highest probability in any piece
The merged answer also says into how many pieces and, for each question, which piece decided it (lines a-b of N).

Speed: the context of LM Studio is shared among the parallel requests, so the pieces are made of the right size for TOGETHER of
them to fit with a margin (d1-3b: 4 pieces of ~7,400 tokens in 32,768), instead of sending 8 and seeing half of them come back
with «Context size has been exceeded». And the limit of a model is remembered (KNOWN): from the second time on a text that does
not fit is divided right away, without the first send that is bound to fail. This holds only when it is certain: the same text
already refused, or a text too long even counting PER_TOKEN_OTTIMISTA characters per token. The characters per token change from
one text to another (numbers ~2, code ~3, prose ~4.5): with those of a dense text, a prose that fitted whole ended up divided
into 7 pieces."""
import copy
import hashlib
import json
import re
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

import lingua
from lingua import t

CONTEXT, BATCH = "context", "batch"
TOO_LONG_RES = (  # (tokens of the input, limit of the model)
    (CONTEXT, re.compile(r"request \((\d+) tokens\) exceeds the available context size \((\d+) tokens\)")),
    (BATCH, re.compile(r"input \((\d+) tokens\) is too large to process\. increase the physical batch size "
                       r"\(current batch size: (\d+)\)")),  # Clef reads the input in one go: the limit is the physical batch
)
MESSAGES = {CONTEXT: "request ({0} tokens) exceeds the available context size ({1} tokens)",
            BATCH: "input ({0} tokens) is too large to process. increase the physical batch size (current batch size: {1})"}
BUDGET = 0.75        # part of the limit for one piece: the rest is for the questions and the margin of the estimate
PIECE_TOKENS = 8192  # small pieces: fast and precise, and more of them fit together (context and batch are not raised)
PARALLEL = 8         # pieces evaluated together, at most
FILL = 0.9           # part of the shared context taken by the pieces together: the rest is for the answers and the estimates
KNOWN_MARGIN = 1.05  # divided right away only if estimated over the limit by at least 5%: near the limit it is tried whole
PER_TOKEN_OTTIMISTA = 4.5  # characters per token of a text that makes few: over the limit even so, it certainly does not fit
RIFIUTATI_MAX = 64   # refused texts remembered per model (several modules on the same file)
OVERLAP_LINES = 15   # lines repeated at the start of the next piece: a construct across the cut is not lost
OVERLAP_MAX = 0.1    # but at most this part of the piece: with long paragraphs 15 lines were almost the whole piece
MAX_PIECES = 64
MAX_DEPTH = 2        # a piece still too long (optimistic estimate) is divided again, at most twice
MIN_PIECE = 1000     # characters: below that the questions take almost the whole context and dividing is of no use


def too_long(text):
    """(tokens of the input, limit: context or physical batch) from the message of LM Studio, or None."""
    for _, pattern in TOO_LONG_RES:
        m = pattern.search(str(text or ""))
        if m:
            return int(m.group(1)), int(m.group(2))
    return None


def kind_of(text):
    """CONTEXT (shared context, d1) or BATCH (physical batch, Clef) from the message of LM Studio, or None."""
    return next((kind for kind, pattern in TOO_LONG_RES if pattern.search(str(text or ""))), None)


def piece_tokens(context, kind=CONTEXT, quota=1):
    """(tokens of a piece, pieces together). With the shared context the pieces together must all fit, with a margin; with the
    physical batch (Clef) each piece stays under the batch and how many together is decided by the adaptive limit.
    quota: how many evaluations in pieces run together (the groups of questions of a module, ottimizza): they share the
    context, so pieces x groups x tokens of the piece <= context x FILL. With quota 1 it is the usual calculation."""
    quota = max(1, int(quota or 1))
    if kind == CONTEXT:
        together = max(1, min(PARALLEL, round(context / PIECE_TOKENS)) // quota)
        return min(context * BUDGET, PIECE_TOKENS, context * FILL / (together * quota)), together
    return min(context * BUDGET, PIECE_TOKENS), max(1, PARALLEL // quota)


# ---------------------------------------------------------------- limits already seen, to divide right away
KNOWN = {}  # model -> {"limit", "per_token" (characters of the request per token), "kind", "rifiutati" {text: tokens}}
_known_lock = threading.Lock()


def _caratteri(req):
    """Characters of the request without the images: a photo is a million characters in base64 but few tokens."""
    return len(_dumps({k: v for k, v in req.items() if k != "images"}))


def _impronta(req):
    return hashlib.blake2b(_dumps(req.get("state")).encode("utf-8", "surrogatepass"), digest_size=16).digest()


def learn(req, tokens, limit, kind=CONTEXT):
    """Remembers the limit of the model, how many characters make a token for it (from the message of LM Studio) and this
    text, that does not fit."""
    model = req.get("model") if isinstance(req, dict) else None
    if model and tokens and limit:
        per_token, testo = _caratteri(req) / int(tokens), _impronta(req)
        with _known_lock:
            prima = KNOWN.get(model) or {}
            rifiutati = prima["rifiutati"] if prima.get("limit") == int(limit) else OrderedDict()
            rifiutati[testo] = int(tokens)
            while len(rifiutati) > RIFIUTATI_MAX:
                rifiutati.popitem(last=False)
            KNOWN[model] = {"limit": int(limit), "per_token": per_token, "kind": kind or CONTEXT, "rifiutati": rifiutati}


def forget(model=None):
    """The model was loaded again (context or batch may have changed): the limit is learned again."""
    with _known_lock:
        if model is None:
            KNOWN.clear()
        else:
            KNOWN.pop(model, None)


def known_too_long(req):
    """If the model has already said its limit and this request certainly exceeds it: the message LM Studio would give (same
    format, so the rest of the program treats it in the same way), otherwise None."""
    known = KNOWN.get(req.get("model")) if isinstance(req, dict) else None
    if not known:
        return None
    soglia, caratteri = known["limit"] * KNOWN_MARGIN, _caratteri(req)
    tokens = int(caratteri / known["per_token"])
    if caratteri / max(known["per_token"], PER_TOKEN_OTTIMISTA) <= soglia:
        if tokens <= soglia:
            return None
        tokens = known["rifiutati"].get(_impronta(req))  # it might fit: only a text already refused is divided right away
        if not tokens or tokens <= known["limit"]:
            return None
    return MESSAGES[known["kind"]].format(tokens, known["limit"])


def _dumps(value):
    return json.dumps(value, ensure_ascii=False)


def _longest(state, path=()):
    """Path (keys/indexes) of the longest string inside the state, and its length."""
    if isinstance(state, str):
        return path, len(state)
    best = (None, -1)
    items = state.items() if isinstance(state, dict) else enumerate(state) if isinstance(state, list) else ()
    for key, value in items:
        found = _longest(value, path + (key,))
        if found[0] is not None and found[1] > best[1]:
            best = found
    return best


def _get(state, path):
    for key in path:
        state = state[key]
    return state


def _put(state, path, value):
    if not path:
        return value
    state = copy.deepcopy(state)
    target = state
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return state


def _split(req, tokens, context, first_line=1, kind=CONTEXT, quota=1):
    """[(state of the piece, label, first line)] for a request too long by tokens with this context."""
    state = req.get("state")
    path, _ = _longest(state)
    if path is None:
        raise ValueError(t("the input has no text to divide into pieces"))
    text = _get(state, path)
    total = _caratteri(req)
    per_token = total / max(int(tokens), 1)
    budget = int(piece_tokens(context, kind, quota)[0] * per_token) - (total - len(_dumps(text)))
    if budget < MIN_PIECE:
        raise ValueError(t("the questions and the rest of the input take almost the whole context of the model: dividing the "
                           "text into pieces is not enough (shorten the instructions or use a model with a larger context)"))
    lines, numbers = [], []  # lines (the very long ones cut into stretches) and their original number
    for n, line in enumerate(text.split("\n"), start=first_line):
        if len(_dumps(line)) > budget // 2:  # short stretches: one of them is repeated in the next piece, within OVERLAP_MAX
            cut = max(budget // 12, 1)
            tratti = [line[i:i + cut] for i in range(0, len(line), cut)]
        else:
            tratti = [line]
        lines += tratti
        numbers += [n] * len(tratti)
    last = numbers[-1]
    pieces, start = [], 0
    while start < len(lines):
        size, end = 2, start
        while end < len(lines) and (end == start or size + len(_dumps(lines[end])) <= budget):
            size += len(_dumps(lines[end]))
            end += 1
        piece = lines[start] + "".join(("" if numbers[i] == numbers[i - 1] else "\n") + lines[i]  # stretches: no line break
                                       for i in range(start + 1, end))
        pieces.append((_put(state, path, piece), t("lines {a}-{b} of {n}", a=numbers[start], b=numbers[end - 1], n=last),
                       numbers[start]))
        if len(pieces) > MAX_PIECES:
            raise ValueError(t("text too long even in pieces (over {n} pieces)", n=MAX_PIECES))
        if end >= len(lines):
            break
        next_start, room = end, int(budget * OVERLAP_MAX)
        while next_start > start + 1 and end - next_start < OVERLAP_LINES:
            room -= len(_dumps(lines[next_start - 1]))
            if room < 0:
                break
            next_start -= 1
        start = next_start
    return pieces


def split(req, tokens, context, kind=CONTEXT, quota=1):
    """[(state of the piece, "lines a-b of N")] with the longest string of the state divided to fit the context."""
    return [(s, label) for s, label, _ in _split(req, tokens, context, kind=kind, quota=quota)]


def merge(results, labels):
    """One System One answer merged from those of the pieces (see the comment of the module)."""
    merged, where = {}, {}
    names = []
    for r in results:
        names += [n for n in (r.get("answers") or {}) if n not in names]
    for name in names:
        found = [((r.get("answers") or {}).get(name), label) for r, label in zip(results, labels)]
        found = [(a, label) for a, label in found if isinstance(a, dict)]
        if not found:
            continue
        kind = found[0][0].get("type")
        if kind == "noul":
            best = max(found, key=lambda x: x[0].get("noul") or 0)
        elif kind == "score":
            best = max(found, key=lambda x: x[0].get("score") or 0)
        elif kind == "choice":
            probs, origin = {}, {}
            for a, label in found:
                for option, p in (a.get("probabilities") or {a.get("choice"): a.get("confidence") or 0}).items():
                    if p is not None and p > probs.get(option, -1):
                        probs[option], origin[option] = p, label
            choice = max(probs, key=probs.get)
            merged[name] = {**found[0][0], "choice": choice, "confidence": probs[choice], "probabilities": probs}
            where[name] = origin[choice]
            continue
        else:
            best = found[0]
        merged[name], where[name] = best
    usage = {}
    for r in results:
        for k, v in (r.get("usage") or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                usage[k] = usage.get(k, 0) + v
    first = results[0] if results else {}
    return {**{k: v for k, v in first.items() if k not in ("answers", "usage")}, "answers": merged, "usage": usage,
            "pieces": {"count": len(results), "labels": list(labels), "by_question": where}}


class _Failed(Exception):
    def __init__(self, status, result):
        super().__init__(status)
        self.status, self.result = status, result


def _one(req, call, state, label, line, depth, kind, quota=1):
    """One piece: [(answer, label)]; if it is still too long (optimistic estimate) it is divided again."""
    status, result = call({**req, "state": state})
    if status < 400 and isinstance(result, dict):
        return [(result, label)]
    again = too_long(_dumps(result))
    if again and depth < MAX_DEPTH:  # at least two smaller pieces
        tokens_again = max(again[0], int(again[1] * BUDGET * 2))
        return _collect({**req, "state": state}, call, tokens_again, again[1], depth + 1, line,
                        kind_of(_dumps(result)) or kind, quota)
    message = result.get("error") if isinstance(result, dict) else result
    message = message.get("message", message) if isinstance(message, dict) else message
    raise _Failed(status, {"error": t("piece {label}: {error}", label=label, error=message)})


def _collect(req, call, tokens, context, depth, first_line, kind=CONTEXT, quota=1):
    pieces = _split(req, tokens, context, first_line, kind, quota)
    if depth or len(pieces) == 1:
        return [r for state, label, line in pieces for r in _one(req, call, state, label, line, depth, kind, quota)]
    together = piece_tokens(context, kind, quota)[1]  # how many fit together: the others wait, they do not come back
    una = lingua.carry(_one)  # labels and errors in the language of the request
    with ThreadPoolExecutor(max_workers=min(together, len(pieces))) as pool:  # in parallel, answers in order
        done = [pool.submit(una, req, call, state, label, line, depth, kind, quota) for state, label, line in pieces]
        return [r for job in done for r in job.result()]


def evaluate(req, call, tokens, context, kind=CONTEXT, quota=1):
    """Evaluates the request in pieces: call(request) -> (status, JSON) of /v1/systemone. Returns (status, JSON).
    kind: CONTEXT or BATCH, from kind_of() on the message of LM Studio. quota: evaluations in pieces together (see
    piece_tokens)."""
    learn(req, tokens, context, kind)
    try:
        parts = _collect(req, call, tokens, context, 0, 1, kind or CONTEXT, quota)
    except _Failed as exc:
        return exc.status, exc.result
    except ValueError as exc:
        return 400, {"error": t("text too long for the model, and in pieces it does not work: {error}", error=exc)}
    return 200, merge([r for r, _ in parts], [label for _, label in parts])
