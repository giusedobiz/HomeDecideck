"""Generic orchestrator of the rounds (Loop): repeats a body until the terminator, with a mandatory maximum of rounds.

Small functions: the terminators are pure and can be tested alone (JSON signal, yes/no decision or threshold),
the writing to tmp/<loop_id>/iter-NNN and the manifest are isolated, the parallel map keeps the order.
The body is any function: it receives the feedback of the round (round, previous output, inputs)
and returns the output of the round. The Loop block of the flows (loop.py) connects it to a saved flow;
other orchestrations (e.g. frames) can reuse mappa_mentre_arrivano and the terminators.
"""
import json
import os
import re
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from lingua import carry, t

from . import comune

ESITI = ("completato", "max_reached", "errore", "cancellato")  # it: stored values
SI = ("sì", "si", "vero", "true", "yes", "1")  # it: accepted values
NO = ("no", "falso", "false", "0")  # it: accepted values


GIORNI_TMP = 7  # the folders of rounds and frames older than this are removed from tmp/
LOOP_ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{8}$")


def pulisci_vecchi(cartella_base, giorni=GIORNI_TMP, adesso=None):
    """Removes from cartella_base (tmp/) the <loop_id> folders older than "giorni" days (modification date), so tmp
    does not grow without end. Only folders named like a loop_id, never links or loose files. Returns
    how many were removed; an error (open file) leaves the folder where it is."""
    base = Path(cartella_base)
    limite = (time.time() if adesso is None else adesso) - giorni * 86400
    tolte = 0
    for cartella in base.iterdir() if base.is_dir() else ():
        try:
            vecchia = cartella.stat().st_mtime < limite
        except OSError:
            continue
        if (vecchia and LOOP_ID_RE.match(cartella.name) and cartella.is_dir() and not cartella.is_symlink()
                and not cartella.is_junction()):
            shutil.rmtree(cartella, ignore_errors=True)
            tolte += not cartella.exists()
    return tolte


def nuovo_loop_id():
    """Unique name for the run: time plus a random part (folder tmp/<loop_id>)."""
    return datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]


def in_json(valore):
    """Value that can be saved in JSON: dicts/lists/numbers/texts stay, the rest becomes text."""
    if valore is None or isinstance(valore, (str, int, float, bool)):
        return valore
    if isinstance(valore, dict):
        return {str(k): in_json(v) for k, v in valore.items()}
    if isinstance(valore, (list, tuple)):
        return [in_json(v) for v in valore]
    return str(valore)


def leggi_path(oggetto, path):
    """Value in a dict/list along a path (e.g. 'state.code', 'rows.0' or 'rows[0]'): (found, value)."""
    if isinstance(oggetto, dict) and path in oggetto:
        return True, oggetto[path]  # a key written exactly like that, also with dots or brackets
    return comune.leggi_percorso(oggetto, path)


def _come_json(uscita):
    """The output as a JSON object: the dict as it is, the text parsed (also the first {...} inside prose)."""
    if isinstance(uscita, dict):
        return uscita, True
    if not isinstance(uscita, str):
        return None, False
    testo = uscita.strip()
    try:
        dato = json.loads(testo)
        return (dato, True) if isinstance(dato, dict) else (None, False)
    except ValueError:
        inizio, fine = testo.find("{"), testo.rfind("}")
        if 0 <= inizio < fine:
            try:
                dato = json.loads(testo[inizio:fine + 1])
                return (dato, True) if isinstance(dato, dict) else (None, False)
            except ValueError:
                pass
    return None, False


def _si_no(valore):
    """True/False from a yes/no written in one of the ways of SI and NO (also the true of JSON and 1), otherwise None."""
    testo = comune.norm(valore)
    return True if testo in SI else False if testo in NO else None


def _uguali(a, b):
    """Comparison of the signal. The expected value is written in the block, so it is always a text: a true/false of the
    JSON is equal to true, vero, sì or 1. For the rest like Switch and Condition (numbers by value, upper and lower case
    are the same)."""
    if isinstance(a, bool) or isinstance(b, bool):
        x, y = _si_no(a), _si_no(b)
        return x is not None and x == y
    return comune.stesso(a, b)


