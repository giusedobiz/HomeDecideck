"""The choice of the LLM that writes the proposals (pure function), in this order:
    1. modello_llm of the request, if allowed;
    2. cfg["accorcia_llm"];
    3. cfg["llm_model"] (the default LLM of the program);
    4. the first LLM already loaded in LM Studio and allowed;
    5. MODELLO_CLOUD, if there is the Inception key and the model is allowed;
    6. none: error.
Only an explicit choice (1-3) can make a model load (it goes through _generate -> ensure_llm like an LLM block); 4 and 5
never load anything. The automatic mode (senza_caricare) uses 1-3 only if already loaded or in the cloud. Reasoning
is always off (_generate does it)."""
from lingua import N_, t

__all__ = ["MODELLO_CLOUD", "NESSUNO"]  # and `llm.scegli` (esempi has its own too)  # it: names

MODELLO_CLOUD = "inception/mercury-2"
NESSUNO = N_("no LLM to write the proposals: load an LLM in LM Studio, choose the default LLM or enter the Inception key")


def scegli(cfg, chiesto, caricati, consentito, chiave_cloud, cloud=lambda m: False, senza_caricare=False):
    """(model, can be loaded, why) or (None, False, error message).
    caricati: ids of the LLMs loaded in LM Studio; consentito(model) -> bool; chiave_cloud: there is the Inception
    key; cloud(model) -> bool (a cloud model is never loaded)."""
    cfg = cfg or {}
    caricati = [m for m in caricati or [] if consentito(m)]
    for modello, perche in ((chiesto, t("chosen in the request")),
                            (cfg.get("accorcia_llm"), t("accorcia_llm of the configuration")),
                            (cfg.get("llm_model"), t("default LLM of the program"))):
        modello = str(modello or "").strip()
        if not modello or not consentito(modello):
            continue
        if cloud(modello) or modello in caricati:
            return modello, False, perche
        if not senza_caricare:
            return modello, True, perche
    if caricati:
        return caricati[0], False, t("first LLM loaded in LM Studio")
    if chiave_cloud and consentito(MODELLO_CLOUD):
        return MODELLO_CLOUD, False, t("Inception (no LLM loaded on the PC)")
    return None, False, t(NESSUNO)
