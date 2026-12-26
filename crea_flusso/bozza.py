"""The answer of the LLM -> a flow in the format of the program (the one FlowStore.validate and check_flow read), with
the corrections that do not change the meaning and a note for each one. Pure functions.

    nome      snake_case (at most NOME_MAX), different from the flows of the area (_2, _3...): Save flow overwrites none
    ingressi  unique snake_case names; the wires that start from start follow the corrected name
    blocchi   unique snake_case ids (start belongs to the program: an input block written by the LLM becomes start); types
              also in Italian (modulo, condizione, smista...) and English words; fields with the names of the engine (template,
              op, value...) or their most obvious Italian names (modulo, titolo, valori); comparisons written as symbols
              (>=, =, !=) -> gte, eq, ne
    fili      "da.uscita -> a.ingresso" (also →, =>), [da, a], {da, a} or {from, output, to, input}; attiva/immagini ->
              @attiva/@immagini; duplicates removed
    positions in columns, in the order of the wires (the LLM does not draw): every block to the right of those that feed it
    esempio   one value (text) for every input
Returns (flow, example, notes); ValueError if it is not a flow (the list of blocks is missing).
in_breve does the opposite: a flow of the program in the format of the answer, to ask the LLM to edit it."""
import re

from crea_modulo.bozza import snake, unico
from lingua import t

__all__ = ["NOME_MAX", "BLOCCHI_MAX", "FILI_MAX", "TIPI", "GATE", "IMAGES", "da_risposta", "disponi",  # it: names
           "in_breve"]

NOME_MAX, ID_MAX, BLOCCHI_MAX, FILI_MAX, INGRESSI_MAX = 64, 40, 40, 200, 20
GATE, IMAGES, START = "@attiva", "@immagini", "start"  # it: words
TIPI = {**{tipo: tipo for tipo in ("module", "condition", "switch", "merge", "transform", "calc", "http", "parse", "llm",
                                   "output", "browser", "loop", "video", "timestral", "profondita", "php_audit",
                                   "tribe", "voce", "chiamata", "maschera", "rileva", "classifica",
                                   "python", "testo3d", "musica")},  # it: types
        "modulo": "module", "decisione": "module", "condizione": "condition", "se": "condition", "if": "condition",  # it: words
        "smista": "switch", "unisci": "merge", "trasforma": "transform", "trasforma_testo": "transform",  # it: words
        "calcola": "calc", "richiesta": "http", "richiesta_http": "http", "leggi": "parse",
        "leggi_la_risposta": "parse", "genera": "llm", "llm_generativa": "llm", "salva": "output",  # it: words
        "salva_risultati": "output", "risultati": "output",  # it: words
        "previsione": "timestral", "prevedi": "timestral", "forecast": "timestral", "profondità": "profondita",  # it: words
        "depth": "profondita", "cervello": "tribe", "attività_cerebrale": "tribe", "attivita_cerebrale": "tribe",  # it: words
        "tribe_v2": "tribe", "tribev2": "tribe", "brain": "tribe", "analisi_php": "php_audit", "php": "php_audit",
        "audit_php": "php_audit", "microfono": "voce", "dettatura": "voce", "trascrizione": "voce",
        "trascrivi": "voce", "speech": "voce", "voce_microfono": "voce", "telefonata": "chiamata",
        "conversazione": "chiamata", "conversazione_vocale": "chiamata", "voce_in_loop": "chiamata",
        "scontorno": "maschera", "scontorna": "maschera", "rimuovi_sfondo": "maschera", "segmentazione": "maschera",
        "rilevamento": "rileva", "trova_oggetti": "rileva", "oggetti": "rileva", "detection": "rileva",
        "classificazione": "classifica", "classifica_foto": "classifica", "etichetta": "classifica",  # it: words
        "funzione": "python", "funzione_python": "python", "codice": "python", "script": "python",
        "3d": "testo3d", "testo_3d": "testo3d", "modello_3d": "testo3d", "oggetto_3d": "testo3d",  # it: words
        "trellis": "testo3d",  # it: words
        "canzone": "musica", "music": "musica", "song": "musica", "jingle": "musica", "yue": "musica",
        "request": "http", "http_request": "http", "read_the_response": "parse", "read_response": "parse",
        "save": "output", "save_results": "output", "results": "output", "calculate": "calc",
        "transform_text": "transform", "php_analysis": "php_audit", "brain_activity": "tribe", "microphone": "voce",
        "dictation": "voce", "transcription": "voce", "call": "chiamata", "phone_call": "chiamata",
        "conversation": "chiamata", "mask": "maschera", "remove_background": "maschera", "segmentation": "maschera",
        "detect": "rileva", "classify": "classifica", "classification": "classifica", "function": "python",
        "python_function": "python", "text_to_3d": "testo3d"}  # it: words
_INIZIO = {"start", "ingresso", "input", "inizio"}  # it: words
_OP = {">=": "gte", "≥": "gte", "=>": "gte", "gte": "gte", "<": "lt", "lt": "lt", "=": "eq", "==": "eq", "eq": "eq",
       "!=": "ne", "≠": "ne", "<>": "ne", "ne": "ne"}