def valuta_segnale_json(uscita, campo="status", atteso="ok", campo_dati="data"):
    """JSON SIGNAL terminator (pure): if campo has the expected value it stops and the output of the Loop is campo_dati.
    Output that is not JSON or missing field: it does not stop and says so (never an exception)."""
    oggetto, valido = _come_json(uscita)
    if not valido:
        return {"ferma": False, "dato": None, "json": False,  # it: key
                "dettaglio": t("the output is not JSON: the round does not stop the Loop")}
    trovato, valore = leggi_path(oggetto, campo or "status")
    if not trovato:
        return {"ferma": False, "dato": None, "json": True,  # it: key
                "dettaglio": t('the JSON has no field "{field}": the round goes on', field=campo)}
    if not _uguali(valore, atteso):
        return {"ferma": False, "dato": None, "json": True,  # it: key
                "dettaglio": t('{field} is "{value}", not "{expected}": the round goes on', field=campo, value=valore,
                               expected=atteso)}
    _, dato = leggi_path(oggetto, campo_dati) if campo_dati else (True, oggetto)
    return {"ferma": True, "dato": dato, "json": True,  # it: key
            "dettaglio": t('{field} is "{value}": Loop stopped, the field "{data}" comes out', field=campo, value=atteso,
                           data=campo_dati)}


def _numero(valore):
    """Number from a raw value (text with a decimal comma, sì/no), or None."""
    if isinstance(valore, bool):
        return 1.0 if valore else 0.0
    if isinstance(valore, (int, float)):
        return float(valore)
    if isinstance(valore, dict):  # an answer without a value, an object: it is not a number
        return None
    detto = _si_no(valore)
    if detto is not None:
        return 1.0 if detto else 0.0
    return comune.leggi_numero(str(valore or "").replace(" ", ""))


def valuta_decisione(valore, modo="sino", soglia=0.5):
    """DECISION GATE terminator (pure): yes stops, no goes on. Accepts the raw answer of a module
    (predicate: probability; score: value), a dict {'decisione': ...}, sì/no texts and numbers.
    With modo 'soglia' it stops when the number (probability or value) reaches the threshold."""
    if isinstance(valore, dict) and "decisione" in valore:
        valore = valore["decisione"]
    numero = None
    if isinstance(valore, dict):
        tipo = valore.get("type")  # without the value it stays None: not readable, not zero
        if tipo == "predicate" and valore.get("probability") is not None:
            numero = float(valore["probability"])
        elif tipo == "score" and valore.get("score") is not None:
            numero = float(valore["score"])
        elif tipo == "choice":
            valore = str(valore.get("choice") or "")
    if numero is None:
        numero = _numero(valore)
    if numero is None:
        return {"ferma": False, "valore": in_json(valore),  # it: internal keys
                "dettaglio": t('unreadable decision ("{text}"): it counts as no, the round goes on', text=str(valore)[:60])}
    if modo == "soglia":
        ferma = numero >= float(soglia)
        valori = {"n": f"{numero:g}", "threshold": f"{float(soglia):g}"}
        dettaglio = t("value {n} ≥ threshold {threshold}: Loop stopped", **valori) if ferma else \
            t("value {n} < threshold {threshold}: the round goes on", **valori)
    else:
        ferma = numero >= 0.5
        dettaglio = t("decision: yes, Loop stopped") if ferma else t("decision: no, the round goes on")
    return {"ferma": ferma, "valore": numero, "dettaglio": dettaglio}  # it: internal keys


def valuta_terminatore(terminatore, uscita):
    """The chosen terminator on an output (pure). esegui_loop applies the maximum of rounds."""
    tipo = (terminatore or {}).get("tipo") or "json"
    if tipo == "decisione":
        campo = (terminatore or {}).get("campo_decisione") or ""
        valore = uscita
        if campo:
            oggetto, valido = _come_json(uscita)
            trovato, preso = leggi_path(oggetto, campo) if valido else (False, None)
            valore = preso if trovato else uscita
        esito = valuta_decisione(valore, (terminatore or {}).get("modo") or "sino",
                                 (terminatore or {}).get("soglia", 0.5))
        return {**esito, "dato": uscita, "json": None}
    return valuta_segnale_json(uscita, (terminatore or {}).get("campo") or "status",
                                (terminatore or {}).get("atteso", "ok"),
                                (terminatore or {}).get("campo_dati", "data"))


