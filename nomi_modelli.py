"""LM Studio changes the names of its models by itself. With a single version the model is called "dec"; when a second one is
downloaded LM Studio calls them "dec@q4_k_m" and "dec@f16", and when one is deleted the one left goes back to "dec". The allowed
models, settings, measured memory, defaults, modules and flows have the previous name written in them: here, in one single
place, the current one is found.

The version (the quantization) counts, never the name alone. cfg["model_quants"] = {"dec": "q4_k_m"} remembers which version
was called "dec" the last time it was in the list:
- "dec" that has become "dec@q4_k_m" (or the opposite): same version, everything follows the new name;
- "dec" that is now another version: what was written for the old one stays its own ("dec@q4_k_m"), the new one inherits
  nothing, not even the page's permission;
- version never seen: only the identical name counts, no guessing.

    aggiorna(cfg, list from 'lms ls') -> [(previous name, current name)] changed in the configuration
    trova(cfg, name, present) -> the name that model has now (or the same name if it is not there)
    stesso(cfg, a, b) -> True if the two names are the same version of the same model"""

__all__ = ["CAMPO", "aggiorna", "base", "stesso", "trova", "versione"]

CAMPO = "model_quants"
CAMPI_MODELLO = ("model", "llm_model", "crea_modulo_llm", "accorcia_llm", "taratura_modello")  # it: config keys


def versione(modello):
    """The quantization of an entry of 'lms ls' or of /api/v1/models, lowercase as in the name: "q4_k_m" ("" if missing)."""
    q = modello.get("quantization")
    return str((q.get("name") if isinstance(q, dict) else q) or "").strip().lower()


def base(nome):
    return str(nome).rsplit("@", 1)[0]


def _uguale(q):  # Q4_K_M, q4-k-m...
    return "".join(c for c in str(q or "").lower() if c.isalnum())


def _identita(versioni, nome):
    """(name without version, version); version "" = not known. versioni = {name without @: version}."""
    if "@" in nome:
        senza, q = nome.rsplit("@", 1)
        return senza, _uguale(q)
    return nome, _uguale((versioni or {}).get(nome))


def stesso(cfg, a, b):
    if a == b:
        return True
    if not isinstance(a, str) or not isinstance(b, str) or ("@" not in a and "@" not in b):
        return False
    ia = _identita(cfg.get(CAMPO), a)
    return bool(ia[1]) and ia == _identita(cfg.get(CAMPO), b)


def trova(cfg, nome, presenti):
    if not nome or nome in presenti:
        return nome
    return next((p for p in presenti if stesso(cfg, nome, p)), nome)


def aggiorna(cfg, elenco):
    """After each reading of the list: brings the configuration to the current names and remembers the versions. With an
    empty list (LM Studio off, lms not answering) nothing changes. Returns the changed names."""
    adesso = {m["modelKey"]: versione(m) for m in elenco if isinstance(m, dict) and m.get("modelKey")}
    if not adesso:
        return []
    ricordate = cfg.get(CAMPO) or {}
    per_versione = {i: n for n in adesso if (i := _identita(adesso, n))[1]}
    cambiati = {}

    def nuovo(nome):
        if not isinstance(nome, str) or not nome:
            return nome
        dopo = nome
        if nome not in adesso:
            dopo = per_versione.get(_identita(ricordate, nome), nome)
        elif "@" not in nome and ricordate.get(nome) and adesso[nome] and \
                _uguale(ricordate[nome]) != _uguale(adesso[nome]):
            dopo = f"{nome}@{ricordate[nome]}"  # the name has passed to another version
        if dopo != nome:
            cambiati[nome] = dopo
        return dopo

    def chiavi(diz, di=lambda k: (k, "")):
        """A dictionary with its keys at the current names; if both are there, the one that is already right wins."""
        out = {}
        for k, v in diz.items():
            nome, resto = di(k)
            dopo = nuovo(nome) + resto
            if dopo == k or dopo not in diz:
                out.setdefault(dopo, v)
        return out

    nuovi = {c: nuovo(cfg[c]) for c in CAMPI_MODELLO if cfg.get(c)}
    if isinstance(cfg.get("allowed_models"), list):
        nuovi["allowed_models"] = list(dict.fromkeys(nuovo(n) for n in cfg["allowed_models"]))
    if isinstance(cfg.get("model_settings"), dict):
        nuovi["model_settings"] = chiavi(cfg["model_settings"])
    if isinstance(cfg.get("vram_mib"), dict):  # "model|settings"
        nuovi["vram_mib"] = chiavi(cfg["vram_mib"], lambda k: (k.partition("|")[0], "".join(k.partition("|")[1:])))
    if cambiati:
        cfg.update({c: v for c, v in nuovi.items() if v != cfg.get(c)})
    versioni = {**ricordate, **{n: q for n, q in adesso.items() if q and "@" not in n}}
    if versioni != ricordate:
        cfg[CAMPO] = versioni  # a new dictionary: a save in progress still has its own
    return list(cambiati.items())
