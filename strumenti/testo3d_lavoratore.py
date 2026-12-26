"""Worker of Text to 3D: TRELLIS-text by Microsoft (MIT license), from a sentence in English to a 3D object (.glb with the
colors on the vertices) and a preview of it (.png). It runs with the Python of the model's folder
(models/text_to_3d/TRELLIS/.venv: Python 3.12, torch 2.11 cu128, xformers 0.0.35, spconv-cu126), NOT with the program's
one, and imports nothing of the program. It stays on: it loads the model once and does one request after another (one at a
time; those that arrive in the meantime wait in a queue).

    <TRELLIS>/.venv/Scripts/python.exe -I -X utf8 testo3d_lavoratore.py <TRELLIS> [xlarge|large|base]

Commands on stdin, one JSON line each:
    {"cmd": "genera", "id": "a1", "prompt": "a red wooden chair", "seed": 42, "qualita": "bassa"|"media"|"alta",
     "passi": 25 (optional, wins over qualita), "uscita": folder, "nome": "sedia" (optional, otherwise the id),
     "anteprima": false (optional: no .png)}   writes <uscita>/<nome>.glb and <uscita>/<nome>.png
    {"cmd": "annulla", "id": "a1"}     stops the request in progress (at the next step); the model stays loaded
    {"cmd": "stato"}
    {"cmd": "esci"}
Events on the real stdout, one JSON line in ASCII each:
    {"evento": "progresso", "id", "fase", "pct"}   phases: caricamento, testo, struttura, dettagli, mesh, esportazione,
                                                   anteprima (id null while loading)
    {"evento": "pronto", "modello", "caricamento_s", "vram_mib"}
    {"evento": "fatto", "id", "glb", "anteprima", "vertici", "facce", "facce_originali", "byte_glb",
     "tempi": {phase: seconds, "totale"}, "picco_vram_mib", "picco_riservata_mib", "seed", "passi", "versione"}
    {"evento": "errore", "id", "messaggio", "template", "values"}   message in English, without paths of the PC, and the
                                                   same message in two parts (strumenti/messaggi.py translates it);
                                                   "fatale": true if the worker closes (model not loaded)
    {"evento": "stato", "occupato", "id", "modello", "vram_mib"}  (it answers at once, even during a request)
    {"evento": "uscito"}
What the libraries print (tqdm, warnings) goes to stderr, that is to the log.

TRELLIS understands only English (the text goes through CLIP, at most 77 tokens: the rest is lost): a sentence in Italian
must be translated first (in Italian it makes an unrelated object).
Path chosen on Windows: only the "mesh" decoder of TRELLIS (FlexiCubes, the colors come out already on the vertices), so
the extensions to compile are not needed (nvdiffrast, diff-gaussian-rasterization, kaolin): kaolin, open3d and rembg are
imported by TRELLIS but not used on this path, and here they are replaced by fake modules. On RTX 50 (sm_120) xformers
works only with the capability limit raised (see _xformers_su_blackwell). Preview with the ray casting of trimesh
(Embree)."""
import gc
import json
import os
import pathlib
import queue
import re
import sys
import threading
import time
import traceback
import types

VERSIONE = 1
VARIANTI = ("xlarge", "large", "base")
# sampling steps (for each of the two stages) and maximum faces of the .glb. Measured on an RTX 5090 with xlarge: 12 steps
# ~4 s, 25 steps ~7 s (Microsoft's value); 50 steps ~14 s without better objects in the tests (only different), so
# "alta" keeps 25 steps and changes only the mesh: almost whole (400k faces, ~10 MB) instead of 150k (~4 MB)
QUALITA = {
    "bassa": {"passi": 12, "facce": 60_000},
    "media": {"passi": 25, "facce": 150_000},
    "alta": {"passi": 25, "facce": 400_000},
}
DECODER = "JeffreyXiang/TRELLIS-image-large/"  # the decoders are in the repo of the image→3D model
LATO_ANTEPRIMA = 512
_PROTOCOLLO = None  # the real stdout, only for the JSON lines (see _separa_stdout)
_SCRIVI = threading.Lock()


class Annullato(Exception):
    pass


def N_(text):
    """Marks a message: the program translates it (strumenti/messaggi.py)."""
    return text


