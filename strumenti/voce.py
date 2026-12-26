"""Speech block (Voxtral Realtime): voice -> text, in real time from the microphone of the page or from an audio/video file.
Runs on the PC (voce_modello.py, models/automatic_speech_recognition/VOXTRAL_REALTIME), excellent in Italian.

With nothing on the input "audio": the microphone of the page (Microphone section of Run, session in ctx["voce"]): the
block waits for the sentences while you talk and ends with Stop, after `silenzio_s` seconds of silence or at `durata_max`.
With a body flow (body_flow, like Video and Loop) every sentence runs it as soon as it is complete (inputs of the block +
"frase" and "numero"): a voice command acts while you are still talking. With a file on the input "audio" (in assets/, an
https address or an audio/video data URL) it transcribes the whole of it.

Outputs: testo, frasi (JSON list), n_frasi, durata (seconds of audio), risultati (the outputs of the body for each
sentence, JSON list), parole.

It is used only if the program allows it: Voxtral among the models allowed on the page and the model's folder. The program
says so with configura(stato, trascrivi, sessione, assets); without it the check gives a clear error."""
import json
import shutil
import uuid
from pathlib import Path

from lingua import N_, t

from . import comune, loop_orchestratore as orc, tribe_ingresso as ING, voce_audio as A

TYPE, TITLE = "voce", "voce"
LENIENT = BRANCHES = False
THREADED = True                       # waits for the microphone for seconds or minutes: in the thread pool, like Browser
INPUT = "audio"
CORPO = ("body_flow", "body_output")  # a saved flow run at every sentence (checked by the engine, like Video)
CORPO_DA = ("frase", "numero")        # it: input names; the ones the block itself gives to the body (besides its own)
SILENZIO = (1, 30, 3)                 # seconds of silence that close the microphone: minimum, maximum, default
DURATA = (5, 3600, 120)               # maximum seconds of a microphone session
_NON_CONFIGURATO = N_("Speech is not configured in the program")
_stato = lambda: (False, t(_NON_CONFIGURATO))  # noqa: E731
_trascrivi, _sessione, _assets = None, None, (lambda: ".")


def configura(stato, trascrivi, sessione, assets):
    """From the program: stato() -> (allowed, reason); trascrivi(samples, cancelled) -> text; sessione(id) -> Sessione of the
    microphone (voce_sessioni); assets() -> folder of the files read by name."""
    global _stato, _trascrivi, _sessione, _assets
    _stato, _trascrivi, _sessione, _assets = stato, trascrivi, sessione, assets


def stato():
    return _stato()


def voce_gpu(node):
    """The item of the GPU plan (Voxtral in the program)."""
    return "pc:voce"


def _intero(n, chiave, limiti, nome):
    minimo, massimo, default = limiti
    v = n.get(chiave)
    try:
        v = int(float(str(v).replace(",", "."))) if v not in (None, "") else default
    except (TypeError, ValueError, OverflowError):
        raise ValueError(t("Speech: {field} is a whole number", field=nome)) from None
    if not minimo <= v <= massimo:
        raise ValueError(t("Speech: {field} goes from {low} to {high}", field=nome, low=minimo, high=massimo))
    return v


def clean(n):
    return {"silenzio_s": _intero(n, "silenzio_s", SILENZIO, t("the closing silence (seconds)")),
            "durata_max": _intero(n, "durata_max", DURATA, t("the maximum length (seconds)")),
            "inputs": comune.names(n.get("inputs"), t("Speech: inputs")),
            "body_flow": str(n.get("body_flow") or "").strip()[:120],
            "body_output": str(n.get("body_output") or "").strip()[:120],
            "values": comune.fixed_values(n.get("values"), t("Speech"))}


def inputs(node):
    return [INPUT] + [i for i in node["inputs"] if i != INPUT]


