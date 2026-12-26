"""Music block: a song from a style and a text, with YuE2 on the PC (musica_modello.py: a separate process), 48 kHz stereo
in risultati/musica (.wav or .flac). The style says genre, instruments, voice, language and tempo ("Italian pop, female
vocal, acoustic guitar, 100 BPM"); the text has its sections in square brackets ([Verse], [Chorus]): empty is an
instrumental. The style, the text, the seed and a score can come from a wire (an LLM that writes the lyrics, the round of
a Loop, the score of another song to play again in another style).

Length: it is decided by the score that the model writes before playing (~60 s for a verse + a 4-line chorus); with "at
most" it stops there and fades out (troncata = yes). ~0.4 s of computing per second of song.

Outputs: audio (the file), secondi, troncata (yes/no), strumentale (yes/no), seme, spartito (the ABC score: it goes to
"spartito" of another Music block for the same melody).

License of the weights: CC BY-NC 4.0 (non-commercial use). It is used only if the program allows it: configura(stato, genera,
salvataggi)."""
import re
import time
import uuid
from pathlib import Path

from lingua import N_, port, t

from . import comune

TYPE, TITLE = "musica", "musica"
LENIENT = BRANCHES = False
THREADED = True                       # minutes: in the thread pool
INGRESSI = ("testo", "stile", "seme", "spartito")  # it: input names
FORMATI = ("wav", "flac")
COT = ("full", "melody", "off")
SECONDI = (0, 360)                    # 0 = as long as the score lasts
STILE = N_("English pop, female vocal, acoustic guitar, warm, 100 BPM")
TESTO = N_("[Verse]\nI walk slowly under the evening sky\nthe city lights up like a lullaby\n\n"
           "[Chorus]\nAnd I sing out loud, I sing for you\nevery step I take brings me back to you")
_NON_CONFIGURATO = N_("Music is not configured in the program")
_stato = lambda: (False, t(_NON_CONFIGURATO))  # noqa: E731
_genera, _salvataggi = None, (lambda: ".")


def configura(stato, genera, salvataggi):
    """From the program: stato() -> (allowed, reason); genera(style, text, output, seed, cot, max_seconds, low_vram, score,
    progress, cancelled) -> "fatto" event of the worker; salvataggi() -> folder (risultati/musica)."""
    global _stato, _genera, _salvataggi
    _stato, _genera, _salvataggi = stato, genera, salvataggi


def stato():
    return _stato()


def voce_gpu(node):
    return "pc:musica"


def clean(n):
    formato = str(n.get("formato") or "wav").strip().lower()
    if formato not in FORMATI:
        raise ValueError(t("Music: invalid format (wav or flac)"))
    cot = str(n.get("cot") or "full").strip().lower()
    if cot not in COT:
        raise ValueError(t("Music: invalid score (full, melody or off)"))
    try:
        secondi = n.get("max_secondi")  # it: key
        secondi = int(float(str(secondi if secondi not in (None, "") else 0).replace(",", ".")))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(t('Music: "at most" is a number of seconds')) from None
    if not (secondi == 0 or 10 <= secondi <= SECONDI[1]):
        raise ValueError(t('Music: "at most" goes from 10 to {max} seconds (0 = as long as the score lasts)',
                           max=SECONDI[1]))
    seme = n.get("seme")
    if seme not in (None, ""):
        try:
            seme = int(float(str(seme).replace(",", ".")))
        except (TypeError, ValueError, OverflowError):
            raise ValueError(t("Music: the seed is a whole number (empty = random)")) from None
    else:
        seme = None
    return {"stile": " ".join(str(n.get("stile") if n.get("stile") is not None else t(STILE)).split())[:500],
            "testo": str(n.get("testo") if n.get("testo") is not None else t(TESTO)).strip()[:6000],  # it: key
            "max_secondi": secondi, "formato": formato, "cot": cot, "seme": seme,  # it: keys
            "low_vram": comune.flag(n.get("low_vram")) if n.get("low_vram") is not None else False,
            "nome": re.sub(r"[^A-Za-z0-9_-]+", "_", str(n.get("nome") or "").strip())[:40],
            "values": comune.fixed_values(n.get("values"), t("Music"))}