class Errore(ValueError):
    """An error with its template and its values apart, so that the program can show it in its language."""

    def __init__(self, template, **values):
        super().__init__(template.format(**values) if values else template)
        self.template, self.values = template, values


def _separa_stdout():
    """Descriptor 1 (stdout) goes to stderr: what the libraries print ends up in the log, not in the protocol."""
    global _PROTOCOLLO
    _PROTOCOLLO = os.fdopen(os.dup(1), "w", encoding="ascii", errors="backslashreplace", buffering=1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr


def di(**campi):
    """A JSON line for the program (real stdout, at once, in ASCII)."""
    out = _PROTOCOLLO or sys.stdout
    with _SCRIVI:
        out.write(json.dumps(campi, ensure_ascii=True) + "\n")
        out.flush()


def _senza_percorsi(testo, cartella=None):
    """The text without paths of the PC (the page of the program is reachable from the Internet)."""
    testo = str(testo)
    for vero, finto in ((str(cartella or ""), "models/text_to_3d/TRELLIS"), (str(pathlib.Path.home()), "~")):
        if vero and vero != ".":
            testo = testo.replace(vero, finto).replace(vero.replace("\\", "/"), finto)
    return re.sub(r"[A-Za-z]:[\\/][^\s'\"<>|]*", "…", testo)[:500]


def _moduli_finti():
    """kaolin (only check_tensor in FlexiCubes), open3d (only run_variant) and rembg (only image→3D): TRELLIS always imports
    them, but the text→mesh path does not use them. On Windows they cannot be installed without compiling: fake modules."""
    def check_tensor(tensor, shape=None, dtype=None, device=None, throw=True):
        ok = True
        if shape is not None:
            ok = len(shape) == tensor.ndim and all(d is None or d == tensor.shape[i] for i, d in enumerate(shape))
        if ok and dtype is not None:
            ok = tensor.dtype == dtype
        if ok and device is not None:
            ok = tensor.device == device
        if not ok and throw:
            raise Errore(N_("invalid tensor {shape} (expected {expected})"), shape=str(tuple(tensor.shape)),
                         expected=str(shape))
        return ok

    if "kaolin" not in sys.modules:
        kaolin, utils, testing = (types.ModuleType(n) for n in ("kaolin", "kaolin.utils", "kaolin.utils.testing"))
        testing.check_tensor = check_tensor
        kaolin.utils, utils.testing = utils, testing
        sys.modules.update({"kaolin": kaolin, "kaolin.utils": utils, "kaolin.utils.testing": testing})
    if "open3d" not in sys.modules:
        o3d = types.ModuleType("open3d")
        o3d.geometry = types.SimpleNamespace(TriangleMesh=object)
        sys.modules["open3d"] = o3d
    if "rembg" not in sys.modules:
        sys.modules["rembg"] = types.ModuleType("rembg")


def _xformers_su_blackwell(torch):
    """xformers for Windows has no kernels of its own for sm_120 (RTX 50): its operator "cutlassF-pt" is PyTorch's
    memory-efficient kernel, which works on sm_120 (tested: same result as SDPA), but xformers limits it to GPUs up to
    capability 9.0. The limit is raised to the GPU present."""
    from xformers.ops.fmha import cutlass
    cap = torch.cuda.get_device_capability(0)
    for op in (cutlass.FwOp, cutlass.BwOp):
        if op.CUDA_MAXIMUM_COMPUTE_CAPABILITY is not None and cap > op.CUDA_MAXIMUM_COMPUTE_CAPABILITY:
            op.CUDA_MAXIMUM_COMPUTE_CAPABILITY = cap


class Motore:
    """The TRELLIS-text pipeline loaded once, and one generation at a time."""

    def __init__(self, cartella, variante="xlarge"):
        self.cartella = pathlib.Path(cartella).resolve()
        self.variante = variante
        self.annulla = threading.Event()
        self.corrente = {"id": None, "fase": "caricamento", "da": 0, "a": 0, "passi": 1, "fatti": 0}
        self.pipe = self.torch = None
        self.occupato = False

    # --- loading -------------------------------------------------------------------------------------------------------
    def carica(self):
        if self.variante not in VARIANTI:
            raise Errore(N_("unknown variant: {variant} (valid: {names})"), variant=self.variante, names=", ".join(VARIANTI))
        pesi = self.cartella / "pesi"
        radice = pesi / f"TRELLIS-text-{self.variante}"
        clip = pesi / "clip-vit-large-patch14"
        for serve in (radice / "pipeline.json", clip / "config.json", self.cartella / "_code" / "trellis"):
            if not serve.exists():
                dove = serve.relative_to(self.cartella).as_posix()
                raise Errore(N_("{file} is missing from the model folder"), file=dove)
        os.environ.setdefault("ATTN_BACKEND", "xformers")  # no flash-attn on Windows: xformers (with sm_120)
        os.environ.setdefault("SPCONV_ALGO", "native")     # 'auto' runs a benchmark at startup: slower to start
        os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
        sys.path.insert(0, str(self.cartella / "_code"))
        _moduli_finti()
        self._progresso(None, "caricamento", 2)
        import torch
        if not torch.cuda.is_available():
            raise RuntimeError(Errore(N_("an NVIDIA GPU with CUDA is needed: torch does not see one")))
        self.torch = torch
        _xformers_su_blackwell(torch)
        from trellis import models
        from trellis.pipelines import TrellisTextTo3DPipeline, samplers
        args = json.loads((radice / "pipeline.json").read_text(encoding="utf-8"))["args"]
        caricati = {}
        chiavi = ("sparse_structure_flow_model", "sparse_structure_decoder", "slat_flow_model", "slat_decoder_mesh")
        for n, chiave in enumerate(chiavi):
            v = args["models"][chiave]
            dove = pesi / "TRELLIS-image-large" / v[len(DECODER):] if v.startswith(DECODER) else radice / v
            if not dove.with_suffix(".safetensors").exists():
                raise Errore(N_("the weights {file}.safetensors are missing"),
                             file=dove.relative_to(self.cartella).as_posix())
            caricati[chiave] = models.from_pretrained(str(dove))
            self._progresso(None, "caricamento", 10 + 20 * n)
        pipe = TrellisTextTo3DPipeline(
            models=caricati,
            sparse_structure_sampler=getattr(samplers, args["sparse_structure_sampler"]["name"])(
                **args["sparse_structure_sampler"]["args"]),
            slat_sampler=getattr(samplers, args["slat_sampler"]["name"])(**args["slat_sampler"]["args"]),
            slat_normalization=args["slat_normalization"],
            text_cond_model=str(clip))
        pipe.sparse_structure_sampler_params = dict(args["sparse_structure_sampler"]["params"])
        pipe.slat_sampler_params = dict(args["slat_sampler"]["params"])
        pipe.cuda()
        for campionatore in (pipe.sparse_structure_sampler, pipe.slat_sampler):
            self._conta_passi(campionatore)
        self.pipe = pipe
        self._scalda()
        torch.cuda.empty_cache()
        self._progresso(None, "caricamento", 100)

    def _scalda(self):
        """A short run (3 steps, no files) as soon as it is loaded: the GPU kernels are loaded now and not at the first
        request (which would take 2-4 s longer), and if something is wrong it is known at once."""
        self.corrente.update(id=None, fase="caricamento", da=90, a=98, passi=6, fatti=0)
        with self.torch.no_grad():
            cond = self.pipe.get_cond(["a wooden chair"])
            self.torch.manual_seed(0)
            coords = self.pipe.sample_sparse_structure(cond, 1, {"steps": 3})
            if coords.shape[0]:
                slat = self.pipe.sample_slat(cond, coords, {"steps": 3})
                self.pipe.models["slat_decoder_mesh"](slat)

    def _conta_passi(self, campionatore):
        """Every step of the sampler: progress for the program, and cancelling."""
        originale = campionatore.sample_once

        def passo(*a, **k):
            if self.annulla.is_set():
                raise Annullato()
            out = originale(*a, **k)
            c = self.corrente
            c["fatti"] += 1
            self._progresso(c["id"], c["fase"], c["da"] + (c["a"] - c["da"]) * min(1.0, c["fatti"] / c["passi"]))
            return out
        campionatore.sample_once = passo

    def _progresso(self, id_, fase, pct):
        self.corrente["fase"] = fase
        di(evento="progresso", id=id_, fase=fase, pct=int(round(pct)))

    def _fase(self, id_, fase, da, a, passi=1):
        self.corrente.update(id=id_, fase=fase, da=da, a=a, passi=max(1, passi), fatti=0)
        di(evento="progresso", id=id_, fase=fase, pct=int(da))

    def vram_mib(self):
        return round(self.torch.cuda.memory_reserved() / 2 ** 20) if self.torch else None

    # --- generation ----------------------------------------------------------------------------------------------------
    def genera(self, richiesta):
        torch = self.torch
        id_ = richiesta.get("id")
        prompt = " ".join(str(richiesta.get("prompt") or "").split())
        if not prompt:
            raise Errore(N_("the prompt is empty"))
        if not richiesta.get("uscita"):  # it: protocol
            raise Errore(N_("the output folder is missing"))
        qualita = QUALITA.get(str(richiesta.get("qualita") or "media").lower())
        if qualita is None:
            raise Errore(N_("unknown quality (valid: bassa = low, media = medium, alta = high)"))
        try:
            passi = int(richiesta.get("passi") or qualita["passi"])
            seed = int(richiesta["seed"]) if richiesta.get("seed") is not None else 42
        except (TypeError, ValueError):
            raise Errore(N_("passi and seed must be whole numbers")) from None
        if not 1 <= passi <= 100:
            raise Errore(N_("the steps go from 1 to 100"))
        uscita = pathlib.Path(richiesta["uscita"])  # it: protocol
        uscita.mkdir(parents=True, exist_ok=True)
        nome = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(richiesta.get("nome") or id_ or "oggetto")).strip("._") or "oggetto"
        tempi, t0 = {}, time.perf_counter()
        torch.cuda.reset_peak_memory_stats()
        with torch.no_grad():
            self._fase(id_, "testo", 1, 2)  # it: protocol
            cond = self.pipe.get_cond([prompt])
            torch.manual_seed(seed)
            t = time.perf_counter()
            self._fase(id_, "struttura", 2, 40, passi)  # rough shape: 64³ occupied voxels
            coords = self.pipe.sample_sparse_structure(cond, 1, {"steps": passi})
            tempi["struttura"] = time.perf_counter() - t
            if coords.shape[0] == 0:
                raise Errore(N_("the model produced no shape: try another seed or a clearer prompt"))
            t = time.perf_counter()
            self._fase(id_, "dettagli", 40, 80, passi)  # structured latent on the voxels (fine geometry and color)
            slat = self.pipe.sample_slat(cond, coords, {"steps": passi})
            tempi["dettagli"] = time.perf_counter() - t
            t = time.perf_counter()
            self._fase(id_, "mesh", 80, 88)
            mesh = self.pipe.models["slat_decoder_mesh"](slat)[0]
            if not mesh.success:
                raise Errore(N_("the mesh is empty: try another seed or a clearer prompt"))
            v = mesh.vertices.float().cpu().numpy()
            f = mesh.faces.cpu().numpy()
            colori = mesh.vertex_attrs[:, :3].float().clamp(0, 1).cpu().numpy()
            del mesh, slat, coords, cond
            tempi["mesh"] = time.perf_counter() - t
        picco = round(torch.cuda.max_memory_allocated() / 2 ** 20)
        riservata = round(torch.cuda.max_memory_reserved() / 2 ** 20)
        torch.cuda.empty_cache()  # only the model stays in memory: the others need the GPU too
        if self.annulla.is_set():
            raise Annullato()
        t = time.perf_counter()
        self._fase(id_, "esportazione", 88, 94)
        originali = len(f)
        v, f, colori = semplifica(v, f, colori, qualita["facce"])
        glb = uscita / f"{nome}.glb"
        esporta_glb(v, f, colori, glb)
        tempi["esportazione"] = time.perf_counter() - t
        anteprima = None
        if richiesta.get("anteprima", True):
            t = time.perf_counter()
            self._fase(id_, "anteprima", 94, 99)
            try:
                anteprima = uscita / f"{nome}.png"
                disegna_anteprima(v, f, colori, anteprima)
            except Exception:  # without the preview the .glb is good all the same
                traceback.print_exc(file=sys.stderr)
                anteprima = None
            tempi["anteprima"] = time.perf_counter() - t
        tempi["totale"] = time.perf_counter() - t0
        di(evento="fatto", id=id_, glb=str(glb), anteprima=str(anteprima) if anteprima else None,  # it: protocol
           vertici=int(len(v)), facce=int(len(f)), facce_originali=int(originali),
           tempi={k: round(s, 2) for k, s in tempi.items()},
           picco_vram_mib=picco, picco_riservata_mib=riservata, seed=seed, passi=passi, byte_glb=glb.stat().st_size,
           versione=VERSIONE)


