"""One name, two places: LM Studio's models are called "publisher/model" (openai/gpt-oss-20b), those of the cloud providers
"id/model". With a provider whose id is "openai" the same name would mean both, and the user's text would leave the PC
without the user knowing.
Rule: the downloaded model wins, always; the other names with that id go to the provider. The list of the contested models
stays in config.json ("modelli_contesi"): it also applies in the first seconds after the start and when LM Studio does not
answer."""

import nomi_modelli
from lingua import t

__all__ = ["CAMPO", "Contesi"]

CAMPO = "modelli_contesi"  # it: config key


class Contesi:
    def __init__(self):
        self.dimentica()

    def dimentica(self):
        """As after a restart: LM Studio's list has not been read yet (the saved one applies)."""
        self._locali, self._detti = None, []

    def aggiorna(self, cfg, id_provider, chiavi=None, log=lambda testo: None):
        """After each LM Studio list (chiavi = the downloaded models) or added provider (chiavi None = those known so far)."""
        if chiavi:  # empty = lms did not answer: what was known stays
            self._locali = {k for k in chiavi if "/" in k}
        if self._locali is None:
            return
        contesi = sorted(k for k in self._locali if k.split("/", 1)[0] in id_provider)
        if contesi != (cfg.get(CAMPO) or []):
            cfg[CAMPO] = contesi  # it is saved with the next save
        if contesi and contesi != self._detti:
            log(t("Warning: {note}", note=self.nota(cfg)))
        self._detti = contesi

    def locale(self, cfg, modello):
        locali = self._locali if self._locali is not None else (cfg or {}).get(CAMPO) or ()
        # also with the name it had before LM Studio renamed it (openai/x -> openai/x@q4_k_m)
        return modello in locali or any(nomi_modelli.stesso(cfg or {}, modello, k) for k in locali)

    def nota(self, cfg, pid=None):
        """Warning for the Activity (all of them) or for the tab of provider pid; empty if there is nothing to say."""
        nomi = [k for k in (cfg or {}).get(CAMPO) or [] if pid is None or k.startswith(pid + "/")]
        if not nomi:
            return ""
        ids = ", ".join(dict.fromkeys(t('"{id}"', id=k.split("/", 1)[0]) for k in nomi))
        return t("{models}: downloaded in LM Studio, and {ids} is also the id of a cloud provider. With this name the PC's "
                 "model is always used, never the cloud. To use the provider's one too, give it another id (e.g. openai-api).",
                 models=", ".join(nomi), ids=ids)
