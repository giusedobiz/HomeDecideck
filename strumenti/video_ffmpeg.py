"""Manager of ffmpeg: looks for it on the PC and, if it is missing, downloads it at the first use next to the program
(ffmpeg.exe in APP_DIR, outside the exe, like cloudflared.exe and ngrok.exe). Static Windows build
by Gyan (linked from ffmpeg.org), fixed version with the SHA-256 checked before use."""
import hashlib
import io
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

from lingua import request, t

VERSIONE = "9.0.2"
URL = f"https://github.com/GyanD/codexffmpeg/releases/download/{VERSIONE}/ffmpeg-{VERSIONE}-essentials_build.zip"
SHA256 = "60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba"


def cartella_programma():
    """Folder of the program (next to the exe if frozen, otherwise the root of the source)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def percorso_noto():
    """Where the downloaded ffmpeg.exe ends up: next to the program, outside the exe."""
    return cartella_programma() / "ffmpeg.exe"


def trova():
    """ffmpeg in the PATH, next to the program or in the standard folders; None if it is not there."""
    candidati = [shutil.which("ffmpeg"), percorso_noto(),
                 Path(os.environ.get("ProgramFiles", "")) / "ffmpeg" / "bin" / "ffmpeg.exe",
                 Path(os.environ.get("ProgramFiles(x86)", "")) / "ffmpeg" / "bin" / "ffmpeg.exe"]
    for c in candidati:
        if c and Path(c).is_file():
            return str(c)
    return None


def _membro_ffmpeg(nomi):
    """The bin/ffmpeg.exe member in the Gyan zip (pure: the prefix of the folder can vary)."""
    for nome in nomi:
        if nome.replace("\\", "/").endswith("/bin/ffmpeg.exe") or nome == "ffmpeg.exe":
            return nome
    return None


def scarica(log=None):
    """Downloads the fixed zip, checks the SHA-256 and extracts ffmpeg.exe next to the program."""
    log = log or (lambda messaggio: None)
    with request(None):  # the log is the owner's: the program's language
        log(t("ffmpeg not found: downloading version {version} from github.com (Gyan)...", version=VERSIONE))
    with urllib.request.urlopen(URL, timeout=300) as resp:
        dati = resp.read()
    if hashlib.sha256(dati).hexdigest() != SHA256:
        raise ValueError(t("Video: the checksum of ffmpeg is not valid, download discarded"))
    with zipfile.ZipFile(io.BytesIO(dati)) as zf:
        membro = _membro_ffmpeg(zf.namelist())
        if not membro:
            raise ValueError(t("Video: ffmpeg.exe not found in the downloaded zip"))
        contenuto = zf.read(membro)
    destinazione = percorso_noto()
    provvisorio = destinazione.with_suffix(".part")
    provvisorio.write_bytes(contenuto)
    os.replace(provvisorio, destinazione)
    with request(None):
        log(t("ffmpeg {version} downloaded and checked in {path}.", version=VERSIONE, path=destinazione))
    return str(destinazione)


def assicura(log=None):
    """Path of ffmpeg: the one that was found, otherwise it downloads it (at the first use)."""
    return trova() or scarica(log)