def mappa_mentre_arrivano(produci, funzione, lavoratori=4):
    """Applies funzione to every element, in parallel, while the elements are still arriving: produci(metti, fermo) calls
    metti(element) for each one and, when fermo() becomes true (a job has failed), it can stop. At the first error the
    jobs not started yet no longer start and the error comes out, even if produci stopped because of it.
    Returns (what produci returns, the results in the order of arrival)."""
    fallito, lavori = threading.Event(), []

    @carry
    def uno(elemento):
        if fallito.is_set():
            return None  # nobody looks at it: the error comes out further down
        try:
            return funzione(elemento)
        except BaseException:
            fallito.set()
            raise

    def errore():
        return next((f.exception() for f in lavori if f.done() and not f.cancelled() and f.exception()), None)

    with ThreadPoolExecutor(max_workers=max(1, int(lavoratori or 1))) as pool:  # on exit it waits for the ones that started
        try:
            prodotto = produci(lambda elemento: lavori.append(pool.submit(uno, elemento)), fallito.is_set)
        except BaseException:
            pool.shutdown(wait=True, cancel_futures=True)
            if errore():
                raise errore() from None
            raise
    if errore():
        raise errore()
    return prodotto, [f.result() for f in lavori]


def mappa_parallela_ordinata(elementi, funzione, lavoratori=4):
    """Applies funzione to every element in parallel: the results come back in the order of the elements,
    even if the jobs finish out of order (like the CSV rows)."""
    elementi = list(elementi)
    if not elementi:
        return []
    return mappa_mentre_arrivano(lambda metti, fermo: [metti(e) for e in elementi], funzione, lavoratori)[1]


def _scrivi_json(percorso, dato):
    percorso.write_text(json.dumps(in_json(dato), ensure_ascii=False, indent=1), encoding="utf-8")


def salva_manifest(cartella, manifest):
    """Atomic manifest.json: the temporary file is written and then replaces it (never half a manifest)."""
    provvisorio = cartella / "manifest.json.tmp"
    _scrivi_json(provvisorio, manifest)
    os.replace(provvisorio, cartella / "manifest.json")


def salva_iterazione(cartella, giro, ingresso, uscita, meta):
    """iter-NNN with input, output and meta of the round."""
    dentro = cartella / f"iter-{giro:03d}"
    dentro.mkdir(parents=True, exist_ok=True)
    _scrivi_json(dentro / "input.json", ingresso)
    _scrivi_json(dentro / "output.json", {"output": uscita})
    _scrivi_json(dentro / "meta.json", meta)
    return dentro


def esegui_loop(corpo, config, ingresso=None, cartella_base=None, annullato=None, loop_id=None):
    """Repeats corpo(feedback) until the terminator, at most config['max_giri'] rounds (mandatory, ≥1).

    feedback = {"giro": n (from 1), "precedente": output of the round before ("" in the first), "ingresso": ...,
    "loop_id": ...}. Every round is saved in cartella_base/<loop_id>/iter-NNN plus manifest.json.
    Errors of the body: saved in the round; policy config['errori']: 'ferma' (default, declared error
    outcome) or 'continua'. annullato(): if true before a round, no new round starts.
    Returns {loop_id, cartella, esito, completed, giri, dato, ultimo, errore, iterazioni}."""
    config = dict(config or {})
    try:
        max_giri = int(config.get("max_giri"))
    except (TypeError, ValueError):
        raise ValueError(t("Loop: the maximum number of rounds is mandatory (a number from 1 up)")) from None
    if max_giri < 1:
        raise ValueError(t("Loop: the maximum number of rounds must be at least 1"))
    terminatore = config.get("terminatore") or {"tipo": "json"}
    politica = config.get("errori") or "ferma"  # it: key
    loop_id = loop_id or nuovo_loop_id()
    cartella = Path(cartella_base) / loop_id if cartella_base else None
    if cartella:
        cartella.mkdir(parents=True, exist_ok=True)
    manifest = {"loop_id": loop_id, "stato": "in_corso", "max_giri": max_giri,  # it: keys of the manifest
                "terminatore": in_json(terminatore), "errori": politica,  # it: key
                "iniziato": datetime.now().isoformat(timespec="seconds"), "iterazioni": []}
    if cartella:
        salva_manifest(cartella, manifest)
    risultato = {"loop_id": loop_id, "cartella": str(cartella) if cartella else "", "esito": "max_reached",  # it: key
                 "completed": False, "giri": 0, "dato": None, "ultimo": None, "errore": "",  # it: keys of the result
                 "iterazioni": []}
    precedente = ""
    for giro in range(1, max_giri + 1):
        if annullato and annullato():
            risultato["esito"] = "cancellato"
            break
        feedback = {"giro": giro, "precedente": precedente, "ingresso": ingresso, "loop_id": loop_id}  # it: names
        t0 = time.monotonic()
        meta = {"giro": giro, "iniziato": datetime.now().isoformat(timespec="seconds"), "terminatore": None,
                "errore": ""}  # it: key of the manifest
        uscita, errore = None, ""
        try:
            uscita = corpo(feedback)
            meta["terminatore"] = valuta_terminatore(terminatore, uscita)
        except Exception as exc:  # the error of the round is declared and saved, never silent
            errore = f"{type(exc).__name__}: {exc}"
        meta.update({"ms": round((time.monotonic() - t0) * 1000, 1), "errore": errore,  # it: keys
                     "finito": datetime.now().isoformat(timespec="seconds")})
        risultato.update({"giri": giro, "ultimo": uscita})
        risultato["iterazioni"].append(meta)
        manifest["iterazioni"] = risultato["iterazioni"]
        if cartella:
            salva_iterazione(cartella, giro, feedback, uscita, meta)
            salva_manifest(cartella, {**manifest, "esito_parziale": "errore" if errore else  # it: stored values
                                      ("completato" if (meta["terminatore"] or {}).get("ferma") else "in_corso")})  # it: key
        if errore:
            risultato["errore"] = errore  # it: key of the result
            if politica == "continua" and giro < max_giri:
                precedente = uscita if uscita is not None else precedente
                continue
            risultato["esito"] = "errore"  # it: stored value
            break
        precedente = uscita
        if meta["terminatore"]["ferma"]:  # it: key
            risultato.update({"esito": "completato", "completed": True, "dato": meta["terminatore"].get("dato")})
            break
        if annullato and annullato():  # stopped during the round (also the last one): it is not a "maximum reached"
            risultato["esito"] = "cancellato"
            break
    manifest.update({"stato": risultato["esito"], "esito": risultato["esito"],
                     "completed": risultato["completed"], "giri": risultato["giri"],
                     "errore": risultato["errore"], "finito": datetime.now().isoformat(timespec="seconds")})  # it: key
    if cartella:
        salva_manifest(cartella, manifest)
    return risultato