# --- mesh: simplification, .glb, preview --------------------------------------------------------------------------------
def semplifica(v, f, colori, facce_max):
    """Reduces the faces (quadrics, fast_simplification) down to facce_max; the colors from the closest original vertex."""
    import numpy as np
    if len(f) <= facce_max:
        return v, f, colori
    import fast_simplification
    from scipy.spatial import cKDTree
    v2, f2 = fast_simplification.simplify(v.astype(np.float32), f.astype(np.int32), 1.0 - facce_max / len(f))
    _, vicino = cKDTree(v).query(v2, k=1)
    return v2, f2.astype(np.int64), colori[vicino]


def esporta_glb(v, f, colori, percorso):
    """GLB with the colors on the vertices (COLOR_0) and the normals; Y axis up as glTF wants (TRELLIS has Z up)."""
    import numpy as np
    import trimesh
    v = v @ np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=v.dtype)
    rgba = np.concatenate([(colori * 255).round().astype(np.uint8), np.full((len(colori), 1), 255, np.uint8)], 1)
    m = trimesh.Trimesh(vertices=v, faces=f, vertex_colors=rgba, process=False)
    temp = pathlib.Path(percorso).with_suffix(".glb.tmp")
    temp.write_bytes(m.export(file_type="glb", include_normals=True))
    os.replace(temp, percorso)


