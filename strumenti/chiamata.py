"""Call block (Voxtral Realtime): a voice conversation in real time with a flow, like a phone call. The microphone of the
page stays open (Microphone section of Run: "Call"); every time you pause, your turn goes to the body flow (body_flow,
required), which replies: the reply (body_output) goes back to the page, which reads it aloud, and it listens again. It
loops until Hang up, a closing word ("hang up", "end the call"...), `silenzio_s` seconds with nobody talking or `durata_max`.

The body receives the inputs of the block plus "frase" (what you said in this turn), "numero" (the turn, from 1) and
"storia" (the conversation so far, "You: ..." and "Reply: ..." one per line): an LLM, a module with Switch and Transform
text, an HTTP request... any saved flow that gives a text.

Outputs: trascrizione (the whole conversation), turni (JSON list of {numero, tu, risposta}), n_turni, durata (seconds),
ultima_frase, ultima_risposta, motivo (why it ended).

It uses the same model and the same sessions as the Speech block (voce_modello.py, voce_sessioni.py in call mode); it is
used only if the program allows it (configura, like Speech)."""
import json

from lingua import N_, t

from . import comune, loop_orchestratore as orc

TYPE, TITLE = "chiamata", "chiamata"
LENIENT = BRANCHES = False
THREADED = True                       # lasts minutes: in the thread pool, like Speech and Browser
CORPO = ("body_flow", "body_output")  # the flow that replies to every turn (checked by the engine, like Speech and Video)
CORPO_DA = ("frase", "numero", "storia")  # it: input names; the ones the block itself gives to the body (besides its own)
PAUSA = (3, 50, 12)                   # tenths of a second of pause that close your turn: 0.3-5 s, 1.2 s
SILENZIO = (10, 600, 60)              # seconds with nobody talking that close the call
DURATA = (10, 3600, 600)              # maximum seconds of a call
PAROLE_FINE = N_("hang up, end the call, close the call")
ERRORE_RISPOSTA = N_("Sorry, I could not reply.")
_NON_CONFIGURATO = N_("Speech is not configured in the program")
_stato = lambda: (False, t(_NON_CONFIGURATO))  # noqa: E731
_sessione = None


def configura(stato, sessione):
    """From the program: stato() -> (allowed, reason), as for Speech; sessione(id) -> Sessione of the microphone."""
    global _stato, _sessione
    _stato, _sessione = stato, sessione


def stato():
    return _stato()


def voce_gpu(node):
    """The item of the GPU plan: the same Voxtral as the Speech block."""
    return "pc:voce"


def _intero(n, chiave, limiti, nome, scala=1):
    minimo, massimo, default = limiti
    v = n.get(chiave)
    try:
        v = round(float(str(v).replace(",", ".")) * scala) if v not in (None, "") else default
    except (TypeError, ValueError, OverflowError):
        raise ValueError(t("Call: {field} is a number", field=nome)) from None
    if not minimo <= v <= massimo:
        raise ValueError(t("Call: {field} goes from {low} to {high}", field=nome, low=f"{minimo / scala:g}",
                           high=f"{massimo / scala:g}"))
    return v


def clean(n):
    return {"pausa_s": _intero(n, "pausa_s", PAUSA, t("the pause that closes the turn (seconds)"), 10) / 10,
            "silenzio_s": _intero(n, "silenzio_s", SILENZIO, t("the silence that closes the call (seconds)")),
            "durata_max": _intero(n, "durata_max", DURATA, t("the maximum length (seconds)")),
            "saluto": str(n.get("saluto") or "").strip()[:500],
            "parole_fine": str(n.get("parole_fine") if n.get("parole_fine") is not None else t(PAROLE_FINE)).strip()[:300],
            "inputs": comune.names(n.get("inputs"), t("Call: inputs")),
            "body_flow": str(n.get("body_flow") or "").strip()[:120],
            "body_output": str(n.get("body_output") or "").strip()[:120],
            "values": comune.fixed_values(n.get("values"), t("Call"))}


def inputs(node):
    return list(node["inputs"])


