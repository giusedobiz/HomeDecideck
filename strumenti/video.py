"""Video block: extracts the frames from a file in assets/, an http/HLS address or a stream
(rtsp, rtmp, udp, webcam) with ffmpeg — downloaded at the first use next to the program — and gives them
one by one to the body flow, like the rows of a CSV: in parallel (configurable), results
in order, every frame saved in tmp/<loop_id>/. The frame reaches the modules of the body
from the same image input as the screenshot of the Browser (@immagini, through @images of the engine).

From files no selected frame is lost, and the body starts while ffmpeg is still extracting. Live (or with
"tempo reale") if the model is slower the last frame is kept and the skipped ones are counted: the delay never piles up.
The frames do not go through the page: everything runs on the PC. The extraction is in video_fotogrammi.py, the download
in video_ffmpeg.py, the rule of the home network in video_rete.py, the parallel map in loop_orchestratore.py."""
import base64
import itertools
import json
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from lingua import N_, carry, port, request, t

from . import comune, loop_orchestratore as orc, rete, video_ffmpeg, video_fotogrammi as vf, video_rete

TYPE, TITLE = "video", "video"
LENIENT = BRANCHES = False
THREADED = True  # ffmpeg and models: slow work, in the pool of the engine, with ctx
MAX_FOTOGRAMMI_MAX = 10000
ERRORI = ("ferma", "continua")  # it: a frame whose body fails: stops everything (default) or goes on
CORPO = ("body_flow", "body_output")  # body flow and chosen output (id.output): the engine checks them
CORPO_DA = ("fotogramma", "file_fotogramma")  # the inputs the block gives by itself to the body (besides its own)
_assets = lambda: video_ffmpeg.cartella_programma() / "assets"  # noqa: E731  the folder of the files read by name
_webcam = lambda: False  # noqa: E731  is the webcam allowed? (only for the warning of the check: ctx decides)
WEBCAM_SPENTA = (N_('the webcam of this PC is off for the flows: to use it turn on "Webcam in flows" in the program, '
                    "Internet access tab"))


def configura(assets=None, webcam=None):
    """From the program: assets() -> the folder of the files read by name (the same as Depth, Mask…); webcam() ->
    the consent given in the window."""
    global _assets, _webcam
    if assets:
        _assets = lambda: Path(assets())  # noqa: E731
    _webcam = webcam or _webcam


def _testo(n, chiave, limite=2000):
    return str(n.get(chiave) or "").strip()[:limite]