def disegna_anteprima(v, f, colori, percorso, lato=LATO_ANTEPRIMA, imbardata=35.0, beccheggio=22.0):
    """An image of the object seen at three quarters from above (Y up, as in the .glb): ray casting with Embree, colors of
    the vertices interpolated, diffuse plus ambient light, light background."""
    import numpy as np
    import trimesh
    from PIL import Image
    v = v @ np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=v.dtype)
    m = trimesh.Trimesh(vertices=v, faces=f, process=False)
    centro = (v.min(0) + v.max(0)) / 2
    raggio = float(np.linalg.norm(v - centro, axis=1).max()) or 1.0
    imbardata, beccheggio, fov = np.radians(imbardata), np.radians(beccheggio), np.radians(35)
    verso = np.array([np.sin(imbardata) * np.cos(beccheggio), np.sin(beccheggio),
                      np.cos(imbardata) * np.cos(beccheggio)])
    occhio = centro + verso * raggio / np.sin(fov / 2) * 1.02
    avanti = -verso
    destra = np.cross(avanti, [0.0, 1.0, 0.0])
    destra /= np.linalg.norm(destra)
    su = np.cross(destra, avanti)
    s = np.tan(fov / 2) * (np.arange(lato) + 0.5 - lato / 2) / (lato / 2)
    xx, yy = np.meshgrid(s, -s)
    direzioni = avanti + xx.reshape(-1, 1) * destra + yy.reshape(-1, 1) * su
    direzioni /= np.linalg.norm(direzioni, axis=1, keepdims=True)
    origini = np.broadcast_to(occhio, direzioni.shape)
    punti, raggi, tri = m.ray.intersects_location(origini, direzioni, multiple_hits=False)
    img = np.full((lato * lato, 3), 0.96)
    if len(raggi):
        bari = trimesh.triangles.points_to_barycentric(m.triangles[tri], punti)
        col = (colori[f[tri]] * bari[:, :, None]).sum(1)
        normali = (m.vertex_normals[f[tri]] * bari[:, :, None]).sum(1)
        normali /= np.linalg.norm(normali, axis=1, keepdims=True) + 1e-9
        verso_raggio = direzioni[raggi]
        normali *= -np.sign((normali * verso_raggio).sum(1, keepdims=True) + 1e-9)  # towards the camera
        luce = -avanti * 0.6 + su * 0.6 + destra * 0.3
        luce /= np.linalg.norm(luce)
        diffusa = np.clip((normali * luce).sum(1, keepdims=True), 0, 1)
        img[raggi] = np.clip(col * (0.45 + 0.6 * diffusa), 0, 1)
    Image.fromarray((img.reshape(lato, lato, 3) * 255).round().astype(np.uint8)).save(percorso)


