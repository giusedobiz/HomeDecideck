"""Registry of the models that run on the PC inside the program or in one of its processes (Timestral, Depth Anything,
TRIBE...): one Voce per model with what the program must know about it. The program (LMStudioNet.pyw) goes through the registry
instead of writing every model by hand in every place: GPU plan, unloading to make room, state for the page's palette, optional
blocks of Create flow, examples, Allowed on the page window, configuration of the blocks.

To add a model: the block in strumenti/ (with voce_gpu), its manager, a line in cartelle_modelli, the examples (optional) and a
Voce in the program's MODELLI_PC. Nothing else to touch.

These functions know nothing about the models: they receive the entries."""
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import lingua
from lingua import N_, t

__all__ = ["Voce", "pc_modelli", "pc_libera", "nomi_area", "nome_area", "semina", "stato_pagina",  # it: function names
           "opzionali", "scelte", "gruppi", "configura_tutti"]  # it: function names

# The example areas are found again by their name, which stays in the owner's aree.json in the language the area was created
# in: the names that change from one language to the other ({name in the examples module: English name}).
AREE = {"Voce": N_("Speech"), "Visione": N_("Vision"), "Musica": N_("Music")}


def _mai():
    return False


def _niente():
    return None


@dataclass(frozen=True)
class Voce:
    chiave: str                     # in Allowed on the page (allowed_models) and in cartelle_modelli.py's table of folders
    blocco: object                  # the block's module (TYPE)
    pronto: Callable                # called with cfg -> (allowed and installed, reason for the page)
    piano: Callable                 # called with cfg -> {"pc:...": {loaded, memory_mib, source, allowed, label...}}
    pagina: Callable                # called with cfg -> state for the palette (without area_esempi)
    configura: Callable             # configura(get_config, log): folder, log and functions of the block
    esempi: object = None           # esempi_*.py module with semina(areas, log) and AREA, or None
    in_memoria: Callable = _mai     # True if it takes GPU memory now inside the program
    libera: Callable = _niente      # unloads it from the program (it loads again by itself at the next use)
    scelta: tuple = ()              # (group, title of the group, label) in the Allowed on the page window, marked with N_
    cartella: Callable = None       # called with cfg -> path: the choice appears only if the folder is there
    altri_blocchi: tuple = ()       # other blocks with the same model (Speech: also Call)


def pc_modelli(voci, cfg):
    """The GPU plan entries of all the PC models."""
    out = {}
    for v in voci:
        out.update(v.piano(cfg))
    return out


def pc_libera(voci, motivo, log=lambda t: None):
    """Unloads the models that are in memory in the program; True if there was at least one."""
    caricati = [v for v in voci if v.in_memoria()]
    if caricati:
        log(t("GPU: unloading {models} from the program ({reason}); they load again by themselves when needed.",
              models=", ".join(v.chiave for v in caricati), reason=motivo))
        for v in caricati:
            v.libera()
    return bool(caricati)


def nomi_area(area):
    """All the names an example area can have, the one of the current language first."""
    if area is None:
        return []
    italiano = next((k for k, v in AREE.items() if area in (k, v)), area)
    return list(dict.fromkeys([nome_area(area), italiano, AREE.get(italiano, italiano)]))


def nome_area(area):
    """The name of an example area in the current language."""
    inglese = AREE.get(area, area)
    return t(inglese) if inglese in AREE.values() else area


def semina(voce, areas, log=lambda t: None):
    """The model's examples in its area, only once: the id of the area if it wrote them now, otherwise None. They stay in the
    owner's files, so they are in the program's language, not in that of the page that asked."""
    if voce.esempi is None:
        return None
    with lingua.request(None):
        try:
            return voce.esempi.semina(areas, log)
        except (OSError, ValueError) as exc:
            log(t("Area {area}: examples not written ({error})", area=nome_area(voce.esempi.AREA), error=exc))
            return None


def stato_pagina(voci, cfg, semina_chiave):
    """{key: state for the palette}; the first time a model is ready it writes its area of examples."""
    out = {}
    for v in voci:
        with lingua.request(None):  # the name the area was created with
            area = nome_area(getattr(v.esempi, "AREA", None))
        out[v.chiave] = {**v.pagina(cfg), "area_esempi": semina_chiave(v.chiave) if v.pronto(cfg)[0] else None,
                         "area_nome": area}
    return out


def opzionali(voci, cfg):
    """The types of the blocks that are ready, for Create flow with the LLM."""
    return tuple(b.TYPE for v in voci if v.pronto(cfg)[0] for b in (v.blocco, *v.altri_blocchi))


def scelte(voci, cfg):
    """[(key, group, label)] for the Allowed on the page window: only the models whose folder is there."""
    return [(v.chiave, v.scelta[0], t(v.scelta[2])) for v in voci
            if v.scelta and (v.cartella is None or Path(v.cartella(cfg)).is_dir())]


def gruppi(voci):
    """[(group, title)] of the Allowed on the page window, in the order of the entries and without duplicates."""
    visti, out = set(), []
    for v in voci:
        if v.scelta and v.scelta[0] not in visti:
            visti.add(v.scelta[0])
            out.append((v.scelta[0], t(v.scelta[1])))
    return out


def configura_tutti(voci, get_config, log):
    for v in voci:
        v.configura(get_config, log)
