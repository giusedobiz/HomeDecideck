"""The "Create flow with the LLM" service, as a generator of events (like Create module). The LLM works with a list of
actions (tools) written in the prompt, one per answer: crea_moduli (the missing modules, made by Create module with the
same LLM) or flusso (the program checks it like the page and sends back the errors). So it works with any
local LLM, also without native tool calls. Everything that touches LM Studio and the stores comes from outside:
    genera, costruisci, flusso_system, llm_locali, cloud, cfg, log       like Create module
    creatore                                                             crea_modulo.Creatore (choice of the LLM and modules)
    valida(flow) -> flow | ValueError                                    FlowStore.validate
    verifica(flow, nuovi) -> {errors, warnings, infos}                   check_flow with the new modules not saved yet
    salva_modulo(module) -> module | ValueError                          the store of the modules of the area
    opzionali() -> types                                                 optional blocks that are allowed (Forecast)

Run (events start, carico, passo, moduli, modulo, correzione, done | error), at most PASSI answers of the LLM:
    crea_moduli -> up to MODULI_PASSO modules together (MODULI_MAX in all) -> names, variables and outputs in the story
    flusso      -> bozza.da_risposta -> valida -> verifica: without errors it is done; otherwise the errors in the story
                   (at most CORREZIONI rounds), then the proposal with the fewest errors is kept. A field written in an
                   impossible shape (a number instead of a list) is an error to correct too, never the end of the run
    done {flusso (NOT saved), esempio, moduli (created and SAVED: the flow uses them and without them the check and Run would
          not work), errori, avvisi, note, llm, token, ms}. Never in the System area.
Edit with the LLM: base (the previous flow) and modifica (what to change, in words): the flow in the format of the answer
and the request open the story; the LLM replies as always (crea_moduli or flusso) and the name stays the previous one."""
import concurrent.futures
import json
import time

import lingua
import sistema
from accorcia import prompt as AP
from crea_modulo.bozza import unico
from lingua import N_, carry, t
from ottimizza.diario import registra

from . import bozza as B
from . import catalogo as C
from . import contesto as X
from . import prompt as P

__all__ = ["PASSI", "CORREZIONI", "MODULI_PASSO", "MODULI_MAX", "MAX_TOKEN", "TENTATIVI", "MODIFICA_MAX",  # it: names
           "Progettista"]

PASSI, CORREZIONI = 6, 3         # answers of the LLM in all; rounds of correction of a flow with errors
MODULI_PASSO, MODULI_MAX = 4, 6  # modules created in one answer and in the whole run
MAX_TOKEN = 8000
TENTATIVI = (None, 0)            # temperature of the flow, then 0 if the answer is not readable
RICHIESTA_MAX, ESEMPIO_MAX, ERRORI_STORIA, MODIFICA_MAX = 4000, 6000, 12, 2000
SBAGLIATI = (ValueError, TypeError, AttributeError, KeyError, IndexError)  # a field with a wrong shape in the answer