def _numero(n, chiave, default, nome):
    try:
        return float(str(n.get(chiave) if n.get(chiave) not in (None, "") else default).replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError(t("Video: {what} must be a number", what=nome)) from None


def _intero(n, chiave, default, nome, minimo, massimo):
    valore = int(_numero(n, chiave, default, nome))
    if not minimo <= valore <= massimo:
        raise ValueError(t("Video: {what} must be between {min} and {max}", what=nome, min=minimo, max=massimo))
    return valore


def clean(n):
    modo = _testo(n, "modo", 20) or "tutti"  # it: key
    if modo not in vf.MODI:
        raise ValueError(t('Video: the frames are "tutti" (all), "ogni_n" (one every N) or "ogni_t" (one every T '
                           "seconds)"))
    errori = _testo(n, "errori", 20) or "ferma"  # it: key
    if errori not in ERRORI:
        raise ValueError(t('Video: with a failed frame you can use "ferma" (stop, the default) or "continua" (go on)'))
    return {"inputs": comune.names(n.get("inputs"), t("Video: inputs")),
            "values": comune.fixed_values(n.get("values"), "Video"),
            "sorgente": _testo(n, "sorgente"), "modo": modo,
            "n": _intero(n, "n", 10, t("N (one frame every N)"), 1, 100000),
            "t_secondi": _numero(n, "t_secondi", 1.0, t("T (one frame every T seconds)")),  # it: key
            "inizio": _numero(n, "inizio", 0, t("the start in seconds")),
            "durata": _numero(n, "durata", 0, t("the duration in seconds")),
            "max_fotogrammi": _intero(n, "max_fotogrammi", 100, t("the maximum number of frames"), 1, MAX_FOTOGRAMMI_MAX),
            "resize": _intero(n, "resize", 768, t("the longest side (resize, 0 = original)"), 0, 8192),
            "body_flow": _testo(n, "body_flow", 120), "body_output": _testo(n, "body_output", 120),
            "paralleli": _intero(n, "paralleli", 4, t("the parallel frames"), 1, 32), "errori": errori,  # it: key
            "tempo_reale": comune.flag(n.get("tempo_reale")) if n.get("tempo_reale") is not None else False,
            "hwaccel": comune.flag(n.get("hwaccel")) if n.get("hwaccel") is not None else False}


def inputs(node):
    return node["inputs"]


def outputs(node, sources):
    return {"immagine": ("image", None), "risultati": ("text", None),  # it: output names
            "fotogrammi": ("number", None), "saltati": ("number", None), "falliti": ("number", None),  # it: output names
            "cartella": ("text", None), "esito": ("choice", ["completato"])}  # it: errors/Stop: the block fails


def check(node, title, sources, fixed, fields):
    result = []
    comune.check_names(node["inputs"], title, result)
    # "sorgente" written in the block wins; otherwise, if it is an input, it is needed like the others (wire, value or field)
    comune.check_sources([i for i in node["inputs"] if i != "sorgente" or not node["sorgente"]],  # it: input name
                         title, sources, fixed, fields, result)
    if "sorgente" in sources and sources["sorgente"][0] not in ("text", "choice"):  # it: input name
        result.append(("error", t("{name}: sorgente (the source) receives a value, not a file or an address (connect a "
                                  "text)", name=title)))
    if not node["sorgente"] and "sorgente" not in node["inputs"]:  # it: input name
        result.append(("error", t("{name}: write the source (a file in assets/, an http/HLS address or a stream)",
                                  name=title)))
    if node["sorgente"]:
        try:
            tipo, valore = vf.valida_sorgente(node["sorgente"], _assets())
            quale = {"file": t("file in assets/"), "rete": t("address or stream"), "webcam": "webcam"}[tipo]  # it: key
            scelta = {"tutti": t("all##frames"), "ogni_n": t("one every {n}", n=node["n"]),  # it: stored values
                      "ogni_t": t("one every {s} s", s=f"{node['t_secondi']:g}")}[node["modo"]]  # it: key
            lato = t("longest side {px} px", px=node["resize"]) if node["resize"] else t("original size")
            result.append(("info", t('{name}: source {kind} "{source}", frames: {which}, at most {n}, {size}', name=title,
                                     kind=quale, source=node["sorgente"][:80], which=scelta, n=node["max_fotogrammi"],
                                     size=lato)))
            if tipo == "file" and not Path(valore).is_file():
                result.append(("warning", t("{name}: the file is not in assets/ yet ({file})", name=title, file=valore)))
            if tipo == "webcam" and not _webcam():
                result.append(("warning", f"{title}: {t(WEBCAM_SPENTA)}"))
        except ValueError as exc:
            result.append(("error", f"{title}: {exc}"))
    if not node["body_flow"]:
        result.append(("info", t("{name}: without a body flow only the first frame comes out on the {output} output "
                                 "(connect it to the images input of a module); with the body, every frame runs it once",
                                 name=title, output=port("immagine"))))  # it: key
    if not video_ffmpeg.trova():
        result.append(("info", t("{name}: ffmpeg is not on this PC: at the first use the program downloads it next to "
                                 "itself ({file}), like cloudflared and ngrok", name=title,
                                 file=video_ffmpeg.percorso_noto().name)))
    return result


def _data_url(percorso):
    return "data:image/jpeg;base64," + base64.b64encode(Path(percorso).read_bytes()).decode()


def _consuma_in_diretta(args, cartella, ctx, ultimo, per_fotogramma, paralleli, **rete_ffmpeg):
    """INTERLEAVED consumption (real time): the extraction runs in a thread and the body
    starts at every frame taken, while ffmpeg is still working. At most "paralleli"
    bodies running: when they are all busy old frames are not queued, a free place is
    awaited and the last frame that arrived is taken (the replaced ones are the skipped ones).
    Returns (extracted frames, results in order of consumption, skipped)."""
    ferma = threading.Event()
    annullato_ctx = ctx.get("is_cancelled")

    def annullato():
        return ferma.is_set() or bool(annullato_ctx and annullato_ctx())

    esito = {}

    def estrai():
        try:
            esito["fotogrammi"] = vf.esegui_estrazione(args, cartella, annullato=annullato,
                                                       su_fotogramma=ultimo.metti, **rete_ffmpeg)
        except Exception as exc:  # noqa: BLE001 - passed on to the caller after the join
            esito["errore"] = exc  # it: key
        finally:
            ultimo.chiudi()

    thread = threading.Thread(target=carry(estrai), daemon=True)
    thread.start()
    lavori, in_corso, giro = [], set(), 0
    try:
        with ThreadPoolExecutor(max_workers=max(1, paralleli)) as pool:
            while True:
                # a failed body stops everything at once (the except below stops ffmpeg too), not when the extraction ends
                fallito = next((f.exception() for f in lavori if f.done() and f.exception()), None)
                if fallito:
                    raise fallito
                if len(in_corso) >= max(1, paralleli):
                    _, in_corso = wait(in_corso, return_when=FIRST_COMPLETED)
                    continue
                percorso = ultimo.prendi_attendendo()
                if percorso is None:
                    break
                lavoro = pool.submit(carry(per_fotogramma), (giro, percorso))
                giro += 1
                lavori.append(lavoro)
                in_corso.add(lavoro)
            risultati = [lavoro.result() for lavoro in lavori]
    except Exception:
        ferma.set()  # the body failed: stop ffmpeg too, no orphan process
        ultimo.chiudi()
        thread.join()
        raise
    thread.join()
    if "errore" in esito:  # it: key
        raise esito["errore"]  # it: key
    return esito.get("fotogrammi") or [], risultati, ultimo.saltati


def _lista_json(elementi, log, cartella):
    """The list of the results in JSON, always valid: if it exceeds TEXT_MAX the first elements that fit are kept
    (all of them stay in the iter-NNN files of the folder) and the log says so."""
    elementi = orc.in_json(elementi)
    testo = json.dumps(elementi, ensure_ascii=False)
    if len(testo) <= comune.TEXT_MAX:
        return testo
    tenuti, misura = [], 2
    for e in elementi:
        pezzo = len(json.dumps(e, ensure_ascii=False)) + 2
        if misura + pezzo > comune.TEXT_MAX:
            break
        tenuti.append(e)
        misura += pezzo
    with request(None):  # the log is the owner's: the program's language
        log(t("[flow] Video: results over 1 MB, the output has the first {n} of {total}; all in {folder}", n=len(tenuti),
              total=len(elementi), folder=cartella))
    return json.dumps(tenuti, ensure_ascii=False)


def _oggetto_json(valore):
    """A text that is a JSON object or list becomes the object; all the rest stays as it is."""
    if isinstance(valore, str) and valore.strip()[:1] in ("{", "["):
        try:
            return json.loads(valore)
        except ValueError:
            return valore
    return valore


def run(node, arrived, sources, ctx):
    ctx = ctx or {}
    log = ctx.get("log") or (lambda messaggio: None)
    dal_filo = comune.testo(arrived.get("sorgente", "")).strip() if "sorgente" in node["inputs"] else ""
    sorgente = dal_filo or node["sorgente"]  # the "sorgente" input, if it arrives, wins over the field written in the block
    assets = _assets()
    assets.mkdir(parents=True, exist_ok=True)
    tipo, valore = vf.valida_sorgente(sorgente, assets)
    if tipo == "file" and not Path(valore).is_file():
        raise ValueError(t('Video: the file "{file}" is not in assets/', file=Path(valore).name))
    if tipo == "webcam" and not ctx.get("allow_webcam"):  # whoever has the password of the page must not see the room
        raise ValueError(f"Video: {t(WEBCAM_SPENTA)}")
    if tipo == "rete":  # it: key; same rule of the home network as the HTTP and Browser blocks
        try:
            rete.controlla_url(valore, bool(ctx.get("allow_local")), ctx.get("deny_ports") or ())
        except ValueError as exc:
            raise ValueError(f"Video: {exc}") from None
    annullato = ctx.get("is_cancelled") or (lambda: False)
    exe = video_ffmpeg.assicura(log)
    diretta = node["tempo_reale"] or vf.e_diretta(tipo, valore)
    loop_id = orc.nuovo_loop_id()
    base_tmp = Path(ctx.get("tmp_dir") or (video_ffmpeg.cartella_programma() / "tmp"))
    orc.pulisci_vecchi(base_tmp)
    cartella = base_tmp / loop_id
    config = {"modo": node["modo"], "n": node["n"], "t_secondi": node["t_secondi"],  # it: key
              "inizio": node["inizio"], "durata": node["durata"],
              "max_fotogrammi": node["max_fotogrammi"], "resize": node["resize"], "hwaccel": node["hwaccel"]}
    args = vf.costruisci_argomenti(exe, tipo, valore, cartella, config)
    ultimo = vf.UltimoFotogramma()
    risultati, saltati = [], 0
    esegui_corpo = ctx.get("run_flow_body") if node["body_flow"] else None
    if node["body_flow"] and not callable(esegui_corpo):
        raise ValueError(t("Video: the body flow cannot run here (the flow engine is missing)"))
    base = {nome: comune.testo(arrived.get(nome)) for nome in node["inputs"]}

    falliti = []  # with "continua": (number of the frame, reason)

    def per_fotogramma(coppia):
        i, percorso = coppia
        if annullato():  # Stop or page closed: the frames still queued do not call the model
            raise ValueError(t("Video: canceled"))
        ingressi = {**base, "@images": [_data_url(percorso)], "fotogramma": str(i + 1),
                    "file_fotogramma": Path(percorso).name,
                    "@insieme": max(0, node["paralleli"] - 1)}  # the other bodies running: for the evaluations made together
        errore = ""
        try:
            uscita, = orc.uscite_del_corpo(esegui_corpo, node["body_flow"], ingressi, node["body_output"])
        except ValueError as exc:
            errore = t("frame {n}: {error}", n=i + 1, error=exc)
        if annullato():  # stopped halfway through the body: its output does not count
            raise ValueError(t("Video: canceled"))
        if errore:
            if node["errori"] == "ferma":  # it: key
                raise ValueError(errore)
            falliti.append((i + 1, errore))
            uscita = {"errore": errore}  # it: key; in its place in the list: the other results stay aligned
        orc.salva_iterazione(cartella, i + 1, {"fotogramma": Path(percorso).name}, uscita,
                             {"giro": i + 1, "errore": errore})  # it: key
        return uscita

    with video_rete.Passaggio(tipo, valore, ctx.get("allow_local"), ctx.get("deny_ports")) as passaggio:
        rete_ffmpeg = {"passaggio": passaggio} if tipo == "rete" else {}  # it: key; redirects too: same rule at every hop
        if diretta and node["body_flow"]:
            # interleaved real time: the body runs WHILE extracting, on the last frame
            # available when a place becomes free; the replaced ones are skipped
            fotogrammi, risultati, saltati = _consuma_in_diretta(
                args, cartella, ctx, ultimo, per_fotogramma, node["paralleli"], **rete_ffmpeg)
        elif node["body_flow"]:
            # from files: no selected frame is lost and the results are in order, but every body starts as soon as its
            # frame comes out of ffmpeg. At the first error (with "ferma") the extraction stops too
            def estrai(metti, fermo):
                numero = itertools.count()
                return vf.esegui_estrazione(args, cartella, annullato=lambda: fermo() or annullato(),
                                            su_fotogramma=lambda p: metti((next(numero), p)), **rete_ffmpeg)
            fotogrammi, risultati = orc.mappa_mentre_arrivano(estrai, per_fotogramma, node["paralleli"])
        else:
            fotogrammi = vf.esegui_estrazione(args, cartella, annullato=annullato, **rete_ffmpeg)
    if not fotogrammi:
        raise ValueError(t("Video: no frame extracted (check source, start and duration)"))
    falliti.sort()
    if falliti and len(falliti) == len(risultati):  # no good result: it is not a "completato"
        raise ValueError(t("Video: all {n} frames failed; the first one, {error}", n=len(falliti), error=falliti[0][1]))
    manifest = {"loop_id": loop_id, "sorgente": sorgente, "tipo": tipo, "diretta": diretta,
                "fotogrammi": [p.name for p in fotogrammi], "saltati": saltati,
                "falliti": [e for _, e in falliti], "config": orc.in_json(config), "body_flow": node["body_flow"]}
    orc.salva_manifest(cartella, manifest)
    with request(None):  # the log is the owner's: the program's language
        log(t('[flow] Video {id}: {n} frames from "{source}"', id=loop_id, n=len(fotogrammi), source=sorgente[:60])
            + (t(", {n} skipped (real time)", n=saltati) if saltati else "")
            + (t(", {n} failed ({list})", n=len(falliti), list=", ".join(str(i) for i, _ in falliti[:20]))
               if falliti else "")
            + t(" in {folder}", folder=cartella))
    # a body that ends in JSON (e.g. Merge in json mode) gives real objects in the list, not texts full of \"
    testo = _lista_json([_oggetto_json(r) for r in risultati], log, cartella) if risultati else ""
    return {"immagine": _data_url(fotogrammi[0]), "risultati": testo,  # it: output names
            "fotogrammi": len(fotogrammi), "saltati": saltati, "falliti": len(falliti), "cartella": str(cartella),  # it: key
            "esito": "completato"}  # it: stored value


def row(node, title, res):
    out = res.get("outputs") or {}
    b64 = str(out.get("immagine", "")).partition(",")[2]  # it: key
    return {f"{title}.stato": comune.stato(res), f"{title}.fotogrammi": out.get("fotogrammi", ""),
            f"{title}.saltati": out.get("saltati", ""),
            **({f"{title}.falliti": out.get("falliti", "")} if node.get("errori") == "continua" else {}),  # it: key
            f"{title}.immagine": f"immagine {max(1, round(len(b64) * 3 / 4 / 1024))} KB" if b64 else "",  # it: key
            f"{title}.risultati": str(out.get("risultati", ""))[:500]}
