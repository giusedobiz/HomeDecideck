"""The "Create module with the LLM" service, as a generator of events (like Optimize now and Shorter prompt). Everything that
touches LM Studio and the stores comes from outside (it can be tested without the program):
    genera(request) -> {"testo", "token", "model", "meta"}     the LLM block of the program (_generate: it loads the LLM if
                                                              needed, reasoning off); ValueError
    costruisci(node, values) -> request                         llm_build of the program
    valida(module) -> module | ValueError                       TemplateStore.validate
    flusso_system() -> flow | None                              the System flow "crea_modulo"
    llm_locali() -> [{"id", "caricato", "consentito"}]          the LLMs of LM Studio
    cloud(model) -> bool; cfg() -> dict; log(text)

Run (events start, carico, scrittura, correzione, done | error):
    chosen LLM (the requested one, otherwise crea_modulo_llm in config, otherwise LLM_PREDEFINITO = flint): always local
    -> writing (up to TENTATIVI readings: unreadable JSON -> again at temperature 0; cut answer -> clear
    error) -> bozza.da_risposta -> valida; if the program refuses it, ONE round of correction to the LLM with the reason ->
    done {modulo (NOT saved), esempio, note, llm, token, ms}. Never in the System area.
Edit with the LLM: base (the previous module) and modifica (what to change, in words): the LLM gets the module in the format
of the answer and the request, and replies with the whole module; what it did not change stays identical (modifica.py)."""
import json
import time

import lingua
import sistema
from accorcia import prompt as AP
from lingua import N_, t
from ottimizza.diario import registra

from . import bozza as B
from . import modifica as M
from . import prompt as P

__all__ = ["LLM_PREDEFINITO", "TENTATIVI", "MAX_TOKEN", "DESCRIZIONE_MAX", "ESEMPIO_MAX", "MODIFICA_MAX", "Creatore"]

LLM_PREDEFINITO = "recursivesi/flint"  # flint, 40B, in LM Studio; crea_modulo_llm in config chooses another one
TENTATIVI = (None, 0)                  # temperature of the flow, then 0 if the answer is not readable
MAX_TOKEN = 6000
DESCRIZIONE_MAX, ESEMPIO_MAX, MODIFICA_MAX = 4000, 6000, 2000