def inputs(node):
    return list(INGRESSI)  # a wire or a fixed value wins over the field of the block


def outputs(node, sources):
    return {"audio": ("text", None), "secondi": ("number", None), "troncata": comune.BOOL,  # it: output names
            "strumentale": comune.BOOL, "seme": ("number", None), "spartito": ("text", None)}


def check(node, title, sources, fixed, fields):
    result = []
    ok, motivo = _stato()
    if not ok:
        result.append(("error", f"{title}: {motivo}"))
    for nome in INGRESSI:
        if nome in sources and sources[nome][0] in ("gate", "image"):
            cosa = t("a branch") if sources[nome][0] == "gate" else t("an image")
            result.append(("error", t("{title}: {input} receives {what}, not a text", title=title, input=port(nome),
                                      what=cosa)))
    if "seme" in sources and sources["seme"][0] == "choice":
        result.append(("error", t("{title}: the seed receives a choice, not a number", title=title)))
    stile = "stile" in sources or "stile" in fields or str(fixed.get("stile", "")).strip() or node["stile"]
    if not stile:
        result.append(("error", t("{title}: write the style (genre, voice, instruments, language, e.g. {example})",
                                  title=title, example=t(STILE))))
    testo = "testo" in sources or "testo" in fields or str(fixed.get("testo", "")).strip() or node["testo"]  # it: input name
    secondi = node["max_secondi"]  # it: key
    durata = t("{s} s at most", s=secondi) if secondi else t("as long as the score lasts (~1 minute)")
    result.append(("info", t("{title}: {what}, {length}, in risultati/musica", title=title,
                             what=t("a song") if testo else t("an instrumental"), length=durata)))
    return result


def _testo(v):
    return " ".join(comune.testo(v).split()) if not isinstance(v, str) else v.strip()


def run(node, arrived, sources, ctx=None):
    ctx = ctx or {}
    ok, motivo = _stato()
    if not ok or _genera is None:
        raise ValueError(motivo if not ok else t(_NON_CONFIGURATO))
    valori = {k: arrived.get(k) for k in INGRESSI}
    stile = _testo(valori["stile"]) if valori["stile"] not in (None, "") else node["stile"]
    testo = _testo(valori["testo"]) if valori["testo"] not in (None, "") else node["testo"]  # it: input name
    if not stile:
        raise ValueError(t("Music: the style is empty"))
    seme = valori["seme"]
    seme = int(comune.numero(seme, t("Music: the seed"))) if seme not in (None, "") else node["seme"]
    spartito = _testo(valori["spartito"]) if valori["spartito"] not in (None, "") else None
    nome = f"{node['nome'] or 'canzone'}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
    uscita = Path(_salvataggi()) / f"{nome}.{node['formato']}"
    fatto = _genera(stile, testo, uscita, seme, node["cot"], node["max_secondi"] or None, node["low_vram"],  # it: key
                    spartito, lambda ev: None, ctx.get("is_cancelled") or (lambda: False))
    log = ctx.get("log") or (lambda t: None)
    log(t("[flow] Music: {s} s of song in {took} s", s=fatto.get("secondi"),  # it: key
          took=(fatto.get("tempi") or {}).get("totale_s")))
    return {"audio": str(fatto.get("file") or uscita), "secondi": fatto.get("secondi"),  # it: output names
            "troncata": comune.SI if fatto.get("troncata") else comune.NO,
            "strumentale": comune.SI if fatto.get("strumentale") else comune.NO,
            "seme": fatto.get("seed"), "spartito": str(fatto.get("spartito") or "")}


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res),
            **{f"{title}.{k}": out.get(k, "") for k in ("audio", "secondi", "troncata")}}  # it: output names
