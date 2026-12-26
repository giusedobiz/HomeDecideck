"""Brain activity block (TRIBE v2): from a video, an audio, a photo or a text, the activity of the cortex that TRIBE v2 by
Meta predicts for an "average subject", translated into 18 constructs (attention, valence, language, memorability,
persuasion...), combined indices, verdicts and signals over time. It runs on the PC with its own Python (tribe_modello.py:
models/brain_encoding/TRIBEV2); the analysis of the single stimulus is tribe_singolo (z against random groups of parcels
of the same stimulus, hook, drops in seconds, confidence per video).

It receives on "file" a file in assets/ (video/spot.mp4), an https address, a data URL (an image wire too: a screenshot, a
frame) or, with media testo, the text itself (read aloud with Google's speech synthesis: it needs the Internet); without a
wire or a value, the first photo of the run. The field is called "media" and not "tipo": when the LLM creates a flow,
"tipo" means the type of the block (flows saved with "tipo" can still be read).
Outputs: valenza, approach, wanting, modalita (choices), engagement, impact, efficiency, persuasion_index,
social_understanding (z), durata, riassunto (for a module or an LLM), punti_deboli, trascrizione, segnali_csv (z per
second), costrutti_csv (one row per construct), json (everything), file (with "salva": risultati/tribe in CSV and/or JSON).

It is used only if the program allows it: TRIBE among the models allowed on the page and the model's folder. The program
says so with configura(stato, analizza, assets, salvataggi); without it the check gives a clear error."""
import http.client
import re
import shutil
import uuid
from pathlib import Path

from lingua import N_, port, t

from . import comune
from . import tribe_ingresso as ING
from . import tribe_uscite as U

TYPE, TITLE = "tribe", "cervello"
LENIENT = BRANCHES = False
THREADED = True                       # minutes of GPU in another process: in the thread pool, like Browser
INPUT = "file"
IMMAGINI = (INPUT,)                   # an image wire (screenshot, frame) is a photo to analyze
FORMATI = ("entrambi", "json", "csv")
DURATA_FOTO = (1, 60, 5)              # seconds of the still video made from a photo: minimum, maximum, default
AGGANCIO = (1, 10, 3)                 # the first seconds that count for the hook
TEMPO_MAX = (1, 180, 30)              # maximum minutes for an analysis
SECONDI_PER_SECONDO = 10              # measured on an RTX 5090 (30/10): ~10 s per second of video, plus ~1 minute to load
_NON_CONFIGURATO = N_("TRIBE is not configured in the program")
_stato = lambda: (False, t(_NON_CONFIGURATO))  # noqa: E731
_analizza, _assets, _salvataggi = None, (lambda: "."), (lambda: ".")


def configura(stato, analizza, assets, salvataggi):
    """From the program: stato() -> (allowed, reason); analizza(file, media, durata_foto, aggancio_s, tempo_max_s,
    progresso, annullato) -> report; assets() and salvataggi() -> folders."""
    global _stato, _analizza, _assets, _salvataggi
    _stato, _analizza, _assets, _salvataggi = stato, analizza, assets, salvataggi


def stato():
    return _stato()


def voce_gpu(node):
    """The item of the GPU plan (TRIBE in a separate process, only while it analyzes)."""
    return "pc:tribe"


def _intero(n, chiave, limiti, nome):
    minimo, massimo, default = limiti
    v = n.get(chiave)
    try:
        v = int(float(str(v).replace(",", "."))) if v not in (None, "") else default
    except (TypeError, ValueError, OverflowError):
        raise ValueError(t("Brain activity: {field} is a whole number", field=nome)) from None
    if not minimo <= v <= massimo:
        raise ValueError(t("Brain activity: {field} goes from {low} to {high}", field=nome, low=minimo, high=massimo))
    return v


def clean(n):
    media = str(n.get("media") or n.get("tipo") or "auto").strip().lower()  # "tipo": flows saved before 30/10
    if media not in ING.TIPI:
        raise ValueError(t("Brain activity: invalid media (auto, video, audio, foto = photo, testo = text)"))
    formato = str(n.get("formato") or "entrambi").strip().lower()
    if formato not in FORMATI:
        raise ValueError(t("Brain activity: invalid format (entrambi = both, json or csv)"))
    return {"media": media, "formato": formato,
            "durata_foto": _intero(n, "durata_foto", DURATA_FOTO, t("the length of the photo (seconds)")),  # it: key
            "aggancio_s": _intero(n, "aggancio_s", AGGANCIO, t("the hook (first seconds)")),
            "tempo_max": _intero(n, "tempo_max", TEMPO_MAX, t("the time limit (minutes)")),
            "salva": comune.flag(n.get("salva")) if n.get("salva") is not None else False,  # it: key
            "nome": re.sub(r"[^A-Za-z0-9_-]+", "_", str(n.get("nome") or "").strip())[:40],
            "values": comune.fixed_values(n.get("values"), t("Brain activity"))}


def inputs(node):
    return [INPUT]


