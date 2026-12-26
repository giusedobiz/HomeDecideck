"""Loop block: runs a saved flow (the body, any chain of blocks) again round after round,
until the terminator stops it or the rounds are over (a maximum is mandatory, never infinite).

In every round the body receives, besides the inputs of the block, the feedback variables "precedente"
(output of the round before, as text or JSON) and "giro" (1, 2, 3...): they must be declared among the input
fields of the body flow to use them in its {{variables}}. Terminators: JSON signal (the output of the
body is JSON and the chosen field has the expected value: the data field comes out) or decision
(a module of the body answers yes/no, or a value reaches the threshold). Every round is saved in
tmp/<loop_id>/iter-NNN with manifest.json. The logic of the rounds is in loop_orchestratore.py.
"""
import json
from pathlib import Path

from lingua import request, t
from . import comune, loop_orchestratore as orc

TYPE, TITLE = "loop", "loop"
LENIENT = BRANCHES = False
THREADED = True  # the rounds call models and HTTP: slow work, in the pool of the engine, with ctx
MAX_GIRI_MAX = 1000
TERMINATORI = ("json", "decisione")
FEEDBACK = ("precedente", "giro")


def _testo(n, chiave, limite=200):
    return str(n.get(chiave) or "").strip()[:limite]


def clean(n):
    try:
        max_giri = int(n["max_giri"]) if n.get("max_giri") not in (None, "") else 10
    except (TypeError, ValueError):
        raise ValueError(t("Loop: the maximum number of rounds must be a number (e.g. 10)")) from None
    if not 1 <= max_giri <= MAX_GIRI_MAX:
        raise ValueError(t("Loop: the maximum number of rounds goes from 1 to {n}", n=MAX_GIRI_MAX))
    terminatore = _testo(n, "terminatore") or "json"
    if terminatore not in TERMINATORI:
        raise ValueError(t('Loop: the terminator is "json" (signal in the output) or "decisione" (yes/no)'))
    modo = _testo(n, "modo") or "sino"
    if modo not in ("sino", "soglia"):
        raise ValueError(t('Loop: the decision is "sino" (yes/no) or "soglia" (a number to reach)'))
    try:
        soglia = float(str(n.get("soglia") if n.get("soglia") not in (None, "") else "0.5").replace(",", "."))
    except ValueError:
        raise ValueError(t("Loop: the threshold must be a number (e.g. 0.8)")) from None
    errori = _testo(n, "errori") or "ferma"  # it: key
    if errori not in ("ferma", "continua"):  # it: key
        raise ValueError(t('Loop: with an error in a round you can use "ferma" (stop, the default) or "continua" (go '
                           "on)"))
    return {"inputs": comune.names(n.get("inputs"), t("Loop: inputs")),
            "values": comune.fixed_values(n.get("values"), "Loop"),
            "body_flow": _testo(n, "body_flow", 120), "body_output": _testo(n, "body_output", 120),
            "gate_output": _testo(n, "gate_output", 120), "max_giri": max_giri,
            "terminatore": terminatore, "campo": _testo(n, "campo") or "status",
            "atteso": _testo(n, "atteso") or "ok", "campo_dati": _testo(n, "campo_dati") or "data",
            "campo_decisione": _testo(n, "campo_decisione"), "modo": modo, "soglia": soglia,
            "errori": errori}  # it: key


def inputs(node):
    return node["inputs"]


def outputs(node, sources):
    return {"dato": ("text", None), "ultimo": ("text", None),  # it: output names
            "esito": ("choice", ["completato", "max_reached", "errore", "cancellato"]),  # it: stored values
            "completato": comune.BOOL, "giri": ("number", None), "cartella": ("text", None)}  # it: output names


def check(node, title, sources, fixed, fields):
    result = []
    comune.check_names(node["inputs"], title, result)
    comune.check_sources(node["inputs"], title, sources, fixed, fields, result)
    if not node["body_flow"]:
        result.append(("error", t("{name}: write the name of the saved flow to repeat (the body of the Loop)",
                                  name=title)))
    for nome in FEEDBACK:
        if nome in node["inputs"]:
            result.append(("warning", t('{name}: "{input}" is a feedback variable of the Loop: the body gets the value '
                                        "of the round, not the one of this input", name=title, input=nome)))
    if node["body_flow"]:
        fine = (t('when {field} is "{value}" ("{data}" comes out)', field=node["campo"], value=node["atteso"],
                  data=node["campo_dati"]) if node["terminatore"] == "json" else
                t("when the decision says yes") if node["modo"] == "sino" else
                t("when the value reaches {n}", n=f"{node['soglia']:g}"))
        result.append(("info", t('{name}: it repeats "{flow}" for at most {n} rounds and stops {when}; the body also '
                                 "receives precedente (the previous output) and giro (the round)", name=title,
                                 flow=node["body_flow"], n=node["max_giri"], when=fine)))
    return result