_ALIAS = {"modulo": "template", "titolo": "title", "valori": "values", "metodo": "method", "indirizzo": "url",  # it: words
          "confronto": "op", "valore": "value", "colonne": "columns", "casi": "cases", "modo": "mode"}  # it: key
# aliases that hold only for some types: "modo" is "mode" of Merge, but Video and Loop have a real field "modo"
_ALIAS_SOLO = {"modo": ("merge",)}
_PROPRI = {"id", "tipo", "type", "x", "y"}
_FRECCIA = re.compile(r"\s*(?:->|→|=>)\s*")
_X0, _Y0, _DX, _DY = 40.0, 60.0, 320.0, 40.0


def _nome_porta(p):
    """The input written by the LLM -> the one the engine knows (with its @: attiva -> @attiva, and the same for the
    images)."""
    p = str(p or "").strip()
    nudo = p.lstrip("@").lower()
    if nudo in ("attiva", "gate"):
        return GATE
    if nudo in ("immagini", "images"):  # it: stored value
        return IMAGES
    return p


def _estremi(f):
    """(from, output, to, input) of a wire in one of the accepted forms, or None."""
    if isinstance(f, dict) and {"from", "to"} <= set(f):
        return str(f.get("from") or ""), str(f.get("output") or ""), str(f.get("to") or ""), str(f.get("input") or "")
    if isinstance(f, dict):
        f = [f.get("da") or f.get("from"), f.get("a") or f.get("to")]
    if isinstance(f, str):
        f = _FRECCIA.split(f.strip(), maxsplit=1)
    if not isinstance(f, (list, tuple)) or len(f) != 2:
        return None
    da, a = (str(x or "").strip() for x in f)
    if "." not in da or "." not in a:
        return None
    (n1, u), (n2, i) = da.split(".", 1), a.split(".", 1)
    return n1.strip(), u.strip(), n2.strip(), i.strip()


def _campi(g, tipo, note, nid):
    """The fields of the block in the format of the engine (without id, type and position)."""
    out = {}
    for k, v in g.items():
        if k in _PROPRI:
            k = None
        elif k in _ALIAS and (k not in _ALIAS_SOLO or tipo in _ALIAS_SOLO[k]):
            k = _ALIAS[k]
        if k and k not in out:
            out[k] = v
    if tipo == "condition" and "op" in out:
        op = _OP.get(str(out["op"]).strip().lower())
        if op and op != out["op"]:
            note.append(t('{id}: comparison "{old}" written as {new}', id=nid, old=out["op"], new=op))
        out["op"] = op or str(out["op"])
    if tipo == "module":
        out["template"] = str(out.get("template") or "").strip()
    return out


# the height on the canvas of every type of block without its wires (measured by eye on the page): the tool blocks with
# their fields are much taller than a module, and in a column they must not cover each other
_ALTEZZA = {"start": 110, "module": 150, "condition": 150, "switch": 150, "merge": 170, "transform": 250, "calc": 190,
            "http": 330, "parse": 230, "llm": 330, "output": 280, "browser": 470, "loop": 420, "video": 470,
            "timestral": 380, "profondita": 420, "php_audit": 360, "tribe": 430, "voce": 400, "chiamata": 430,
            "maschera": 420, "rileva": 420, "classifica": 420, "python": 330, "testo3d": 380, "musica": 460}  # it: key


def disponi(nodi, fili):
    """Positions in columns: start on the left, every block one column after the farthest one that feeds it (in a cycle,
    which the check reports, the blocks left go at the end). In the column one below the other, as tall as their
    type and their wires."""
    ids = [n["id"] for n in nodi]
    entra = {i: set() for i in ids}
    for f in fili:
        if f["from"] in entra and f["to"] in entra and f["from"] != f["to"]:
            entra[f["to"]].add(f["from"])
    colonna, resto = {}, list(ids)
    while resto:
        pronti = [i for i in resto if all(s in colonna for s in entra[i])]
        if not pronti:  # cycle: the first one left goes after all those already placed
            pronti = resto[:1]
        for i in pronti:
            colonna[i] = 1 + max((colonna[s] for s in entra[i] if s in colonna), default=-1)
            resto.remove(i)
    porte = {i: 0 for i in ids}
    for f in fili:
        for i in (f["from"], f["to"]):
            if i in porte:
                porte[i] += 1
    altezza = {}
    for n in nodi:
        c = colonna[n["id"]]
        n["x"], n["y"] = _X0 + c * _DX, _Y0 + altezza.get(c, 0.0)
        altezza[c] = altezza.get(c, 0.0) + _ALTEZZA.get(n.get("type"), 110) + 26.0 * max(2, porte[n["id"]]) + _DY
    return nodi