def outputs(node, sources):
    return {"trascrizione": ("text", None), "turni": ("text", None), "n_turni": ("number", None),
            "durata": ("number", None), "ultima_frase": ("text", None), "ultima_risposta": ("text", None),  # it: outputs
            "motivo": ("text", None)}


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato()
    if not ok:
        result.append(("error", f"{title}: {motivo}"))
    comune.check_names(node["inputs"], title, result)
    comune.check_sources(node["inputs"], title, sources, fixed, fields, result)
    riservati = [i for i in node["inputs"] if i in CORPO_DA]
    if riservati:
        result.append(("error", t("{title}: the call itself gives {names} to the body at every turn: remove the input with "
                                  "the same name", title=title, names=", ".join(riservati))))
    if not node["body_flow"]:
        result.append(("error", t('{title}: choose the flow that replies ("Who replies"): it receives frase, numero and '
                                  "storia and gives the text of the reply", title=title)))
    else:
        result.append(("info", t('{title}: each of your turns goes to "{flow}", the reply is read aloud; the turn ends '
                                 "after {s} s of pause", title=title, flow=node["body_flow"], s=f"{node['pausa_s']:g}")))
    result.append(("info", t('{title}: in Run press "Call" (Microphone section); it ends with Hang up', title=title)
                           + (t(', saying "{word}"', word=node["parole_fine"].split(",")[0].strip()) if node["parole_fine"]
                              else "")
                           + t(", after {silence} s of silence or at {max} s", silence=node["silenzio_s"],
                               max=node["durata_max"])))
    return result


def _parole_fine(node):
    return [p.strip().lower() for p in node["parole_fine"].split(",") if p.strip()]


def _testo(valore):
    if isinstance(valore, (dict, list)):
        return json.dumps(valore, ensure_ascii=False)
    return comune.testo(valore).strip()


def run(node, arrived, sources, ctx=None):
    ctx = ctx or {}
    ok, motivo = _stato()
    if not ok or _sessione is None:
        raise ValueError(motivo if not ok else t(_NON_CONFIGURATO))
    esegui_corpo = ctx.get("run_flow_body")
    if not node["body_flow"]:
        raise ValueError(t("Call: the flow that replies is missing"))
    if not callable(esegui_corpo):
        raise ValueError(t("Call: the body flow cannot run here (the flow engine is missing)"))
    sid = ctx.get("voce")
    if not sid:
        raise ValueError(t('Call: no microphone: in Run press "Call" (Microphone section)'))
    sessione = _sessione(sid)
    if not sessione.chiamata:
        raise ValueError(t("Call: the microphone is open for dictation, not for a call"))
    annullato = ctx.get("is_cancelled") or (lambda: False)
    base = {nome: comune.testo(arrived.get(nome)) for nome in node["inputs"]}
    immagini = list(ctx.get("immagini") or [])  # it: key; the photos of this run reach the body too, as in Loop
    if immagini:
        base["@images"] = immagini
    turni, storia, fine = [], [], _parole_fine(node)
    if node["saluto"]:
        sessione.rispondi(0, node["saluto"])
        storia.append(t("Reply: {text}", text=node["saluto"]))
    for frase in sessione.attendi_turni(annullato, tempo_max=node["durata_max"] + 120):
        numero = len(turni) + 1
        falliti = []
        try:
            uscita, = orc.uscite_del_corpo(esegui_corpo, node["body_flow"], {**base, "frase": frase,  # it: input names
                                                                             "numero": str(numero),  # it: input name
                                                                             "storia": "\n".join(storia)}, node["body_output"])
            risposta = _testo(uscita)
        except ValueError as exc:  # a turn gone wrong does not close the call: it says so and goes on
            falliti, risposta = [str(exc)], t(ERRORE_RISPOSTA)
        turni.append({"numero": numero, "tu": frase, "risposta": risposta,  # it: keys
                      **({"errore": falliti[0]} if falliti else {})})  # it: key
        storia += [t("You: {text}", text=frase), t("Reply: {text}", text=risposta)]
        if risposta:
            sessione.rispondi(numero, risposta)
        if any(p in frase.lower() for p in fine):
            sessione.fine("parola di fine")  # it: stored value
    if sessione.flusso.errore:
        raise ValueError(t("Call: {error}", error=sessione.flusso.errore))
    ultimo = turni[-1] if turni else {}
    return {"trascrizione": "\n".join(storia), "turni": json.dumps(turni, ensure_ascii=False), "n_turni": len(turni),
            "durata": round(sessione.secondi, 2), "ultima_frase": ultimo.get("tu", ""),
            "ultima_risposta": ultimo.get("risposta", ""), "motivo": sessione.motivo}  # it: output names


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), f"{title}.n_turni": out.get("n_turni", ""),
            f"{title}.ultima_risposta": str(out.get("ultima_risposta", ""))[:500]}  # it: columns