# fields of the body flow: the name of the saved flow and the chosen outputs (id.output), which the engine checks
CORPO = ("body_flow", "body_output", "gate_output")
CORPO_DA = ("giro", "precedente")  # it: the inputs that the block gives by itself to the body (besides its own inputs)


def _valore(uscita):
    """With a separate "Output that decides" the body returns {"valore", "decisione"}: for the data, the feedback of the
    next round (precedente) and ultimo only the value counts, not the wrapper."""
    if isinstance(uscita, dict) and set(uscita) == {"valore", "decisione"}:  # it: internal keys
        return uscita["valore"]  # it: internal key
    return uscita


def _come_testo(valore):
    """Output as text for the wires and for the feedback: dicts/lists as JSON, answers of the modules in words."""
    if isinstance(valore, (dict, list)) and not (isinstance(valore, dict) and valore.get("type") in
                                                  ("predicate", "choice", "score")):
        return json.dumps(orc.in_json(valore), ensure_ascii=False)
    return comune.testo(valore) if not isinstance(valore, str) else valore


def run(node, arrived, sources, ctx):
    esegui_corpo = (ctx or {}).get("run_flow_body")
    if not callable(esegui_corpo):
        raise ValueError(t("Loop: the body flow cannot run here (the flow engine is missing)"))
    if not node["body_flow"]:
        raise ValueError(t("Loop: write the name of the saved flow to repeat (the body of the Loop)"))
    base = {nome: _come_testo(arrived.get(nome)) for nome in node["inputs"]}
    immagini = list((ctx or {}).get("immagini") or [])  # it: key; the photos of this run reach the body too

    def corpo(feedback):
        ingressi = {**base, "precedente": _come_testo(_valore(feedback["precedente"])),
                    "giro": str(feedback["giro"]), **({"@images": immagini} if immagini else {})}
        decide = [node["gate_output"]] if node["terminatore"] == "decisione" and node["gate_output"] else []
        try:
            uscita, *decisione = orc.uscite_del_corpo(esegui_corpo, node["body_flow"], ingressi, node["body_output"], *decide)
        except orc.CorpoFallito as exc:
            raise ValueError(t("a block of the body failed: {error}", error=exc)) from None
        return {"valore": uscita, "decisione": decisione[0]} if decide else uscita  # it: internal keys

    cartella_base = (ctx or {}).get("tmp_dir") or str(Path(__file__).resolve().parent.parent / "tmp")
    orc.pulisci_vecchi(cartella_base)
    esito = orc.esegui_loop(corpo, {"max_giri": node["max_giri"], "errori": node["errori"],  # it: key
                                    "terminatore": {"tipo": node["terminatore"], "campo": node["campo"],
                                                     "atteso": node["atteso"],
                                                     "campo_dati": node["campo_dati"],
                                                     "campo_decisione": node["campo_decisione"],
                                                     "modo": node["modo"], "soglia": node["soglia"]}},
                            ingresso=base, cartella_base=cartella_base,
                            annullato=(ctx or {}).get("is_cancelled"))
    log = (ctx or {}).get("log")
    if log:
        with request(None):  # the log is the owner's: the program's language
            log(t('[flow] Loop {id}: {outcome} after {n} rounds (body "{flow}", data in {folder})', id=esito["loop_id"],
                  outcome=esito["esito"], n=esito["giri"], flow=node["body_flow"], folder=esito["cartella"]))  # it: key
    if esito["esito"] == "errore" and node["errori"] == "ferma":  # it: key
        raise ValueError(t("Loop stopped at round {n}: {error} (details in tmp/{folder} on the PC)", n=esito['giri'],
                           error=esito['errore'], folder=Path(esito['cartella']).name))  # it: key
    dato = _valore(esito["dato"])  # separate gate: the data is the output of the body, not the decision
    ultimo = _valore(esito["ultimo"])
    return {"dato": _come_testo(dato if dato is not None else ultimo),
            "ultimo": _come_testo(ultimo), "esito": esito["esito"],  # it: output names
            "completato": comune.SI if esito["completed"] else comune.NO,
            "giri": esito["giri"], "cartella": esito["cartella"]}  # it: key


def row(node, title, res):
    out = res.get("outputs") or {}
    return {f"{title}.stato": comune.stato(res), f"{title}.esito": out.get("esito", ""),
            f"{title}.giri": out.get("giri", ""), f"{title}.dato": str(out.get("dato", ""))[:500]}
