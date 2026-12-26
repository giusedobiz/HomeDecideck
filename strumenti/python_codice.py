"""Writing the functions of the Python block FROM THE PAGE (remotely), only after approval with a password: the page opens
a dialog, the password travels encrypted like everything else and is checked by the PC (never by the page). It is not a
block: the program uses it for the endpoints /lmsnet/python/*.

Security (whoever unlocks it can run any code on the PC):
    - no default password: until the person who uses the PC chooses one (python_password.py) editing from the page is off;
      in the config "python_password_hash" holds only its fingerprint (PBKDF2-SHA256, 600,000 rounds, with a salt);
    - after TENTATIVI_MAX wrong passwords in a row everything is locked for BLOCCO_S seconds (for everyone);
    - the right password gives a token valid for GETTONE_S seconds (unlocked for a while, then it is asked again); when the
      password is changed or removed, the tokens already given are no longer valid;
    - a file is saved only if it has a simple name, is not too large and Python can read it (ast); the previous version
      stays in funzioni/.versioni; deleting moves the file there.

    Approvazione(fingerprint).attiva() -> is there a password?
    .sblocca(password) -> token | ValueError (off, wrong, locked)
    .valido(token) -> bool
    leggi(folder, file) -> code;  salva(folder, file, code) -> {"funzioni": [...]};  elimina(folder, file)"""
import ast
import base64
import hashlib
import hmac
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

from lingua import N_, t

from . import python_funzioni

__all__ = ["SENZA_PASSWORD", "TENTATIVI_MAX", "BLOCCO_S", "GETTONE_S", "Approvazione", "impronta_di", "leggi",  # it: names
           "salva", "elimina"]  # it: names

SENZA_PASSWORD = N_("Python: editing from the page is off until a password is chosen on the PC (HomeDecideck, Models tab > "
                    "Allowed on the page > Password to edit them from the page)")
TENTATIVI_MAX = 5          # wrong passwords in a row before the lock
BLOCCO_S = 900             # locked for 15 minutes
GETTONE_S = 900            # unlocked for 15 minutes after the right password
CODICE_MAX = 200_000       # characters of a file
NOME_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
VERSIONI = ".versioni"


def impronta_di(password, sale=None, giri=600_000):
    """The fingerprint in the format pbkdf2_sha256$rounds$salt$hash (to change the password in the config)."""
    sale = sale or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", str(password).encode(), sale, giri)
    return f"pbkdf2_sha256${giri}${base64.b64encode(sale).decode()}${base64.b64encode(h).decode()}"


def _parti(impronta):
    """(rounds, salt, hash) of a fingerprint that can be read, otherwise None: an empty or broken one counts as none."""
    try:
        schema, giri, sale, atteso = impronta.split("$")
        parti = int(giri), base64.b64decode(sale), base64.b64decode(atteso)
    except (ValueError, TypeError, AttributeError):
        return None
    return parti if schema == "pbkdf2_sha256" and parti[0] > 0 and parti[1] and len(parti[2]) == 32 else None


def _verifica(password, impronta):
    parti = _parti(impronta)
    return bool(parti) and hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", str(password).encode(), parti[1], parti[0]),
                                               parti[2])


class Approvazione:
    def __init__(self, impronta="", orologio=time.monotonic, log=lambda t: None):
        self.impronta = impronta if callable(impronta) else (lambda: impronta)
        self.orologio, self.log = orologio, log
        self._lock = threading.Lock()
        self._sbagliate, self._bloccato_fino, self._gettoni = 0, 0.0, {}  # token -> (expiry, fingerprint of that time)

    def attiva(self):
        return _parti(self.impronta()) is not None

    def sblocca(self, password):
        """A token if the password is right; otherwise ValueError (no password, wrong, too many attempts)."""
        with self._lock:
            impronta = self.impronta()
            if _parti(impronta) is None:
                raise ValueError(t(SENZA_PASSWORD))
            adesso = self.orologio()
            if adesso < self._bloccato_fino:
                minuti = max(1, round((self._bloccato_fino - adesso) / 60))
                raise ValueError(t("Python: too many wrong passwords, try again in {n} minutes", n=minuti))
            if not _verifica(password, impronta):
                self._sbagliate += 1
                rimaste = TENTATIVI_MAX - self._sbagliate
                if rimaste <= 0:
                    self._sbagliate, self._bloccato_fino = 0, adesso + BLOCCO_S
                    self.log(t("[public] Python functions: too many wrong passwords, locked for 15 minutes"))
                    raise ValueError(t("Python: wrong password; too many attempts, locked for 15 minutes"))
                self.log(t("[public] Python functions: wrong password ({n} attempts left)", n=rimaste))
                raise ValueError(t("Python: wrong password ({n} attempts left)", n=rimaste))
            self._sbagliate = 0
            self._gettoni = {g: v for g, v in self._gettoni.items() if v[0] > adesso}
            gettone = secrets.token_urlsafe(32)
            self._gettoni[gettone] = adesso + GETTONE_S, impronta
            self.log(t("[public] Python functions: editing unlocked from the page (15 minutes)"))
            return gettone

    def valido(self, gettone):
        with self._lock:
            scade, impronta = self._gettoni.get(str(gettone or ""), (0, None))
            return scade > self.orologio() and impronta == self.impronta()

    def chiudi(self, gettone):
        with self._lock:
            self._gettoni.pop(str(gettone or ""), None)


def _file(cartella, file):
    nome = str(file or "").strip().removesuffix(".py")
    if not NOME_RE.match(nome):
        raise ValueError(t("Python: the file name is in lower case, letters, numbers and _ (e.g. prezzi), without .py"))
    return Path(cartella) / f"{nome}.py"


def leggi(cartella, file):
    p = _file(cartella, file)
    if not p.is_file():
        raise ValueError(t("Python: the file {file} is not there", file=p.name))
    return p.read_text(encoding="utf-8-sig")


def _da_parte(p):
    """The previous version into .versioni (with date and time), if there is one."""
    if p.is_file():
        dove = p.parent / VERSIONI
        dove.mkdir(exist_ok=True)
        t = time.time()
        base = f"{p.stem}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(t))}-{int(t * 1000) % 1000:03d}"
        copia, n = dove / f"{base}.py", 1
        while copia.exists():  # two saves in the same millisecond: no copy is overwritten
            copia, n = dove / f"{base}-{n}.py", n + 1
        shutil.copy2(p, copia)


def salva(cartella, file, codice):
    """Saves the file after the checks; the functions inside it (as the block sees them)."""
    p = _file(cartella, file)
    codice = str(codice or "").replace("\r\n", "\n")
    if len(codice) > CODICE_MAX:
        raise ValueError(t("Python: the file is too large (at most 200,000 characters)"))
    try:
        ast.parse(codice, filename=p.name)
    except SyntaxError as exc:
        raise ValueError(t("Python: {file} cannot be read (line {line}: {error})", file=p.name, line=exc.lineno,
                           error=exc.msg)) from None
    Path(cartella).mkdir(parents=True, exist_ok=True)
    _da_parte(p)
    nuovo = p.with_suffix(".py.nuovo")
    nuovo.write_text(codice, encoding="utf-8")
    nuovo.replace(p)
    funzioni = python_funzioni.leggi(p)
    return {"file": p.stem, "funzioni": [f.per_pagina() for f in funzioni.values()]}


def elimina(cartella, file):
    """Removes the file (moves it into .versioni)."""
    p = _file(cartella, file)
    if not p.is_file():
        raise ValueError(t("Python: the file {file} is not there", file=p.name))
    _da_parte(p)
    p.unlink()
    return {"file": p.stem}