class Progettista:
    def __init__(self, *, genera, costruisci, creatore, valida, verifica, salva_modulo, flusso_system, llm_locali,
                 opzionali=lambda: (), log=lambda t: None, orologio=time.monotonic):
        self.genera, self.costruisci, self.creatore, self.valida = genera, costruisci, creatore, valida
        self.verifica, self.salva_modulo, self.flusso_system = verifica, salva_modulo, flusso_system
        self.llm_locali, self.opzionali, self.log, self.orologio = llm_locali, opzionali, log, orologio

    def _leggi(self, nodo, valori, llm):
        """(JSON data, tokens) of an answer of the LLM; ValueError with the reason if it cannot be read."""
        token, motivo = 0, t("answer not readable")
        for temperatura in TENTATIVI:
            r = self.genera(AP.richiesta(nodo, valori, llm, self.costruisci, MAX_TOKEN, temperatura))
            token += int((r.get("meta") or {}).get("tokens_in") or 0) + int(r.get("token") or 0)
            dati = AP.leggi_json(r.get("testo"))  # it: key
            if isinstance(dati, dict) and (dati.get("azione") or dati.get("blocchi") or dati.get("moduli")):  # it: key
                return dati, token
            motivo = (t("answer cut (too long): ask for a smaller flow") if AP.leggi_tagliato(r.get("testo"))  # it: key
                      else t("the answer is not a JSON with an action"))
        raise ValueError(t("the LLM {llm}: {why}", llm=llm, why=motivo))

    def _moduli(self, richiesti, llm, presi, area):
        """Creates the requested modules (together, like the parallel requests of LM Studio): ([(module | None, description,
        reason)] in order, tokens used). The names stay unique also among modules created at the same moment."""
        def uno(m):
            fine = None
            for ev in self.creatore.crea(m["descrizione"], m.get("esempio") or "", llm, sorted(presi), area):
                if ev.get("event") in ("done", "error"):
                    fine = ev
            return fine or {"event": "error", "message": t("interrupted##run")}

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(richiesti))) as pool:
            esiti = list(pool.map(carry(uno), richiesti))
        out, token = [], sum(int(ev.get("token") or 0) for ev in esiti)
        for m, ev in zip(richiesti, esiti):
            if ev.get("event") != "done":
                out.append((None, m["descrizione"], str(ev.get("message") or "")[:200]))
                continue
            modulo = dict(ev["modulo"])  # it: key
            modulo["name"] = unico(modulo["name"], presi)
            out.append((modulo, m["descrizione"], ""))
        return out, token

    @staticmethod
    def _richiesti(dati):
        """What the crea_moduli action asks for: one {descrizione, esempio} for every module to make (at most MODULI_PASSO of
        them)."""
        out, moduli = [], dati.get("moduli")  # it: key
        for m in moduli if isinstance(moduli, list) else [moduli]:
            if isinstance(m, str):
                m = {"descrizione": m}
            if isinstance(m, dict) and len(str(m.get("descrizione") or m.get("description") or "").strip()) >= 10:
                out.append({"descrizione": str(m.get("descrizione") or m.get("description")).strip()[:2000],
                            "esempio": str(m.get("esempio") or m.get("example") or "")[:ESEMPIO_MAX]})
        return out[:MODULI_PASSO]

    @staticmethod
    def _errori(check):
        return [f"[{e.get('node') or '?'}] {e.get('message')}" for e in (check or {}).get("errors") or []]

    def _campo_sbagliato(self, bozza):
        """"[id] the field "x" is not good: reason" of the first block that the program refuses on its own; None if all go."""
        def rifiuto(nodo):
            try:
                self.valida({"name": "x", "inputs": [], "nodes": [{"id": B.START, "type": "start"}, nodo], "links": []})
            except SBAGLIATI as exc:
                return exc
            return None
        for n in (n for n in bozza["nodes"] if n.get("type") != "start"):
            motivo = rifiuto(n)
            if motivo is None:
                continue
            campo = next((k for k in n if k not in ("id",
                                                    "type") and rifiuto({a: b for a, b in n.items() if a != k}) is None),
                         None)
            detto = str(motivo) if isinstance(motivo, ValueError) else t("it has a shape the program cannot read")
            return f"[{n.get('id')}] " + (t('the field "{field}" is not good: {why}', field=campo,
                                            why=detto) if campo else detto)
        return None

    def crea(self, richiesta, esempio="", voluto=None, moduli=(), flussi=(), area=None, base=None, modifica=""):
        """Events of the run (see the comment of the module). moduli and flussi: those of the area (from the store)."""
        t0 = self.orologio()
        if sistema.is_locked(area or ""):
            yield {"event": "error", "message": lingua.t(sistema.MESSAGE)}
            return
        richiesta = str(richiesta or "").strip()
        modifica = " ".join(str(modifica or "").split())[:MODIFICA_MAX]
        if base and len(richiesta) < 10:  # the previous request can be missing: the flow is enough
            richiesta = str(base.get("description") or base.get("name") or "")
        if len(richiesta) < 10 and not base:
            yield {"event": "error", "message": lingua.t("describe what the flow must do (at least a few words)")}
            return
        if base and len(modifica) < 3:
            yield {"event": "error", "message": lingua.t("write what to change in the flow")}
            return
        llm, perche = self.creatore.scegli(voluto)
        if not llm:
            perche = perche.replace(lingua.t("Create module"), lingua.t("Create flow"))  # the reason is the one of Creatore
            yield {"event": "error", "message": perche}
            return
        caricato = any(m["id"] == llm and m.get("caricato") for m in self.llm_locali() or [])  # it: key
        nodo, fonte = P.nodo_flusso(self.flusso_system())
        yield {"event": "start", "llm": llm, "caricato": caricato, "modifica": bool(base),  # it: key
               "prompt": lingua.t("System flow crea_flusso") if fonte == "system" else lingua.t("copy in the program")}
        if not caricato:
            yield {"event": "carico", "llm": llm}
        moduli = [m for m in moduli or [] if isinstance(m, dict) and m.get("name")]
        presi = {m["name"] for m in moduli}
        nomi_flussi = [f["name"] for f in flussi or [] if isinstance(f, dict) and f.get("name")
                       and not (base and f["name"] == base.get("name"))]  # edit: the previous name stays free
        nuovi, storia, token, migliore, correzioni = {}, [], 0, None, 0
        if base:
            storia.append(lingua.t("Starting flow to edit (JSON):\n{json}\nChange requested by the user: {change}\nReply "
                                   "with the whole edited flow (action flusso): change only what is needed, the rest (ids, "
                                   "names and wires) stays the same; if modules are needed that are not there, crea_moduli "
                                   "first.",
                                   json=json.dumps(B.in_breve(base), ensure_ascii=False), change=modifica))
        valori = {"richiesta": richiesta[:RICHIESTA_MAX],
                  "esempio": str(esempio or "").strip()[:ESEMPIO_MAX] or lingua.t("(none)##list"),
                  "blocchi": C.testo_catalogo(avanzati=bool(nomi_flussi),  # it: key
                                              opzionali=tuple(self.opzionali() or ())),
                  "flussi": X.testo_flussi(flussi)}  # it: key
        try:
            for passo in range(1, PASSI + 1):
                valori["moduli"] = X.testo_moduli(moduli + list(nuovi.values()))  # it: key
                valori["storia"] = "\n".join(storia) or lingua.t("(nothing: it is the first answer)")
                yield {"event": "passo", "n": passo, "di": PASSI}
                dati, t = self._leggi(nodo, valori, llm)
                token += t
                azione = str(dati.get("azione") or ("flusso" if "blocchi" in dati else "")).strip().lower()  # it: key
                if azione == "crea_moduli":  # it: stored value
                    richiesti = self._richiesti(dati)[:max(0, MODULI_MAX - len(nuovi))]
                    if not richiesti:
                        storia.append(lingua.t("Step {n}: crea_moduli without valid modules (each one needs a description) "
                                               "or over the maximum of {max}: write the flow with the modules that are there.",
                                               n=passo, max=MODULI_MAX))
                        continue
                    yield {"event": "moduli", "n": len(richiesti)}  # it: stored value
                    righe, (fatti, t) = [], self._moduli(richiesti, llm, presi, area)
                    token += t
                    for modulo, descrizione, motivo in fatti:
                        if modulo:
                            nuovi[modulo["name"]] = modulo
                            yield {"event": "modulo", "nome": modulo["name"],  # it: stored value
                                   "domande": len(modulo["questions"])}  # it: key
                            righe.append(lingua.t("created {name}", name=modulo["name"]))
                        else:
                            yield {"event": "modulo", "errore": motivo, "descrizione": descrizione[:120]}  # it: key
                            righe.append(lingua.t('not created "{what}": {why}', what=descrizione[:80], why=motivo))
                    storia.append(lingua.t("Step {n}: crea_moduli: {list}. The created modules are in the list.", n=passo,
                                           list="; ".join(righe)))
                    continue
                if azione != "flusso":  # it: stored value
                    storia.append(lingua.t('Step {n}: unknown action "{action}": reply with crea_moduli or flusso.', n=passo,
                                           action=azione or "?"))
                    continue
                grezzo = check = None
                try:
                    flusso, valori_esempio, note = B.da_risposta(dati, nomi_flussi)
                    grezzo = flusso
                    flusso = self.valida(flusso)
                    check = self.verifica(flusso, nuovi)
                except SBAGLIATI as exc:
                    errori = [str(exc)[:300] if isinstance(exc, ValueError) else lingua.t(
                        "the answer cannot be read: ingressi, blocchi and fili are lists, esempio is an object {field: value}")]
                    if grezzo is not None:  # the check on the raw draft tells them all, with the block: better than one
                        errori = [e for e in (self._campo_sbagliato(grezzo),) if e] or errori
                        try:
                            errori = list(dict.fromkeys(errori + self._errori(self.verifica(grezzo, nuovi))))
                        except SBAGLIATI:
                            pass
                else:
                    errori = self._errori(check)
                    if migliore is None or len(errori) < len(migliore[3]):
                        migliore = (flusso, valori_esempio, note, errori, check)
                if not errori:
                    break
                correzioni += 1
                if correzioni > CORREZIONI:
                    break
                yield {"event": "correzione", "errori": errori[:5], "n": len(errori)}  # it: key
                storia.append(lingua.t("Step {n}: the proposed flow has errors ({tot}):\n{list}\nCorrect them all and reply "
                                       "with the whole flow.", n=passo, tot=len(errori),
                                       list="\n".join(f"  - {e}" for e in errori[:ERRORI_STORIA])))
        except ValueError as exc:
            if migliore is None:
                yield {"event": "error", "message": str(exc)[:500]}
                return
        if migliore is None:
            yield {"event": "error", "message": lingua.t("the LLM {llm} did not write a valid flow in {n} answers", llm=llm,
                                                         n=PASSI)}
            return
        flusso, valori_esempio, note, errori, check = migliore
        usati = {n.get("template") for n in flusso["nodes"] if n.get("type") == "module"}
        salvati = []
        for nome, modulo in nuovi.items():
            if nome not in usati:
                continue
            try:
                salvati.append(self.salva_modulo(modulo))
            except ValueError as exc:  # store full or else: the flow stays, the check tells the error
                note.append(lingua.t("module {name} not saved: {e}", name=nome, e=exc))
        ms = round((self.orologio() - t0) * 1000, 1)
        registra(self.log, N_("[public] Create flow: {name} (blocks: {blocks}, new modules: {modules}, errors: {errors}) "
                              "with {llm} in {s} s"), name=flusso["name"], blocks=len(flusso["nodes"]) - 1,
                 modules=len(salvati), errors=len(errori), llm=llm, s=f"{ms / 1000:.1f}")
        yield {"event": "done", "flusso": flusso, "esempio": valori_esempio, "moduli": salvati,  # it: key
               "errori": errori,  # it: key
               "avvisi": [w.get("message") for w in (check or {}).get("warnings") or []], "note": note, "llm": llm,
               "token": token, "ms": ms}
