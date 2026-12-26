"""JSON files of the program (config, modules, flows...): read and written without ever losing them.

    leggi(path) -> object              FileNotFoundError if it is not there, FileRovinato if it is not valid JSON, OSError if
                                       another program still holds it after PROVE attempts
    scrivi(path, dati)                 all or nothing: a temporary file with its own name, really on disk (fsync), then
                                       renamed. Also with two processes together: the last one wins, never a mixed file
    metti_da_parte(path) -> Path       COPY of the damaged file in <name>.bad-<when>; the original stays where it is. An
                                       identical copy is used again: restarting the program does not make one per start
Never trust "it cannot be read = it is not there": starting again from the empty values would delete, at the first save, what
one comma too many only made unreadable. No dependency on the program."""
import json
import os
import secrets
import time
from pathlib import Path

from lingua import t

__all__ = ["PROVE", "ATTESA_S", "FileRovinato", "leggi", "scrivi", "metti_da_parte"]  # it: function names

PROVE, ATTESA_S = 12, 0.05  # an antivirus, a backup or the other process hold the file for a few thousandths of a second


class FileRovinato(ValueError):
    """The file is there but is not valid JSON: .path and .motivo (where the reading stopped)."""

    def __init__(self, path, motivo):
        self.path, self.motivo = Path(path), str(motivo)
        super().__init__(t("{file} is not a valid JSON file: {reason}", file=self.path.name, reason=self.motivo))


def _riprova(azione):
    """azione(), repeated if the file is busy. FileNotFoundError comes out at once: there is nothing to wait for."""
    for tentativo in range(PROVE):
        try:
            return azione()
        except FileNotFoundError:
            raise
        except OSError:
            if tentativo == PROVE - 1:
                raise
            time.sleep(ATTESA_S)


def leggi(path):
    path = Path(path)
    grezzo = _riprova(path.read_bytes)
    try:
        return json.loads(grezzo.decode("utf-8-sig"))  # -sig: Notepad can add a BOM at the start
    except UnicodeDecodeError as exc:
        riga = grezzo[:exc.start].count(b"\n") + 1
        raise FileRovinato(path, t("line {line}, characters that are not UTF-8 (save it as UTF-8, not ANSI)",
                                   line=riga)) from None
    except json.JSONDecodeError as exc:
        motivo = t("it is empty") if not grezzo.strip() else t("line {line}, column {column} ({error})",
                                                               line=exc.lineno, column=exc.colno, error=exc.msg)
        raise FileRovinato(path, motivo) from None
    except RecursionError:
        raise FileRovinato(path, t("too many brackets one inside the other")) from None


def _scrivi_byte(path, dati):
    tmp = path.with_name(f"{path.name}.{os.getpid()}-{secrets.token_hex(4)}.tmp")  # its own: two writes do not mix
    try:
        with open(tmp, "xb") as fh:
            fh.write(dati)
            fh.flush()
            os.fsync(fh.fileno())
        _riprova(lambda: os.replace(tmp, path))  # on Windows it fails while someone is reading the file
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def scrivi(path, dati, indent=2, ensure_ascii=True):
    path = Path(path)
    testo = json.dumps(dati, indent=indent, ensure_ascii=ensure_ascii)  # first: bad data leaves the file alone
    path.parent.mkdir(parents=True, exist_ok=True)
    _scrivi_byte(path, testo.encode("utf-8"))


def metti_da_parte(path):
    path = Path(path)
    dati = _riprova(path.read_bytes)
    for copia in path.parent.glob(f"{path.name}.bad-*"):
        try:
            if copia.stat().st_size == len(dati) and copia.read_bytes() == dati:
                return copia
        except OSError:
            continue
    base = f"{path.name}.bad-{int(time.time())}"
    copia, n = path.with_name(base), 2
    while copia.exists():
        copia, n = path.with_name(f"{base}-{n}"), n + 1
    _scrivi_byte(copia, dati)
    return copia