def outputs(node, sources):
    return {**{k: ("choice", list(v)) for k, v in U.SCELTE.items()},
            **{k: ("number", None) for k in U.COMPOSTI}, "durata": ("number", None),
            **{k: ("text", None) for k in ("riassunto", "punti_deboli", "trascrizione", "segnali_csv",
                                           "costrutti_csv", "json", "file")}}


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato()
    if not ok:
        result.append(("error", f"{title}: {motivo}"))
    kind = sources.get(INPUT, ("text", None))[0]
    if INPUT in sources and kind not in ("image", "text", "choice"):  # a choice: the file chosen by a module
        result.append(("error", t("{title}: file receives {what}, not a file (connect a text with the file or the address, "
                                  "or an image)", title=title, what=t("a branch") if kind == "gate" else t("a value"))))
    elif INPUT in sources and kind == "image" and node["media"] not in ("auto", "foto"):  # it: stored values
        result.append(("error", t("{title}: an image arrives but the media is {media} (choose photo or auto)", title=title,
                                  media=port(node["media"]))))
    elif INPUT not in sources and str(fixed.get(INPUT, "")).strip() and node["media"] != "testo":  # it: stored value
        fisso = str(fixed[INPUT]).strip()
        if not fisso.startswith("data:") and not re.match(r"https?://", fisso, re.I):
            try:
                p = ING._da_assets(fisso, _assets())
                if node["media"] == "auto" and not ING.tipo_da_nome(p.name):
                    result.append(("error", t('{title}: cannot tell whether "{file}" is a video, an audio or a photo: '
                                              "choose the media in the block", title=title, file=p.name)))
            except ValueError as exc:
                result.append(("warning" if isinstance(exc, ING.Assente) else "error", f"{title}: {exc}"))
    elif INPUT not in sources and not str(fixed.get(INPUT, "")).strip() and INPUT not in fields:
        result.append(("info", t("{title}: uses the first photo of the run (uploaded on the page or passed by the API)",
                                 title=title)))
    result.append(("info", t("{title}: TRIBE v2 on the PC, about {s} s of computing per second of video or audio (plus a "
                             "minute to load the encoders); the same file is read back from the cache", title=title,
                             s=SECONDI_PER_SECONDO)
                           + (t("; saves {format} in risultati/tribe", format=t("JSON and CSV") if
                                node["formato"] == "entrambi" else node["formato"])
                              if node["salva"] else "")))  # it: key
    if node["media"] == "testo":  # it: stored value
        result.append(("info", t("{title}: the text is read aloud with Google's speech synthesis (it needs the Internet, "
                                 "the text leaves the PC)", title=title)))
    return result


def run(node, arrived, sources, ctx=None):
    ctx = ctx or {}
    ok, motivo = _stato()
    if not ok or _analizza is None:
        raise ValueError(motivo if not ok else t(_NON_CONFIGURATO))
    valore = arrived.get(INPUT)
    if isinstance(valore, dict):  # the response of a module (choice): the value it chose
        valore = comune.testo(valore)
    if INPUT in sources and (valore is None or not str(valore).strip()):
        raise ValueError(t("Brain activity: nothing arrived on the file wire (e.g. a discarded screenshot)"))
    if valore is None or not str(valore).strip():  # no wire and no value: the first photo of the run
        valore = next(iter(ctx.get("immagini") or []), None)  # it: key
    tmp = Path(ctx.get("tmp_dir") or Path(_salvataggi()).parent / "tmp") / f"tribe_{uuid.uuid4().hex[:12]}"
    log = ctx.get("log") or (lambda t: None)
    annullato = ctx.get("is_cancelled") or (lambda: False)
    try:
        file, media = ING.risolvi(valore, node["media"], _assets(), tmp, bool(ctx.get("allow_local")),
                                  ctx.get("deny_ports") or (), annullato=annullato)
        fasi = set()

        def progresso(ev):  # in the log of the program one line per phase, not the beats every 10 s
            if ev.get("fase") and ev["fase"] not in fasi and "pct" in ev:
                fasi.add(ev["fase"])
                log(f"TRIBE: {port(ev['fase'])} ({ev['pct']}%)")
        rapporto = _analizza(file, media, node["durata_foto"], node["aggancio_s"],  # it: key
                             node["tempo_max"] * 60, progresso,
                             annullato)
        out = U.uscite(rapporto)
        out["file"] = U.salva(_salvataggi(), node["nome"] or TITLE, rapporto,
                              node["formato"]) if node["salva"] else ""  # it: key
        return out
    except (OSError, http.client.HTTPException, TypeError, KeyError) as exc:
        log(t("TRIBE: error {error}", error=repr(exc)))  # the details (paths too) only in the log of the program
        # the engine stops the block only with a ValueError: any other problem becomes an error of the block, without
        # paths of the PC (the page is reachable from the Internet)
        raise ValueError(t("Brain activity: {type}", type=type(exc).__name__)) from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), **{f"{title}.{k}": out.get(k, "")
                                                    for k in ("valenza", "engagement", "persuasion_index", "file")}}
