"""HomeDecideck - starts the LM Studio server, loads a model and serves it on the
home LAN and (optional) on the Internet through a tunnel (zrok, ngrok, cloudflare),
always end-to-end encrypted: the tunnel service does not see the content.

Without arguments it opens the window; with arguments it works from the terminal:
    py LMStudioNet.pyw --help
"""
import argparse
import base64
import contextlib
import csv
import ctypes
import functools
import hashlib
import http.client
import inspect
import io
import json
import math
import os
import queue
import re
import secrets
import select
import shutil
import socket
import socketserver
import subprocess
import sys
import tarfile
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk

APP_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
if not getattr(sys, "frozen", False) and str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))  # strumenti/ next to the program, also when another script loads it
# the model libraries send no statistics to anyone (the separate processes too)
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
from strumenti import TOOLS  # noqa: E402  tool blocks of the flows (Merge, Switch, Transform, Calculate, Browser)
from strumenti import timestral as timestral_blocco, timestral_modello  # noqa: E402  Forecast with Timestral
from strumenti import profondita as profondita_blocco, profondita_modello  # noqa: E402  Depth of photos
from strumenti import tribe as tribe_blocco, tribe_modello  # noqa: E402  Brain activity with TRIBE v2
from strumenti import voce as voce_blocco, voce_modello, voce_sessioni  # noqa: E402  Speech with Voxtral Realtime
from strumenti import chiamata as chiamata_blocco  # noqa: E402  Call: spoken conversation, same model
from strumenti import (maschera as maschera_blocco, maschera_modello, rileva as rileva_blocco,  # noqa: E402  Vision
                       rileva_modello, classifica as classifica_blocco, classifica_modello)
from strumenti import python_blocco, python_codice, python_esecutore, python_funzioni  # noqa: E402  Python functions
from strumenti import python_password  # noqa: E402  password to write them from the page (no default one)
from strumenti import testo3d as testo3d_blocco, testo3d_modello  # noqa: E402  Text to 3D with TRELLIS
from strumenti import musica as musica_blocco, musica_modello  # noqa: E402  Music with YuE2
from strumenti import comune  # noqa: E402  numbers, comparisons and JSON paths: the same rule in all the blocks
from strumenti import rete  # noqa: E402  allowed addresses, connections to the checked IPs, maximum time in all
from strumenti import gpu_pc  # noqa: E402  GPU memory of the models that run inside the program
from strumenti import browser_chrome  # noqa: E402  the Chrome of the Browser block: it closes at the end
from strumenti import processi_win  # noqa: E402  processes that end with the program (tunnels, workers)
import foto  # noqa: E402  the photos saved for the flows, in the assets folder
import foto_dritte  # noqa: E402  the rotated photos of phones, upright before they go to the models
import guida_api  # noqa: E402  API guide (llms-guide.md) with the allowed models
import cartelle_modelli  # noqa: E402  models/<category>/<MODEL>: Timestral, Depth, TRIBE
import nomi_modelli  # noqa: E402  names LM Studio changes by itself (dec -> dec@q4_k_m): the version is followed
import modelli_pc  # noqa: E402  registry of the PC models: plan, unloading, palette, examples, Allowed on the page
import esempi_serie  # noqa: E402  Time series area: examples of the Forecast block
import esempi_profondita  # noqa: E402  Depth area: example of the Depth block
import esempi_php  # noqa: E402  php area: examples of the PHP analysis block
import esempi_tribe  # noqa: E402  TRIBE area: examples of the Brain activity block
import esempi_voce  # noqa: E402  Speech area: examples of the Speech block (microphone)
import esempi_visione  # noqa: E402  Vision area: examples of Mask, Detect and Classify
import esempi_python  # noqa: E402  Python area: examples of the Python block with the functions in funzioni/
import esempi_testo3d  # noqa: E402  3D area: examples of the Text to 3D block
import esempi_musica  # noqa: E402  Music area: examples of the Music block
import pagina_casa  # noqa: E402  decision page on the home network
import file_json  # noqa: E402  JSON files read and written without losing them
import aree  # noqa: E402  areas of the page, each with its modules and flows
import sistema  # noqa: E402  System 🔒 area: the program's modules and flows, read only
import pezzi  # noqa: E402  texts longer than the context: evaluated in pieces
import capienza  # noqa: E402  questions that do not fit in the context together: one at a time, in line
import ottimizza  # noqa: E402  module speed: questions split into parallel calls
import accorcia  # noqa: E402  shorter prompt: module texts shortened and verified on the answers
import crea_modulo  # noqa: E402  create module with the local LLM: from a description in words to the module in the editor
import crea_flusso  # noqa: E402  create flow with the local LLM: missing modules, blocks and wires, verified
import storico  # noqa: E402  run history (measurements only)
import consumi  # noqa: E402  usage counter: tokens per model and session, GPU energy
import chiusura  # noqa: E402  end of the program: last saves, then the process really ends
import file_json  # noqa: E402  JSON files read and written without losing them
import cloud_rete  # noqa: E402  cloud APIs: connections kept open, parallel requests that adapt to the 429s
import contesi  # noqa: E402  a downloaded model named like a cloud provider stays on the PC
import configurazione  # noqa: E402  config.json: never overwritten if damaged, window and terminal together
import interruzione  # noqa: E402  page closed or Stop: the running calls to LM Studio are interrupted
import corpo_http  # noqa: E402  the body of a request before the password: real lengths, memory with a ceiling
import lingua  # noqa: E402  program language: English in the code, the others in lingue/
from lingua import t, tn, N_  # noqa: E402
import file_pagina  # noqa: E402  the page served by the proxy: compressed, 304 if it has not changed
import porte_riservate  # noqa: E402  ports of this PC the flows can never reach: LM Studio, proxy, DevTools, ngrok
import registro_rifiuti  # noqa: E402  refused requests in the log: short lines, bursts in a single line
import lms_rete  # noqa: E402  connection to LM Studio: opened without the 12-15 ms of a connect with a timeout
import scheda_consumi  # noqa: E402  the program's Usage tab
import finestra_password_python  # noqa: E402  box for the password of the Python functions
import firme  # noqa: E402  digital signature of the downloaded programs
CONFIG_FILE = APP_DIR / "config.json"
ZROK_SHARES_FILE = APP_DIR / "zrok_shares.json"  # zrok shares created and not yet deleted (recovery after a crash)
LMS_HOME = Path.home() / ".lmstudio"
MODEL_DEFAULTS_DIR = LMS_HOME / ".internal" / "user-concrete-model-default-config"
CLOUDFLARED_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
NGROK_URL = "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-windows-amd64.zip"
TUNNEL_PROVIDERS = ("auto", "cloudflare", "ngrok", "zrok")  # auto: ngrok if a VPN is active, otherwise cloudflare
ZROK_RELEASES = "https://api.github.com/repos/openziti/zrok/releases/latest"
# zrok 2 prints the host without a scheme ("...endpoints:\n xxxxxxxxxxxx.shares.zrok.io"); api-v2.zrok.io excluded
ZROK_RE = re.compile(r"(?<![a-z0-9.-])(?!api)([a-z0-9-]+\.(?:[a-z0-9-]+\.)*zrok\.io)")
E2E_ITERATIONS = 600_000            # PBKDF2-SHA256: makes attempts to guess the password slow
E2E_MAX_REQUEST = 16 * 1024 * 1024
E2E_PAD = 256                       # responses padded to multiples of 256 bytes: the tunnel does not see the exact lengths
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# the subdomains of quick tunnels are words with hyphens (e.g. foo-bar-baz.trycloudflare.com):
# this way they are not confused with api.trycloudflare.com, which appears in the error messages
TUNNEL_RE = re.compile(r"https://[a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com")
VPN_WORDS = ("vpn", "tap-", "wireguard", "wintun", "tun", "nordlynx", "openvpn", "tailscale",
             "zerotier", "proton", "mullvad", "fortinet", "anyconnect", "globalprotect", "pangp",
             "surfshark", "windscribe", "private internet access", "cyberghost", "hotspot shield", "warp")
VIRTUAL_WORDS = ("virtualbox", "hyper-v", "vethernet", "vmware", "wsl")
BIND_ALL, BIND_LOCAL = "0.0.0.0", "127.0.0.1"
SETTING_KEYS = ("context", "gpu", "parallel", "ttl")                          # options of 'lms load'
ADVANCED_KEYS = ("flash_attention", "kv_gpu", "eval_batch", "physical_batch")  # only from LM Studio's REST API
MODEL_KINDS = ("decision", "llm")                    # decision models and LLMs (for the LLM blocks of the flows)
DEFAULT_MODEL_KEY = {"decision": "model", "llm": "llm_model"}  # in config.json: the default of each kind
KIND_LABEL = {"decision": "decision model", "llm": "LLM"}
SETTING_NAMES = {"context": N_("context"), "gpu": "GPU", "parallel": N_("parallel##setting"), "ttl": N_("unload after"),
                 "flash_attention": "flash attention", "kv_gpu": N_("KV cache in the GPU##setting"),
                 "eval_batch": N_("evaluation batch"), "physical_batch": N_("physical batch")}
PAGE_PARALLEL_MAX, PAGE_CONTEXT_MIN = 64, 256  # limits of the settings changed from the page
AUTO_SMALL_SHARE = 0.25  # "small" model: the weights take at most a quarter of the GPU memory
AUTO_TTL_CHECK = 20      # seconds between two checks of "Unload after" for the models loaded with the API
# the context is shared by the running requests: with many long requests together LM Studio answers this error
# even if each input would fit on its own. Throttle handles it: fewer requests together, then another try
CONTEXT_FULL, CONTEXT_MAX_TRIES, CONTEXT_RETRY_WAIT = "Context size has been exceeded", 60, 0.05
CONTEXT_ALONE_TRIES = 3  # alone and still full (maybe another program uses it): after 3 tries the input is too long
DRAIN_TIMEOUT = 120      # seconds: before a model is unloaded its running evaluations are waited for
TURNO_MINIMO = 10        # seconds: with constant requests on two models that do not fit together, each one stays at least
TURNO_QUIETE = 0.4       # this long (or until it has been idle for TURNO_QUIETE): not one load per request
INCEPTION_PARALLEL_MAX = 64
LOG_MAX_LINES = 2000
LOG_RIGA_MAX = 1000  # characters: a very long line (paths, headers of others) blocks the Activity box
UI_GIRO_MAX, UI_GIRO_S = 400, 0.03  # work of the window per round: the rest at the next round, meanwhile it answers clicks
# window colors: the same as the decision page (Prussian blue on gray-green paper)
PRUSSIAN, PRUSSIAN_SOFT = "#1e4e8c", "#d9e3f0"
PAPER, SHEET, INK, MUTED, RULE = "#f2f4f0", "#fbfcfa", "#1c2530", "#56616c", "#c9d1cb"
QR_SMALL, QR_BIG = 168, 380  # side of the QR code in the Internet tab and in the large window
VRAM_MARGIN_MIB = 768        # margin on LM Studio's estimate before keeping more models in the GPU
ESTIMATE_RE = re.compile(r"Estimated GPU Memory:\s*([\d.,]+)\s*([GM])i?B", re.I)
HEAD_TEXT, HEAD_ON, HEAD_OFF, HEAD_WAIT = "#dce5f1", "#8ccb9f", "#9aa6b1", "#f2d27a"
# Inception (inceptionlabs.ai): decision model in the cloud, same System One format as LM Studio on /v1/decisions
INCEPTION_API = "https://api.inceptionlabs.ai"
INCEPTION_BILLING_URL = "https://platform.inceptionlabs.ai/dashboard/billing"
INCEPTION_KEYS_URL = "https://platform.inceptionlabs.ai/dashboard/api-keys"
INCEPTION_PREFIX = "inception/"      # in modules and blocks: model "inception/mercury-decide" goes to the cloud
INCEPTION_DEFAULT_MODEL = "mercury-decide"
INCEPTION_CHAT_MODELS = ("mercury-2", "mercury-2.5", "mercury-3")  # generative, for the LLM blocks of the flows
INCEPTION_FREE_CREDIT = 100_000_000  # free tokens of a new account (only once)
INCEPTION_MAX_IMAGES = 16
INCEPTION_PARALLEL = 8               # parallel requests suggested to the page
# API requests/min of the Free plan (docs.inceptionlabs.ai/get-started/rate-limits; Pay As You Go: 3000)
INCEPTION_RATE_PER_MINUTE = 1000


# ---------------------------------------------------------------- helpers
def find_lms():
    found = shutil.which("lms")
    if found:
        return found
    candidate = LMS_HOME / "bin" / "lms.exe"
    return str(candidate) if candidate.is_file() else None


def run_cmd(args, timeout=120):
    """Runs a command without a console window. Returns (code, clean output)."""
    try:
        proc = subprocess.run(args, capture_output=True, stdin=subprocess.DEVNULL,
                              creationflags=NO_WINDOW, timeout=timeout)
    except subprocess.TimeoutExpired:
        return -1, "timeout"
    primo = proc.stdout + b"\n" if proc.stdout and proc.stderr and not proc.stdout.endswith(b"\n") else proc.stdout
    out = (primo + proc.stderr).decode("utf-8", "replace")
    return proc.returncode, ANSI_RE.sub("", out).replace("\r", "\n").strip()


def parse_json(out, start):
    """Extracts the JSON from the output of lms, which can have other lines before and after (logs, warnings): the first
    whole value that starts where `start` is (its first occurrence, or at the start of a line) and ends with its line."""
    primo = out.find(start)
    for i in [primo] + [m.start() + 1 for m in re.finditer("\n" + re.escape(start), out)] if primo >= 0 else []:
        try:
            valore, fine = json.JSONDecoder().raw_decode(out, i)
        except json.JSONDecodeError:
            continue
        if not out[fine:].split("\n", 1)[0].strip():
            return valore
    return None


def get_ipv4_interfaces():
    """List of (ip, interface name, kind) with the real LANs first."""
    script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
              "Get-NetIPConfiguration | ForEach-Object { $c=$_; foreach ($a in $c.IPv4Address) {"
              "[pscustomobject]@{alias=$c.InterfaceAlias; desc=$c.InterfaceDescription;"
              "ip=$a.IPAddress; gw=[bool]$c.IPv4DefaultGateway; status=[string]$c.NetAdapter.Status} } }"
              " | ConvertTo-Json -Compress")
    _, out = run_cmd(["powershell", "-NoProfile", "-Command", script], timeout=30)
    items = parse_json(out, "[") if out.startswith("[") else parse_json(out, "{")
    if isinstance(items, dict):
        items = [items]
    result = []
    for it in items or []:
        ip = it.get("ip") or ""
        if not ip or ip.startswith(("127.", "169.254.")) or it.get("status") not in ("Up", "", None):
            continue  # disconnected adapter (e.g. VPN installed but off)
        text = f"{it.get('alias', '')} {it.get('desc', '')}".lower()
        if any(w in text for w in VPN_WORDS):
            kind = "VPN"
        elif any(w in text for w in VIRTUAL_WORDS):
            kind = "virtuale"  # it: internal value, network_kind gives the word to show
        else:
            kind = "LAN" if it.get("gw") else "altra"  # it: internal value
        result.append((ip, it.get("alias", "?"), kind))
    order = {"LAN": 0, "altra": 1, "VPN": 2, "virtuale": 3}  # it: internal values
    return sorted(result, key=lambda r: order[r[2]])


def listening_addresses(port):
    """Local addresses with a real TCP listener on the port (netstat lines with remote 0.0.0.0:0)."""
    _, out = run_cmd(["netstat", "-ano", "-p", "TCP"], timeout=20)
    addrs = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "TCP" and parts[2] == "0.0.0.0:0" and parts[1].endswith(f":{port}"):
            addrs.add(parts[1].rsplit(":", 1)[0])
    return addrs


def upstream_host(addrs):
    """Host to reach LM Studio from the proxy, based on where it really listens."""
    if not addrs or addrs & {BIND_ALL, BIND_LOCAL}:
        return BIND_LOCAL
    return sorted(addrs)[0]


def resolve_provider(provider, interfaces, log):
    """'auto' -> ngrok if a VPN is active, otherwise cloudflare. The other values stay unchanged."""
    if provider != "auto":
        return provider
    vpns = [alias for _, alias, kind in interfaces if kind == "VPN"]
    chosen = "ngrok" if vpns else "cloudflare"
    log(t("Automatic service: VPN active ({names}) -> {service}", names=", ".join(vpns), service=chosen) if vpns
        else t("Automatic service: no VPN -> {service}", service=chosen))
    return chosen


def lan_urls(interfaces, port, addrs):
    return [(f"http://{ip}:{port}/v1", alias, kind) for ip, alias, kind in interfaces
            if kind != "virtuale" and (BIND_ALL in addrs or ip in addrs)]  # it: internal value


def find_exe(name):
    """Looks for the executable in the PATH, next to the program or in the standard installation folders."""
    candidates = [shutil.which(name), APP_DIR / f"{name}.exe",
                  Path(os.environ.get("ProgramFiles(x86)", "")) / name / f"{name}.exe",
                  Path(os.environ.get("ProgramFiles", "")) / name / f"{name}.exe"]
    for c in candidates:
        if c and Path(c).is_file():
            return str(c)
    return None


def ngrok_has_saved_token():
    """True if ngrok already has a saved authtoken (e.g. with 'ngrok config add-authtoken' from the download page)."""
    paths = [Path(os.environ.get("LOCALAPPDATA", "")) / "ngrok" / "ngrok.yml",
             Path.home() / "AppData" / "Local" / "ngrok" / "ngrok.yml", Path.home() / ".ngrok2" / "ngrok.yml"]
    for p in paths:
        try:
            if re.search(r"^\s*authtoken:\s*\S+", p.read_text(encoding="utf-8", errors="replace"), re.M):
                return True
        except OSError:
            continue
    return False


def download_zrok(log):
    """Downloads zrok2.exe from the latest GitHub release, checking the published SHA-256."""
    with urllib.request.urlopen(ZROK_RELEASES, timeout=30) as resp:
        assets = {a["name"]: a["browser_download_url"] for a in json.load(resp)["assets"]}
    name = next(n for n in assets if n.endswith("_windows_amd64.tar.gz"))
    log(t("zrok not found: downloading {file}...", file=name))
    with urllib.request.urlopen(assets[name], timeout=180) as resp:
        data = resp.read()
    with urllib.request.urlopen(assets["checksums.sha256.txt"], timeout=30) as resp:
        sums = resp.read().decode("utf-8", "replace")
    if hashlib.sha256(data).hexdigest() not in sums:
        raise RuntimeError(t("zrok checksum not valid, download discarded"))
    target = APP_DIR / "zrok2.exe"
    with tarfile.open(fileobj=io.BytesIO(data)) as tf, open(target, "wb") as fh:
        fh.write(tf.extractfile("zrok2.exe").read())
    log(t("zrok downloaded and verified."))
    return str(target)


def download_exe(name, url, log):
    """Downloads <name>.exe next to the program (directly or taking it out of a zip), if the signature is its author's."""
    target = APP_DIR / f"{name}.exe"
    tmp = APP_DIR / f"{name}.part"
    log(t("{name} not found: downloading from {site}...", name=name, site=url.split("/")[2]))
    try:
        with urllib.request.urlopen(url, timeout=60) as resp, open(tmp, "wb") as fh:
            shutil.copyfileobj(resp, fh)
        if url.endswith(".zip"):
            with zipfile.ZipFile(tmp) as zf:
                data = zf.read(f"{name}.exe")
            tmp.write_bytes(data)
        firme.controlla(name, tmp)
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    log(t("{name} downloaded, signature verified.", name=name))
    return str(target)


def gpu_memory():
    """(total, used, free) in MiB of the NVIDIA GPUs (added up), None if nvidia-smi is missing."""
    exe = shutil.which("nvidia-smi") or str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe")
    if not Path(exe).is_file():
        return None
    _, out = run_cmd([exe, "--query-gpu=memory.total,memory.used,memory.free", "--format=csv,noheader,nounits"], timeout=15)
    rows = [[int(p) for p in line.split(",")] for line in out.splitlines()
            if re.fullmatch(r"\s*\d+\s*,\s*\d+\s*,\s*\d+\s*", line)]
    return tuple(sum(col) for col in zip(*rows)) if rows else None


def _parse_gpu_power_csv(out):
    """Watts from the nvidia-smi CSV, one line per GPU: skips '[N/A]' and lines that are not numbers."""
    values = []
    for line in str(out or "").splitlines():
        for part in line.split(","):
            try:
                values.append(float(part.strip()))
            except ValueError:
                pass
    return values


def gpu_power(runner=None):
    """Total power of the NVIDIA GPUs in W (sum of all the cards), None if it cannot be measured.
    Twin of gpu_memory(): same nvidia-smi query, first power.draw.average (the driver's average),
    then power.draw if missing. runner can be replaced in the tests (default run_cmd)."""
    run = runner or run_cmd
    exe = shutil.which("nvidia-smi") or str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe")
    if runner is None and not Path(exe).is_file():
        return None
    for field in ("power.draw.average", "power.draw"):
        try:
            _, out = run([exe, f"--query-gpu={field}", "--format=csv,noheader,nounits"], timeout=15)
        except Exception:  # noqa: BLE001 - sensor missing: the tokens are counted anyway
            return None
        values = _parse_gpu_power_csv(out)
        if values:
            return sum(values)
    return None


def model_label(m):
    if m.get("provider") not in (None, "", "lmstudio") or str(m.get("modelKey", "")).startswith(INCEPTION_PREFIX):
        kind = f"{t('LLM##kind of model')} · " if m.get("type") == "llm" else "Decision model · "
        rate = m.get("rate_per_minute") or (INCEPTION_RATE_PER_MINUTE if m.get("provider") == "inception"
                                            or str(m.get("modelKey", "")).startswith(INCEPTION_PREFIX) else None)
        return (f"{kind}{m.get('displayName', m['modelKey'])}  [{m['modelKey']}]  "
                + t("in the cloud (API): no GPU, CPU or RAM of this PC")
                + (t(" · max {n} requests/min", n=rate) if rate else ""))
    quant = (m.get("quantization") or {}).get("name", "")
    kind = {"llm": f"{t('LLM##kind of model')} · ", "decision": "Decision model · "}.get(m.get("type"), "")
    return (f"{kind}{m.get('displayName', m['modelKey'])}  [{m['modelKey']}]  "
            f"{m.get('paramsString', '')} {quant} {m.get('sizeBytes', 0) / 1e9:.1f} GB")


def lmstudio_model_defaults(model_key):
    """Loading settings saved in the LM Studio app for the model (those used if a field is empty)."""
    try:
        data = json.loads((MODEL_DEFAULTS_DIR / f"{model_key}.json").read_text(encoding="utf-8"))
        fields = data["load"]["fields"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return {}
    result = {}
    for f in fields:
        value = f.get("value")
        if isinstance(value, dict) and "checked" in value:
            if not value.get("checked"):
                continue
            value = value.get("value")
        if isinstance(value, (int, float, str, bool)):
            result[f.get("key", "?").rsplit(".", 1)[-1]] = value
    return result


def _is_ratio(text):
    try:
        return 0 <= float(text) <= 1
    except ValueError:
        return False


def load_args(settings, log):
    """Turns the profile of a model into options of 'lms load'. Empty fields = LM Studio's defaults."""
    args = []
    for key, flag in (("context", "--context-length"), ("parallel", "--parallel"), ("ttl", "--ttl")):
        value = str(settings.get(key) or "").strip()
        if value.isdigit():
            args += [flag, value]
        elif value:
            log(t("{key} '{value}' not valid (it takes a whole number): using the default.", key=key, value=value))
    gpu = str(settings.get("gpu") or "").strip().lower()
    if gpu in ("max", "off") or _is_ratio(gpu):
        args += ["--gpu", gpu]
    elif gpu not in ("", "auto"):
        log(t("gpu '{value}' not valid (max, off, auto or a number 0-1): using the default.", value=gpu))
    return args


def setting_flag(value):
    """'yes'/'no' (in Italian too, on/off, true/false, 1/0) -> True/False; empty or other -> None (LM Studio's default)."""
    text = str(value or "").strip().lower()
    return (True if text in ("sì", "si", "yes", "on", "true", "1")  # it: stored value
            else False if text in ("no", "off", "false", "0") else None)


def _written(settings, key):
    """Value written by hand in a field ('' = automatic; for the GPU also 'auto')."""
    value = str((settings or {}).get(key) or "").strip()
    return "" if key == "gpu" and value.lower() == "auto" else value


def load_route(settings):
    """Where to load from: "rest" (POST /api/v1/models/load, the only one that takes the batches, which matter for speed)
    or "cli" ('lms load', the only one that takes the share of the GPU). 'lms load' is used only if the GPU is written by
    hand and no advanced option is. 'Unload after' works in both cases (with the API the program applies it)."""
    if _written(settings, "gpu") and not any(_written(settings, k) for k in ADVANCED_KEYS):
        return "cli"
    return "rest"


def auto_profile(size_bytes, max_context, gpu_total_mib, kind="decision"):
    """Automatic settings (empty fields), from the measurements on this PC (RTX 5090, 32 GB) with d1-3b and Cloudflare Clef,
    identical answers in all cases (only the speed changes, or whether a long input gets through):
    - context: it is shared by the running requests and costs little memory (d1 +0.5 GB at 32768, Clef nothing): the
      largest up to 32768, so that long texts do not give "Context size has been exceeded";
    - evaluation batch = context: with d1 +28% on short texts compared with 4096; it costs no memory;
    - physical batch 8192: Clef reads each input in one go and with LM Studio's 512 it refuses every text over 512
      tokens (with 8192 it reaches 8192; Clef 25.2 GB, d1 fits beside it too). Same speed; d1 +25% on long ones;
    - parallel requests: d1 8 -> 44, 16 -> 70, 32 -> 98-130 requests/s; Clef 9 requests/s with 4, 8 or 16 (beyond 4
      only the wait grows). Small model compared with the GPU 32, large 4.
    GPU, flash attention and KV cache stay as LM Studio decides them (already the best: everything in the GPU, optimized
    attention, full-precision KV cache). With less free memory everything goes down. Returns texts, like the profiles.
    LLMs (kind "llm"): 4 requests together (measured with intern-decision-4b: 1 -> 2.8, 4 -> 4.7, 8 -> 5.1
    requests/s, but the latency doubles at each step) and context 16384, because here too it is shared by the running
    requests (with 8192 and 8 long texts together they all failed); the batches stay LM Studio's."""
    size_mib = (size_bytes or 0) / 2**20
    if kind == "llm":
        return {"context": str(min(16384, max_context) if max_context else 16384), "parallel": "4"}
    free = (gpu_total_mib or 0) - size_mib       # memory left after the model's weights
    small = bool(gpu_total_mib) and size_mib <= gpu_total_mib * AUTO_SMALL_SHARE
    context = 32768 if free >= 6 * 1024 else 16384 if free >= 3 * 1024 else 8192
    if max_context:
        context = min(context, max_context)
    physical = 8192 if free >= 6 * 1024 else 4096 if free >= 3 * 1024 else 2048
    return {"context": str(context), "parallel": str(32 if small else 4),
            "eval_batch": str(context), "physical_batch": str(min(physical, context))}


class ModelloFuori(ValueError):
    """The program has unloaded the model (or is unloading it) and whoever asks cannot make it load again."""


class Throttle:
    """How many evaluations to send together to an LM Studio model, adaptive. The context is shared by the running
    requests: with many long inputs it fills up ("Context size has been exceeded") even if each one would fit. At the
    first error the limit goes down to half of the running requests and that request tries again; every 8 good answers in
    a row it goes up by one. With short inputs it never goes down: full speed stays. Measured with d1 and 32 texts of
    ~11,000 tokens together: without it, 13 errors out of 48.
    presi = places taken since the start: the measurement of module speed (ottimizza) compares it with the calls it has
    made to know whether other requests (or retries for the full context) got mixed into the test.
    fuori = the model is leaving (or has left) the memory to make room for another: whoever arrives does not start towards
    a model that is not there, but calls fuori(ricarica), which waits for the change and loads it (Controller._rientra)."""
    GROW_EVERY, MAX = 8, 256

    def __init__(self):
        self.limit, self.active, self.good, self.presi = self.MAX, 0, 0, 0
        self.cond = threading.Condition()
        self.fuori = None

    def acquire(self, ricarica=True):
        """A place towards the model. ricarica=False (background work): if it is not in memory, ModelloFuori."""
        while True:
            with self.cond:
                while self.active >= self.limit and not self.fuori:
                    self.cond.wait()
                rientra = self.fuori
                if not rientra:
                    self.active += 1
                    self.presi += 1
                    return
            rientra(ricarica)

    def chiudi(self, rientra, solo_fermo=False):
        """From now on new requests wait outside; the running ones finish (see wait_idle). solo_fermo: False
        without closing if one is running."""
        with self.cond:
            if solo_fermo and self.active:
                return False
            self.fuori = rientra
            self.cond.notify_all()
            return True

    def riapri(self):
        with self.cond:
            self.fuori = None
            self.cond.notify_all()

    def fine_turno(self, massimo, quiete=TURNO_QUIETE):
        """Waits until the model has had no work for `quiete` seconds, for at most `massimo` seconds."""
        fine = time.monotonic() + massimo
        with self.cond:
            while (resta := fine - time.monotonic()) > 0:
                presi, fermo = self.presi, not self.active
                self.cond.wait(min(quiete, resta))
                if fermo and not self.active and self.presi == presi:
                    return

    def wait_idle(self, timeout):
        """Waits until no evaluation is running (before unloading the model). False if the time runs out."""
        with self.cond:
            return self.cond.wait_for(lambda: self.active == 0, timeout)

    def restore(self, limit):
        """A request gave up because its input was longer than the context: the halvings it caused did not depend on
        too many requests together, so the limit goes back to where it was."""
        with self.cond:
            self.limit = max(self.limit, limit)
            self.cond.notify_all()

    def release(self, full=False):
        """full=True: this request found the context full. Returns True if it was alone (then the input really is
        longer than the context and trying again is no use)."""
        with self.cond:
            alone = self.active == 1
            self.active -= 1
            if full:
                if not alone:  # full with other requests running: too many together
                    self.limit, self.good = max(1, (self.active + 1) // 2), 0
            else:
                self.good += 1
                if self.good >= self.GROW_EVERY and self.limit < self.MAX:
                    self.limit, self.good = self.limit + 1, 0
            self.cond.notify_all()
            return alone


class LavoroVero:
    """The requests of the page and of the API that use the models (evaluations, Run, flows, measurements, shortenings),
    counted when they arrive: the automatic mode of the shorter prompt starts only when none has arrived for a while and
    stops as soon as one arrives, also in the cloud (the Throttles see only LM Studio). The program itself (calibration,
    automatic mode) does not go through here."""

    def __init__(self):
        self.in_corso = self.arrivate = 0
        self._lock = threading.Lock()

    @staticmethod
    def conta(method, path):
        return method == "POST" and (path in DECISION_PATHS or path in STREAM_PATHS or path == "/lmsnet/run")

    def entra(self, method, path):
        """True if the request counts (then at the end of the request it leaves)."""
        if not self.conta(method, path):
            return False
        with self._lock:
            self.in_corso += 1
            self.arrivate += 1
        return True

    def esce(self):
        with self._lock:
            self.in_corso = max(0, self.in_corso - 1)

    def stato(self):
        """(requests running, arrived since the start)."""
        with self._lock:
            return self.in_corso, self.arrivate


def lms_error_hint(message):
    """What to do about the LM Studio errors that depend on the loading settings. Its messages are always in English."""
    text = str(message)
    if "physical batch size" in text:
        return text + t(" — the model reads each input in one go and this one is longer than the physical batch: in the "
                        "program on the PC leave Physical batch empty (automatic) or raise it, then load the model again")
    if "Context size has been exceeded" in text:
        return text + t(" — context full: too many long requests together. Leave the context automatic or raise it, "
                        "or lower the parallel requests")
    if "exceeds the available context size" in text:
        return text + t(" — this text on its own is longer than the model's context: raise the context (Model settings) "
                        "or shorten the text")
    return text


def estimate_mib(size_bytes, settings, lms_estimate=None, kind="decision"):
    """GPU memory a model will use with these settings, when it has not yet been measured by loading it.
    Decision model: weights + 1 GB + compute buffer, which grows with the physical batch (calibrated on this PC: d1-3b
    measured 5.1 GB against 5.0 estimated, Cloudflare Clef 25.2 against 25.7; LM Studio's estimate gave 3.3 and 32.5).
    LLM: LM Studio's estimate, which for them also counts the KV cache of the context."""
    physical = str(settings.get("physical_batch") or "")
    buffer = lambda batch: 300 + 330 * batch / 2048  # noqa: E731 - MiB of the compute buffer for a physical batch
    compute = buffer(int(physical) if physical.isdigit() else 512)
    if kind == "llm" and lms_estimate:  # LM Studio's estimate already counts the default batch (512)
        return round(lms_estimate + max(0.0, compute - buffer(512)))
    return round((size_bytes or 0) / 2**20 + 1000 + compute)


def plan_report(entries, models, gpu, cfg, loaded_mib=0, contesto_pc=True):
    """GPU memory and parallel requests for a module or a flow.
    entries: [(model, "decision"/"llm", block that uses it)], with the models already resolved (no "default");
    models: {LM Studio model: {"loaded", "settings" (actual), "memory_mib", "source", "missing"}};
    gpu: (total, used, free) in MiB or None; loaded_mib: memory of the models loaded now (also by other flows), to know
    how much the other programs use. The "pc" entries (Timestral, Depth Anything) run inside the program: their memory
    comes from pc_modelli; contesto_pc: the program's CUDA context is not there yet (no PC model loaded) and must be
    counted once. Returns the report for the page, the terminal and the API ("warning": the note that needs attention)."""
    uses = {}
    for model, kind, where in entries:
        name = model or t("(default {kind})", kind=KIND_LABEL[kind])
        uses.setdefault(name, {"kind": kind, "where": []})["where"].append(where)
    rows = []
    for model, u in uses.items():
        if u["kind"] == "pc":  # in the program (PyTorch): no parallel requests, one at a time and fast
            info = models.get(model) or {}
            rows.append({"id": info.get("label") or model, "kind": "pc", "provider": "pc", "uses": u["where"],
                         "loaded": bool(info.get("loaded")), "missing": bool(info.get("missing")),
                         "allowed": bool(info.get("allowed")),
                         "context": None, "slots": None, "memory_mib": info.get("memory_mib"),
                         "memory_source": info.get("source"), "rate_per_minute": None, "max_rows": None,
                         "processo": bool(info.get("processo"))})
            continue
        parsed = parse_cloud_model(model, cfg)
        cloud = parsed is not None
        provider = parsed[0] if parsed else None
        info = {} if cloud else models.get(model) or {}
        parallel = str((info.get("settings") or {}).get("parallel") or "")
        slots = cloud_parallel(cfg, provider) if cloud else int(parallel) if parallel.isdigit() else None
        rows.append({"id": model, "kind": u["kind"], "provider": provider["id"] if cloud else "lmstudio", "uses": u["where"],
                     "loaded": cloud or bool(info.get("loaded")), "missing": bool(info.get("missing")),
                     "allowed": model_allowed(cfg, model),
                     "context": None if cloud else (info.get("settings") or {}).get("context"),
                     "slots": slots, "memory_mib": None if cloud else info.get("memory_mib"),
                     "memory_source": "cloud" if cloud else info.get("source"),
                     "rate_per_minute": provider["rate_per_minute"] if cloud else None,
                     "max_rows": max(1, slots // len(u["where"])) if slots else None})
    local = [r for r in rows if r["provider"] in ("lmstudio", "pc") and not r["missing"]]
    pc = [r for r in rows if r["provider"] == "pc" and not r["processo"]]   # inside the program
    a_parte = [r for r in rows if r["provider"] == "pc" and r["processo"]]   # TRIBE: one process per analysis
    contesto = gpu_pc.CONTESTO_CUDA_MIB if pc and contesto_pc and not any(r["loaded"] for r in pc) else 0
    needed = sum(r["memory_mib"] or 0 for r in local) + contesto
    limited = [r for r in rows if r["max_rows"]]
    worst = min(limited, key=lambda r: r["max_rows"]) if limited else None
    report = {"models": rows, "needed_mib": needed, "gpu": None, "fits": None, "notes": [], "warning": None,
              "max_rows": worst["max_rows"] if worst else None,
              "bottleneck": tn("{model}: {slots} parallel requests for {n} block",
                               "{model}: {slots} parallel requests for {n} blocks",
                               len(worst["uses"]), model=worst["id"], slots=worst["slots"]) if worst else None}
    notes = report["notes"]
    if pc:
        extra = t(", plus {mib} MiB of CUDA context the first time", mib=contesto) if contesto else ""
        notes.append(tn("{names} runs inside the program (PyTorch) on the GPU{extra}: loaded at first use, unloaded by "
                        "itself after 15 minutes without use and before an LM Studio model that would not fit.",
                        "{names} run inside the program (PyTorch) on the GPU{extra}: loaded at first use, unloaded by "
                        "themselves after 15 minutes without use and before an LM Studio model that would not fit.",
                        len(pc), names=", ".join(r["id"] for r in pc), extra=extra))
    if a_parte:
        notes.append(t("{names} runs in a separate process on the GPU only while it analyzes (its memory includes its CUDA "
                       "context): when the analysis ends the memory is free again.",
                       names=", ".join(r["id"] for r in a_parte)))
    for pid in dict.fromkeys(r["provider"] for r in rows if r["provider"] not in ("lmstudio", "pc")):
        prov = provider_by_id(cfg, pid) or {}
        label, rate = prov.get("label") or pid, prov.get("rate_per_minute")
        if rate:
            free = t(" (Free plan)") if pid == "inception" else ""
            limit = t("Their only limit is shared: {n} requests per minute{plan}; beyond it, {provider} answers 429 and the "
                      "program tries again by itself.", n=rate, plan=free, provider=label)
        else:
            limit = t("Their limit is the provider's; on a 429 the program tries again by itself.")
        notes.append(t("The {provider} models run through an API in the cloud: they use no GPU, CPU or RAM of this PC and "
                       "do not count in the memory above. {limit}", provider=label, limit=limit))
    # (one note per cloud provider in the plan: see the loop above)
    for r in rows:
        if r["missing"]:
            notes.append(t("{model} is not downloaded in LM Studio: download it from the LM Studio app on the PC.",
                           model=r["id"]))
        elif not r["allowed"]:
            notes.append(t("{model} is not among the allowed models{more}: {blocks} will give an error until you allow it on "
                           "the PC (HomeDecideck, Models tab > Allowed on the page).", model=r["id"],
                           blocks=", ".join(r["uses"]), more=t(" or is not installed") if r["provider"] == "pc" else ""))
    if not local:
        notes.append(t("No model to load on the PC: only models in the cloud.") if rows
                     else t("No model to load on the PC: the flow uses no models."))
        return report
    if not gpu:
        notes.append(t("GPU memory not readable (it needs an NVIDIA card): no way to say whether they fit together."))
        return report
    total, used, _free = gpu
    other = max(0, used - loaded_mib)          # memory used by other programs (screen, browser, games...)
    available = max(0, total - other - VRAM_MARGIN_MIB)
    report["gpu"] = {"total_mib": total, "used_mib": used, "other_mib": other, "available_mib": available}
    report["fits"] = needed <= available
    gb = lambda mib: lingua.number(f"{mib / 1024:.1f}") + " GB"  # noqa: E731
    if report["fits"]:
        notes.append(t("They all fit in the GPU together: {need} out of {free} available ({margin} to spare).",
                       need=gb(needed), free=gb(available), margin=gb(available - needed)))
    else:
        report["warning"] = t("They do not all fit together: {need} needed, {free} available. The program unloads and "
                              "reloads the models between one block and the next (first it waits for the running "
                              "evaluations): it works, but each change costs seconds and with several rows together it "
                              "becomes very slow. Lower the context or the parallel requests, remove a model or use one "
                              "in the cloud (Inception).", need=gb(needed), free=gb(available))
        notes.append(report["warning"])
    for r in local:
        if (r["memory_mib"] or 0) > available:
            notes.append(t("{model} alone ({memory}) does not fit in the GPU: LM Studio will put part of it on the "
                           "processor, much slower.", model=r["id"], memory=gb(r["memory_mib"])))
    return report


def resolve_settings(settings, auto):
    """Actual profile: the fields written by hand win, the empty ones take the automatic value. The automatic batches
    follow the actual context (evaluation batch = context, physical not beyond it)."""
    result = {k: v for k, v in (auto or {}).items()}
    result.update({k: str(v).strip() for k, v in (settings or {}).items() if _written(settings, k)})
    context = result.get("context", "")
    if context.isdigit():
        if not _written(settings, "eval_batch") and "eval_batch" in result:
            result["eval_batch"] = context
        batch = result.get("eval_batch", "")
        if not _written(settings, "physical_batch") and batch.isdigit() and result.get("physical_batch", "").isdigit():
            result["physical_batch"] = str(min(int(result["physical_batch"]), int(batch)))
    return result


def rest_load_body(key, settings, log):
    """Profile of a model -> body of POST /api/v1/models/load. Empty fields = LM Studio's defaults."""
    body = {"model": key, "echo_load_config": True}
    for field, name in (("context", "context_length"), ("parallel", "parallel"),
                        ("eval_batch", "eval_batch_size"), ("physical_batch", "physical_batch_size")):
        value = str(settings.get(field) or "").strip()
        if value.isdigit() and int(value) > 0:
            body[name] = int(value)
        elif value:
            log(t("{key} '{value}' not valid (it takes a whole number): using the default.", key=field, value=value))
    for field, name in (("flash_attention", "flash_attention"), ("kv_gpu", "offload_kv_cache_to_gpu")):
        flag = setting_flag(settings.get(field))
        if flag is not None:
            body[name] = flag
        elif str(settings.get(field) or "").strip():
            log(t("{key} '{value}' not valid (yes or no): using the default.", key=field, value=settings.get(field)))
    return body


def page_number(value, low, high, label):
    """Number written in the page: '' = default; otherwise a whole number between low and high (ValueError if not)."""
    if value in (None, ""):
        return ""
    try:
        number = int(str(value).strip())
    except ValueError:
        raise ValueError(t("{field}: it takes a whole number", field=label)) from None
    if not low <= number <= high:
        raise ValueError(t("{field}: from {low} to {high}", field=label, low=format_tokens(low), high=format_tokens(high)))
    return str(number)


def apply_profile(cfg, key, changes):
    """Changes some settings of a model in the configuration in use and returns the resulting profile.
    Empty value = removes the setting (LM Studio's default). A cloud model has only the parallel requests."""
    if parse_cloud_model(key, cfg):
        provider = parse_cloud_model(key, cfg)[0]
        value = int(changes.get("parallel") or INCEPTION_PARALLEL)
        if provider["id"] == "inception":
            cfg["inception_parallel"] = value
        else:  # the provider's parallel requests live in its entry in cloud_providers
            entry = _provider_raw_entry(cfg, provider["id"])  # list or map {id: {...}}
            if entry is not None:
                entry["parallel"] = value
        return {"parallel": str(value)}
    profiles = cfg.setdefault("model_settings", {})
    profile = dict(profiles.get(key) or {})
    for name, value in changes.items():
        if str(value or "").strip():
            profile[name] = str(value).strip()
        else:
            profile.pop(name, None)
    if profile:
        profiles[key] = profile
    else:
        profiles.pop(key, None)
    return profile


def load_config():
    cfg = {"port": 1234, "bind": BIND_ALL, "model": "", "llm_model": "",
           "model_settings": {}, "multi_model": True, "http_local": False, "webcam": False, "qr_password": True,
           "tunnel_provider": "auto", "ngrok_authtoken": "", "ngrok_domain": "", "zrok_token": "", "reset_on_close": True,
           "decision_engine": "lmstudio", "inception_api_key": "", "inception_model": INCEPTION_DEFAULT_MODEL,
           "inception_credit": INCEPTION_FREE_CREDIT, "inception_parallel": INCEPTION_PARALLEL,
           "e2e_password": secrets.token_urlsafe(12), "e2e_serve_page": True,
           "lan_page": True, "page_port": pagina_casa.LAN_PAGE_PORT,
           "e2e_salt": base64.b64encode(os.urandom(16)).decode(),
           # shorter prompt (accorcia): chosen LLM (empty = order of accorcia/llm.py), automatic mode for the decision
           # models of the PC, token budget of one run in the cloud, prices in $ per million input tokens
           "accorcia_llm": "", "prompt_auto": False, "accorcia_budget_token": accorcia.BUDGET_TOKEN,
           "accorcia_prezzi": dict(accorcia.PREZZI)}
    letti, note = configurazione.apri(CONFIG_FILE)  # damaged or busy: note["_problema"], and the file is not touched
    cfg.update(letti)
    # usage counter (Usage tab): only defaults, existing configurations do not change.
    # meter_sample_s: how many seconds between readings of the GPU's W; meter_image_tokens: flat number of
    # tokens per image when usage is missing; meter_chars_per_token: starting ratio
    # for the estimates (then calibrated per model); meter_keep_5m_days: retention of the 5-minute
    # buckets; meter_pc_extra_w/efficiency/factor: "whole PC" estimate = (GPU + fixed share)
    # / power supply efficiency * calibration factor from a measured outlet (extra 0 = off).
    for key, value in (("meter_enabled", True), ("meter_sample_s", 2), ("meter_image_tokens", 1000),
                       ("meter_chars_per_token", 4.0), ("meter_keep_5m_days", 90),
                       ("meter_pc_extra_w", 0), ("meter_pc_efficiency", 0.9), ("meter_pc_factor", 1.0)):
        cfg.setdefault(key, value)
    if not CONFIG_FILE.exists():  # new installation: nothing on the network until it is chosen
        cfg.update(bind=BIND_LOCAL, lan_page=False)
    cfg.pop("context", None)  # previous version: now the context is in the model's profile
    for old in ("api_key", "e2e_enabled", "unload_others"):  # previous versions: now the public access is always encrypted
        cfg.pop(old, None)
    if not cfg.get("auto_load_settings"):
        # from here on empty fields are automatic: away with the values written before, which were choices made by hand
        # without the automatic ones (only "Unload after" stays, which serves to free the GPU, not for speed)
        cleared = {}
        for key, profile in list((cfg.get("model_settings") or {}).items()):
            gone = {k: v for k, v in profile.items() if k != "ttl" and _written(profile, k)}
            kept = {k: v for k, v in profile.items() if k == "ttl" and _written(profile, k)}
            if gone:
                cleared[key] = gone
            if kept:
                cfg["model_settings"][key] = kept
            else:
                cfg["model_settings"].pop(key, None)
        cfg["auto_load_settings"] = True
        cfg["_auto_cleared"] = cleared  # only for the Activity: the fields that start with _ are not saved
    configurazione.collega(cfg, note)  # file not read: everything closed until it is corrected, not "everything allowed"
    return cfg


CONFIG_LOCK = threading.Lock()  # from the terminal the proxy threads save too (settings changed from the page)


def save_config(cfg, log):
    """Writes to config.json only the fields changed here (see configurazione.py). True if meanwhile another program
    has changed the allowed models: cfg has already taken them."""
    with CONFIG_LOCK:
        return configurazione.salva(CONFIG_FILE, cfg, log)


def check_config(cfg, log):
    """Like save_config but without writing: config.json changed from the terminal or by hand while the window is open."""
    with CONFIG_LOCK:
        return configurazione.controlla(CONFIG_FILE, cfg, log)


# ---------------------------------------------------------------- Inception: decision model in the cloud
def inception_key(cfg):
    """Inception's API key: the one written in the program, otherwise the INCEPTION_API_KEY variable."""

    return str(cfg.get("inception_api_key") or os.environ.get("INCEPTION_API_KEY") or "").strip()


# ---------------------------------------------------------------- cloud providers (registry)
# A cloud provider is an external API: its models are called "id/model" (e.g. inception/mercury-decide).
# Inception is the first provider, built from the legacy keys (inception_api_key, inception_model,
# inception_parallel): existing configurations and modules with inception/... work exactly as before. Other
# providers are declared in config.json, key "cloud_providers": [{"id", "label", "base_url", "api_key",
# "decision_model", "chat_models", "rate_per_minute", "parallel"}]. base_url includes the version
# (e.g. https://api.groq.com/openai/v1); the endpoints added are /chat/completions (OpenAI-compatible,
# for the LLM blocks) and /decisions (only if decision_model is declared: this is how the provider declares
# a compatible System One endpoint, same format as Inception; "systemone": false excludes it).
PROVIDER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def _int_o_none(value):
    """Positive whole number from the config, or None (empty/wrong = no limit)."""
    try:
        n = int(value or 0)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _provider_upstream(pid, value):
    """Name of the model to send to the provider: without the "id/" prefix, if the user wrote it."""
    text = str(value or "").strip()
    return text[len(pid) + 1:] if text.startswith(pid + "/") else text


def _normalize_provider(raw):
    """An entry of cfg["cloud_providers"] -> descriptor, or None if it is not valid (id/base_url missing)."""
    if not isinstance(raw, dict):
        return None
    pid = str(raw.get("id") or "").strip().lower()
    base = str(raw.get("base_url") or "").strip().rstrip("/")
    if not PROVIDER_ID_RE.match(pid) or pid == "lmstudio" or not base.startswith(("http://", "https://")):
        return None
    decision = _provider_upstream(pid, raw.get("decision_model")) or None
    chats, seen = [], set()
    for name in raw.get("chat_models") or []:
        upstream = _provider_upstream(pid, name)
        if upstream and upstream not in seen:
            seen.add(upstream)
            chats.append(upstream)
    try:
        rate = int(raw.get("rate_per_minute") or 0) or None
    except (TypeError, ValueError):
        rate = None
    return {"id": pid, "label": str(raw.get("label") or pid).strip() or pid, "base_url": base,
            "api_key": str(raw.get("api_key") or ""), "decision_model": decision,
            "systemone": bool(raw.get("systemone", True)), "chat_models": chats,
            "rate_per_minute": rate, "parallel": raw.get("parallel"),
            "context_limit": _int_o_none(raw.get("context_limit")),
            "enabled": raw.get("enabled", True) is not False, "legacy": False}


def _inception_provider(cfg):
    """Inception from the legacy keys: unchanged behavior for whoever declares no provider."""
    cfg = cfg or {}
    return {"id": "inception", "label": "Inception", "base_url": INCEPTION_API + "/v1",
            "api_key": str(cfg.get("inception_api_key") or ""),
            "decision_model": str(cfg.get("inception_model") or "").strip() or INCEPTION_DEFAULT_MODEL,
            "systemone": True, "chat_models": list(INCEPTION_CHAT_MODELS),
            "rate_per_minute": INCEPTION_RATE_PER_MINUTE, "parallel": cfg.get("inception_parallel"),
            "context_limit": _int_o_none(cfg.get("inception_context_limit")), "enabled": True,
            "legacy": True}


CONTESI = contesi.Contesi()  # the downloaded models that have the same name as those of a provider


def _provider_items(cfg):
    """The entries of cfg["cloud_providers"] as a list, each with its id: also from the object form {id: {...}}."""
    raw = (cfg or {}).get("cloud_providers")
    if isinstance(raw, dict):
        return [{"id": pid, **v} if isinstance(v, dict) else v for pid, v in raw.items()]
    return list(raw) if isinstance(raw, list) else []


def cloud_providers(cfg):
    """All the cloud providers: Inception (from the existing keys) plus the valid ones of cfg["cloud_providers"]
    (list of objects, or object {id: {...}}). Duplicate ids or entries that are not valid are discarded."""
    cfg = cfg or {}
    providers, seen = [_inception_provider(cfg)], {"inception"}
    for item in _provider_items(cfg):
        provider = _normalize_provider(item)
        if provider and provider["enabled"] and provider["id"] not in seen:
            seen.add(provider["id"])
            providers.append(provider)
    return providers


def _provider_raw_entry(cfg, pid):
    """Raw (mutable) entry of the provider in cfg["cloud_providers"], both list of objects and map
    {id: {...}}: that is where the GUI and the page write the key and the parallel requests. None if not declared."""
    raw = (cfg or {}).get("cloud_providers")
    if isinstance(raw, dict):
        for key, value in raw.items():
            if isinstance(value, dict) and str(value.get("id") or key).strip().lower() == pid:
                return value
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and str(item.get("id") or "").strip().lower() == pid:
                return item
    return None


def provider_by_id(cfg, pid):
    return next((p for p in cloud_providers(cfg) if p["id"] == pid), None)


def cloud_provider_presets():
    """Known providers with the starting values of the free/entry plans (requests/min and parallel requests):
    they are indicative and can be changed in the Cloud tab; the source is the public documentation of the plans
    (Inception: docs.inceptionlabs.ai/get-started/rate-limits, Free 1000/min; OpenRouter: free models
    20/min; Groq/OpenAI: orders of magnitude of the entry plans). The ids are not names of LM Studio publishers
    (openai/gpt-oss-20b, deepseek/...): see contesi.py."""
    return [
        {"id": "inception", "label": "Inception", "base_url": INCEPTION_API + "/v1",
         "rate_per_minute": INCEPTION_RATE_PER_MINUTE, "parallel": INCEPTION_PARALLEL},
        {"id": "openai-api", "label": "OpenAI", "base_url": "https://api.openai.com/v1",
         "rate_per_minute": 500, "parallel": 8},
        {"id": "claude", "label": "Claude (Anthropic)", "base_url": "https://api.anthropic.com/v1",
         "rate_per_minute": 50, "parallel": 4},
        {"id": "openrouter", "label": "OpenRouter", "base_url": "https://openrouter.ai/api/v1",
         "rate_per_minute": 20, "parallel": 4},
        {"id": "groq", "label": "Groq", "base_url": "https://api.groq.com/openai/v1",
         "rate_per_minute": 30, "parallel": 4},
        {"id": "mistral", "label": "Mistral", "base_url": "https://api.mistral.ai/v1",
         "rate_per_minute": None, "parallel": 4},
        {"id": "deepseek-api", "label": "DeepSeek", "base_url": "https://api.deepseek.com/v1",
         "rate_per_minute": None, "parallel": 4},
    ]


def clean_cloud_provider_form(values):
    """Data of the 'add provider' form of the Cloud tab -> entry for cfg["cloud_providers"].
    Raises a readable ValueError; does not touch the configuration."""
    v = values or {}
    pid = str(v.get("id") or "").strip().lower()
    if not PROVIDER_ID_RE.match(pid):
        raise ValueError(t("provider id: lowercase letters, numbers, - and _ (e.g. openrouter)"))
    if pid in ("lmstudio", "inception"):
        raise ValueError(t('"{id}" already exists: Inception is set in its own section, LM Studio is the PC', id=pid))
    base = str(v.get("base_url") or "").strip().rstrip("/")
    if not base.startswith(("https://", "http://")):
        raise ValueError(t("API address: it must start with https:// (e.g. https://api.openai.com/v1)"))

    def numero(campo, nome, massimo):
        text = str(v.get(campo) or "").strip()
        if not text:
            return None
        try:
            n = int(text)
        except ValueError:
            raise ValueError(t("{field}: write a whole number or leave it empty", field=nome)) from None
        if not 1 <= n <= massimo:
            raise ValueError(t("{field}: from {low} to {high}", field=nome, low=1, high=massimo))
        return n

    chats = [name.strip() for name in str(v.get("chat_models") or "").replace(";", ",").split(",") if name.strip()]
    return {"id": pid, "label": str(v.get("label") or pid).strip() or pid, "base_url": base,
            "api_key": str(v.get("api_key") or "").strip(),
            "decision_model": str(v.get("decision_model") or "").strip() or None,
            "chat_models": chats,
            "parallel": numero("parallel", t("parallel requests##field"), INCEPTION_PARALLEL_MAX),
            "rate_per_minute": numero("rate_per_minute", t("requests per minute"), 100000),
            "context_limit": numero("context_limit", t("context limit"), 10000000),
            "enabled": v.get("enabled", True) is not False}


_CLOUD_GATES = {}
_CLOUD_GATES_LOCK = threading.Lock()
CLOUD_GATE_MAX = 256
CLOUD_RETE = cloud_rete.Connessioni()  # connections kept open to all the cloud APIs


def cloud_gate(cfg):
    """Optional ceiling on the cloud calls running together, adding up all the APIs (cfg cloud_insieme_max, 1-256): beyond
    it, the requests wait for their turn. Empty = no ceiling beyond the one of each provider, which adapts by itself
    to the 429s (cloud_rete.Limite). It takes the place of cloud_max_concurrent (always 4), which held Inception back:
    with 50 declared parallel requests only 4 started (10 calls from one question: 14.5 s instead of 6)."""
    n = _int_o_none((cfg or {}).get("cloud_insieme_max"))
    if not n:
        return None
    n = min(n, CLOUD_GATE_MAX)
    with _CLOUD_GATES_LOCK:
        return _CLOUD_GATES.setdefault(n, threading.BoundedSemaphore(n))


def cloud_limit(cfg, provider):
    """The adaptive limit of the parallel requests to the provider: it starts from its parallel requests."""
    return cloud_rete.limite(provider["id"], cloud_parallel(cfg, provider), provider.get("rate_per_minute"))


def cloud_send(cfg, provider, method, url, data, headers, timeout, on_retry, model=None):
    """The request to the provider over the network kept open, within its limits: (status, JSON). What is not an answer
    (redirect to another address, HTML page, {"error"} inside a 200) comes out as an error: it would become an empty text."""
    status, raw, testa = cloud_rete.invia(CLOUD_RETE, cloud_limit(cfg, provider), method, url, data, headers, timeout,
                                          on_retry, cancello=cloud_gate(cfg), chi=model)
    if 300 <= status < 400:
        return 502, {"error": t("the provider redirects to {address}: correct the API address",
                                address=testa.get("location") or t("another address"))}
    try:
        result = json.loads(raw)
    except ValueError:
        if status >= 400:
            return status, {"error": raw[:300].decode("utf-8", "replace")}
        return 502, {"error": t("the answer is not JSON ({kind}): check the API address",
                                kind=testa.get("content-type") or t("empty##answer"))}
    err = result.get("error") if isinstance(result, dict) else None
    if status < 400 and err and not (result.get("choices") or result.get("answers")):
        code = err.get("code") if isinstance(err, dict) else None
        return code if isinstance(code, int) and 400 <= code < 600 else 502, result
    return status, result


def provider_env_names(pid):
    """The environment variables where the key of a provider is looked for."""
    names = [pid.upper().replace("-", "_") + "_API_KEY"]
    if pid.endswith("-api"):
        names.append(pid[:-4].upper().replace("-", "_") + "_API_KEY")  # openai-api: the usual name, OPENAI_API_KEY
    if pid == "claude":
        names.append("ANTHROPIC_API_KEY")  # standard name of the Anthropic key
    return names


def provider_key(cfg, provider):
    """API key of the provider: "api_key" in the config (for Inception: inception_api_key), otherwise the
    environment variable <ID>_API_KEY (e.g. ACME_API_KEY, INCEPTION_API_KEY). Never shown in lists or logs."""
    p = provider if isinstance(provider, dict) else provider_by_id(cfg, provider)
    if not p:
        return ""
    key = str(p.get("api_key") or "").strip()
    if key:
        return key
    names = provider_env_names(p["id"])
    return next((str(os.environ.get(name) or "").strip() for name in names
                 if str(os.environ.get(name) or "").strip()), "")


def parse_cloud_model(model, cfg):
    """"provider/model" -> (descriptor, name to send to the provider), or None if it is not a cloud model.
    It is cut only at the first "/": the upstream name can contain others (e.g. openrouter/anthropic/claude...).
    It is cloud only if the prefix is the id of a declared provider: "google/gemma..." stays a local model, and so does
    a model downloaded in LM Studio whose publisher is called like a provider (contesi.py)."""
    if not isinstance(model, str) or "/" not in model:
        return None
    pid, upstream = model.split("/", 1)
    if not upstream:
        return None
    provider = provider_by_id(cfg, pid)
    return (provider, upstream) if provider and not CONTESI.locale(cfg, model) else None


def is_cloud(model, cfg=None):
    """True if the model goes to a cloud provider. Without cfg it recognizes only Inception (like is_inception)."""
    return is_inception(model) if cfg is None else parse_cloud_model(model, cfg) is not None


def decision_capable(provider):
    """The provider can do DECISION: it has declared a decision_model with a compatible System One endpoint."""
    return bool(provider and provider.get("decision_model") and provider.get("systemone", True))


def provider_decision_id(cfg, provider):
    p = provider if isinstance(provider, dict) else provider_by_id(cfg, provider)
    return f"{p['id']}/{p['decision_model']}" if decision_capable(p) else None


def decision_engines(cfg):
    """Possible values of decision_engine: LM Studio or the id of a provider that can make decisions."""
    return ("lmstudio",) + tuple(p["id"] for p in cloud_providers(cfg) if decision_capable(p))


def cloud_parallel(cfg, provider):
    """Parallel requests to the provider suggested to the page (1-64, default 8, like Inception)."""
    p = provider if isinstance(provider, dict) else provider_by_id(cfg, provider)
    try:
        return min(max(int((p or {}).get("parallel") or INCEPTION_PARALLEL), 1), INCEPTION_PARALLEL_MAX)
    except (TypeError, ValueError):
        return INCEPTION_PARALLEL


def provider_models_entries(cfg, provider):
    """The provider's models in the format of LM Studio's /api/v1/models: the decision model (if the provider
    can make decisions) as type decision, the chat_models as type llm for the LLM blocks of the flows."""
    p = provider if isinstance(provider, dict) else provider_by_id(cfg, provider)
    if not p:
        return []
    parallel = cloud_parallel(cfg, p)
    entries = []
    if decision_capable(p):
        model = provider_decision_id(cfg, p)
        entries.append({"type": "decision", "key": model,
                        "display_name": f"{p['label']} {p['decision_model']} (cloud)",
                        "decision_type": p["id"], "provider": p["id"], "has_vision_adapter": True,
                        "loaded_instances": [{"id": model, "config": {"parallel": parallel}}]})
    entries += [{"type": "llm", "key": f"{p['id']}/{m}", "display_name": f"{p['label']} {m} (cloud)",
                 "provider": p["id"],
                 "loaded_instances": [{"id": f"{p['id']}/{m}", "config": {"parallel": parallel}}]}
                for m in p["chat_models"]]
    return entries


def cloud_models_entries(cfg):
    """Entries of /api/v1/models of all the providers with a key (without a key a provider does not appear)."""
    return [entry for p in cloud_providers(cfg) if provider_key(cfg, p)
            for entry in provider_models_entries(cfg, p) if not CONTESI.locale(cfg, entry["key"])]


def provider_dropdown_entries(cfg, provider):
    """The provider's models in the format of `lms ls` (modelKey/displayName/type), for the Models dropdown."""
    p = provider if isinstance(provider, dict) else provider_by_id(cfg, provider)
    if not p:
        return []
    entries = []
    if decision_capable(p):
        entries.append({"modelKey": provider_decision_id(cfg, p),
                        "displayName": f"{p['label']} {p['decision_model']} (cloud)", "type": "decision",
                        "decisionType": p["id"], "provider": p["id"],
                        "rate_per_minute": p["rate_per_minute"], "provider_label": p["label"]})
    entries += [{"modelKey": f"{p['id']}/{m}", "displayName": f"{p['label']} {m} (cloud)", "type": "llm",
                 "provider": p["id"], "rate_per_minute": p["rate_per_minute"], "provider_label": p["label"]}
                for m in p["chat_models"]]
    return entries


def cloud_dropdown_entries(cfg):
    """Entries of the Models dropdown of all the providers with a key (without a key they do not appear)."""
    return [entry for p in cloud_providers(cfg) if provider_key(cfg, p)
            for entry in provider_dropdown_entries(cfg, p) if not CONTESI.locale(cfg, entry["modelKey"])]


def is_inception(model):
    return isinstance(model, str) and model.startswith(INCEPTION_PREFIX) and len(model) > len(INCEPTION_PREFIX)


def inception_model_id(cfg):
    return INCEPTION_PREFIX + (str(cfg.get("inception_model") or "").strip() or INCEPTION_DEFAULT_MODEL)


def model_allowed(cfg, model):
    """Can the page and the API use this model? allowed_models None = all of them (also those downloaded later);
    otherwise only those in the list, which is chosen in the program (Models > Allowed on the page). A model that
    LM Studio has renamed stays allowed; another version with the same name does not (nomi_modelli)."""
    if cfg.get("_problema"):  # config.json not read: what was allowed is not known, so nothing is
        return False
    allowed = cfg.get("allowed_models")
    if allowed is None or model in allowed or any(nomi_modelli.stesso(cfg, model, a) for a in allowed):
        return True
    # the LLM of Create module ("crea_modulo_llm", default flint): chosen on the PC
    if model and nomi_modelli.stesso(cfg, model, crea_llm(cfg)):
        return True
    # Active cloud provider as default engine (key + decision_engine): its decision model
    # can be selected in the page's modules even if it is not ticked in Allowed on the page.
    engine = provider_by_id(cfg, cfg.get("decision_engine")) if model else None
    return bool(engine and provider_key(cfg, engine) and model == provider_decision_id(cfg, engine))


def crea_llm(cfg):
    """The local LLM of "Create module with the LLM": crea_modulo_llm in the config, otherwise flint."""
    return str((cfg or {}).get("crea_modulo_llm") or crea_modulo.LLM_PREDEFINITO)  # it: config key


# ---------------------------------------------------------------- Timestral: time series forecasts in the flows
TIMESTRAL_KEY = "timestral"                 # in Allowed on the page (allowed_models), like a model
TIMESTRAL_DIR = cartelle_modelli.cartella("timestral", APP_DIR)  # models/timeseries_forecasting/TIMESTRAL (config.json
#                                             + model.safetensors, Timestral-209M); in the config "timestral_cartella"
TIMESTRAL = timestral_modello.Modello(TIMESTRAL_DIR)  # one for the whole program: E2EProxy sets the folder and the log


def timestral_cartella(cfg):
    return str((cfg or {}).get("timestral_cartella") or TIMESTRAL_DIR)  # it: config key


def timestral_stato(cfg):
    """(True, "") if the Forecast block can be used: allowed on the page and model installed; otherwise the
    reason, for whoever uses the page."""
    if not model_allowed(cfg or {}, TIMESTRAL_KEY):
        return False, t("Timestral is not allowed: on the PC, in HomeDecideck, Models tab > Allowed on the page "
                        "(Time series forecasts)")
    return TIMESTRAL.disponibile()


# ---------------------------------------------------------------- Depth of photos (Depth Anything V2) and saved photos
PROFONDITA_KEY = "profondita"               # in Allowed on the page (allowed_models), like a model
DEPTH_DIR = cartelle_modelli.cartella("profondita", APP_DIR)  # models/depth_estimation/DEPTH: interni/ and esterni/
#                                             (Depth Anything V2 Metric Large); in the config "depth_cartella"
ASSETS_DIR = APP_DIR / "assets"             # files the blocks read by name (Video, Depth); photos saved in foto/
TOOLS["video"].configura(lambda: ASSETS_DIR)  # read at each use: the tests change it
PROFONDITA = profondita_modello.Modelli(DEPTH_DIR)  # one for the whole program: E2EProxy sets the folder and the log


def depth_cartella(cfg):
    return str((cfg or {}).get("depth_cartella") or DEPTH_DIR)  # it: config key


def pc_modelli(cfg):
    """The models that run on the PC, for the GPU plan: {"pc:timestral", "pc:profondita/<scena>", "pc:tribe":
    {"loaded", "memory_mib", "source" ("misurata" | "stima"), "allowed", "label", ...}} (from the MODELLI_PC registry)."""
    return modelli_pc.pc_modelli(MODELLI_PC, cfg)


def pc_libera(motivo, log=lambda t: None):
    """Unloads the models that run inside the program (they load again by themselves at the next use, in a few seconds)."""
    return modelli_pc.pc_libera(MODELLI_PC, motivo, log)


def _posto_gpu(nome, stato, stima, log, memoria=None, consiglio=None):
    """Room on the GPU before a job of a separate process, which may already be running: it counts what the process needs
    beyond what it already holds. When off, it first unloads the program's models (they load again by themselves); when on,
    only if there is no room, so two blocks that alternate do not unload each other. It does not touch LM Studio's models:
    if there is no room, a clear error says what to do."""
    leggi, serve = memoria or gpu_memory, stima - (stato.get("ferma_mib") or 0) + VRAM_MARGIN_MIB  # it: state key
    if stato.get("acceso"):  # it: state key
        gpu = leggi()
        if not gpu or gpu[2] >= serve:
            return
    scaricati = pc_libera(t("{name} needs room", name=nome), log)
    gpu = leggi()
    for _ in range(5 if scaricati else 0):  # the memory is freed with a moment's delay
        if not gpu or gpu[2] >= serve:
            break
        time.sleep(0.4)
        gpu = leggi()
    if gpu and gpu[2] < serve:
        need, free = f"{serve / 1024:.0f}", f"{gpu[2] / 1024:.1f}"
        raise ValueError(t("{name}: it needs about {need} GB free on the GPU, there are {free}: unload some LM Studio model "
                           "(Models tab of the program){advice}", name=nome, need=need, free=free,
                           advice=t(" and try again") if consiglio is None else consiglio))


def _timestral_piano(cfg):
    st = TIMESTRAL.stato()
    mib = st.get("memoria_mib")
    return {"pc:timestral": {"loaded": st["caricato"], "memory_mib": mib or gpu_pc.STIME_MIB["timestral"],  # it: state key
                             "source": "misurata" if mib else "stima",  # it: read by the page
                             "allowed": timestral_stato(cfg)[0],
                             "missing": not TIMESTRAL.disponibile()[0], "label": t("Timestral (Forecast)")}}


def _timestral_pagina(cfg):
    ok, motivo = timestral_stato(cfg)
    st = TIMESTRAL.stato()
    return {"consentito": ok, "motivo": motivo, "caricato": st["caricato"], "dispositivo": st["dispositivo"]}  # it: page keys


def _timestral_configura(get_config, log):
    TIMESTRAL.cartella, TIMESTRAL.log = (lambda: timestral_cartella(get_config())), log
    timestral_blocco.configura(lambda: timestral_stato(get_config()), TIMESTRAL.prevedi)


def profondita_stato(cfg, scena="interni"):
    """(True, "") if the Depth block can be used with that scene: allowed on the page and model installed."""
    if not model_allowed(cfg or {}, PROFONDITA_KEY):
        return False, t("the depth of photos is not allowed: on the PC, in HomeDecideck, Models tab > Allowed on the page "
                        "(Depth of photos)")
    return PROFONDITA.disponibile(scena)


def _profondita_pronta(cfg):
    """(True, "") if at least one scene is ready; otherwise the reason of the interni scene."""
    return next(((True, "") for s in profondita_blocco.SCENE if profondita_stato(cfg, s)[0]),
                profondita_stato(cfg, "interni"))


def _profondita_piano(cfg):
    p = PROFONDITA.stato()
    out = {}
    for scena in profondita_blocco.SCENE:
        mib = (p.get("memoria_mib") or {}).get(scena)
        out[f"pc:profondita/{scena}"] = {"loaded": scena in p["caricati"],
                                         "memory_mib": mib or gpu_pc.STIME_MIB[f"profondita/{scena}"],
                                         "source": "misurata" if mib else "stima",  # it: read by the page
                                         "allowed": profondita_stato(cfg, scena)[0],
                                         "missing": not PROFONDITA.disponibile(scena)[0],
                                         "label": t("Depth Anything {scene} (Depth)", scene=lingua.port(scena))}
    return out


def _profondita_pagina(cfg):
    scene = {s: profondita_stato(cfg, s) for s in profondita_blocco.SCENE}
    pronte = [s for s, (si, _) in scene.items() if si]
    prof = PROFONDITA.stato()
    return {"consentito": bool(pronte), "scene": pronte, "motivo": "" if pronte else scene["interni"][1],
            "caricati": prof["caricati"], "dispositivo": prof["dispositivo"]}


def _profondita_configura(get_config, log):
    # the models from the DEPTH folder, the photos by name from assets, the saved files in risultati
    PROFONDITA.cartella, PROFONDITA.log = (lambda: depth_cartella(get_config())), log
    profondita_blocco.configura(lambda scena="interni": profondita_stato(get_config(), scena), PROFONDITA.stima,
                                lambda: ASSETS_DIR, lambda: OUTPUTS_DIR / "profondita")


# ---------------------------------------------------------------- TRIBE v2: brain activity from video, audio, photos
TRIBE_KEY = "tribe"                         # in Allowed on the page (allowed_models), like a model
TRIBE_DIR = cartelle_modelli.cartella("tribe", APP_DIR)  # models/brain_encoding/TRIBEV2: best.ckpt, config.yaml, _code,
#                                             tribe_singolo, atlas, its own Python 3.12 (.venv); in the config "tribe_cartella"
TRIBE = tribe_modello.Modello(TRIBE_DIR)    # one for the whole program: E2EProxy sets the folder and the log


def tribe_cartella(cfg):
    return str((cfg or {}).get("tribe_cartella") or TRIBE_DIR)  # it: config key


def tribe_stato(cfg):
    """(True, "") if the Brain activity block can be used: allowed on the page and model installed."""
    if not model_allowed(cfg or {}, TRIBE_KEY):
        return False, t("TRIBE is not allowed: on the PC, in HomeDecideck, Models tab > Allowed on the page "
                        "(Brain activity)")
    return TRIBE.disponibile()


def tribe_spazio_gpu(log=lambda t: None, memoria=None):
    """Before a TRIBE analysis: unloads Timestral and Depth if they are in memory in the program (they load again by
    themselves), then checks that there is room for TRIBE on the GPU (measured or estimated). It does not unload LM
    Studio's models: if there is no room, a clear error says what to do."""
    pc_libera(t("{name} needs room", name="TRIBE"), log)
    gpu = (memoria or gpu_memory)()
    serve = (TRIBE.stato()["memoria_mib"] or gpu_pc.STIME_MIB["tribe"]) + VRAM_MARGIN_MIB
    if gpu and gpu[2] < serve:
        need, free = f"{serve / 1024:.0f}", f"{gpu[2] / 1024:.1f}"
        raise ValueError(t("{name}: it needs about {need} GB free on the GPU, there are {free}: unload some LM Studio model "
                           "(Models tab of the program){advice}", name="TRIBE", need=need, free=free,
                           advice=t(" and try again")))


def _tribe_piano(cfg):
    tr = TRIBE.stato()  # a separate process that lives as long as an analysis: "in memory" only while it analyzes
    return {"pc:tribe": {"loaded": tr["in_corso"], "memory_mib": tr["memoria_mib"] or gpu_pc.STIME_MIB["tribe"],
                         "source": "misurata" if tr["memoria_mib"] else "stima",  # it: read by the page
                         "allowed": tribe_stato(cfg)[0], "missing": not TRIBE.disponibile()[0],
                         "label": t("TRIBE v2 (Brain activity)"), "processo": True}}


def _tribe_pagina(cfg):
    ok, motivo = tribe_stato(cfg)
    tr = TRIBE.stato()
    return {"consentito": ok, "motivo": motivo, "in_corso": tr["in_corso"], "memoria_mib": tr["memoria_mib"]}


def _tribe_configura(get_config, log):
    # TRIBE v2 in a separate process, files from assets, CSV and JSON in risultati/tribe, room on the GPU before starting
    TRIBE.cartella, TRIBE.log = (lambda: tribe_cartella(get_config())), log
    TRIBE.prima = lambda: tribe_spazio_gpu(log)
    tribe_blocco.configura(lambda: tribe_stato(get_config()), TRIBE.analizza, lambda: ASSETS_DIR,
                           lambda: OUTPUTS_DIR / "tribe")


# ---------------------------------------------------------------- Speech: Voxtral Realtime, text from the microphone
VOCE_KEY = "voce"                           # in Allowed on the page (allowed_models), like a model
VOCE_DIR = cartelle_modelli.cartella("voce", APP_DIR)  # models/automatic_speech_recognition/VOXTRAL_REALTIME; in the config
#                                             "voce_cartella"
VOCE = voce_modello.Modello(VOCE_DIR)       # one for the whole program: E2EProxy sets the folder and the log
SESSIONI_VOCE = voce_sessioni.Sessioni(lambda on_testo: VOCE.flusso(on_testo, attesa=10))  # microphones of the page


def voce_cartella(cfg):
    return str((cfg or {}).get("voce_cartella") or VOCE_DIR)  # it: config key


def voce_stato(cfg):
    """(True, "") if the Speech block can be used: allowed on the page and model installed."""
    if not model_allowed(cfg or {}, VOCE_KEY):
        return False, t("speech is not allowed: on the PC, in HomeDecideck, Models tab > Allowed on the page "
                        "(Speech recognition)")
    return VOCE.disponibile()


def voce_spazio_gpu(log=lambda t: None, memoria=None):
    """Before loading Voxtral on the GPU: if there is not enough room it unloads the program's other models. If that is
    still not enough it writes it in the log and tries anyway: Windows moves to RAM the memory of idle programs (an LM
    Studio model nobody uses), so it often works, at most the speech falls behind."""
    if gpu_pc.allocata() is None:  # no CUDA for the program: it runs on the CPU
        return
    stima = VOCE.stato()["memoria_mib"] or gpu_pc.STIME_MIB["voce"]
    try:
        # measured: without the margin
        _posto_gpu(t("Speech"), {"acceso": True}, stima - VRAM_MARGIN_MIB, log, memoria)  # it: state key
    except ValueError as exc:
        log(t("{error} (if the speech falls behind)", error=exc))


def _voce_piano(cfg):
    st = VOCE.stato()
    mib = st.get("memoria_mib")
    return {"pc:voce": {"loaded": st["caricato"], "memory_mib": mib or gpu_pc.STIME_MIB["voce"],  # it: state key
                        "source": "misurata" if mib else "stima", "allowed": voce_stato(cfg)[0],  # it: read by the page
                        "missing": not VOCE.disponibile()[0], "label": t("Voxtral Realtime (Speech)")}}


def _voce_pagina(cfg):
    ok, motivo = voce_stato(cfg)
    st = VOCE.stato()
    return {"consentito": ok, "motivo": motivo, "caricato": st["caricato"], "in_uso": st["in_uso"]}  # it: page keys


def _voce_configura(get_config, log):
    VOCE.cartella, VOCE.log = (lambda: voce_cartella(get_config())), log
    VOCE.prima = lambda: voce_spazio_gpu(log)
    voce_blocco.configura(lambda: voce_stato(get_config()), VOCE.trascrivi, SESSIONI_VOCE.get, lambda: ASSETS_DIR)
    chiamata_blocco.configura(lambda: voce_stato(get_config()), SESSIONI_VOCE.get)


# ---------------------------------------------------------------- Vision: Mask, Detect, Classify (in the program)
VISIONE_KEY = "visione"                     # a single permission for the three blocks (Allowed on the page)
VISION_NAMES = {"maschera": N_("Mask"), "rileva": N_("Detect"), "classifica": N_("Classify")}  # shown in the GPU plan
MASCHERE = maschera_modello.Maschere(cartelle_modelli.cartella("maschera", APP_DIR))
RILEVATORI = rileva_modello.Rilevatori(cartelle_modelli.cartella("rileva", APP_DIR))
CLASSIFICATORI = classifica_modello.Classificatori(cartelle_modelli.cartella("classifica", APP_DIR))
GESTORI_VISIONE = {"maschera": MASCHERE, "rileva": RILEVATORI, "classifica": CLASSIFICATORI}


def visione_stato(cfg, gestore=None, variante=None):
    """(True, "") if vision is allowed and (with gestore and variante) that model is there."""
    if not model_allowed(cfg or {}, VISIONE_KEY):
        return False, t("vision is not allowed: on the PC, in HomeDecideck, Models tab > Allowed on the page (Vision)")
    if gestore is None:
        if any(g.presenti() for g in GESTORI_VISIONE.values()):
            return True, ""
        return False, t("Vision: no model installed (models/image_segmentation, zero_shot_*)")
    return GESTORI_VISIONE[gestore].disponibile(variante)


def _visione_piano(cfg):
    out = {}
    for nome, g in GESTORI_VISIONE.items():
        st = g.stato()
        for variante in g.varianti:
            mib = (st.get("memoria_mib") or {}).get(variante)
            out[f"pc:{nome}/{variante}"] = {"loaded": variante in st["caricati"],
                                            "memory_mib": mib or gpu_pc.STIME_MIB[f"{nome}/{variante}"],
                                            "source": "misurata" if mib else "stima",  # it: read by the page
                                            "allowed": visione_stato(cfg, nome, variante)[0],
                                            "missing": not g.disponibile(variante)[0],
                                            "label": f"{t(VISION_NAMES[nome])} {lingua.port(variante).replace('_', ' ')}"}
    return out


def _visione_pagina(cfg):
    ok, motivo = visione_stato(cfg)
    return {"consentito": ok, "motivo": motivo, **{nome: g.presenti() for nome, g in GESTORI_VISIONE.items()}}


def _visione_cartella(cfg):
    """The folder that makes the choice appear in Allowed on the page: the first of the three models that is there."""
    cartelle = [cartelle_modelli.cartella(k, APP_DIR) for k in GESTORI_VISIONE]
    return str(next((c for c in cartelle if Path(c).is_dir()), cartelle[0]))


def _visione_configura(get_config, log):
    for g in GESTORI_VISIONE.values():
        g.log = log
    maschera_blocco.configura(lambda v="birefnet": visione_stato(get_config(), "maschera", v), MASCHERE.maschera,
                              lambda: ASSETS_DIR, lambda: OUTPUTS_DIR / "maschera")
    rileva_blocco.configura(lambda v="veloce": visione_stato(get_config(), "rileva", v), RILEVATORI.rileva,
                            lambda: ASSETS_DIR)
    classifica_blocco.configura(lambda v="siglip2_base": visione_stato(get_config(), "classifica", v),
                                CLASSIFICATORI.punteggi, lambda: ASSETS_DIR)


# ---------------------------------------------------------------- Text to 3D: TRELLIS-text in a separate process
TESTO3D_KEY = "testo3d"                     # it: in Allowed on the page (allowed_models), like a model
# models/text_to_3d/TRELLIS: _code, weights, .venv; in the config "testo3d_cartella"
TESTO3D_DIR = cartelle_modelli.cartella("testo3d", APP_DIR)  # it: stored value
TESTO3D = testo3d_modello.Modello(TESTO3D_DIR)  # one for the whole program: E2EProxy sets folder, log and room on the GPU


def testo3d_cartella(cfg):
    return str((cfg or {}).get("testo3d_cartella") or TESTO3D_DIR)  # it: config key


def testo3d_stato(cfg):
    if not model_allowed(cfg or {}, TESTO3D_KEY):
        return False, t("Text to 3D is not allowed: on the PC, in HomeDecideck, Models tab > Allowed on the page "
                        "(Text to 3D)")
    return TESTO3D.disponibile()


def testo3d_spazio_gpu(log=lambda t: None, memoria=None):
    """Before each object: TRELLIS holds ~7 GB when on, ~15 at its peak (see _posto_gpu)."""
    _posto_gpu(t("Text to 3D"), TESTO3D.stato(), gpu_pc.STIME_MIB["testo3d"], log, memoria)  # it: stored value


def _memoria_processo(st, stima):
    """For the plan, a separate process: memory_mib how much it needs to work, adesso_mib how much it takes right now
    (when on but idle it holds less, or almost nothing)."""
    picco = max(st["memoria_mib"] or 0, stima)
    return {"loaded": st["acceso"], "memory_mib": picco,  # it: state keys
            "adesso_mib": picco if st["in_corso"] else st["ferma_mib"]}  # it: state keys


def _testo3d_piano(cfg):
    st = TESTO3D.stato()
    return {"pc:testo3d": {**_memoria_processo(st, gpu_pc.STIME_MIB["testo3d"]),  # it: stored value
                           "source": "stima", "allowed": testo3d_stato(cfg)[0], "missing": not TESTO3D.disponibile()[0],
                           "label": t("TRELLIS-text (Text to 3D)"), "processo": True}}


def _testo3d_pagina(cfg):
    ok, motivo = testo3d_stato(cfg)
    st = TESTO3D.stato()
    return {"consentito": ok, "motivo": motivo, "acceso": st["acceso"], "in_corso": st["in_corso"]}  # it: page keys


def _testo3d_configura(get_config, log):
    TESTO3D.cartella, TESTO3D.log = (lambda: testo3d_cartella(get_config())), log
    TESTO3D.prima = lambda: testo3d_spazio_gpu(log)
    testo3d_blocco.configura(lambda: testo3d_stato(get_config()), TESTO3D.genera, lambda: OUTPUTS_DIR / "3d")


# ---------------------------------------------------------------- Music: YuE2 in a separate process
MUSICA_KEY = "musica"                       # in Allowed on the page (allowed_models), like a model
MUSICA_DIR = cartelle_modelli.cartella("musica", APP_DIR)  # models/text_to_audio/YUE2: weights, .venv; in the config
#                                             "musica_cartella"
MUSICA = musica_modello.Modello(MUSICA_DIR)  # one for the whole program: E2EProxy sets folder, log and room on the GPU


def musica_cartella(cfg):
    return str((cfg or {}).get("musica_cartella") or MUSICA_DIR)  # it: config key


def musica_stato(cfg):
    if not model_allowed(cfg or {}, MUSICA_KEY):
        return False, t("music is not allowed: on the PC, in HomeDecideck, Models tab > Allowed on the page (Music)")
    return MUSICA.disponibile()


def musica_spazio_gpu(log=lambda t: None, memoria=None):
    """Before each song: between one and the next YuE2 stays in RAM, when it plays ~12 GB on the GPU (~6 with "low
    memory"; see _posto_gpu)."""
    poca = bool(MUSICA.richiesta.get("low_vram"))
    _posto_gpu(t("Music"), MUSICA.stato(), gpu_pc.STIME_MIB["musica/poca" if poca else "musica"], log, memoria,
               t(" and try again") if poca else t(' or use "low memory"'))


def _musica_piano(cfg):
    st = MUSICA.stato()
    return {"pc:musica": {**_memoria_processo(st, gpu_pc.STIME_MIB["musica"]),
                          "source": "stima", "allowed": musica_stato(cfg)[0], "missing": not MUSICA.disponibile()[0],
                          "label": t("YuE2 (Music)"), "processo": True}}


def _musica_pagina(cfg):
    ok, motivo = musica_stato(cfg)
    st = MUSICA.stato()
    return {"consentito": ok, "motivo": motivo, "acceso": st["acceso"], "in_corso": st["in_corso"]}  # it: page keys


def _musica_configura(get_config, log):
    MUSICA.cartella, MUSICA.log = (lambda: musica_cartella(get_config())), log
    MUSICA.prima = lambda: musica_spazio_gpu(log)
    musica_blocco.configura(lambda: musica_stato(get_config()), MUSICA.genera, lambda: OUTPUTS_DIR / "musica")


# ---------------------------------------------------------------- Python: the functions in the PC's funzioni/ folder
PYTHON_KEY = "python"                       # in Allowed on the page: the block can be taken away from the page
FUNZIONI_DIR = APP_DIR / "funzioni"         # the .py files with the functions (only on the PC: the page just picks them)


def funzioni_cartella(cfg):
    return str((cfg or {}).get("funzioni_cartella") or FUNZIONI_DIR)  # it: config key


REGISTRO_PY = python_funzioni.Registro(FUNZIONI_DIR)     # E2EProxy sets folder and interpreter (config)
ESECUTORE_PY = python_esecutore.Esecutore(FUNZIONI_DIR)
# writing the functions from the page: only with the password chosen on the PC (python_password_hash in the config, its
# hash), for 15 minutes; after 5 wrong passwords everything is blocked for 15 minutes. Without a chosen password it is off
APPROVAZIONE_PY = python_codice.Approvazione()


def python_stato(cfg):
    if not model_allowed(cfg or {}, PYTHON_KEY):
        return False, t("Python functions are not allowed: on the PC, in HomeDecideck, Models tab > Allowed on the page "
                        "(Python functions)")
    if not Path(funzioni_cartella(cfg)).is_dir():
        return False, t("Python: the funzioni folder is not there on the PC")
    return True, ""


def _python_pronto(cfg):
    ok, motivo = python_stato(cfg)
    if ok and not REGISTRO_PY.funzioni()[0]:
        return False, t("Python: no function in the funzioni folder")
    return ok, motivo


def _python_pagina(cfg):
    ok, motivo = python_stato(cfg)
    funzioni, errori = REGISTRO_PY.funzioni() if ok else ({}, [])
    return {"consentito": ok, "motivo": motivo, "funzioni": [f.per_pagina() for f in funzioni.values()],
            "errori": errori, "modifica": python_password.attiva(cfg)}  # it: page keys


def _python_configura(get_config, log):
    REGISTRO_PY.cartella = ESECUTORE_PY.cartella = lambda: funzioni_cartella(get_config())
    APPROVAZIONE_PY.impronta = lambda: (get_config() or {}).get(python_password.CHIAVE) or ""
    APPROVAZIONE_PY.log = log
    ESECUTORE_PY.python = lambda: python_esecutore.interprete((get_config() or {}).get("funzioni_python"))
    python_blocco.configura(REGISTRO_PY, ESECUTORE_PY.esegui, lambda: python_stato(get_config()), lambda: ASSETS_DIR)


# The registry of the PC models (modelli_pc.py): the order is that of the Allowed on the page window and of the palette.
# The managers are read at each call (lambda), so the tests can replace their methods.
MODELLI_PC = (
    modelli_pc.Voce(TIMESTRAL_KEY, timestral_blocco, timestral_stato, _timestral_piano, _timestral_pagina,
                    _timestral_configura, esempi_serie, lambda: TIMESTRAL.stato()["caricato"],  # it: state key
                    lambda: TIMESTRAL.scarica(),
                    ("series", N_("Time series forecasts"),
                     N_("Timestral 209M: Forecast block of the flows (models/timeseries_forecasting/TIMESTRAL)")),
                    timestral_cartella),
    modelli_pc.Voce(PROFONDITA_KEY, profondita_blocco, _profondita_pronta, _profondita_piano, _profondita_pagina,
                    _profondita_configura, esempi_profondita, lambda: bool(PROFONDITA.stato()["caricati"]),
                    lambda: PROFONDITA.scarica(),
                    ("depth", N_("Depth of photos"),
                     N_("Depth Anything V2 Metric: Depth block of the flows (models/depth_estimation/DEPTH)")),
                    depth_cartella),
    modelli_pc.Voce(TRIBE_KEY, tribe_blocco, tribe_stato, _tribe_piano, _tribe_pagina, _tribe_configura, esempi_tribe,
                    scelta=("brain", N_("Brain activity"),
                            N_("TRIBE v2 by Meta: Brain activity block of the flows (models/brain_encoding/TRIBEV2)")),
                    cartella=tribe_cartella),  # separate process: nothing to unload from the program
    modelli_pc.Voce(VOCE_KEY, voce_blocco, voce_stato, _voce_piano, _voce_pagina, _voce_configura, esempi_voce,
                    lambda: VOCE.stato()["caricato"] and not VOCE.stato()["in_uso"],  # it: state keys
                    lambda: VOCE.scarica(),
                    ("speech", N_("Speech recognition"),
                     N_("Voxtral Mini 4B Realtime: Speech block of the flows, real-time microphone "
                        "(models/automatic_speech_recognition/VOXTRAL_REALTIME)")),
                    voce_cartella, (chiamata_blocco,)),
    modelli_pc.Voce(VISIONE_KEY, maschera_blocco, visione_stato, _visione_piano, _visione_pagina, _visione_configura,
                    esempi_visione, lambda: any(g.stato()["caricati"] for g in GESTORI_VISIONE.values()),
                    lambda: [g.scarica() for g in GESTORI_VISIONE.values()],
                    ("vision", N_("Vision (photos)"),
                     N_("Mask (BiRefNet, MODNet), Detect (OmDet-Turbo, LLMDet) and Classify (SigLIP 2): cutouts, "
                        "objects and labels written in words (models/image_segmentation, zero_shot_*)")),
                    _visione_cartella, (rileva_blocco, classifica_blocco)),
    modelli_pc.Voce(TESTO3D_KEY, testo3d_blocco, testo3d_stato, _testo3d_piano, _testo3d_pagina, _testo3d_configura,
                    esempi_testo3d, lambda: TESTO3D.stato()["acceso"] and not TESTO3D.stato()["in_corso"],  # it: state keys
                    lambda: TESTO3D.spegni_se_libero(),
                    ("text3d", N_("Text to 3D"), N_("TRELLIS-text xlarge: Text to 3D block of the flows, a sentence in "
                                                    "English -> a .glb object (models/text_to_3d/TRELLIS)")),
                    testo3d_cartella),
    modelli_pc.Voce(MUSICA_KEY, musica_blocco, musica_stato, _musica_piano, _musica_pagina, _musica_configura,
                    esempi_musica, lambda: MUSICA.stato()["acceso"] and not MUSICA.stato()["in_corso"],  # it: state keys
                    lambda: MUSICA.spegni_se_libero(),
                    ("music", N_("Music"), N_("YuE2-3B: Music block of the flows, songs from style and lyrics (weights "
                                              "CC BY-NC 4.0: non-commercial use) (models/text_to_audio/YUE2)")),
                    musica_cartella),
    modelli_pc.Voce(PYTHON_KEY, python_blocco, _python_pronto, lambda cfg: {}, _python_pagina, _python_configura,
                    esempi_python, scelta=("python", N_("Python functions"),
                                           N_("the Python block: the functions of the files in the PC's funzioni/ folder "
                                              "(the page picks them, it does not write them)")),
                    cartella=funzioni_cartella),
)
VOCI_PC = {v.chiave: v for v in MODELLI_PC}


def not_allowed_error(model):
    return ValueError(t("model {model} is not among the allowed ones: on the PC, in HomeDecideck, Models tab > "
                        "Allowed on the page", model=model))


def cloud_model(wanted, cfg):
    """Id provider/... if the evaluation goes to a cloud provider: model asked for by a module or a block, or no model
    asked for and Inception as default engine. None = it goes to LM Studio."""
    if parse_cloud_model(wanted, cfg):
        return wanted
    if not wanted:
        return provider_decision_id(cfg, provider_by_id(cfg, cfg.get("decision_engine")))
    return None


def inception_parallel(cfg):
    """Parallel requests to Inception suggested to the page (rows of a CSV sent together)."""
    try:
        return min(max(int(cfg.get("inception_parallel") or INCEPTION_PARALLEL), 1), INCEPTION_PARALLEL_MAX)
    except (TypeError, ValueError):
        return INCEPTION_PARALLEL


def inception_state(state, images, label="Inception"):
    """LM Studio wants the images separately (images); Inception inside state, as image_url parts."""
    if not images:
        return state
    if len(images) > INCEPTION_MAX_IMAGES:
        raise ValueError(t("{provider}: at most {n} images per request", provider=label, n=INCEPTION_MAX_IMAGES))
    parts = []
    if state not in ("", None):
        parts.append({"type": "text", "text": state if isinstance(state, str) else json.dumps(state, ensure_ascii=False)})
    return parts + [{"type": "image_url", "image_url": {"url": url}} for url in images]


def openai_input_state(value):
    """input of /v1/decisions (OpenAI: text or messages with input_text/input_image parts) -> Inception's state."""
    if not isinstance(value, list):
        return "" if value is None else value
    parts, has_image = [], False
    for m in value:
        role = m.get("role", "user") if isinstance(m, dict) else "user"
        content = m.get("content") if isinstance(m, dict) else m
        for p in content if isinstance(content, list) else [{"type": "input_text", "text": content}]:
            if isinstance(p, dict) and p.get("type") == "input_image":
                url = p.get("image_url")
                parts.append({"type": "image_url", "image_url": {"url": url.get("url") if isinstance(url, dict) else url}})
                has_image = True
            else:
                text = p.get("text", "") if isinstance(p, dict) else p
                parts.append({"type": "text", "text": f"{role}: {'' if text is None else text}"})
    return parts if has_image else value  # without images the conversation stays a JSON list


class UsageMeter:
    """Tokens used with Inception, counted from the answers (usage) and saved in inception_usage.json.
    Inception has no API for the balance: what is left = credit written in the program - tokens used."""
    SAVE_EVERY = 2.0  # seconds: with many requests together the file is not rewritten at each answer

    def __init__(self, path):
        self.path, self.lock, self._saved = path, threading.Lock(), 0.0
        self._io, self._attesa = threading.Lock(), None  # _attesa: the postponed save of the last answers
        self._non_letto = False  # file busy at startup: a count that was not read is not overwritten
        self.data = self._load()

    @staticmethod
    def _empty():
        return {"input_tokens": 0, "output_tokens": 0, "requests": 0, "errors": 0,
                "since": time.strftime("%Y-%m-%d %H:%M"), "day": time.strftime("%Y-%m-%d"),
                "day_input_tokens": 0, "day_output_tokens": 0, "day_requests": 0,
                "last": None, "last_error": None, "exhausted": False}

    def _load(self):
        data = self._empty()
        try:
            saved = file_json.leggi(self.path)
        except file_json.FileRovinato:  # it starts again from zero, but the tokens counted so far stay in the copy
            try:
                file_json.metti_da_parte(self.path)
            except OSError:
                pass
            return data
        except FileNotFoundError:
            return data
        except OSError:
            self._non_letto = True
            return data
        if isinstance(saved, dict):  # file written by hand or by another version: it keeps only the fields of the right type
            data.update({k: v for k, v in saved.items() if k in data and (data[k] is None or isinstance(v, type(data[k])))})
        return data

    def save(self):
        with self._io:  # one at a time, but whoever records an answer does not wait for the disk
            with self.lock:
                self._saved = time.monotonic()
                if self._attesa:
                    self._attesa.cancel()
                    self._attesa = None
                data = json.loads(json.dumps(self.data))
            if self._non_letto or not self.path.parent.is_dir():
                return
            try:
                file_json.scrivi(self.path, data)
            except OSError:
                pass

    def record(self, usage=None, error=None, status=None):
        """An answer from Inception: usage = {"input_tokens", "output_tokens"} if it went well, otherwise error."""
        today = time.strftime("%Y-%m-%d")
        with self.lock:
            d = self.data
            if d["day"] != today:
                d.update(day=today, day_input_tokens=0, day_output_tokens=0, day_requests=0)
            if error is None:
                usage = usage if isinstance(usage, dict) else {}
                tokens_in, tokens_out = int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0)
                d["input_tokens"] += tokens_in
                d["output_tokens"] += tokens_out
                d["day_input_tokens"] += tokens_in
                d["day_output_tokens"] += tokens_out
                d["requests"] += 1
                d["day_requests"] += 1
                d["last"] = {"input_tokens": tokens_in, "output_tokens": tokens_out, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
                d["exhausted"] = False
            else:
                d["errors"] += 1
                d["last_error"] = {"message": str(error)[:300], "at": time.strftime("%Y-%m-%d %H:%M:%S")}
                if status == 402:  # Inception: credit finished or billing not active
                    d["exhausted"] = True
            due = time.monotonic() - self._saved > self.SAVE_EVERY
            if not due and not self._attesa:  # the last ones of a burst: without this, a PC shutdown would lose them
                self._attesa = threading.Timer(self.SAVE_EVERY, self.save)
                self._attesa.daemon = True
                self._attesa.start()
        if due:
            self.save()

    def reset(self):
        with self.lock:
            self.data, self._non_letto = self._empty(), False  # reset on purpose: it is written
        self.save()

    def summary(self, cfg, provider=None):
        """Usage and credit left (local estimate), without the key: it goes to the page too.
        provider None = Inception (as always); the credit written applies only to Inception."""
        p = provider if isinstance(provider, dict) else provider_by_id(cfg, provider) if provider else _inception_provider(cfg)
        pid = p["id"] if p else "inception"
        with self.lock:
            d = json.loads(json.dumps(self.data))
        if d["day"] != time.strftime("%Y-%m-%d"):  # no request since yesterday: "today" is zero (record resets it)
            d.update(day_input_tokens=0, day_output_tokens=0, day_requests=0)
        try:
            credit = max(int(cfg.get("inception_credit") or 0), 0) if pid == "inception" else 0
        except (TypeError, ValueError):
            credit = 0
        used = d["input_tokens"] + d["output_tokens"]
        return {**d, "configured": bool(provider_key(cfg, p)), "engine": cfg.get("decision_engine") or "lmstudio",
                "model": provider_decision_id(cfg, p), "provider": pid, "used_tokens": used, "credit_tokens": credit or None,
                "remaining_tokens": max(credit - used, 0) if credit else None}


INCEPTION_USAGE = UsageMeter(APP_DIR / "inception_usage.json")

# one counter per provider, in the file <id>_usage.json (for Inception it is the usual file)
_CLOUD_METERS = {"inception": INCEPTION_USAGE}
_METERS_LOCK = threading.Lock()


def provider_meter(pid):
    if pid == "inception":  # looked up now, not at startup: whoever replaces it (tests, reset) is really used
        return INCEPTION_USAGE
    with _METERS_LOCK:  # several requests together at the first use of a provider: a single counter
        if pid not in _CLOUD_METERS:
            _CLOUD_METERS[pid] = UsageMeter(APP_DIR / f"{pid}_usage.json")
        return _CLOUD_METERS[pid]


def provider_summary(cfg, provider):
    """Usage of a provider (same format as Inception's summary, without the key)."""
    p = provider if isinstance(provider, dict) else provider_by_id(cfg, provider)
    return provider_meter(p["id"]).summary(cfg, p) if p else INCEPTION_USAGE.summary(cfg)


# ---------------------------------------------------------------- usage counter: tokens (local ones too) + GPU energy
# consumi.py (study in docs/studio_middleware_contatore.md): every attempt towards a model, local or cloud, goes through
# _record_consumi; UsageMeter stays the source of the cloud credit, unchanged.
CONSUMI_FILE = APP_DIR / "consumi.json"
BUCKET_S = consumi.BUCKET_S
normalize_usage, consumi_bucket_start, Contatore = consumi.normalize_usage, consumi.bucket_start, consumi.Contatore
CONTATORE = Contatore(CONSUMI_FILE, power_fn=consumi.GpuPower(fallback=gpu_power))


def _record_consumi(provider, model, kind, usage=None, status=None, error=None, req=None, resp=None, cfg=None):
    """An attempt towards a model in the usage counter. It never raises."""
    return consumi.record_call(CONTATORE, provider, model, kind, usage, status, error, req, resp, cfg)


def _cloud_count(pid, model, kind, body):
    """The usage counter for a cloud call: to be called at each outcome, repeated attempts included."""
    def count(status=None, usage=None, error=None, resp=None):
        return _record_consumi(pid, model, kind, usage, status, error, body, resp)
    return count


def save_all_usage():
    for meter in {id(m): m for m in [INCEPTION_USAGE, *_CLOUD_METERS.values()]}.values():
        meter.save()
    CONTATORE.close()  # stops the GPU sampling and saves


def cloud_error(provider, status, payload):
    """Readable message for an error of a cloud provider's API (never the key)."""
    pid = provider.get("id") if isinstance(provider, dict) else str(provider or "inception")
    label = provider.get("label") if isinstance(provider, dict) else ("Inception" if pid == "inception" else pid)
    err = payload.get("error") if isinstance(payload, dict) else payload
    detail = payload.get("detail") if isinstance(payload, dict) else None
    message = (err.get("message") if isinstance(err, dict) else err) or detail or ""
    if not isinstance(message, str):
        message = json.dumps(message, ensure_ascii=False)
    hints = {401: t("API key not valid or revoked"),
             402: t("credit finished or billing not active (platform.inceptionlabs.ai > Billing)") if pid == "inception"
                  else t("credit finished or billing not active"),
             404: t("model not available for your account"), 413: t("request too large (images?)"),
             429: t("too many requests or spending limit reached")}
    text = hints.get(status, message or t("unknown error"))
    return f"{label} {status}: {text}" + (f" ({message[:300]})" if status in hints and message else "")


def cloud_request(cfg, provider, method, path, body=None, timeout=120, on_retry=None):
    """Call to a cloud provider's API with its key. path without the version ("/decisions",
    "/chat/completions"): the version is inside base_url. Returns (status, JSON); tries again on 429 and 5xx
    (on_retry(status) at each refused attempt: the usage counter counts them).
    Without a key: readable ValueError (the provider is also hidden from the lists)."""
    p = provider if isinstance(provider, dict) else provider_by_id(cfg, provider)
    if not p:
        raise ValueError(t("unknown cloud provider: {name}", name=provider))
    key = provider_key(cfg, p)
    if not key:
        where = t("Inception tab") if p["id"] == "inception" else t("Inception (cloud) tab, Other cloud providers")
        # the errors of a provider start with its name: the page must not add "LM Studio" in front of them
        raise ValueError(t("{provider}: the API key is missing (enter it in the program on the PC, {where})",
                           provider=p["label"], where=where))
    if body is not None and p.get("context_limit"):
        # an estimate like the usage counter's: 4 characters per token and a flat amount per photo (not its base64 characters)
        approx = max(1, consumi.req_chars(body) // 4 + consumi.count_images(body) * (_int_o_none(cfg.get("meter_image_tokens")) or 1000))
        if approx > p["context_limit"]:
            raise ValueError(t("{provider}: context of about {n} tokens, over the limit of {max} that was set (Cloud tab, "
                               "provider limits)", provider=p["label"], n=approx, max=p["context_limit"]))
    data = None if body is None else json.dumps(body).encode()
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": "HomeDecideck"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    return cloud_send(cfg, p, method, p["base_url"] + path, data, headers, timeout, on_retry, (body or {}).get("model"))


def cloud_decide(cfg, req, meter=None):
    """req in the format of LM Studio's /v1/systemone ({"model": "provider/...", "state", "images", "questions"})
    -> POST {base_url}/decisions of the provider, only if it has declared a compatible System One decision_model.
    Returns (status, JSON) like _lmstudio; the tokens go into the provider's counter."""
    parsed = parse_cloud_model(req.get("model"), cfg)
    if not parsed:
        raise ValueError(t("unrecognized cloud model: {model}", model=req.get("model")))
    provider, upstream = parsed
    if not decision_capable(provider):
        raise ValueError(t("{provider}: chat-only provider, it does not support decisions (System One /v1/decisions)",
                           provider=provider["label"]))
    meter = meter or provider_meter(provider["id"])
    body = {"model": upstream,
            "state": inception_state(req.get("state", ""), req.get("images") or [], provider["label"]),
            "questions": req.get("questions") or {}}
    count = _cloud_count(provider["id"], upstream, "decision", body)
    try:
        status, result = cloud_request(cfg, provider, "POST", "/decisions", body, on_retry=count)
    except (OSError, http.client.HTTPException) as exc:  # network down, timeout, interrupted answer
        message = t("{name} not reachable: {error}", name=provider["label"], error=getattr(exc, "reason", None) or exc)
        meter.record(error=message)
        count(error=message)
        return 502, {"error": message}
    if status >= 400 or not isinstance(result, dict):
        message = cloud_error(provider, status, result)
        meter.record(error=message, status=status)
        count(status, error=message)
        return status, {"error": message}
    meter.record(result.get("usage"))
    count(status, usage=result.get("usage"), resp=result)
    return status, {**result, "model": req["model"]}  # the id with provider/: the page finds it in the list


def cloud_chat(cfg, req, meter=None):
    """Chat (OpenAI format) with a model of a cloud provider, e.g. acme/chat-1: POST
    {base_url}/chat/completions. The tokens go into the provider's usage like those of the decisions
    (input = prompt_tokens, output = completion_tokens)."""
    parsed = parse_cloud_model(req.get("model"), cfg)
    if not parsed:
        raise ValueError(t("unrecognized cloud model: {model}", model=req.get("model")))
    provider, upstream = parsed
    meter = meter or provider_meter(provider["id"])
    body = {**req, "model": upstream}
    count = _cloud_count(provider["id"], upstream, "llm", body)
    try:
        status, result = cloud_request(cfg, provider, "POST", "/chat/completions", body, on_retry=count)
    except (OSError, http.client.HTTPException) as exc:  # network down, timeout, interrupted answer
        message = t("{name} not reachable: {error}", name=provider["label"], error=getattr(exc, "reason", None) or exc)
        meter.record(error=message)
        count(error=message)
        return 502, {"error": message}
    if status >= 400 or not isinstance(result, dict):
        message = cloud_error(provider, status, result)
        meter.record(error=message, status=status)
        count(status, error=message)
        return status, {"error": message}
    usage = result.get("usage") or {}
    meter.record({"input_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens")})
    count(status, usage=result.get("usage"), resp=result)
    return status, result


def format_tokens(n):
    """1234567 -> '1,234,567', '1.234.567' in Italian (as in the page)."""
    return lingua.number(f"{int(n or 0):,}")


def short_tokens(n):
    n = int(n or 0)
    for size, unit in ((1_000_000_000, "G"), (1_000_000, "M"), (1_000, "k")):
        if n >= size:
            return lingua.number(f"{n / size:.1f}".removesuffix(".0")) + f" {unit}"

    return str(n)


# ---------------------------------------------------------------- proxy with API key
def resource_path(name):
    """File next to the program (can be copied to a phone/PC); the exe also holds an embedded copy."""
    local = APP_DIR / name
    return local if local.is_file() else Path(getattr(sys, "_MEIPASS", APP_DIR)) / name


# files served by the tunnel when "Pagina dal tunnel" is on: path -> (file, type)
STATIC_FILES = {"/": ("decisioni.html", "text/html; charset=utf-8"),
                "/decisioni.html": ("decisioni.html", "text/html; charset=utf-8"),
                "/decision_client.py": ("decision_client.py", "text/x-python; charset=utf-8"),
                # guide of the APIs for programs and LLM agents: plain text, read without a password (nothing private)
                "/llms-guide.md": ("llms-guide.md", "text/plain; charset=utf-8")}


TEMPLATES_FILE = APP_DIR / "decision_templates.json"
TEMPLATE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
QUESTION_TYPES = ("predicate", "choice", "score")
STATE_FORMATS = ("text", "json", "messages")   # text, structured JSON, conversation
MESSAGE_ROLES = ("system", "user", "assistant")
CHOICE_LIMITS, SCORE_LIMITS = (2, 255), (2, 10)  # limits of the decision models (System One)
# the only traffic allowed in the encrypted channel: decision models and saved decision modules only
E2E_ALLOWED = {("GET", "/api/v1/models"), ("POST", "/v1/decisions"), ("POST", "/v1/systemone"),
               ("GET", "/lmsnet/templates"), ("POST", "/lmsnet/templates"),
               ("POST", "/lmsnet/templates/delete"), ("POST", "/lmsnet/run"), ("POST", "/lmsnet/save_csv"),
               ("GET", "/lmsnet/flows"), ("POST", "/lmsnet/flows"), ("POST", "/lmsnet/flows/delete"),
               ("POST", "/lmsnet/flows/check"), ("POST", "/lmsnet/run_flow"),
               ("GET", "/lmsnet/outputs"), ("POST", "/lmsnet/outputs/read"), ("POST", "/lmsnet/outputs/delete"),
               ("GET", "/lmsnet/usage"), ("GET", "/lmsnet/model_settings"), ("POST", "/lmsnet/model_settings"),
               ("POST", "/lmsnet/plan"),
               ("GET", "/lmsnet/areas"), ("POST", "/lmsnet/areas"), ("POST", "/lmsnet/areas/rename"),
               ("POST", "/lmsnet/areas/delete"), ("POST", "/lmsnet/areas/copy"), ("POST", "/lmsnet/areas/seeded"),
               ("POST", "/lmsnet/history"), ("POST", "/lmsnet/history/clear"),
               ("POST", "/lmsnet/templates/optimize"), ("POST", "/lmsnet/templates/optimize/set"),
               ("GET", "/lmsnet/taratura"), ("POST", "/lmsnet/taratura/ora"),  # it: key
               ("POST", "/lmsnet/templates/accorcia"), ("POST", "/lmsnet/templates/accorcia/applica"),
               ("GET", "/lmsnet/templates/crea/opzioni"), ("POST", "/lmsnet/templates/crea"),
               ("POST", "/lmsnet/flows/crea"), ("GET", "/lmsnet/strumenti"),
               ("GET", "/lmsnet/foto"), ("POST", "/lmsnet/foto"), ("POST", "/lmsnet/foto/leggi"),  # it: key
               ("POST", "/lmsnet/foto/elimina"), ("POST", "/lmsnet/voce/apri"), ("POST", "/lmsnet/voce/audio"),  # it: key
               ("POST", "/lmsnet/voce/fine"), ("POST", "/lmsnet/python/sblocca"),
               ("POST", "/lmsnet/python/leggi"), ("POST", "/lmsnet/python/salva"),  # it: endpoint names
               ("POST", "/lmsnet/python/elimina")}  # it: endpoint name
# responses made of events (one JSON line per event): the flow, Optimize now, the calibration and the shorter prompt
STREAM_PATHS = {"/lmsnet/run_flow": "_run_flow", "/lmsnet/templates/optimize": "_optimize",
                "/lmsnet/taratura/ora": "_taratura_ora", "/lmsnet/templates/accorcia": "_accorcia",  # it: key
                "/lmsnet/templates/accorcia/applica": "_accorcia_applica",
                "/lmsnet/templates/crea": "_crea_modulo", "/lmsnet/flows/crea": "_crea_flusso"}  # it: key
TARATURA_FILE = APP_DIR / "taratura.json"  # cost profiles of the decision models (ottimizza/taratura.py)
TARATURA_MODELLO = "span-02"               # Calibrate now without a loaded decision model: this one is loaded
TARATURA_MODULO = {"name": "taratura", "model": "", "input": "{{testo}}",  # it: name and input stored in the module
                   "description": N_("Questions of the decision model calibration (System area): the program uses them "
                                     "on a test text to measure the cost profile of every loaded model."),
                   "questions": [{"type": "predicate", "name": n, "instructions": q}
                                 for n, q in ottimizza.testo_prova.DOMANDE]}
# writes of modules and flows from the page and the API: in the System area (sistema.py) they are refused
AREA_WRITE_PATHS = {"/lmsnet/templates", "/lmsnet/flows", "/lmsnet/flows/delete", "/lmsnet/templates/delete",
                    "/lmsnet/templates/optimize/set", "/lmsnet/templates/optimize", "/lmsnet/templates/accorcia",
                    "/lmsnet/templates/accorcia/applica"}  # the event ones check by themselves (check_writable)
DECISION_PATHS = ("/v1/systemone", "/v1/decisions")  # direct evaluations (page and API): they go to the history
COUNTED_PATHS = ("/v1/systemone", "/v1/decisions", "/v1/chat/completions")  # calls to a model: usage counter
HISTORY_DIR = APP_DIR  # the history is in HISTORY_DIR/storico (the tests move it elsewhere)
CSV_DIR = APP_DIR / "csv"  # input and result CSV files of the runs started from the page


def save_csv_pair(data):
    """Saves the input CSV and the results CSV of a run in the program folder."""
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", str(data.get("name") or "decisioni")).strip("_")[:60] or "decisioni"
    stamp = first = f"{time.strftime('%Y-%m-%d_%H%M%S')}_{base}"
    files = []
    for key, suffix in (("input", "input"), ("output", "risultati")):
        content = data.get(key)
        if not isinstance(content, str) or not content.strip():
            raise ValueError(t("the {key} CSV is missing", key=key))
        CSV_DIR.mkdir(exist_ok=True)
        if key == "input":  # two runs in the same second: the second one goes to _2, both of its files
            n = 1
            while True:
                try:
                    open(CSV_DIR / f"{stamp}_{suffix}.csv", "x").close()
                    break
                except FileExistsError:
                    n += 1
                    stamp = f"{first}_{n}"
        target = CSV_DIR / f"{stamp}_{suffix}.csv"
        target.write_text(content.lstrip("﻿"), encoding="utf-8-sig", newline="")  # BOM: Excel reads the accents
        files.append(target.name)
    return {"folder": str(CSV_DIR), "files": files}


def substitute(value, variables):
    """Replaces the {{variables}} in strings, lists and objects (nested ones too)."""
    if isinstance(value, str):
        return VAR_RE.sub(lambda m: str(variables.get(m.group(1), m.group(0))), value)
    if isinstance(value, list):
        return [substitute(v, variables) for v in value]
    if isinstance(value, dict):
        return {k: substitute(v, variables) for k, v in value.items()}
    return value


def collect_variables(value, names):
    if isinstance(value, str):
        names.extend(n for n in VAR_RE.findall(value) if n not in names)
    elif isinstance(value, list):
        for v in value:
            collect_variables(v, names)
    elif isinstance(value, dict):
        for v in value.values():
            collect_variables(v, names)
    return names


def normalize_options(kind, items):
    """Options of a choice/score question. Accepts a list of values, a list of {value|label, description}
    or (System One format) an object {option: description} for choice and a list of texts for score."""
    field = "value" if kind == "choice" else "label"
    if kind == "choice" and isinstance(items, dict):
        items = [{"value": k, "description": v} for k, v in items.items()]
    if not isinstance(items, list):
        raise ValueError(t("the options must be a list"))
    result = []
    for item in items:
        if isinstance(item, dict):
            value = str(item.get(field) or item.get("value") or item.get("label") or "").strip()
            description = item.get("description")
        else:
            value, description = str(item).strip(), None
        description = str(description).strip() if description not in (None, "") else None
        if value:
            result.append({field: value, "description": None if description == value else description})
    low, high = CHOICE_LIMITS if kind == "choice" else SCORE_LIMITS
    if not low <= len(result) <= high:
        raise ValueError(t("choice: {low} to {high} options are needed", low=low, high=high) if kind == "choice" else
                         t("score: {low} to {high} levels are needed", low=low, high=high))
    return result


def normalize_question(q):
    """Question in the internal format (similar to OpenAI Decisions, with the System One extensions):
    predicate {if_true, if_false}, choice {choices}, score {levels}. Also accepts noul/criteria."""
    if not isinstance(q, dict):
        raise ValueError(t("invalid question"))
    kind = "predicate" if q.get("type") == "noul" else q.get("type")
    if kind not in QUESTION_TYPES:
        raise ValueError(t("invalid question type (predicate/noul, choice, score)"))
    name = str(q.get("name") or q.get("id") or "").strip()
    instructions = q.get("instructions")
    if isinstance(instructions, str):
        instructions = instructions.strip()
    if not name or not instructions:
        raise ValueError(t("every question needs a name and a text"))
    item = {"type": kind, "name": name, "instructions": instructions}
    criteria = q.get("criteria")
    if kind == "predicate":
        criteria = criteria if isinstance(criteria, dict) else {}
        for key, alias in (("if_true", "true"), ("if_false", "false")):
            text = str(q.get(key) or criteria.get(alias) or "").strip()
            if text:
                item[key] = text
    elif kind == "choice":
        item["choices"] = normalize_options("choice", q.get("choices") if q.get("choices") is not None else criteria)
    else:
        item["levels"] = normalize_options("score", q.get("levels") if q.get("levels") is not None else criteria)
    return item


def normalize_state(fmt, value):
    """Input to evaluate: text, JSON (object/array, also as text to parse) or conversation."""
    if fmt not in STATE_FORMATS:
        raise ValueError(t("invalid input format (text, json, messages)"))
    if fmt == "text":
        return "" if value is None else str(value)
    if fmt == "json":
        if isinstance(value, str):
            try:
                return json.loads(value) if value.strip() else {}
            except ValueError:
                raise ValueError(t("the JSON input is not valid")) from None
        return {} if value is None else value
    if not isinstance(value, list) or not value:
        raise ValueError(t("the conversation needs at least one message"))
    messages = []
    for m in value:
        if not isinstance(m, dict) or m.get("role") not in MESSAGE_ROLES:
            raise ValueError(t("every message needs role system, user or assistant"))
        messages.append({"role": m["role"], "content": "" if m.get("content") is None else str(m["content"])})
    return messages


def to_systemone(questions):
    """Internal questions -> questions object of /v1/systemone."""
    result = {}
    for q in questions:
        item = {"type": "noul" if q["type"] == "predicate" else q["type"], "instructions": q["instructions"]}
        if q["type"] == "predicate":
            if q.get("if_true") or q.get("if_false"):
                item["criteria"] = {"true": q.get("if_true") or t("true##criterion"),
                                    "false": q.get("if_false") or t("false##criterion")}
        elif q["type"] == "choice":
            item["criteria"] = {c["value"]: c["description"] for c in q["choices"]}
        else:
            item["criteria"] = [f"{lv['label']}: {lv['description']}" if lv["description"] else lv["label"]
                                for lv in q["levels"]]
        result[q["name"]] = item
    return result


def from_systemone(answers, questions):
    """Answers of /v1/systemone -> list in the /v1/decisions format (same format for the page and the API)."""
    answers = answers if isinstance(answers, dict) else {}
    result = []
    for q in questions:
        a = answers.get(q["name"])
        if not isinstance(a, dict):
            result.append({"type": "refusal", "name": q["name"]})
        elif a.get("type") == "noul":
            result.append({"type": "predicate", "name": q["name"], "probability": a.get("noul")})
        elif a.get("type") == "choice":
            probs = a.get("probabilities") or {}
            result.append({"type": "choice", "name": q["name"], "choice": a.get("choice"), "confidence": a.get("confidence"),
                           "probabilities": [{"value": c["value"], "probability": probs.get(c["value"], 0)}
                                             for c in q["choices"]]})
        elif a.get("type") == "score":
            probs = a.get("probabilities") or {}
            result.append({"type": "score", "name": q["name"], "score": a.get("score"), "confidence": a.get("confidence"),
                           "probabilities": [{"value": i, "label": lv["label"], "probability": probs.get(str(i), 0)}
                                             for i, lv in enumerate(q["levels"])]})
        else:
            result.append({**a, "name": q["name"]})
    return result


def fill_template(template, variables, options=None):
    """Replaces the {{variables}}. options = {question_name: new choices/levels} for dynamic choices.
    Returns (state for System One, internal questions)."""
    options = options or {}
    if not isinstance(variables, dict) or not isinstance(options, dict):
        raise ValueError(t("variables and options must be objects"))
    missing = [v for v in template["variables"] if v not in variables]
    if missing:
        raise ValueError(t("missing variables: {names}", names=", ".join(missing)))
    questions = []
    for q in template["questions"]:
        q = dict(q)
        if q["name"] in options and q["type"] != "predicate":
            key = "choices" if q["type"] == "choice" else "levels"
            q[key] = normalize_options(q["type"], options[q["name"]])
        questions.append(substitute(q, variables))
    return substitute(template["input"], variables), questions


class TemplateStore:
    """Decision modules saved on the PC (decision_templates.json): fixed input with {{variables}}
    (text, JSON or conversation) and questions with their choices. The API uses them by name.
    Every module can have its own speed plan ("ottimizzazione", see the ottimizza package): it is kept also
    when the page saves the module without it (PIANI) and goes away by itself if the questions change.
    The same for the shorter prompt (accorcia package): "prompt_originale" (the user's text, to go back: it is
    removed if the structure, names, types, values or variables change; a save that leaves no room for it is refused),
    "prompt_auto" (shorten by itself) and "prompt_ripristinato" (back to the original: the automatic mode does not
    shorten it again until the text changes)."""
    MAX_TEMPLATES = 200
    MAX_BYTES = 256 * 1024
    PIANI = True  # flows have no speed plans

    def __init__(self, path=TEMPLATES_FILE):
        self.path, self.lock = Path(path), threading.Lock()
        # the file as read (stamp, content or error) and the modules already validated (name -> JSON text): a flow asks for
        # the same module several times per block, a Video block for every frame. Read again only if the file has changed
        self._read, self._ready = (None, {}, None), {}

    def _load(self):
        """The content of the file, {} only if the file does not exist. Damaged or busy: ValueError, never "empty",
        otherwise the next save would delete everything that one comma too many only makes unreadable. A .bad copy of a
        damaged file is kept and the original is not touched: once corrected by hand, it is read again by itself."""
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            self._read, self._ready = (None, {}, None), {}
            return {}
        except OSError as exc:
            raise ValueError(t("{name} cannot be read: {error}", name=self.path.name,
                               error=exc.strerror or exc)) from None
        stamp = (st.st_mtime_ns, st.st_size, st.st_ino)  # every save makes a new file: st_ino changes too
        if self._read[0] != stamp:
            data, error = {}, None
            try:
                data = file_json.leggi(self.path)
                if not isinstance(data, dict):
                    raise file_json.FileRovinato(self.path, t("it is not an object {name: content}"))
            except FileNotFoundError:
                return {}
            except file_json.FileRovinato as exc:
                try:
                    copy = t(", a copy is in {copy}", copy=file_json.metti_da_parte(self.path).name)
                except OSError:
                    copy = ""
                error = t("{error}. To keep everything that is in it, nothing is saved: correct it (or put back a good "
                          "copy) in the program folder{copy}", error=exc, copy=copy)
            except OSError:
                raise ValueError(t("{name} is in use by another program: try again soon", name=self.path.name)) from None
            self._read, self._ready = (stamp, data, error), {}
        if self._read[2]:
            raise ValueError(self._read[2])
        return dict(self._read[1])  # a copy: whoever changes it writes it with _write

    def _write(self, data):
        self._read = (None, {}, None)  # it is read again from the file, even if the write fails
        try:
            file_json.scrivi(self.path, data, indent=2, ensure_ascii=False)
        except OSError as exc:
            raise ValueError(t("cannot write {name}: {error}", name=self.path.name, error=exc.strerror or exc)) from None

    @classmethod
    def _clean(cls, raw):
        try:
            return cls.validate(raw)
        except ValueError:
            return None  # saved module damaged or in a format no longer valid: ignored

    def _get(self, data, name):
        """The clean module (None if missing or not valid): validated only once, but a new object every time."""
        if name not in self._ready:
            self._ready[name] = json.dumps(self._clean(data[name]) if data.get(name) else None)
        return json.loads(self._ready[name])

    def list(self):
        with self.lock:
            data = self._load()
            return [m for m in (self._get(data, k) for k in sorted(data)) if m]

    def get(self, name):
        if not isinstance(name, str):
            return None
        with self.lock:
            data = self._load()
            return self._get(data, name) if name in data else None

    def save(self, template):
        if template is TARATURA_MODULO:  # the module of the calibration: its texts in the language of the program
            template = {**template, "description": t(template["description"]),
                        "questions": [{**q, "name": t(q["name"]), "instructions": t(q["instructions"])}
                                      for q in template["questions"]]}
        clean = self.validate(template)
        with self.lock:
            data = self._load()
            if clean["name"] not in data and len(data) >= self.MAX_TEMPLATES:
                raise ValueError(t("at most {n} modules", n=self.MAX_TEMPLATES))
            old = data.get(clean["name"])
            if self.PIANI and isinstance(template, dict) and isinstance(old, dict):
                # the page sends the module without the plan or the original: the saved ones stay, the plan if the questions
                # are the same (signature), the original if the structure is the same (accorcia.originale.pulisci)
                tenuti = {k: old[k] for k in ("ottimizzazione", "prompt_originale", "prompt_auto", "prompt_ripristinato")
                          if k not in template and k in old}
                if template.get("prompt_auto") is True and old.get("prompt_auto") is not True:
                    tenuti.pop("prompt_ripristinato", None)  # "Accorcia da solo" switched on now: the new choice counts
                if tenuti:
                    clean = self.validate({**clean, **tenuti})
            # the original that is still valid (same structure) and no longer fits the limit: refused, never removed silently
            orig = template.get("prompt_originale") if isinstance(template, dict) and "prompt_originale" in template \
                else old.get("prompt_originale") if self.PIANI and isinstance(old, dict) else None
            if orig and not clean.get("prompt_originale") \
                    and accorcia.originale.pulisci(orig, clean, normalize_question) is not None:
                raise ValueError(t("module too large to also keep the original text (Back to the original): go back to "
                                   "the original or shorten the text"))
            data[clean["name"]] = clean
            self._write(data)
        return clean

    def set_optimization(self, name, change):
        """Speed plan of a module (ottimizza): change(current record or None) -> new record, in the same
        read and write of the file (several evaluations saving together lose nothing). Returns the saved
        record, or None if there is nothing left to keep."""
        with self.lock:
            data = self._load()
            raw = data.get(name) if isinstance(name, str) else None
            if not isinstance(raw, dict):
                raise ValueError(t('module "{name}" not found', name=name))
            clean = self.validate(raw)
            new = ottimizza.pulisci(change(clean.get("ottimizzazione")), firma=ottimizza.firma(clean["questions"]))
            item = {k: v for k, v in raw.items() if k != "ottimizzazione"}
            if new:
                bare = {k: v for k, v in clean.items() if k != "ottimizzazione"}
                new = next((r for r in (new, ottimizza.senza_prove(new))  # without the tests if it is too large
                            if len(json.dumps({**bare, "ottimizzazione": r})) <= self.MAX_BYTES), None)
                if new is None:
                    raise ValueError(t("module too large to also save the speed plan"))
                item["ottimizzazione"] = new
            data[name] = item
            self._write(data)
        return new

    def set_accorciamento(self, name, change):
        """Shorter prompt (accorcia): change(clean module) -> new module, in the same read and write of the
        file (like set_optimization). The saved speed plan lapses by itself (the questions change signature).
        Returns the saved module; ValueError if it does not exist or does not fit the limit with the original too."""
        with self.lock:
            data = self._load()
            raw = data.get(name) if isinstance(name, str) else None
            if not isinstance(raw, dict):
                raise ValueError(t('module "{name}" not found', name=name))
            clean = self.validate(raw)
            new = change(json.loads(json.dumps(clean)))
            saved = self.validate(new)
            if saved["name"] != name:
                raise ValueError(t("the name of the module cannot be changed"))
            if new.get("prompt_originale") and not saved.get("prompt_originale"):
                raise ValueError(t("module too large to also keep the original"))
            data[name] = saved
            self._write(data)
        return saved

    def delete(self, name):
        with self.lock:
            data = self._load()
            if not isinstance(name, str) or name not in data:
                return False
            del data[name]
            self._write(data)
            return True

    @staticmethod
    def validate(template):
        if not isinstance(template, dict):
            raise ValueError(t("invalid module"))
        name = str(template.get("name", "")).strip()
        if not TEMPLATE_NAME_RE.match(name):
            raise ValueError(t("module name: only letters, numbers, _ and - (64 characters at most)"))
        fmt = template.get("state_format") or "text"
        questions = [normalize_question(q) for q in template.get("questions") or []]
        if not questions:
            raise ValueError(t("at least one question is needed"))
        names = [q["name"] for q in questions]
        if len(set(names)) != len(names):
            raise ValueError(t("every question needs a different name"))
        clean = {"name": name, "description": str(template.get("description") or ""),
                 "model": str(template.get("model") or ""), "state_format": fmt,
                 "input": normalize_state(fmt, template.get("input")), "questions": questions}
        clean["variables"] = collect_variables([clean["input"], questions], [])
        if len(json.dumps(clean)) > TemplateStore.MAX_BYTES:
            raise ValueError(t("module too large"))
        # speed plan: only known fields and the signature of the current questions; never over MAX_BYTES (without the tests)
        rec = ottimizza.pulisci(template.get("ottimizzazione"), firma=ottimizza.firma(questions))
        for kept in (rec, ottimizza.senza_prove(rec)) if rec else ():
            if len(json.dumps({**clean, "ottimizzazione": kept})) <= TemplateStore.MAX_BYTES:
                clean["ottimizzazione"] = kept
                break
        # shorter prompt: "accorcia da solo" checkbox and original (only if the structure is the same), never over
        # MAX_BYTES (first without the edits of the last application, then without the last application)
        if isinstance(template.get("prompt_auto"), bool):
            clean["prompt_auto"] = template["prompt_auto"]
        if template.get("prompt_ripristinato") == accorcia.originale.firma(clean):  # valid until the text changes
            clean["prompt_ripristinato"] = template["prompt_ripristinato"]
        orig = accorcia.originale.pulisci(template.get("prompt_originale"), clean, normalize_question)
        for kept in accorcia.originale.riduzioni(orig) if orig else ():
            if len(json.dumps({**clean, "prompt_originale": kept})) <= TemplateStore.MAX_BYTES:
                clean["prompt_originale"] = kept
                break
        else:
            if orig and "ottimizzazione" in clean:  # the original matters more than the plan (measured again anyway)
                bare = {k: v for k, v in clean.items() if k != "ottimizzazione"}
                kept = next((k for k in accorcia.originale.riduzioni(orig)
                             if len(json.dumps({**bare, "prompt_originale": k})) <= TemplateStore.MAX_BYTES), None)
                if kept:
                    clean = {**bare, "prompt_originale": kept}
        return clean


# ---------------------------------------------------------------- flows: modules connected as in n8n
FLOWS_FILE = APP_DIR / "decision_flows.json"
NODE_TYPES = ("start", "module", "condition", "http", "output", "parse", "llm", *TOOLS)
LLM_OUTPUTS = ("testo", "token")                # it: output names. LLM block: the text and how many tokens it generated
LLM_TEXT_MAX = 20000                            # characters of the generated text that travel on the "testo" wire
LLM_MAX_TOKENS, LLM_DEFAULT_TOKENS, LLM_DEFAULT_TEMPERATURE = 32768, 512, 0.7
GATE = "@attiva"                       # control input of a module: a branch of a condition activates it
IMAGES = "@immagini"  # it: key; image input of a module: a screenshot (data URL) given to the decision model with the text
CONDITION_OPS = ("gte", "lt", "eq", "ne")
OP_TEXT = {"gte": "≥", "lt": "<", "eq": "=", "ne": "≠"}
HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
HTTP_BODY_METHODS = ("POST", "PUT", "PATCH")
HTTP_BODY_TYPES = ("json", "text", "form")
HTTP_OUTPUTS = ("status", "ok", "risposta")   # it: fixed outputs of an HTTP block; the others are chosen by the user
HTTP_MAX_BYTES = 1024 * 1024                    # the response is read up to 1 MB at most
HTTP_TEXT_MAX = HTTP_MAX_BYTES                  # the response read travels whole on the wire (previews are short)
HTTP_MAX_REDIRECTS = 3
HTTP_TOTAL_MIN = 120                            # seconds in all for one request (or 3 times its maximum time)
FLOW_PARALLEL, FLOW_MAX_PARALLEL = 4, 16       # independent blocks of a flow run together
MODEL_READY_TTL = 5                             # seconds: a model checked just now is not checked again
HTTP_SKIP_HEADERS = ("host", "content-length", "transfer-encoding", "connection")
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
HTTP_FILTERS = ("raw", "url", "hex", "base64", "json")
HTTP_VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:\|\s*([A-Za-z0-9_]+)\s*)?\}\}")  # {{name}} or {{name|hex}}
HTTP_ANY_RE = re.compile(r"\{\{([^{}]*)\}\}")
PARSE_FORMATS = ("auto", "json", "form")        # Read the response block: how to read the text it receives
PARSE_KINDS = ("json", "form", "testo")         # it: formato output: how the text was read (testo = not JSON, not key=value)
PARSE_OUTPUTS = ("valido", "formato")           # it: fixed outputs; then every chosen field and <field>_esiste
PARSE_INPUT, PARSE_EXISTS = "testo", "_esiste"  # it: input name and output suffix
PARSE_ECHO_MAX = 2000                           # characters of the text read sent back in the event (cards of the page)
PARSE_PATH_RE = re.compile(r"(?:[^.\[\]]+|\[-?\d+\])(?:\.[^.\[\]]+|\[-?\d+\])*\Z")   # ticket.id, list[0].name
FORM_KEY_RE = re.compile(r"[\w.\-\[\]]{1,200}\Z")                                  # keys of a=1&b=2
OUTPUTS_DIR = APP_DIR / "risultati"            # files of the Save results blocks: one row per run
OUTPUT_FORMATS = ("csv", "jsonl")
OUTPUT_FILE_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}\Z")                # file name, without extension
OUTPUT_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}\.(csv|jsonl)\Z")   # files read or deleted through the API
OUTPUT_COLUMN_RE = re.compile(r"^[^\W\d]\w{0,63}\Z")                 # letters (accented ones too), numbers and _
OUTPUT_TIME = "quando"                          # it: column name. First column of every row: local date and time
OUTPUT_READ_MAX = 20 * 1024 * 1024              # larger files are opened on the PC, not downloaded from the page
WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL",  # it: names of Windows
                    *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
OUTPUT_LOCK = threading.Lock()                  # rows of several parallel runs: one write at a time
_OUTPUT_COUNTS = {}                             # path -> ((size, modification date), rows): avoids reading again


def _pairs(items):
    """Key/value pairs (parameters, headers, fields, extractions): accepts {k: v} or [[k, v]]."""
    if isinstance(items, dict):
        items = list(items.items())
    out = []
    for p in items or []:
        if isinstance(p, dict):
            p = (p.get("key"), p.get("value"))
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise ValueError(t("invalid key/value pairs"))
        k = str(p[0] or "").strip()
        if k:
            out.append([k, "" if p[1] is None else str(p[1])])
    return out


def _valori_fissi(node):
    """The fixed values of a block as {name: text}: also written as pairs, like parameters and headers."""
    return dict(_pairs(node.get("values")))


def _http_strings(node):
    """Texts of an HTTP block that can contain {{variables}}: address, parameters, headers, body."""
    texts = [node.get("url") or ""]
    for k, v in (node.get("params") or []) + (node.get("headers") or []):
        texts += [k, v]
    if node.get("method") in HTTP_BODY_METHODS:
        if node.get("body_type") == "form":
            for k, v in node.get("form") or []:
                texts += [k, v]
        else:
            texts.append(node.get("body") or "")
    return texts


def http_variables(node):
    """{{variables}} used by an HTTP block, with or without an encoding ({{name|hex}} is the variable name)."""
    names = []
    for text in _http_strings(node):
        names.extend(n for n in (m.group(1) for m in HTTP_VAR_RE.finditer(text)) if n not in names)
    return names


def llm_variables(node):
    """{{variables}} of an LLM block: in the system instructions and in the prompt."""
    return collect_variables([node.get("system") or "", node.get("prompt") or ""], [])


def llm_build(node, values):
    """Chat request (OpenAI format) of an LLM block, with the {{variables}} replaced."""
    messages = []
    if str(node.get("system") or "").strip():
        messages.append({"role": "system", "content": substitute(node["system"], values)})
    messages.append({"role": "user", "content": substitute(node.get("prompt") or "", values)})
    return {"model": str(node.get("model") or ""), "messages": messages,
            "max_tokens": node.get("max_tokens") or LLM_DEFAULT_TOKENS,
            "temperature": node.get("temperature") if node.get("temperature") is not None else LLM_DEFAULT_TEMPERATURE,
            "reasoning": bool(node.get("reasoning"))}


def http_encode(value, filt, context):
    """Value of a {{variable}} in a request. filt: raw (as it is), url (UTF-8 percent-encoding),
    hex (UTF-8 bytes in hexadecimal), base64, json (escaped to stay inside a JSON string).
    Without a filter: percent-encoding in the address, as it is elsewhere (in a JSON body the JSON does the escaping,
    in parameters and forms the urlencode does). In the address base64 and json are then encoded for the URL."""
    value = "" if value is None else str(value)
    if filt == "raw":
        return value
    if filt == "url":
        return urllib.parse.quote(value, safe="")
    if filt == "hex":
        return value.encode("utf-8").hex()
    if filt == "base64":
        out = base64.b64encode(value.encode("utf-8")).decode()
    elif filt == "json":
        out = json.dumps(value, ensure_ascii=False)[1:-1]
    elif filt:
        raise ValueError(t('unknown encoding "{filt}": use raw, url, hex, base64 or json', filt=filt))
    else:
        out = value
    return urllib.parse.quote(out, safe="") if context == "url" else out


def http_fill(text, values, context="text", lead_raw=False):
    """Replaces the {{variables}} (with their encoding) in a text of the request."""
    def one(m):
        if lead_raw and m.start() == 0 and not m.group(2):  # {{base}}/path: the first variable contains the scheme
            return str(values.get(m.group(1), ""))
        return http_encode(values.get(m.group(1), ""), m.group(2), context)
    return HTTP_VAR_RE.sub(one, text)


def _whole_var(text):
    """Name of the variable if the text is only {{name}} (without an encoding), otherwise None."""
    m = HTTP_VAR_RE.fullmatch((text or "").strip())
    return m.group(1) if m and not m.group(2) else None


def http_query(pairs, values):
    """Parameters or fields of the form (name=value&...) encoded only once: the written text and the {{variables}}
    without an encoding with the urlencode; with an encoding the value stays as the encoding writes it (|url and |raw are
    not encoded again, base64 and json are, as in the address)."""
    def fill(text):
        out, last = [], 0
        for m in HTTP_VAR_RE.finditer(text):
            value, filt = values.get(m.group(1), ""), m.group(2)
            out += [urllib.parse.quote_plus(text[last:m.start()]),
                    http_encode(value, filt, "url") if filt else urllib.parse.quote_plus("" if value is None else str(value))]
            last = m.end()
        return "".join(out) + urllib.parse.quote_plus(text[last:])
    return "&".join(f"{fill(k)}={fill(v)}" for k, v in pairs)


def _fill_json(data, values):
    if isinstance(data, str):
        return http_fill(data, values)
    if isinstance(data, list):
        return [_fill_json(v, values) for v in data]
    if isinstance(data, dict):
        return {http_fill(k, values): _fill_json(v, values) for k, v in data.items()}
    return data


def as_text(value):
    """Value of an output as text for a {{variable}}."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "sì" if value else "no"  # it: stored value
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def json_path(data, path):
    """Value in a JSON with a path like data.list.0.name or data.list[0].name (None if missing)."""
    return comune.leggi_percorso(data, path)[1]


def path_lookup(data, path):
    """Like json_path, but it also says whether the path exists: (found, value). A null value counts as missing."""
    _, value = comune.leggi_percorso(data, path)
    return value is not None, value


def _json_number(literal):
    """Decimal numbers of the JSON: one that does not fit a float (1e400) stays the written text."""
    value = float(literal)
    return value if value - value == 0 else literal  # inf - inf is not 0


def _json_constant(name):
    raise ValueError(t("{name} is not valid JSON", name=name))  # NaN, Infinity: Python takes them, JSON does not


def parse_form(text):
    """key=value text: a query string (a=1&b=%C3%A8, also with ? in front) or one pair per line
    (name = Mario Rossi; lines starting with # are skipped). Returns {key: value}, with a repeated key
    that becomes a list, or None if the text is not made that way."""
    text = text.strip()
    if "=" not in text:
        return None
    candidates = []
    if "\n" not in text:  # one line: first as a query string (values encoded for the URL), then as a pair
        candidates.append(urllib.parse.parse_qsl(text[1:] if text.startswith("?") else text, keep_blank_values=True))
    lines = []
    for line in text.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, eq, value = line.partition("=")
            if not eq:
                lines = None
                break
            lines.append((key.strip(), value.strip()))
    candidates.append(lines)
    for pairs in candidates:
        if pairs and all(FORM_KEY_RE.match(k) for k, _ in pairs):
            data = {}
            for k, v in pairs:
                data[k] = ((data[k] if isinstance(data[k], list) else [data[k]]) + [v]) if k in data else v
            return data
    return None


def parse_text(text, fmt="auto"):
    """Reads a text as JSON or as key=value. Returns (format, data), with format "json" or "form", or
    (None, None) if the text cannot be read that way: empty, invalid JSON, free text. In automatic mode only an
    object {...} or a list [...] counts as JSON; with fmt="json" also a number or a quoted string."""
    body = str(text or "").lstrip("﻿").strip()
    if not body:
        return None, None
    if fmt == "json" or (fmt == "auto" and body[:1] in ("{", "[")):
        try:
            return "json", json.loads(body, parse_float=_json_number, parse_constant=_json_constant)
        except (ValueError, RecursionError):  # RecursionError: lists nested thousands of levels deep
            if fmt == "json":
                return None, None
    if fmt in ("auto", "form"):
        data = parse_form(body)
        if data is not None:
            return "form", data
    return None, None


def parse_value(value):
    """Value of a field that was read: texts as they are, numbers as numbers (the conditions compare them with ≥ and <),
    true/false as sì/no, objects and lists as compact JSON. Integers over 2^53 stay text: in the page
    they would lose their last digits. Long texts up to HTTP_TEXT_MAX characters, like the HTTP response."""
    if isinstance(value, bool):
        return "sì" if value else "no"  # it: stored value
    if (isinstance(value, int) and abs(value) <= 2 ** 53) or isinstance(value, float):
        return value
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)[:HTTP_TEXT_MAX]


def parse_outputs(text, fmt, fields):
    """Outputs of a Read the response block: valido (sì/no), formato (json, form, testo) and for every field
    [name, path] the value (empty if missing) and name_esiste (sì/no). Empty path: the whole text that was read."""
    kind, data = parse_text(text, fmt)
    outputs = {"valido": "sì" if kind else "no", "formato": kind or "testo"}  # it: output names and stored values
    for name, path in fields:
        found, value, path = False, None, str(path or "").strip()
        try:
            if kind == "form" and path in data:  # keys with dots or brackets: ticket.id=7, tag[]=a
                found, value = True, data[path]
            elif kind:
                found, value = path_lookup(data, path)
            outputs[name] = parse_value(value) if found else ""
        except RecursionError:
            found, outputs[name] = False, ""
        outputs[name + PARSE_EXISTS] = "sì" if found else "no"  # it: stored value
    return outputs


def http_build(node, values):
    """Request of an HTTP block with the {{variables}} replaced and encoded (see http_encode)."""
    method = node.get("method") or "GET"
    url = http_fill((node.get("url") or "").strip(), values, "url", lead_raw=True).strip()
    params = node.get("params") or []
    if params:  # before a #section, if any, which never reaches the server
        url, mark, fragment = url.partition("#")
        url += ("&" if urllib.parse.urlsplit(url).query else "?") + http_query(params, values) + mark + fragment
    headers = {}
    for k, v in node.get("headers") or []:
        k, v = http_fill(k, values, "header").strip(), http_fill(v, values, "header")
        if re.search(r"[\r\n]", k + v):
            raise ValueError(t("header {name}: line breaks are not allowed, encode the value with {{{{name|url}}}} or "
                               "{{{{name|base64}}}}", name=k))
        try:
            (k + v).encode("ascii")  # outside ASCII every server reads them its own way
        except UnicodeEncodeError:
            raise ValueError(t("header {name}: characters not allowed in headers (accents, emoji...), encode the value "
                               "with {{{{name|url}}}} or {{{{name|base64}}}}", name=k)) from None
        headers[k] = v
    body, ctype = None, None
    if method in HTTP_BODY_METHODS:
        kind = node.get("body_type") or "json"
        if kind == "form":
            pairs = node.get("form") or []
            body, ctype = (http_query(pairs, values), "application/x-www-form-urlencoded") if pairs else (None, None)
        elif (node.get("body") or "").strip():
            whole = _whole_var(node["body"])
            if kind == "json" and whole:  # body made only of {{name}}: a JSON already made (e.g. Merge in JSON mode)
                try:
                    data = json.loads(str(values.get(whole, "")))
                except ValueError:
                    raise ValueError(t('the body {{{{{name}}}}} is not valid JSON: "{text}"', name=whole,
                                       text=str(values.get(whole, ''))[:60])) from None
                body, ctype = json.dumps(data, ensure_ascii=False), "application/json"
            elif kind == "json":  # the JSON is read first, then the values are put in: they are always escaped
                body, ctype = json.dumps(_fill_json(json.loads(node["body"]), values), ensure_ascii=False), "application/json"
            else:
                body, ctype = http_fill(node["body"], values), "text/plain; charset=utf-8"
        if ctype and not any(k.lower() == "content-type" for k in headers):
            headers["Content-Type"] = ctype
    return {"method": method, "url": url, "headers": headers, "body": body,
            "timeout": node.get("timeout") or 20, "extract": node.get("extract") or []}


def _http_exchange(method, url, data, headers, timeout, allow_local, deny_ports, guard):
    """The request of http_fetch, redirects included (every hop is checked like the first): (status, type, bytes)."""
    for _ in range(HTTP_MAX_REDIRECTS + 1):
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError(t("invalid address: {url} (it needs http:// or https://)", url=url[:120]))
        conn = rete.connessione(parts, rete.ammessi(url, allow_local, deny_ports, per=t("call it")), timeout)
        guard.segui(conn)
        try:
            conn.request(method, rete.percorso_richiesta(parts), body=data, headers=headers)
            resp = conn.getresponse()
            location = resp.getheader("Location")
            if resp.status in (301, 302, 303, 307, 308) and location:
                nxt = rete.rimando(url, location)
                if urllib.parse.urlsplit(nxt).hostname != parts.hostname:  # the credentials do not follow to another host
                    headers = {k: v for k, v in headers.items() if k.lower() not in ("authorization", "cookie")}
                if resp.status in (301, 302, 303) and method != "GET":
                    method, data = "GET", None
                    headers = {k: v for k, v in headers.items() if k.lower() != "content-type"}
                url = nxt
                continue
            return resp.status, resp.getheader("Content-Type") or "", resp.read(HTTP_MAX_BYTES + 1)
        finally:
            conn.close()
    raise ValueError(t("too many redirects"))


def http_fetch(request, allow_local=False, deny_ports=(), cancelled=None, total=None):
    """Runs the request of an HTTP block from the PC. For safety the addresses of this PC and of the home network
    are allowed only with allow_local, and never on the deny_ports ports (LM Studio and the proxy: from the flows LM Studio
    is used only through the modules). The block's maximum time applies to every wait for the server; in all the request
    lasts at most total seconds (default: HTTP_TOTAL_MIN or 3 times as much) and stops if cancelled() becomes true.
    Returns the outputs: status, ok (sì/no), risposta (text) and the values extracted from the JSON."""
    method, url = request["method"], request["url"]
    data = request["body"].encode("utf-8") if request.get("body") is not None else None
    headers = {"User-Agent": "HomeDecideck", "Accept": "application/json, text/plain, */*"}
    headers.update({k: v for k, v in request["headers"].items() if k.lower() not in HTTP_SKIP_HEADERS})
    timeout = min(max(float(request.get("timeout") or 20), 1), 60)
    guard = rete.Guardia(total or max(HTTP_TOTAL_MIN, 3 * timeout), cancelled)
    try:
        with guard:
            status, ctype, raw = _http_exchange(method, url, data, headers, timeout, allow_local, deny_ports, guard)
    except (OSError, http.client.HTTPException, ValueError) as exc:
        if guard.motivo:
            raise ValueError(t("HTTP request {why}", why=guard.motivo)) from None
        if isinstance(exc, ValueError):
            raise
        raise ValueError(t("HTTP request failed: {error}", error=exc)) from None
    if guard.motivo:  # closed halfway through the response: read only in part
        raise ValueError(t("HTTP request {why}", why=guard.motivo))
    charset = re.search(r"charset=([\w-]+)", ctype)
    try:
        text = raw[:HTTP_MAX_BYTES].decode(charset.group(1) if charset else "utf-8", "replace")
    except LookupError:
        text = raw[:HTTP_MAX_BYTES].decode("utf-8", "replace")
    parsed = None
    if "json" in ctype or text.lstrip()[:1] in ("{", "["):
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
    outputs = {"status": status, "ok": "sì" if 200 <= status < 300 else "no", "risposta": text[:HTTP_TEXT_MAX]}  # it: stored
    if len(raw) > HTTP_MAX_BYTES:  # it is not an output to connect: the page shows it on the block
        outputs["avviso"] = t("response longer than {mb} MB: only the first MB travels on the wire",
                              mb=HTTP_MAX_BYTES // (1024 * 1024))
    for name, path in request.get("extract") or []:
        value = json_path(parsed, path) if parsed is not None else None
        outputs[name] = as_text(value) if isinstance(value, (bool, dict, list)) or value is None else value
    return outputs


def answer_text(answer):
    """Readable form that travels on a wire towards a variable: sì/no, the chosen option, the level."""
    if answer_missing(answer):
        return ""
    if answer.get("type") == "predicate":
        return "sì" if (answer.get("probability") or 0) >= 0.5 else "no"  # it: stored value
    if answer.get("type") == "choice":
        return str(answer.get("choice") or "")
    if answer.get("type") == "score":
        probs = answer.get("probabilities") or []
        i = round(answer.get("score") or 0)
        return str(probs[i]["label"]) if 0 <= i < len(probs) else ""
    return ""


def answer_value(answer):
    """Value used by the conditions: probability, chosen option or score."""
    if not isinstance(answer, dict):
        return answer  # output of an HTTP block or input field: the value as it is
    if answer.get("type") == "predicate":
        return answer.get("probability") or 0
    if answer.get("type") == "choice":
        return answer.get("choice")
    return answer.get("score") or 0


def answer_missing(answer):
    """The question got no answer (refusal, or an answer without its value): it is neither zero nor empty."""
    if not isinstance(answer, dict):
        return True
    return answer.get({"predicate": "probability", "choice": "choice", "score": "score"}.get(answer.get("type"), "")) is None


def compare(value, op, target):
    """One condition: = and ≠ like Switch and the Loop (between numbers the value counts, 200 = 200.0; in texts upper
    and lower case are the same), ≥ and < read numbers like Calculate (1.500,00 is 1500). A value that is not a number
    with ≥ and < gives false: compare_note says so."""
    if op in ("eq", "ne"):
        return comune.uguali(value, target) == (op == "eq")
    try:
        number, limit = comune.numero(value, t("the value")), comune.numero(target, t("the threshold"))
    except ValueError:
        return False
    return number >= limit if op == "gte" else number < limit


def compare_note(value, op, target):
    """The note of a condition with ≥ or < whose value is not a number ("" if not needed): it is false, but it shows."""
    if op in ("eq", "ne"):
        return ""
    try:
        comune.numero(value, "")
        return ""
    except ValueError:
        shown = str(value if value is not None else "").strip()[:60]
        return (t("\"{text}\" is not a number", text=shown) if shown else t("the value is empty, not a number")) + \
            t(": with {op} {target} the outcome is false", op=OP_TEXT.get(op, op), target=target)


def _titles(flow, templates, shown=False):
    """Readable and unique name of every node. The default ones are stored (columns of the CSV and of the results); with
    shown=True, for the messages, they are in the language of the reader. A title written by the user never changes."""
    seen, titles = {}, {}
    stored = {"start": "ingresso", "condition": "condizione", "http": "http", "output": "risultati",  # it: stored names
              "parse": "lettura", "llm": "genera", **{k: m.TITLE for k, m in TOOLS.items()}}  # it: stored names
    for node in flow["nodes"]:
        default = stored.get(node["type"])
        base = node.get("title") or (lingua.port(default) if shown and default else default) \
            or node.get("template") or node["id"]
        seen[base] = seen.get(base, 0) + 1
        titolo = base if seen[base] == 1 else f"{base}_{seen[base]}"
        while titolo in titles.values():  # already taken (by a chosen title or by another duplicate): the next free one
            seen[base] += 1
            titolo = f"{base}_{seen[base]}"
        titles[node["id"]] = titolo
    return titles


def _uscita(node, name):
    """Name of an output (or of a branch) as a message shows it: the names of the built-in blocks in the language of the
    reader, the ones written by the user (questions, fields, values to extract, cases) as they are."""
    node = node or {}
    scritti = [c[0] if isinstance(c, (list, tuple)) and c else c for key in ("fields", "extract", "cases")
               if isinstance(node.get(key), list) for c in node[key]]
    if node.get("type") == "parse" and name.removesuffix(PARSE_EXISTS) in scritti and name not in scritti:
        return t("{field}_exists", field=name.removesuffix(PARSE_EXISTS))  # as on the canvas
    return name if node.get("type") in ("module", "start") or name in scritti else lingua.port(name)


def _ingresso(node, name):
    """Name of an input as a message shows it: like _uscita. The variables of modules, requests, prompts, pages, formulas
    and bodies are the user's; the other blocks have their own inputs (INPUT or INGRESSI in the module of a tool block)."""
    node = node or {}
    tool, scritti = TOOLS.get(node.get("type")), node.get("inputs") if isinstance(node.get("inputs"), list) else ()
    suoi = (hasattr(tool, "INPUT") or hasattr(tool, "INGRESSI")) and name not in scritti  # it: attribute name
    return lingua.port(name) if name in (GATE, IMAGES) or suoi or node.get("type") in ("condition", "parse") else name


def _valori(kind, domain):
    """The possible values of an output for a message: sì/no in the language of the reader, the others as they are."""
    return ", ".join(lingua.port(v) if kind in ("predicate", "bool") else v for v in domain)


def _flow_nodes(flow, errors=None):
    """Nodes by id. The tool blocks with their fields cleaned by their module (also in a draft not saved yet);
    if they cannot be cleaned the error goes into the check and the block has no outputs (_bad)."""
    nodes = {}
    for n in flow.get("nodes", []):
        tool = TOOLS.get(n.get("type"))
        if tool:
            try:
                n = {**n, **tool.clean(n)}
            except ValueError as exc:
                if errors is not None:
                    errors.append({"node": n.get("id"), "message": str(exc)})
                n = {**n, "_bad": True}
        nodes[n["id"]] = n
    return nodes


CORPI_PROFONDITA = 3  # body flows (Loop, Video, Speech, Call) one inside the other: 3 levels at most, the same
#                       for the check (_check_corpi), the GPU plan and the run (corpo_loop)


def check_flow(flow, get_template, get_flow=None, _livello=0):
    """Checks the flow: mismatches between the outputs of the modules and the inputs (dynamic variables) of the connected
    ones, impossible conditions, cycles. With get_flow (name -> saved flow) it also checks the body flows of the blocks
    with CORPO (Loop, Video). Returns errors (they block the run), warnings and information."""
    errors, warnings, infos = [], [], []
    nodes = _flow_nodes(flow, errors)
    templates = {nid: get_template(n.get("template")) for nid, n in nodes.items() if n["type"] == "module"}
    titles = _titles(flow, templates, shown=True)  # for the messages: the stored names are in the result
    inputs = list(flow.get("inputs") or [])

    def outputs_of(nid):
        """{output: (type, possible values as text, or None if free)}"""
        node = nodes.get(nid)
        if not node:
            return {}
        if node["type"] == "start":
            return {f: ("text", None) for f in inputs}
        if node["type"] == "condition":
            return {"vero": ("gate", None), "falso": ("gate", None)}  # it: output names
        if node["type"] == "output":
            return {}  # final block: it writes to a file, it has no outputs
        if node["type"] == "parse":  # Read the response: valido, formato, then every field and field_esiste
            result = {"valido": comune.BOOL, "formato": ("choice", list(PARSE_KINDS))}
            for name, _ in node.get("fields") or []:
                result.setdefault(name, ("text", None))
                result.setdefault(name + PARSE_EXISTS, comune.BOOL)
            return result
        if node["type"] == "http":
            result = {"status": ("number", None), "ok": comune.BOOL, "risposta": ("text", None)}  # it: output names
            for name, _ in node.get("extract") or []:
                result.setdefault(name, ("text", None))
            return result
        if node["type"] == "llm":  # LLM: the text written and the tokens generated
            return {"testo": ("text", None), "token": ("number", None)}  # it: output names
        if node["type"] in TOOLS:  # tool blocks: the outputs can depend on what they receive (Merge, Switch)
            return {} if node.get("_bad") else TOOLS[node["type"]].outputs(node, tool_sources(nid))
        module = templates.get(nid)
        result = {}
        for q in (module or {}).get("questions", []):
            if q["type"] == "predicate":
                result[q["name"]] = ("predicate", [comune.SI, comune.NO])
            elif q["type"] == "choice":
                values = [c["value"] for c in q["choices"]]
                result[q["name"]] = ("choice", None if any(VAR_RE.search(v) for v in values) else values)
            else:
                result[q["name"]] = ("score", [lv["label"] for lv in q["levels"]])
        return result

    source_memo, visiting = {}, set()

    def tool_sources(nid):
        """{input: (type, values)} of the wires that enter a tool block; in a cycle it stops (the check of the cycles
        further down reports it)."""
        if nid in source_memo or nid in visiting:
            return source_memo.get(nid, {})
        visiting.add(nid)
        found = {}
        for lk in flow.get("links", []):
            if lk.get("to") == nid and lk.get("input") != GATE and lk.get("from") in nodes:
                found.setdefault(lk.get("input"), outputs_of(lk["from"]).get(lk.get("output"), ("text", None)))
        visiting.discard(nid)
        source_memo[nid] = found
        return found

    links_in, used_inputs, rifiutati = {}, set(), set()
    for link in flow.get("links", []):
        src, dst = link.get("from"), link.get("to")
        where = f"{titles.get(src, src)}.{_uscita(nodes.get(src), link.get('output'))} → " \
                f"{titles.get(dst, dst)}.{_ingresso(nodes.get(dst), link.get('input'))}"
        if src not in nodes or dst not in nodes:
            errors.append({"node": dst, "message": t("wire {where}: one end no longer exists", where=where)})
            continue
        if link.get("output") not in outputs_of(src):
            errors.append({"node": dst, "message": t("wire {where}: the output {output} no longer exists in {name}",
                                                     where=where, output=_uscita(nodes[src], link.get('output')),
                                                     name=titles[src])})
            continue
        if nodes[dst]["type"] == "start":
            errors.append({"node": dst, "message": t("wire {where}: the input of the flow receives no wires",
                                                     where=where)})
            continue
        if link.get("input") == GATE and outputs_of(src)[link["output"]][0] != "gate":
            errors.append({"node": dst, "message": t(
                "{name}: the activate input accepts only a branch (true or false of a condition, a branch of Switch), "
                "not {source}.{output}", name=titles[dst], source=titles[src], output=_uscita(nodes[src], link["output"]))})
            rifiutati.add((dst, link.get("input")))
            continue
        src_kind = outputs_of(src)[link["output"]][0]
        if link.get("input") == IMAGES:
            if nodes[dst]["type"] != "module" or src_kind != "image":
                errors.append({"node": dst, "message": t("{name}: the images input accepts only an image (the screenshot "
                                                         "of the Browser, a frame of the Video, a map of Depth...), and "
                                                         "only on modules", name=titles[dst])})
                rifiutati.add((dst, link.get("input")))
                continue
        elif src_kind == "image" and link.get("input") not in _ingressi_immagine(TOOLS.get(nodes[dst]["type"]), nodes[dst]):
            # only the fixed inputs (IMMAGINI tuple): the ones that depend on the node (function) are not listed
            accettano = ", ".join(f"{lingua.port(m.TITLE)}.{lingua.port(i)}" for m in TOOLS.values()
                                  if not callable(getattr(m, "IMMAGINI", ())) for i in getattr(m, "IMMAGINI", ()))  # it: key
            errors.append({"node": dst, "message": t(
                "wire {where}: {source}.{output} is an image: take it to the images input of a module or to an input that "
                "accepts images", where=where, source=titles[src], output=_uscita(nodes[src], link["output"]))
                + (f" ({accettano})" if accettano else "")})
            rifiutati.add((dst, link.get("input")))
            continue
        if nodes[dst]["type"] == "condition" and link.get("input") not in ("valore", GATE):  # it: input name
            errors.append({"node": dst, "message": t(
                "{name}: the input {input} does not exist, the value to check goes to {value}", name=titles[dst],
                input=_ingresso(nodes[dst], link.get("input")), value=lingua.port("valore"))})  # it: input name
            continue
        links_in.setdefault(dst, []).append(link)
        if nodes[src]["type"] == "start":
            used_inputs.add(link["output"])

    # inputs of the modules and of the HTTP and LLM blocks: every {{variable}} needs a source, only one
    for nid, node in nodes.items():
        if node["type"] not in ("module", "http", "llm"):
            continue
        if node["type"] == "http":
            tpl = {"variables": http_variables(node), "questions": []}
            _check_http(node, titles[nid], errors, infos, nid)
        elif node["type"] == "llm":
            tpl = {"variables": llm_variables(node), "questions": []}
            _check_llm(node, titles[nid], errors, infos, nid)
        else:
            tpl = templates.get(nid)
        if not tpl:
            errors.append({"node": nid, "message": t("the module '{module}' does not exist (deleted or renamed)",
                                                     module=node.get("template"))})
            continue
        incoming = [l for l in links_in.get(nid, []) if l["input"] not in (GATE, IMAGES)]
        by_var = {}
        for l in incoming:
            by_var.setdefault(l["input"], []).append(l)
        for var, ls in by_var.items():
            if var not in tpl["variables"]:
                where = {"http": t("in the request"), "llm": t("in the prompt")}.get(node["type"], t("in the module"))
                errors.append({"node": nid, "message": t("{name}: the variable {{{{{var}}}}} no longer exists {where}",
                                                         name=titles[nid], var=var, where=where)})
            elif len(ls) > 1:
                errors.append({"node": nid, "message": t("{name}: the variable {{{{{var}}}}} has {n} wires, it needs one",
                                                         name=titles[nid], var=var, n=len(ls))})
        fixed = node.get("values") or {}
        for var in tpl["variables"]:
            if var in by_var:
                l = by_var[var][0]
                kind, domain = outputs_of(l["from"]).get(l["output"], ("text", None))
                if kind == "gate":
                    errors.append({"node": nid, "message": t("{name}: {{{{{var}}}}} is connected to a branch of a "
                                                             "condition, not to a value", name=titles[nid], var=var)})
                elif domain:
                    infos.append({"node": nid, "message": t(
                        "{name}: {{{{{var}}}}} will receive {values} (from {source}.{output})", name=titles[nid], var=var,
                        values=_valori(kind, domain), source=titles[l["from"]],
                        output=_uscita(nodes[l["from"]], l["output"]))})
                    _check_dynamic_options(tpl, var, domain, titles[nid], warnings, nid)
            elif str(fixed.get(var, "")).strip():
                infos.append({"node": nid, "message": t('{name}: {{{{{var}}}}} has the fixed value "{value}"',
                                                        name=titles[nid], var=var, value=fixed[var])})
            elif var in inputs:
                used_inputs.add(var)
                infos.append({"node": nid, "message": t("{name}: {{{{{var}}}}} takes the input field with the same name",
                                                        name=titles[nid], var=var)})
            elif (nid, var) not in rifiutati:  # a refused wire already has its own error
                errors.append({"node": nid, "message": t("{name}: the variable {{{{{var}}}}} receives no value (connect "
                                                         "an output, write a fixed value or add the field to the input)",
                                                         name=titles[nid], var=var)})

    # conditions: source, compatible comparison, possible value
    for nid, node in nodes.items():
        if node["type"] != "condition":
            continue
        source = [l for l in links_in.get(nid, []) if l["input"] == "valore"]  # it: input name
        op, target = node.get("op") or "gte", node.get("value")
        if len(source) != 1:
            if not (source == [] and (nid, "valore") in rifiutati):  # it: input name; its error is already there
                errors.append({"node": nid, "message": t("{name}: connect only one output to the value input",
                                                         name=titles[nid])})
            continue
        l = source[0]
        kind, domain = outputs_of(l["from"]).get(l["output"], ("text", None))
        label = f"{titles[l['from']]}.{_uscita(nodes[l['from']], l['output'])}"
        if op not in CONDITION_OPS:
            errors.append({"node": nid, "message": t("{name}: invalid comparison", name=titles[nid])})
        elif kind == "gate":
            errors.append({"node": nid, "message": t("{name}: the value cannot be a branch of another condition",
                                                     name=titles[nid])})
        elif kind == "choice" and op in ("gte", "lt"):
            errors.append({"node": nid, "message": t("{name}: {label} is a choice, it is compared with = or ≠",
                                                     name=titles[nid], label=label)})
        elif kind == "choice" and domain and not any(comune.uguali(target, d) for d in domain):
            errors.append({"node": nid, "message": t('{name}: {label} cannot be "{target}" (it can be {values})',
                                                     name=titles[nid], label=label, target=target,
                                                     values=_valori(kind, domain))})
        elif kind == "bool" and op not in ("eq", "ne"):
            errors.append({"node": nid, "message": t("{name}: {label} is a yes/no, it is compared with = or ≠",
                                                     name=titles[nid], label=label)})
        elif kind == "bool" and comune.si_no(target) is None:
            errors.append({"node": nid, "message": t("{name}: {label} can only be yes or no", name=titles[nid],
                                                     label=label)})
        elif kind == "number" or (kind == "text" and op in ("gte", "lt")):
            if comune.leggi_numero(target) is None:
                errors.append({"node": nid, "message": t("{name}: comparing {label} with {op} needs a number",
                                                         name=titles[nid], label=label, op=OP_TEXT.get(op, op))})
            elif kind == "text":
                infos.append({"node": nid, "message": t(
                    "{name}: {label} is a text: with {op} it must contain a number (3.5 or 1,500.00), otherwise the outcome "
                    "is false", name=titles[nid], label=label, op=OP_TEXT[op])})
        elif kind in ("predicate", "score") and op in ("eq", "ne"):
            errors.append({"node": nid, "message": t("{name}: {label} is a number, it is compared with ≥ or <",
                                                     name=titles[nid], label=label)})
        elif kind in ("predicate", "score"):
            limit = comune.leggi_numero(target)
            if limit is None:
                errors.append({"node": nid, "message": t("{name}: the threshold must be a number", name=titles[nid])})
            else:
                top = 1 if kind == "predicate" else len(domain) - 1
                if not 0 <= limit <= top:
                    errors.append({"node": nid, "message": t("{name}: the threshold for {label} must be between 0 and "
                                                             "{top}", name=titles[nid], label=label, top=top)})
        gates = [lk for lk in flow.get("links", []) if lk.get("from") == nid]
        branches = {lk.get("output") for lk in gates}
        if not gates:
            warnings.append({"node": nid, "message": t("{name}: no branch connected, the condition decides nothing",
                                                       name=titles[nid])})
        else:
            for b in ("vero", "falso"):  # it: output names
                if b not in branches:
                    infos.append({"node": nid, "message": t("{name}: with outcome {outcome} nothing runs after it",
                                                            name=titles[nid], outcome=lingua.port(b))})
        for lk in gates:
            if lk.get("input") != GATE and nodes.get(lk.get("to"), {}).get("type") in ("module", "http", "output", "parse", "llm"):
                errors.append({"node": nid, "message": t("{name}: a branch must be connected to the activate input of a "
                                                         "block", name=titles[nid])})

    # Save results blocks: every column receives a wire or has a fixed value
    for nid, node in nodes.items():
        if node["type"] != "output":
            continue
        _check_output(flow, node, titles[nid], errors, infos, nid)
        columns, fixed, by_col = node.get("columns") or [], node.get("values") or {}, {}
        for l in links_in.get(nid, []):
            if l["input"] != GATE:
                by_col.setdefault(l["input"], []).append(l)
        for col, ls in by_col.items():
            if col not in columns:
                errors.append({"node": nid, "message": t("{name}: the column {col} no longer exists, remove its wire",
                                                         name=titles[nid], col=col)})
            elif len(ls) > 1:
                errors.append({"node": nid, "message": t("{name}: the column {col} has {n} wires, it needs one",
                                                         name=titles[nid], col=col, n=len(ls))})
        for col in columns:
            if col in by_col:
                l = by_col[col][0]
                if outputs_of(l["from"]).get(l["output"], ("text", None))[0] == "gate":
                    errors.append({"node": nid, "message": t("{name}: the column {col} is connected to a branch of a "
                                                             "condition, not to a value", name=titles[nid], col=col)})
                else:
                    infos.append({"node": nid, "message": t("{name}: the column {col} gets {source}.{output}",
                                                            name=titles[nid], col=col, source=titles[l['from']],
                                                            output=_uscita(nodes[l['from']], l['output']))})
            elif str(fixed.get(col, "")).strip():
                infos.append({"node": nid, "message": t('{name}: the column {col} has the fixed value "{value}"',
                                                        name=titles[nid], col=col, value=fixed[col])})
            elif (nid, col) not in rifiutati:  # a refused wire already has its own error
                errors.append({"node": nid, "message": t("{name}: the column {col} receives no value (connect an output "
                                                         "or write a fixed value)", name=titles[nid], col=col)})

    # Read the response blocks: the text to read comes from a wire, is fixed or is the testo input field
    for nid, node in nodes.items():
        if node["type"] != "parse":
            continue
        _check_parse(node, titles[nid], errors, infos, nid)
        incoming = [l for l in links_in.get(nid, []) if l["input"] != GATE]
        for l in incoming:
            if l["input"] != PARSE_INPUT:
                errors.append({"node": nid, "message": t(
                    "{name}: the input {input} does not exist, the text to read goes to {text}", name=titles[nid],
                    input=_ingresso(node, l["input"]), text=lingua.port(PARSE_INPUT))})
        source = [l for l in incoming if l["input"] == PARSE_INPUT]
        fixed = str((node.get("values") or {}).get(PARSE_INPUT, ""))
        if len(source) > 1:
            errors.append({"node": nid, "message": t("{name}: {input} has {n} wires, it needs one", name=titles[nid],
                                                     input=lingua.port(PARSE_INPUT), n=len(source))})
        elif source:
            l = source[0]
            if outputs_of(l["from"]).get(l["output"], ("text", None))[0] == "gate":
                errors.append({"node": nid, "message": t("{name}: {input} is connected to a branch of a condition, not "
                                                         "to a value", name=titles[nid], input=lingua.port(PARSE_INPUT))})
            else:
                infos.append({"node": nid, "message": t("{name}: it reads {source}.{output}", name=titles[nid],
                                                        source=titles[l['from']],
                                                        output=_uscita(nodes[l['from']], l['output']))})
        elif fixed.strip():
            infos.append({"node": nid, "message": t('{name}: it reads the fixed text "{text}"', name=titles[nid],
                                                    text=fixed[:60])})
        elif PARSE_INPUT in inputs:
            used_inputs.add(PARSE_INPUT)
            infos.append({"node": nid, "message": t("{name}: it reads the input field {field}", name=titles[nid],
                                                    field=PARSE_INPUT)})
        else:
            errors.append({"node": nid, "message": t("{name}: it receives no text to read (connect an output, for "
                                                     "example the response of an HTTP request, or write a fixed text)",
                                                     name=titles[nid])})

    # tool blocks (strumenti/ package): here the wires (existing input, only one, never a branch as a value),
    # the rest is checked by the module of the block
    tool_srcs = {}
    for nid, node in nodes.items():
        tool = TOOLS.get(node["type"])
        if not tool or node.get("_bad"):
            continue
        names, by_input, sources = tool.inputs(node), {}, {}
        for l in links_in.get(nid, []):
            if l["input"] != GATE:
                by_input.setdefault(l["input"], []).append(l)
        for name, ls in by_input.items():
            if name not in names:
                errors.append({"node": nid, "message": t("{name}: the input {input} no longer exists, remove its wire",
                                                         name=titles[nid], input=_ingresso(node, name))})
            elif len(ls) > 1:
                errors.append({"node": nid, "message": t("{name}: the input {input} has {n} wires, it needs one",
                                                         name=titles[nid], input=_ingresso(node, name), n=len(ls))})
            elif outputs_of(ls[0]["from"])[ls[0]["output"]][0] == "gate":
                errors.append({"node": nid, "message": t("{name}: {input} is connected to a branch, not to a value",
                                                         name=titles[nid], input=_ingresso(node, name))})
                rifiutati.add((nid, name))
            else:
                sources[name] = outputs_of(ls[0]["from"])[ls[0]["output"]]
                infos.append({"node": nid, "message": t(
                    "{name}: {input} receives {source}.{output}", name=titles[nid], input=_ingresso(node, name),
                    source=titles[ls[0]["from"]], output=_uscita(nodes[ls[0]["from"]], ls[0]["output"]))})
        fixed = node.get("values") or {}
        used_inputs.update(n for n in names if n not in by_input and not str(fixed.get(n, "")).strip() and n in inputs)
        tool_srcs[nid] = sources
        # for the check of the block an input with a refused wire looks connected (text): its error is already there
        visti = {**{n: ("text", None) for (d, n) in rifiutati if d == nid and n in names}, **sources}
        for level, message in tool.check(node, titles[nid], visti, fixed, inputs):
            {"error": errors, "warning": warnings, "info": infos}[level].append({"node": nid, "message": message})
        if tool.BRANCHES and not any(lk.get("from") == nid for lk in flow.get("links", [])):
            warnings.append({"node": nid, "message": t("{name}: no branch connected, it decides nothing",
                                                       name=titles[nid])})

    # several branches of the same block on the same activate input: only one is taken, the block would never start
    for nid, ls in links_in.items():
        branches = {}
        for l in ls:
            if l["input"] == GATE:
                branches.setdefault(l["from"], set()).add(l["output"])
        for src, outs in branches.items():
            if len(outs) > 1:
                errors.append({"node": nid, "message": t(
                    "{name}: its activate input receives several branches of {source} ({branches}): only one is taken, it "
                    "would never run", name=titles[nid], source=titles[src],
                    branches=", ".join(_uscita(nodes[src], o) for o in sorted(outs)))})

    # order of execution and cycles
    order, state = [], {}

    def visit(nid, path):
        if state.get(nid) == "done":
            return True
        if state.get(nid) == "visiting":
            errors.append({"node": nid, "message": t("cycle: {path}", path=" → ".join(
                titles.get(p, p) for p in path + [nid]))})
            return False
        state[nid] = "visiting"
        ok = all(visit(l["from"], path + [nid]) for l in links_in.get(nid, []))
        state[nid] = "done"
        order.append(nid)
        return ok
    for nid in nodes:
        if not visit(nid, []):
            break

    # branches: data from a node that can be skipped to a node that cannot
    gates = {}

    def gates_of(nid):
        """Conditions (id, branch) the execution of the node depends on, indirectly too. Every node is computed
        once: without this, the time doubled at every condition + Merge pair in a row. There are no cycles here."""
        if nid in gates:
            return gates[nid]
        result = set()
        tool = TOOLS.get(nodes[nid]["type"])
        lenient = getattr(tool, "LENIENT", False)  # Merge joins the branches: it depends only on the ones common to all
        for l in links_in.get(nid, []):
            if l["input"] == GATE:
                result.add((l["from"], l["output"]))
            if not lenient or l["input"] == GATE:
                result |= gates_of(l["from"])
        if lenient:
            per_ingresso = []
            for nome in tool.inputs(nodes[nid]):
                fili = [l for l in links_in.get(nid, []) if l["input"] == nome]
                # an input without a wire (fixed value or field) is always there: no branch in common
                per_ingresso.append(gates_of(fili[0]["from"]) if fili else set())
            if per_ingresso:
                result |= set.intersection(*per_ingresso)
        gates[nid] = result
        return result
    if not errors:  # with cycles or broken wires this check makes no sense
        direct = {nid: {(l["from"], l["output"]) for l in ls if l["input"] == GATE} for nid, ls in links_in.items()}
        for nid, ls in links_in.items():
            if getattr(TOOLS.get(nodes[nid]["type"]), "LENIENT", False):
                continue  # Merge runs if at least one input arrives: its skipped branches do not make it skip
            for l in ls:
                if l["input"] == GATE or nodes[l["from"]]["type"] == "start":
                    continue
                hidden = sorted(g for g in gates_of(l["from"]) if g not in direct.get(nid, set()))
                if hidden:
                    cond, branch = hidden[0]
                    warnings.append({"node": nid, "message": t(
                        "{name}: it receives {source}.{output}, which exists only when {condition} is {branch}; otherwise "
                        "{name} is skipped too", name=titles[nid], source=titles[l["from"]],
                        output=_uscita(nodes[l["from"]], l["output"]), condition=titles[cond],
                        branch=_uscita(nodes[cond], branch))})
    for field in inputs:
        if field not in used_inputs:
            warnings.append({"node": "start", "message": t("the input field {field} is not used by any module",
                                                           field=field)})
    if get_flow:
        errori_corpi, avvisi_corpi = _check_corpi(flow, nodes, titles, get_template, get_flow, _livello)
        errors.extend(errori_corpi)
        warnings.extend(avvisi_corpi)
    domains = {f"{nid}.{o}": d for nid in nodes for o, (k, d) in outputs_of(nid).items() if d}
    return {"errors": errors, "warnings": warnings, "infos": infos, "order": order if not errors else [],
            "titles": _titles(flow, templates), "domains": domains,
            "uscite": {nid: list(outputs_of(nid)) for nid in nodes},  # it: key
            **({"sources": tool_srcs} if tool_srcs else {}),
            # only for whoever checks a body (_check_corpi): which branches every block depends on
            **({"rami": {nid: sorted(gates_of(nid)) for nid in order}} if _livello and not errors else {})}


def _finali_insieme(corpo, rami):
    """The final blocks of a body (no outgoing wire, except towards Save results) that can all run in the
    same execution: the ones on different branches of the same condition cannot, there the output is only one anyway."""
    tipi = {n["id"]: n["type"] for n in corpo["nodes"]}
    con_seguito = {l["from"] for l in corpo["links"] if tipi.get(l["to"]) != "output"}
    finali = [nid for nid in rami if tipi[nid] not in ("start", "output") and nid not in con_seguito]

    def alternativi(a, b):
        return any(ca == cb and ra != rb for ca, ra in rami[a] for cb, rb in rami[b])
    return [a for a in finali if any(a != b and not alternativi(a, b) for b in finali)]


def _avvisi_uscite(node, campi, corpo, sotto, chi):
    """Warnings on the chosen outputs of a body: the ones on a branch that may not be taken (they arrive empty) and,
    without a choice, several final blocks (only one comes out)."""
    avvisi, rami, titoli = [], sotto["rami"], _titles(corpo, {}, shown=True)
    nodi = {n["id"]: n for n in corpo["nodes"]}
    for campo in campi[1:]:
        rif = str(node.get(campo) or "").strip()
        bid, punto, uscita = rif.partition(".")
        con = [bid] if punto else [b for b, u in sotto["uscite"].items() if rif in u] if rif else []  # it: key
        if len(con) == 1 and rami.get(con[0]):
            cond, ramo = rami[con[0]][0]
            avvisi.append(t(
                '{name}: "{output}" of the body "{body}" comes out only when {condition} is {branch}; the other times it '
                "arrives empty", name=chi, output=rif, body=corpo["name"], condition=titoli[cond],
                branch=_uscita(nodi[cond], ramo)))
    if len(campi) > 1 and not str(node.get(campi[1]) or "").strip():
        finali = [b for b in _finali_insieme(corpo, rami) if sotto["uscite"].get(b)]  # it: key
        if len(finali) > 1:
            avvisi.append(t(
                '{name}: the body "{body}" ends with {n} blocks ({blocks}) and without "Output of the flow" only {last} '
                "comes out: for another one write for example {example}", name=chi, body=corpo["name"], n=len(finali),
                blocks=", ".join(titoli[b] for b in finali), last=titoli[finali[-1]],
                example=f"{finali[0]}.{sotto['uscite'][finali[0]][0]}"))  # it: key
    return avvisi


def _check_corpi(flow, nodes, titles, get_template, get_flow, livello):
    """(errors, warnings) of the body flows (blocks with CORPO in their module: Loop, Video, Speech, Call): the body
    exists, it is not the flow itself, it has no errors, the chosen outputs (id.output or only the name) exist; a warning for
    every input field of the body that the block does not pass (neither among its inputs nor among the ones it gives by
    itself, CORPO_DA). Bodies inside bodies up to CORPI_PROFONDITA levels."""
    errori, avvisi = [], []
    for nid, node in nodes.items():
        campi = getattr(TOOLS.get(node["type"]), "CORPO", ())
        nome = str(node.get(campi[0]) or "").strip() if campi else ""
        if not nome:
            continue
        if nome == flow.get("name"):
            errori.append({"node": nid, "message": t('{name}: the body cannot be the flow "{flow}" that contains it',
                                                     name=titles[nid], flow=nome)})
            continue
        corpo = get_flow(nome)
        if not corpo:
            errori.append({"node": nid, "message": t('{name}: the body flow "{flow}" is not among the saved flows',
                                                     name=titles[nid], flow=nome)})
            continue
        if livello + 1 > CORPI_PROFONDITA:
            errori.append({"node": nid, "message": t("{name}: too many bodies one inside the other ({n} levels at most)",
                                                     name=titles[nid], n=CORPI_PROFONDITA)})
            continue
        sotto = check_flow(corpo, get_template, get_flow, livello + 1)
        if sotto["errors"]:
            errori.append({"node": nid, "message": t('{name}: the body "{flow}" has errors: {error}', name=titles[nid],
                                                     flow=nome, error=sotto['errors'][0]['message'])})
            continue
        for campo in campi[1:]:
            rif = str(node.get(campo) or "").strip()
            bid, punto, uscita = rif.partition(".")
            if punto and uscita not in sotto["uscite"].get(bid, ()):  # it: key
                errori.append({"node": nid, "message": t('{name}: "{output}" is not an output of the body "{flow}"',
                                                         name=titles[nid], output=rif, flow=nome)})
            elif rif and not punto and not any(rif in u for u in sotto["uscite"].values()):  # it: key
                errori.append({"node": nid, "message": t('{name}: no block of the body "{flow}" has the output '
                                                         '"{output}"', name=titles[nid], flow=nome, output=rif)})
        avvisi += [{"node": nid, "message": m} for m in _avvisi_uscite(node, campi, corpo, sotto, titles[nid])]
        passati = set(node.get("inputs") or ()) | set(getattr(TOOLS.get(node["type"]), "CORPO_DA", ()))
        for campo in corpo.get("inputs") or ():
            if campo not in passati:
                avvisi.append({"node": nid, "message": t('{name}: the body "{flow}" has the input field "{field}", but '
                                                         "the block does not pass it (it arrives empty): add the input "
                                                         "{field} to the block", name=titles[nid], flow=nome,
                                                         field=campo)})
    return errori, avvisi


def _check_http(node, title, errors, infos, nid):
    """Configuration of an HTTP block: address, JSON body, names of the values to extract."""
    url = (node.get("url") or "").strip()
    if not url:
        errors.append({"node": nid, "message": t("{name}: write the address of the request", name=title)})
    elif not (re.match(r"https?://[^/\s]", url, re.I) or VAR_RE.match(url)):
        errors.append({"node": nid, "message": t("{name}: the address must start with http:// or https://", name=title)})
    else:
        infos.append({"node": nid, "message": f"{title}: {node.get('method') or 'GET'} {url}"})
    if node.get("method") in HTTP_BODY_METHODS and node.get("body_type") == "json" and (node.get("body") or "").strip() \
            and not _whole_var(node["body"]):  # only {{name}}: the JSON arrives ready, it is checked when it runs
        try:
            json.loads(node["body"])
        except ValueError as exc:
            errors.append({"node": nid, "message": t("{name}: the JSON body is not valid ({error}, line {line}). The "
                                                     '{{{{variables}}}} go between quotes: "{{{{name}}}}"', name=title,
                                                     error=exc.msg, line=exc.lineno)})
    for text in _http_strings(node):
        for m in HTTP_ANY_RE.finditer(text):
            inner = m.group(1).strip()
            ok = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\s*(?:\|\s*([A-Za-z0-9_]+))?", inner)
            if not ok:
                errors.append({"node": nid, "message": t('{name}: "{{{{{variable}}}}}" is not a valid variable (letters, '
                                                         "numbers and _, e.g. {{{{customer}}}} or {{{{customer|url}}}})",
                                                         name=title, variable=inner)})
            elif ok.group(2) and ok.group(2) not in HTTP_FILTERS:
                errors.append({"node": nid, "message": t('{name}: unknown encoding "{encoding}" in {{{{{variable}}}}} '
                                                         "(use {encodings})", name=title, encoding=ok.group(2),
                                                         variable=inner, encodings=', '.join(HTTP_FILTERS))})
    seen = set(HTTP_OUTPUTS)
    for name, path in node.get("extract") or []:
        if not NAME_RE.match(name):
            errors.append({"node": nid, "message": t('{name}: the name "{value}" of a value to extract must have only '
                                                     "letters, numbers and _", name=title, value=name)})
        elif name in seen:
            errors.append({"node": nid, "message": t("{name}: there is already an output {value}, choose another name",
                                                     name=title, value=name)})
        elif not path.strip():
            errors.append({"node": nid, "message": t("{name}: write where {value} is in the response (e.g. data.name)",
                                                     name=title, value=name)})
        seen.add(name)


def _check_llm(node, title, errors, infos, nid):
    """Configuration of an LLM block: prompt, well written {{variables}}, limits of the numbers."""
    if not str(node.get("prompt") or "").strip():
        errors.append({"node": nid, "message": t("{name}: write the prompt, that is what to ask the model", name=title)})
    else:
        model = node.get("model") or t("the default LLM")
        infos.append({"node": nid, "message": t("{name}: it writes with {model}, at most {n} tokens", name=title,
                                                model=model, n=node.get('max_tokens') or LLM_DEFAULT_TOKENS)})
    for text in (node.get("system") or "", node.get("prompt") or ""):
        for m in HTTP_ANY_RE.finditer(text):
            if not re.fullmatch(r"\s*[A-Za-z_][A-Za-z0-9_]*\s*", m.group(1)):
                errors.append({"node": nid, "message": t('{name}: "{{{{{variable}}}}}" is not a valid variable (letters, '
                                                         "numbers and _, e.g. {{{{message}}}})", name=title,
                                                         variable=m.group(1).strip())})


def _check_parse(node, title, errors, infos, nid):
    """Configuration of a Read the response block: format, names of the fields (different from each other and from the
    other outputs, counting the name_esiste outputs too) and well written paths."""
    if (node.get("format") or "auto") not in PARSE_FORMATS:
        errors.append({"node": nid, "message": t("{name}: invalid format (auto, json or form)", name=title)})
    fields = node.get("fields") or []
    if not fields:
        infos.append({"node": nid, "message": t("{name}: no field to read, only {valid} and {format} come out",
                                                name=title, valid=lingua.port('valido'), format=lingua.port('formato'))})
    names, taken = set(), set(PARSE_OUTPUTS)
    for name, path in fields:
        path = str(path or "").strip()
        clash = next((o for o in (name, name + PARSE_EXISTS) if o in taken), None)
        if not NAME_RE.match(name):
            errors.append({"node": nid, "message": t('{name}: the name "{field}" of a field must have only letters, '
                                                     "numbers and _, without spaces and without a number at the start",
                                                     name=title, field=name)})
        elif name in names:
            errors.append({"node": nid, "message": t("{name}: there are two fields {field}, the names must be different",
                                                     name=title, field=name)})
        elif clash:
            errors.append({"node": nid, "message": t("{name}: there is already an output {output}, choose another name "
                                                     "for the field {field}", name=title, output=clash, field=name)})
        elif path and not PARSE_PATH_RE.match(path):
            errors.append({"node": nid, "message": t('{name}: the path "{path}" of {field} is not valid (e.g. ticket.id, '
                                                     "list[0].name, list[-1]; empty = the whole text that was read)",
                                                     name=title, path=path, field=name)})
        names.add(name)
        taken |= {name, name + PARSE_EXISTS}


def output_file(flow, node):
    """File name (without extension) of a Save results block: the written one, otherwise the name of the flow."""
    return str(node.get("file") or "").strip() or str(flow.get("name") or "").strip() or "risultati"  # it: file name


def _check_output(flow, node, title, errors, infos, nid):
    """Configuration of a Save results block: file name, format, names of the columns."""
    base, fmt = output_file(flow, node), node.get("format") or "csv"
    if not OUTPUT_FILE_RE.match(base):
        errors.append({"node": nid, "message": t('{name}: file name "{file}": only letters, numbers, _ and - (64 at '
                                                 "most, without extension)", name=title, file=base)})
    elif base.upper() in WINDOWS_RESERVED:
        errors.append({"node": nid, "message": t('{name}: "{file}" is a name reserved by Windows, choose another one',
                                                 name=title, file=base)})
    else:
        infos.append({"node": nid, "message": t("{name}: every run adds a row to risultati/{file} on the PC",
                                                name=title, file=f"{base}.{fmt}")})
    if fmt not in OUTPUT_FORMATS:
        errors.append({"node": nid, "message": t("{name}: invalid file format (csv or jsonl)", name=title)})
    columns = node.get("columns") or []
    if not columns:
        errors.append({"node": nid, "message": t("{name}: add at least one column (pull a wire onto + new column)",
                                                 name=title)})
    seen = set()
    for col in columns:
        if not OUTPUT_COLUMN_RE.match(col):
            errors.append({"node": nid, "message": t('{name}: the column "{col}" must have only letters, numbers and _ '
                                                     "and must not start with a number", name=title, col=col)})
        elif col == OUTPUT_TIME:
            errors.append({"node": nid, "message": t("{name}: {col} is the column with date and time, choose another "
                                                     "name", name=title, col=OUTPUT_TIME)})
        elif col in seen:
            errors.append({"node": nid, "message": t("{name}: there are two columns {col}, the names must be different",
                                                     name=title, col=col)})
        seen.add(col)


def _check_dynamic_options(template, var, domain, title, warnings, nid):
    """Options with {{var}}: with the possible values put in, they must not become equal to other options."""
    for q in template["questions"]:
        items = q.get("choices") or q.get("levels") or []
        field = "value" if q["type"] == "choice" else "label"
        if not any(f"{{{{{var}}}}}" in o[field].replace(" ", "") for o in items):
            continue
        for value in domain:
            names = [substitute(o[field], {var: value}) for o in items]
            dupes = sorted({n for n in names if names.count(n) > 1})
            if dupes:
                warnings.append({"node": nid, "message": t(
                    "{name}.{question}: with {{{{{var}}}}} = {value} the options repeat ({options})", name=title,
                    question=q["name"], var=var, value=value, options=", ".join(dupes))})


def _link_raw(nodes, done, link):
    """Value that arrives from a wire: input field, output of an HTTP or Read the response block, answer of a module."""
    entry, kind = done[link["from"]], nodes[link["from"]]["type"]
    if kind == "start":
        return entry["values"].get(link["output"], "")
    if kind in ("http", "parse", "llm") or kind in TOOLS:
        return entry["outputs"].get(link["output"], "")
    answer = entry["answers"].get(link["output"])
    if answer_missing(answer):
        raise ValueError(t('the model did not answer the question "{question}"', question=link['output']))
    return answer


def _link_text(nodes, done, link):
    """The value of a wire as text for a {{variable}}: of a module the answer in words (sì, the option, the level)."""
    value = _link_raw(nodes, done, link)
    return answer_text(value) if nodes[link["from"]]["type"] == "module" else as_text(value)


def branch_open(src_node, src_done, output):
    """Is the output branch of a condition (vero/falso) or of a block with branches (Switch) the one that was taken?"""
    if src_node["type"] == "condition":
        return src_done.get("result") == (output == "vero")  # it: output name
    return src_done.get("branch") == output


def _accepts_kw(fn, name):
    """True if fn accepts the argument by name (decide of the proxy: modulo=; the ones of the tests have 4 arguments)."""
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    return name in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())


def _ingressi_immagine(tool, node):
    """The inputs of a tool block that accept an image wire: IMMAGINI is a tuple or a function of the node
    (e.g. Merge in first mode: all of its inputs)."""
    imm = getattr(tool, "IMMAGINI", ())  # it: key
    return tuple(imm(node) if callable(imm) else imm)


def _variabile_breve(testo):
    """The value of an input as it appears in the events: an image (data URL) becomes "image/png (N KB)"."""
    if testo.startswith("data:") and ";base64," in testo[:80]:
        return f"{testo.split(';', 1)[0][5:]} ({len(testo) * 3 // 4 // 1024} KB)"
    return testo


def _errori_coperti(nodes, links_in, done):
    """Failed blocks that the flow made up for by itself: further on, a "first available" Merge (riserva in its
    module) went on with another input. Whoever runs the flow as a body does not count them as failed."""
    verso = {}
    for ls in links_in.values():
        for l in ls:
            verso.setdefault(l["from"], []).append(l)
    coperti = []
    for nid, res in done.items():
        coda, visti = [nid] if res["status"] == "error" else [], set()
        while coda:
            for l in verso.get(coda.pop(), ()):
                dst = l["to"]
                riserva = getattr(TOOLS.get(nodes[dst]["type"]), "riserva", None)
                stato = done.get(dst, {}).get("status")
                if l["input"] != GATE and riserva and riserva(nodes[dst]) and stato == "done":
                    coperti.append(nid)
                    coda = []
                    break
                if stato == "skipped" and dst not in visti:
                    visti.add(dst)
                    coda.append(dst)
    return coperti


FLUSSO_FERMATO = N_("flow stopped")


class _Fermato(Exception):
    """The work was waiting in a thread when the flow was stopped: it did not start."""


def _errore_strumento(exc, log=None):
    """An unexpected error of a tool block becomes the error of that block (the flow goes on, as with
    ValueError) instead of stopping the whole run; the detail goes to the log, the page gets no paths of the PC."""
    if log:
        with lingua.request(None):  # the log is the owner's: the program's language
            log(t("tool block: unexpected error {error}", error=repr(exc)))
    testo = (str(exc).strip().splitlines() or [""])[0][:200]
    testo = re.sub(r"[A-Za-z]:[\\/][^\s'\"]*", "…", testo)
    return t("unexpected error of the block ({what})", what=type(exc).__name__ + (': ' + testo if testo else ''))


def run_flow(flow, inputs, get_template, decide, fetch=None, parallel=FLOW_PARALLEL, save=None, generate=None, tool_ctx=None):
    """Runs the flow and produces events (for the animation in the page and for the API). The blocks that do not depend
    on each other start together, up to parallel at a time: LM Studio evaluates them at the same time in the parallel
    slots of the model. decide(model, state, questions, images) -> answers; fetch(request) -> HTTP outputs;
    save(request) -> {"file", "row", "rows"} for the Save results blocks (see save_output_row);
    generate(chat request) -> {"testo", "token", "model"} for the LLM blocks.
    tool_ctx: for the slow tool blocks (THREADED, e.g. Browser) the policy of the addresses {allow_local,
    deny_ports, log, browser_idle, browser_tabs}. If is_cancelled() becomes true the blocks not started yet are skipped
    (the running ones finish): this holds inside the body flows too.
    The done event also carries order (the order of the blocks in the flow, not the one in which they finished) and, if
    there are any, coperti (the errors made up for by a Merge, see _errori_coperti).
    If decide accepts modulo=, it also receives the saved module (speed of the modules: questions in parallel groups), and
    with insieme= how many module and LLM blocks run together with it (with others running the questions are not split)."""
    try:
        check = check_flow(flow, get_template)
    except ValueError as exc:  # the module store cannot be read (TemplateStore._load)
        yield {"event": "error", "message": str(exc)}
        return
    with_module, with_together = _accepts_kw(decide, "modulo"), _accepts_kw(decide, "insieme")  # it: key
    if check["errors"]:
        yield {"event": "error", "message": t("the flow has errors: {errors}",
                                              errors="; ".join(e["message"] for e in check["errors"][:3])),
               "check": check}
        return
    nodes = _flow_nodes(flow)
    titles, nomi = check["titles"], _titles(flow, {}, shown=True)  # columns of the row, names for the messages
    links_in = {}
    for link in flow["links"]:
        links_in.setdefault(link["to"], []).append(link)
    fields = list(flow.get("inputs") or [])
    images = list((inputs or {}).get("@images") or [])  # the images stay a list, they do not become text
    # bodies of the same Video that run together with this one: their evaluations count in "insieme"
    insieme_fuori = int((inputs or {}).get("@insieme") or 0)
    # the API can also send something that is not a text: true becomes sì, an object its JSON (not the way of Python)
    inputs = {k: as_text(v) for k, v in (inputs or {}).items() if k not in ("@images", "@insieme")}
    done, started = {}, {}

    def took(nid):
        """Milliseconds since the block started (running event)."""
        return round((time.monotonic() - started.get(nid, time.monotonic())) * 1000, 1)

    def tool_arrived(node, nid):
        """Available inputs of a tool block: the raw value from the wires of the blocks that ran, otherwise
        (without a wire) the fixed value or the input field with the same name."""
        arrived, tool = {}, TOOLS[node["type"]]
        for name in tool.inputs(node):
            link = next((l for l in links_in.get(nid, []) if l["input"] == name), None)
            if link:
                if done.get(link["from"], {}).get("status") == "done":
                    try:
                        arrived[name] = _link_raw(nodes, done, link)
                    except ValueError:  # a question without an answer: for Merge it is an input that did not arrive
                        if not tool.LENIENT:
                            raise
            elif str((node.get("values") or {}).get(name, "")).strip():
                arrived[name] = str(node["values"][name])
            elif name in inputs:
                arrived[name] = inputs[name]
        return arrived
    yield {"event": "start", "order": check["order"]}
    deps = {nid: {l["from"] for l in links_in.get(nid, [])} for nid in nodes}
    waiting = list(check["order"])
    running = {}  # work in progress -> (id, variables, HTTP request or None)
    workers = max(1, min(int(parallel or 1), FLOW_MAX_PARALLEL))
    pool = ThreadPoolExecutor(max_workers=workers)
    fermato = (tool_ctx or {}).get("is_cancelled") or (lambda: False)

    @lingua.carry
    def nel_thread(funzione, *args, **kw):
        if fermato():
            raise _Fermato()
        return funzione(*args, **kw)
    try:
        while waiting or running:
            if fermato():  # nothing new: neither the waiting blocks nor the ones queued in the threads
                fermi = waiting + [running.pop(job)[0] for job in list(running) if job.cancel()]
                waiting = []
                for nid in fermi:
                    done[nid] = {"status": "skipped", "reason": t(FLUSSO_FERMATO)}
                    yield {"event": "node", "id": nid, **done[nid]}
                if not running:
                    break
            progressed = False
            modules = []  # module blocks ready in this round: they start together at the end of the round (see insieme)
            for nid in [n for n in waiting if deps[n] <= done.keys()]:  # ready: everything they depend on has finished
                waiting.remove(nid)
                progressed = True
                node = nodes[nid]
                if node["type"] == "start":
                    done[nid] = {"status": "done", "values": {f: inputs.get(f, "") for f in fields}}
                    yield {"event": "node", "id": nid, "status": "done", "values": done[nid]["values"]}
                    continue
                reason = None
                tool = TOOLS.get(node["type"])
                for l in links_in.get(nid, []):
                    src = done.get(l["from"], {})
                    if tool and tool.LENIENT and l["input"] != GATE:
                        continue  # Merge: the skipped branches count as empty, one input is enough (below)
                    if src.get("status") != "done":
                        reason = t("{name} did not run", name=nomi[l['from']])
                    elif l["input"] == GATE and not branch_open(nodes[l["from"]], src, l["output"]):
                        if nodes[l["from"]]["type"] != "condition":
                            reason = t("{name} took the branch {branch}", name=nomi[l["from"]],
                                       branch=_uscita(nodes[l["from"]], src.get("branch")))
                        elif l["output"] == "vero":  # it: output name
                            reason = t("{name} is false", name=nomi[l["from"]])
                        else:
                            reason = t("{name} is true", name=nomi[l["from"]])
                    if reason:
                        break
                if not reason and tool and tool.LENIENT and tool.inputs(node) and not tool_arrived(node, nid):
                    reason = t("no input arrived ({blocks})", blocks=", ".join(
                        t("{name} did not run##short", name=nomi[l["from"]])
                        for l in links_in.get(nid, []) if l["input"] != GATE))
                if reason:
                    done[nid] = {"status": "skipped", "reason": reason}
                    yield {"event": "node", "id": nid, "status": "skipped", "reason": reason}
                    continue
                started[nid] = time.monotonic()  # duration of every block (ms in the events: the history uses it)
                yield {"event": "node", "id": nid, "status": "running"}
                try:
                    if node["type"] == "condition":
                        l = next(l for l in links_in[nid] if l["input"] == "valore")  # it: input name
                        value = answer_value(_link_raw(nodes, done, l))
                        result = compare(value, node.get("op") or "gte", node.get("value"))
                        note = compare_note(value, node.get("op") or "gte", node.get("value"))
                        done[nid] = {"status": "done", "result": result, "value": value, "ms": took(nid),
                                     **({"avviso": note} if note else {})}
                        yield {"event": "node", "id": nid, **done[nid]}
                        continue
                    if tool:  # usually only calculation, here like a condition; the slow ones (THREADED) in the thread
                        arrived = tool_arrived(node, nid)
                        variables = {k: _variabile_breve(as_text(answer_text(v) if isinstance(v, dict) else v))
                                     for k, v in arrived.items()}
                        if getattr(tool, "THREADED", False):  # e.g. Browser: seconds of work, the other branches go on
                            # the images of THIS run (the photo of Run, the frame of the Video in the body)
                            running[pool.submit(nel_thread, tool.run, node, arrived, check.get("sources", {}).get(nid, {}),
                                                {**(tool_ctx or {}), "immagini": images}  # it: key
                                                )] = (nid, variables, None)
                            continue
                        try:
                            result = tool.run(node, arrived, check.get("sources", {}).get(nid, {}))
                        except (ValueError, KeyError, StopIteration):
                            raise
                        except Exception as exc:  # a block does not stop the flow: it becomes its error
                            raise ValueError(_errore_strumento(exc, (tool_ctx or {}).get("log"))) from None
                        done[nid] = {"status": "done", **({"branch": result["branch"], "value": result["value"]} if tool.BRANCHES
                                                         else {"outputs": result}),
                                     "variables": variables, "ms": took(nid)}
                        yield {"event": "node", "id": nid, **done[nid]}
                        continue
                    if node["type"] == "parse":  # Read the response: only calculation, here like a condition (no thread)
                        link = next((l for l in links_in.get(nid, []) if l["input"] == PARSE_INPUT), None)
                        if link:
                            text = _link_text(nodes, done, link)
                        elif str((node.get("values") or {}).get(PARSE_INPUT, "")).strip():
                            text = str(node["values"][PARSE_INPUT])
                        else:
                            text = inputs.get(PARSE_INPUT, "")
                        outputs = parse_outputs(text, node.get("format") or "auto", node.get("fields") or [])
                        done[nid] = {"status": "done", "outputs": outputs, "variables": {PARSE_INPUT: text[:PARSE_ECHO_MAX]},
                                     "chars": len(text), "ms": took(nid)}
                        yield {"event": "node", "id": nid, **done[nid]}
                        continue
                    if node["type"] == "output":  # one row: the answers as the variables receive them (sì/no, option, level)
                        if not save:
                            raise ValueError(t("saving the results is not available here"))
                        values = {}
                        for col in node.get("columns") or []:
                            link = next((l for l in links_in.get(nid, []) if l["input"] == col), None)
                            if link and nodes[link["from"]]["type"] == "module":
                                values[col] = answer_text(done[link["from"]]["answers"].get(link["output"]))
                            elif link:
                                values[col] = as_text(_link_raw(nodes, done, link))
                            else:
                                values[col] = str((node.get("values") or {}).get(col, ""))
                        request = {"file": output_file(flow, node), "format": node.get("format") or "csv",
                                   "row": {OUTPUT_TIME: time.strftime("%Y-%m-%d %H:%M:%S"), **values}}
                        running[pool.submit(nel_thread, save, request)] = (nid, values, None)
                        continue
                    template = get_template(node["template"]) if node["type"] == "module" else \
                        {"variables": llm_variables(node) if node["type"] == "llm" else http_variables(node)}
                    values = {}
                    for var in template["variables"]:
                        link = next((l for l in links_in.get(nid, []) if l["input"] == var), None)
                        if link:
                            values[var] = _link_text(nodes, done, link)
                        elif str((node.get("values") or {}).get(var, "")).strip():
                            values[var] = str(node["values"][var])
                        else:
                            values[var] = inputs.get(var, "")
                    # the values are prepared here; only the call (LM Studio or HTTP) goes to the thread
                    if node["type"] == "http":
                        if not fetch:
                            raise ValueError(t("HTTP requests are not available here"))
                        request = http_build(node, values)
                        running[pool.submit(nel_thread, fetch, request)] = (nid, values, request)
                    elif node["type"] == "llm":
                        if not generate:
                            raise ValueError(t("generative models are not available here"))
                        request = llm_build(node, values)
                        running[pool.submit(nel_thread, generate, request)] = (nid, values, request)
                    else:
                        state, questions = fill_template(template, values, {})
                        shots = [_link_raw(nodes, done, l) for l in links_in.get(nid, []) if l["input"] == IMAGES]
                        imgs = images + [s for s in shots if isinstance(s, str) and s.startswith("data:image/")]
                        modules.append((nid, values, (node.get("model") or template["model"], state, questions, imgs),
                                        template))
                except (ValueError, KeyError, StopIteration) as exc:
                    done[nid] = {"status": "error", "reason": str(exc), "ms": took(nid)}
                    yield {"event": "node", "id": nid, **done[nid]}
            if modules:  # how many blocks that use the GPU run together: these plus the module and LLM ones already running
                together = min(workers, len(modules) + insieme_fuori + sum(1 for n, _, _ in running.values()
                                                                          if nodes[n]["type"] in ("module", "llm")))
                for nid, values, args, template in modules:
                    extra = {"modulo": template} if with_module else {}  # it: key
                    if with_together:
                        extra["insieme"] = together
                    running[pool.submit(nel_thread, decide, *args, **extra)] = (nid, values, None)
            if not running:
                if not progressed:
                    break  # it does not happen with a valid order: it avoids spinning for nothing
                continue
            finished, _ = wait(list(running), return_when=FIRST_COMPLETED)
            for job in finished:
                nid, values, request = running.pop(job)
                try:
                    result = job.result()
                except _Fermato:
                    done[nid] = {"status": "skipped", "reason": t(FLUSSO_FERMATO)}
                    yield {"event": "node", "id": nid, **done[nid]}
                    continue
                except (ValueError, KeyError, StopIteration) as exc:
                    done[nid] = {"status": "error", "reason": str(exc), "ms": took(nid)}
                    yield {"event": "node", "id": nid, **done[nid]}
                    continue
                except Exception as exc:  # slow tool blocks: as above
                    if nodes[nid]["type"] in TOOLS:
                        reason = _errore_strumento(exc, (tool_ctx or {}).get("log"))
                    elif isinstance(exc, (OSError, http.client.HTTPException)):  # no answer from the server: an error of
                        reason = t("LM Studio cannot be reached: {error}", error=exc)  # this block, the others go on
                    else:
                        raise
                    done[nid] = {"status": "error", "reason": reason, "ms": took(nid)}
                    yield {"event": "node", "id": nid, **done[nid]}
                    continue
                if nodes[nid]["type"] == "output":
                    done[nid] = {"status": "done", "saved": result, "variables": values, "ms": took(nid)}
                elif nodes[nid]["type"] in TOOLS:  # slow tool (THREADED): its outputs, or the branch if BRANCHES
                    done[nid] = {"status": "done", **({"branch": result["branch"], "value": result["value"]}
                                                      if TOOLS[nodes[nid]["type"]].BRANCHES else {"outputs": result}),
                                 "variables": values, "ms": took(nid)}
                elif nodes[nid]["type"] == "llm":  # the model that really wrote (the default one, if empty)
                    outputs = {k: result.get(k, "") for k in LLM_OUTPUTS}
                    done[nid] = {"status": "done", "outputs": outputs, "variables": values,
                                 "request": {"model": result.get("model") or request.get("model") or ""}, "ms": took(nid),
                                 **({"meta": result["meta"]} if isinstance(result.get("meta"), dict) else {})}
                elif request:
                    done[nid] = {"status": "done", "outputs": result, "variables": values,
                                 "request": {"method": request["method"], "url": request["url"]}, "ms": took(nid)}
                else:  # module: the measurements of the evaluation (model, tokens, pieces) arrive separately from decide
                    meta = result.pop("__meta__", None) if isinstance(result, dict) else None
                    done[nid] = {"status": "done", "answers": result, "variables": values, "ms": took(nid),
                                 **({"meta": meta} if isinstance(meta, dict) else {})}
                yield {"event": "node", "id": nid, **done[nid]}
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    coperti = _errori_coperti(nodes, links_in, done)
    yield {"event": "done", "nodes": done, "row": flow_row(flow, titles, inputs, done, get_template),
           "order": check["order"], **({"coperti": coperti} if coperti else {})}


def flow_row(flow, titles, inputs, done, get_template):
    """One row of results: the input fields, then for every node its outcome (readable columns)."""
    row = {f: inputs.get(f, "") for f in flow.get("inputs") or []}

    def free(name):
        """The name of a column, with _2 if it is already there: a condition titled like an input field does not cover it."""
        n, column = 1, name
        while column in row:
            n += 1
            column = f"{name}_{n}"
        return column
    for node in flow["nodes"]:
        nid, title, res = node["id"], titles[node["id"]], done.get(node["id"], {})
        if node["type"] == "condition":
            row[free(title)] = {True: "vero", False: "falso"}.get(  # it: stored values
                res.get("result"), "saltata" if res.get("status") == "skipped" else "")  # it: stored value
        elif node["type"] == "http":
            row[f"{title}.stato"] = comune.stato(res)
            outputs = res.get("outputs") or {}
            for name in [*HTTP_OUTPUTS, *(n for n, _ in node.get("extract") or [])]:
                value = outputs.get(name, "")
                row[f"{title}.{name}"] = value[:500] if name == "risposta" else value  # it: output name
        elif node["type"] == "parse":  # valido (or skipped, error) and the fields read; long texts cut like the response
            outputs = res.get("outputs") or {}
            row[f"{title}.valido"] = outputs.get("valido", "") if res.get("status") == "done" else \
                {"skipped": "saltato"}.get(res.get("status"), f"errore: {res.get('reason', '')}")  # it: stored values
            for name, _ in node.get("fields") or []:
                value = outputs.get(name, "")
                row[f"{title}.{name}"] = value[:500] if isinstance(value, str) else value
        elif node["type"] == "llm":  # state, text (cut like the HTTP response) and generated tokens
            row[f"{title}.stato"] = comune.stato(res)
            outputs = res.get("outputs") or {}
            row[f"{title}.testo"] = str(outputs.get("testo", ""))[:500]  # it: output name
            row[f"{title}.token"] = outputs.get("token", "")
        elif node["type"] == "output":  # file where the row ended up; empty if the block was skipped
            row[f"{title}.salvato"] = (res.get("saved") or {}).get("file", "") if res.get("status") in ("done", "skipped") \
                else f"errore: {res.get('reason', '')}"  # it: stored value
        elif node["type"] in TOOLS:
            for name, value in TOOLS[node["type"]].row(node, title, res).items():
                row[free(name)] = value
        elif node["type"] == "module":
            template = get_template(node.get("template")) or {"questions": []}
            row[f"{title}.stato"] = comune.stato(res)
            for q in template["questions"]:
                a = (res.get("answers") or {}).get(q["name"])
                row[f"{title}.{q['name']}"] = "" if answer_missing(a) else \
                    round(answer_value(a), 4) if q["type"] != "choice" else a.get("choice")
    return row


def _output_header(path, fmt):
    """Columns of a results file already written (None if it is empty, ["?"] if they cannot be read)."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            if fmt == "jsonl":
                first = fh.readline()
                return list(json.loads(first)) if first.strip() else None
            return next(csv.reader(fh, delimiter=";"), None) or None
    except (OSError, ValueError, TypeError):  # saved by Excel in another encoding, damaged row...
        return ["?"]


def _output_rows(path, fmt):
    """Data rows of a results file (without the header); it is read again only if the file has changed."""
    st = path.stat()
    stamp, cached = (st.st_size, st.st_mtime_ns), _OUTPUT_COUNTS.get(str(path))
    if cached and cached[0] == stamp:
        return cached[1]
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = sum(1 for line in fh if line.strip()) if fmt == "jsonl" else max(0, sum(1 for _ in csv.reader(fh, delimiter=";")) - 1)
    _OUTPUT_COUNTS[str(path)] = (stamp, rows)
    return rows


def _csv_cell(value):
    """Value for a cell of the CSV: Excel would run a text that starts with = + - @ as a formula."""
    text = "" if value is None else str(value)
    if text[:1] in ("=", "@", "\t", "\r") or (text[:1] in ("+", "-") and not re.fullmatch(r"[+-]\d+(?:[.,]\d+)?", text)):
        return "'" + text
    return text


def save_output_row(request, folder=None):
    """Adds a row to the file of a Save results block, in the risultati folder next to the program.
    request: {"file": name without extension, "format": csv|jsonl, "row": {column: value}}. CSV with ; and UTF-8 with
    BOM (Excel reads the accents), header when it is created; if the file exists with other columns the row goes to
    name_2 (then _3...), without mixing different columns. Returns {"file", "row", "rows": rows in the file}."""
    base, fmt, row = str(request.get("file") or ""), request.get("format") or "csv", dict(request.get("row") or {})
    if not OUTPUT_FILE_RE.match(base) or base.upper() in WINDOWS_RESERVED or fmt not in OUTPUT_FORMATS:
        raise ValueError(t("invalid results file: {file}", file=f"{base}.{fmt}"))
    folder, columns = Path(folder or OUTPUTS_DIR), list(row)
    with OUTPUT_LOCK:
        for n in range(1, 1000):
            path = folder / (f"{base}.{fmt}" if n == 1 else f"{base}_{n}.{fmt}")
            header = _output_header(path, fmt) if path.is_file() else None
            if header == columns:
                try:
                    before = _output_rows(path, fmt)
                    break
                except ValueError:  # saved again by Excel in another encoding, with the first accent further on: as if
                    continue        # the header could not be read, the row goes to the next file
                except OSError:
                    before = 0  # open in another program: the write below says so
                    break
            if header is None:
                before = 0
                break
        else:
            raise ValueError(t("too many files {files} with different columns: empty the risultati folder",
                               files=f"{base}_N.{fmt}"))
        try:
            folder.mkdir(parents=True, exist_ok=True)
            new = header is None
            if fmt == "jsonl":
                with open(path, "a", encoding="utf-8", newline="") as fh:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            else:
                with open(path, "w" if new else "a", encoding="utf-8-sig" if new else "utf-8", newline="") as fh:
                    writer = csv.writer(fh, delimiter=";")
                    if new:
                        writer.writerow(columns)
                    writer.writerow([_csv_cell(row[c]) for c in columns])
            st = path.stat()
            _OUTPUT_COUNTS[str(path)] = ((st.st_size, st.st_mtime_ns), before + 1)
        except PermissionError:
            raise ValueError(t("cannot write {file}: it is open in another program (Excel?), close it and try again",
                               file=path.name)) from None
        except OSError as exc:
            raise ValueError(t("cannot write {file}: {error}", file=path.name, error=exc.strerror or exc)) from None
    return {"file": path.name, "row": row, "rows": before + 1}


def _output_path(name, folder=None):
    """Path of a results file requested by the API: only .csv/.jsonl inside the risultati folder."""
    name, folder = str(name or ""), Path(folder or OUTPUTS_DIR)
    if not OUTPUT_NAME_RE.match(name) or name.rsplit(".", 1)[0].upper() in WINDOWS_RESERVED:
        raise ValueError(t("invalid file name: only .csv or .jsonl files of the risultati folder"))
    path = folder / name
    if path.resolve().parent != folder.resolve():
        raise ValueError(t("invalid file name: only .csv or .jsonl files of the risultati folder"))
    return path


def list_outputs(folder=None):
    """Files of the risultati folder: [{"name", "size", "rows", "modified"}], the most recent first."""
    folder, files = Path(folder or OUTPUTS_DIR), []
    if not folder.is_dir():
        return files
    with OUTPUT_LOCK:
        for path in folder.iterdir():
            if not (path.is_file() and OUTPUT_NAME_RE.match(path.name)):
                continue
            st = path.stat()
            try:
                rows = _output_rows(path, path.suffix[1:])
            except (OSError, ValueError):
                rows = None
            files.append({"name": path.name, "size": st.st_size, "rows": rows, "_t": st.st_mtime,
                          "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))})
    files.sort(key=lambda f: -f.pop("_t"))
    return files


def read_output(name, folder=None):
    """Content of a results file as text (None if it does not exist)."""
    path = _output_path(name, folder)
    with OUTPUT_LOCK:
        if not path.is_file():
            return None
        size = path.stat().st_size
        if size > OUTPUT_READ_MAX:
            raise ValueError(t("{file} is too large to download here ({mb} MB): open it on the PC, in the risultati "
                               "folder", file=path.name, mb=size // (1024 * 1024)))
        data = path.read_bytes()
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = data.decode("cp1252", errors="replace")  # saved again by Excel
    return {"name": path.name, "content": content, "size": size}


def delete_output(name, folder=None):
    """Deletes a results file; False if it was not there."""
    path = _output_path(name, folder)
    with OUTPUT_LOCK:
        if not path.is_file():
            return False
        try:
            path.unlink()
        except PermissionError:
            raise ValueError(t("cannot delete {file}: it is open in another program (Excel?)", file=path.name)) from None
        _OUTPUT_COUNTS.pop(str(path), None)
    return True


class FlowStore(TemplateStore):
    """Flows saved on the PC (decision_flows.json): nodes (input, modules, conditions), positions and wires."""
    MAX_TEMPLATES = 100
    PIANI = False

    def __init__(self, path=FLOWS_FILE):
        super().__init__(path)

    @staticmethod
    def validate(flow):
        """Checks the structure; check_flow finds the mismatches between modules (also on a draft flow)."""
        if not isinstance(flow, dict):
            raise ValueError(t("invalid flow"))
        name = str(flow.get("name", "")).strip()
        if not TEMPLATE_NAME_RE.match(name):
            raise ValueError(t("flow name: only letters, numbers, _ and - (64 characters at most)"))
        fields = [str(f).strip() for f in flow.get("inputs") or [] if str(f).strip()]
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", f) for f in fields) or len(set(fields)) != len(fields):
            raise ValueError(t("input fields: names different from each other, only letters, numbers and _"))
        nodes, ids = [], set()
        for n in flow.get("nodes") or []:
            if not isinstance(n, dict) or n.get("type") not in NODE_TYPES:
                raise ValueError(t("invalid node"))
            nid = str(n.get("id") or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", nid) or nid in ids:
                raise ValueError(t("every node needs a different id"))
            ids.add(nid)
            item = {"id": nid, "type": n["type"], "x": float(n.get("x") or 0), "y": float(n.get("y") or 0)}
            if n.get("title"):
                item["title"] = str(n["title"])[:60]
            if n["type"] == "module":
                item.update(template=str(n.get("template") or ""), model=str(n.get("model") or ""),
                            values=_valori_fissi(n))
            elif n["type"] == "condition":
                item.update(op=str(n.get("op") or "gte"), value=n.get("value", 0.5))
            elif n["type"] == "http":
                method = str(n.get("method") or "GET").upper()
                if method not in HTTP_METHODS:
                    raise ValueError(t("invalid HTTP method (GET, POST, PUT, PATCH, DELETE)"))
                body_type = n.get("body_type") or "json"
                if body_type not in HTTP_BODY_TYPES:
                    raise ValueError(t("invalid body type (json, text, form)"))
                try:
                    timeout = min(max(int(float(n.get("timeout") or 20)), 1), 60)
                except (TypeError, ValueError, OverflowError):
                    timeout = 20
                item.update(method=method, url=str(n.get("url") or "")[:2000], params=_pairs(n.get("params")),
                            headers=_pairs(n.get("headers")), body_type=body_type, body=str(n.get("body") or ""),
                            form=_pairs(n.get("form")), extract=_pairs(n.get("extract")), timeout=timeout,
                            values=_valori_fissi(n))
            elif n["type"] == "output":  # check_flow checks the names of the file and of the columns (also in a draft)
                fmt = str(n.get("format") or "csv").lower()
                if fmt not in OUTPUT_FORMATS:
                    raise ValueError(t("invalid format of the results file (csv or jsonl)"))
                columns = n.get("columns") or []
                if not isinstance(columns, list) or len(columns) > 200:
                    raise ValueError(t("columns of the Save results block: a list of names (200 at most)"))
                item.update(file=str(n.get("file") or "").strip()[:80], format=fmt,
                            columns=[str(c).strip() for c in columns if str(c).strip()],
                            values=_valori_fissi(n))
            elif n["type"] == "parse":  # check_flow checks the names and the paths of the fields (also in a draft)
                fmt = str(n.get("format") or "auto").lower()
                if fmt not in PARSE_FORMATS:
                    raise ValueError(t("invalid format of the Read the response block (auto, json or form)"))
                read = _pairs(n.get("fields"))  # not "fields": it is the name of the input fields of the flow
                if len(read) > 100:
                    raise ValueError(t("Read the response block: 100 fields at most"))
                item.update(format=fmt, fields=read, values=_valori_fissi(n))
            elif n["type"] in TOOLS:  # tool blocks: their module cleans the fields, check_flow checks the rest
                item.update(TOOLS[n["type"]].clean(n))
            elif n["type"] == "llm":  # check_flow checks the prompt (empty or with wrong variables)
                try:
                    max_tokens = min(max(int(float(n.get("max_tokens") or LLM_DEFAULT_TOKENS)), 1), LLM_MAX_TOKENS)
                except (TypeError, ValueError, OverflowError):  # "inf" and 1e999 too
                    max_tokens = LLM_DEFAULT_TOKENS
                try:
                    raw = n.get("temperature")
                    temperature = float(LLM_DEFAULT_TEMPERATURE if raw in (None, "") else raw)
                    temperature = min(max(temperature, 0.0), 2.0) if math.isfinite(temperature) else LLM_DEFAULT_TEMPERATURE
                except (TypeError, ValueError):
                    temperature = LLM_DEFAULT_TEMPERATURE
                item.update(model=str(n.get("model") or "")[:200], system=str(n.get("system") or "")[:20000],
                            prompt=str(n.get("prompt") or "")[:50000], max_tokens=max_tokens, temperature=temperature,
                            reasoning=n.get("reasoning") in (True, "true", "yes", "sì", "si", 1, "1"),  # it: accepted values
                            values=_valori_fissi(n))
            nodes.append(item)
        if sum(1 for n in nodes if n["type"] == "start") != 1:
            raise ValueError(t("the flow must have exactly one input node"))
        links = []
        for lk in flow.get("links") or []:
            if not isinstance(lk, dict):
                raise ValueError(t("invalid wire"))
            links.append({k: str(lk.get(k) or "") for k in ("from", "output", "to", "input")})
        clean = {"name": name, "description": str(flow.get("description") or ""), "inputs": fields,
                 "nodes": nodes, "links": links}
        if len(json.dumps(clean)) > TemplateStore.MAX_BYTES:
            raise ValueError(t("flow too large"))
        return clean


class E2EError(Exception):
    pass


def registra(log, testo, /, **valori):
    """A line in the program's log. The log is the owner's: it is in the program's language also while a request that asked
    for another one is being served. testo is a text marked with N_."""
    with lingua.request(None):
        log(t(testo, **valori))


class ClienteAndato(Exception):
    """Whoever was waiting for the answer closed the connection (not to be confused with LM Studio not responding)."""


class RichiesteViste:
    """The encrypted requests already received, to refuse the repeated ones (replay) as long as they could still be valid.
    They are forgotten from the oldest: going through all of them at every request cost 0.6 ms with the 17,000 of the real
    peak."""

    def __init__(self, durata=600, orologio=time.monotonic):
        self.durata, self.orologio = durata, orologio
        self._viste, self._coda, self._lock = set(), deque(), threading.Lock()

    def __len__(self):
        return len(self._viste)

    def nuova(self, iv):
        """True if this request is seen for the first time (and from now on it is remembered)."""
        ora = self.orologio()
        with self._lock:
            while self._coda and self._coda[0][0] <= ora:
                self._viste.discard(self._coda.popleft()[1])
            if iv in self._viste:
                return False
            self._viste.add(iv)
            self._coda.append((ora + self.durata, iv))
            return True


class E2ECrypto:
    """End-to-end encryption between the client (decisioni.html, decision_client.py) and the proxy: the tunnel (zrok, ngrok,
    cloudflare) only sees encrypted data. AES-256-GCM with key PBKDF2-SHA256(password); protocol in decision_client.py."""
    MAX_SKEW = 300  # seconds of difference allowed between the clocks; beyond that the request is refused (anti-replay)
    VISTE = RichiesteViste(2 * MAX_SKEW)  # one for the program: the same request is not valid from the tunnel nor at home

    def __init__(self, password, salt_b64):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # pip install cryptography
        self.salt_b64 = salt_b64
        key = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), E2E_ITERATIONS, 32)
        self.aes = AESGCM(key)

    def info(self):
        return {"v": 1, "salt": self.salt_b64, "iterations": E2E_ITERATIONS}

    def open_request(self, raw):
        from cryptography.exceptions import InvalidTag
        try:
            data = base64.b64decode(raw.strip(), validate=True)
            iv = data[:12]
            inner = json.loads(self.aes.decrypt(iv, data[12:], b"lmsnet-req"))
        except (InvalidTag, ValueError):
            raise E2EError(t("wrong password or tampered data")) from None
        now = time.time()
        ts = inner.get("ts") if isinstance(inner, dict) else None
        if not isinstance(ts, (int, float)) or abs(now - ts / 1000) > self.MAX_SKEW:
            raise E2EError(t("expired request (wrong clock or replay)"))
        if not self.VISTE.nuova(iv):
            raise E2EError(t("repeated request (replay)"))
        return iv, inner

    def seal(self, req_iv, index, kind, payload):
        """One line of the answer: type + length + data + zeros, bound to the request and to its position (AAD)."""
        plain = kind + len(payload).to_bytes(4, "big") + payload
        plain += bytes(-len(plain) % E2E_PAD)
        iv = os.urandom(12)
        aad = b"lmsnet-res" + req_iv + index.to_bytes(4, "big")
        return base64.b64encode(iv + self.aes.encrypt(iv, plain, aad)) + b"\n"


class E2EProxyHandler(BaseHTTPRequestHandler):
    """Local proxy to LM Studio for the public access: only end-to-end encrypted traffic gets through.
    The tunnel sees at most the page (if served), the salt and encrypted blocks of rounded size."""
    protocol_version = "HTTP/1.1"
    server_version = "HomeDecideck"
    timeout = 600  # closes idle keep-alive connections

    def log_message(self, fmt, *args):
        pass

    def _client(self):
        forwarded = self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        return registro_rifiuti.breve(self.headers.get("Cf-Connecting-Ip") or forwarded or self.client_address[0],
                                      registro_rifiuti.CHI_MAX)  # the caller writes it: it stays short in the log too

    def _reply(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")  # page opened as a local file
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _rifiuta(self, status, motivo, cosa):
        """A request refused with its body unread: a short line in the log, the answer, and the connection closes (the body
        is thrown away, otherwise it would be read as a second request)."""
        self.close_connection = True
        self.server.rifiuti.segna(self._client(), cosa)
        self._reply(status, {"error": motivo})
        if self.lunghezza != 0:
            corpo_http.scarta(self.connection)

    def _route(self):
        path, self.lunghezza = self.path.split("?", 1)[0], None
        try:
            self.lunghezza = corpo_http.lunghezza(self.headers, E2E_MAX_REQUEST)
        except corpo_http.NonValido as exc:
            return self._rifiuta(exc.status, exc.motivo, t("REFUSED {method} {path}: {reason}", method=self.command,
                                                           path=path, reason=exc.motivo))
        if self.lunghezza and (self.command, path) != ("POST", "/e2e"):
            self.close_connection = True  # a body nobody reads: the connection ends with the answer
        if self.command in ("GET", "HEAD") and self.server.serve_page and path in STATIC_FILES:
            return self._serve_file(*STATIC_FILES[path])
        if self.command == "GET" and path == "/e2e/info":
            return self._reply(200, self.server.e2e.info())
        if self.command == "OPTIONS" and path.startswith("/e2e"):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "content-type, skip_zrok_interstitial")
            self.send_header("Access-Control-Max-Age", "86400")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.command == "POST" and path == "/e2e":
            return self._e2e()
        self._rifiuta(403, t("only encrypted access is allowed"),
                      t("REFUSED (not encrypted) {method} {path}", method=self.command, path=path))

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _route

    def _serve_file(self, name, ctype):
        try:
            if name == "llms-guide.md":  # with the models allowed right now: it changes even if the file does not
                # in the program's language at the plain address, in the page's with ?lang= (the link of the page)
                with lingua.request(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query)).get("lang")):
                    tradotta = f"llms-guide.{lingua.language()}.md"
                    guida = resource_path(tradotta if resource_path(tradotta).is_file() else name)
                    data = self.server.guida.testo(guida.read_bytes().decode("utf-8")).encode()
                status, extra = 200, {"Cache-Control": "no-store"}
            else:
                status, data, extra = file_pagina.risposta(resource_path(name), self.headers, lingua.language())
        except OSError:
            return self._reply(404, {"error": t("{name} is missing", name=name)})
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        if status != 304:
            self.send_header("Content-Length", str(len(data)))
        for k, v in extra.items():
            self.send_header(k, v)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        if not name.endswith((".html", ".md")):  # the guide is read in the browser, not downloaded
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _e2e(self):
        e2e = self.server.e2e
        try:
            with corpo_http.leggi(self.rfile, self.connection, self.lunghezza) as corpo:
                req_iv, inner = e2e.open_request(corpo)
        except corpo_http.NonValido as exc:
            return self._rifiuta(exc.status, exc.motivo, t("encrypted, REFUSED: {reason}", reason=exc.motivo))
        except E2EError as exc:
            self.server.rifiuti.segna(self._client(), t("encrypted, REFUSED: {reason}", reason=exc))
            return self._reply(401, {"error": t("wrong password or invalid request")})
        del corpo  # with photos it is megabytes: no longer needed while the model works
        with lingua.request(inner.get("language")):  # the page's language; the API and older pages: the program's
            self._servi(req_iv, inner)

    def _servi(self, req_iv, inner):
        """A request already opened: who asks, for which area, and the answer in encrypted lines."""
        e2e = self.server.e2e
        method, path, body = inner.get("method"), inner.get("path"), inner.get("body")
        self.fermo = None  # the connection stays open between requests: no interruption left from the last one
        self.area = inner.get("area") if isinstance(inner.get("area"), str) else None  # tab of the page (aree.py)
        # name for the history (e.g. the module of Evaluate, "CSV x row 3") and group (the rows of the same CSV)
        self.label = str(inner["label"])[:200] if isinstance(inner.get("label"), str) else None
        self.group = str(inner["group"])[:200] if isinstance(inner.get("group"), str) else None
        row = inner.get("row")  # number of the CSV row
        self.row = row if isinstance(row, int) and not isinstance(row, bool) and 0 < row < 10 ** 7 else None
        if (method, path) not in E2E_ALLOWED or not (body is None or isinstance(body, str)):
            # right password but endpoint not in the list: for now only decision models and saved modules
            registra(self.server.log, N_("[public] encrypted, REFUSED {client}: {method} {path} not allowed"),
                     client=self._client(), method=method, path=path)
            return self._reply(403, {"error": t("request not allowed: decision models only")})
        lavoro = getattr(self.server, "lavoro", None)  # the automatic mode of the shorter prompt steps aside
        contato = bool(lavoro and lavoro.entra(method, path))
        # photos from phones, upright for every model; the ones to save stay as they were
        if path != "/lmsnet/foto":  # it: endpoint
            body = foto_dritte.raddrizza(body)
        index, arrivata = 0, time.monotonic()

        def scrivi(dati):
            try:
                self.wfile.write(dati)
                self.wfile.flush()
            except OSError as exc:
                raise ClienteAndato(str(exc)) from None

        def frame(kind, payload):
            nonlocal index
            line = e2e.seal(req_iv, index, kind, payload)
            index += 1
            scrivi(b"%x\r\n%s\r\n" % (len(line), line))

        def fine():
            frame(b"E", b"")
            scrivi(b"0\r\n\r\n")
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            try:
                self.end_headers()
            except OSError as exc:
                raise ClienteAndato(str(exc)) from None
            if path in STREAM_PATHS:  # flow and Optimize now: one event per step, streamed (it animates the page)
                self._nel_registro(method, path, 200)
                frame(b"H", json.dumps({"status": 200, "type": "application/x-ndjson"}).encode())
                for event in getattr(self, STREAM_PATHS[path])(body):
                    frame(b"D", (json.dumps(event) + "\n").encode())
            elif path.startswith("/lmsnet/"):  # saved modules and flows: handled here, not by LM Studio
                status, result = self._local(method, path, body)
                self._nel_registro(method, path, status)
                frame(b"H", self._testa(status, result))
                frame(b"D", json.dumps(result).encode())
            elif (cloud := self._cloud_timed(path, body)) is not None:  # Inception: list of the models and evaluations
                status, result, t0 = cloud
                self._nel_registro(method, path, f"{status} (cloud)" if path != "/api/v1/models" else status)
                frame(b"H", self._testa(status, result))
                frame(b"D", json.dumps(result).encode())
                if path in DECISION_PATHS:
                    self._history_decision(*self._history_name(), self._body_json(body), status, result, t0)
            else:  # Evaluate and CSV of a module with a speed plan, or the request as it is
                status, result, t0 = self._direct_module(path, body) or self._diretta(method, path, body)
                ms = round((time.monotonic() - t0) * 1000, 1)
                groups = result.get("groups") if isinstance(result, dict) and isinstance(result.get("groups"), dict) else {}
                insieme = groups.get("count") if not groups.get("motivo") else None  # motivo: in a queue, not together
                # only metadata in the log: the content stays encrypted here too
                self._nel_registro(method, path, status, insieme)
                frame(b"H", self._testa(status, result))
                frame(b"D", json.dumps(result).encode())
                frame(b"T", json.dumps({"first": ms, "last": ms}).encode())  # times measured here on the PC, from the sending
                if path in DECISION_PATHS:  # _lmstudio has already counted the usage, once per call
                    self._history_decision(*self._history_name(), self._body_json(body), status, result, t0)
            fine()
        except ClienteAndato:
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001 - something unexpected becomes an answer, never a connection cut halfway
            guasto = f"{type(exc).__name__}: {exc}"
            errore = {"error": t("unexpected program error: {error}", error=guasto)}
            registra(self.server.log, N_("[public] encrypted {client} {method} {path}: unexpected program error: {error}"),
                     client=self._client(), method=method, path=path, error=guasto)
            if path in DECISION_PATHS:
                self._history_decision(*self._history_name(), self._body_json(body), 500, errore, arrivata)
            try:
                if index and path not in STREAM_PATHS:  # the answer had already started: the client sees it interrupted
                    raise ClienteAndato()
                if path in STREAM_PATHS:
                    if not index:
                        frame(b"H", json.dumps({"status": 200, "type": "application/x-ndjson"}).encode())
                    frame(b"D", (json.dumps({"event": "error", "message": errore["error"]}) + "\n").encode())
                else:
                    frame(b"H", json.dumps({"status": 500, "type": "application/json"}).encode())
                    frame(b"D", json.dumps(errore).encode())
                fine()
            except ClienteAndato:
                self.close_connection = True
        finally:
            self._corpo_letto = (None, None)  # the connection stays open: no photos kept in memory
            if contato:
                lavoro.esce()

    def _nel_registro(self, method, path, status, insieme=None):
        """The line of a request that was answered (insieme: evaluations made together for its groups of questions)."""
        testo = N_("[public] encrypted {client} {method} {path} -> {status} ({n} calls together)") if insieme and insieme > 1 \
            else N_("[public] encrypted {client} {method} {path} -> {status}")
        registra(self.server.log, testo, client=self._client(), method=method, path=path, status=status, n=insieme)

    def _testa(self, status, result):
        """The heading of a JSON answer. "named": the error text already starts with who speaks (Inception 401: ..., LM Studio
        cannot be reached: ...), so the page adds no name; it does not have to recognise the text, that changes with the
        language."""
        testa = {"status": status, "type": "application/json"}
        error = result.get("error") if status >= 400 and isinstance(result, dict) else None
        error = error.get("message") if isinstance(error, dict) else error
        if isinstance(error, str) and error.startswith(tuple(filter(None, (
                "LM Studio", *(p.get("label") for p in cloud_providers(self.server.get_config())))))):
            testa["named"] = True
        return json.dumps(testa).encode()

    def _stores(self):
        """(modules, flows) of the request's area; without an area the usual ones (Generale)."""
        return self.server.area_stores(getattr(self, "area", None))

    def _areas(self, path, data):
        """Endpoints of the areas: list with how many modules and flows, new, rename, delete, copy, examples written."""
        areas = self.server.areas
        if path == "/lmsnet/areas" and not data:
            listed = []
            for a in areas.list():
                templates, flows = self.server.area_stores(a["id"])
                try:
                    listed.append({**aree.mostrata(a), "templates": len(templates.list()), "flows": len(flows.list())})
                except ValueError as exc:  # the file of an area is damaged: the others open all the same
                    listed.append({**aree.mostrata(a), "templates": 0, "flows": 0, "errore": str(exc)})  # it: key
            return 200, {"areas": listed}
        if path == "/lmsnet/areas":
            return 200, {"area": areas.create(data.get("name"))}
        if path == "/lmsnet/areas/rename":
            return 200, {"area": aree.mostrata(areas.rename(data.get("id"), data.get("name")))}
        if path == "/lmsnet/areas/delete":
            return 200, {"deleted": aree.mostrata(areas.delete(data.get("id")))}
        if path == "/lmsnet/areas/seeded":
            areas.mark_seeded(data.get("id"), data.get("version"))
            return 200, {"seeded": data.get("id")}
        target = data.get("to")
        if not areas.get(target):
            raise ValueError(t("area “{id}” not found", id=target))
        sistema.check_writable(target)  # you can copy from System, not to System
        return 200, aree.copy_between(data.get("kind"), data.get("name"), self._stores(), self.server.area_stores(target))

    def _local(self, method, path, body):
        """Endpoints of the saved modules (inside the encrypted channel). Returns (status, JSON)."""
        try:
            data = json.loads(body) if body else {}
            if not isinstance(data, dict):
                raise ValueError(t("invalid request body"))
            if path.startswith("/lmsnet/areas"):
                return self._areas(path, data if method == "POST" else {})
            if path == "/lmsnet/history":  # history of the runs (storico.py): filters, pages, totals
                if not isinstance(data.get("filters") or {}, dict):
                    raise ValueError(t("filters: an object {area, kind, model, errors, text}"))
                return 200, self.server.history.list(data.get("filters"), data.get("limit"), data.get("before"))
            if path == "/lmsnet/history/clear":
                self.server.history.clear()
                return 200, {"cleared": True}
            if path.startswith("/lmsnet/foto"):  # saved photos of the flows: list, save, read, delete  # it: endpoint
                return self._foto(method, path, data)
            if path.startswith("/lmsnet/voce/"):  # the page's microphone for the Speech block
                return self._voce(path, data)
            if path.startswith("/lmsnet/python/"):  # writing the Python functions from the page, with the password
                return self._python(path, data)
            if path == "/lmsnet/strumenti":  # blocks that depend on the PC: Forecast (Timestral), Depth
                return 200, self._strumenti_stato()
            if path == "/lmsnet/taratura":  # profiles of the decision models (System area)
                return 200, self._taratura_stato()
            if path == "/lmsnet/templates/crea/opzioni":  # Create module: the local LLMs and the default one
                return 200, {"predefinito": crea_llm(self.server.get_config()), "llm": self.server.llm_locali()}
            store, flows = self._stores()
            if method == "POST" and path in AREA_WRITE_PATHS:
                sistema.check_writable(getattr(self, "area", None) or "")
            if path == "/lmsnet/templates":
                if method == "GET":
                    return 200, {"templates": store.list()}
                return 200, {"template": store.save(data)}
            if path == "/lmsnet/flows":
                if method == "GET":
                    return 200, {"flows": [{**fl, "check": check_flow(fl, store.get, flows.get)} for fl in flows.list()]}
                saved = flows.save(data)
                return 200, {"flow": saved, "check": check_flow(saved, store.get, flows.get)}
            if path == "/lmsnet/flows/delete":
                if flows.delete(data.get("name")):
                    return 200, {"deleted": data.get("name")}
                return 404, {"error": t("flow not found")}
            if path == "/lmsnet/flows/check":
                bozza = FlowStore.validate({**data, "name": data.get("name") or "bozza"})  # it: stored value
                return 200, {"check": check_flow(bozza, store.get, flows.get)}
            if path == "/lmsnet/outputs":  # files of the Save results blocks
                return 200, {"files": list_outputs()}
            if path == "/lmsnet/usage":  # tokens used with Inception and credit left (never the key)
                usage_cfg = self.server.get_config()
                return 200, {"inception": INCEPTION_USAGE.summary(usage_cfg),
                             "providers": {p["id"]: provider_summary(usage_cfg, p) for p in cloud_providers(usage_cfg)},
                             "contatore": CONTATORE.summary(usage_cfg)}  # tokens per model and energy (consumi.py)
            if path == "/lmsnet/model_settings":  # parallel requests and context of the models, from the page
                return self._model_settings(method, data)
            if path == "/lmsnet/plan":  # GPU memory and requests together for a flow or a module
                return 200, {"plan": self.server.plan(self._plan_entries(data))}
            if path == "/lmsnet/outputs/read":
                found = read_output(data.get("name"))
                return (200, found) if found else \
                    (404, {"error": t("file {name} not found in the results folder (risultati)", name=data.get("name"))})
            if path == "/lmsnet/outputs/delete":
                if not delete_output(data.get("name")):
                    return 404, {"error": t("file {name} not found in the results folder (risultati)", name=data.get("name"))}
                registra(self.server.log, N_("[public] results: deleted {name}"), name=data.get("name"))
                return 200, {"deleted": data.get("name")}
            if path == "/lmsnet/save_csv":
                saved = save_csv_pair(data)
                registra(self.server.log, N_("[public] CSV saved in {folder}: {files}"), folder=saved["folder"],
                         files=", ".join(saved["files"]))
                return 200, {"saved": saved}
            if path == "/lmsnet/templates/delete":
                if store.delete(data.get("name")):
                    return 200, {"deleted": data.get("name")}
                return 404, {"error": t("module not found")}
            if path == "/lmsnet/templates/optimize/set":  # speed of the modules: automatic measurement yes/no, remove the plans
                return self._optimize_set(store, data)
            # /lmsnet/run: saved module + dynamic variables (+ choices and images, if any) -> System One
            template = store.get(data.get("template"))
            if not template:
                return 404, {"error": t("module '{name}' not found##run", name=data.get("template"))}
            state, questions = fill_template(template, data.get("variables") or {}, data.get("options") or {})
            images = data.get("images") or []
            if not isinstance(images, list) or not all(isinstance(i, str) and i.startswith("data:") for i in images):
                raise ValueError(t("images: a list of data: URLs (images in base64)"))
            if state in ("", None) and not images:  # empty text is fine only with images (LM Studio wants "", not null)
                raise ValueError(t("empty input: write a text or add an image"))
            body = {"model": self.server.ensure_model(data.get("model") or template["model"] or None),
                    "state": state, "questions": to_systemone(questions)}
            if images:
                body["images"] = images
            t0 = time.monotonic()
            # speed of the modules: the single call, the questions in groups with the plan, or the first measurement (ottimizza)
            try:
                status, result = self._velocita().valuta(body, template, store, getattr(self, "area", None),
                                                         getattr(self, "group", None))
            except (OSError, http.client.HTTPException) as exc:  # LM Studio went down halfway: this goes into the history too
                status, result = 502, {"error": t("LM Studio cannot be reached: {error}", error=exc)}
            self._history_decision("module", template["name"], body, status, result, t0)
            if status < 400 and isinstance(result, dict):
                result = {"model": result.get("model"), "answers": from_systemone(result.get("answers"), questions),
                          "usage": result.get("usage"), "template": template["name"],
                          **{k: result[k] for k in ("groups", "ottimizzazione") if k in result}}
            elif isinstance(result, dict) and isinstance(result.get("error"), dict) and result["error"].get("message"):
                result = {**result, "error": {**result["error"], "message": lms_error_hint(result["error"]["message"])}}
            return status, result
        except ValueError as exc:
            return 400, {"error": str(exc)}
        except (OSError, http.client.HTTPException) as exc:
            return 502, {"error": t("LM Studio cannot be reached: {error}", error=exc)}

    def _lmstudio(self, method, path, body=None, dividibile=False):
        # the evaluations go through the adaptive limit of the model (see Throttle); the lists do not.
        # dividibile: several questions, that capienza.py can send one at a time: context full by itself = back right away
        throttle = self.server.throttle(body.get("model")) \
            if path in COUNTED_PATHS and isinstance(body, dict) else None
        counted = method == "POST" and path in COUNTED_PATHS and isinstance(body, dict)
        start_limit = throttle.limit if throttle else None
        fermo = getattr(self, "fermo", None)  # the page that asked for the flow goes away: the call is interrupted
        for attempt in range(1, CONTEXT_MAX_TRIES + 1):
            if throttle:
                throttle.acquire(getattr(self, "ricarica", True))
            full, resp = False, None
            # an evaluation or a long text can take minutes (without streaming nothing arrives until it is finished)
            conn = lms_rete.Connessione(self.server.upstream_host, self.server.upstream_port, timeout=900 if counted else 300)
            try:
                with fermo.tiene(conn) if fermo else contextlib.nullcontext():
                    conn.request(method, path, body=None if body is None else json.dumps(body).encode(),
                                 headers={} if body is None else {"Content-Type": "application/json"})
                    resp = conn.getresponse()
                    raw = resp.read()
                # decision models: 500; LLMs (chat): 400 with the same message inside "Engine protocol ... error"
                full = resp.status >= 400 and CONTEXT_FULL.encode() in raw
            except (OSError, http.client.HTTPException):
                if counted and resp is not None:  # down halfway through the answer: it did work, it counts as an error
                    self._count_lms(path, body, 502, None)
                raise
            finally:
                conn.close()
                alone = throttle.release(full) if throttle else True
            try:
                data = json.loads(raw)
            except ValueError:
                data = None
            if path in DECISION_PATHS and resp.status < 400 and isinstance(data, dict) and "usage" in data:
                data["usage"] = consumi.usage_reale(data["usage"], body)  # the text once, not once per question
            if counted:  # every attempt (failed ones and every piece of a split text included), never the merged result
                self._count_lms(path, body, resp.status, data)
            # shared context filled by too many long requests together: try again with fewer requests together
            if full and alone and (dividibile or attempt >= CONTEXT_ALONE_TRIES):
                throttle.restore(start_limit)  # it was its own input that did not fit: the others must not slow down
                break
            if not full or attempt == CONTEXT_MAX_TRIES:
                break
            time.sleep(CONTEXT_RETRY_WAIT)
        if data is None:
            return 502, {"error": t("invalid response from LM Studio")}
        return resp.status, data

    @staticmethod
    def _count_lms(path, req, status, data):
        """An attempt towards LM Studio in the usage counter: tokens from the usage of the answer, or estimated."""
        resp = data if isinstance(data, dict) and status < 400 else None
        _record_consumi("lmstudio", req.get("model") if isinstance(req, dict) else None,
                        "llm" if path == "/v1/chat/completions" else "decision",
                        (resp or {}).get("usage"), status, None, req, resp)

    def _run_flow(self, body):
        """Runs a flow (saved, by name, or the draft sent) and produces the events step by step."""
        try:
            data = json.loads(body) if body else {}
            if not isinstance(data, dict):
                raise ValueError(t("invalid request body"))
            spec = data.get("flow")
            if not isinstance(spec or {}, (str, dict)) or not isinstance(data.get("inputs") or {}, dict):
                raise ValueError(t("flow: the name of a saved flow or the flow; inputs: an object {field: value}"))
            templates, flows = self._stores()
            flow = flows.get(spec) if isinstance(spec, str) else FlowStore.validate(
                {**(spec or {}), "name": (spec or {}).get("name") or "bozza"})  # it: stored value
            if not flow:
                yield {"event": "error", "message": t("flow '{name}' not found", name=spec)}
                return
            inputs = dict(data.get("inputs") or {})
            images = data.get("images") or []
            if not isinstance(images, list) or not all(isinstance(i, str) and i.startswith("data:") for i in images):
                raise ValueError(t("images: a list of data: URLs (images in base64)"))
            inputs["@images"] = images
            voce_sid = str(data.get("voce") or "")[:40]  # the microphone session opened by the page (Speech block)
            try:
                parallel = int(data.get("parallel") or FLOW_PARALLEL)
            except (TypeError, ValueError):
                raise ValueError(t("parallel: how many blocks to run together")) from None
        except ValueError as exc:
            yield {"event": "error", "message": str(exc)}
            return
        def decide(model, state, questions, imgs, modulo=None, insieme=1):
            model = self.server.ensure_model(model or None)  # each block can ask for a different model
            if state in ("", None) and not imgs:
                raise ValueError(t("empty input: write a text or add an image"))
            req = {"model": model, "state": state if state is not None else "", "questions": to_systemone(questions)}
            if imgs:
                req["images"] = imgs
            # with the saved module: speed of the modules (questions in groups with the plan, or the first measurement)
            status, result = self._velocita().valuta(req, modulo, templates, getattr(self, "area", None),
                                                     getattr(self, "group", None), insieme) \
                if modulo else self._systemone(req)
            if status >= 400 or not isinstance(result, dict):
                message = result.get("error") if isinstance(result, dict) else result
                message = message.get("message", message) if isinstance(message, dict) else message
                raise ValueError(message if is_cloud(model, self.server.get_config()) else f"LM Studio {status}: {lms_error_hint(message)}")
            answers = {a["name"]: a for a in from_systemone(result.get("answers"), questions)}
            answers["__meta__"] = storico.decision_meta(model, result, len(json.dumps(req["state"], ensure_ascii=False)))
            return answers  # __meta__ is removed by the engine: model, tokens, pieces for the history
        riservate = porte_riservate.Porte(self.server.upstream_port, self.server.server_address[1])

        def fetch(request):
            host = urllib.parse.urlsplit(request["url"]).hostname or "?"
            try:
                outputs = http_fetch(request, bool(self.server.get_config().get("http_local")), riservate, fermato.is_set)
            except ValueError as exc:
                registra(self.server.log, N_("[public] HTTP {method} {host}: {error}"), method=request["method"], host=host,
                         error=exc)
                raise
            registra(self.server.log, N_("[public] HTTP {method} {host} -> {status}"), method=request["method"], host=host,
                     status=outputs["status"])
            return outputs
        def save(request):
            try:
                saved = save_output_row(request)
            except ValueError as exc:
                registra(self.server.log, N_("[public] results: {error}"), error=exc)
                raise
            registra(self.server.log, N_("[public] results: row {n} saved in {file}"), n=saved["rows"], file=saved["file"])
            return saved
        cfg = self.server.get_config()
        tool_ctx = {"allow_local": bool(cfg.get("http_local")), "allow_webcam": bool(cfg.get("webcam")),
                    "deny_ports": riservate,
                    "log": self.server.log, "browser_idle": cfg.get("browser_idle"), "browser_tabs": cfg.get("browser_tabs"),
                    "tmp_dir": str(APP_DIR / "tmp")}  # the rounds of the Loop block are saved here, in tmp/<loop_id>/
        # whoever asked for the flow goes away (page closed, Stop, network down): Loop and Video see it and stop, the calls
        # to LM Studio in progress are closed (a generation does not go on for minutes keeping the slot)
        fermato = self.fermo = interruzione.Interruzione()
        tool_ctx["is_cancelled"] = fermato.is_set
        tool_ctx["voce"] = voce_sid

        def corpo_loop(livello, contenitore):
            """run_flow_body for the Loop block: runs the body flow (by name) and returns its done event.
            No endless recursion: the body cannot be the flow that contains it, at most 3 levels."""
            def esegui(nome, ingressi):
                if livello + 1 > CORPI_PROFONDITA:
                    raise ValueError(t("too many body flows one inside the other (at most {n} levels)", n=CORPI_PROFONDITA))
                if nome and nome == contenitore:
                    raise ValueError(t("the body cannot be the flow “{name}” that contains it", name=nome))
                corpo = flows.get(nome)
                if not corpo:
                    raise ValueError(t("body flow “{name}” not found among the saved flows", name=nome))
                ctx = {**tool_ctx, "run_flow_body": corpo_loop(livello + 1, nome)}
                fatto = None
                for ev in run_flow(corpo, dict(ingressi or {}), templates.get, decide, fetch, parallel,
                                   save=save, generate=self._generate, tool_ctx=ctx):
                    if ev.get("event") == "error":
                        raise ValueError(t("body “{name}”: {error}", name=nome, error=ev.get("message", "")))
                    if ev.get("event") == "done":
                        fatto = ev
                if fatto is None:
                    raise ValueError(t("the body “{name}” produced no result", name=nome))
                return fatto
            return esegui

        tool_ctx["run_flow_body"] = corpo_loop(0, flow.get("name"))
        events, t0, error, finito = [], time.monotonic(), None, False
        threading.Thread(target=self._watch_client, args=(fermato,), daemon=True).start()
        try:
            for ev in run_flow(flow, inputs, templates.get, decide, fetch, parallel, save=save, generate=self._generate,
                               tool_ctx=tool_ctx):
                if fermato.is_set():  # nobody is listening any more: the outcomes are for the history, no new blocks start
                    if ev.get("status") == "running":
                        break
                    events.append(ev)
                    continue
                events.append(ev)
                if ev.get("event") == "node" and data.get("eventi") is False:
                    continue  # rows of a CSV: the outcomes of the blocks arrive only once, in the summary (done)
                if ev.get("event") == "error":
                    error = ev.get("message")
                finito = ev.get("event") in ("done", "error")
                yield ev
        except (OSError, http.client.HTTPException) as exc:
            error = t("LM Studio cannot be reached: {error}", error=exc)
            yield {"event": "error", "message": error}
        except Exception as exc:  # noqa: BLE001 - a fault of the engine: the error event, and in the history it is not "ok"
            guasto = f"{type(exc).__name__}: {exc}"
            error = t("unexpected program error: {error}", error=guasto)
            registra(self.server.log, N_("[public] flow {name}: unexpected program error: {error}"), name=flow.get("name"),
                     error=guasto)
            yield {"event": "error", "message": error}
        finally:  # in the history: steps, times, tokens, pieces (never the texts)
            fermato.set()  # finished or interrupted: no more work for this flow
            steps = storico.flow_steps(flow, events)
            interrotto = not finito and not error
            self._history({"kind": "flow", "name": flow.get("name"), "steps": steps,
                           "error": t(interruzione.MOTIVO) if interrotto else error, "ms": (time.monotonic() - t0) * 1000,
                           "status": "interrotto" if interrotto  # it: stored value
                           else "error" if error or any(s.get("status") == "error" for s in steps) else "ok"})

    def _watch_client(self, fermato, every=0.5,
                      what=N_("flow interrupted by whoever asked for it: stopping the running blocks"), **valori):
        """During a long flow the page receives no events for minutes (a Video, a Loop): that the connection was closed is
        found out by looking at the socket, not by writing to it. Ready to be read but with no data = closed.
        what: a text marked with N_, for the log; it runs in its own thread, so it is in the program's language."""
        while not fermato.wait(every):
            try:
                pronta, _, _ = select.select([self.connection], [], [], 0)
                chiusa = bool(pronta) and self.connection.recv(1, socket.MSG_PEEK) == b""
            except (OSError, ValueError):
                chiusa = True
            if chiusa:
                self.server.log(t("[public] {what}", what=t(what, **valori)))
                fermato.set()

    def _history_name(self):
        """(kind, name) of a direct evaluation: from the page there is the label (the module), from the API there is not."""
        return ("module", self.label) if self.label else ("api", storico.DIRETTE)

    def _body_json(self, raw):
        """The body of the request read only once (with a photo it is megabytes): the same object for everybody."""
        prima, letto = getattr(self, "_corpo_letto", (None, None))
        if raw is None or raw is not prima:
            try:
                letto = json.loads(raw) if raw else {}
            except (ValueError, TypeError):
                letto = {}
            letto = letto if isinstance(letto, dict) else {}
            self._corpo_letto = (raw, letto)
        return letto

    def _cloud_timed(self, path, body):
        t0 = time.monotonic()
        cloud = self._cloud(path, body)
        return None if cloud is None else (*cloud, t0)

    def _history_decision(self, kind, name, body, status, result, t0):
        """An evaluation (Evaluate on the page, saved module, API) in the history: one decision step."""
        ms = (time.monotonic() - t0) * 1000
        error = None
        if status >= 400:
            error = result.get("error") if isinstance(result, dict) else result
            error = error.get("message", error) if isinstance(error, dict) else error
        meta = storico.decision_meta((body or {}).get("model"), result, len(json.dumps((body or {}).get("state", ""), ensure_ascii=False)))
        self._history({"kind": kind, "name": name, "ms": ms, "error": str(error)[:300] if error else None,
                       "status": "error" if error else "ok",
                       "steps": [{"type": "decision", **meta, "ms": ms, "status": "error" if error else "done"}]})

    def _history(self, entry):
        """An entry of the history, with the area and (from the page) the label and the group of the request."""
        try:
            label, group = getattr(self, "label", None), getattr(self, "group", None)
            self.server.history.record({"area": getattr(self, "area", None) or aree.GENERAL, "group": group,
                                        "row": getattr(self, "row", None),
                                        **({"label": label} if label and entry.get("kind") == "flow" else {}), **entry})
        except Exception as exc:  # noqa: BLE001 - the history must never make a run fail
            registra(self.server.log, N_("[public] history: {error}"), error=exc)

    def _generate(self, request):
        """An LLM block: chat (OpenAI format) with a model of LM Studio, or with Inception if the model is inception/...
        Returns {"testo", "token", "model"}; the errors become errors of the block."""
        cfg = self.server.get_config()
        body = {k: request[k] for k in ("messages", "max_tokens", "temperature")}
        model = request.get("model") or None
        # the models that reason (Qwen3, intern-decision...) do it by default and use hundreds of tokens before answering:
        # off, unless the block asks for it. In LM Studio only reasoning_effort "none" turns it off
        reasoning = bool(request.get("reasoning"))
        cloud = parse_cloud_model(model, cfg)
        if cloud and not model_allowed(cfg, model):
            raise not_allowed_error(model)
        try:
            if cloud:
                payload = {**body, "model": model}
                if cloud[0]["id"] == "inception":  # "instant"/"medium" is Inception's dialect
                    payload["reasoning_effort"] = "medium" if reasoning else "instant"
                elif reasoning:
                    payload["reasoning_effort"] = "medium"
                status, result = cloud_chat(cfg, payload)
                if status == 400 and "reasoning_effort" in payload and "reasoning" in json.dumps(result).lower():
                    del payload["reasoning_effort"]  # value refused by this provider: try again without it
                    status, result = cloud_chat(cfg, payload)
            else:
                model = self.server.ensure_llm(model)  # turns LM Studio on and loads the LLM if needed
                payload = {**body, "model": model, "stream": False}
                effort = None if reasoning else self._reasoning_off(model)
                if effort:
                    payload["reasoning_effort"] = effort
                status, result = self._lmstudio("POST", "/v1/chat/completions", payload)
                if status == 400 and effort and "reasoning" in json.dumps(result).lower():
                    del payload["reasoning_effort"]  # value refused by this model: try again without it
                    status, result = self._lmstudio("POST", "/v1/chat/completions", payload)
                if not reasoning and status < 400 and self._ran_out_thinking(result):
                    # model that does not stop reasoning (e.g. muse-glimmer only goes down to "low"): once with more tokens
                    payload["max_tokens"] = min(LLM_MAX_TOKENS, max(1024, int(payload["max_tokens"]) * 4))
                    registra(self.server.log, N_("[public] LLM {model}: it reasons even with reasoning off, trying again with "
                                                 "{n} tokens"), model=model, n=payload["max_tokens"])
                    status, result = self._lmstudio("POST", "/v1/chat/completions", payload)
        except (OSError, http.client.HTTPException) as exc:
            raise ValueError(t("LM Studio cannot be reached: {error}", error=exc)) from None
        registra(self.server.log, N_("[public] LLM {model} -> {status}"), model=model, status=status)
        if status >= 400 or not isinstance(result, dict):
            error = result.get("error") if isinstance(result, dict) else result
            message = error.get("message", error) if isinstance(error, dict) else error
            raise ValueError(message if cloud else f"LM Studio {status}: {lms_error_hint(message)}")
        message = ((result.get("choices") or [{}])[0] or {}).get("message") or {}
        text = message.get("content") or ""
        if not text.strip() and message.get("reasoning_content"):  # models that reason: the limit ran out while thinking
            raise ValueError(t("the model used all its tokens for reasoning and did not write the answer: raise Max tokens in "
                               "the block or turn reasoning off"))
        usage = result.get("usage") or {}
        return {"testo": text[:LLM_TEXT_MAX],  # it: output name
                "token": int(usage.get("completion_tokens") or 0), "model": model or "",
                "meta": {"model": model or "", "tokens_in": usage.get("prompt_tokens"),  # for the history
                         "chars_in": sum(len(str(m.get("content") or "")) for m in body.get("messages") or [])}}

    def _reasoning_off(self, model):
        """reasoning_effort for "reasoning off", according to what the model declares to LM Studio
        (capabilities.reasoning.allowed_options). Measured on this PC:
        - ["off", "on"] (Qwen3, Gemma 4...): "none" really turns it off (qwen3-0.6b: 3 tokens instead of 170);
        - only levels, e.g. ["low", ..., "xhigh"] (muse-glimmer): "none" is ignored, you can only go down to the lowest
          one declared (128 tokens instead of 223);
        - nothing (it does not reason): no parameter. "off" is not a valid value: LM Studio answers 400."""
        cache = self.server.reasoning_levels
        if model not in cache:
            try:
                status, data = self._lmstudio("GET", "/api/v1/models")
            except (OSError, http.client.HTTPException):
                status, data = 502, {}
            options = None
            for m in (data.get("models") or []) if status < 400 and isinstance(data, dict) else []:
                ids = {m.get("key")} | {i.get("id") for i in m.get("loaded_instances") or []}
                if model in ids:
                    options = ((m.get("capabilities") or {}).get("reasoning") or {}).get("allowed_options") or []
            if options is None:  # model not found in the list: the value that turns off the most common ones
                cache[model] = "none"
            elif not options or "off" in options or "none" in options:
                cache[model] = "none" if options else None
            else:
                cache[model] = next((o for o in ("minimal", "low", "medium") if o in options), "none")
        return cache[model]

    @staticmethod
    def _ran_out_thinking(result):
        """Empty answer because the model used up its tokens reasoning (there is only reasoning_content)."""
        if not isinstance(result, dict):
            return False
        message = ((result.get("choices") or [{}])[0] or {}).get("message") or {}
        return not (message.get("content") or "").strip() and bool(message.get("reasoning_content"))

    def _diretta(self, method, path, body):
        """The list of the models or an evaluation as it is, from LM Studio: (status, JSON, t0). The evaluation goes through
        _systemone like the modules and the flows (pieces, questions in a queue, adaptive limit, usage)."""
        t0 = time.monotonic()
        try:
            if path not in DECISION_PATHS:
                return *self._lmstudio(method, path), t0
            req = self._body_json(body)
            if not req:
                return 400, {"error": t("invalid request body: a JSON object is needed")}, t0
            req["model"] = self.server.ensure_model(req.get("model") or None)  # turns LM Studio on and loads it if needed
            return *(self._systemone(req) if path == "/v1/systemone" else self._lmstudio(method, path, req)), t0
        except ValueError as exc:  # no decision model available, or not allowed
            return 502, {"error": str(exc)}, t0
        except (OSError, http.client.HTTPException) as exc:
            return 502, {"error": t("LM Studio cannot be reached: {error}", error=exc)}, t0

    def _model_settings(self, method, data):
        """GET: profiles saved on the PC. POST {"model", "parallel", "context"}: changes them (empty = LM Studio's default)
        and loads the model again if it is in memory. The other settings (GPU, TTL, advanced) stay in the program."""
        cfg = self.server.get_config()
        if method == "GET":
            return 200, {"profiles": cfg.get("model_settings") or {},
                         "inception": {"model": inception_model_id(cfg), "parallel": inception_parallel(cfg)},
                         "cloud": {p["id"]: {"model": provider_decision_id(cfg, p), "parallel": cloud_parallel(cfg, p)} for p in cloud_providers(cfg)},
                         "limits": {"parallel": PAGE_PARALLEL_MAX, "context_min": PAGE_CONTEXT_MIN,
                                    "inception_parallel": INCEPTION_PARALLEL_MAX, "cloud_parallel": INCEPTION_PARALLEL_MAX}}
        model = data.get("model")
        if not isinstance(model, str) or not model:
            raise ValueError(t("model: which model to change"))
        if not model_allowed(cfg, model):
            raise not_allowed_error(model)
        if parse_cloud_model(model, cfg):
            parallel = page_number(data.get("parallel"), 1, INCEPTION_PARALLEL_MAX, t("parallel requests##setting"))
            profile, _ = self.server.update_profile(model, {"parallel": parallel or str(INCEPTION_PARALLEL)}, False)
            return 200, {"model": model, "settings": profile, "reloading": False}
        status, listing = self._lmstudio("GET", "/api/v1/models")
        found = next((m for m in (listing.get("models") or [] if isinstance(listing, dict) else [])
                      if isinstance(m, dict) and m.get("type") == "decision" and m.get("key") == model), None)
        if status >= 400 or not found:
            return 404, {"error": t("the decision model {model} is not downloaded in LM Studio", model=model)}
        changes = {"parallel": page_number(data.get("parallel"), 1, PAGE_PARALLEL_MAX, t("parallel requests##setting")),
                   "context": page_number(data.get("context"), PAGE_CONTEXT_MIN,
                                          found.get("max_context_length") or 1_048_576, t("context"))}
        profile, reloading = self.server.update_profile(model, changes, bool(found.get("loaded_instances")))
        with lingua.request(None):  # the log is the owner's: the program's language (see registra)
            valori = ", ".join(f"{k} {v}" for k, v in changes.items() if v) or t("LM Studio's values")
            self.server.log(t("[public] settings of {model} from the page: {values} (loading the model again)", model=model,
                              values=valori) if reloading else
                            t("[public] settings of {model} from the page: {values} (valid from the next load)", model=model,
                              values=valori))
        return 200, {"model": model, "settings": profile, "reloading": reloading}

    @staticmethod
    def _voci_flusso(flow, store, flows, prima="", livello=0, visti=()):
        """[(model, type, block)] of a flow and of its body flows (Loop, Video: CORPO in the module), down to
        CORPI_PROFONDITA levels; the blocks with a model of the PC give their own entry with voce_gpu(node)."""
        titles, entries = _titles(flow, {}, shown=True), []
        visti = (*visti, flow.get("name"))
        for n in flow["nodes"]:
            dove = prima + titles[n["id"]]
            tool = TOOLS.get(n["type"])
            if n["type"] == "module":
                entries.append((n.get("model") or (store.get(n.get("template")) or {}).get("model") or "", "decision", dove))
            elif n["type"] == "llm":
                entries.append((n.get("model") or "", "llm", dove))
            elif callable(getattr(tool, "voce_gpu", None)):  # models that run in the program: they count too
                entries.append((tool.voce_gpu(n), "pc", dove))
            campi = getattr(tool, "CORPO", ())
            nome = str(n.get(campi[0]) or "").strip() if campi else ""
            if nome and nome not in visti and livello + 1 <= CORPI_PROFONDITA:
                corpo = flows.get(nome)
                if corpo:
                    dentro = t("{where} › body “{name}” › ", where=dove, name=nome)
                    entries += E2EProxyHandler._voci_flusso(corpo, store, flows, dentro, livello + 1, visti)
        return entries

    def _plan_entries(self, data):
        """Models asked for by a flow ({"flow": name or draft}) or by a module ({"template": name, "model": ...}):
        [(model or "" = default, type, block)] for plan."""
        store, flows = self._stores()
        if data.get("flow") is not None:
            spec = data["flow"]
            flow = flows.get(spec) if isinstance(spec, str) else \
                FlowStore.validate({**(spec or {}), "name": (spec or {}).get("name") or "bozza"})  # it: stored value
            if not flow:
                raise ValueError(t("flow '{name}' not found", name=spec))
            return self._voci_flusso(flow, store, flows)
        template = store.get(data.get("template")) or {}
        return [(data.get("model") or template.get("model") or "", "decision", data.get("template") or t("module"))]

    def _systemone(self, req, quota=1):
        """A System One evaluation: with a model inception/... it goes to the Inception API, otherwise to LM Studio.
        quota: how many evaluations in groups run together (speed of the modules): the pieces share the context."""
        if parse_cloud_model(req.get("model"), self.server.get_config()):
            return cloud_decide(self.server.get_config(), req)
        known = pezzi.known_too_long(req)  # limit of the model already seen: straight to the pieces, no send that would fail
        if not known and self._in_fila_subito(req):  # the questions together do not fit: one at a time, right away
            return self._in_fila(req, quota)
        multi = len(req.get("questions") or {}) >= 2
        status, result = (400, {"error": known}) if known else \
            self._lmstudio("POST", "/v1/systemone", req, dividibile=multi)
        if multi and capienza.contesto_pieno(status, result):
            capienza.impara_ko(req)
            return self._in_fila(req, quota, impara=True)
        if status < 400:
            capienza.impara_ok(req, result)
        return self._in_pieces(req, status, result, quota)

    def _in_fila_subito(self, req):
        """The questions of req together surely do not fit (capienza.py), but the text alone does: if not even alone it fits
        in the context the pieces come first (small pieces: there the questions fit together, few calls)."""
        self._capienza_da_taratura(req.get("model"))
        if not capienza.da_dividere(req):
            return False
        context = (self._limiti(req.get("model")) or {}).get("context")
        return not (context and capienza.token_testo(req) >= context * pezzi.FILL)

    def _capienza_da_taratura(self, model):
        """The first time for every loaded model: the limit of the questions together from the profile of the calibration."""
        tar = getattr(self.server, "taratura", None)
        if not tar or not model or model in tar.applicati:
            return
        tar.applicati.add(model)
        p = tar.profilo(model, self._limiti(model))
        if p:
            capienza_da_profilo(p)

    def _taratura_stato(self):
        """GET /lmsnet/taratura: the loaded decision models, the profiles, the state of the automatic calibration."""
        tar = getattr(self.server, "taratura", None)
        cfg = self.server.get_config()
        caricati = self.server.caricati_decision()
        profili = tar.profili.tutti() if tar else {}
        return {"attiva": tar is not None, "auto": cfg.get("taratura_auto", True) is not False,
                "predefinito": cfg.get("taratura_modello") or TARATURA_MODELLO,  # it: key
                "stato": dict(tar.stato) if tar else None,
                "modelli": [{"modello": m, "limiti": lim,  # it: key
                             "valido": tar is not None and tar.profilo(m, lim) is not None}
                            for m, lim in sorted(caricati.items())],
                "profili": sorted(profili.values(), key=lambda x: x.get("quando") or "", reverse=True)}  # it: key

    def _taratura_ora(self, body):
        """Calibrate now (System area): events start, passo..., then done ({"profilo"}) or error. Without a loaded decision
        model and with "carica": true the default one is loaded (span-02)."""
        tar = getattr(self.server, "taratura", None)
        try:
            data = json.loads(body) if body else {}
            if not isinstance(data, dict):
                raise ValueError(t("invalid request body"))
            if tar is None:
                raise ValueError(t("calibration not available: the HomeDecideck program on the PC does it"))
            caricati = self.server.caricati_decision()
            model = data.get("model") if isinstance(data.get("model"), str) and data.get("model") else None
            if model is None and caricati:
                model = sorted(caricati)[0]
            if model is None and data.get("carica") is True:  # it: key
                voluto = self.server.get_config().get("taratura_modello") or TARATURA_MODELLO  # it: key
                yield {"event": "carico", "model": voluto}
                model = self.server.ensure_model(voluto)
                caricati = self.server.caricati_decision()
            if not model or model not in caricati:
                raise ValueError(t("no decision model is loaded in LM Studio") if not model else
                                 t("the model {model} is not loaded in LM Studio", model=model))
        except ValueError as exc:
            yield {"event": "error", "message": str(exc)}
            return
        except (OSError, http.client.HTTPException) as exc:
            yield {"event": "error", "message": t("LM Studio cannot be reached: {error}", error=exc)}
            return
        stopped, coda, esito = threading.Event(), queue.Queue(), {}
        threading.Thread(target=self._watch_client, args=(stopped, 0.5, N_("calibration of {model} interrupted")),
                         kwargs={"model": model}, daemon=True).start()

        def lavoro():
            try:
                esito["p"] = tar.tara(model, caricati[model], LmsDiretto(self.server).systemone, self.server.carico,
                                    avviso=coda.put, fermato=stopped.is_set, attesa=15,
                                    domande=self.server.domande_taratura())
            except ottimizza.Occupato as exc:
                esito["e"] = exc.motivo
            except Exception as exc:  # noqa: BLE001
                esito["e"] = str(exc)
            finally:
                coda.put(None)
        filo = threading.Thread(target=lingua.carry(lavoro), daemon=True)  # its messages go back to the page
        try:
            filo.start()
            while (ev := coda.get()) is not None:
                yield ev
            if "p" in esito:
                yield {"event": "done", "profilo": esito["p"]}
            else:
                yield {"event": "error", "message": t("calibration failed: {error}", error=esito.get("e"))}
        finally:
            stopped.set()
            filo.join(timeout=30)

    def _in_fila(self, req, quota=1, impara=False):
        """The questions one at a time, in a queue (capienza.py): each one goes through _systemone, so through the pieces too."""
        registra(self.server.log, N_("[public] {model}: {n} questions together do not fit in the context, one at a time"),
                 model=req.get("model"), n=len(req.get("questions") or {}))
        return capienza.in_fila(req, lambda r: self._systemone(r, quota), impara)

    # ---------------------------------------------------------------- speed of the modules (package ottimizza)
    def _velocita(self):
        """The service for the speed of the modules with the dependencies of this proxy."""
        return ottimizza.Servizio(chiama=self._chiama, limiti=self._limiti, throttle=self.server.throttle,
                                  log=self.server.log, storico=self._history,
                                  cloud=lambda m: bool(parse_cloud_model(m, self.server.get_config())),
                                  pezzi_noti=pezzi.known_too_long, carico=self._carico, in_fila=capienza.da_dividere,
                                  profilo=self._profilo_taratura)

    def _profilo_taratura(self, model, limiti):
        tar = getattr(self.server, "taratura", None)
        return tar.profilo(model, limiti) if tar else None

    def _carico(self):
        """(evaluations in progress, slots taken since ever) over all the models of LM Studio: the measurement of the speed
        also sees the requests to the other loaded models, that use the same GPU."""
        return self.server.carico()

    def _chiama(self, req, quota=1):
        return self._systemone(req, quota)

    def _limiti(self, model):
        """{"parallel", "context", "tipo"} of the decision model loaded in LM Studio (None if it is not loaded or LM Studio
        does not respond), remembered for MODEL_READY_TTL seconds."""
        cache = self.server.__dict__.setdefault("limiti_modelli", {})  # it: key
        hit = cache.get(model)
        if hit and time.monotonic() - hit[0] < MODEL_READY_TTL:
            return hit[1]
        try:
            status, data = self._lmstudio("GET", "/api/v1/models")
        except (OSError, http.client.HTTPException):
            return None
        found = ottimizza.limiti_da_elenco(data if status < 400 else None, model)
        cache[model] = (time.monotonic(), found)
        return found

    def _direct_module(self, path, body):
        """Evaluate and CSV of the page send /v1/systemone with the label of the module: if the saved module has the same
        questions and the speed service would do something (plan or first measurement), the evaluation goes through it and
        returns (status, JSON, t0). Otherwise None: _diretta takes care of it."""
        if path != "/v1/systemone" or not getattr(self, "label", None) or not body:
            return None
        data = self._body_json(body)
        questions = data.get("questions")
        if not isinstance(questions, dict) or len(questions) < 2:
            return None
        try:
            store, _ = self._stores()
            template = store.get(self.label)
        except ValueError:  # area deleted from another tab or damaged archive: an evaluation does not need it, so it is
            return None     # made all the same
        if not template or set(questions) != {q["name"] for q in template["questions"]}:
            return None  # unsaved changes with different questions: as today
        try:
            data["model"] = self.server.ensure_model(data.get("model") or None)
        except (ValueError, OSError, http.client.HTTPException):
            return None  # the error is given by the usual path
        if parse_cloud_model(data["model"], self.server.get_config()):
            return None
        area, service = getattr(self, "area", None), self._velocita()
        try:
            if service.azione(data, template, area)[0] == "una":  # it: key
                return None
        except Exception:  # noqa: BLE001 - the speed must never make an evaluation fail
            return None
        t0 = time.monotonic()
        try:
            status, result = service.valuta(data, template, store, area, getattr(self, "group", None))
        except ValueError as exc:
            status, result = 400, {"error": str(exc)}
        except (OSError, http.client.HTTPException) as exc:
            status, result = 502, {"error": t("LM Studio cannot be reached: {error}", error=exc)}
        return status, result, t0

    def _optimize_set(self, store, data):
        """{name, auto?, clear?, model?}: automatic measurement on or off, plans removed (of all the models or of one)."""
        name = data.get("name")
        if not store.get(name):
            return 404, {"error": t("module not found")}
        auto = data.get("auto")
        if auto is not None and not isinstance(auto, bool):
            raise ValueError(t("{name}: true or false", name="auto"))
        model = data.get("model") if isinstance(data.get("model"), str) and data.get("model") else None
        clear = data.get("clear") is True

        def change(record):
            record = ottimizza.con_auto(record or {}, auto)
            return ottimizza.senza_piani(record, model) if clear else record
        record = store.set_optimization(name, change)
        self._velocita().dimentica(name, getattr(self, "area", None), model)  # measured again right away, without pauses
        with lingua.request(None):  # the log is the owner's: the program's language (see registra)
            cambi = [t("speed")]
            if auto is not None:
                cambi.append(t("automatic measurement on") if auto else t("automatic measurement off"))
            if clear:
                cambi.append(t("plans removed ({models})", models=model or t("all the models")))
            self.server.log(t("[public] module {name}: {what}", name=name, what=", ".join(cambi)))
        return 200, {"template": name, "ottimizzazione": record}

    def _optimize(self, body):
        """Optimize now: measures the divisions of the module's questions with this input and saves the fastest one.
        Events like run_flow: start, riferimento, prova..., scartata..., then done or error."""
        try:
            data = json.loads(body) if body else {}
            if not isinstance(data, dict):
                raise ValueError(t("invalid request body"))
            store, _ = self._stores()
            sistema.check_writable(getattr(self, "area", None) or "")  # the plan is saved in the module: not in System
            template = store.get(data.get("name"))
            if not template:
                yield {"event": "error", "message": t("module '{name}' not found", name=data.get("name"))}
                return
            if len(template["questions"]) < 2:
                yield {"event": "error", "message": t("at least two questions are needed to divide them")}
                return
            state, questions = fill_template(template, data.get("variables") or {}, data.get("options") or {})
            images = data.get("images") or []
            if not isinstance(images, list) or not all(isinstance(i, str) and i.startswith("data:") for i in images):
                raise ValueError(t("images: a list of data: URLs (images in base64)"))
            if state in ("", None) and not images:
                raise ValueError(t("empty input: write a text or add an image"))
            model = self.server.ensure_model(data.get("model") or template["model"] or None)
            if parse_cloud_model(model, self.server.get_config()):
                yield {"event": "error", "message": t("Optimize now works only for the decision models of LM Studio on the PC: "
                                                      "the models in the cloud have limits of requests per minute and cost "
                                                      "per token")}
                return
            if self._limiti(model) is None:
                yield {"event": "error", "message": t("the model is not loaded in LM Studio")}
                return
        except ValueError as exc:
            yield {"event": "error", "message": str(exc)}
            return
        except (OSError, http.client.HTTPException) as exc:
            yield {"event": "error", "message": t("LM Studio cannot be reached: {error}", error=exc)}
            return
        req = {"model": model, "state": state if state is not None else "", "questions": to_systemone(questions)}
        if images:
            req["images"] = images
        mode = data.get("modo") if data.get("modo") in ("completa", "rapida") else "completa"
        stopped = threading.Event()  # page closed or Stop: the measurement stops and saves nothing
        threading.Thread(target=self._watch_client,
                         args=(stopped, 0.5, N_("Optimize now of the module {name} interrupted by whoever asked for it")),
                         kwargs={"name": template["name"]}, daemon=True).start()
        try:
            for ev in self._velocita().ottimizza_ora(req, template, store, getattr(self, "area", None), mode,
                                                     stopped.is_set):
                if ev.get("event") == "done":  # the answers of the single call in the format of /lmsnet/run
                    ev = {**{k: v for k, v in ev.items() if k != "risposte"},  # it: key
                          "answers": from_systemone(ev.get("risposte"), questions)}  # it: key
                yield ev
        finally:
            stopped.set()

    # ---------------------------------------------------------------- shorter prompt (package accorcia)
    def _accorciatore(self):
        """The shortening of the modules with the dependencies of this proxy (like _velocita)."""
        return accorciatore_di(self)

    @staticmethod
    def _opzioni_accorcia(data):
        """The options of POST /lmsnet/templates/accorcia, checked (ValueError with a readable text)."""
        images = data.get("images") or []
        if not isinstance(images, list) or not all(isinstance(i, str) and i.startswith("data:") for i in images):
            raise ValueError(t("images: a list of data: URLs (images in base64)"))
        variables = data.get("variables") or {}
        if not isinstance(variables, dict):
            raise ValueError(t("variables: an object {name: value}"))
        righe = data.get("righe") or []  # it: key
        if not isinstance(righe, list) or not all(isinstance(r, dict) for r in righe):
            raise ValueError(t("righe: a list of objects {column: value} (the rows of the CSV)"))
        llm = data.get("modello_llm") or ""  # it: key
        if not isinstance(llm, str):
            raise ValueError(t("modello_llm: the name of the LLM"))
        massimo = data.get("max_esempi")
        if massimo not in (None, ""):
            if isinstance(massimo, bool) or not isinstance(massimo, int) or not 1 <= massimo <= accorcia.ESEMPI_MAX:
                raise ValueError(t("max_esempi: from 1 to {n}", n=accorcia.ESEMPI_MAX))
        for k in ("auto", "forza", "csv_cloud"):
            if data.get(k) not in (None, True, False):
                raise ValueError(t("{name}: true or false", name=k))
        return {"modello_llm": llm, "variabili": variables, "righe": righe[:accorcia.esempi.RIGHE_MAX],  # it: keys
                "immagini": images, "auto": data.get("auto") is True, "forza": data.get("forza") is True,  # it: key
                "max_esempi": massimo or None, "csv_cloud": data.get("csv_cloud") is True}

    def _accorcia(self, body):
        """Shorter prompt: an LLM shortens the module's texts, instructions and descriptions, the decision model verifies on
        the examples that the answers do not change. Events start, esempi, riferimento, copertura, proposte, scartata,
        blocco, prova, finale, then done (rapporto, applicato, modulo) or error. Unlike Optimize now the models in the cloud
        are allowed (there the gain counts more). Never in System."""
        try:
            data = json.loads(body) if body else {}
            if not isinstance(data, dict):
                raise ValueError(t("invalid request body"))
            store, _ = self._stores()
            sistema.check_writable(getattr(self, "area", None) or "")  # the shortening is saved in the module
            template = store.get(data.get("name"))
            if not template:
                yield {"event": "error", "message": t("module '{name}' not found", name=data.get("name"))}
                return
            opzioni = self._opzioni_accorcia(data)
            opzioni["model"] = self.server.ensure_model(data.get("model") or template["model"] or None)
        except ValueError as exc:
            yield {"event": "error", "message": str(exc)}
            return
        except (OSError, http.client.HTTPException) as exc:
            yield {"event": "error", "message": t("LM Studio cannot be reached: {error}", error=exc)}
            return
        stopped = threading.Event()  # page closed or Stop: it stops and saves nothing
        threading.Thread(target=self._watch_client,
                         args=(stopped, 0.5, N_("Shorten prompt of the module {name} interrupted by whoever asked for it")),
                         kwargs={"name": template["name"]}, daemon=True).start()
        try:
            yield from self._accorciatore().accorcia(template, store, getattr(self, "area", None) or aree.GENERAL,
                                                     opzioni, stopped.is_set)
        finally:
            stopped.set()

    @staticmethod
    def _crea_dati(body, valida):
        """The body of Create module / Create flow: texts checked and base (the one to edit) cleaned by valida."""
        data = json.loads(body) if body else {}
        if not isinstance(data, dict):
            raise ValueError(t("invalid request body"))
        for k in ("descrizione", "esempio", "llm", "modifica"):
            if data.get(k) is not None and not isinstance(data.get(k), str):
                raise ValueError(t("{name}: a text", name=k))
        if data.get("base") is not None:
            if not isinstance(data["base"], dict):
                raise ValueError(t("base: the module or the flow to edit"))
            data["base"] = valida(data["base"])
        return data

    def _crea_modulo(self, body):
        """Create module with the LLM: {descrizione, esempio?, llm?, base?, modifica?} -> events start, carico, scrittura,
        correzione, then done (module NOT saved, example, notes) or error. With base and modifica the LLM touches up the
        module base. Always a local LLM; never in the System area (nothing is created there)."""
        try:
            data = self._crea_dati(body, TemplateStore.validate)
            store, _ = self._stores()
            esistenti = [t["name"] for t in store.list()]
        except ValueError as exc:
            yield {"event": "error", "message": str(exc)}
            return
        cfg = self.server.get_config
        creatore = crea_modulo.Creatore(
            genera=self._generate, costruisci=llm_build, valida=TemplateStore.validate,
            flusso_system=lambda: self.server.flusso_system(crea_modulo.FLUSSO_CREA), llm_locali=self.server.llm_locali,
            cloud=lambda m: bool(parse_cloud_model(m, cfg())), cfg=cfg, log=self.server.log)
        yield from self._interrompibile(N_("Create module interrupted by whoever asked for it"), creatore.crea(
            data.get("descrizione"), data.get("esempio") or "", data.get("llm") or None, esistenti,
            getattr(self, "area", None) or aree.GENERAL, data.get("base"), data.get("modifica") or ""))

    def _interrompibile(self, che, eventi):
        """The events of work done with the LLM (_generate): if the page goes away the running generation is closed."""
        self.fermo = fermo = interruzione.Interruzione()
        threading.Thread(target=self._watch_client, args=(fermo, 0.5, che), daemon=True).start()
        try:
            yield from eventi
        finally:
            fermo.set()

    def _strumenti_stato(self):
        """The state of the blocks that depend on the PC, for the page's palette (from the register MODELLI_PC): allowed and
        installed, in memory or not. The first time a model is ready it writes its area with the examples."""
        cfg = self.server.get_config()
        return {**modelli_pc.stato_pagina(MODELLI_PC, cfg, self.server.semina),
                "php_audit": {"consentito": True, "area_esempi": self.server.semina_php(),  # it uses no models
                              "area_nome": esempi_php.AREA}}

    def _python(self, path, data):
        """The Python functions from the page: /sblocca {password} -> {gettone, scade_s}; with the token /leggi {file}
        -> {codice}, /salva {file, codice} -> {file, funzioni}, /elimina {file}. All this only if the Python block is
        allowed; the password is verified by the PC (python_codice)."""
        ok, motivo = python_stato(self.server.get_config())
        if not ok:
            return 403, {"error": motivo}
        try:
            if path == "/lmsnet/python/sblocca":
                return 200, {"gettone": APPROVAZIONE_PY.sblocca(str(data.get("password") or "")),
                             "scade_s": python_codice.GETTONE_S}
            if not APPROVAZIONE_PY.valido(data.get("gettone")):
                return 403, {"error": t("Python: unlock again with the password (15 minutes gone by, or never unlocked)"),
                             "sblocca": True}
            cartella = funzioni_cartella(self.server.get_config())
            if path == "/lmsnet/python/leggi":
                return 200, {"file": str(data.get("file") or ""), "codice": python_codice.leggi(cartella, data.get("file"))}
            if path == "/lmsnet/python/salva":  # it: endpoint
                esito = python_codice.salva(cartella, data.get("file"), data.get("codice"))
                registra(self.server.log, N_("[public] Python functions: saved {file}.py from the page ({n} functions)"),
                         file=esito["file"], n=len(esito["funzioni"]))
                return 200, esito
            if path == "/lmsnet/python/elimina":  # it: endpoint
                esito = python_codice.elimina(cartella, data.get("file"))
                registra(self.server.log, N_("[public] Python functions: deleted {file}.py from the page"), file=esito["file"])
                return 200, esito
        except ValueError as exc:
            # unlocking: no password chosen, wrong or blocked; the others: the file or its code
            return (403 if path == "/lmsnet/python/sblocca" else 400), {"error": str(exc)}
        return 404, {"error": t("unknown request for the Python functions")}

    def _voce(self, path, data):
        """Microphone of the page: /apri {silenzio_s, durata_max, pausa_s (Call only)} -> {sessione}; /audio
        {sessione, pcm (PCM 16 bit 16 kHz base64)} -> text up to there (and turns and answers in a call); /fine
        {sessione} -> closes (the final text arrives with /audio or to the flow)."""
        if path == "/lmsnet/voce/apri":  # it: endpoint
            ok, motivo = voce_stato(self.server.get_config())
            if not ok:
                return 403, {"error": motivo}
            pausa = data.get("pausa_s")
            if pausa not in (None, ""):  # a call: the pause closes the turn, the long silence closes the call
                pausa = min(max(float(pausa), 0.3), 5.0)
                silenzio = min(max(float(data.get("silenzio_s") or 60), 10.0), 600.0)
            else:
                pausa = None
                silenzio = min(max(float(data.get("silenzio_s") or voce_sessioni.SILENZIO_S), 1.0), 30.0)
            durata = min(max(float(data.get("durata_max") or voce_sessioni.DURATA_MAX_S), 5.0), 3600.0)
            sessione = SESSIONI_VOCE.apri(silenzio, durata, pausa)
            registra(self.server.log, N_("[public] microphone open (session {id}…)"), id=sessione.id[:6])
            return 200, sessione.stato()
        sessione = SESSIONI_VOCE.get(data.get("sessione"))
        if path == "/lmsnet/voce/audio":
            from strumenti import voce_audio
            sessione.audio(voce_audio.da_pcm16(data.get("pcm")))
            return 200, sessione.stato()
        if path == "/lmsnet/voce/fine":
            sessione.fine("ferma")  # it: stored value
            return 200, sessione.stato()
        return 404, {"error": t("unknown request for the microphone")}

    def _foto(self, method, path, data):
        """Pictures kept in assets for the flows. GET gives the list, POST {nome, data} saves one, /leggi {nome} gives its data
        URL back, /elimina {nome} removes it from the folder."""
        archivio = self.server.foto
        if path == "/lmsnet/foto" and method == "GET":  # it: endpoint
            return 200, {"foto": archivio.elenco()}  # it: key
        if path == "/lmsnet/foto":  # it: endpoint
            salvata = archivio.salva(data.get("nome"), data.get("data"))
            registra(self.server.log, N_("[public] photo saved: {name} ({kb} KB)"), name=salvata["nome"],
                     kb=salvata["byte"] // 1024)
            return 200, {"foto": salvata}  # it: key
        if path == "/lmsnet/foto/leggi":  # it: endpoint
            return 200, {"nome": data.get("nome"), "data": archivio.leggi(data.get("nome"))}
        if path == "/lmsnet/foto/elimina":  # it: endpoint
            if archivio.elimina(data.get("nome")):
                return 200, {"eliminata": data.get("nome")}
            return 404, {"error": t("photo not found")}
        return 404, {"error": t("unknown request for the photos")}

    def _crea_flusso(self, body):
        """Create flow with the LLM: {descrizione, esempio?, llm?, base?, modifica?} -> events start, carico, passo, moduli,
        modulo, correzione, then done (flow NOT saved, example, new modules SAVED because the flow uses them, errors left,
        notes) or error. With base and modifica the LLM touches up the flow base. The same local LLM as Create module;
        never in the System area."""
        try:
            data = self._crea_dati(body, FlowStore.validate)
            store, flows = self._stores()
            moduli, flussi = store.list(), flows.list()
        except ValueError as exc:
            yield {"event": "error", "message": str(exc)}
            return
        cfg, area = self.server.get_config, getattr(self, "area", None) or aree.GENERAL
        creatore = crea_modulo.Creatore(
            genera=self._generate, costruisci=llm_build, valida=TemplateStore.validate,
            flusso_system=lambda: self.server.flusso_system(crea_modulo.FLUSSO_CREA), llm_locali=self.server.llm_locali,
            cloud=lambda m: bool(parse_cloud_model(m, cfg())), cfg=cfg, log=self.server.log)
        progettista = crea_flusso.Progettista(
            genera=self._generate, costruisci=llm_build, creatore=creatore, valida=FlowStore.validate,
            verifica=lambda fl, nuovi: check_flow(fl, lambda n: nuovi.get(n) or store.get(n), flows.get),
            salva_modulo=store.save, flusso_system=lambda: self.server.flusso_system(crea_flusso.FLUSSO_FLUSSO),
            llm_locali=self.server.llm_locali, log=self.server.log,
            opzionali=lambda: modelli_pc.opzionali(MODELLI_PC, cfg()))
        yield from self._interrompibile(N_("Create flow interrupted by whoever asked for it"), progettista.crea(
            data.get("descrizione"), data.get("esempio") or "", data.get("llm") or None, moduli, flussi, area,
            data.get("base"), data.get("modifica") or ""))

    def _accorcia_applica(self, body):
        """Applies the shorter prompt: {name, rapporto, scelte} (final check done again if the choice is different from the
        verified one), {name, originale: true} (back to the user's text) or {name, auto: true|false|null}.
        Events: finale (only if the check is done again), then done (modulo, prompt_originale) or error."""
        try:
            data = json.loads(body) if body else {}
            if not isinstance(data, dict):
                raise ValueError(t("invalid request body"))
            store, _ = self._stores()
            sistema.check_writable(getattr(self, "area", None) or "")
            template = store.get(data.get("name"))
            if not template:
                yield {"event": "error", "message": t("module '{name}' not found", name=data.get("name"))}
                return
        except ValueError as exc:
            yield {"event": "error", "message": str(exc)}
            return
        stopped = threading.Event()
        threading.Thread(target=self._watch_client, args=(stopped, 0.5, N_("Applying the shorter prompt interrupted")),
                         daemon=True).start()
        try:
            yield from self._accorciatore().applica(template, store, getattr(self, "area", None) or aree.GENERAL,
                                                    data, stopped.is_set)
        except ValueError as exc:
            yield {"event": "error", "message": str(exc)}
        finally:
            stopped.set()

    def _in_pieces(self, req, status, result, quota=1):
        """Input longer than the model's context: it is evaluated in pieces (pezzi.py). Otherwise the answer as it is."""
        text = json.dumps(result)
        size = pezzi.too_long(text) if status >= 400 else None  # context (400) or physical batch of Clef (500)
        if not size:
            return status, result
        registra(self.server.log, N_("[public] input too long for {model} ({n} tokens, limit {limit}): evaluated in pieces, in "
                                     "parallel"), model=req.get("model"), n=size[0], limit=size[1])
        status, result = pezzi.evaluate(req, lambda r: self._lmstudio("POST", "/v1/systemone", r), *size,
                                        kind=pezzi.kind_of(text), quota=quota)
        if status < 400:
            registra(self.server.log, N_("[public] {model}: divided into {n} pieces"), model=req.get("model"),
                     n=result["pieces"]["count"])
        return status, result

    def _cloud(self, path, body):
        """Direct requests served without LM Studio: the list of the models with Inception's one (if there is the key) and
        the evaluations with a model inception/... Returns (status, JSON), or None: then it goes to LM Studio."""
        cfg = self.server.get_config()
        if path == "/api/v1/models":  # with Inception's models and only the allowed ones
            if not cloud_models_entries(cfg) and cfg.get("allowed_models") is None:
                return None
            try:
                status, data = self._lmstudio("GET", "/api/v1/models")
            except (OSError, http.client.HTTPException):
                status, data = 502, {}  # LM Studio off: Inception's models are left
            data = data if status < 400 and isinstance(data, dict) else {}
            cloud = cloud_models_entries(cfg)
            listed = [m for m in [*(data.get("models") or []), *cloud] if isinstance(m, dict) and model_allowed(cfg, m.get("key"))]
            return 200, {**data, "models": listed}
        if path not in ("/v1/systemone", "/v1/decisions") or not body:
            return None
        data = self._body_json(body)
        model = cloud_model(data.get("model") or None, cfg) if data else None
        if not model:
            return None  # LM Studio's, or an invalid body (_diretta says so)
        if not model_allowed(cfg, model):
            return 400, {"error": str(not_allowed_error(model))}
        try:
            if path == "/v1/systemone":
                return cloud_decide(cfg, {**data, "model": model})
            # /v1/decisions (OpenAI): questions in a list and answers in a list, converted from and to System One
            questions = [normalize_question(q) for q in data.get("questions") or []]
            if not questions:
                raise ValueError(t("at least one question is needed"))
            status, result = cloud_decide(cfg, {"model": model, "state": openai_input_state(data.get("input")),
                                                    "questions": to_systemone(questions)})
            if status < 400:
                result = {"model": model, "answers": from_systemone(result.get("answers"), questions),
                          "usage": result.get("usage")}
            return status, result
        except ValueError as exc:
            return 400, {"error": str(exc)}


class LmsDiretto:
    """Direct calls to LM Studio without a request from the page (the calibration): the same path as
    E2EProxyHandler._lmstudio (adaptive limit, usage counter, real tokens), without pieces and without dividing the
    questions, and a "context full" by itself comes back right away (the calibration measures it). Background work: a model
    that the program unloaded in the meantime is not loaded again (ModelloFuori)."""
    ricarica = False
    _lmstudio = E2EProxyHandler._lmstudio
    _count_lms = staticmethod(E2EProxyHandler._count_lms)

    def __init__(self, server):
        self.server = server

    def systemone(self, req):
        return self._lmstudio("POST", "/v1/systemone", req, dividibile=True)


class AccorciaDiretto(LmsDiretto):
    """The paths of a request from the page without the socket (the automatic mode of the shorter prompt): evaluations
    with pieces, capacity and cloud like _systemone, the LLM like an LLM block, the history of the module's area."""
    _systemone = E2EProxyHandler._systemone
    _in_fila = E2EProxyHandler._in_fila
    _in_fila_subito = E2EProxyHandler._in_fila_subito
    _in_pieces = E2EProxyHandler._in_pieces
    _capienza_da_taratura = E2EProxyHandler._capienza_da_taratura
    _limiti = E2EProxyHandler._limiti
    _generate = E2EProxyHandler._generate
    _reasoning_off = E2EProxyHandler._reasoning_off
    _ran_out_thinking = staticmethod(E2EProxyHandler._ran_out_thinking)
    _history = E2EProxyHandler._history
    _profilo_taratura = E2EProxyHandler._profilo_taratura
    _stores = E2EProxyHandler._stores
    label = group = row = None

    def __init__(self, server, area=None):
        super().__init__(server)
        self.area = area


def modello_del_modulo(template, cfg, caricati):
    """The decision model the module runs with right now via the API and in the flows without a chosen model, like
    ensure_model but without loading anything: the module's own, the default cloud engine, the program's default if it is
    loaded, the first loaded one. caricati() -> ids of the loaded and allowed decision models (called only if needed). None
    if it is not known (nothing loaded)."""
    voluto = (template or {}).get("model") or None
    cloud = cloud_model(voluto, cfg)
    if cloud:
        return cloud
    if voluto:
        return voluto
    elenco = caricati() or []
    default = cfg.get(DEFAULT_MODEL_KEY["decision"])
    return default if default in elenco else (elenco[0] if elenco else None)


def accorciatore_di(h):
    """accorcia.Accorciatore with the program's paths from h (a request from the page or AccorciaDiretto): direct
    evaluations (_systemone: so the automatic measurement of the speed does not start during the trials), the LLM like an
    LLM block (_generate, reasoning off), the System flows as the source of the prompts."""
    server = h.server

    def cfg():
        return server.get_config()

    def prepara(template, variabili):
        state, domande = fill_template(template, variabili)
        return state, to_systemone(domande)

    def copie(template):
        """The other areas with the same module (same texts): shortening it here does not change them."""
        qui, firma, out = getattr(h, "area", None) or aree.GENERAL, accorcia.originale.firma(template), []
        for a in server.areas.list():
            if a["id"] == qui or sistema.is_locked(a):
                continue
            try:
                altro = server.area_stores(a["id"])[0].get(template["name"])
            except (OSError, ValueError):
                continue
            if altro and accorcia.originale.firma(altro) == firma:
                out.append(aree.nome(a) or a["id"])
        return out

    def modello_modulo(template):
        conf = cfg()
        return modello_del_modulo(template, conf, lambda: [m for m in server.caricati_decision() if model_allowed(conf, m)])
    return accorcia.Accorciatore(
        chiama=h._systemone, genera=h._generate, costruisci=llm_build, prepara=prepara, limiti=h._limiti,
        profilo=h._profilo_taratura, registro=ottimizza.REGISTRO, cloud=lambda m: bool(parse_cloud_model(m, cfg())),
        log=server.log, storico=h._history, flusso_system=server.flusso_system,
        flussi_area=lambda: h._stores()[1].list(), csv_dir=CSV_DIR, cfg=cfg, caricati_llm=server.caricati_llm,
        consentito=lambda m: model_allowed(cfg(), m), chiave_cloud=lambda: bool(inception_key(cfg())), copie=copie,
        modello_modulo=modello_modulo, normalizza=TemplateStore.validate)


def capienza_da_profilo(profilo):
    """The limit of the questions together measured by the calibration goes to capienza.py (if the model has one)."""
    cap = (profilo or {}).get("capienza") or {}
    if cap.get("ko"):
        capienza.imposta(profilo["modello"], ko=cap["ko"], ok=cap.get("ok"),  # it: key
                         per_token=profilo.get("per_token"))


class E2EProxy(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # with the standard 5, 32 new connections together waited 500 ms (Windows refuses and retries)
    # on Windows SO_REUSEADDR lets the same port be opened twice: a second copy of the program settled next to the first
    # without an error, and the requests went at random to one or the other. Here a busy port is an error
    allow_reuse_address = os.name != "nt"

    def server_bind(self):  # HTTPServer's own also asks the DNS for the name of the PC: 1.3 s lost at the start
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def __init__(self, upstream_host, upstream_port, e2e, log, serve_page=True, ensure_model=None, get_config=None,
                 update_profile=None, ensure_llm=None, plan=None, host=BIND_LOCAL, port=0):
        # host/port: 127.0.0.1 and a free port for the tunnel; 0.0.0.0 and a fixed port for the home page
        super().__init__((host, port), E2EProxyHandler)
        self.upstream_host, self.upstream_port = upstream_host, upstream_port
        self.e2e, self.log = e2e, log
        self.rifiuti = registro_rifiuti.Rifiuti(lambda riga: self.log(riga))
        self.get_config = get_config or (lambda: {})  # http_local: HTTP requests of the flows to the home network
        TOOLS["video"].configura(webcam=lambda: bool(self.get_config().get("webcam")))  # for the check of the flows
        # ensure_model / ensure_llm(wanted) -> id of the ready model; without a Controller only the ones already loaded
        self.ensure_model = ensure_model or self._loaded_model
        self.ensure_llm = ensure_llm or self._loaded_llm
        # plan(models asked for) -> memory and requests together; without a Controller no GPU and no settings
        self.plan = plan or (lambda entries: plan_report(entries, pc_modelli(self.get_config()), None, self.get_config()))
        # update_profile(model, changes, in memory) -> (profile, reload started); without a Controller it only saves
        self.update_profile = update_profile or (lambda key, changes, loaded: (apply_profile(self.get_config(), key, changes), False))
        self.guida = guida_api.Elenco(self._modelli_guida)  # llms-guide.md with the list of the models
        self.serve_page = serve_page  # serve decisioni.html from the tunnel (handy, but the tunnel sees the page)
        self.templates = TemplateStore()
        self.flows = FlowStore()
        self.areas = aree.Areas(APP_DIR, lambda t, f: (TemplateStore(t), FlowStore(f)))  # the other tabs of the page
        self.history = storico.Storico(HISTORY_DIR)  # history of the runs (measurements only)
        self.throttles, self._throttles_lock = {}, threading.Lock()
        self.lavoro = LavoroVero()  # requests from the page and the API that use the models (automatic mode)
        self.reasoning_levels = {}  # model -> reasoning_effort that turns off (or lowers) its reasoning
        self.limiti_modelli = {}  # model -> (when, slots and context): cache of _limiti (speed of the modules)
        self.taratura = None  # shared ottimizza.Taratore (the Controller sets it): without it, no calibration
        # the blocks with a model of the PC (register MODELLI_PC): folder from the config, consent from Allowed on the page
        modelli_pc.configura_tutti(MODELLI_PC, self.get_config, log)
        # photos saved from the page to use them again in the flows
        self.foto = foto.Foto(lambda: ASSETS_DIR / "foto")  # it: folder

    def semina_php(self):
        """The examples of the PHP analysis block in the php area, only once (esempi_php.py): the id of the area if they
        were written now, otherwise None."""
        try:
            with lingua.request(None):  # they are saved: in the program's language, not in the one of the page that asks
                return esempi_php.semina(self.areas, self.log)
        except (OSError, ValueError) as exc:
            registra(self.log, N_("Area {area}: PHP analysis examples not written ({error})"), area=esempi_php.AREA, error=exc)
            return None

    def semina(self, chiave):
        """The examples of the PC model `chiave` in its area, only once (register MODELLI_PC): the id of the area if they
        were written now, otherwise None."""
        with lingua.request(None):  # like semina_php
            return modelli_pc.semina(VOCI_PC[chiave], self.areas, self.log)

    def semina_tribe(self):  # the previous names, for whoever uses them (tests)
        return self.semina(TRIBE_KEY)

    def semina_profondita(self):
        return self.semina(PROFONDITA_KEY)

    def semina_serie(self):
        return self.semina(TIMESTRAL_KEY)

    def area_stores(self, area=None):
        """(modules, flows) of an area: Generale (or no area given) = the usual files next to the program."""
        if not area or area == aree.GENERAL:
            return self.templates, self.flows
        return self.areas.stores(area)

    def _modelli_guida(self):
        """(allowed models, does LM Studio respond?) for the public guide of the API: the same as /api/v1/models."""
        cfg = self.get_config()
        conn = lms_rete.Connessione(self.upstream_host, self.upstream_port, timeout=5)
        try:
            conn.request("GET", "/api/v1/models")
            resp = conn.getresponse()
            data = json.loads(resp.read())
            locali = data.get("models") if resp.status < 400 and isinstance(data, dict) else None
        except (OSError, http.client.HTTPException, ValueError):
            locali = None
        finally:
            conn.close()
        tutti = [m for m in [*(locali or []), *cloud_models_entries(cfg)] if isinstance(m, dict)]
        return [m for m in tutti if model_allowed(cfg, m.get("key"))], locali is not None

    @property
    def upstream(self):
        return self.upstream_host, self.upstream_port

    @upstream.setter
    def upstream(self, value):
        self.upstream_host, self.upstream_port = value

    def carico(self):
        """(evaluations in progress, slots taken since ever) over all the models of LM Studio (there is one GPU)."""
        with self._throttles_lock:
            tutti = list(self.throttles.values())
        return sum(t.active for t in tutti), sum(t.presi for t in tutti)

    def caricati_decision(self):
        """{model: {"parallel", "context", "tipo"}} of the decision models loaded in LM Studio ({} if it does not respond)."""
        conn = lms_rete.Connessione(self.upstream_host, self.upstream_port, timeout=10)
        try:
            conn.request("GET", "/api/v1/models")
            data = json.loads(conn.getresponse().read())
        except (OSError, http.client.HTTPException, ValueError):
            return {}
        finally:
            conn.close()
        out = {}
        for m in data.get("models") or [] if isinstance(data, dict) else []:
            if isinstance(m, dict) and m.get("type") == "decision":
                for inst in m.get("loaded_instances") or []:
                    if isinstance(inst, dict) and inst.get("id"):
                        out[inst["id"]] = ottimizza.limiti_da_elenco({"models": [m]}, inst["id"])
        return out

    def domande_taratura(self):
        """The questions of the module "taratura" of the System area [(name, question)], or None (the ones of testo_prova)."""
        try:
            tpl = self.area_stores(sistema.SYSTEM)[0].get("taratura")
        except (OSError, ValueError, KeyError):
            return None
        domande = [(q["name"], q["instructions"]) for q in (tpl or {}).get("questions") or []
                   if q.get("type") == "predicate" and q.get("name") and q.get("instructions")]
        return domande or None

    def flusso_system(self, nome):
        """A flow of the System area (the prompts of the shorter prompt), or the copy in the program if it is missing."""
        try:
            flusso = self.area_stores(sistema.SYSTEM)[1].get(nome)
        except (OSError, ValueError, KeyError):
            flusso = None
        return (flusso or accorcia.prompt.FLUSSI.get(nome) or crea_modulo.FLUSSI_CREA.get(nome)
                or crea_flusso.FLUSSI_FLUSSO.get(nome))

    def llm_locali(self):
        """The LLMs of LM Studio (also not loaded): [{"id", "caricato", "consentito"}] ([] if it does not respond)."""
        conn = lms_rete.Connessione(self.upstream_host, self.upstream_port, timeout=10)
        try:
            conn.request("GET", "/api/v1/models")
            data = json.loads(conn.getresponse().read())
        except (OSError, http.client.HTTPException, ValueError):
            return []
        finally:
            conn.close()
        cfg = self.get_config()
        return [{"id": m["key"], "caricato": bool(m.get("loaded_instances")),  # it: key
                 "consentito": model_allowed(cfg, m["key"])}
                for m in (data.get("models") or [] if isinstance(data, dict) else [])
                if isinstance(m, dict) and m.get("type") == "llm" and m.get("key")]

    def caricati_llm(self):
        """The ids of the LLMs loaded in LM Studio and allowed ([] if it does not respond)."""
        conn = lms_rete.Connessione(self.upstream_host, self.upstream_port, timeout=10)
        try:
            conn.request("GET", "/api/v1/models")
            data = json.loads(conn.getresponse().read())
        except (OSError, http.client.HTTPException, ValueError):
            return []
        finally:
            conn.close()
        cfg = self.get_config()
        return [inst["id"] for m in (data.get("models") or [] if isinstance(data, dict) else [])
                if isinstance(m, dict) and m.get("type") == "llm" and model_allowed(cfg, m.get("key"))
                for inst in m.get("loaded_instances") or [] if isinstance(inst, dict) and inst.get("id")]

    def throttle(self, model):
        """Adaptive limit of the evaluations made together towards a model of LM Studio (see Throttle)."""
        with self._throttles_lock:
            return self.throttles.setdefault(str(model), Throttle())

    def handle_error(self, request, client_address):
        self.rifiuti.segna(client_address[0], t("error: {error}", error=sys.exc_info()[1]))  # anybody can cause these too

    def _loaded_model(self, wanted=None):
        cloud = cloud_model(wanted, self.get_config()) or wanted
        if cloud and not model_allowed(self.get_config(), cloud):
            raise not_allowed_error(cloud)
        return cloud or self._first_loaded("decision")

    def _loaded_llm(self, wanted=None):
        if wanted and not model_allowed(self.get_config(), wanted):
            raise not_allowed_error(wanted)
        return wanted or self._first_loaded("llm")

    def _first_loaded(self, kind):
        conn = lms_rete.Connessione(self.upstream_host, self.upstream_port, timeout=30)
        try:
            conn.request("GET", "/api/v1/models")
            data = json.loads(conn.getresponse().read())
        except (OSError, http.client.HTTPException, ValueError):
            data = {}
        finally:
            conn.close()
        for m in data.get("models", []) if isinstance(data, dict) else []:
            if m.get("type") == kind and m.get("loaded_instances") and model_allowed(self.get_config(), m.get("key")):
                return m["loaded_instances"][0]["id"]
        raise ValueError(t("no {kind} allowed on the page is loaded in LM Studio", kind=t(KIND_LABEL[kind])))


# ---------------------------------------------------------------- logic (window and terminal)
class AvvioAnnullato(Exception):
    """«Stop» or the closing of the program while Internet access was starting."""


class Controller:
    def __init__(self, log, on_public_url=None, get_config=None):
        self.lms = find_lms()
        self.log = log
        self.get_config = get_config or (lambda: {})  # port, listening, default model and profiles
        self.closing = False  # the program is closing: LM Studio is not turned on again and no models are loaded
        self._model_lock = threading.RLock()  # one load at a time (also inside _ensure_model)
        self.on_profile = lambda key, profile: None  # profile changed from the page: the window updates its fields
        self.on_config = lambda: None  # configuration changed from here (names of the models): to be saved
        self._ready = {}  # requested model -> (instant, ready id): no lms at every question of a flow
        self._info = {}   # model key -> (bytes of the weights, maximum context), from 'lms ls': for the automatic values
        self._gpu_total, self._gpu_checked = 0, -1e9  # MiB of the GPU (0 = not read) and when it was tried
        self._used = {}   # model -> last evaluation that went through here (ms), for "Unload after"
        self._caricati_alle = {}  # model -> when the program loaded it (time.monotonic), for TURNO_MINIMO
        self._tipo = {}   # model used from here -> "decision" or "llm", to reload it (see _rientra)
        self._indirizzo = None  # (host, port) where LM Studio answered last time: the port of the config may be wrong
        self._rest_ttl = {}  # models loaded with the API and with "Unload after": id -> seconds (the program unloads them)
        self._ttl_thread = None
        self._chiavi = {}  # id of a model in memory -> its name in the list (they can differ if it was renamed)
        self._firma_lock = threading.Lock()
        self._firma = None  # downloaded models last seen from the server: if they change, the list of lms is read again
        self._estimates = {}  # (model, settings) -> LM Studio's estimate in MiB: 'lms load --estimate-only' is slow
        self.on_public_url = on_public_url or (lambda url: None)
        self.proxy = None
        self._shared = None  # modules, flows and limits towards LM Studio shared by the tunnel proxy and the home one
        self.lan_page = pagina_casa.LanPage(self._make_lan_proxy, self.log)
        self.tunnel = None
        self._tunnel_lock = threading.Lock()  # tunnel, proxy and address change together: start, Stop, reading of the output
        self._avvio = None        # tunnel start in progress: stop_public sets it and the start stops
        self._lettore = None      # thread that reads the output of the tunnel
        self.tunnel_provider = None
        self.public_url = ""
        self.zrok_exe = None
        self.zrok_share = None    # token of the active zrok share
        self._zrok_lock = threading.Lock()

    # ---------- zrok shares: they must be deleted by hand, closing the process is not enough
    def _zrok_pending(self):
        try:
            return json.loads(ZROK_SHARES_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

    def _zrok_track(self, token, add):
        with self._zrok_lock:
            shares = [t for t in self._zrok_pending() if t != token] + ([token] if add else [])
            try:
                ZROK_SHARES_FILE.write_text(json.dumps(shares), encoding="utf-8")
            except OSError:
                pass

    def _zrok_delete(self, token):
        code, out = run_cmd([self.zrok_exe, "delete", "share", token], timeout=30)
        if code == 0 or "not found" in out.lower():
            self._zrok_track(token, add=False)
            self.log(t("zrok: share {token} deleted.", token=token))
        else:
            self.log(t("zrok: cannot delete share {token} (new attempt at the next start).", token=token))

    def cleanup_zrok(self):
        """Deletes all the noted zrok shares, including those left by a forced closing."""
        pending = self._zrok_pending()
        if pending and not self.zrok_exe:
            self.zrok_exe = find_exe("zrok2")
        for token in pending if self.zrok_exe else []:
            self._zrok_delete(token)

    def lms_run(self, *args, timeout=120, quiet=False):
        if not quiet:
            self.log("> lms " + " ".join(args))
        code, out = run_cmd([self.lms, *args], timeout=timeout)
        if out and not quiet:
            lines = [ln for ln in out.splitlines() if ln.strip()]
            self.log("\n".join(lines[-8:]))
        return code, out

    def server_state(self, fallback_port=1234):
        """(running, port, addresses it listens on) read from lms + netstat."""
        _, out = self.lms_run("server", "status", "--json", quiet=True)
        st = parse_json(out, "{")
        st = st if isinstance(st, dict) else {}
        running, port = bool(st.get("running")), st.get("port", fallback_port)
        addrs = listening_addresses(port) if running else set()
        if running:
            self._indirizzo = upstream_host(addrs), port
        return running, port, addrs

    def list_models(self, kinds=("decision",)):
        """Models downloaded in LM Studio of the requested kinds ("decision", "llm"). Of all of them it notes weight, maximum
        context and type: needed by the automatic values and by the memory calculation."""
        _, out = self.lms_run("ls", "--json", quiet=True)
        data = [m for m in parse_json(out, "[") or [] if isinstance(m, dict) and m.get("modelKey")]
        if data:  # full list: out with the names that no longer exist
            self._info = {m["modelKey"]: (m.get("sizeBytes") or 0, m.get("maxContextLength") or 0, m.get("type") or "")
                          for m in data}
            self._nomi_nuovi(data)
        cfg = self.get_config()
        CONTESI.aggiorna(cfg, {p["id"] for p in cloud_providers(cfg)}, [m["modelKey"] for m in data], self.log)
        return [m for m in data if m.get("type") in kinds]

    def _nomi_nuovi(self, elenco):
        """The models that LM Studio has renamed: the configuration moves to the names they have today (see nomi_modelli)."""
        presenti = {m["modelKey"] for m in elenco}
        for prima, dopo in (cambiati := nomi_modelli.aggiorna(self.get_config(), elenco)):
            if dopo in presenti:
                self.log(t("LM Studio renamed {old} to {new}: permissions, settings and default follow it.",
                           old=prima, new=dopo))
            else:
                self.log(t("Warning: {old} is now another version of the model ({new} is gone). The previous one was "
                           "allowed on the page, this one is not: if you want, allow it (Models > Allowed on the page).",
                           old=prima, new=dopo)
                         if isinstance(self.get_config().get("allowed_models"), list) else
                         t("{old} is now another version of the model ({new} is gone).", old=prima, new=dopo))
        if cambiati:
            self.on_config()

    def nome_attuale(self, nome):
        """The name that a model written in a module, in a block or in the configuration has now in LM Studio."""
        return nomi_modelli.trova(self.get_config(), nome, self._info)

    def auto_settings(self, key):
        """Automatic values for this model and this GPU (see auto_profile)."""
        if key not in self._info:
            self.list_models()
        if not self._gpu_total and time.monotonic() - self._gpu_checked > 60:  # failed reading: tried again after 1 min
            self._gpu_checked = time.monotonic()
            self._gpu_total = (gpu_memory() or (0, 0, 0))[0]
        size, max_context, kind = self._info.get(key, (0, 0, "decision"))
        return auto_profile(size, max_context, self._gpu_total, kind)

    def memory_mib(self, key, settings):
        """(MiB, "misurata"/"stima", that is measured/estimated) of the model with these settings: the one measured the last
        time it was loaded like this, otherwise an estimate (see estimate_mib)."""
        learned = (self.get_config().get("vram_mib") or {}).get(self._profile_key(key, settings))
        if learned:
            return round(learned), "misurata"  # it: stored value
        size, _, kind = self._info.get(key, (0, 0, "decision"))
        lms_estimate = None
        if kind == "llm":
            slot = self._profile_key(key, settings)
            if slot not in self._estimates:
                _, out = self.lms_run("load", key, "--estimate-only", "--yes", *load_args(settings, lambda m: None),
                                      quiet=True, timeout=90)
                m = ESTIMATE_RE.search(out)
                number = float(m.group(1).replace(",", ".")) if m else None
                self._estimates[slot] = number * 1024 if m and m.group(2).upper() == "G" else number
            lms_estimate = self._estimates[slot]
        return estimate_mib(size, settings, lms_estimate, kind), "stima"  # it: stored value

    def default_model(self, kind, loaded, available):
        """The model that a block with no chosen model would use, without loading anything (like _ensure_model)."""
        cfg = self.get_config()
        if kind == "decision" and cloud_model(None, cfg):
            return cloud_model(None, cfg)
        default = cfg.get(DEFAULT_MODEL_KEY[kind])
        mine = [k for k, m in loaded.items() if m.get("type") == kind and model_allowed(cfg, k)]
        if mine:
            return default if default in mine else mine[0]
        keys = [k for k, m in available.items() if m.get("type") == kind and model_allowed(cfg, k)]
        return default if default in keys else keys[0] if keys else ""

    def plan(self, entries):
        """GPU memory and parallel requests for the models that a module or a flow asks for.
        entries: [(model or "" for the default one, "decision"/"llm", block)] -> plan_report. Uses the actual
        settings (written or automatic; for a model already loaded, the ones it really runs with)."""
        cfg = self.get_config()
        pc = [e for e in entries if e[1] == "pc"]  # Timestral and Depth Anything: in the program, not in LM Studio
        entries = [e for e in entries if e[1] != "pc"]
        available = {m["modelKey"]: m for m in self.list_models(MODEL_KINDS)}
        entries = [(self.nome_attuale(model), kind, where) for model, kind, where in entries]
        loaded = {m.get("identifier") or m.get("modelKey"): m for m in self.loaded_info()}
        resolved = [(model or self.default_model(kind, loaded, available) or t("(no {kind})",
                                                                               kind=t(KIND_LABEL[kind])), kind, where)
                    for model, kind, where in entries]

        def effective(key):
            settings = resolve_settings((cfg.get("model_settings") or {}).get(key, {}), self.auto_settings(key))
            running = loaded.get(key)
            if running:  # loaded now: what counts is the context and the parallel requests it really runs with
                settings.update({k: str(running[f]) for k, f in (("context", "contextLength"), ("parallel", "parallel"))
                                 if running.get(f)})
            return settings
        models = {}
        for key in {m for m, _, _ in resolved if not is_cloud(m, cfg)}:
            if key not in available:
                models[key] = {"missing": True}
                continue
            settings = effective(key)
            mib, source = self.memory_mib(key, settings)
            models[key] = {"loaded": key in loaded, "settings": settings, "memory_mib": mib, "source": source}
        loaded_mib = sum(self.memory_mib(key, effective(key))[0] for key in loaded if key in available)
        nel_pc = pc_modelli(cfg)
        models.update({k: nel_pc[k] for k, _, _ in pc if k in nel_pc})
        caricati_pc = [v for v in nel_pc.values() if v["loaded"]]
        dentro = [v for v in caricati_pc if not v.get("processo")]  # TRIBE: separate process, context already counted
        # already in memory now: their MiB and the CUDA context are not «other programs»
        loaded_mib += sum(v.get("adesso_mib", v["memory_mib"]) for v in caricati_pc)  # it: key
        loaded_mib += gpu_pc.CONTESTO_CUDA_MIB if dentro else 0
        return plan_report(resolved + pc, models, gpu_memory(), cfg, loaded_mib, contesto_pc=not dentro)

    def loaded_models(self):
        _, out = self.lms_run("ps", "--json", quiet=True)
        return [m.get("identifier") or m.get("modelKey", "?") for m in parse_json(out, "[") or [] if isinstance(m, dict)]

    def start_server(self, port, bind):
        if self.closing:
            raise ValueError(t("HomeDecideck is closing"))
        page = self.lan_page.proxy if self.lan_page.port == port else None
        if page:  # the home page is on the port LM Studio wants: it makes room and restarts on another one
            self.stop_lan_page()
        if self.server_state(port)[0]:
            self.lms_run("server", "stop")
        self.lms_run("server", "start", "--port", str(port), "--bind", bind, timeout=180)
        state = self.server_state(port)
        for proxy in (self.proxy, self.lan_page.proxy):
            if proxy:
                proxy.upstream = upstream_host(state[2]), state[1]
        if page:
            self._open_lan_page(page.e2e, state, port)
        return state

    # ---------- proxy of the page: tunnel and home network share modules, flows and limits towards LM Studio
    def _share(self, proxy):
        if self._shared is None:
            self._shared = (proxy.templates, proxy.flows, proxy.throttles, proxy._throttles_lock, proxy.reasoning_levels,
                            proxy.areas, proxy.history, proxy.lavoro)
        (proxy.templates, proxy.flows, proxy.throttles, proxy._throttles_lock, proxy.reasoning_levels,
         proxy.areas, proxy.history, proxy.lavoro) = self._shared
        self._start_taratura(proxy)
        self._start_accorcia(proxy)
        return proxy

    def _start_taratura(self, proxy):
        """The calibration of the decision models (ottimizza/taratura.py), one for the whole program: Calibrate now from the
        page, and on its own when LM Studio is idle. The «taratura» module of the System area shows its questions."""
        if getattr(self, "taratura", None) is None:
            self.taratura = ottimizza.Taratore(ottimizza.Profili(TARATURA_FILE), registro=ottimizza.REGISTRO,
                                               log=self.log, su_profilo=capienza_da_profilo)
            try:
                store = proxy.area_stores(sistema.SYSTEM)[0]
                if not store.get(TARATURA_MODULO["name"]):
                    store.save(TARATURA_MODULO)
            except (OSError, ValueError) as exc:
                self.log(t("System area: calibration module not written ({exc})", exc=exc))
            Controller._scrivi_system(proxy, self.log)
        proxy.taratura = self.taratura
        self.taratura.avvia({"chiama": LmsDiretto(proxy).systemone, "caricati": proxy.caricati_decision,
                             "carico": proxy.carico, "domande": proxy.domande_taratura,  # it: keys of the calibration
                             "attiva": lambda: self.get_config().get("taratura_auto", True) is not False})

    @staticmethod
    def _scrivi_system(proxy, log):
        """The program's flows in the System area (accorcia.prompt.FLUSSI: the prompts of the shorter prompt), written if
        missing or of another version. The program skips check_writable, which is only for the page and the API."""
        try:
            flows = proxy.area_stores(sistema.SYSTEM)[1]
        except (OSError, ValueError) as exc:
            log(t("System area: flows of the program not written ({exc})", exc=exc))
            return
        for nome, flusso in accorcia.prompt.FLUSSI.items():
            try:
                if accorcia.prompt.da_scrivere(flows.get(nome), nome):
                    flows.save(flusso)
            except (OSError, ValueError) as exc:
                log(t("System area: flow {name} not written ({exc})", name=nome, exc=exc))
        for nome, flusso in crea_modulo.FLUSSI_CREA.items():  # the prompt of Create module with the LLM
            try:
                if crea_modulo.da_scrivere_crea(flows.get(nome)):
                    flows.save(flusso)
            except (OSError, ValueError) as exc:
                log(t("System area: flow {name} not written ({exc})", name=nome, exc=exc))
        for nome, flusso in crea_flusso.FLUSSI_FLUSSO.items():  # the prompt of Create flow with the LLM
            try:
                if crea_flusso.da_scrivere_flusso(flows.get(nome)):
                    flows.save(flusso)
            except (OSError, ValueError) as exc:
                log(t("System area: flow {name} not written ({exc})", name=nome, exc=exc))
        for voce in MODELLI_PC:  # models of the PC, allowed and installed: their areas with the examples
            if voce.pronto(proxy.get_config())[0]:
                proxy.semina(voce.chiave)
        proxy.semina_php()  # the examples of the PHP analysis in the php area (it uses no models: always)

    def _start_accorcia(self, proxy):
        """The automatic mode of the shorter prompt (accorcia/automatico.py), one for the whole program: while LM Studio is
        idle it shortens on its own the modules with «Shorten on its own» (or prompt_auto in config, only for the decision
        models of the PC), applying only the changes that pass the final check. It never loads models. It starts only with LM
        Studio and the page idle; it stops as soon as a request of the page or of the API arrives (LavoroVero, also in the
        cloud) and the module is put off; in the cloud, in the background, few calls at a time and a cap on tokens/minute."""
        if getattr(self, "accorcia_auto", None) is not None:
            return

        def moduli():
            return [(a["id"], proxy.area_stores(a["id"])[0]) for a in proxy.areas.list() if not sistema.is_locked(a)]

        def modello(template):
            """The decision model the module runs with, if it is already loaded (or in the cloud, with the key), without
            loading anything."""
            cfg, elenco = self.get_config(), []

            def caricati():
                if not elenco:
                    elenco.append([m for m in proxy.caricati_decision() if model_allowed(cfg, m)])
                return elenco[0]
            scelto = modello_del_modulo(template, cfg, caricati)
            parsed = parse_cloud_model(scelto, cfg) if scelto else None
            if parsed:
                return scelto if model_allowed(cfg, scelto) and provider_key(cfg, parsed[0]) else None
            return scelto if scelto and scelto in caricati() else None

        def carico():  # LM Studio plus the requests of the page and of the API (also those to the cloud)
            attivi, presi = proxy.carico()
            in_corso, arrivate = proxy.lavoro.stato()
            return attivi + in_corso, presi + arrivate

        def esegui(template, store, area, model):
            return accorciatore_di(AccorciaDiretto(proxy, area)).accorcia(
                template, store, area,
                {"model": model, "auto": True, "senza_caricare": True, "sottofondo": True},  # it: keys
                self.accorcia_auto.fermato)
        self.accorcia_auto = accorcia.Automatico(
            moduli=moduli, accorcia=esegui, modello=modello, carico=carico, registro=ottimizza.REGISTRO,
            cfg=self.get_config, cloud=lambda m: bool(parse_cloud_model(m, self.get_config())), log=self.log,
            lavoro=proxy.lavoro.stato)
        self.accorcia_auto.avvia()

    def _throttles(self):
        """Limits towards LM Studio of all the open pages (tunnel or home): needed by _drain."""
        if self.proxy:
            return self.proxy.throttles
        return self._shared[2] if self._shared else {}

    def _make_lan_proxy(self, host, port):
        proxy = E2EProxy(BIND_LOCAL, 1234, None, self.log, True, self.ensure_model, self.get_config,
                         self.update_profile, self.ensure_llm, self.plan, host=host, port=port)
        self._share(proxy)
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        return proxy

    def start_lan_page(self, e2e, fallback_port=1234, page_port=pagina_casa.LAN_PAGE_PORT):
        """Decisions page in the home network, encrypted end to end as from the tunnel. Returns the port (None if not)."""
        if not e2e.get("password"):
            self.log(t("Home page: the encryption password is needed (Internet tab)."))
            return None
        try:
            crypto = E2ECrypto(e2e["password"], e2e["salt"])
        except ImportError:
            self.log(t("Encryption: the 'cryptography' package is missing (python -m pip install cryptography)."))
            return None
        return self._open_lan_page(crypto, self.server_state(fallback_port), page_port)

    def _open_lan_page(self, crypto, state, page_port):
        _, port, addrs = state
        before = self.lan_page.port
        page = self.lan_page.start((upstream_host(addrs), port), crypto, page_port)
        if page_port == port:  # the same port for LM Studio and for the page: from now on this one, always
            self.get_config()["page_port"] = page
            self.on_config()
            self.log(t("Port {port} is the one of LM Studio: the home page moves to {page} and stays there (address and "
                       "QR no longer change at every start). If you had created the firewall rule, create it again from "
                       "the Server tab.", port=port, page=page))
        if page != before:
            self.log(t("Decisions page in the home network on port {page} (encrypted end to end): the addresses are in "
                       "the Server and home network tab.", page=page))
        return page

    def update_lan_page_e2e(self, e2e):
        """New encryption password: it applies at once to the home page too."""
        if self.lan_page.proxy:
            self.lan_page.proxy.e2e = E2ECrypto(e2e["password"], e2e["salt"])

    def stop_lan_page(self):
        if self.lan_page.proxy:
            self.lan_page.stop()
            self.log(t("Decisions page in the home network turned off."))

    def stop_server(self):
        self._ready.clear()
        self.lms_run("server", "stop")

    def reset_lan(self, port=1234):
        """Puts the server back on this PC only (127.0.0.1). Needed because 'lms server start --bind' stays saved
        in LM Studio: without this, after closing, LM Studio would keep listening on the LAN."""
        running, port, addrs = self.server_state(port)
        if running and addrs and addrs <= {BIND_LOCAL}:
            return
        self.log(t("Putting the server back on 127.0.0.1 (this PC only)..."))
        if running:
            self.lms_run("server", "stop")
        self.lms_run("server", "start", "--port", str(port), "--bind", BIND_LOCAL, timeout=180)
        if not running:  # it was off: it only saves the setting and leaves it off
            self.lms_run("server", "stop")

    def _leggi_ps(self):
        """The models in memory according to 'lms ps', None if it did not answer (different from none)."""
        data = parse_json(self.lms_run("ps", "--json", quiet=True)[1], "[")
        return [m for m in data if isinstance(m, dict)] if isinstance(data, list) else None

    def loaded_info(self):
        return self._leggi_ps() or []

    @staticmethod
    def _profile_key(key, settings):
        return key + "|" + ",".join(f"{k}={v}" for k, v in sorted((settings or {}).items()) if v)

    def need_mib(self, key, settings):
        """GPU memory the model will need with this profile, in MiB: the one measured the last time it was
        loaded like this; otherwise LM Studio's estimate (often large, with low confidence)."""
        learned = (self.get_config().get("vram_mib") or {}).get(self._profile_key(key, settings))
        if learned:
            return learned
        _, out = self.lms_run("load", key, "--estimate-only", "--yes", *load_args(settings, lambda m: None),
                              quiet=True, timeout=90)
        m = ESTIMATE_RE.search(out)
        if not m:
            return None
        number = float(m.group(1).replace(",", "."))
        return number * 1024 if m.group(2).upper() == "G" else number

    def _wait_free(self, before):
        """After an unload the memory is freed with a short delay."""
        for _ in range(12):
            time.sleep(0.4)
            gpu = gpu_memory()
            if gpu and gpu[2] > before + 256:
                return gpu[2]
        return (gpu_memory() or (0, 0, before))[2]

    def make_room(self, key, settings):
        """Before loading: with "several models together" it unloads only what is needed for the new model to fit in the
        GPU memory (the least recently used first); otherwise, or if the memory cannot be checked, all of them."""
        if any(v.in_memoria() for v in MODELLI_PC):  # only if a model of the program is in memory
            need_pc, gpu_pc_now = self.need_mib(key, settings), gpu_memory()
            if need_pc is None or gpu_pc_now is None or need_pc + VRAM_MARGIN_MIB > gpu_pc_now[2]:
                pc_libera(t("{key} asks for room", key=key), self.log)  # Timestral and Depth load again in a few seconds
        loaded = [m for m in self.loaded_info() if (m.get("identifier") or m.get("modelKey")) != key]
        if not loaded:
            return
        names = [m.get("identifier") or m.get("modelKey") for m in loaded]
        if not self.get_config().get("multi_model", True):
            self.log(t("One model at a time: unloading the others."))
            self._drain(names)
            self.lms_run("unload", "--all")
            return
        need, gpu = self.need_mib(key, settings), gpu_memory()
        if need is None or gpu is None:
            self.log(t("GPU memory cannot be checked: unloading the other models to be safe."))
            self._drain(names)
            self.lms_run("unload", "--all")
            return
        free = gpu[2]
        for m in sorted(loaded, key=lambda m: m.get("lastUsedTime") or 0):
            if need + VRAM_MARGIN_MIB <= free:
                break
            name = m.get("identifier") or m.get("modelKey")
            self.log(t("GPU: {key} needs about {need} GB, {free} GB free: unloading {name}.",
                       key=key, need=f"{need / 1024:.1f}", free=f"{free / 1024:.1f}", name=name))
            self._drain([name])
            self.lms_run("unload", name, quiet=True)
            free = self._wait_free(free)
        kept = [m.get("identifier") or m.get("modelKey") for m in self.loaded_info()]
        if kept:
            self.log(t("GPU: {key} needs about {need} GB, {free} GB free: {names} also stay loaded.",
                       key=key, need=f"{need / 1024:.1f}", free=f"{free / 1024:.1f}", names=', '.join(kept)))

    def _drain(self, names, timeout=DRAIN_TIMEOUT):
        """Before unloading models it closes the entrance to new requests (they wait for the change, then their
        model loads again: _rientra) and waits for the running ones to finish (from the page and from the API): unloading
        halfway would make them fail. Beyond the maximum time they are unloaded anyway."""
        throttles = self._throttles()
        posti = [(str(name), throttles.setdefault(str(name), Throttle())) for name in names]
        for name, throttle in posti:
            turno = TURNO_MINIMO - (time.monotonic() - self._caricati_alle.get(name, -TURNO_MINIMO))
            if turno > 0:  # loaded a short time ago: first it serves those who were waiting for it
                throttle.fine_turno(turno)
        for name, throttle in posti:
            throttle.chiudi(functools.partial(self._rientra, name))
        for name, throttle in posti:
            if throttle.active:
                self.log(t("{name}: waiting for the running evaluations to finish before unloading it.", name=name))
                if not throttle.wait_idle(timeout):
                    self.log(t("{name}: evaluations still running after {timeout} s, unloading it anyway.",
                               name=name, timeout=timeout))

    def _rientra(self, name, ricarica=True):
        """A request for a model the program has taken out of memory: it waits for the end of the change and loads it
        again (ValueError if not possible). ricarica=False: fine only if someone else has loaded it in the meantime."""
        kind = self._tipo.get(name, "decision")
        if not ricarica:
            if self._model_lock.acquire(blocking=False):  # no change in progress
                try:
                    if name in (self._api_models(kind) or []):
                        return self._riapri(name)
                finally:
                    self._model_lock.release()
            raise ModelloFuori(t("model {name} was unloaded to make room for another one", name=name))
        ready = self._ensure_model(name, kind)
        if ready != name:  # the name in the request is no longer valid
            raise ValueError(t("model {name} is now called {ready}: try again", name=name, ready=ready))

    def _riapri(self, name):
        throttle = self._throttles().get(str(name))
        if throttle and throttle.fuori:
            throttle.riapri()

    def _fuori(self, name):
        throttle = self._throttles().get(str(name))
        return bool(throttle and throttle.fuori)

    def load_model(self, key, settings):
        """Loads a model. With "several models together" it keeps the others if the GPU memory is enough."""
        with self._model_lock:
            return self._load_model(self.nome_attuale(key), settings)

    def _load_model(self, key, settings):
        written = settings or {}
        settings = resolve_settings(written, self.auto_settings(key))  # empty fields = automatic
        auto = [f"{t(SETTING_NAMES[k])} {v}" for k, v in settings.items() if not _written(written, k)]
        if auto:
            self.log(t("Automatic for {key}: ", key=key) + ", ".join(auto) + ".")
        self._ready.clear()
        if key in [m.get("identifier") or m.get("modelKey") for m in self.loaded_info()]:
            self._drain([key])
            self.lms_run("unload", key)  # already loaded: loaded again with the new settings
        self.make_room(key, settings)
        self._ready.clear()  # a request that arrived during make_room may have remembered a model just unloaded
        self.log(t("Loading (it can take a few minutes)..."))
        before = gpu_memory()
        self._rest_ttl.pop(key, None)
        if load_route(written) == "rest":
            code = self._rest_load(key, settings, written)
        else:
            self.log(t("GPU written by hand: loading with 'lms load', which does not accept the batches (LM Studio's own "
                       "stay, physical 512). Models that read the input in one go, such as Cloudflare Clef, will give an "
                       "error on texts longer than about 500 tokens: for them leave GPU empty."))
            code, _ = self.lms_run("load", key, "--yes", *load_args(settings, self.log), timeout=None)
        self.log(t("Model loaded.") if code == 0 else t("Loading failed (code {code}).", code=code))
        pezzi.forget(key)  # context and batch may have changed: the limit for splitting at once is learned again
        capienza.dimentica(key)
        if getattr(self, "taratura", None):
            self.taratura.applicati.discard(key)  # at the first request the profile comes back, if it is still valid
        after = gpu_memory() if code == 0 and before else None
        if after and before[2] - after[2] > 256:  # memory really taken: it counts for the next loads
            used = before[2] - after[2]
            self.get_config().setdefault("vram_mib", {})[self._profile_key(key, settings)] = used
            self.log(t("GPU: {key} takes {used} GB (remembered to decide what to keep loaded).",
                       key=key, used=f"{used / 1024:.1f}"))
        if code == 0:
            self._caricati_alle[str(key)] = time.monotonic()
            self._riapri(key)
        return code == 0

    def _rest_load(self, key, settings, written=None):
        """Loading through POST /api/v1/models/load: 'lms load' has no batches and advanced options, the API does
        (with context and parallel requests) but it does not accept GPU and TTL. "Unload after" is applied by the program
        (see _ttl_loop); the share of GPU written by hand is not. Returns 0 if loaded."""
        if _written(written, "gpu"):
            self.log(t("Advanced options: loading with LM Studio's API, which does not accept the share of GPU (ignored)."))
        cfg = self.get_config()
        state = self.server_state(cfg.get("port", 1234))
        if not state[0]:
            state = self.start_server(cfg.get("port", 1234), cfg.get("bind", BIND_LOCAL))
        body = rest_load_body(key, settings, self.log)
        self.log("> POST /api/v1/models/load " + json.dumps({k: v for k, v in body.items() if k not in ("echo_load_config",)}))
        conn = lms_rete.Connessione(upstream_host(state[2]), state[1], timeout=None)
        try:
            conn.request("POST", "/api/v1/models/load", body=json.dumps(body).encode(),
                         headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            status, raw = resp.status, resp.read()
        except (OSError, http.client.HTTPException) as exc:
            self.log(t("LM Studio cannot be reached: {exc}", exc=exc))
            return 1
        finally:
            conn.close()
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
        if status >= 400:
            error = data.get("error") if isinstance(data, dict) else None
            self.log(f"LM Studio {status}: {error.get('message', error) if isinstance(error, dict) else error or raw[:200]}")
            return 1
        applied = (data.get("load_config") or {}) if isinstance(data, dict) else {}
        # for LLMs LM Studio also sends back the prompt template and more: in Activity only the values that matter
        shown = {k: applied[k] for k in ("context_length", "parallel", "eval_batch_size", "physical_batch_size",
                                          "flash_attention", "offload_kv_cache_to_gpu", "num_experts") if k in applied}
        if shown:
            self.log(t("Configuration applied: ") + ", ".join(f"{k} {v}" for k, v in shown.items()))
        ttl = str(settings.get("ttl") or "").strip()
        if ttl.isdigit() and int(ttl) > 0:
            self._watch_ttl(key, int(ttl))
        return 0

    def _watch_ttl(self, key, seconds):
        self._rest_ttl[key] = seconds
        self._used[key] = time.time() * 1000
        if not (self._ttl_thread and self._ttl_thread.is_alive()):
            self._ttl_thread = threading.Thread(target=self._ttl_loop, daemon=True)
            self._ttl_thread.start()

    def _ttl_loop(self):
        """"Unload after" for the models loaded with the API, which does not accept the TTL: as in LM Studio, what counts is
        the time since the last evaluation (the later of the one seen by LM Studio and the one that went through here)."""
        while self._rest_ttl:
            time.sleep(AUTO_TTL_CHECK)
            read_at = time.time() * 1000
            loaded = {m.get("identifier") or m.get("modelKey"): m for m in self.loaded_info()}
            if not loaded and self._leggi_ps() is None:  # lms did not answer: it does not mean that they are unloaded
                continue
            for key in list(self._rest_ttl):
                if key not in loaded:  # unloaded by someone else (LM Studio, Unload all, another load)...
                    if self._used.get(key, 0) < read_at:  # ...and not loaded again while reading
                        self._rest_ttl.pop(key, None)
                elif self._inattivo(key, loaded[key]):
                    with self._model_lock:
                        self._scarica_inattivo(key)

    def _inattivo(self, key, m):
        """Idle for longer than "Unload after", according to m ('lms ps') and to the evaluations that went through here."""
        last = max(m.get("lastUsedTime") or 0, self._used.get(key, 0))
        return (time.time() * 1000 - last >= self._rest_ttl.get(key, float("inf")) * 1000 and not m.get("queued")
                and m.get("status") in (None, "idle"))

    def _scarica_inattivo(self, key):
        """Checks again with the lock taken (while waiting it may have been used, reloaded or unloaded), then unloads."""
        m = next((m for m in self.loaded_info() if (m.get("identifier") or m.get("modelKey")) == key), None)
        throttle = self._throttles().setdefault(str(key), Throttle())
        if not m or not self._inattivo(key, m) or not throttle.chiudi(functools.partial(self._rientra, key),
                                                                      solo_fermo=True):
            return
        seconds = self._rest_ttl.pop(key, None)
        self._ready.clear()
        self.log(t("{key} idle for more than {seconds} s: unloading it (Unload after).", key=key, seconds=seconds))
        self.lms_run("unload", key, quiet=True)

    def update_profile(self, key, changes, loaded):
        """Settings changed from the page: it saves them in the profile of the model and, if it is in memory, reloads it in
        the background (the evaluations that arrive meanwhile wait for the load). Returns (profile, reload started)."""
        profile = apply_profile(self.get_config(), key, changes)
        self.on_profile(key, profile)
        if is_cloud(key, self.get_config()) or not loaded:
            return profile, False

        def reload():
            self.log(t("Settings of {key} changed from the page: loading it again.", key=key))
            try:
                self.load_model(key, profile)
            except Exception as exc:  # noqa: BLE001 - in the log, it must not stop the proxy
                self.log(t("ERROR reloading {key}: {exc}", key=key, exc=exc))
        threading.Thread(target=reload, daemon=True).start()
        return profile, True

    def unload_all(self):
        with self._model_lock:
            for name, throttle in list(self._throttles().items()):  # whoever arrives now loads its model again
                throttle.chiudi(functools.partial(self._rientra, name))
            self._ready.clear()
            self.lms_run("unload", "--all")

    def loaded_of(self, kind="decision"):
        """Loaded models of one kind ("decision" or "llm"), according to 'lms ps'."""
        _, out = self.lms_run("ps", "--json", quiet=True)
        return [m.get("identifier") or m.get("modelKey") for m in parse_json(out, "[") or []
                if isinstance(m, dict) and m.get("type") == kind]

    def ensure_model(self, wanted=None, kind="decision"):
        """Id of a model ready for an evaluation (kind "decision") or to write a text (kind "llm")."""
        cfg = self.get_config()
        asked, wanted = wanted, self.nome_attuale(wanted)
        if wanted and not model_allowed(cfg, wanted):  # the page and the API use only the allowed models
            raise not_allowed_error(wanted)
        cloud = cloud_model(wanted, cfg) if kind == "decision" else wanted if parse_cloud_model(wanted, cfg) else None
        if cloud:  # Inception: nothing to turn on or to load on the PC
            if not model_allowed(cfg, cloud):
                raise not_allowed_error(cloud)
            return cloud
        slot = f"{kind}:{wanted or ''}"
        hit = self._ready.get(slot)
        if hit and time.monotonic() - hit[0] < MODEL_READY_TTL and not self._fuori(hit[1]):
            self._used[hit[1]] = time.time() * 1000
            return hit[1]
        # fast way: it asks the server which models are loaded (a few ms, no lock), so that
        # the parallel requests do not all stop together waiting for lms and netstat
        ready = self._gia_caricato(wanted, kind, cfg)
        if not ready or self._fuori(ready):  # server off, model to load or on its way out: full way, one at a time
            ready = self._ensure_model(asked, kind)
        self._ready[slot] = (time.monotonic(), ready)
        self._tipo[ready] = kind
        self._used[ready] = time.time() * 1000  # for "Unload after" of the models loaded with the API
        return ready

    def ensure_llm(self, wanted=None):
        return self.ensure_model(wanted, "llm")

    def _gia_caricato(self, wanted, kind, cfg):
        """The model to use among those already in memory, according to the server (no lms): None if there is none."""
        loaded = [m for m in self._api_models(kind) or [] if model_allowed(cfg, m)]
        if wanted:  # by id, or by name (loaded before LM Studio renamed it)
            return wanted if wanted in loaded else next((m for m in loaded if self._chiavi.get(m) == wanted), None)
        loaded.sort(key=self._fuori)  # first those that are not leaving the memory
        default = cfg.get(DEFAULT_MODEL_KEY[kind])
        return default if default in loaded and not self._fuori(default) else loaded[0] if loaded else None

    def _api_models(self, kind="decision"):
        """Loaded instances of one kind according to the server of LM Studio, None if it does not answer on this PC.
        The address is the one lms gave last time: with a wrong one in the config Windows loses 2 s every time."""
        host, port = self._indirizzo or (BIND_LOCAL, self.get_config().get("port", 1234))
        conn = lms_rete.Connessione(host, port, timeout=3)
        try:
            conn.request("GET", "/api/v1/models")
            data = json.loads(conn.getresponse().read())
        except (OSError, http.client.HTTPException, ValueError):
            return None
        finally:
            conn.close()
        models = [m for m in (data.get("models") or [] if isinstance(data, dict) else []) if isinstance(m, dict)]
        firma = sorted((str(m.get("key")), nomi_modelli.versione(m), m.get("size_bytes") or 0) for m in models)
        with self._firma_lock:  # many requests together: only one reads the list again, the others wait for the right names
            if firma != self._firma:  # models downloaded or deleted: a name may have changed, or the version it points to
                if self._firma is not None or not self._info:
                    self.list_models()
                self._firma = firma
        self._chiavi = {inst.get("id"): m.get("key") for m in models for inst in m.get("loaded_instances") or []}
        return [inst.get("id") for m in models if m.get("type") == kind for inst in m.get("loaded_instances") or []]

    def _ensure_model(self, wanted=None, kind="decision"):
        """Check before every evaluation: LM Studio on (lms wakes it up), server running, model ready.
        wanted = model asked for by a module or a block; None = the one already loaded or the default one.
        The other models stay loaded if the GPU memory is enough (see make_room). Returns the id of the model."""
        arrivo = time.monotonic()
        while not self._model_lock.acquire(timeout=TURNO_QUIETE / 2):  # one load at a time: the others wait
            name = self.nome_attuale(wanted)
            if self._caricati_alle.get(name, 0) > arrivo and not self._fuori(name):
                return name  # this very one was loading: they all start together, before another one's turn
        try:
            ready = self._trova_o_carica(wanted, kind)
            self._riapri(ready)
            return ready
        finally:
            self._model_lock.release()

    def _trova_o_carica(self, asked, kind):
        label = t(KIND_LABEL[kind])
        with self._model_lock:
            if self.closing:
                raise ValueError(t("HomeDecideck is closing"))
            cfg = self.get_config()
            port = cfg.get("port", 1234)
            wanted = self.nome_attuale(asked)
            ready = self._gia_caricato(wanted, kind, cfg)  # loaded meanwhile by another request: no lms
            if ready:
                return ready
            if not self.server_state(port)[0]:
                self.log(t("LM Studio was off: starting it."))
                self.start_server(port, cfg.get("bind", BIND_LOCAL))
            loaded = [m for m in self.loaded_of(kind) if model_allowed(cfg, m)]
            default = cfg.get(DEFAULT_MODEL_KEY[kind])
            if wanted and wanted in loaded:
                return wanted
            if wanted is None and loaded:
                return default if default in loaded else loaded[0]
            downloaded = [m["modelKey"] for m in self.list_models((kind,))]
            available = [m for m in downloaded if model_allowed(cfg, m)]
            wanted, default = self.nome_attuale(asked), cfg.get(DEFAULT_MODEL_KEY[kind])  # the list may have renamed them
            target = wanted or (default if default in available else available[0] if available else None)
            if not target and downloaded:
                raise ValueError(t("no {kind} allowed: on the PC, in HomeDecideck, Models tab > Allowed on the page",
                                   kind=label))
            if not target:
                raise ValueError(t("no {kind} downloaded in LM Studio", kind=label))
            if target in downloaded and target not in available:
                raise not_allowed_error(target)
            if target not in available:
                versioni = [m for m in available if nomi_modelli.base(m) == nomi_modelli.base(target)]
                raise ValueError(t("the {kind} {target} is not downloaded in LM Studio", kind=label, target=target) + (
                    t(": now there are {names}, choose one", names=', '.join(versioni)) if versioni else ""))
            self.log(t("Loading {target}.", target=target))
            if not self.load_model(target, (cfg.get("model_settings") or {}).get(target, {})):
                raise ValueError(t("cannot load {target}", target=target))
            return target

    def start_public(self, e2e, fallback_port=1234, provider="auto", ngrok_token="", ngrok_domain="", zrok_token=""):
        """Public access, always encrypted end to end. e2e = {"password", "salt", "serve_page"}. «Stop» or closing
        during the start cancels it (stop_public): neither a tunnel nor an address is left."""
        if self.tunnel and self.tunnel.poll() is None:
            self.log(t("Public access already active."))
            return
        with self._tunnel_lock:
            self.tunnel = None  # if there was one, it died on its own
            annullato = self._avvio = threading.Event()
        try:
            self._start_public(annullato, e2e, fallback_port, provider, ngrok_token, ngrok_domain, zrok_token)
        except AvvioAnnullato:
            self.log(t("Internet access: start canceled."))
        finally:
            proxy = None
            with self._tunnel_lock:
                if self._avvio is annullato:
                    self._avvio = None
                if self.tunnel is None:  # not started: out with the proxy, and the header does not stay on «starting»
                    proxy, self.proxy = self.proxy, None
                    self.on_public_url("")
            self._chiudi_proxy(proxy)

    @staticmethod
    def _chiudi_proxy(proxy):
        if proxy:
            proxy.shutdown()
            proxy.server_close()

    def _start_public(self, annullato, e2e, fallback_port, provider, ngrok_token, ngrok_domain, zrok_token):
        def avanti():  # after every slow step: Stop may have arrived meanwhile
            if annullato.is_set():
                raise AvvioAnnullato
        try:
            self.ensure_model(None)  # before opening the tunnel: LM Studio on and a decision model ready
        except ValueError as exc:
            self.log(t("Warning: {exc}", exc=exc))
        avanti()
        cfg = self.get_config()
        engine_provider = provider_by_id(cfg, cfg.get("decision_engine"))
        if engine_provider and not provider_key(cfg, engine_provider):
            self.log(t("Warning: default engine {engine} but the API key is missing (Inception (cloud) tab).",
                       engine=engine_provider['label']))
        running, port, addrs = self.server_state(fallback_port)
        provider = resolve_provider(provider, get_ipv4_interfaces() if provider == "auto" else [], self.log)
        avanti()
        if provider == "ngrok" and not ngrok_token and not ngrok_has_saved_token():
            self.log(t("ngrok: no authtoken. Paste it in the field (or --ngrok-token), or run 'ngrok config add-authtoken "
                       "...' from the download page."))
        if not e2e.get("password"):
            self.log(t("An encryption password is needed: public access is always encrypted."))
            return
        try:
            crypto = E2ECrypto(e2e["password"], e2e["salt"])
        except ImportError:
            self.log(t("Encryption: the 'cryptography' package is missing (python -m pip install cryptography)."))
            return
        serve_page = e2e.get("serve_page", True)  # it: config key
        proxy = self.proxy
        if proxy:
            proxy.upstream_host, proxy.upstream_port = upstream_host(addrs), port
            proxy.e2e, proxy.serve_page = crypto, serve_page
        else:
            proxy = self._share(E2EProxy(upstream_host(addrs), port, crypto, self.log, serve_page, self.ensure_model,
                                         self.get_config, self.update_profile, self.ensure_llm, self.plan))
            threading.Thread(target=proxy.serve_forever, daemon=True).start()
        with self._tunnel_lock:
            fermato = annullato.is_set()
            if not fermato:
                self.proxy = proxy
        if fermato:
            self._chiudi_proxy(proxy)
            raise AvvioAnnullato
        local = f"http://127.0.0.1:{proxy.server_address[1]}"
        self.log(t("End-to-end encrypted proxy on {local} -> LM Studio {host}:{port}. Starting tunnel {provider}...",
                   local=local, host=proxy.upstream_host, port=port, provider=provider))
        env = None
        if provider == "ngrok":
            exe = find_exe("ngrok") or download_exe("ngrok", NGROK_URL, self.log)
            cmd = [exe, "http", local, "--log", "stdout", "--log-format", "json"]
            if ngrok_domain:
                cmd += ["--url", ngrok_domain]
            if ngrok_token:  # through an environment variable: it does not appear in the command line of the process
                env = dict(os.environ, NGROK_AUTHTOKEN=ngrok_token)
        elif provider == "zrok":
            exe = self.zrok_exe = find_exe("zrok2") or download_zrok(self.log)
            avanti()
            self.cleanup_zrok()  # shares left by a forced closing
            _, status = run_cmd([exe, "status"], timeout=30)
            avanti()
            if "zrok2 enable" in status:  # environment not yet enabled on this PC
                if not zrok_token:
                    self.log(t("zrok: paste the token of your account (myzrok.io) in the 'zrok token' field and start "
                               "again."))
                    return
                code, out = run_cmd([exe, "enable", zrok_token, "--headless", "-d", "LMStudioNet"], timeout=120)
                self.log(t("zrok enable (code {code}): {output}", code=code, output=out.splitlines()[-1] if out else ''))
            cmd = [exe, "share", "public", local, "--headless"]
        else:
            exe = find_exe("cloudflared") or download_exe("cloudflared", CLOUDFLARED_URL, self.log)
            cmd = [exe, "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", local]
        with self._tunnel_lock:  # Stop arrives before (no process) or after (it finds it in self.tunnel and closes it)
            avanti()
            self.public_url = ""
            self.tunnel_provider = provider
            # tied to the program: if it closes badly or is killed, the tunnel does not stay open on its own
            self.tunnel = processi_win.popen_legato(
                cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                creationflags=NO_WINDOW, text=True, encoding="utf-8", errors="replace")
            self._lettore = threading.Thread(target=self._watch_tunnel, args=(self.tunnel, provider), daemon=True)
            self._lettore.start()

    @staticmethod
    def _parse_tunnel_line(line):
        """Returns (public url, connected, error) from a log line of cloudflared or ngrok."""
        if line.startswith("{"):  # ngrok --log-format json
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                return None, False, None
            porte_riservate.da_ngrok(obj)
            url = obj.get("url", "")
            if obj.get("msg") == "started tunnel" and url.startswith("https://"):
                return url, True, None
            if obj.get("lvl") in ("eror", "crit"):
                return None, False, str(obj.get("err") or obj.get("msg"))[:300]
            zrok = ZROK_RE.search(str(obj.get("msg", "")))  # zrok --headless writes JSON logs
            if zrok:
                return f"https://{zrok.group(1)}", True, None
            if str(obj.get("level", "")).lower() in ("error", "fatal"):
                return None, False, str(obj.get("msg"))[:300]
            return None, False, None
        zrok = ZROK_RE.search(line)
        if zrok:
            return f"https://{zrok.group(1)}", True, None
        # cloudflared prints the URL before being connected: it is ready only after "Registered tunnel connection"
        match = TUNNEL_RE.search(line)
        error = line.strip()[:300] if (" ERR " in line or "ERROR" in line) else None
        return (match.group(0) if match else None), "Registered tunnel connection" in line, error

    def _watch_tunnel(self, proc, provider):
        pending, hinted, last_error = "", False, None
        for line in proc.stdout:
            if self.tunnel is not proc:  # tunnel stopped or replaced: only empties the output
                if provider == "zrok" and not pending:
                    pending = self._parse_tunnel_line(line)[0] or ""
                    self._zrok_tardi(pending)
                continue
            url, ready, error = self._parse_tunnel_line(line)
            if url and not pending:
                pending = url.rstrip("/")
                if not ready:
                    self.log(t("Tunnel created ({url}), waiting for the connection...", url=pending))
            if pending and ready and not self.public_url:
                with self._tunnel_lock:
                    acceso, proxy = self.tunnel is proc, self.proxy
                    if acceso:
                        self.public_url = pending
                        if provider == "zrok":
                            self.zrok_share = self._zrok_token(pending)
                            self._zrok_track(self.zrok_share, add=True)
                        self.on_public_url(pending)
                if not acceso:  # Stop arrived just now
                    self._zrok_tardi(pending if provider == "zrok" else "")
                elif proxy and proxy.serve_page:
                    self.log(t("PUBLIC, ENCRYPTED: {url}  (open the page and use the encryption password)", url=pending))
                    self.log(t("API guide for programs and agents: {url}/llms-guide.md", url=pending))
                else:
                    self.log(t("PUBLIC, ENCRYPTED: open decisioni.html saved on the device and enter {url}", url=pending))
            if error and error != last_error:
                last_error = error
                self.log(f"[tunnel] {error}")
                if "ERR_NGROK_4018" in error:
                    self.log(t("ngrok: paste the authtoken (dashboard.ngrok.com > Your Authtoken) in the field and start "
                               "again."))
                if ":7844" in error and not hinted:
                    hinted = True
                    self.log(t("Your network blocks port 7844, used by Cloudflare: choose 'ngrok' as the service (it uses "
                               "port 443, which gets through almost everywhere)."))
        with self._tunnel_lock:
            if self.tunnel is proc:  # died on its own (not stopped by hand nor replaced)
                self.public_url = ""
                self.on_public_url("")
        self.log(t("Public tunnel closed."))

    @staticmethod
    def _zrok_token(url):
        return url.split("//", 1)[1].split(".", 1)[0]

    def _zrok_tardi(self, url):
        """A zrok share created a moment before Stop and read only after: this one is deleted too."""
        if url:
            self._zrok_track(self._zrok_token(url), add=True)
            self._zrok_delete(self._zrok_token(url))

    def stop_public(self, wait=False):
        """Closes tunnel and proxy, even while they are starting. The zrok share is deleted in the background
        (wait=True: at once, blocking)."""
        with self._tunnel_lock:
            if self._avvio:
                self._avvio.set()
            tunnel, self.tunnel = self.tunnel, None
            proxy, self.proxy = self.proxy, None
            share, self.zrok_share = self.zrok_share, None
            lettore, self.public_url = self._lettore, ""
            self.on_public_url("")
        if tunnel and tunnel.poll() is None:
            tunnel.terminate()
        self._chiudi_proxy(proxy)
        if wait and tunnel and lettore:
            lettore.join(5)  # the last lines: there may be a zrok share just created, to be deleted
        if share:
            self.log(t("zrok: closing share {share} (the public link stops existing)...", share=share))
            if wait:
                self._zrok_delete(share)
            else:
                threading.Thread(target=self._zrok_delete, args=(share,), daemon=True).start()


# ---------------------------------------------------------------- window
# what each load setting does: in the "What do they do?" legend and when the mouse is over the field
SETTING_HELP = {
    "context": (N_("Context (tokens)"),
                N_("How many tokens the model keeps in memory, shared by the running evaluations: text, questions and "
                   "images together. Automatic: 32768 (or the maximum of the model), so even many long requests fit "
                   "together; it costs little memory.")),
    "gpu": (N_("GPU"),
                N_("How much of the model is in the video card: max all of it (faster), off none (processor only, much "
                   "slower), 0.5 half. Automatic: LM Studio decides (all of it, if it fits). If you write it, the model "
                   "loads with 'lms load' and the batches stay those of LM Studio.")),
    "parallel": (N_("Parallel requests"),
                N_("How many evaluations the model does at the same time: the rows of a CSV and the blocks of a flow go "
                   "together. Automatic: 32 for small models (d1 from 44 to about 100 requests per second), 4 for large "
                   "ones (Clef: more does not speed it up, it only makes the wait longer).")),
    "ttl": (N_("Unload after (s of inactivity)"),
                N_("If the model receives no evaluations for these seconds it is taken out of memory and frees the GPU; "
                   "at the next evaluation it loads again on its own (a few seconds of waiting). Empty: it stays loaded, "
                   "faster.")),
    "flash_attention": (N_("Flash attention"),
                N_("An optimized way to compute the attention of the model: faster and with less memory, same answers. "
                   "Automatic: on (LM Studio decides); set no only if a model gives errors.")),
    "kv_gpu": (N_("KV cache in the GPU"),
                N_("The KV cache is the working memory where the model keeps the context it has already read. Automatic: "
                   "in the GPU, faster and at full precision. no: in the RAM of the PC, it frees video memory but slows "
                   "down.")),
    "eval_batch": (N_("Evaluation batch"),
                N_("How many tokens of the input the model processes in one step. Automatic: same as the context (with d1 "
                   "about +28% speed compared with 4096); it costs no memory.")),
    "physical_batch": (N_("Physical batch"),
                N_("How many tokens reach the GPU in one go. Some models, such as Cloudflare Clef, read each input all at "
                   "once: with LM Studio's 512 they refuse texts longer than 512 tokens. Automatic: 8192 (texts up to "
                   "8192 tokens, 1-2 GB more memory).")),
}


class Tooltip:
    """Explanation that appears when the mouse stays on a widget (Tk has none of its own)."""

    def __init__(self, widget, text, delay=450):
        self.widget, self.text, self.delay, self.tip, self.job = widget, text, delay, None, None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None):
        self._hide()
        self.job = self.widget.after(self.delay, self._show)

    def _show(self):
        self.job = None
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{self.widget.winfo_rootx() + 12}+{self.widget.winfo_rooty() + self.widget.winfo_height() + 6}")
        tk.Label(self.tip, text=self.text, justify="left", wraplength=360, bg=SHEET, fg=INK, relief="solid",
                 borderwidth=1, padx=8, pady=6, font=("Segoe UI", 9)).pack()

    def _hide(self, _event=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


def new_install():
    """No saved configuration (not even a backup copy)."""
    return not any(CONFIG_FILE.parent.glob("config*.json*"))


def language_first():
    """The language for what is said before the configuration is loaded, or while it cannot be read: the one written in
    config.json, even if the file is damaged; without it, Italian if there is a configuration, English if there is none."""
    try:
        found = re.search(r'"language"\s*:\s*"(\w+)"', CONFIG_FILE.read_text(encoding="utf-8-sig", errors="replace"))
    except OSError:
        found = None
    return lingua.set_language(lingua.initial({"language": found and found.group(1)}, existing=not new_install()))


def start_config():
    """(configuration, new installation): load_config() with the language of the program already set, so that its messages
    are in the right one. A new installation starts in English and writes it down."""
    first = new_install()
    language_first()
    cfg = load_config()
    if not cfg.get("_problema"):
        code = lingua.set_language(lingua.initial(cfg, existing=not first))
        if first:
            cfg["language"] = code
    return cfg, first


def network_kind(kind):
    """The kind of a network card in words (get_ipv4_interfaces gives the value the program compares)."""
    return t({"altra": N_("other##network"), "virtuale": N_("virtual##network")}.get(kind, kind))  # it: stored values


YES_NO = {"sì": N_("yes"), "no": N_("no")}  # it: how the model settings are saved, in every language


def setting_shown(value):
    return t(YES_NO[value]) if value in YES_NO else value


def setting_stored(value):
    return next((saved for saved, word in YES_NO.items() if value == t(word)), value)


class App:
    chosen_model = None  # model chosen by the owner in the list: only this changes the saved default

    def __init__(self, root):
        self.root = root
        self.cfg, first = start_config()
        if first:  # LM Studio has no password: on its own only from this PC. The home page, encrypted, works all the same
            self.cfg["bind"] = BIND_LOCAL
        self.ui_queue = queue.Queue()
        self.ctl = Controller(self.log, self._show_public_url, lambda: self.cfg)
        CONTATORE.ensure_started(self.cfg)  # energy of the GPU and saving of the usage data
        self.ctl.on_profile = lambda key, profile: self.ui(self._profile_changed, key, profile)
        self.ctl.on_config = lambda: self.ui(self._save_config)
        self.busy = threading.Lock()
        self.models = []          # dicts of 'lms ls --json', updated only in the main thread
        self.interfaces = []      # [(ip, alias, type)], updated by the worker threads
        self.current_model = None  # model key whose values are in the settings fields
        self.gpu_total = 0        # MiB of the GPU (0 = not read): needed by the automatic values shown
        self.snap = {}            # UI values read in the main thread, used by the worker threads
        self.closing = False
        self.window_language = None  # set by change_language: the language the window was built in

        root.title("HomeDecideck")
        root.minsize(820, 640)
        root.geometry(f"980x720+{max(0, (root.winfo_screenwidth() - 980) // 2)}"
                      f"+{max(0, (root.winfo_screenheight() - 720) // 2)}")
        root.configure(bg=PAPER)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._build_ui()
        root.after(100, self._drain_queue)
        if self.cfg.get("_problema"):
            self.log(self.cfg["_problema"])
        cleared = self.cfg.pop("_auto_cleared", None)
        if cleared:  # only once: the values written by hand before the automatic ones
            self.log(t("Load settings are now automatic (the fastest values for each model and this GPU). Removed the "
                       "values written before: {values}. Unload after stays as it was.", values="; ".join(
                           f"{key} " + ", ".join(f"{t(SETTING_NAMES.get(k, k))} {v}" for k, v in gone.items())
                           for key, gone in cleared.items())))
        if cleared is not None:
            save_config(self.cfg, self.log)
        self._warn_default_not_allowed()

        if not self.ctl.lms:
            messagebox.showerror("HomeDecideck", t("'lms' CLI not found.\nOpen LM Studio at least once (it installs the "
                                                    "CLI from Developer > lms)."))
        else:
            self.task(self._startup)

    # ---------- layout: header with the state, three tabs, activity at the bottom
    def _build_ui(self):
        families = set(tkfont.families(self.root))
        display = "Bahnschrift" if "Bahnschrift" in families else "Segoe UI Semibold"
        mono = "Cascadia Mono" if "Cascadia Mono" in families else "Consolas"
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            tkfont.nametofont(name).configure(family="Segoe UI", size=10)
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")  # theme that can be redrawn from the tokens (design_pyw.md §3 and §5.5)
        except tk.TclError:
            pass
        style.configure(".", font=("Segoe UI", 10), background=PAPER, foreground=INK)
        style.configure("TFrame", background=PAPER)
        style.configure("TLabel", background=PAPER, foreground=INK, font=("Segoe UI", 10))
        style.configure("Section.TLabel", font=(display, 12, "bold"), foreground=INK, background=PAPER)
        style.configure("Hint.TLabel", font=("Segoe UI", 9), foreground=MUTED, background=PAPER)
        style.configure("TButton", padding=(10, 5), background=SHEET, foreground=INK)
        style.map("TButton", background=[("active", PRUSSIAN_SOFT)])
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"), background=PRUSSIAN,
                        foreground="white", padding=(12, 6))
        style.map("Primary.TButton", background=[("active", "#2a5ea6"), ("disabled", MUTED)])
        style.configure("TEntry", fieldbackground=SHEET, foreground=INK, padding=3)
        style.configure("TCombobox", fieldbackground=SHEET, foreground=INK, padding=3)
        style.configure("TCheckbutton", background=PAPER, foreground=INK)
        style.configure("TRadiobutton", background=PAPER, foreground=INK)
        style.configure("TNotebook", background=PAPER, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(16, 6), background="#e2e8e2", foreground=INK)
        style.map("TNotebook.Tab", background=[("selected", SHEET)])
        style.configure("TProgressbar", background=PRUSSIAN, troughcolor="#e2e8e2")
        style.configure("TLabelframe", background=PAPER, foreground=INK)
        style.configure("TLabelframe.Label", background=PAPER, font=(display, 11, "bold"), foreground=INK)
        self.root.option_add("*TCombobox*Listbox.background", SHEET)
        self.root.option_add("*TCombobox*Listbox.foreground", INK)
        self.root.option_add("*TCombobox*Listbox.selectBackground", PRUSSIAN)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "white")

        head = tk.Frame(self.root, bg=PRUSSIAN, padx=18, pady=10)
        head.pack(fill="x")
        tk.Label(head, text="HomeDecideck", bg=PRUSSIAN, fg="white", font=(display, 17, "bold")).pack(side="left")
        chips = tk.Frame(head, bg=PRUSSIAN)
        chips.pack(side="right")
        self.status_var = tk.StringVar(value=t("Server: checking"))
        self.public_head_var = tk.StringVar(value=t("Internet off"))
        self.server_dot = tk.Label(chips, text="●", bg=PRUSSIAN, fg=HEAD_OFF)
        self.public_dot = tk.Label(chips, text="●", bg=PRUSSIAN, fg=HEAD_OFF)
        self.inception_head_var = tk.StringVar()
        self.inception_dot = tk.Label(chips, text="●", bg=PRUSSIAN, fg=HEAD_OFF)
        for row, (dot, var) in enumerate(((self.server_dot, self.status_var), (self.public_dot, self.public_head_var),
                                          (self.inception_dot, self.inception_head_var))):
            dot.grid(row=row, column=0)
            label = tk.Label(chips, textvariable=var, bg=PRUSSIAN, fg=HEAD_TEXT)
            label.grid(row=row, column=1, sticky="w", padx=(4, 0))
        self.inception_chip = [self.inception_dot, label]  # visible only with the key of Inception

        logf = ttk.Frame(self.root, padding=(14, 6, 14, 12))
        logf.pack(side="bottom", fill="x")
        bar = ttk.Frame(logf)
        bar.pack(fill="x", pady=(0, 4))
        ttk.Label(bar, text=t("Activity"), style="Section.TLabel").pack(side="left")
        self.language_box = ttk.Combobox(bar, values=list(lingua.LANGUAGES.values()), state="readonly", width=9)
        self.language_box.set(lingua.LANGUAGES[lingua.language()])
        self.language_box.pack(side="right")
        self.language_box.bind("<<ComboboxSelected>>", lambda e: self.change_language())
        self.language_box.bind("<MouseWheel>", lambda e: "break")  # scrolling over it must not change the language
        ttk.Label(bar, text=t("Language"), style="Hint.TLabel").pack(side="right", padx=(0, 6))
        self.log_box = scrolledtext.ScrolledText(logf, height=7, state="disabled", font=(mono, 9), relief="flat",
                                                 bg=SHEET, fg=INK, highlightthickness=1, highlightbackground=RULE)
        self.log_box.pack(fill="x")

        body = ttk.Frame(self.root, padding=(14, 12, 14, 0))
        body.pack(fill="both", expand=True)
        notebook = ttk.Notebook(body)
        notebook.pack(fill="both", expand=True)
        tabs = []
        for title in (t("Models"), t("Server and home network"), t("Internet access"), t("Cloud (API)"), t("Usage##tokens")):
            outer = ttk.Frame(notebook)
            notebook.add(outer, text=title)
            canvas = tk.Canvas(outer, bg=PAPER, highlightthickness=0)
            vsb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
            canvas.configure(yscrollcommand=vsb.set)
            vsb.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)
            tab = ttk.Frame(canvas, padding=16)  # scrollable tab: no control is cut (design §5.3)
            win = canvas.create_window((0, 0), window=tab, anchor="nw")
            tab.bind("<Configure>", lambda e, c=canvas: c.configure(scrollregion=c.bbox("all")))
            canvas.bind("<Configure>", lambda e, c=canvas, w=win: c.itemconfigure(w, width=e.width))
            canvas.bind("<Enter>", lambda e, c=canvas: c.bind_all(
                "<MouseWheel>", lambda ev, c=c: c.yview_scroll(-(ev.delta // 120), "units")))
            canvas.bind("<Leave>", lambda e, c=canvas: c.unbind_all("<MouseWheel>"))
            tab.columnconfigure(1, weight=1)
            tabs.append(tab)
        self._build_model_tab(tabs[0])
        self._build_network_tab(tabs[1])
        self._build_internet_tab(tabs[2])
        self._build_inception_tab(tabs[3])
        self.consumi_tab = scheda_consumi.ConsumiTab(tabs[4], CONTATORE, lambda: self.cfg, self.log)

    def _build_model_tab(self, tab):
        ttk.Label(tab, text=t("Model"), style="Section.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        self.model_var = tk.StringVar()
        self.model_box = ttk.Combobox(tab, textvariable=self.model_var, state="readonly")
        self.model_box.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 2))
        self.model_box.bind("<<ComboboxSelected>>", lambda e: self._on_model_selected())
        side = ttk.Frame(tab)
        side.grid(row=1, column=2, padx=(8, 0), pady=(6, 2), sticky="e")
        ttk.Button(side, text=t("Refresh list"), command=lambda: self.task(self._refresh_all)).pack(side="left")
        self.allowed_button = ttk.Button(side, command=self.show_allowed)  # which models the page and the API can use
        self.allowed_button.pack(side="left", padx=(6, 0))
        self.allowed_window = None
        self._show_allowed_count()
        self.defaults_var = tk.StringVar()
        ttk.Label(tab, textvariable=self.defaults_var, style="Hint.TLabel", wraplength=660,
                  justify="left").grid(row=2, column=0, columnspan=3, sticky="w", pady=(2, 16))

        ttk.Label(tab, text=t("Load settings"), style="Section.TLabel").grid(row=3, column=0, columnspan=3, sticky="w")
        opts = ttk.Frame(tab)
        opts.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.setting_vars = {k: tk.StringVar() for k in SETTING_KEYS + ADVANCED_KEYS}
        gpu, yes_no = ("", "auto", "max", "off", "0.5"), ("", t("yes"), t("no"))  # saved as in YES_NO
        choices = {"gpu": gpu, "flash_attention": yes_no, "kv_gpu": yes_no}
        rows = ((("context", 10), ("gpu", 8), ("parallel", 6), ("ttl", 8)),
                (("flash_attention", 6), ("kv_gpu", 6), ("eval_batch", 8), ("physical_batch", 8)))
        for r, fields in enumerate(rows):
            for col, (key, width) in enumerate(fields):
                label = ttk.Label(opts, text=t(SETTING_HELP[key][0]))
                label.grid(row=2 * r, column=col, sticky="w", padx=(0, 16), pady=(10 if r else 0, 0))
                if key in choices:
                    widget = ttk.Combobox(opts, textvariable=self.setting_vars[key], values=choices[key], width=width)
                else:
                    widget = ttk.Entry(opts, textvariable=self.setting_vars[key], width=width)
                widget.grid(row=2 * r + 1, column=col, sticky="w", padx=(0, 16), pady=(2, 0))
                for w in (label, widget):
                    Tooltip(w, t(SETTING_HELP[key][1]))
        ttk.Button(opts, text=t("Clear##fields"), command=self._clear_settings).grid(row=1, column=4, pady=(2, 0))
        ttk.Button(opts, text=t("What do they do?"), command=self.show_setting_help).grid(row=3, column=4, pady=(2, 0))
        ttk.Label(tab, style="Hint.TLabel", wraplength=660, justify="left", text=(
            t("Empty field = automatic (recommended): the program chooses the fastest values for this model and this GPU, "
              "without losing precision; above you see which ones. Write a value only to change one: it is remembered for "
              "each model. Context and parallel requests can also be changed from the decisions page. Keep the mouse on a "
              "field to know what it does.")
        )).grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.setting_help = None  # window of the legend, opened with "What do they do?"

        acts = ttk.Frame(tab)
        acts.grid(row=6, column=0, columnspan=3, sticky="w", pady=(18, 0))
        ttk.Button(acts, text=t("Load model"), style="Primary.TButton", command=self.load_selected).pack(side="left")
        ttk.Button(acts, text=t("Unload all"), command=lambda: self.task(self._unload_all)).pack(side="left", padx=8)
        self.multi_var = tk.BooleanVar(value=self.cfg.get("multi_model", True))
        ttk.Checkbutton(acts, text=t("Several models together if the GPU memory is enough"),
                        variable=self.multi_var).pack(side="left", padx=8)
        self.loaded_var = tk.StringVar(value=t("In memory: -"))
        ttk.Label(tab, textvariable=self.loaded_var).grid(row=7, column=0, columnspan=3, sticky="w", pady=(14, 0))

        ttk.Label(tab, text=t("CSV files of the decisions page"), style="Section.TLabel").grid(
            row=8, column=0, columnspan=3, sticky="w", pady=(22, 0))
        csv_row = ttk.Frame(tab)
        csv_row.grid(row=9, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(csv_row, text=t("Input and results of every run are saved in {folder}", folder=CSV_DIR),
                  style="Hint.TLabel", wraplength=460, justify="left").pack(side="left")
        ttk.Button(csv_row, text=t("Open the folder"), command=self.open_csv_folder).pack(side="left", padx=10)
        ttk.Button(csv_row, text=t("Open the results"), command=self.open_outputs_folder).pack(side="left")
        ttk.Label(tab, text=t("The Save results blocks of the flows write one row per run in {folder}", folder=OUTPUTS_DIR),
                  style="Hint.TLabel", wraplength=660, justify="left").grid(row=10, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def _warn_default_not_allowed(self):
        """The Inception engine uses its decision model for the modules with no chosen model: if it is not allowed,
        those modules give an error. It says so in Activity (at start, and when the engine or the allowed models change)."""
        cloud = cloud_model(None, self.cfg)
        if cloud and not model_allowed(self.cfg, cloud):
            self.log(t("Warning: the default engine is a cloud provider but {model} is not among the allowed models: "
                       "modules with no chosen model will give an error. Allow it (Models > Allowed on the page) or "
                       "choose LM Studio as the engine (Inception tab).", model=cloud))

    def _allowed_choices(self):
        """Models that can be allowed: those downloaded in LM Studio and, with the key, those of Inception."""
        choices = [(m["modelKey"], m.get("type") or "decision", model_label(m)) for m in self.models
                   if not is_cloud(m["modelKey"], self.cfg)]  # the cloud ones are added below (also in the dropdown)
        for p in cloud_providers(self.cfg):
            if not provider_key(self.cfg, p):
                continue
            cloud = [(provider_decision_id(self.cfg, p), "decision")] if decision_capable(p) else []
            cloud += [(f"{p['id']}/{m}", "llm") for m in p["chat_models"]]
            choices += [(k, kind, f"{p['label']} {k} (cloud)") for k, kind in cloud if not CONTESI.locale(self.cfg, k)]
        choices += [(k, kind, t(label)) for k, kind, label in modelli_pc.scelte(MODELLI_PC, self.cfg)]  # their folder exists
        return choices

    def _show_allowed_count(self):
        allowed = self.cfg.get("allowed_models")
        total = len(self._allowed_choices())
        text = t("all##models") if allowed is None else \
            t("{n} of {total}", n=sum(1 for k, _, _ in self._allowed_choices() if self._ticked(k)), total=total)
        self.allowed_button.configure(text=t("Allowed on the page: {which}", which=text))

    def _ticked(self, key):
        """Ticked among the allowed ones (even if the list has the name it had before in LM Studio)."""
        allowed = self.cfg.get("allowed_models")
        return allowed is None or any(nomi_modelli.stesso(self.cfg, key, a) for a in allowed)

    def show_allowed(self):
        """Window with the models that the page and the API can use (and so have loaded): the others do not appear in the
        lists of the page and whoever asks for them gets an error. From here, on the PC, everything can still be loaded."""
        if self.allowed_window and self.allowed_window.winfo_exists():
            self.allowed_window.lift()
            return
        win = self.allowed_window = tk.Toplevel(self.root)
        win.title(t("Models allowed on the page and in the API"))
        win.configure(bg=PAPER)
        win.transient(self.root)
        body = ttk.Frame(win, padding=18)
        body.pack(fill="both", expand=True)
        ttk.Label(body, style="Hint.TLabel", wraplength=560, justify="left", text=(
            t("Whoever uses the decisions page or the API sees, and can have loaded, only the ticked models; the others "
              "do not appear and whoever asks for them gets an error. From this program you can still load everything.")
        )).pack(anchor="w", pady=(0, 10))
        allowed = self.cfg.get("allowed_models")
        state = {"future": allowed is None}  # "All": also the models you will download later
        checks = {}
        groups = (("decision", t("Decision model")), ("llm", t("LLM##section")), *modelli_pc.gruppi(MODELLI_PC))
        for kind, title in groups:
            items = [(k, label) for k, kd, label in self._allowed_choices() if kd == kind]
            if not items:
                continue
            ttk.Label(body, text=t(title), style="Section.TLabel").pack(anchor="w", pady=(6, 2))
            for key, label in items:
                var = tk.BooleanVar(value=self._ticked(key))
                checks[key] = var
                ttk.Checkbutton(body, text=label, variable=var, command=lambda: state.update(future=False)).pack(anchor="w")
                if key == PYTHON_KEY:
                    finestra_password_python.pulsante(body, self.cfg, python_password.verificata(
                        CONFIG_FILE, lambda segnala: save_config(self.cfg, segnala)), self.log)
        if not checks:
            ttk.Label(body, text=t("No models: press Refresh list.")).pack(anchor="w")

        def missing():
            return [k for k in self.cfg.get("allowed_models") or []
                    if not any(nomi_modelli.stesso(self.cfg, k, c) for c in checks)]
        gone = missing()
        if gone:
            ttk.Label(body, text=t("Allowed but not found now"), style="Section.TLabel").pack(anchor="w", pady=(6, 2))
            ttk.Label(body, style="Hint.TLabel", wraplength=560, justify="left", text=(
                t("Deleted from LM Studio, or LM Studio is off, or the key of the provider is missing. Untick them to "
                  "forget them."))).pack(anchor="w")
            for key in gone:
                checks[key] = tk.BooleanVar(value=True)
                ttk.Checkbutton(body, text=key, variable=checks[key]).pack(anchor="w")
        note = tk.StringVar()

        def refresh_note():
            note.set(t("All: also the models you will download later.") if state["future"] else
                     tn("{n} model allowed.", "{n} models allowed.", sum(v.get() for v in checks.values())))

        def set_all(value):
            for var in checks.values():
                var.set(value)
            state["future"] = value
            refresh_note()

        def save():
            # those that got into the list while the window was open stay
            self.cfg["allowed_models"] = None if state["future"] else [k for k, v in checks.items() if v.get()] + missing()
            self._save_config()
            self._show_allowed_count()
            self._fill_model_box(self.models)
            chosen = self.cfg["allowed_models"]
            self.log(t("Models allowed on the page and in the API: {which}.",
                       which=t("all##models") if chosen is None else ", ".join(chosen) or t("none##models")))
            self._warn_default_not_allowed()
            win.destroy()
        for var in checks.values():
            var.trace_add("write", lambda *_: refresh_note())
        refresh_note()
        ttk.Label(body, textvariable=note, style="Hint.TLabel").pack(anchor="w", pady=(10, 6))
        acts = ttk.Frame(body)
        acts.pack(anchor="w")
        ttk.Button(acts, text=t("All##models"), command=lambda: set_all(True)).pack(side="left")
        ttk.Button(acts, text=t("None##models"), command=lambda: set_all(False)).pack(side="left", padx=6)
        ttk.Button(acts, text=t("Save"), style="Primary.TButton", command=save).pack(side="left", padx=(18, 0))
        ttk.Button(acts, text=t("Close"), command=win.destroy).pack(side="left", padx=6)

    def show_setting_help(self):
        """Window with what each load setting does (inline it would not fit under the fields)."""
        if self.setting_help and self.setting_help.winfo_exists():
            self.setting_help.lift()
            return
        win = self.setting_help = tk.Toplevel(self.root)
        win.title(t("What the load settings do"))
        win.configure(bg=PAPER)
        win.resizable(False, False)
        win.transient(self.root)
        body = ttk.Frame(win, padding=18)
        body.pack(fill="both", expand=True)
        for column, title in enumerate((t("Main##settings"), t("Advanced##settings"))):
            ttk.Label(body, text=title, style="Section.TLabel").grid(row=0, column=column, sticky="w", padx=(0, 24), pady=(0, 8))
        for i, (title, text) in enumerate(SETTING_HELP.values()):
            item = ttk.Frame(body)
            item.grid(row=1 + i % 4, column=i // 4, sticky="nw", padx=(0, 24), pady=(0, 10))
            ttk.Label(item, text=t(title), font=("Segoe UI", 9, "bold")).pack(anchor="w")
            ttk.Label(item, text=t(text), style="Hint.TLabel", wraplength=330, justify="left").pack(anchor="w")
        ttk.Label(body, style="Hint.TLabel", wraplength=690, justify="left", text=(
            t("Empty field = automatic: the program chooses the fastest values for the model and the GPU (measured on an "
              "RTX 5090) and leaves GPU, flash attention and KV cache to LM Studio, which already sets them at their "
              "best. The model loads with LM Studio's API, the only one that accepts the batches; Unload after is applied "
              "by the program. Only if you write a share of GPU by hand (max, off, 0.5) and no advanced option, 'lms "
              "load' is used. Changes apply at the next load."))).grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 10))
        ttk.Button(body, text=t("Close"), command=win.destroy).grid(row=6, column=1, sticky="e")

    def _build_network_tab(self, tab):
        ttk.Label(tab, text=t("LM Studio server"), style="Section.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        row = ttk.Frame(tab)
        row.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        row.columnconfigure(3, weight=1)
        ttk.Label(row, text=t("Port")).grid(row=0, column=0, sticky="w")
        self.port_var = tk.StringVar(value=str(self.cfg["port"]))
        ttk.Entry(row, textvariable=self.port_var, width=7).grid(row=0, column=1, padx=(6, 18))
        ttk.Label(row, text=t("Reachable from")).grid(row=0, column=2, sticky="w")
        self.bind_var = tk.StringVar()
        self.bind_box = ttk.Combobox(row, textvariable=self.bind_var, state="readonly")
        self.bind_box.grid(row=0, column=3, sticky="ew", padx=(6, 0))
        acts = ttk.Frame(tab)
        acts.grid(row=2, column=0, columnspan=3, sticky="w", pady=(12, 0))
        ttk.Button(acts, text=t("Start or restart"), style="Primary.TButton",
                   command=lambda: self.task(self._start_server)).pack(side="left")
        ttk.Button(acts, text=t("Stop"), command=lambda: self.task(self._stop_server)).pack(side="left", padx=8)
        ttk.Button(acts, text=t("Open LM Studio"), command=self.open_lmstudio_app).pack(side="left")
        self.reset_var = tk.BooleanVar(value=self.cfg["reset_on_close"])
        checks = ttk.Frame(tab)
        checks.grid(row=3, column=0, columnspan=3, sticky="w", pady=(10, 18))
        ttk.Checkbutton(checks, text=t("On closing, remove access from the home network (the server goes back to this PC "
                                       "only)"),
                        variable=self.reset_var).pack(anchor="w")
        self.lan_page_var = tk.BooleanVar(value=self.cfg.get("lan_page", True))
        ttk.Checkbutton(checks, text=t("Decisions page in the home network (encrypted end to end, with the Internet tab's "
                                       "password), even if LM Studio is on this PC only"), variable=self.lan_page_var,
                        command=lambda: self.task(self._sync_lan_now)).pack(anchor="w", pady=(4, 0))

        ttk.Label(tab, text=t("Addresses in the home network"), style="Section.TLabel").grid(row=4, column=0, columnspan=3, sticky="w")
        self.lan_list = tk.Listbox(tab, height=4, exportselection=False, relief="flat", bg=SHEET, fg=INK,
                                   highlightthickness=1, highlightbackground=RULE, selectbackground=PRUSSIAN_SOFT,
                                   selectforeground=INK, activestyle="none")
        self.lan_list.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.lan_list.bind("<Double-Button-1>", lambda e: self.copy_lan())
        side = ttk.Frame(tab)
        side.grid(row=5, column=2, sticky="n", padx=(8, 0), pady=(6, 0))
        ttk.Button(side, text=t("Copy"), command=self.copy_lan).pack(fill="x")
        ttk.Button(side, text=t("Firewall rule (admin)"), command=self.add_firewall_rule).pack(fill="x", pady=(6, 0))
        ttk.Label(tab, style="Hint.TLabel", wraplength=660, justify="left", text=(
            t("The decisions page is encrypted and asks for the password. The LM Studio APIs do not: anyone on the same "
              "network uses them without a password, with any model, even one that is not allowed. They appear only if "
              "you choose 0.0.0.0 or an address in Reachable from: for the page 127.0.0.1 is enough. The firewall rule "
              "opens the ports listed here to the devices of the same network, on every network the PC connects to "
              "(public ones too).\nWith the VPN on and the home network out of reach, turn on in the VPN client the "
              "option that allows access to the local network (the kill switch blocks it), or use Internet access, which "
              "also works with the VPN.")
        )).grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))

    def _build_internet_tab(self, tab):
        ttk.Label(tab, text=t("Tunnel service"), style="Section.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        self.provider_var = tk.StringVar(value=self.cfg["tunnel_provider"])
        provider = ttk.Combobox(tab, textvariable=self.provider_var, values=TUNNEL_PROVIDERS, state="readonly", width=12)
        provider.grid(row=1, column=0, sticky="w", pady=(6, 0))
        provider.bind("<<ComboboxSelected>>", lambda e: self._sync_provider())
        self.provider_note_var = tk.StringVar()
        ttk.Label(tab, textvariable=self.provider_note_var, style="Hint.TLabel", wraplength=520,
                  justify="left").grid(row=1, column=1, columnspan=2, sticky="w", padx=(12, 0), pady=(6, 0))
        creds = ttk.Frame(tab)
        creds.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        creds.columnconfigure(1, weight=1)
        self.ngrok_token_var = tk.StringVar(value=self.cfg["ngrok_authtoken"])
        self.ngrok_domain_var = tk.StringVar(value=self.cfg["ngrok_domain"])
        self.zrok_token_var = tk.StringVar(value=self.cfg["zrok_token"])
        self.provider_rows = {}
        for i, (key, label, var, secret) in enumerate((
                ("ngrok", t("ngrok authtoken (empty if already configured)"), self.ngrok_token_var, True),
                ("ngrok", t("ngrok fixed domain (optional)"), self.ngrok_domain_var, False),
                ("zrok", t("Token of the zrok account (only the first time)"), self.zrok_token_var, True))):
            widgets = (ttk.Label(creds, text=label), ttk.Entry(creds, textvariable=var, show="•" if secret else ""))
            widgets[0].grid(row=i, column=0, sticky="w", pady=2)
            widgets[1].grid(row=i, column=1, sticky="ew", padx=(10, 0), pady=2)
            self.provider_rows.setdefault(key, []).extend(widgets)

        ttk.Label(tab, text=t("Encryption"), style="Section.TLabel").grid(row=3, column=0, columnspan=3, sticky="w", pady=(18, 0))
        enc = ttk.Frame(tab)
        enc.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Label(enc, text=t("Password")).pack(side="left")
        self.e2e_pass_var = tk.StringVar(value=self.cfg["e2e_password"])
        self.pass_entry = ttk.Entry(enc, textvariable=self.e2e_pass_var, width=26)  # in clear: it is read and dictated
        self.pass_entry.pack(side="left", padx=(8, 6))
        self.pass_toggle = ttk.Button(enc, text=t("Hide"), command=self.toggle_password, width=9)
        self.pass_toggle.pack(side="left")
        ttk.Button(enc, text=t("Copy"), command=lambda: self.copy(self.e2e_pass_var.get(), secret=True)).pack(side="left", padx=6)
        ttk.Button(enc, text=t("New##password"), command=self.new_e2e_password).pack(side="left")
        self.page_var = tk.BooleanVar(value=self.cfg["e2e_serve_page"])  # it: config key
        self.http_local_var = tk.BooleanVar(value=self.cfg.get("http_local", False))
        self.webcam_var = tk.BooleanVar(value=self.cfg.get("webcam", False))
        page = ttk.Frame(tab)
        page.grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Checkbutton(page, text=t("Open the decisions page from the public address"), variable=self.page_var).pack(side="left")
        ttk.Button(page, text=t("Show the file"), command=self.show_chat_page).pack(side="left", padx=10)
        notes = ttk.Frame(tab)
        notes.grid(row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(notes, style="Hint.TLabel", wraplength=660, justify="left", text=(
            t("Everything that goes through the tunnel is encrypted end to end: the service sees only encrypted data and "
              "the password never travels. For the highest privacy untick this and use decisioni.html saved on the device.")
        )).pack(anchor="w")
        ttk.Checkbutton(notes, text=t("HTTP requests to the home network: the HTTP blocks of flows can call this PC and "
                                      "the other home devices"), variable=self.http_local_var).pack(anchor="w", pady=(6, 0))
        ttk.Checkbutton(notes, text=t("Webcam in flows: the Video block can turn on this PC's webcam, also for those who use the "
                                      "page or the API from outside"),
                        variable=self.webcam_var).pack(anchor="w", pady=(6, 0))

        ttk.Label(tab, text=t("Public address"), style="Section.TLabel").grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(18, 0))
        self.public_var = tk.StringVar(value=t("(off)##address"))
        url = ttk.Frame(tab)
        url.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        url.columnconfigure(0, weight=1)
        ttk.Entry(url, textvariable=self.public_var, state="readonly").grid(row=0, column=0, sticky="ew")
        ttk.Button(url, text=t("Copy"), command=self.copy_public).grid(row=0, column=1, padx=(8, 0))
        ttk.Button(url, text=t("Open the page"), command=self.open_public_page).grid(row=0, column=2, padx=(6, 0))
        acts = ttk.Frame(tab)
        acts.grid(row=9, column=0, columnspan=3, sticky="w", pady=(12, 0))
        ttk.Button(acts, text=t("Start Internet access"), style="Primary.TButton", command=self.start_public).pack(side="left")
        ttk.Button(acts, text=t("Stop"), command=self.ctl.stop_public).pack(side="left", padx=8)

        qr = ttk.Frame(tab)
        qr.grid(row=10, column=0, columnspan=3, sticky="w", pady=(16, 0))
        self.qr_canvas = tk.Canvas(qr, width=QR_SMALL, height=QR_SMALL, bg="white", highlightthickness=1,
                                   highlightbackground=RULE)
        self.qr_canvas.pack(side="left")
        side = ttk.Frame(qr)
        side.pack(side="left", padx=14, anchor="n")
        ttk.Label(side, text=t("From the phone"), style="Section.TLabel").pack(anchor="w")
        self.qr_pass_var = tk.BooleanVar(value=self.cfg.get("qr_password", True))
        ttk.Checkbutton(side, text=t("Password in the QR: scan it and the page connects on its own"),
                        variable=self.qr_pass_var, command=self._redraw_qr).pack(anchor="w", pady=(4, 0))
        self.qr_note_var = tk.StringVar()
        ttk.Label(side, style="Hint.TLabel", wraplength=380, justify="left",
                  textvariable=self.qr_note_var).pack(anchor="w", pady=(4, 8))
        ttk.Button(side, text=t("Large QR"), command=self.show_big_qr).pack(anchor="w")
        self.e2e_pass_var.trace_add("write", lambda *_: self._redraw_qr())
        self._redraw_qr()
        self._sync_provider()

    def _sync_provider(self):
        """Shows only the fields of the chosen service, with a note on what it involves."""
        provider = self.provider_var.get()
        notes = {"auto": t("With the VPN on it uses ngrok, otherwise cloudflare."),
                 "cloudflare": t("No account. New address at every start. It needs port 7844, blocked on some networks."),
                 "ngrok": t("Free account, port 443. With the fixed domain the address always stays the same."),
                 "zrok": t("Free account on myzrok.io, port 443. The token is only needed to enable it the first time.")}
        self.provider_note_var.set(notes.get(provider, ""))
        visible = {"auto": "ngrok", "ngrok": "ngrok", "zrok": "zrok"}.get(provider)
        for key, widgets in self.provider_rows.items():
            for widget in widgets:
                if key == visible:
                    widget.grid()
                else:
                    widget.grid_remove()

    def _build_inception_tab(self, tab):
        ttk.Label(tab, text=t("Inception API key"), style="Section.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        row = ttk.Frame(tab)
        row.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        row.columnconfigure(0, weight=1)
        self.inception_key_var = tk.StringVar(value=self.cfg.get("inception_api_key", ""))
        self.inception_key_entry = ttk.Entry(row, textvariable=self.inception_key_var, show="•")
        self.inception_key_entry.grid(row=0, column=0, sticky="ew")
        self.inception_key_toggle = ttk.Button(row, text=t("Show"), width=9, command=self.toggle_inception_key)
        self.inception_key_toggle.grid(row=0, column=1, padx=(8, 0))
        ttk.Button(row, text=t("Check##verb"), command=self.check_inception_key).grid(row=0, column=2, padx=(6, 0))
        ttk.Button(row, text=t("Create a key"), command=lambda: webbrowser.open(INCEPTION_KEYS_URL)).grid(
            row=0, column=3, padx=(6, 0))
        ttk.Label(tab, style="Hint.TLabel", wraplength=660, justify="left", text=(
            t("The key stays on this PC (config.json): the decisions page and the tunnel never see it, the evaluations go "
              "from here to api.inceptionlabs.ai. Empty field = INCEPTION_API_KEY variable, if there is one.")
        )).grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

        ttk.Label(tab, text=t("Model and default engine"), style="Section.TLabel").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(18, 0))
        engine = ttk.Frame(tab)
        engine.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
        eng, engines = ttk.Frame(engine), ttk.Frame(engine)  # the choice of the engine under the fields: on one row it was cut
        eng.pack(anchor="w")
        engines.pack(anchor="w", pady=(6, 0))
        ttk.Label(eng, text=t("Model")).pack(side="left")
        self.inception_model_var = tk.StringVar(value=self.cfg.get("inception_model") or INCEPTION_DEFAULT_MODEL)
        model = ttk.Combobox(eng, textvariable=self.inception_model_var, values=(INCEPTION_DEFAULT_MODEL,), width=18)
        model.pack(side="left", padx=(8, 18))
        ttk.Label(eng, text=t("Parallel##requests")).pack(side="left")
        self.inception_parallel_var = tk.StringVar(value=str(inception_parallel(self.cfg)))
        parallel = ttk.Entry(eng, textvariable=self.inception_parallel_var, width=5)
        parallel.pack(side="left", padx=(8, 22))
        ttk.Label(eng, text=t("Max context (tokens, empty = none)")).pack(side="left")
        self.inception_context_var = tk.StringVar(value=str(self.cfg.get("inception_context_limit") or ""))
        context_entry = ttk.Entry(eng, textvariable=self.inception_context_var, width=9)
        context_entry.pack(side="left", padx=(8, 22))
        self.engine_var = tk.StringVar(value=self.cfg.get("decision_engine") if self.cfg.get("decision_engine") in decision_engines(self.cfg) else "lmstudio")
        engine_choices = [("lmstudio", t("LM Studio on this PC")), ("inception", t("Inception (cloud)"))]
        engine_choices += [(p["id"], f"{p['label']} (cloud)") for p in cloud_providers(self.cfg)
                           if p["id"] != "inception" and decision_capable(p)]
        for value, label in engine_choices:
            ttk.Radiobutton(engines, text=label, value=value, variable=self.engine_var,
                            command=lambda: (self._save_config(), self._warn_default_not_allowed())).pack(side="left", padx=(0, 12))
        ttk.Label(tab, style="Hint.TLabel", wraplength=660, justify="left", text=(
            t("The default engine applies to the modules and blocks with no chosen model. In the decisions page you can "
              "choose the model of each module: «Inception … (cloud)» always goes to Inception, the others to LM Studio. "
              "With Inception neither a GPU nor loaded models are needed: Internet access turned on is enough. Parallel "
              "requests (1-{max}): rows of a CSV sent together by the page; Inception accepts 1000 of them per minute.",
              max=INCEPTION_PARALLEL_MAX)
        )).grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))

        ttk.Label(tab, text=t("Token usage"), style="Section.TLabel").grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(18, 0))
        self.usage_var = tk.StringVar()
        ttk.Label(tab, textvariable=self.usage_var, justify="left", wraplength=660).grid(row=7, column=0, columnspan=3, sticky="w", pady=(6, 0))
        credit = ttk.Frame(tab)
        credit.grid(row=8, column=0, columnspan=3, sticky="w", pady=(10, 0))
        ttk.Label(credit, text=t("Credit (tokens)")).pack(side="left")
        self.inception_credit_var = tk.StringVar(value=str(self.cfg.get("inception_credit") or ""))
        credit_entry = ttk.Entry(credit, textvariable=self.inception_credit_var, width=14)
        credit_entry.pack(side="left", padx=(8, 14))
        self.usage_bar = ttk.Progressbar(credit, length=200, maximum=100)
        self.usage_bar.pack(side="left")
        self.remaining_var = tk.StringVar()
        ttk.Label(credit, textvariable=self.remaining_var).pack(side="left", padx=(10, 0))
        acts = ttk.Frame(tab)
        acts.grid(row=9, column=0, columnspan=3, sticky="w", pady=(12, 0))
        ttk.Button(acts, text=t("Reset the count"), command=self.reset_inception_usage).pack(side="left")
        ttk.Button(acts, text=t("Balance on Inception"),
                   command=lambda: webbrowser.open(INCEPTION_BILLING_URL)).pack(side="left", padx=8)
        ttk.Label(tab, style="Hint.TLabel", wraplength=660, justify="left", text=(
            t("Inception does not give the balance through the API: the program adds up the tokens of every answer (input "
              "and output) and takes them off the credit written here. A new account has 100 million free tokens; to "
              "match the real balance, write the one in Billing and reset the count. Empty credit = shows only the tokens "
              "used.")
        )).grid(row=10, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(tab, text=t("Cloud providers: limits for each API"), style="Section.TLabel").grid(
            row=11, column=0, columnspan=3, sticky="w", pady=(18, 0))
        ttk.Label(tab, style="Hint.TLabel", wraplength=660, justify="left", text=(
            t("Each API has its own caps: parallel requests, requests per minute and context limit apply to that provider "
              "only; the «cloud calls together» cap adds up all the APIs (beyond it, requests wait for their turn; empty "
              "= no cap). Parallel requests are the maximum: if the provider answers 429 the program sends fewer of them, "
              "pauses that provider and tries again on its own, then goes back up. Connections are kept open: no "
              "handshake at every call. The starting values proposed in the form below come from the public free/entry "
              "plans of the providers and can be changed. A provider that is off does not appear in any list."))
        ).grid(row=12, column=0, columnspan=3, sticky="w", pady=(6, 0))
        grow = ttk.Frame(tab)
        grow.grid(row=13, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(grow, text=t("Cloud calls together, all the APIs (empty = no cap)")).pack(side="left")
        self.cloud_max_var = tk.StringVar(value=str(self.cfg.get("cloud_insieme_max") or ""))
        cloud_max_entry = ttk.Entry(grow, textvariable=self.cloud_max_var, width=5)
        cloud_max_entry.pack(side="left", padx=(8, 0))
        cloud_max_entry.bind("<FocusOut>", lambda e: self._save_config())
        self.cloud_max_var.trace_add("write", lambda *_: self._apply_inception())
        self.cloud_cards = ttk.Frame(tab)
        self.cloud_cards.grid(row=14, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        self.cloud_cards.columnconfigure(0, weight=1)
        self._build_cloud_cards()
        ttk.Label(tab, text=t("Add an API"), style="Section.TLabel").grid(
            row=15, column=0, columnspan=3, sticky="w", pady=(18, 0))
        form = ttk.Frame(tab)
        form.grid(row=16, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)
        self.cloud_new_vars = {k: tk.StringVar() for k in
                               ("id", "label", "base_url", "decision_model", "chat_models", "api_key",
                                "parallel", "rate_per_minute", "context_limit")}
        presets = [p for p in cloud_provider_presets() if p["id"] != "inception"]
        ttk.Label(form, text=t("Start from a known provider")).grid(row=0, column=0, sticky="w", pady=(4, 0))
        preset_box = ttk.Combobox(form, state="readonly", width=24,
                                  values=[f"{p['label']} — {p['base_url']}" for p in presets])
        preset_box.grid(row=0, column=1, sticky="w", padx=(8, 0), pady=(4, 0))

        def fill_preset(_e=None):
            p = presets[preset_box.current()]
            self.cloud_new_vars["id"].set(p["id"])
            self.cloud_new_vars["label"].set(p["label"])
            self.cloud_new_vars["base_url"].set(p["base_url"])
            self.cloud_new_vars["parallel"].set(str(p["parallel"] or ""))
            self.cloud_new_vars["rate_per_minute"].set(str(p["rate_per_minute"] or ""))

        preset_box.bind("<<ComboboxSelected>>", fill_preset)
        fields = (("id", t("id (e.g. openrouter)"), 0), ("label", t("Name"), 2),
                  ("base_url", t("API address"), 0), ("api_key", t("API key"), 2),
                  ("decision_model", t("Decision model (System One API only, empty = chat only)"), 0),
                  ("chat_models", t("Chat models (comma-separated)"), 2))
        for i, (key, label, col) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=1 + i // 2, column=col, sticky="w", pady=(4, 0))
            show = "•" if key == "api_key" else None
            ttk.Entry(form, textvariable=self.cloud_new_vars[key], show=show or "").grid(
                row=1 + i // 2, column=col + 1, sticky="ew", padx=(8, 16), pady=(4, 0))
        limits = ttk.Frame(form)
        limits.grid(row=4, column=0, columnspan=4, sticky="w", pady=(6, 0))
        for key, label in (("parallel", t("Parallel##requests")), ("rate_per_minute", t("Requests/min")),
                           ("context_limit", t("Context limit (tokens)"))):
            ttk.Label(limits, text=label).pack(side="left")
            ttk.Entry(limits, textvariable=self.cloud_new_vars[key], width=8).pack(side="left", padx=(6, 18))
        ttk.Label(form, style="Hint.TLabel", wraplength=640, justify="left", text=(
            t("Empty limit fields = no cap of ours. The decision model must be written as the provider calls it (e.g. "
              "mercury-decide); almost all the APIs do chat only and are for the LLM blocks of flows."))
        ).grid(row=5, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Button(form, text=t("Add provider"), style="Primary.TButton",
                   command=self._add_cloud_provider).grid(row=6, column=0, sticky="w", pady=(8, 0))
        for widget in (self.inception_key_entry, model, parallel, credit_entry, context_entry, cloud_max_entry):
            widget.bind("<FocusOut>", lambda e: self._save_config())
        for var in (self.inception_key_var, self.inception_model_var, self.inception_credit_var, self.engine_var,
                    self.inception_parallel_var):
            var.trace_add("write", lambda *_: self._apply_inception())  # applies at once, also with the tunnel on
        self._show_usage()

    def _inception_credit(self):
        text = re.sub(r"[\s.'_]", "", self.inception_credit_var.get())
        return int(text) if text.isdigit() else 0

    def _build_cloud_cards(self):
        """The modular list of the cloud services, Inception included: one card, the same for all
        (key, caps on parallel requests/requests per minute/context, on/off, models). The variables of
        Inception are the same as in its historic section above: changing one changes the other."""
        for child in self.cloud_cards.winfo_children():
            child.destroy()
        self.cloud_key_vars = {}
        self.cloud_limit_vars = {}
        customs = [p for p in (_normalize_provider(item) for item in _provider_items(self.cfg)) if p]
        servizi = cloud_providers(self.cfg)  # the active ones, Inception first
        visti = {p["id"] for p in servizi}
        servizi += [p for p in customs if p["id"] not in visti]  # the ones off: they can be turned on again from here
        if not servizi:
            ttk.Label(self.cloud_cards, style="Hint.TLabel", wraplength=640, justify="left", text=(
                t("No service declared: add one with the form below (or declare it in config.json with the "
                  "cloud_providers key and open the program again)."))
            ).grid(row=0, column=0, sticky="w", pady=(6, 0))
            return
        for i, p in enumerate(servizi):
            card = ttk.Labelframe(self.cloud_cards, text=f"{p['label']} — {p['id']}")
            card.grid(row=i, column=0, sticky="ew", pady=(8, 0))
            card.columnconfigure(1, weight=1)
            if p["legacy"]:  # Inception: same variables as the historic section (key, parallel requests, context)
                key_var = self.inception_key_var
                limits = {"parallel": self.inception_parallel_var, "context": self.inception_context_var}
            else:
                key_var = tk.StringVar(value=p["api_key"])
                limits = {"parallel": tk.StringVar(value=str(p.get("parallel") or "")),
                          "rate": tk.StringVar(value=str(p.get("rate_per_minute") or "")),
                          "context": tk.StringVar(value=str(p.get("context_limit") or "")),
                          "enabled": tk.BooleanVar(value=p["enabled"])}
                self.cloud_key_vars[p["id"]] = key_var
                self.cloud_limit_vars[p["id"]] = limits
            ttk.Label(card, text=t("API key")).grid(row=0, column=0, sticky="w", pady=(4, 0))
            key_entry = ttk.Entry(card, textvariable=key_var, show="•")
            key_entry.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=(4, 0))
            key_entry.bind("<FocusOut>", lambda e: self._save_config())
            if not p["legacy"]:
                key_var.trace_add("write", lambda *_: self._apply_inception())
            row = ttk.Frame(card)
            row.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
            for key, label in (("parallel", t("Parallel##requests")), ("context", t("Context limit (tokens)"))):
                ttk.Label(row, text=label).pack(side="left")
                entry = ttk.Entry(row, textvariable=limits[key], width=8)
                entry.pack(side="left", padx=(6, 16))
                entry.bind("<FocusOut>", lambda e: self._save_config())
                if not p["legacy"]:
                    limits[key].trace_add("write", lambda *_: self._apply_inception())
            ttk.Label(row, text=t("Requests/min")).pack(side="left")
            if p["legacy"]:
                ttk.Label(row, text=t("{n} (Free plan, from the provider)",
                                      n=p['rate_per_minute'])).pack(side="left", padx=(6, 16))
                ttk.Label(row, text=t("Built in: off = remove the key")).pack(side="left")
            else:
                rate_entry = ttk.Entry(row, textvariable=limits["rate"], width=8)
                rate_entry.pack(side="left", padx=(6, 16))
                rate_entry.bind("<FocusOut>", lambda e: self._save_config())
                limits["rate"].trace_add("write", lambda *_: self._apply_inception())
                ttk.Checkbutton(row, text=t("On (off = hidden from the lists)"), variable=limits["enabled"],
                                command=self._save_config).pack(side="left")
            models_text = ", ".join(([p["decision_model"]] if decision_capable(p) else []) +
                                    p["chat_models"]) or t("no model declared")
            kind = t("decisions (System One) and chat") if decision_capable(p) else t("chat only (LLM blocks)")
            env_name = t(" or ").join(provider_env_names(p["id"]))
            contesa = CONTESI.nota(self.cfg, p["id"])
            ttk.Label(card, style="Hint.TLabel", wraplength=640, justify="left", text=(
                t("Models: {models} ({kind}). In modules and blocks they are called {id}/model. Empty key = {variable} "
                  "variable, if there is one; without a key the provider does not appear.",
                  models=models_text, kind=kind, id=p['id'], variable=env_name)
                + (f"\n{contesa}" if contesa else ""))
            ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(2, 4))

    def _add_cloud_provider(self):
        """The «Add an API» form: checks it, saves it in the config and builds the cards of the providers again."""
        try:
            entry = clean_cloud_provider_form({k: var.get() for k, var in self.cloud_new_vars.items()})
        except ValueError as exc:
            messagebox.showerror("HomeDecideck", t("API not added:\n{exc}", exc=exc), parent=self.root)
            return
        items = _provider_items(self.cfg)
        if any(isinstance(item, dict) and str(item.get("id") or "").lower() == entry["id"] for item in items):
            messagebox.showerror("HomeDecideck", t("Provider «{id}» is already declared: change its card above.",
                                                    id=entry['id']), parent=self.root)
            return
        items.append(entry)
        self.cfg["cloud_providers"] = items
        CONTESI.aggiorna(self.cfg, {p["id"] for p in cloud_providers(self.cfg)}, log=self.log)
        self._save_config()
        self._build_cloud_cards()
        self.cloud_new_vars["id"].set("")
        self.cloud_new_vars["api_key"].set("")
        models = ", ".join(([entry["decision_model"]] if entry["decision_model"] else []) + entry["chat_models"])
        self.log(t("Cloud provider added: {name} ({id}), models: {models}. It appears among the allowed models, in the "
                   "Models dropdown and in the lists of the page (Models tab, Refresh list).",
                   name=entry['label'], id=entry['id'], models=models or t("to be declared##models")))

    def _apply_inception(self):
        """Values of the Inception tab in the configuration in use (the proxy reads from here at every request)."""
        parallel = self.inception_parallel_var.get().strip()
        self.cfg.update(inception_api_key=self.inception_key_var.get().strip(),
                        inception_model=self.inception_model_var.get().strip() or INCEPTION_DEFAULT_MODEL,
                        inception_credit=self._inception_credit(), decision_engine=self.engine_var.get(),
                        inception_parallel=inception_parallel({"inception_parallel": parallel if parallel.isdigit() else ""}))
        for pid, var in getattr(self, "cloud_key_vars", {}).items():  # keys of the other cloud providers
            entry = _provider_raw_entry(self.cfg, pid)  # list or map {id: {...}}
            if entry is not None:
                entry["api_key"] = var.get().strip()
        for pid, limits in getattr(self, "cloud_limit_vars", {}).items():  # caps of each API (provider cards)
            entry = _provider_raw_entry(self.cfg, pid)
            if entry is None:
                continue
            entry["parallel"] = _int_o_none(limits["parallel"].get())
            entry["rate_per_minute"] = _int_o_none(limits["rate"].get())
            entry["context_limit"] = _int_o_none(limits["context"].get())
            entry["enabled"] = bool(limits["enabled"].get())
        if hasattr(self, "inception_context_var"):
            self.cfg["inception_context_limit"] = _int_o_none(self.inception_context_var.get())
        if hasattr(self, "cloud_max_var"):
            self.cfg["cloud_insieme_max"] = _int_o_none(self.cloud_max_var.get())
            self.cfg.pop("cloud_max_concurrent", None)  # the old cap (always 4): no longer needed

    def _show_usage(self):
        """Usage and credit left, in the tab and in the header. It updates on its own every 2 seconds."""
        s = INCEPTION_USAGE.summary(self.cfg)
        lines = [t("Used {total} tokens ({input} of input, {output} of output), requests: {requests}, since {since}.",
                   total=format_tokens(s["used_tokens"]), input=format_tokens(s["input_tokens"]),
                   output=format_tokens(s["output_tokens"]), requests=format_tokens(s["requests"]), since=s["since"]),
                 t("Today {tokens} tokens, requests: {requests}.", requests=format_tokens(s["day_requests"]),
                   tokens=format_tokens(s["day_input_tokens"] + s["day_output_tokens"]))]
        if s["last"]:
            last = s["last"]
            lines.append(t("Last request at {time}: {input} tokens of input and {output} of output.", time=last["at"][11:],
                           input=format_tokens(last["input_tokens"]), output=format_tokens(last["output_tokens"])))
        if s["errors"] and s["last_error"]:
            lines.append(t("Errors: {n}; the last one at {time}: {message}", n=format_tokens(s["errors"]),
                           time=s["last_error"]["at"][11:], message=s["last_error"]["message"]))
        self.usage_var.set("\n".join(lines))
        remaining, credit = s["remaining_tokens"], s["credit_tokens"]
        if s["exhausted"]:
            self.remaining_var.set(t("Credit used up or billing not active (error 402)"))
        elif remaining is None:
            self.remaining_var.set(t("Write the credit to see how much is left"))
        else:
            self.remaining_var.set(t("{tokens} tokens left ({share}%)", tokens=format_tokens(remaining),
                                     share=scheda_consumi.fmt_dec(remaining / credit * 100)))
        self.usage_bar["value"] = 0 if s["exhausted"] or remaining is None else remaining / credit * 100
        if s["configured"]:
            rest = t("credit used up") if s["exhausted"] else t("credit not set") if remaining is None else \
                t("{tokens} left", tokens=short_tokens(remaining))
            self.inception_head_var.set(t("Inception: {tokens} tokens used, {rest}", rest=rest,
                                           tokens=short_tokens(s["used_tokens"])))
            self.inception_dot.configure(fg=HEAD_WAIT if s["exhausted"] else HEAD_ON)
            for widget in self.inception_chip:
                widget.grid()
        else:
            for widget in self.inception_chip:
                widget.grid_remove()
        self._controlla_config()
        try:
            self.root.after(2000, self._show_usage)
        except tk.TclError:
            pass

    def toggle_inception_key(self):
        hidden = self.inception_key_entry.cget("show") == "•"
        self.inception_key_entry.configure(show="" if hidden else "•")
        self.inception_key_toggle.configure(text=t("Hide") if hidden else t("Show"))

    def check_inception_key(self):
        """Tries key and model with a minimal evaluation: Inception's list of models answers even without a
        valid key, so it is not enough. It costs about twenty tokens, counted in the usage."""
        self._save_config()
        cfg = dict(self.cfg)
        model = inception_model_id(cfg)

        def run():
            try:
                status, result = cloud_decide(cfg, {"model": model, "state": "ok",
                                                    "questions": {"ok": {"type": "noul", "instructions": "ok?"}}})
            except ValueError as exc:
                return self.log(str(exc))
            if status != 200:
                return self.log(result.get("error") if isinstance(result, dict) else f"Inception {status}")
            usage = result.get("usage") or {}
            tokens = int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
            self.log(t("Inception: valid key, {model} answers (test of {tokens} tokens).",
                       model=model[len(INCEPTION_PREFIX):], tokens=tokens))
        self.log(t("Inception: checking the key with a minimal evaluation..."))
        threading.Thread(target=lingua.carry(run), daemon=True).start()

    def reset_inception_usage(self):
        if messagebox.askyesno("HomeDecideck", t("Reset the count of the tokens used with Inception?\nThe credit you "
                                                  "wrote becomes all available again.")):
            INCEPTION_USAGE.reset()
            self.log(t("Inception: token count reset."))

    def _show_server_state(self, running, port, addrs):
        if not running:
            text, color = t("Server stopped"), HEAD_OFF
        elif addrs and addrs <= {BIND_LOCAL}:
            text, color = t("Server running on port {port}, this PC only", port=port), HEAD_ON
        else:
            text, color = t("Server running on port {port}, also from the home network", port=port), HEAD_ON
        self.status_var.set(text)
        self.server_dot.configure(fg=color)

    def _set_public(self, url, starting=False):
        if starting:
            self.public_var.set(t("(starting)"))
            self.public_head_var.set(t("Internet: starting"))
            self.public_dot.configure(fg=HEAD_WAIT)
            return
        self.public_var.set(url or t("(off)##address"))
        self.public_head_var.set(t("Internet, encrypted: {url}", url=url) if url else t("Internet off"))
        self.public_dot.configure(fg=HEAD_ON if url else HEAD_OFF)
        self._redraw_qr()

    def qr_target(self):
        """Address to show in the QR: the public one, otherwise the page in the home network."""
        if self.ctl.public_url:
            return self.ctl.public_url
        page = self.ctl.lan_page.port
        urls = pagina_casa.page_urls([i for i in self.interfaces if i[2] == "LAN"] or self.interfaces, page) if page else []
        return urls[0][0] if urls else ""

    def qr_link(self):
        """Address of the QR: with the password in the #pw= fragment, which the browser never sends to the server nor to
        the tunnel; the page reads it, connects on its own and removes it from the address bar and from the history."""
        url, password = self.qr_target(), self.e2e_pass_var.get()
        if not url or not (self.qr_pass_var.get() and password):
            return url
        return f"{url.rstrip('/')}/#pw={urllib.parse.quote(password, safe='')}"

    def _redraw_qr(self):
        with_password = self.qr_pass_var.get() and bool(self.e2e_pass_var.get())
        self.qr_note_var.set(
            t("The QR contains the address and the password: whoever scans it gets in. Show it only to those who must use "
              "the page. The password is after the # of the address, which the browser never sends to the tunnel.")
            if with_password else
            t("The QR contains only the address: you write the encryption password on the phone."))
        self._draw_qr(self.qr_canvas, self.qr_link(), QR_SMALL)

    def toggle_password(self):
        hidden = self.pass_entry.cget("show") == "•"
        self.pass_entry.configure(show="" if hidden else "•")
        self.pass_toggle.configure(text=t("Hide") if hidden else t("Show"))

    @staticmethod
    def _draw_qr(canvas, text, size):
        """QR of the address drawn on the canvas (the qrcode library only computes the matrix)."""
        canvas.delete("all")
        if not text:
            canvas.create_text(size / 2, size / 2, justify="center", fill=MUTED, font=("Segoe UI", 9),
                               text=t("The QR appears with\nInternet access\nor the home page"))
            return
        try:
            import qrcode
        except ImportError:
            canvas.create_text(size / 2, size / 2, justify="center", fill=MUTED, font=("Segoe UI", 9),
                               text=t("For the QR install:\npython -m pip install qrcode"))
            return
        code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=2)
        code.add_data(text)
        code.make(fit=True)
        matrix = code.get_matrix()
        cell = size // len(matrix)
        offset = (size - cell * len(matrix)) // 2
        for y, row in enumerate(matrix):
            for x, dark in enumerate(row):
                if dark:
                    canvas.create_rectangle(offset + x * cell, offset + y * cell, offset + (x + 1) * cell,
                                            offset + (y + 1) * cell, fill="black", outline="")

    def show_big_qr(self):
        url = self.qr_target()
        if not url:
            self.log(t("Start Internet access, or the server reachable from the home network: the QR contains the address "
                       "of the page."))
            return
        win = tk.Toplevel(self.root)
        win.title(t("Scan with the phone"))
        win.configure(bg="white")
        win.resizable(False, False)
        canvas = tk.Canvas(win, width=QR_BIG, height=QR_BIG, bg="white", highlightthickness=0)
        canvas.pack(padx=28, pady=(28, 10))
        link = self.qr_link()
        self._draw_qr(canvas, link, QR_BIG)
        tk.Label(win, text=url, bg="white", fg=INK, font=("Segoe UI", 10)).pack()
        tk.Label(win, text=t("With the password built in: scan it and the page connects on its own.") if link != url else
                 t("Then write the encryption password on the phone: it is not in the QR."), bg="white",
                 fg=MUTED, font=("Segoe UI", 9)).pack(pady=(4, 22))

    def change_language(self):
        """The page changes at its next load. The window stays as it was built until the next start, also in what it writes
        from now on (request, carried to its threads): otherwise the two languages would be mixed."""
        code = list(lingua.LANGUAGES)[self.language_box.current()]
        if not self.window_language:
            self.window_language = lingua.request(lingua.language())
            self.window_language.__enter__()  # for as long as the window lives
        self.cfg["language"] = lingua.set_language(code)
        self._save_config()
        self.log(t("Language: {language}. The window changes at the next start, the page at the next load.",
                   language=lingua.LANGUAGES[code]))

    def open_csv_folder(self):
        CSV_DIR.mkdir(exist_ok=True)
        os.startfile(CSV_DIR)

    def open_outputs_folder(self):
        OUTPUTS_DIR.mkdir(exist_ok=True)
        os.startfile(OUTPUTS_DIR)

    def open_public_page(self):
        if self.ctl.public_url:
            webbrowser.open(self.ctl.public_url)
        else:
            self.log(t("First start Internet access."))

    # ---------- thread helpers
    def ui(self, fn, *args):
        self.ui_queue.put((fn, args))

    def _drain_queue(self):
        """The work sent by the other threads, a little per round: with many lines coming in the window stays alive. Log
        lines close to each other are written together: with Tk one write costs much more than one line."""
        righe, fine, dopo = [], time.monotonic() + UI_GIRO_S, 100

        def scrivi():
            if righe:
                self._append_log("\n".join(righe))
                righe.clear()
        try:
            for _ in range(UI_GIRO_MAX):
                fn, args = self.ui_queue.get_nowait()
                if fn == self._append_log:
                    righe.append(args[0].rstrip())
                else:
                    scrivi()
                    fn(*args)
                if time.monotonic() > fine:
                    break
            if not self.ui_queue.empty():
                dopo = 10
        except queue.Empty:
            pass
        except tk.TclError:
            return  # window already closed
        finally:  # even if a job fails: the lines already taken from the queue are written and the round goes on
            try:
                scrivi()
                self.root.after(dopo, self._drain_queue)
            except tk.TclError:
                pass

    def log(self, msg):
        self.ui(self._append_log, msg)

    def _append_log(self, msg):
        msg = "\n".join(r if len(r) <= LOG_RIGA_MAX else r[:LOG_RIGA_MAX] + t("… (line cut)")
                        for r in msg.rstrip().split("\n"))  # a line of 60,000 characters blocks the box for seconds
        self.log_box.configure(state="normal")
        self.log_box.insert("end", msg + "\n")
        lines = int(self.log_box.index("end-1c").split(".")[0])
        if lines > LOG_MAX_LINES:
            self.log_box.delete("1.0", f"{lines - LOG_MAX_LINES}.0")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _show_public_url(self, url):
        self.ui(self._set_public, url)

    def task(self, fn):
        """Runs fn in the background, one 'lms' operation at a time."""
        if not self.ctl.lms:
            messagebox.showerror("HomeDecideck", t("'lms' CLI not found."))
            return False
        if not self.busy.acquire(blocking=False):
            self.log(t("An operation is already running, wait..."))
            return False
        try:
            self._save_config()
            self.snap = {"port": self._port(), "bind": self._bind(), "model": self._selected_model(),
                         "settings": self._settings(),
                         "provider": self.cfg["tunnel_provider"], "ngrok_token": self.cfg["ngrok_authtoken"],
                         "ngrok_domain": self.cfg["ngrok_domain"], "zrok_token": self.cfg["zrok_token"],
                         "e2e": ({"password": self.cfg["e2e_password"], "salt": self.cfg["e2e_salt"],
                                  "serve_page": self.cfg["e2e_serve_page"]})}  # it: config keys
        except Exception as exc:  # noqa: BLE001 - otherwise «An operation is already running» would stay forever
            self.busy.release()
            self.log(t("ERROR: {exc}", exc=exc))
            return False

        def runner():
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - shows any error in the log
                self.log(t("ERROR: {exc}", exc=exc))
            finally:
                self.busy.release()
        threading.Thread(target=lingua.carry(runner), daemon=True).start()
        return True

    # ---------- config and UI values (main thread only)
    def _save_config(self):
        self._store_profile(self.current_model)
        selected = self._selected_model()
        if selected:  # the chosen model becomes the default of its kind (decision model or LLM)
            kind = next((m.get("type") for m in self.models if m["modelKey"] == selected), "decision")
            field = DEFAULT_MODEL_KEY.get(kind, "model")
            # not the one shown instead of a default that is now missing from the list: it will come back. The default
            # to load in the GPU stays an LM Studio model
            if (selected == self.chosen_model or not self.cfg.get(field)) and not is_cloud(selected, self.cfg):
                self.cfg[field] = self.ctl.nome_attuale(selected)  # the list shown may still have the old name
        self.cfg.update(port=self._port(), bind=self._bind(),
                        reset_on_close=self.reset_var.get(), multi_model=self.multi_var.get(),
                        lan_page=self.lan_page_var.get(),
                        qr_password=self.qr_pass_var.get(),
                        http_local=self.http_local_var.get(),
                        webcam=self.webcam_var.get(),
                        tunnel_provider=self.provider_var.get(),
                        ngrok_authtoken=self.ngrok_token_var.get().strip(),
                        ngrok_domain=self.ngrok_domain_var.get().strip(),
                        zrok_token=self.zrok_token_var.get().strip(),
                        e2e_password=self.e2e_pass_var.get(),
                        e2e_serve_page=self.page_var.get())  # it: config key
        self._apply_inception()
        if save_config(self.cfg, self.log):
            self._mostra_consentiti()

    def _controlla_config(self):
        """Every 2 seconds (with the usage): a limit set from the terminal applies at once here too, and a mistake of someone
        who edits config.json by hand shows as soon as it is saved."""
        if check_config(self.cfg, self.log):
            self._mostra_consentiti()

    def _mostra_consentiti(self):
        self._show_allowed_count()
        self._fill_model_box(self.models)

    def _port(self):
        try:
            return int(self.port_var.get())
        except ValueError:
            return 1234

    def _bind(self):
        label = self.bind_var.get()
        return label.split(" ")[0] if label else self.cfg["bind"]

    def _selected_model(self):
        idx = self.model_box.current()
        return self.models[idx]["modelKey"] if 0 <= idx < len(self.models) else None

    def _settings(self):
        return {k: setting_stored(var.get().strip()) for k, var in self.setting_vars.items()}

    def _store_profile(self, key):
        """Remembers the values of the fields for the model; all empty = uses LM Studio's defaults."""
        if is_cloud(key, self.cfg):
            return  # cloud: its settings (requests together) are in the Inception (cloud) tab, not here
        if not key:
            return
        key = self.ctl.nome_attuale(key)  # the fields may be of a model just renamed
        profile = {k: v for k, v in self._settings().items() if v}
        if profile:
            self.cfg["model_settings"][key] = profile
        else:
            self.cfg["model_settings"].pop(key, None)

    def _on_model_selected(self):
        self._store_profile(self.current_model)
        self.current_model = self.chosen_model = self._selected_model()
        profile = self.cfg["model_settings"].get(self.current_model, {})
        for k, var in self.setting_vars.items():
            var.set(setting_shown(profile.get(k, "")))
        if is_cloud(self.current_model, self.cfg):
            self.defaults_var.set(
                t("In the cloud (API): it uses no GPU, CPU or RAM of this PC and is not loaded/unloaded. The limit of "
                  "requests per minute is the provider's; requests together and credit are set in the Inception (cloud) "
                  "tab. The fields below are only for the LM Studio models."))
            return
        info = next((m for m in self.models if m["modelKey"] == self.current_model), {})
        auto = auto_profile(info.get("sizeBytes"), info.get("maxContextLength"), self.gpu_total, info.get("type") or "decision")
        kind = info.get("decisionType") or (t("LLM, for the LLM blocks of flows") if info.get("type") == "llm" else "")
        text = (t("Type {kind}. ", kind=kind) if kind else "") + t(
            "Automatic for this model: {values}; GPU, flash attention and KV cache as LM Studio decides them",
            values=", ".join(f"{t(SETTING_NAMES[k])} {v}" for k, v in auto.items()))
        if info.get("maxContextLength"):
            text += t(". Maximum context {n} tokens.", n=info["maxContextLength"])
        self.defaults_var.set(text)

    def _clear_settings(self):
        for var in self.setting_vars.values():
            var.set("")

    def _profile_changed(self, key, profile):
        """Settings changed from the page (already in the configuration): the fields show the new values, then it saves.
        Without this the next save would put back the old values left in the fields."""
        parsed_pc = parse_cloud_model(key, self.cfg)
        if parsed_pc:
            if parsed_pc[0]["id"] == "inception":
                self.inception_parallel_var.set(profile.get("parallel", ""))
            elif parsed_pc[0]["id"] in self.cloud_limit_vars:
                self.cloud_limit_vars[parsed_pc[0]["id"]]["parallel"].set(profile.get("parallel", ""))
        elif key == self.current_model:
            for k, var in self.setting_vars.items():
                var.set(setting_shown(profile.get(k, "")))
        self._save_config()

    # ---------- refresh
    def _startup(self):
        """At start: if LM Studio is closed it wakes it up and turns on the server with the saved port and address."""
        state = self.ctl.server_state(self.snap["port"])
        if not state[0]:
            self.log(t("LM Studio was off: starting the server."))
            state = self.ctl.start_server(self.snap["port"], self.snap["bind"])
        self._sync_lan_page(state)
        self._refresh_all()

    def _refresh_all(self):
        network = self._read_network()
        self.gpu_total = (gpu_memory() or (0, 0, 0))[0]  # to show the automatic values
        models = self.ctl.list_models(MODEL_KINDS)  # the decision models first, then the LLMs
        models.sort(key=lambda m: MODEL_KINDS.index(m.get("type")))
        self.ui(self._fill_model_box, models)
        network.join()
        self._refresh_status()
        llms = sum(1 for m in models if m.get("type") == "llm")
        self.log(t("Found: decision models {decision}, LLMs {llm}, network cards {cards}.",
                   decision=len(models) - llms, llm=llms, cards=len(self.interfaces)))

    def _read_network(self):
        """The network cards, in a separate thread: PowerShell takes ~2 s and the rest goes on meanwhile."""
        def read():
            self.interfaces = get_ipv4_interfaces()
            self.ui(self._fill_bind_box, list(self.interfaces))
            self.ui(self._redraw_qr)  # the address of the home page is known now
        thread = threading.Thread(target=lingua.carry(read), daemon=True)
        thread.start()
        return thread

    def _fill_bind_box(self, interfaces):
        values = [t("{address}  (all networks)", address=BIND_ALL), t("{address}  (this PC only)", address=BIND_LOCAL)]
        values += [f"{ip}  ({alias} - {network_kind(kind)})" for ip, alias, kind in interfaces]
        wanted = self._bind()
        self.bind_box["values"] = values
        self.bind_box.current(next((i for i, v in enumerate(values) if v.split(" ")[0] == wanted), 0))

    def _fill_model_box(self, models):
        self._store_profile(self.current_model)
        chosen = nomi_modelli.trova(self.cfg, self.chosen_model, [m["modelKey"] for m in models])
        wanted = chosen or self.cfg["model"]
        if cloud_dropdown_entries(self.cfg):  # the cloud models too in the dropdown, next to those of LM Studio
            known = {m["modelKey"] for m in models}
            models = [*models, *(e for e in cloud_dropdown_entries(self.cfg) if e["modelKey"] not in known)]
            models.sort(key=lambda mm: MODEL_KINDS.index(mm.get("type")) if mm.get("type") in MODEL_KINDS else len(MODEL_KINDS))
        self.models = models
        self.current_model = None
        self.model_box["values"] = [model_label(m) + ("" if model_allowed(self.cfg, m["modelKey"]) else
                                                      t("  · not allowed on the page")) for m in models]
        keys = [m["modelKey"] for m in models]
        if keys:
            self.model_box.current(keys.index(wanted) if wanted in keys else 0)
            self._on_model_selected()
        self.chosen_model = chosen  # showing one does not mean having chosen it
        self._show_allowed_count()

    def _refresh_status(self, state=None):
        running, port, addrs = state or self.ctl.server_state(self.snap["port"])
        self.ui(self._show_server_state, running, port, addrs)
        names = ", ".join(self.ctl.loaded_models()) or t("none##models")
        gpu = gpu_memory()
        vram = t(" GPU: {used} GB in use out of {total}.",
                 used=f"{gpu[1] / 1024:.1f}", total=f"{gpu[0] / 1024:.1f}") if gpu else ""
        self.ui(self.loaded_var.set, t("In memory: {names}. It is the name to use as model in the API.{gpu}",
                                       names=names, gpu=vram))
        self.ui(self._fill_lan_list, running, port, addrs, list(self.interfaces), self.ctl.lan_page.port)

    def _fill_lan_list(self, running, port, addrs, interfaces, page_port=None):
        self.lan_list.delete(0, "end")
        if not running:
            self.lan_list.insert("end", t("Server stopped: press Start or restart."))
            return
        if page_port:  # first the decisions page (encrypted), then the LM Studio APIs
            for url, alias, kind in pagina_casa.page_urls(interfaces, page_port):
                self.lan_list.insert("end", t("{url}   decisions page ({alias}, {kind})",
                                              url=url, alias=alias, kind=network_kind(kind)))
        for url, alias, kind in lan_urls(interfaces, port, addrs):
            self.lan_list.insert("end", t("{url}   LM Studio API ({alias}, {kind})",
                                          url=url, alias=alias, kind=network_kind(kind)))
        if not self.lan_list.size():
            self.lan_list.insert("end", t("Reachable only from this PC. For the home network tick the decisions page "
                                          "above."))
        self.lan_list.selection_set(0)

    # ---------- actions (worker thread)
    def _start_server(self):
        network = self._read_network()
        state = self.ctl.start_server(self.snap["port"], self.snap["bind"])
        self._sync_lan_page(state)
        network.join()
        self._refresh_status(state)

    def _sync_lan_now(self):
        state = self.ctl.server_state(self.snap["port"])
        self._sync_lan_page(state)
        self._refresh_status(state)

    def _sync_lan_page(self, state):
        """Home decisions page on when the server is running and the box is ticked, even if LM Studio listens only on
        this PC: the program talks to it, so its APIs without a password do not have to be on the network."""
        running, port, _ = state
        if running and self.cfg.get("lan_page", True):
            e2e = {**self.snap["e2e"], "serve_page": True}  # it: key
            self.ctl.start_lan_page(e2e, port, int(self.cfg.get("page_port") or pagina_casa.LAN_PAGE_PORT))
        else:
            self.ctl.stop_lan_page()
        self.ui(self._redraw_qr)

    def _stop_server(self):
        self.ctl.stop_server()
        self._refresh_status()

    def load_selected(self):
        self.chosen_model = self._selected_model()  # loading it means choosing it
        self.task(self._load_model)

    def _load_model(self):
        if not self.snap["model"]:
            self.log(t("Select a model."))
            return
        if is_cloud(self.snap["model"], self.cfg):
            self.log(t("{model} is in the cloud (API): nothing to load, it is always ready and does not use the GPU.",
                       model=self.snap['model']))
            return
        self.ctl.load_model(self.snap["model"], self.snap["settings"])
        self._refresh_status()

    def _unload_all(self):
        self.ctl.unload_all()
        self._refresh_status()

    # ---------- actions (main thread)
    def start_public(self):
        if self.ctl.tunnel and self.ctl.tunnel.poll() is None:
            self.log(t("Public access already active."))
            return
        if len(self.e2e_pass_var.get()) < 12:
            self.log(t("Warning: short encryption password. Whoever records the traffic can try to guess it offline: use "
                       "at least 12 random characters."))
        if self.task(self._start_public):
            self._set_public(None, starting=True)

    def _start_public(self):
        s = self.snap  # read here, in the worker thread, after task() has updated it
        self.ctl.start_public(s["e2e"], s["port"], s["provider"], s["ngrok_token"], s["ngrok_domain"], s["zrok_token"])

    def copy_public(self):
        if self.ctl.public_url:
            self.copy(self.ctl.public_url)

    def show_chat_page(self):
        subprocess.Popen(["explorer", "/select,", str(resource_path("decisioni.html"))])

    def open_lmstudio_app(self):
        try:
            exe = json.loads((LMS_HOME / ".internal" / "app-install-location.json").read_text(encoding="utf-8"))["path"]
        except (OSError, json.JSONDecodeError, KeyError):
            exe = str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "LM Studio" / "LM Studio.exe")
        if Path(exe).is_file():
            subprocess.Popen([exe], creationflags=subprocess.DETACHED_PROCESS)
        else:
            messagebox.showerror("HomeDecideck", t("LM Studio not found:\n{exe}", exe=exe))

    def new_e2e_password(self):
        if not messagebox.askyesno("HomeDecideck", t("Generate a new encryption password? Whoever uses the old one will "
                                                      "be disconnected.")):
            return
        self.e2e_pass_var.set(secrets.token_urlsafe(12))
        self._save_config()
        if self.ctl.proxy:  # it applies at once also with public access active
            self.ctl.proxy.e2e = E2ECrypto(self.cfg["e2e_password"], self.cfg["e2e_salt"])
        self.ctl.update_lan_page_e2e({"password": self.cfg["e2e_password"], "salt": self.cfg["e2e_salt"]})
        self._redraw_qr()
        self.log(t("New encryption password set (use 'Copy' to share it)."))

    def add_firewall_rule(self):
        # the home page, and LM Studio only if it can be reached from the network
        ports = [None if self._bind() == BIND_LOCAL else self._port(), self.ctl.lan_page.port or self.cfg.get("page_port")]
        ps = pagina_casa.firewall_command(ports)
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe",
                                                 f'-NoProfile -Command "{ps}"', None, 0)
        listed = t(" and ").join(str(p) for p in dict.fromkeys(p for p in ports if p))
        self.log(t("Firewall rule requested: ports {ports} open to the devices of the same network, on every network the PC "
                   "connects to.", ports=listed) if rc > 32 else t("Firewall rule canceled."))

    def copy(self, text, secret=False):
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.log(t("Copied to the clipboard.") if secret else t("Copied: {text}", text=text))

    def copy_lan(self):
        sel = self.lan_list.curselection()
        if sel and self.lan_list.get(sel[0]).startswith("http"):
            self.copy(self.lan_list.get(sel[0]).split(" ")[0])

    def on_close(self):
        if self.closing:
            return
        self.closing = self.ctl.closing = True
        self._save_config()
        save_all_usage()
        self.ctl.stop_lan_page()  # no new requests while closing
        reset = self.reset_var.get() and self.ctl.lms
        zrok = self.ctl.tunnel and self.ctl.tunnel_provider == "zrok"  # share perhaps just created: to be read and deleted
        if not (reset or zrok or self.ctl.zrok_share or self.ctl._zrok_pending()):
            self.ctl.stop_public()
            self.root.destroy()
            return
        limit = threading.Timer(CLOSE_MAX, chiusura.esci, (0, LAST_STEPS))  # lms stuck: no waiting forever
        limit.daemon = True
        limit.start()
        self.root.title(t("HomeDecideck - closing..."))
        self.root.config(cursor="watch")
        port = self.cfg["port"]

        def cleanup_and_quit():
            try:
                self.ctl.stop_public(wait=True)  # also deletes the zrok share before leaving
                self.ctl.cleanup_zrok()          # and those whose deletion was still in progress
                if reset:
                    self.busy.acquire(timeout=8)  # waits for a possible lms operation in progress
                    self.ctl.reset_lan(port)
            except Exception as exc:  # noqa: BLE001 - the window must close anyway
                self.log(t("ERROR while closing: {exc}", exc=exc))
            finally:
                self.ui(self.root.destroy)  # then main() ends the process
                time.sleep(CLOSE_FORCED)
                chiusura.esci(0, LAST_STEPS)  # the window did not answer: leaving all the same
        threading.Thread(target=lingua.carry(cleanup_and_quit), daemon=True).start()


CLOSE_FORCED = 4  # seconds: cleaning done, if the window does not close on its own
CLOSE_MAX = 30    # seconds: the whole closing, even if LM Studio does not answer
LAST_STEPS = (save_all_usage, browser_chrome.POOL._alla_fine)  # Chrome has a temporary profile to remove


# ---------------------------------------------------------------- terminal
def language_option(argv):
    """The value of --language, read before the other options: their help is already in that language."""
    p = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    p.add_argument("--language", choices=lingua.LANGUAGES)
    try:
        return p.parse_known_args(argv)[0].language
    except argparse.ArgumentError:
        return None  # said by the full parser


def one_of(words):
    """argparse options for a choice whose values are Italian ({value: English word}): both words are accepted, the help and
    the errors show those of the program's language."""
    shown = list(words if lingua.language() == "it" else words.values())

    def read(given):
        for value, word in words.items():
            if given in (value, word):
                return value
        raise argparse.ArgumentTypeError(f"invalid choice: {given!r} (choose from {', '.join(shown)})")
    return {"type": read, "metavar": "{" + ",".join(shown) + "}"}


def run_cli(argv):
    wanted = language_option(argv)
    cfg, first = start_config()
    if wanted:  # also for the help and for the messages of this run
        cfg["language"] = lingua.set_language(wanted)
    if cfg.get("_problema"):
        print(cfg["_problema"], flush=True)
    if first:
        cfg["bind"] = BIND_LOCAL  # as in the window: LM Studio has no password
    for key, gone in (cfg.pop("_auto_cleared", None) or {}).items():
        print(t("Settings now automatic: removed the values written before for {model} ({values}).", model=key, values=gone))
    p = argparse.ArgumentParser(prog="LMStudioNet", description=t("HomeDecideck from the terminal (without arguments the "
                                                                  "window opens)."))
    p.add_argument("--language", choices=lingua.LANGUAGES, help=t(
        "language of the program and of the page, saved in config.json (now {language})", language=lingua.language()))
    p.add_argument("--list", action="store_true", help=t("lists the downloaded models with their defaults and exits"))
    p.add_argument("--status", action="store_true", help=t("shows server state, loaded models and addresses, and exits"))
    p.add_argument("--model", help=t("model key to load (see --list); uses the profile saved for that model"))
    p.add_argument("--context", help=t("context length in tokens"))
    p.add_argument("--gpu", help=t("GPU offload: auto, max, off or a number 0-1"))
    p.add_argument("--parallel", help=t("parallel requests"))
    p.add_argument("--ttl", help=t("unloads the model after N seconds of inactivity"))
    p.add_argument("--flash-attention", **one_of({"si": "yes", "no": "no"}), help=t("flash attention (advanced option*)"))
    p.add_argument("--kv-gpu", **one_of({"si": "yes", "no": "no"}), help=t("KV cache in the GPU memory (advanced option*)"))
    p.add_argument("--eval-batch", help=t("evaluation batch in tokens (advanced option*)"))
    p.add_argument("--physical-batch", help=t("physical batch in tokens (advanced option*). *Advanced options load the "
                                              "model with LM Studio's API, which does not accept --gpu and --ttl"))
    p.add_argument("--port", type=int, default=cfg["port"], help=t("server port (now {port})", port=cfg['port']))
    p.add_argument("--bind", default=cfg["bind"], help=t("0.0.0.0 = LAN, 127.0.0.1 = this PC only, or an IP (now "
                                                         "{address})", address=cfg['bind']))
    p.add_argument("--no-server", action="store_true", help=t("do not start/restart the server"))
    p.add_argument("--public", action="store_true", help=t("exposes it on the Internet until you press Ctrl+C"))
    p.add_argument("--tunnel", choices=TUNNEL_PROVIDERS, default=cfg["tunnel_provider"],
                   help=t("service for --public (now {service})", service=cfg['tunnel_provider']))
    p.add_argument("--ngrok-token", help=t("ngrok authtoken (empty = the one already configured in ngrok)"))
    p.add_argument("--ngrok-domain", help=t("fixed ngrok domain, e.g. name.ngrok-free.app"))
    p.add_argument("--zrok-token", help=t("zrok account token (only needed the first time, for 'zrok2 enable')"))
    p.add_argument("--e2e-password", help=t("encryption password of public access (always encrypted)"))
    p.add_argument("--python-password", **one_of({"imposta": "set", "togli": "remove"}), help=t(
        "chooses (asks for it without showing it) or removes the password to write the Python functions from the page, and "
        "exits; without a password they are written only on the PC"))
    p.add_argument("--page", action=argparse.BooleanOptionalAction, default=None,
                   help=t("serve decisioni.html from the tunnel (--no-page: only the file saved on the device)"))
    p.add_argument("--reset", action="store_true", help=t("removes LAN access (server on 127.0.0.1) and exits"))
    p.add_argument("--keep-lan", action="store_true", help=t("with --public: on closing (Ctrl+C) keeps LAN access"))
    p.add_argument("--multi", action=argparse.BooleanOptionalAction, default=None,
                   help=t("several models together if the GPU memory is enough (--no-multi: one at a time)"))
    p.add_argument("--http-local", action=argparse.BooleanOptionalAction, default=None,
                   help=t("the HTTP blocks of flows can call this PC and the home network"))
    p.add_argument("--webcam", action=argparse.BooleanOptionalAction, default=None,
                   help=t("the Video block of flows can turn on the webcam of this PC"))
    p.add_argument("--engine", choices=decision_engines(cfg), help=t("engine of the modules with no chosen model (now "
                                                                     "{engine}); the inception/... models always go to "
                                                                     "Inception",
                                                                     engine=cfg.get('decision_engine') or 'lmstudio'))
    p.add_argument("--inception-key", help=t("Inception API key (platform.inceptionlabs.ai), saved in config.json"))
    p.add_argument("--inception-model", help=t("Inception decision model (now {model})", model=cfg.get('inception_model')))
    p.add_argument("--inception-credit", type=int, help=t("Inception credit in tokens, to compute how much is left"))
    p.add_argument("--inception-parallel", type=int, help=t("parallel requests suggested for Inception (1-{max})",
                                                            max=INCEPTION_PARALLEL_MAX))
    p.add_argument("--usage", action="store_true", help=t("shows the tokens used with Inception and how much is left, and "
                                                          "the usage of today and of the month, and exits"))
    p.add_argument("--plan", metavar=t("FLOW"), help=t("for a saved flow: GPU memory of the models it uses, whether they "
                                                      "fit together and how many rows it can run together, and exits"))
    p.add_argument("--allow", metavar=t("MODELS"), help=t("models the page and the API can use, comma-separated (e.g. "
                                                        "d1-3b,qwen3-1.7b,inception/mercury-decide); --allow all allows "
                                                        "them all"))
    a = p.parse_args(argv)
    if cfg.get("_problema") and not (a.list or a.status or a.usage or a.plan or a.reset):
        return 2  # the rest changes or uses settings that were not read

    if a.allow is not None:
        names = [n.strip() for n in a.allow.split(",") if n.strip()]
        cfg["allowed_models"] = None if names in (["all"], ["tutti"]) else names  # it: accepted in both languages
        print(t("Allowed on the page and in the API: {which}",
                which=t("all##models") if cfg["allowed_models"] is None else ", ".join(names) or t("none##models")))
    if a.python_password:
        return python_password.da_terminale(a.python_password, cfg, python_password.verificata(
            CONFIG_FILE, lambda segnala: save_config(cfg, segnala)))
    for arg, field in (("engine", "decision_engine"), ("inception_key", "inception_api_key"),
                       ("inception_model", "inception_model"), ("inception_credit", "inception_credit"),
                       ("inception_parallel", "inception_parallel")):
        value = getattr(a, arg)
        if value is not None:
            cfg[field] = value.strip() if isinstance(value, str) else max(value, 0)
    if any(v is not None for v in (a.language, a.allow, a.engine, a.inception_key, a.inception_model,
                                   a.inception_credit, a.inception_parallel)):
        save_config(cfg, print)  # at once: --list, --plan and --reset leave before
    if a.usage:
        s = INCEPTION_USAGE.summary(cfg)
        print(t("Inception ({model}, key {key}, default engine {engine})", model=s["model"], engine=s["engine"],
                key=t("present##key") if s["configured"] else t("MISSING##key")))
        print(t("Used: {total} tokens ({input} input, {output} output), requests: {requests}, since {since}",
                total=format_tokens(s["used_tokens"]), input=format_tokens(s["input_tokens"]),
                output=format_tokens(s["output_tokens"]), requests=format_tokens(s["requests"]), since=s["since"]))
        print(t("Today: {tokens} tokens, requests: {requests}", requests=format_tokens(s["day_requests"]),
                tokens=format_tokens(s["day_input_tokens"] + s["day_output_tokens"])))
        print(t("Left: {what}", what=t("credit used up (error 402)") if s["exhausted"] else
                t("credit not set (--inception-credit)") if s["remaining_tokens"] is None else
                t("{left} of {credit} tokens", left=format_tokens(s["remaining_tokens"]),
                  credit=format_tokens(s["credit_tokens"]))))
        c = CONTATORE.summary(cfg)
        print(t("Usage today: {text}", text=scheda_consumi.period_text(c["today"]).replace("\n", "; ")))
        print(t("Usage this month: {text}", text=scheda_consumi.period_text(c["month"]).replace("\n", "; ")))
        for name, row in c["month"]["models"].items():
            print("  " + t("{model}: requests {requests}, tokens {tokens} ({source})", model=name,
                           requests=format_tokens(row["requests"]), tokens=format_tokens(row["tokens"]),
                           source=scheda_consumi.source_text(row["source"])))
        save_config(cfg, print)
        return 0

    ctl = Controller(log=lambda msg: print(msg, flush=True), get_config=lambda: cfg)
    CONTATORE.ensure_started(cfg)
    ctl.on_profile = lambda key, profile: save_config(cfg, print)  # settings changed from the page
    ctl.on_config = lambda: save_config(cfg, print)
    if not ctl.lms:
        print(t("'lms' CLI not found: open LM Studio at least once."))
        return 1
    models = ctl.list_models(MODEL_KINDS)
    if a.plan:
        flow = FlowStore().get(a.plan)
        if not flow:
            print(t("Flow '{name}' not found among the saved ones.", name=a.plan))
            return 2
        store, titles = TemplateStore(), _titles(flow, {}, shown=True)
        entries = [(n.get("model") or (store.get(n.get("template")) or {}).get("model") or "", "decision", titles[n["id"]])
                   if n["type"] == "module" else (n.get("model") or "", "llm", titles[n["id"]])
                   for n in flow["nodes"] if n["type"] in ("module", "llm")]
        report = ctl.plan(entries)
        print(t("Flow {name}:", name=a.plan))
        for r in report["models"]:
            source = r["memory_source"]
            source = {"misurata": t("measured##memory"), "stima": t("estimate##memory")}.get(source, source)  # it: stored
            memory = f"{r['memory_mib'] / 1024:.1f} GB ({source})" if r["memory_mib"] else source or "?"
            print("  " + t("{model} [{kind}] used by {blocks}: {memory}, {parallel} parallel, rows together {rows}",
                           model=r["id"], kind=t(KIND_LABEL[r["kind"]]), blocks=", ".join(r["uses"]), memory=memory,
                           parallel=r["slots"] or "?", rows=r["max_rows"] or "?"))
        for note in report["notes"]:
            print("  " + note)
        if report["max_rows"]:
            print("  " + t("CSV rows together at most: {n} (limit: {what})", n=report["max_rows"],
                           what=report["bottleneck"]))
        return 0
    if a.list:
        for m in models:
            saved = cfg["model_settings"].get(m["modelKey"], {})
            auto = ctl.auto_settings(m["modelKey"])
            print(model_label(m))
            print("    " + t("max context {context} | automatic: {values} | written by hand: {written}",
                             context=m.get("maxContextLength", "?"), written={k: setting_shown(v) for k, v in saved.items()} or "-",
                             values=", ".join(f"{t(SETTING_NAMES[k])} {v}" for k, v in auto.items())))
        return 0

    if a.reset:
        ctl.reset_lan(a.port)
        running, port, addrs = ctl.server_state(a.port)
        print(t("Server: {state}", state=t("RUNNING##server") if running else t("stopped##server")) + (
            t(" (listens on {addresses})", addresses=", ".join(sorted(addrs)) or "?") if running else ""))
        return 0
    if not (a.status or a.no_server):
        running, port, addrs = ctl.server_state(a.port)
        same_bind = BIND_ALL in addrs if a.bind == BIND_ALL else bool(addrs) and addrs <= {a.bind}
        if not running or port != a.port or not same_bind:  # already on like this: a restart would stop those using it
            ctl.start_server(a.port, a.bind)
        cfg.update(port=a.port, bind=a.bind)
    cfg["tunnel_provider"] = a.tunnel
    if a.ngrok_token is not None:
        cfg["ngrok_authtoken"] = a.ngrok_token.strip()
    if a.ngrok_domain is not None:
        cfg["ngrok_domain"] = a.ngrok_domain.strip()
    if a.zrok_token is not None:
        cfg["zrok_token"] = a.zrok_token.strip()
    if a.e2e_password:
        cfg["e2e_password"] = a.e2e_password
    if a.page is not None:
        cfg["e2e_serve_page"] = a.page  # it: config key
    if a.multi is not None:
        cfg["multi_model"] = a.multi
    if a.http_local is not None:
        cfg["http_local"] = a.http_local
    if a.webcam is not None:
        cfg["webcam"] = a.webcam
    if a.model and not a.status:
        a.model = ctl.nome_attuale(a.model)
        if a.model not in {m["modelKey"] for m in models}:
            print(t("Model '{model}' not found. Use --list to see the model keys.", model=a.model))
            return 2
        profile = dict(cfg["model_settings"].get(a.model, {}))
        profile.update({k: str(getattr(a, k)) for k in SETTING_KEYS + ADVANCED_KEYS if getattr(a, k) is not None})
        profile = {k: v for k, v in profile.items() if v}
        if profile:
            cfg["model_settings"][a.model] = profile
        kind = next((m.get("type") for m in models if m["modelKey"] == a.model), "decision")
        cfg[DEFAULT_MODEL_KEY.get(kind, "model")] = a.model  # default of its kind: decision model or LLM
        save_config(cfg, print)
        if not ctl.load_model(a.model, profile):
            return 1
    save_config(cfg, print)

    running, port, addrs = ctl.server_state(a.port)
    print("\n" + t("Server: {state}", state=t("RUNNING##server") if running else t("stopped##server")) + (
        t(" (port {port}, listens on {addresses})", port=port, addresses=", ".join(sorted(addrs)) or "?")
        if running else ""))
    print(t("Loaded: {names}", names=", ".join(ctl.loaded_models()) or t("none##models")))
    gpu = gpu_memory()
    if gpu:
        print(t("GPU: {used} GB in use out of {total} ({free} free)",
                used=f"{gpu[1] / 1024:.1f}", total=f"{gpu[0] / 1024:.1f}", free=f"{gpu[2] / 1024:.1f}"))
    interfaces = get_ipv4_interfaces() if running and not addrs <= {BIND_LOCAL} else []  # PowerShell: ~2 s
    urls = lan_urls(interfaces, port, addrs)
    for url, alias, kind in urls:
        print(f"LAN: {url}   ({alias} - {network_kind(kind)})")
    if running and not urls:
        print(t("LAN: not exposed (use --bind 0.0.0.0)"))

    if a.public and not a.status:
        e2e = {"password": cfg["e2e_password"], "salt": cfg["e2e_salt"], "serve_page": cfg["e2e_serve_page"]}  # it: keys
        try:
            ctl.start_public(e2e, port, a.tunnel, cfg["ngrok_authtoken"], cfg["ngrok_domain"], cfg["zrok_token"])
            if ctl.tunnel is None:
                print(t("Public access not started (the reason is above)."))
                return 1
            if cfg.get("lan_page", True):  # the home page too, as long as this stays open
                page = ctl.start_lan_page(e2e, port, int(cfg.get("page_port") or pagina_casa.LAN_PAGE_PORT))
                for url, alias, kind in pagina_casa.page_urls(interfaces or get_ipv4_interfaces(), page) if page else []:
                    print(t("Home page: {url}   ({alias} - {kind})", url=url, alias=alias, kind=network_kind(kind)))
            print(t("Encryption password: {password}", password=cfg['e2e_password']))
            print(t("Public access active. Ctrl+C to close."), flush=True)
            while ctl.tunnel is not None and ctl.tunnel.poll() is None:
                time.sleep(1)
            print(t("The tunnel closed on its own."))
            return 1
        except KeyboardInterrupt:
            print(t("Closing..."))
        finally:
            ctl.closing = True
            ctl.stop_lan_page()
            ctl.stop_public(wait=True)
            save_all_usage()
            if not a.keep_lan:
                ctl.reset_lan(port)
    return 0


def main():
    if not getattr(sys, "frozen", False):
        import build_page
        language_first()
        build_page.aggiorna()  # decisioni.html is not in the repository: put together from its pieces at the first start
    if len(sys.argv) > 1:
        # started as .exe without a console (or with pythonw): it writes in the terminal it was launched from
        if sys.stdout is None and ctypes.windll.kernel32.AttachConsole(-1):
            sys.stdout = sys.stderr = open("CONOUT$", "w", encoding="utf-8", buffering=1)
        elif sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # output redirected to a file: correct accents
        chiusura.esci(run_cli(sys.argv[1:]), LAST_STEPS[1:])  # --public with a flow running: it does not wait for it
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per monitor (design §5.4); below that, a silent fallback
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()
    chiusura.esci(0, LAST_STEPS)


if __name__ == "__main__":
    main()