# --- command loop -------------------------------------------------------------------------------------------------------
def _campi(template, **values):
    """The fields of an "errore" event: the message in English and its two parts."""
    pieno = {k: v["template"].format(**v["values"]) if isinstance(v, dict) else v for k, v in values.items()}
    return {"messaggio": template.format(**pieno) if values else template, "template": template, "values": values}


def _messaggio(exc, fase, cartella):
    """The error for the program: in English, without paths of the PC (fields of the event)."""
    nome = type(exc).__name__
    if isinstance(exc, Annullato):
        return _campi(N_("request cancelled"))
    if nome == "OutOfMemoryError" or "out of memory" in str(exc).lower():
        return _campi(N_("the GPU memory is full: free the GPU (other loaded models) or use low quality"))
    if isinstance(exc, Errore):
        return _campi(exc.template, **exc.values)
    if isinstance(exc, (ValueError, FileNotFoundError)) and not isinstance(exc, json.JSONDecodeError):
        return {"messaggio": _senza_percorsi(f"{exc}", cartella)}
    if isinstance(exc, json.JSONDecodeError):
        return _campi(N_("invalid command (a JSON line is needed)"))
    causa = exc.args[0] if exc.args and isinstance(exc.args[0], Errore) else None
    return _campi(N_('error in the "{phase}" phase: {type}: {error}'), phase=fase, type=nome, error=(
        {"template": causa.template, "values": causa.values} if causa else _senza_percorsi(exc, cartella)))


