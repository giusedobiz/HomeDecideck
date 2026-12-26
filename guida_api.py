"""The API guide (llms-guide.md) served at the public address, with the list of the models allowed at that moment in place of
SEGNO. It is read without a password: only name, type and abilities of the models go in, never keys or addresses.

    Elenco(leggi).testo(guida) -> the complete guide
    leggi() -> (models in the format of /api/v1/models, does LM Studio answer?)"""
import threading
import time

from lingua import language, t

__all__ = ["SEGNO", "VALIDO_S", "Elenco", "tabella"]

SEGNO = "<!-- MODELLI -->"  # it: mark written in the guide
VALIDO_S = 10  # the guide is public: many reads in a row make a single request to LM Studio


def _cella(valore):
    return " ".join(str(valore or "").replace("|", "/").replace("`", "'").split())


def _riga(m):
    cloud = m.get("provider") not in (None, "", "lmstudio")
    decision = m.get("type") == "decision"
    # the LLM block passes only text, also with the models that see images
    immagini = t("yes") if decision and m.get("has_vision_adapter") else "no"
    stato = (t("cloud, always ready") if cloud else t("in memory") if m.get("loaded_instances")
             else t("loads at the first request"))
    return (f"| `{_cella(m.get('key'))}` | {_cella(m.get('display_name') or m.get('key'))} | "
            f"{'decision' if decision else 'llm'} | {immagini} | {stato} |")


def tabella(modelli, acceso=True):
    """The Markdown table: first the decision models, then the LLMs; in each group first those already in memory."""
    usabili = [m for m in modelli if isinstance(m, dict) and m.get("key") and m.get("type") in ("decision", "llm")]
    usabili.sort(key=lambda m: (m["type"] != "decision", not m.get("loaded_instances"), str(m["key"])))
    righe = []
    if usabili:
        righe += [t("| `model` | Name | Type | Images | State |"), "|---|---|---|---|---|", *map(_riga, usabili)]
    if not acceso:
        righe += ["", t("LM Studio is not answering now: the models of this PC are not in the list. Try again later.")]
    elif not usabili:
        righe.append(t("No model is allowed at the moment."))
    return "\n".join(righe).strip()


class Elenco:
    def __init__(self, leggi, orologio=time.monotonic):
        self.leggi, self.orologio = leggi, orologio
        self._lock, self._quando, self._tabella, self._lingua = threading.Lock(), None, "", None

    def testo(self, guida):
        if SEGNO not in guida:
            return guida
        with self._lock:
            if self._quando is None or self.orologio() - self._quando >= VALIDO_S or self._lingua != language():
                self._tabella, self._lingua = tabella(*self.leggi()), language()
                self._quando = self.orologio()
            return guida.replace(SEGNO, self._tabella)
