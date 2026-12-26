"""Worker of YuE2 (m-a-p/YuE2-3B: songs from style + lyrics, 48 kHz stereo): it runs with the Python of the model's folder
(models/text_to_audio/YUE2/.venv: Python 3.12, torch 2.10 cu128, package yue2), NOT with the program's one, and imports
nothing of the program. It stays on: it loads the model once (in RAM) and makes one song after another.

    <YUE2>/.venv/Scripts/python.exe -I -X utf8 musica_lavoratore.py <YUE2>

Weights in <YUE2>/weights/YuE2-3B and <YUE2>/weights/YuE2-Vae (hf download --local-dir). Weights CC BY-NC 4.0,
code Apache 2.0.

Commands on stdin, one JSON line each:
    {"cmd": "genera", "id": "c1", "style": "English, pop, female vocal, 110 BPM", "lyrics": "[Verse]\\n...\\n\\n[Chorus]\\n...",
     "seed": 123, "cot": "full" | "melody" | "off", "max_secondi": 60, "cfg_scale": null, "abc": null,
     "low_vram": false, "uscita": "...\\canzone.wav" | "...\\canzone.flac"}
        style is required; no seed = random (it comes back in "fatto"); no max_secondi = the song lasts as long as its
        score (about 60 s for a verse + a 4-line chorus; up to ~6 minutes), otherwise it stops there and fades out
        (troncata: true). Empty lyrics (or only tags like [Intro]) = instrumental: YuE2 writes the score, the melody of
        the voice goes to the instruments (<YUE2>/strumentale, from the "instrumental" flow of yue2-music) and that is
        played. uscita: full path, .wav (PCM 16 bit) or .flac (24 bit), 48 kHz stereo. low_vram: peak ~5.6 GB instead
        of ~8.4 (torch memory), same speed. abc: a score (for example the one of a "fatto") to play again
    {"cmd": "annulla", "id": "c1"}   stops the song in progress (or in the queue) with that id
    {"cmd": "esci"}                 closes (a closed stdin closes too); a song in progress is cancelled
Events on stdout (JSON lines in ASCII; what the libraries print goes to stderr, that is to the log):
    {"evento": "pronto", "versione", "caricamento_s", "gpu", "vram_totale_mib"}          requests are accepted
    {"evento": "progresso", "id", "fase", "pct", "token", "secondi_audio"}
        phases: "gpu" (model on the GPU), "spartito" (melody and chords, ABC), "canzone" (tokens of the sound),
                "suono" (from the tokens to the latent waveform), "decodifica" (VAE), "salvataggio"
    {"evento": "fatto", "id", "file", "secondi", "secondi_attesi", "troncata", "troncata_dove": {"spartito", "canzone"},
     "seed", "strumentale": true | false | null, "tempi": {"gpu_s", "spartito_s", "canzone_s", "suono_s",
     "decodifica_s", "salvataggio_s", "totale_s"}, "token": {"spartito", "canzone", "al_secondo"},
     "s_per_secondo_audio", "picco_mib", "picco_riservata_mib", "low_vram", "spartito": ABC text}
    {"evento": "errore", "id", "messaggio", "template", "values", "annullata": bool, "riavvia": bool}   message in English,
        without paths of the PC, and the same message in two parts (strumenti/messaggi.py translates it);
        riavvia = GPU in a state that cannot be recovered: the worker closes (code 3), start another one"""
import json
import math
import os
import queue
import re
import secrets
import sys
import threading
import time
import traceback
from pathlib import Path

VERSIONE = 1
MODELLO, VAE = "YuE2-3B", "YuE2-Vae"
CAMPIONI_S = 48000
TOKEN_AL_SECONDO = 25.0      # semantic tokens per second of audio (measured: 25.00; 1 VAE frame = 1920 samples)
MAX_TOKEN = 9000             # yue2's ceiling (≈ 6 minutes of audio)
MIN_TOKEN = 200              # yue2 does not close the song before 200 tokens (≈ 8 s)
STIMA_SPARTITO = 600         # tokens of the score: ~550 for a verse + chorus (only for the progress bar)
DISSOLVENZA_S = 2.0          # song stopped by max_secondi: the last 2 s fade out instead of a sharp cut
COT = ("full", "melody", "off")
_PROTOCOLLO = None           # the real stdout, only for the JSON lines (see _separa_stdout)
_SCRIVI = threading.Lock()