class CorpoFallito(ValueError):
    """A block of the body flow failed (the message is its reason)."""


def uscite_del_corpo(esegui_corpo, flusso, ingressi, *specifiche):
    """Runs the body flow once and returns its chosen outputs, in order: the same step for Loop, Video,
    Speech and Call. CorpoFallito if a block of the body failed, except the ones the flow made up for
    by itself with a "first available" Merge (done["coperti"], the engine tells them)."""
    fatto = esegui_corpo(flusso, ingressi)
    coperti = fatto.get("coperti") or ()
    for nid, res in (fatto.get("nodes") or {}).items():
        if res.get("status") == "error" and nid not in coperti:
            raise CorpoFallito(res.get("reason") or t("the block {id} failed", id=nid))
    return [estrai_da_esecuzione(fatto, s) for s in specifiche]


def estrai_da_esecuzione(done, specifica=""):
    """Output from the done event of a flow that ran (pure). specifica 'id.output' or only 'output': without it, the
    first output of the last block that ran in the order of the flow (done["order"]: not the last one to finish, which with
    two parallel blocks changes from one round to the next). An output on a branch not taken this time is empty; one that
    does not exist in the flow at all is an error."""
    nodi = (done or {}).get("nodes") or {}
    ordine = [nid for nid in (done or {}).get("order") or nodi if nid in nodi]
    saltati = any(res.get("status") == "skipped" for res in nodi.values())

    def del_nodo(res, nome=None):
        for chiave in ("outputs", "answers", "values"):
            dati = res.get(chiave) or {}
            if nome and nome in dati:
                return True, dati[nome]
            if not nome and dati:
                return True, next(iter(dati.values()))
        if not nome and "result" in res:
            return True, res["result"]
        return False, None

    specifica = str(specifica or "").strip()
    if "." in specifica:
        nid, nome = specifica.split(".", 1)
        res = nodi.get(nid) or {}
        if res.get("status") == "skipped":
            return ""
        trovato, valore = del_nodo(res, nome)
        if not trovato:
            raise ValueError(t('the body flow has no output "{output}"', output=specifica))
        return valore
    for nid in reversed(ordine):
        res = nodi[nid]
        if res.get("status") != "done" or (saltati and not specifica and "values" in res):  # the input is not an output
            continue
        trovato, valore = del_nodo(res, specifica or None)
        if trovato:
            return valore
    if saltati:
        return ""
    raise ValueError(t('the body flow produced no output "{output}"', output=specifica) if specifica else
                     t("the body flow produced no output"))
