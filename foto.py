"""The photos saved on the PC for the flows (assets/foto next to the program): the page uploads them for a run and, if wanted,
saves them here to use them again (chosen from the list or read by name from a block: foto/<name>). If it is not saved a photo
is only valid for that run and stays nowhere.

    elenco() -> [{"nome", "byte", "quando"}]       the most recent first
    salva(name, data_url) -> {"nome", "byte"}      clean name (letters, digits, _ and -), extension from the real format;
                                                   a name already used becomes name_2...
    leggi(name) -> data URL                        to put it back in a run
    elimina(name) -> True | False
Only real images (Pillow opens them), at most BYTE_MAX; never outside the folder."""
import base64
import io
import os
import re
import threading
import time
from pathlib import Path

from lingua import t

__all__ = ["BYTE_MAX", "FOTO_MAX", "ESTENSIONI", "Foto"]  # it: names in this file

BYTE_MAX = 20 * 1024 * 1024
FOTO_MAX = 500
ESTENSIONI = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif", "BMP": ".bmp", "TIFF": ".tif"}
_TIPI = {".jpg": "jpeg", ".png": "png", ".webp": "webp", ".gif": "gif", ".bmp": "bmp", ".tif": "tiff"}
_NOME_RE = re.compile(r"[A-Za-z0-9_-]{1,60}\Z")


def _pulisci(nome):
    base = re.sub(r"\.[A-Za-z0-9]{1,5}\Z", "", str(nome or "").strip())
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", base).strip("_")[:60]
    return base or "foto"  # it: file name


class Foto:
    def __init__(self, cartella):
        self.cartella = cartella if callable(cartella) else (lambda: cartella)
        self.lock = threading.Lock()

    def _dir(self):
        return Path(self.cartella())

    def _file(self, nome):
        """The file of a saved photo (with or without extension); ValueError if the name is not valid or it is not there."""
        nome = str(nome or "").strip()
        base = re.sub(r"\.[A-Za-z0-9]{1,5}\Z", "", nome)
        if not _NOME_RE.match(base):
            raise ValueError(t("photo name not valid (letters, numbers, _ and -)"))
        for p in sorted(self._dir().glob(base + ".*")):
            if p.suffix.lower() in _TIPI and p.stem == base:
                return p
        raise ValueError(t('the photo "{name}" is not among the saved ones', name=nome))

    def elenco(self):
        d = self._dir()
        if not d.is_dir():
            return []
        foto = []
        with os.scandir(d) as voci:  # size and date arrive with the list: no reading for each file
            for v in voci:
                try:
                    if os.path.splitext(v.name)[1].lower() in _TIPI and v.is_file():
                        foto.append((v.stat().st_mtime, v.stat().st_size, v.name))
                except OSError:
                    continue  # deleted at this very moment
        return [{"nome": nome, "byte": byte,
                 "quando": time.strftime("%Y-%m-%d %H:%M", time.localtime(quando))}  # it: result key
                for quando, byte, nome in sorted(foto, key=lambda f: f[0], reverse=True)]

    def salva(self, nome, data_url):
        m = re.match(r"data:image/[a-zA-Z0-9.+-]+;base64,(.*)\Z", str(data_url or ""), re.S)
        if not m:
            raise ValueError(t("the photo must be an image (data:image/...;base64,...)"))
        try:
            dati = base64.b64decode(m.group(1))
        except ValueError:
            raise ValueError(t("the photo is not valid base64")) from None
        if len(dati) > BYTE_MAX:
            raise ValueError(t("the photo is larger than {n} MB", n=BYTE_MAX // (1024 * 1024)))
        from PIL import Image
        try:
            with Image.open(io.BytesIO(dati)) as im:
                formato = im.format
                im.verify()
        except Exception:  # Pillow raises different errors for each damaged format
            raise ValueError(t("not a readable image (JPEG, PNG, WebP...)")) from None
        estensione = ESTENSIONI.get(formato)
        if not estensione:
            raise ValueError(t("format {name} not allowed ({formats})", name=formato, formats=", ".join(ESTENSIONI)))
        with self.lock:
            d = self._dir()
            d.mkdir(parents=True, exist_ok=True)
            if len(self.elenco()) >= FOTO_MAX:
                raise ValueError(t("at most {n} saved photos: delete some", n=FOTO_MAX))
            base, i = _pulisci(nome), 2
            scelto, usati = base, {p.stem.casefold() for p in d.iterdir()}  # for Windows Gatto and gatto are the same file
            while scelto.casefold() in usati:
                coda = f"_{i}"
                scelto, i = base[:60 - len(coda)] + coda, i + 1
            p = d / (scelto + estensione)
            p.write_bytes(dati)
        return {"nome": p.name, "byte": len(dati)}

    def leggi(self, nome):
        p = self._file(nome)
        return f"data:image/{_TIPI[p.suffix.lower()]};base64," + base64.b64encode(p.read_bytes()).decode()

    def elimina(self, nome):
        try:
            p = self._file(nome)
        except ValueError:
            return False
        with self.lock:
            p.unlink(missing_ok=True)
        return True