def da_risposta(dati, esistenti=()):
    """(flow, example, notes) from the answer of the LLM; esistenti = names of the flows of the area."""
    if not isinstance(dati, dict):
        raise ValueError(t("the answer is not a JSON object"))
    blocchi = dati.get("blocchi") if "blocchi" in dati else dati.get("nodes")  # it: key
    if not isinstance(blocchi, list):
        raise ValueError(t("the list of blocks is missing"))
    note = []
    nuovo_nome = t("flow##default name")
    nome_grezzo = dati.get("nome") or dati.get("name") or nuovo_nome
    nome = unico(snake(nome_grezzo, NOME_MAX, nuovo_nome), set(esistenti), NOME_MAX)
    if nome != str(nome_grezzo):
        note.append(t('name "{old}" written as {new}', old=nome_grezzo, new=nome))

    ingressi, campi_presi, nomi_ingressi = [], set(), {}
    for g in (dati.get("ingressi") if "ingressi" in dati else dati.get("inputs")) or []:  # it: key
        grezzo = str(g.get("nome") or g.get("name") or "") if isinstance(g, dict) else str(g or "")
        if not grezzo.strip() or len(ingressi) >= INGRESSI_MAX:
            continue
        n = unico(snake(grezzo, ID_MAX, t("field##default name")), campi_presi, ID_MAX)
        nomi_ingressi[grezzo.strip()] = n
        ingressi.append(n)
        if n != grezzo.strip():
            note.append(t('input field "{old}" written as {new}', old=grezzo.strip(), new=n))

    nodi, mappa, presi = [{"id": START, "type": "start"}], {}, {START}
    for g in blocchi:
        if not isinstance(g, dict):
            continue
        grezzo_id = str(g.get("id") or "").strip()
        tipo_grezzo = str(g.get("type") or g.get("tipo") or "").strip().lower()  # "type" wins if both are there
        if tipo_grezzo in _INIZIO or grezzo_id.lower() in _INIZIO and not tipo_grezzo:
            mappa[grezzo_id] = START
            continue
        tipo = TIPI.get(tipo_grezzo.replace(" ", "_"))
        if not tipo:
            note.append(t('block {id}: unknown type "{type}", removed', id=grezzo_id or "?", type=tipo_grezzo))
            continue
        if len(nodi) > BLOCCHI_MAX:
            note.append(t("more than {n} blocks: kept the first ones", n=BLOCCHI_MAX))
            break
        nid = unico(snake(grezzo_id or tipo, ID_MAX, tipo), presi, ID_MAX)
        if grezzo_id and grezzo_id not in mappa:
            mappa[grezzo_id] = nid
        nodi.append({"id": nid, "type": tipo, **_campi(g, tipo, note, nid)})
    for i in _INIZIO:
        mappa.setdefault(i, START)

    fili, visti = [], set()
    for f in (dati.get("fili") if "fili" in dati else dati.get("links") or dati.get("wires")) or []:
        if len(fili) >= FILI_MAX:
            note.append(t("more than {n} wires: kept the first ones", n=FILI_MAX))
            break
        e = _estremi(f)
        if not e:
            note.append(t('wire "{wire}" not readable, removed', wire=str(f)[:80]))
            continue
        da, uscita, a, ingresso = e
        da, a = mappa.get(da, da), mappa.get(a, a)
        if da == START:
            uscita = nomi_ingressi.get(uscita, uscita)
            if uscita not in ingressi and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,39}", uscita) \
                    and len(ingressi) < INGRESSI_MAX:  # a wire from an undeclared field: the field is added
                ingressi.append(uscita)
                note.append(t("input field {name} added (a wire uses it)", name=uscita))
        filo = {"from": da, "output": uscita, "to": a, "input": _nome_porta(ingresso)}
        chiave = tuple(filo.values())
        if chiave not in visti:
            visti.add(chiave)
            fili.append(filo)

    grezzo_esempio = dati.get("esempio") if isinstance(dati.get("esempio"), dict) else {}
    esempio = {}
    for k, v in grezzo_esempio.items():
        k = nomi_ingressi.get(str(k).strip(), str(k).strip())
        if k in ingressi and v is not None:
            esempio[k] = v if isinstance(v, str) else str(v)
    flusso = {"name": nome,
              "description": " ".join(str(dati.get("descrizione") or dati.get("description") or "").split())[:300],
              "inputs": ingressi, "nodes": disponi(nodi, fili), "links": fili}
    return flusso, esempio, note


def in_breve(flusso, esempio=None):
    """A flow of the program in the format the LLM writes (blocks without start and positions, wires as text): for
    "Edit with the LLM". Empty fields are removed (the prompt stays short)."""
    blocchi = []
    for n in flusso.get("nodes") or []:
        if n.get("type") == START:
            continue
        blocchi.append({"id": n.get("id"), "tipo": n.get("type"),
                        **{k: v for k, v in n.items() if k not in _PROPRI and v not in ("", [], {}, None)}})
    out = {"nome": flusso.get("name"), "descrizione": flusso.get("description") or "",
           "ingressi": list(flusso.get("inputs") or []), "blocchi": blocchi,  # it: key
           "fili": [f"{f.get('from')}.{f.get('output')} -> {f.get('to')}.{f.get('input')}" for f in flusso.get("links") or []]}
    if esempio:
        out["esempio"] = esempio
    return out