def N_(text):
    """Marks a message: the program translates it (strumenti/messaggi.py)."""
    return text


class Richiesta(ValueError):
    """Invalid request: the message for the page, with its template and its values apart."""

    def __init__(self, template, **values):
        super().__init__(template.format(**values) if values else template)
        self.template, self.values = template, values


class Annullata(Exception):
    pass


def id_di(cmd):
    """The id of the request as text ("canzone" if it is missing), the same one in every event about it."""
    return str(cmd.get("id")) if cmd.get("id") is not None else "canzone"


def _separa_stdout():
    """Descriptor 1 (stdout) goes to stderr: what the libraries print ends up in the log, not in the protocol."""
    global _PROTOCOLLO
    _PROTOCOLLO = os.fdopen(os.dup(1), "w", encoding="ascii", errors="backslashreplace", buffering=1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr


def di(**campi):
    """A JSON line for the program (real stdout, at once, in ASCII: no encoding problems)."""
    out = _PROTOCOLLO or sys.stdout
    with _SCRIVI:
        out.write(json.dumps(campi, ensure_ascii=True) + "\n")
        out.flush()


def righe_stdin():
    """The lines of stdin (UTF-8). On Windows, with stdin on a pipe, without ever standing still in a read: a thread stopped
    on ReadFile of the pipe blocks anyone who asks for the type of the same handle (GetFileType), and that is what the
    start of every loaded DLL does (torch, CUDA, cuDNN...): "import torch" would wait for the next command (measured).
    PeekNamedPipe tells whether there are bytes and only those are read; pipe closed = the end."""
    fd = sys.stdin.fileno()
    pipe = None
    if sys.platform == "win32":
        import ctypes
        import msvcrt
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetFileType.argtypes = (wintypes.HANDLE,)
        k32.PeekNamedPipe.argtypes = (wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                      ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p)
        k32.PeekNamedPipe.restype = wintypes.BOOL
        handle = msvcrt.get_osfhandle(fd)
        if k32.GetFileType(handle) == 3:  # FILE_TYPE_PIPE
            pipe = handle
    resto = b""
    while True:
        if pipe is not None:
            pronti = wintypes.DWORD(0)
            if not k32.PeekNamedPipe(pipe, None, 0, None, ctypes.byref(pronti), None):
                break  # pipe closed: the program is gone
            if not pronti.value:
                time.sleep(0.05)
                continue
            dati = os.read(fd, pronti.value)
        else:
            dati = os.read(fd, 65536)  # file or console (tests by hand): normal read
        if not dati:
            break
        resto += dati
        while b"\n" in resto:
            riga, resto = resto.split(b"\n", 1)
            yield riga.decode("utf-8", errors="replace")
    if resto.strip():
        yield resto.decode("utf-8", errors="replace")


def pulito(testo):
    """The text without paths of the PC (the messages reach the page, which is reachable from the Internet)."""
    testo = str(testo).replace(str(Path.home()), "~")
    testo = re.sub(r"[A-Za-z]:[\\/][^\s'\"<>|]*", "…", testo)
    return re.sub(r"(?<![\w.])/(?:[\w.-]+/)+[\w.-]*", "…", testo)[:500]


def _campi(template, **values):
    """The fields of the message in an "errore" event: in English, and its two parts."""
    return {"messaggio": template.format(**values) if values else template, "template": template, "values": values}


# --- request ---------------------------------------------------------------------------------------------------------

def leggi_richiesta(r):
    """The "genera" command, checked and normalized; Richiesta if something is wrong."""
    style = r.get("style")
    if not isinstance(style, str) or not style.strip():
        raise Richiesta(N_("The style is missing (style): genre, instruments, voice, language, BPM"))
    testo = r.get("lyrics", "")
    if testo is None:
        testo = ""
    if not isinstance(testo, str):
        raise Richiesta(N_("The text (lyrics) must be a string (empty for an instrumental)"))
    testo = testo.replace("\r\n", "\n").replace("\r", "\n").strip()
    seed = r.get("seed")
    if seed is None or seed == "":
        seed = secrets.randbelow(2 ** 31)
    try:
        if isinstance(seed, bool) or float(seed) != int(seed):
            raise ValueError
        seed = int(seed)
    except (TypeError, ValueError):
        raise Richiesta(N_("The seed (seed) must be a whole number")) from None
    if not 0 <= seed < 2 ** 63:
        raise Richiesta(N_("The seed (seed) must be a positive whole number"))
    cot = r.get("cot") or "full"
    if cot not in COT:
        raise Richiesta(N_("cot must be full, melody or off"))
    abc = r.get("abc") or None
    if abc is not None and (not isinstance(abc, str) or cot == "off"):
        raise Richiesta(N_("An ABC score must be given as text and with cot full or melody"))
    cfg = r.get("cfg_scale")
    if cfg is not None:
        try:
            cfg = float(cfg)
        except (TypeError, ValueError):
            raise Richiesta(N_("cfg_scale must be a number")) from None
        if not math.isfinite(cfg) or not 0 <= cfg <= 20:
            raise Richiesta(N_("cfg_scale must be between 0 and 20"))
    massimo = r.get("max_secondi")  # it: protocol
    if massimo is not None:
        try:
            massimo = float(massimo)
        except (TypeError, ValueError):
            raise Richiesta(N_("max_secondi must be a number of seconds")) from None
        if not math.isfinite(massimo) or massimo < 5:
            raise Richiesta(N_("max_secondi must be at least 5"))
    uscita = r.get("uscita")  # it: protocol
    if not isinstance(uscita, str) or not uscita.strip():
        raise Richiesta(N_("The output file is missing (uscita)"))
    uscita = Path(uscita)
    if not uscita.is_absolute():  # the worker runs in the model's folder: no relative paths
        raise Richiesta(N_("The output file must be a full path"))
    if uscita.suffix.lower() not in (".wav", ".flac"):
        raise Richiesta(N_("The output file must end in .wav or .flac"))
    return {"style": style.strip(), "lyrics": testo, "seed": seed, "cot": cot, "abc": abc, "cfg_scale": cfg,
            "max_secondi": massimo, "low_vram": bool(r.get("low_vram")), "uscita": uscita}  # it: protocol


def token_massimi(max_secondi):
    """From max_secondi to the ceiling of the semantic tokens (None = yue2's ceiling)."""
    if max_secondi is None:
        return None
    return max(1, min(MAX_TOKEN, math.ceil(max_secondi * TOKEN_AL_SECONDO)))


def durata_spartito(abc):
    """Estimated length (seconds) from the ABC score: bars × beats per bar / BPM. Only for the progress bar: the model does
    not follow it to the letter. None if the score does not say enough."""
    if not abc:
        return None
    bpm = re.search(r"^Q:\s*(?:\d+/\d+\s*=\s*)?(\d+(?:\.\d+)?)", abc, re.M)
    metro = re.search(r"^M:\s*(\d+)/(\d+)", abc, re.M)
    if not bpm or not metro or float(bpm.group(1)) <= 0:
        return None
    voci = {}  # bars per voice: the voices (V:) play together, the longest one counts
    voce = "_"
    for riga in abc.splitlines():
        riga = riga.strip()
        if riga.startswith("V:"):
            voce = riga[2:].split()[0] if riga[2:].split() else "_"
            continue
        if not riga or riga.startswith("%") or re.match(r"^[A-Za-z]:", riga):
            continue
        if riga.startswith("[V:"):
            voce = riga[3:].split("]")[0].strip() or "_"
        pause = sum(int(n) - 1 for n in re.findall(r"Z(\d+)", riga))  # Z4 = four bars of rest
        voci[voce] = voci.get(voce, 0) + len(re.findall(r"\|+|\|\]|::", riga)) + pause
    battute = max(voci.values()) if voci else 0
    if not battute:
        return None
    return battute * int(metro.group(1)) * 60.0 / float(bpm.group(1))


def solo_tag(testo):
    """True if the text has no words to sing (empty or only section tags such as [Intro] [Verse])."""
    return not re.sub(r"\[[^\]]*\]", "", testo).strip()


def strumentale(cartella, abc, style):
    """YuE2's score without the voice: the notes of the voice go to the voice "Ins" (convert_score of the "instrumental" flow
    of yue2-music, MIT license, in <YUE2>/strumentale) and the style asks for no voice, as it does there.
    -> (score, style, text with only the section tags, cot)."""
    dove = str(Path(cartella) / "strumentale")
    if dove not in sys.path:
        sys.path.insert(0, dove)
    from abc_tools import parse_abc
    from instrumentalize import convert_score
    testo, _ = convert_score(abc, overlap="vocal")
    cot = "full" if parse_abc(testo).voices["Vocal"].chords else "melody"
    sezioni = [riga[2:] for riga in testo.splitlines() if riga.startswith("% ")]
    tag = "\n\n".join("[" + x.title() + "]" for x in sezioni) + ("\n" if sezioni else "")
    stile = style.strip().rstrip(".,")
    if not re.match(r"^instrumental\b", stile, re.I):
        stile = "Instrumental, " + stile
    for niente in ("no vocals", "no singing", "no choir", "no spoken words"):  # it: English, as in yue2-music
        if niente not in stile.lower():
            stile += ", " + niente
    return testo, stile + ".", tag, cot


def sfuma(audio, secondi=DISSOLVENZA_S):
    """The last `secondi` go down to zero (cosine curve): a song stopped by the ceiling is not cut off sharply."""
    import numpy as np
    n = min(len(audio), int(secondi * CAMPIONI_S))
    if n <= 1:
        return audio
    curva = (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, n))).astype(audio.dtype)
    audio = audio.copy()
    audio[-n:] *= curva[:, None] if audio.ndim == 2 else curva
    return audio


