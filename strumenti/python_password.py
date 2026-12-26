"""The password to write the Python functions from the page: whoever uses the PC chooses it, on the PC (window of the
program or `--python-password` from the terminal), and until there is one, editing from the page stays off. No default
password: one shared by all installations would give anyone who knows it the power to run code on every PC with the program.
Only the hash goes into config.json (python_password_hash, see python_codice); python_codice checks the password.

    robusta(password, vietate) -> None | ValueError   long and varied enough, and different from the one of the page
    imposta(cfg, password, ripetuta, salva)           checks it and saves its hash (config as it was if it does not work)
    togli(cfg, salva) -> bool                         turns off editing from the page
    da_terminale(azione, cfg, salva) -> exit code; the password is asked for without showing it, never among the arguments
    verificata(file, scrivi) -> salva                 salva(segnala) that reads config.json again: "saved" only if so
salva(segnala, atteso) writes config.json and calls segnala(text) if it does not work; atteso is the hash expected there."""
import getpass
import json
from pathlib import Path

from lingua import t

from . import python_codice

__all__ = ["CHIAVE", "MINIMO", "attiva", "robusta", "imposta", "togli", "verificata", "da_terminale"]

CHIAVE = "python_password_hash"
MINIMO = 12              # characters
DIVERSI = 6              # characters different from each other
FACILI = ("password", "qwerty", "lmstudio", "123456", "abcdef", "admin", "python")


def attiva(cfg):
    """Is there a password (a hash that can be read) in config?"""
    return python_codice.Approvazione((cfg or {}).get(CHIAVE)).attiva()


def robusta(password, vietate=()):
    p = str(password or "").strip()
    if len(p) < MINIMO:
        raise ValueError(t("the password must have at least {n} characters: a sentence is fine too", n=MINIMO))
    if p.isdigit():
        raise ValueError(t("the password cannot be made only of digits"))
    resto = p.lower()
    for parola in FACILI:
        resto = resto.replace(parola, "")
    if len(resto) < MINIMO // 2:
        raise ValueError(t("the password is too easy to guess"))
    if len(set(p.lower())) < DIVERSI:
        raise ValueError(t("the password must have at least {n} different characters", n=DIVERSI))
    if p in {str(v).strip() for v in vietate if v}:
        raise ValueError(t("do not use the password of the page: whoever uses the page already has it, and this one runs "
                           "code on the PC"))


def verificata(file, scrivi):
    """Whoever writes config.json may be silent (the warning was already given, the file is busy): here it is read again
    and compared."""
    def salva(segnala, atteso=None):
        errori = []
        scrivi(errori.append)
        try:
            scritto = json.loads(Path(file).read_text(encoding="utf-8-sig")).get(CHIAVE)
        except (OSError, ValueError, AttributeError) as exc:
            scritto = exc
        if scritto != atteso:
            segnala("; ".join(str(e) for e in errori) or t("{file} was not updated", file=Path(file).name))
    return salva


def _scrivi(cfg, valore, salva):
    """Puts (or removes, with None) the hash and saves; if saving does not work it puts back what was there."""
    prima, errori = cfg.get(CHIAVE), []

    def metti(v):
        if v is None:
            cfg.pop(CHIAVE, None)
        else:
            cfg[CHIAVE] = v
    metti(valore)
    salva(errori.append, valore)
    if errori:
        metti(prima)
        raise ValueError("; ".join(str(e) for e in errori))


def imposta(cfg, password, ripetuta, salva):
    password, ripetuta = str(password or "").strip(), str(ripetuta or "").strip()
    robusta(password, vietate=[cfg.get("e2e_password")])
    if password != ripetuta:
        raise ValueError(t("the two passwords are not the same"))
    _scrivi(cfg, python_codice.impronta_di(password), salva)


def togli(cfg, salva):
    if not cfg.get(CHIAVE):
        return False
    _scrivi(cfg, None, salva)
    return True


def da_terminale(azione, cfg, salva, chiedi=None, scrivi=print):
    chiedi = chiedi or getpass.getpass
    try:
        if azione == "togli":  # it: value of --python-password
            scrivi(t("Password removed: the Python functions are edited only on the PC.") if togli(cfg, salva) else
                   t("There was no password: the Python functions are already edited only on the PC."))
            return 0
        scrivi(t("Whoever knows this password can run any code on this PC from the decisions page."))
        password = chiedi(t("Password to edit the Python functions from the page: "))
        imposta(cfg, password, chiedi(t("Retype it: ")), salva)
    except (EOFError, KeyboardInterrupt, OSError):
        scrivi(t("Nothing changed: the password is written in a terminal (or in the window of the program, Models tab > "
                 "Allowed on the page)."))
        return 2
    except ValueError as exc:
        scrivi(t("Nothing changed: {exc}.", exc=exc))
        return 2
    scrivi(t("Password saved (only its hash, in config.json). If the window of the program is open, restart it."))
    return 0