def _leggi_comandi(coda, motore):
    """The stdin in a thread: "annulla" must arrive even while a request is in progress."""
    try:
        for riga in sys.stdin:
            riga = riga.strip()
            if not riga:
                continue
            try:
                cmd = json.loads(riga)
                if not isinstance(cmd, dict):
                    raise Errore(N_("invalid command (a JSON object is needed)"))
            except ValueError as exc:
                di(evento="errore", id=None, **_messaggio(exc, "comando", motore.cartella))  # it: protocol
                continue
            if cmd.get("cmd") == "annulla":  # it: protocol
                if cmd.get("id") is None or cmd.get("id") == motore.corrente["id"]:
                    motore.annulla.set()
                continue
            if cmd.get("cmd") == "stato":  # answers at once, even during a request
                di(evento="stato", occupato=motore.occupato, id=motore.corrente["id"] if motore.occupato else None,
                   modello=f"TRELLIS-text-{motore.variante}", vram_mib=motore.vram_mib())
                continue
            coda.put(cmd)
    finally:
        coda.put({"cmd": "esci"})  # stdin closed: the program is gone


def main():
    _separa_stdout()
    if len(sys.argv) < 2:
        di(evento="errore", id=None, fatale=True,  # it: protocol
           **_campi(N_("usage: testo3d_lavoratore.py <TRELLIS folder> [variant]")))
        return 2
    motore = Motore(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "xlarge")
    t = time.perf_counter()
    try:
        motore.carica()
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        di(evento="errore", id=None, fatale=True, **_messaggio(exc, "caricamento", motore.cartella))  # it: protocol
        return 1
    di(evento="pronto", modello=f"TRELLIS-text-{motore.variante}",  # it: protocol
       caricamento_s=round(time.perf_counter() - t, 1), vram_mib=motore.vram_mib(), versione=VERSIONE)
    coda = queue.Queue()
    threading.Thread(target=_leggi_comandi, args=(coda, motore), daemon=True).start()
    while True:
        cmd = coda.get()
        nome = cmd.get("cmd")
        if nome == "esci":
            di(evento="uscito")
            return 0
        if nome == "genera":
            motore.annulla.clear()  # an "annulla" that arrives from here on is for this request
            motore.corrente["id"], motore.occupato = cmd.get("id"), True
            fallita = False
            try:
                motore.genera(cmd)
            except Exception as exc:
                fallita = True
                traceback.print_exc(file=sys.stderr)
                di(evento="errore", id=cmd.get("id"),  # it: protocol
                   **_messaggio(exc, motore.corrente["fase"], motore.cartella))
            finally:
                motore.corrente["id"], motore.occupato = None, False
            if fallita:  # after an error (e.g. memory full) the tensors stay tied to the traceback up to here
                gc.collect()
                motore.torch.cuda.empty_cache()
        else:
            di(evento="errore", id=cmd.get("id"),  # it: protocol
               **_campi(N_("unknown command: {command}"), command=str(nome)[:40]))


if __name__ == "__main__":
    sys.exit(main())
