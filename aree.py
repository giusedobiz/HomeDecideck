"""Areas: tabs of the page, each with its own modules and its own flows (like the tabs of a browser).

List in aree.json next to the program; the files of each area in aree/<id>/. The area «generale» uses the usual files
(decision_templates.json and decision_flows.json next to the program): nothing to move, and whoever uses the API without
naming an area keeps working there. «Esempi» is the first one: the page fills it with the examples of the guide the first
time (seeded). A deleted area is not lost: its files go to aree/_eliminate/.

The archives (modules, flows) are built by the program: make_stores(file of the modules, file of the flows)."""
import json
import os
import re
import shutil
import threading
import time
import unicodedata
from pathlib import Path

import file_json
import sistema
from lingua import N_, t

GENERAL, EXAMPLES = "generale", "esempi"
DEFAULT_AREAS = ({"id": EXAMPLES, "name": "Esempi", "seeded": False}, {"id": GENERAL, "name": "Generale"})  # it: stored value
SHOWN = {"Esempi": N_("Examples##area"), "Generale": N_("General##area")}  # it: stored value
MAX_AREAS, NAME_MAX = 50, 40
TEMPLATES_NAME, FLOWS_NAME = "decision_templates.json", "decision_flows.json"


def slug(name):
    """Id of an area from its name: letters and numbers without accents, separated by -."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return "-".join(re.findall(r"[a-z0-9]+", plain))[:32].strip("-") or "area"


def nome(area):
    """The name of an area as it is shown: those of the first two are stored in Italian, one renamed by the user stays as
    written."""
    name = area.get("name") or ""
    return t(SHOWN[name]) if area.get("id") in (GENERAL, EXAMPLES) and name in SHOWN else name


def mostrata(area):
    return {**area, "name": nome(area)}


def clean_name(name):
    name = " ".join(str(name or "").split())
    if not name:
        raise ValueError(t("write the name of the area"))
    if len(name) > NAME_MAX:
        raise ValueError(t("area name too long (at most {n} characters)", n=NAME_MAX))
    return name


class Areas:
    def __init__(self, base_dir, make_stores):
        self.base, self.make_stores = Path(base_dir), make_stores
        self.file, self.dir = self.base / "aree.json", self.base / "aree"
        self.lock = threading.RLock()
        self._stores = {}
        try:
            data = file_json.leggi(self.file)
            self.areas = [a for a in data.get("areas", []) if isinstance(a, dict) and a.get("id") and a.get("name")]
            semi = data.get("semi")
            self.semi = {k: v for k, v in semi.items() if isinstance(v, int)} if isinstance(semi, dict) else {}
        except (OSError, ValueError, AttributeError) as exc:
            self.areas, self.semi = [], {}
            if not isinstance(exc, FileNotFoundError):  # damaged: start again, but the names of the areas stay in the copy
                try:
                    file_json.metti_da_parte(self.file)
                except OSError:
                    pass
        if not any(a["id"] == GENERAL for a in self.areas):  # file missing or damaged: start again from Esempi and Generale
            self.areas = [dict(a) for a in DEFAULT_AREAS] + [a for a in self.areas if a["id"] != EXAMPLES]
        self.areas = sistema.ensure(self.areas)  # the System area 🔒 is always there, at the end

    def _save(self):
        self.base.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        dati = {"areas": self.areas, **({"semi": self.semi} if self.semi else {})}
        tmp.write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.file)

    def list(self):
        with self.lock:
            return [dict(a) for a in self.areas]

    def get(self, area_id):
        with self.lock:
            found = next((a for a in self.areas if a["id"] == area_id), None)
            return dict(found) if found else None

    def _find(self, area_id):
        found = next((a for a in self.areas if a["id"] == area_id), None)
        if not found:
            raise ValueError(t("area “{id}” not found (it may have been deleted)", id=area_id))
        return found

    def _check_unique(self, name, skip=None):
        if any(name.casefold() in (a["name"].casefold(), nome(a).casefold()) and a["id"] != skip for a in self.areas):
            raise ValueError(t("there is already an area {name}", name=name))

    def create(self, name):
        with self.lock:
            name = clean_name(name)
            self._check_unique(name)
            if len(self.areas) >= MAX_AREAS:
                raise ValueError(t("at most {n} areas", n=MAX_AREAS))
            base, taken = slug(name), {a["id"] for a in self.areas} | {GENERAL, EXAMPLES, sistema.SYSTEM, "eliminate"}
            area_id, i = base, 2
            while area_id in taken or (self.dir / area_id).exists():
                area_id, i = f"{base}-{i}", i + 1
            area = {"id": area_id, "name": name}
            self.areas.insert(len(self.areas) - 1, area)  # before System, that stays at the end
            self._save()
            return dict(area)

    def rename(self, area_id, name):
        with self.lock:
            if sistema.is_locked(area_id):
                raise ValueError(t("the System area belongs to the program: it cannot be renamed"))
            area, name = self._find(area_id), clean_name(name)
            self._check_unique(name, skip=area_id)
            if name != nome(area):  # confirmed as it is shown: the stored one stays
                area["name"] = name
            self._save()
            return dict(area)

    def delete(self, area_id):
        with self.lock:
            if area_id == GENERAL:
                raise ValueError(t("the General area cannot be deleted: it holds the usual modules and flows"))
            if sistema.is_locked(area_id):
                raise ValueError(t("the System area belongs to the program: it cannot be deleted"))
            area = self._find(area_id)
            folder = self.dir / area_id
            if folder.exists():  # the files stay, set aside: they can be recovered
                trash = self.dir / "_eliminate"
                trash.mkdir(parents=True, exist_ok=True)
                shutil.move(str(folder), str(trash / f"{area_id}-{time.strftime('%Y%m%d-%H%M%S')}"))
            self.areas.remove(area)
            self._stores.pop(area_id, None)
            self._save()
            return dict(area)

    def mark_seeded(self, area_id, version=None):
        """Examples prepared up to the series version (None = the first: True, as before the series existed)."""
        with self.lock:
            ok = isinstance(version, int) and not isinstance(version, bool) and 1 < version < 1000
            self._find(area_id)["seeded"] = version if ok else True
            self._save()

    def seminato(self, nome):
        """Up to which version the program has already written the examples nome (0 = never). The mark is here and not in the
        area: a deleted area of examples does not come back (esempi_serie.py)."""
        with self.lock:
            return int(self.semi.get(nome, 0))

    def segna_seme(self, nome, versione):
        with self.lock:
            self.semi[nome] = int(versione)
            self._save()

    def stores(self, area_id):
        """(modules, flows) of an area (not Generale: the program keeps its archives)."""
        with self.lock:
            if area_id == GENERAL:
                raise ValueError(t("the archives of the General area are the program's own"))
            self._find(area_id)
            if area_id not in self._stores:
                folder = self.dir / area_id
                folder.mkdir(parents=True, exist_ok=True)
                self._stores[area_id] = self.make_stores(folder / TEMPLATES_NAME, folder / FLOWS_NAME)
            return self._stores[area_id]


def _free_name(store, name):
    if not store.get(name):
        return name
    i = 2
    while store.get(f"{name[:60]}_{i}"):
        i += 1
    return f"{name[:60]}_{i}"


# the speed plan depends on the PC and on when it was measured; for the shorter prompt, the box "shorten by itself", the
# saved original and the mark "gone back to the original" are preferences and history, not the module
COMPARE_SKIP = ("name", "ottimizzazione", "prompt_auto", "prompt_originale", "prompt_ripristinato")
NOT_COPIED = ("prompt_auto",)  # the copy in another area is not shortened by itself until the box is turned on there


def _same_template(a, b):
    """The same module, apart from the name, the speed plan (ottimizza) and the keys of the shorter prompt."""
    return {k: v for k, v in a.items() if k not in COMPARE_SKIP} == {k: v for k, v in b.items() if k not in COMPARE_SKIP}


def _to_copy(template, name):
    return {**{k: v for k, v in template.items() if k not in NOT_COPIED}, "name": name}


def _same_flow(a, b):
    return {k: v for k, v in a.items() if k != "name"} == {k: v for k, v in b.items() if k != "name"}


def _campo_corpo(node):
    """The field of a block with the name of its body flow (Loop, Video, Speech, Call: CORPO in the module), or None."""
    from strumenti import TOOLS
    campi = getattr(TOOLS.get(node.get("type")), "CORPO", ())
    return campi[0] if campi else None


class _Copia:
    """The copy of a flow: each module and each body flow takes its name over there only once (the map name here -> name
    there), then the blocks are renamed. Renaming the blocks while copying mixed up the modules, when the new name of one
    (m_2) was the name of another."""

    def __init__(self, src, dst):
        self.src, self.dst = src, dst
        self.moduli, self.flussi = {}, {}          # name here -> name there
        self.moduli_nuovi, self.flussi_nuovi = [], []
        self.da_salvare = []                       # the flows are saved at the end, the bodies before whoever uses them

    @staticmethod
    def _posto(store, name, uguale, presi=()):
        """(name there, already there): the same element with this name (or _2, _3...) is used again, else the first free."""
        i, prova = 1, name
        while True:
            there = store.get(prova)
            if there and uguale(there):
                return prova, True
            if not there and prova not in presi:
                return prova, False
            i += 1
            prova = f"{name[:60]}_{i}"

    def modulo(self, name):
        if name not in self.moduli:
            tpl = self.src[0].get(name)
            new = name
            if tpl:
                new, there = self._posto(self.dst[0], name, lambda t: _same_template(t, tpl))
                if not there:
                    self.dst[0].save(_to_copy(tpl, new))
                    self.moduli_nuovi.append(new)
            self.moduli[name] = new
        return self.moduli[name]

    def flusso(self, name, nuovo=None):
        """Prepares the flow name (nuovo: the name to give it, for the one asked for; the bodies find it by themselves)."""
        if name in self.flussi:
            return self.flussi[name]
        item = self.src[1].get(name)
        self.flussi[name] = nuovo or name  # right away: two flows that call each other do not go round in circles
        if not item:
            return name  # body missing here too: the block stays as it is, the check of the flow gives the error
        item = json.loads(json.dumps(item))
        for node in item.get("nodes", []):
            if node.get("type") == "module" and node.get("template"):
                node["template"] = self.modulo(node["template"])
            campo = _campo_corpo(node)
            if campo and node.get(campo):
                node[campo] = self.flusso(node[campo])
        there = False
        if not nuovo:
            presi = {f["name"] for f in self.da_salvare} | {self.flussi[n] for n in self.flussi if n != name}
            nuovo, there = self._posto(self.dst[1], name, lambda f: _same_flow(f, item), presi)
            self.flussi[name] = nuovo
        if not there:
            self.da_salvare.append({**item, "name": nuovo})
        return nuovo


def copy_between(kind, name, src, dst):
    """Copies a module ("template") or a flow ("flow") from one area to another. src and dst = (modules, flows).
    A flow takes along the modules it uses and the body flows of its blocks (Loop, Video, Speech, Call), with their
    modules: if the same module or the same body is already in the other area it is used again, if there is a different one
    with the same name it is copied with a new name (_2) and the flow uses that. Returns copied, templates and flows (the
    bodies copied)."""
    if kind not in ("template", "flow"):
        raise ValueError(t("only modules (template) and flows (flow) can be copied"))
    item = (src[0] if kind == "template" else src[1]).get(name)
    if not item:
        raise ValueError(t("module {name} not found in this area", name=name) if kind == "template" else
                         t("flow {name} not found in this area", name=name))
    if kind == "template":
        item = json.loads(json.dumps(item))
        return {"copied": dst[0].save(_to_copy(item, _free_name(dst[0], name)))["name"], "templates": [], "flows": []}
    copia, nuovo = _Copia(src, dst), _free_name(dst[1], name)
    copia.flusso(name, nuovo)
    for flow in copia.da_salvare:
        dst[1].save(flow)
    return {"copied": nuovo, "templates": copia.moduli_nuovi,
            "flows": [f["name"] for f in copia.da_salvare if f["name"] != nuovo]}
