"""Questions that do not fit together in the model's context: one at a time, in a queue.

Measured on 26/10/2026 on span-02 (context 32,768): with 2 or more questions, after another long text (that stays in the prompt
cache and takes context) a text holds up to ~20,000 tokens; after a small request even 25,000 with 6 questions; with a single
question up to ~31,600. Beyond that, LM Studio answers 500 «Context size has been exceeded» after reading the whole text
(1.6-2.3 s thrown away; before, the program tried again 3 times and then gave an error). One at a time, in a queue, 6 questions
on 25,000 tokens: 2.3 s the first, 0.1 s each of the others (cache), same answers (difference 0.00003). d1-3b holds 10 questions
up to the context. So:
    - "context full" with the request by itself and at least 2 questions: the questions one at a time, IN A QUEUE (span-02
      keeps the text it has just read in the cache, and in parallel texts this long would fill the shared context), with the
      answers put together in the order and in the format of the single call, plus "groups": {"count", "sizes", "motivo":
      "contesto"};
    - the limit of the model is remembered (KNOWN): from the next time on a text over the limit is divided right away, without
      the send that is bound to fail. A longer text that fits (with the cache empty) does not remove it: the limit depends on
      what is in the cache, and removing it would mean a send thrown away at every long text after another one;
    - a question that does not fit by itself is divided into pieces by the pieces (pezzi.py), as always.
The limit is forgotten when the model is loaded again (context or slots changed), or it arrives already measured from the
calibration (ottimizza/taratura.py)."""
import json
import threading

from lingua import t
from ottimizza.esecuzione import riunisci, testo_errore

__all__ = ["CONTEXT_FULL", "MARGINE", "PER_TOKEN", "KNOWN", "token_testo", "contesto_pieno", "impara_ok",  # it: names
           "impara_ko", "imposta", "dimentica", "noto", "da_dividere", "in_fila"]

CONTEXT_FULL = "Context size has been exceeded"
MARGINE = 0.97     # divided right away from 0.97 x the shortest text that did not fit
PER_TOKEN = 3.5    # characters per token until the model says its own
KNOWN = {}         # model -> {"ko": tokens of the shortest text that did not fit, "ok": of the longest one that did,
_lock = threading.Lock()  #       "per_token": characters of the request per token}


def _domande(req):
    q = req.get("questions") if isinstance(req, dict) else None
    return q if isinstance(q, dict) else {}


def _caratteri(req):
    return len(json.dumps({k: v for k, v in req.items() if k != "images"}, ensure_ascii=False))


def token_testo(req):
    """Estimated tokens of the request (without images), with the model's characters per token if known."""
    noto_ = KNOWN.get(req.get("model")) if isinstance(req, dict) else None
    return _caratteri(req) / ((noto_ or {}).get("per_token") or PER_TOKEN)


def contesto_pieno(status, risultato):
    """True if LM Studio answered «Context size has been exceeded»."""
    return status >= 400 and CONTEXT_FULL in testo_errore(risultato)


def impara_ok(req, risultato):
    """An evaluation that went well: the model's characters per token and, with several questions, the longest text that fits."""
    model = req.get("model") if isinstance(req, dict) else None
    usage = (risultato or {}).get("usage") if isinstance(risultato, dict) else None
    tok = (usage or {}).get("input_tokens") if isinstance(usage, dict) else None
    if not model or not isinstance(tok, (int, float)) or isinstance(tok, bool) or tok <= 0:
        return
    n = len(_domande(req))
    tok = tok if "input_tokens_dichiarati" in usage or n < 2 else tok / n  # real tokens (consumi.usage_reale)
    per = _caratteri(req) / tok
    if not 1.5 <= per <= 8:
        return
    with _lock:
        voce = KNOWN.setdefault(model, {"ko": None, "ok": None, "per_token": per})
        voce["per_token"] = per
        if n >= 2:
            voce["ok"] = max(voce["ok"] or 0, tok)  # only information: the limit (ko) stays, see the comment at the top


def impara_ko(req, token=None):
    """Several questions, request by itself, context full: this text with several questions does not fit. token: the real
    ones of the text (in_fila reads them from the first question by itself); without it, the estimate from the characters."""
    model = req.get("model") if isinstance(req, dict) else None
    if not model or len(_domande(req)) < 2:
        return
    tok = token or token_testo(req)
    with _lock:
        voce = KNOWN.setdefault(model, {"ko": None, "ok": None, "per_token": None})
        voce["ko"] = tok if voce["ko"] is None or token else min(voce["ko"], tok)


def imposta(model, ko=None, ok=None, per_token=None):
    """The limit measured by the calibration (tokens of the text with several questions): it replaces the learned one."""
    with _lock:
        KNOWN[model] = {"ko": ko or None, "ok": ok or None, "per_token": per_token or None}


def dimentica(model=None):
    with _lock:
        if model is None:
            KNOWN.clear()
        else:
            KNOWN.pop(model, None)


def noto(model):
    with _lock:
        voce = KNOWN.get(model)
        return dict(voce) if voce else None


def da_dividere(req):
    """True if the questions of this request together certainly do not fit in the model's context."""
    if len(_domande(req)) < 2:
        return False
    voce = KNOWN.get(req.get("model"))
    if not voce or not voce.get("ko"):
        return False
    return token_testo(req) >= voce["ko"] * MARGINE


def _token_veri(risultato, sotto):
    """Tokens of the text from an answer to a single question (there the declared ones are the real ones), without it."""
    usage = (risultato or {}).get("usage") if isinstance(risultato, dict) else None
    tok = (usage or {}).get("input_tokens") if isinstance(usage, dict) else None
    if not isinstance(tok, (int, float)) or isinstance(tok, bool) or tok <= 0 or "pieces" in risultato:
        return None
    return max(1.0, tok - len(json.dumps(sotto.get("questions") or {}, ensure_ascii=False)) / PER_TOKEN)


def in_fila(req, chiama, impara=False):
    """The questions one at a time, in a queue: chiama(sub-request) -> (status, JSON). At the first error that one is returned
    (with the question that gave it); otherwise a single answer like the single call. impara: we got here from a "context
    full": the limit takes the real tokens of the text from the first question (the estimate from the characters is off by
    10-15%, and the next time the text would be sent whole again, to fail)."""
    domande = _domande(req)
    gruppi = [[nome] for nome in domande]
    risultati = []
    for gruppo in gruppi:
        sotto = {**req, "questions": {gruppo[0]: domande[gruppo[0]]}}
        status, risultato = chiama(sotto)
        if status >= 400 or not isinstance(risultato, dict) or not isinstance(risultato.get("answers"), dict):
            messaggio = testo_errore(risultato)
            return (status if status >= 400 else 502), {"error": t("question {name}: {error}", name=gruppo[0], error=messaggio)}
        if impara and not risultati and (veri := _token_veri(risultato, sotto)):
            impara_ko(req, veri)
        risultati.append(risultato)
    out = riunisci(req, risultati, gruppi)
    out["groups"]["motivo"] = "contesto"
    return 200, out
