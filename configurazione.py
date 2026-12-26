"""config.json without ever losing it, also with window and terminal open together (or while it is edited by hand).

    apri(path) -> (dati, note)         the content of the file (empty if missing or unreadable) and the notes for collega
    collega(cfg, note)                 when the configuration is complete (with the defaults): from here on it is known what
                                       changes. File not read: nothing allowed on the page, no invented password
    salva(path, cfg, log) -> bool      writes only the fields changed by this process; True = it took new ones from ADOTTA
    controlla(path, cfg, log) -> bool  has the file changed? takes the ADOTTA fields and reports the others; does not write

Damaged file (one comma too many, saved in ANSI, cut in half): it used to become "no configuration" and the first save
deleted API keys, password and limits, with every model allowed. Now it is not touched: a copy .bad-… stays, the program
says so and stays closed (CHIUSA) until it is corrected. Damaged while the program is open: the configuration in memory is
good and stays in use, but it is not saved over a file nobody has read.
Two processes: each one remembers what it read (_letta) and what it saw in the file (_vista); when saving it reads again and
changes only its own fields (those that start with _ are never saved). ADOTTA: fields that apply at once even if the other
one changed them, because they are a limit and have no box in the window; the others apply from the next start."""
import json
from pathlib import Path

import file_json
from lingua import t

__all__ = ["ADOTTA", "CHIUSA", "apri", "collega", "salva", "controlla"]  # it: function names

ADOTTA = ("allowed_models",)
CHIUSA = {"allowed_models": [], "e2e_password": "", "bind": "127.0.0.1"}  # without a password the program opens no access
_MANCA = object()


def _firma(path):
    try:
        st = Path(path).stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def _leggi(path):
    dati = file_json.leggi(path)
    if not isinstance(dati, dict):
        raise file_json.FileRovinato(path, t("it takes an object, between { and }"))
    return dati


def apri(path):
    firma, problema, dati = _firma(path), None, {}
    try:
        dati = _leggi(path)
    except FileNotFoundError:
        pass  # first start
    except (ValueError, OSError) as exc:
        nome = Path(path).name
        if isinstance(exc, file_json.FileRovinato):
            try:
                copia = t(" (a copy is in {file})", file=file_json.metti_da_parte(path).name)
            except OSError:
                copia = ""
            causa = t("{error}. The file was not touched{copy}", error=exc, copy=copia)
            rimedio = t("Correct it with a text editor")
        else:
            causa = t("{file} is in use by another program ({error})", file=nome, error=exc)
            rimedio = t("Close the other program")
        problema = t("WARNING: {cause}. While it stays like this no model is allowed on the page, Internet access and the "
                     "home page do not open and the settings are not saved. {remedy}, then open HomeDecideck again.",
                     cause=causa, remedy=rimedio)
    note = {"_vista": _copia(dati), "_firma": firma}  # a copy: the program will change the objects nested in `dati`
    return dati, {**note, "_problema": problema} if problema else note


def _copia(cfg):
    return json.loads(json.dumps({k: v for k, v in dict(cfg).items() if not k.startswith("_")}))


def collega(cfg, note):
    # a default put where the file said nothing is not a change: it must not cover the value written by others
    cfg.update(note, _letta={**_copia(cfg), **_copia(note["_vista"])})
    if cfg.get("_problema"):
        cfg.update(CHIUSA)


def _unisci(base, mio, disco):
    """The value to write: mine if I changed it compared with `base`, otherwise the file's; in objects field by field.
    _MANCA = the field is not there (removed)."""
    if isinstance(mio, dict) and isinstance(disco, dict):
        base = base if isinstance(base, dict) else {}
        esito = {k: _unisci(base.get(k, _MANCA), mio.get(k, _MANCA), disco.get(k, _MANCA))
                 for k in [*disco, *(k for k in mio if k not in disco)]}
        return {k: v for k, v in esito.items() if v is not _MANCA}
    return disco if mio == base else mio


def _avvisa(cfg, log, testo):
    """Only once: the window saves every time a field is left."""
    if cfg.get("_detto") != testo:
        cfg["_detto"] = testo
        log(testo)


def _rileggi(path, cfg, log):
    """(mine, base, file) with the ADOTTA fields already taken, and whether there were any; None if the file is unreadable."""
    if cfg.get("_problema"):
        _avvisa(cfg, log, t("Settings not saved: {file} was not read at startup. Fix it and open the program again.",
                            file=Path(path).name))
        return None
    mio = _copia(cfg)
    base = cfg.get("_letta") or {}
    cfg["_firma"] = _firma(path)
    try:
        disco = _leggi(path)
    except FileNotFoundError:
        return mio, base, None, False
    except (ValueError, OSError) as exc:
        _avvisa(cfg, log, t("Settings not saved, {file} cannot be read: {error}. The file was not touched: they are saved "
                            "as soon as it is readable again.", file=Path(path).name, error=exc))
        return None
    cfg.pop("_detto", None)
    vista, prese, altre = cfg.get("_vista") or {}, False, []
    for k in dict.fromkeys([*disco, *vista]) if vista else ():
        nuovo = disco.get(k)
        if nuovo == vista.get(k) or nuovo == mio.get(k) or mio.get(k) != base.get(k):
            continue  # nothing new, or I changed it too: whoever saves wins
        if k in ADOTTA:
            cfg[k], mio[k], base[k], prese = nuovo, nuovo, nuovo, True
        else:
            altre.append(k)
    cfg["_vista"] = disco
    if prese:
        consentiti = mio.get("allowed_models")
        log(t("Allowed on the page changed by another program, it applies at once: {models}.",
              models=t("all##models") if consentiti is None else ", ".join(map(str, consentiti)) or t("none##models")))
    if altre:
        log(t("{file} changed by another program ({fields}): here it applies from the next start.",
              file=Path(path).name, fields=", ".join(altre)))
    return mio, base, disco, prese


def salva(path, cfg, log):
    letto = _rileggi(path, cfg, log)
    if letto is None:
        return False
    mio, base, disco, prese = letto
    # a field that is not in the file at all is always written (the defaults of new versions)
    nuovo = mio if disco is None else {**{k: v for k, v in mio.items() if k not in disco}, **_unisci(base, mio, disco)}
    if nuovo != disco:
        try:
            file_json.scrivi(path, nuovo)
        except OSError as exc:
            _avvisa(cfg, log, t("Cannot save {file}: {error}", file=Path(path).name, error=exc))
            return prese  # _letta stays as it was: the next save tries again
    cfg.update(_letta=mio, _vista=nuovo, _firma=_firma(path))
    return prese


def controlla(path, cfg, log):
    firma = _firma(path)
    if firma is None or firma == cfg.get("_firma") or cfg.get("_problema"):
        return False
    letto = _rileggi(path, cfg, log)
    return bool(letto and letto[3])