class Creatore:
    def __init__(self, *, genera, costruisci, valida, flusso_system, llm_locali, cloud, cfg, log=lambda t: None,
                 orologio=time.monotonic):
        self.genera, self.costruisci, self.valida, self.flusso_system = genera, costruisci, valida, flusso_system
        self.llm_locali, self.cloud, self.cfg, self.log, self.orologio = llm_locali, cloud, cfg, log, orologio

    def predefinito(self):
        return str((self.cfg() or {}).get("crea_modulo_llm") or LLM_PREDEFINITO)  # it: key

    def scegli(self, voluto=None):
        """(id of the LLM, None) or (None, reason): always a local LLM of LM Studio."""
        llm = str(voluto or "").strip() or self.predefinito()
        if self.cloud(llm):
            return None, t("Create module only uses a local LLM (LM Studio): choose one of the PC")
        noti = {m["id"]: m for m in self.llm_locali() or []}
        if noti and llm not in noti:
            return None, t("the LLM {llm} is not among those of LM Studio on this PC", llm=llm)
        if noti and not noti[llm].get("consentito"):
            return None, t("the LLM {llm} is not allowed on the page: on the PC, in HomeDecideck, Models tab > Allowed on "
                           "the page (or put it in crea_modulo_llm)", llm=llm)
        return llm, None

    def _leggi(self, nodo, valori, llm):
        """(JSON data, tokens) of the answer of the LLM; ValueError with the reason if it cannot be read."""
        token, motivo = 0, t("answer not readable")
        for temperatura in TENTATIVI:
            r = self.genera(AP.richiesta(nodo, valori, llm, self.costruisci, MAX_TOKEN, temperatura))
            token += int((r.get("meta") or {}).get("tokens_in") or 0) + int(r.get("token") or 0)
            dati = AP.leggi_json(r.get("testo"))  # it: key
            if isinstance(dati, dict) and (dati.get("domande") or dati.get("questions")):  # it: key
                return dati, token
            motivo = (t("answer cut (too long): describe a smaller module") if AP.leggi_tagliato(r.get("testo"))  # it: key
                      else t("the answer is not a JSON with the questions"))
        raise ValueError(t("the LLM {llm}: {why}", llm=llm, why=motivo))

    @staticmethod
    def _base(base, modifica):
        """The text for the LLM with the module to edit and the request ("" without an edit)."""
        if not base:
            return ""
        return t("\nStarting module to edit (JSON):\n{json}\nChange requested by the user: {change}\nReply with the whole "
                 "edited module: change only what the edit needs, the rest (names included) stays the same.\n",
                 json=json.dumps(B.in_breve(base), ensure_ascii=False), change=modifica)

    def crea(self, descrizione, esempio="", voluto=None, esistenti=(), area=None, base=None, modifica=""):
        """Events of the run (see the comment of the module)."""
        t0 = self.orologio()
        if sistema.is_locked(area or ""):
            yield {"event": "error", "message": lingua.t(sistema.MESSAGE)}
            return
        descrizione = str(descrizione or "").strip()
        modifica = " ".join(str(modifica or "").split())[:MODIFICA_MAX]
        if base and len(descrizione) < 10:  # the previous description can be missing: the module is enough
            descrizione = str(base.get("description") or base.get("name") or "")
        if len(descrizione) < 10 and not base:
            yield {"event": "error", "message": lingua.t("describe what the module must do (at least a few words)")}
            return
        if base and len(modifica) < 3:
            yield {"event": "error", "message": lingua.t("write what to change in the module")}
            return
        if base:  # the previous name stays free: the edit does not become name_2
            esistenti = [n for n in esistenti if n != base.get("name")]
        llm, perche = self.scegli(voluto)
        if not llm:
            yield {"event": "error", "message": perche}
            return
        caricato = any(m["id"] == llm and m.get("caricato") for m in self.llm_locali() or [])  # it: key
        nodo, fonte = P.nodo_crea(self.flusso_system())
        yield {"event": "start", "llm": llm, "caricato": caricato, "modifica": bool(base),  # it: key
               "prompt": lingua.t("System flow crea_modulo") if fonte == "system" else lingua.t("copy in the program")}
        if not caricato:
            yield {"event": "carico", "llm": llm}
        nessuno = lingua.t("(none)##list")
        valori = {"descrizione": descrizione[:DESCRIZIONE_MAX],
                  "esempio": str(esempio or "").strip()[:ESEMPIO_MAX] or nessuno,
                  "esistenti": ", ".join(sorted(esistenti)[:200]) or nessuno, "correzione": self._base(base, modifica)}
        token = 0

        def leggi(dati):  # a new module is tidied up completely; an existing one changes only where the LLM changed it
            return M.da_modifica(dati, base, esistenti) if base else B.da_risposta(dati, esistenti)
        try:
            yield {"event": "scrittura", "tentativo": 1}
            dati, t = self._leggi(nodo, valori, llm)
            token += t
            try:
                modulo, valori_esempio, note = leggi(dati)
                modulo = self.valida(modulo)
            except ValueError as exc:  # one round of correction with the reason, then no more
                yield {"event": "correzione", "motivo": str(exc)[:300]}
                valori["correzione"] = self._base(base, modifica) + lingua.t(
                    "\nThe previous answer was not good: {why}. Correct it and reply again with the whole module.\n",
                    why=str(exc)[:300])
                dati, t = self._leggi(nodo, valori, llm)
                token += t
                modulo, valori_esempio, note = leggi(dati)
                modulo = self.valida(modulo)
        except ValueError as exc:
            yield {"event": "error", "message": str(exc)[:500]}
            return
        ms = round((self.orologio() - t0) * 1000, 1)
        registra(self.log, N_("[public] Create module: {name} (questions: {n}) with {llm} in {s} s"), name=modulo["name"],
                 n=len(modulo["questions"]), llm=llm, s=f"{ms / 1000:.1f}")
        yield {"event": "done", "modulo": modulo, "esempio": valori_esempio, "note": note, "llm": llm,  # it: key
               "token": token, "ms": ms}