def salva(audio, uscita):
    """WAV PCM 16 bit (opens everywhere) or FLAC 24 bit; written next to it and then renamed (never half a file)."""
    import soundfile as sf
    uscita.parent.mkdir(parents=True, exist_ok=True)
    flac = uscita.suffix.lower() == ".flac"
    temp = uscita.with_name(f".{uscita.stem}.{os.getpid()}.parziale")
    try:
        sf.write(str(temp), audio, CAMPIONI_S, subtype="PCM_24" if flac else "PCM_16", format="FLAC" if flac else "WAV")
        os.replace(temp, uscita)
    finally:
        if temp.exists():
            temp.unlink()


# --- model -----------------------------------------------------------------------------------------------------------

def _impronte_in_cache(cartella):
    """yue2 computes the sha256 of the weights (7.8 GB) again at every start: it is done once and remembered (size + date of
    the file, in the file impronte.json of the folder). The comparison with the manifest of the weights is still yue2's."""
    import yue2.pipeline as pipeline
    import yue2.storage as storage
    registro = Path(cartella) / "impronte.json"
    try:
        noti = json.loads(registro.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        noti = {}
    originale_sha = storage.sha256_file

    def sha_veloce(percorso):
        p = Path(percorso)
        st = p.stat()
        try:  # relative to the model's folder: the folder can be moved
            chiave = p.resolve().relative_to(Path(cartella).resolve()).as_posix()
        except ValueError:
            chiave = str(p.resolve())
        voce = noti.get(chiave)
        if voce and voce.get("bytes") == st.st_size and voce.get("mtime_ns") == st.st_mtime_ns:
            return voce["sha256"]
        digest = originale_sha(p)
        if p.suffix == ".safetensors":
            noti[chiave] = {"bytes": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": digest}
            try:
                registro.write_text(json.dumps(noti, indent=1), encoding="utf-8")
            except OSError:
                pass
        return digest
    storage.sha256_file = sha_veloce          # model_identity looks it up in the storage module when it is called
    pipeline.sha256_file = sha_veloce


class Lavoratore:
    def __init__(self, cartella):
        self.cartella = Path(cartella).resolve()
        self.pipe = None
        self.torch = None
        self.coda = queue.Queue()
        self.annullati = set()                  # ids to stop (only those in progress or in the queue)
        self.in_attesa, self.corrente = set(), None
        self.uscire = threading.Event()

    # commands from stdin, in a thread: "annulla" and "esci" work at once, even while a song is in progress
    def ascolta(self):
        try:
            for riga in righe_stdin():
                riga = riga.strip()
                if not riga:
                    continue
                try:
                    cmd = json.loads(riga)
                    if not isinstance(cmd, dict):
                        raise ValueError
                except ValueError:
                    di(evento="errore", id=None, annullata=False, riavvia=False,  # it: protocol
                       **_campi(N_("Invalid command (a JSON line is needed)")))
                    continue
                nome = cmd.get("cmd")
                if nome == "genera":
                    self.in_attesa.add(id_di(cmd))
                    self.coda.put(cmd)
                elif nome == "annulla":  # it: protocol
                    ident = id_di(cmd)
                    if ident == self.corrente or ident in self.in_attesa:
                        self.annullati.add(ident)
                elif nome == "esci":
                    break
                else:
                    di(evento="errore", id=cmd.get("id"), annullata=False, riavvia=False,  # it: protocol
                       **_campi(N_("Unknown command: {command}"), command=str(nome)[:40]))
        except (OSError, ValueError):
            pass
        self.uscire.set()  # "esci" or stdin closed (the program is gone)
        self.coda.put(None)

    def carica(self):
        """yue2's pipeline with the weights of the folder, model and VAE in RAM (they go to the GPU at every song)."""
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        pesi, vae = self.cartella / "weights" / MODELLO, self.cartella / "weights" / VAE
        for p in (pesi / "model.safetensors", pesi / "qwen.tiktoken", vae / "model.safetensors"):
            if not p.is_file():
                raise Richiesta(N_("YuE2: the weights are missing ({file})"), file=p.relative_to(self.cartella).as_posix())
        t0 = time.perf_counter()
        import torch
        if not torch.cuda.is_available():
            raise Richiesta(N_("YuE2: no NVIDIA GPU available to torch (CUDA is needed)"))
        from yue2 import YuE2Pipeline
        from yue2.modeling_vae import YuE2VAE
        from yue2.modeling_yue2 import YuE2ForCausalLM
        _impronte_in_cache(self.cartella)
        pipe = YuE2Pipeline.from_pretrained(str(pesi), vae=str(vae), device="cuda", progress=False,
                                            local_files_only=True)
        # like pipe._load_model / pipe.decode, but only in RAM: the GPU is taken only during a song
        pipe._model = YuE2ForCausalLM.from_pretrained(pipe.model_dir, local_files_only=True, torch_dtype=torch.bfloat16,
                                                      low_cpu_mem_usage=True).eval()
        pipe._vae = YuE2VAE.from_pretrained(pipe.vae_dir, decoder_only=True, device="cpu", local_files_only=True)
        self.pipe, self.torch = pipe, torch
        prop = torch.cuda.get_device_properties(0)
        di(evento="pronto", versione=VERSIONE, caricamento_s=round(time.perf_counter() - t0, 1),  # it: protocol
           gpu=prop.name,
           vram_totale_mib=round(prop.total_memory / 2 ** 20), modello=MODELLO, vae=VAE)

    def _libera(self):
        """After an error the model goes back to RAM and the GPU is emptied: the worker can still be used."""
        try:
            if self.pipe is not None and self.pipe._model is not None:
                self.pipe._model.to("cpu")
            if self.pipe is not None and self.pipe._vae is not None:
                self.pipe._vae.to("cpu")
        except Exception:
            traceback.print_exc(file=sys.stderr)
        import gc
        gc.collect()
        if self.torch is not None:
            self.torch.cuda.empty_cache()

    def genera(self, cmd):
        ident = id_di(cmd)
        r = leggi_richiesta(cmd)
        torch, pipe = self.torch, self.pipe
        annullata = lambda: ident in self.annullati or self.uscire.is_set()  # noqa: E731
        if annullata():
            raise Annullata()
        massimi = token_massimi(r["max_secondi"])  # it: protocol
        semantic = None
        if massimi is not None:
            semantic = {"max_tokens": massimi, "min_tokens": min(MIN_TOKEN, massimi)}
        pipe.low_vram = r["low_vram"]  # effective from the next time the model goes to the GPU (that is, at once)
        torch.cuda.reset_peak_memory_stats()
        stato = {"fase": None, "pct": 0, "quando": 0.0, "spartito": 0, "canzone": 0, "atteso": None}  # it: keys

        def manda(fase, pct):
            """A progress event: at every change of phase or of percentage point, otherwise at most one per second."""
            ora = time.perf_counter()
            pct = max(stato["pct"], min(99, int(pct)))  # the bar does not go back
            if fase != stato["fase"] or pct != stato["pct"] or ora - stato["quando"] >= 1.0:  # it: keys
                stato.update(fase=fase, pct=pct, quando=ora)
                campi = {"evento": "progresso", "id": ident, "fase": fase, "pct": pct}
                if fase in ("spartito", "canzone"):
                    campi["token"] = stato[fase]
                if fase == "canzone":
                    campi["secondi_audio"] = round(stato["canzone"] / TOKEN_AL_SECONDO, 1)  # it: protocol
                di(**campi)

        def al_token(fase, _tok):
            if fase == "abc":  # unknown total: the bar gets closer to 15 % without passing it
                stato["spartito"] += 1
                manda("spartito", 3 + 12 * (1 - math.exp(-stato["spartito"] / STIMA_SPARTITO)))
            else:
                stato["canzone"] += 1
                manda("canzone", 15 + 55 * min(0.98, stato["canzone"] / stato["atteso"]))

        tempi, t0 = {}, time.perf_counter()

        def fine_fase(nome, da):
            tempi[f"{nome}_s"] = round(time.perf_counter() - da, 2)
            return time.perf_counter()

        # the phases of pipe(...) one by one (as in YuE2Pipeline.__call__): times and progress for each phase, and the score
        # before the tokens of the sound (from there the expected length, for the bar)
        manda("gpu", 1)
        t = t0
        pipe._load_model()
        t = fine_fase("gpu", t)
        manda("spartito", 3)
        plan = pipe.plan(r["style"], r["lyrics"], cot=r["cot"], seed=r["seed"], abc=r["abc"], cfg_scale=r["cfg_scale"],
                         cancelled=annullata, on_token=al_token)
        senza_voce, token_spartito = None, int(plan.timing.get("output_tokens") or 0)
        if solo_tag(r["lyrics"]) and r["abc"] is None and r["cot"] != "off" and plan.abc:
            # instrumental: the same score with the melody to the instruments (the second plan generates nothing)
            try:
                abc2, stile2, tag2, cot2 = strumentale(self.cartella, plan.abc, r["style"])
                plan = pipe.plan(stile2, tag2, cot=cot2, seed=r["seed"], abc=abc2, cfg_scale=r["cfg_scale"])
                senza_voce = True
            except Exception:  # a score the converter does not understand: it is played as it is (it may have vocalizations)
                traceback.print_exc(file=sys.stderr)
                senza_voce = False
        t = fine_fase("spartito", t)
        attesi = durata_spartito(plan.abc)
        stato["atteso"] = min(attesi * TOKEN_AL_SECONDO if attesi else 90 * TOKEN_AL_SECONDO, massimi or MAX_TOKEN)
        manda("canzone", 15)
        sem = pipe.generate_semantic(plan, sampling=semantic, cancelled=annullata, on_token=al_token)
        t = fine_fase("canzone", t)
        manda("suono", 70)
        latenti = pipe.synthesize(sem, cancelled=annullata,
                                  on_progress=lambda fatti, tot: manda("suono", 70 + 22 * fatti / max(1, tot)))
        t = fine_fase("suono", t)
        if annullata():
            raise Annullata()
        manda("decodifica", 92)
        audio = pipe.decode(latenti, on_progress=lambda fatti, tot: manda("decodifica", 92 + 7 * fatti / max(1, tot)))
        t = fine_fase("decodifica", t)
        manda("salvataggio", 99)
        if sem.truncated:
            audio = sfuma(audio)
        salva(audio, r["uscita"])  # it: protocol
        fine_fase("salvataggio", t)
        tempi["totale_s"] = round(time.perf_counter() - t0, 2)
        secondi = len(audio) / CAMPIONI_S
        di(evento="fatto", id=ident, file=str(r["uscita"]), secondi=round(secondi, 2),  # it: protocol
           troncata=bool(plan.truncated or sem.truncated),
           troncata_dove={"spartito": bool(plan.truncated), "canzone": bool(sem.truncated)},
           secondi_attesi=round(attesi, 1) if attesi else None, seed=r["seed"], tempi=tempi,
           token={"spartito": token_spartito,
                  "canzone": len(sem.tokens), "al_secondo": round(sem.timing.get("output_tps") or 0, 1)},
           s_per_secondo_audio=round(tempi["totale_s"] / secondi, 3) if secondi else None,
           picco_mib=round(torch.cuda.max_memory_allocated() / 2 ** 20),
           picco_riservata_mib=round(torch.cuda.max_memory_reserved() / 2 ** 20),
           low_vram=r["low_vram"], strumentale=senza_voce, spartito=plan.abc or "")

    def guasto(self, exc):
        """True if the GPU is in a state that cannot be recovered (a CUDA error that is not "out of memory"): the worker
        closes and the program starts another one."""
        testo = str(exc).lower()
        return ("cuda error" in testo or "cudnn_status" in testo or "cublas_status" in testo) and "out of memory" not in testo

    def messaggio(self, exc):
        """(fields of the message for the page, annullata)."""
        torch = self.torch
        if isinstance(exc, (Annullata, InterruptedError)):
            return _campi(N_("Generation cancelled")), True
        if isinstance(exc, Richiesta):
            return _campi(exc.template, **exc.values), False
        testo = str(exc)
        if (torch is not None and isinstance(exc, torch.cuda.OutOfMemoryError)) or "out of memory" in testo.lower():
            return _campi(N_("The GPU memory is full: close the other models on the GPU or try again with low_vram "
                             "(or a shorter song)")), False
        if isinstance(exc, PermissionError):
            return _campi(N_("Cannot write the output file (open in another program?)")), False
        if isinstance(exc, OSError):
            return _campi(N_("Error writing the output file: {error}"), error=pulito(exc.strerror or testo)), False
        if "exceeds 24576" in testo or "exceeds context" in testo:
            return _campi(N_("Text or score too long for the context of YuE2 (24,576 tokens): shorten the text")), False
        return _campi(N_("YuE2 stopped ({type}): {error}"), type=type(exc).__name__, error=pulito(testo)), False

    def esegui(self):
        threading.Thread(target=self.ascolta, daemon=True).start()
        try:
            self.carica()
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            campi, _ = self.messaggio(exc)
            di(evento="errore", id=None, annullata=False, riavvia=False, fase="caricamento", **campi)  # it: protocol
            return 1
        while True:
            cmd = self.coda.get()
            if cmd is None or self.uscire.is_set():
                break
            ident = id_di(cmd)
            self.corrente = ident
            self.in_attesa.discard(ident)
            try:
                self.genera(cmd)
            except BaseException as exc:  # every error goes back to the program as readable text; the worker stays on
                if not isinstance(exc, (Annullata, InterruptedError, Richiesta)):
                    traceback.print_exc(file=sys.stderr)
                campi, annullata = self.messaggio(exc)
                guasto = self.guasto(exc) or isinstance(exc, (KeyboardInterrupt, SystemExit))
                di(evento="errore", id=ident, annullata=annullata, riavvia=guasto, **campi)  # it: protocol
                if guasto:
                    return 3
                self._libera()
            finally:
                self.annullati.discard(ident)
                self.corrente = None
        if self.pipe is not None:
            self.pipe.close()
        return 0


def main():
    _separa_stdout()
    if len(sys.argv) < 2:
        di(evento="errore", id=None, annullata=False,  # it: protocol
           **_campi(N_("Usage: musica_lavoratore.py <YUE2 folder>")))
        return 2
    return Lavoratore(sys.argv[1]).esegui()


if __name__ == "__main__":
    sys.exit(main())