def outputs(node, sources):
    return {"testo": ("text", None), "frasi": ("text", None), "n_frasi": ("number", None),  # it: output names
            "durata": ("number", None), "parole": ("number", None), "risultati": ("text", None)}


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato()
    if not ok:
        result.append(("error", f"{title}: {motivo}"))
    comune.check_names(node["inputs"], title, result)
    comune.check_sources([i for i in node["inputs"] if i != INPUT], title, sources, fixed, fields, result)
    kind = sources.get(INPUT, ("text", None))[0]
    if INPUT in sources and kind not in ("text", "choice"):  # a choice: the file chosen by a module
        result.append(("error", t("{title}: audio receives {what}, not a file (connect a text with the file or the address)",
                                  title=title, what=t("a branch") if kind == "gate" else t("a value"))))
    elif INPUT in sources or str(fixed.get(INPUT, "")).strip() or INPUT in fields:
        result.append(("info", t("{title}: transcribes the audio or video file that arrives on audio", title=title)))
    else:
        result.append(("info", t("{title}: listens to the microphone of the page (Run > Microphone): it stops with Stop, "
                                 "after {silence} s of silence or at {max} s", title=title, silence=node["silenzio_s"],
                                 max=node["durata_max"])))
    if node["body_flow"]:
        result.append(("info", t('{title}: every sentence runs the flow "{flow}" while you talk (inputs "frase" and '
                                 '"numero")', title=title, flow=node["body_flow"])))
    return result


def _uscite(testo, frasi, durata, risultati):
    return {"testo": testo, "frasi": json.dumps(frasi, ensure_ascii=False), "n_frasi": len(frasi),  # it: output names
            "durata": round(durata, 2), "parole": len(testo.split()),
            "risultati": json.dumps(orc.in_json(risultati), ensure_ascii=False) if risultati else ""}


def run(node, arrived, sources, ctx=None):
    ctx = ctx or {}
    ok, motivo = _stato()
    if not ok or _trascrivi is None:
        raise ValueError(motivo if not ok else t(_NON_CONFIGURATO))
    annullato = ctx.get("is_cancelled") or (lambda: False)
    base = {nome: comune.testo(arrived.get(nome)) for nome in node["inputs"] if nome != INPUT}
    esegui_corpo = ctx.get("run_flow_body") if node["body_flow"] else None
    if node["body_flow"] and not callable(esegui_corpo):
        raise ValueError(t("Speech: the body flow cannot run here (the flow engine is missing)"))
    risultati = []
    immagini = list(ctx.get("immagini") or [])  # it: key; the photos of this run reach the body too, as in Loop

    def per_frase(numero, frase):
        if not esegui_corpo:
            return
        ingressi = {**base, "frase": frase, "numero": str(numero),  # it: input names
                    **({"@images": immagini} if immagini else {})}
        try:
            risultati.extend(orc.uscite_del_corpo(esegui_corpo, node["body_flow"], ingressi, node["body_output"]))
        except orc.CorpoFallito as exc:
            raise ValueError(t("Speech, sentence {n}: {error}", n=numero, error=exc)) from None

    valore = arrived.get(INPUT)
    if isinstance(valore, dict):  # the response of a module (choice): the file it chose
        valore = comune.testo(valore)
    if valore is not None and str(valore).strip():  # a file: transcribed whole
        tmp = Path(ctx.get("tmp_dir") or ".") / f"voce_{uuid.uuid4().hex[:12]}"
        try:
            file, _ = ING.risolvi(valore, "audio", _assets(), tmp, bool(ctx.get("allow_local")),
                                  ctx.get("deny_ports") or (), annullato=annullato)
            campioni = A.da_file(file)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        testo = _trascrivi(campioni, **({"annullato": annullato} if ctx.get("is_cancelled") else {}))
        from .voce_sessioni import frasi_di
        frasi = frasi_di(testo, True)
        for i, f in enumerate(frasi, 1):
            per_frase(i, f)
        return _uscite(testo, frasi, len(campioni) / A.FREQUENZA, risultati)
    sid = ctx.get("voce")
    if not sid or _sessione is None:
        raise ValueError(t('Speech: no microphone: in Run press "Talk" (Microphone section), or connect an audio file to '
                           "the audio input"))
    sessione = _sessione(sid)
    frasi = []
    for frase in sessione.attendi_frasi(annullato, tempo_max=node["durata_max"] + 120):
        frasi.append(frase)
        per_frase(len(frasi), frase)  # while you are still talking: the body acts sentence by sentence
    if sessione.flusso.errore:
        raise ValueError(t("Speech: {error}", error=sessione.flusso.errore))
    return _uscite(sessione.flusso.testo.strip(), frasi, sessione.secondi, risultati)


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), f"{title}.testo": str(out.get("testo", ""))[:500],  # it: columns
            f"{title}.n_frasi": out.get("n_frasi", "")}
