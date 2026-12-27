"""The zrok accounts of the owner: more than one can be saved, and the one to use is chosen in the window.

zrok2 knows a single account per user folder (~/.zrok2). The first account, "", is the one of this PC: its key is "zrok_token" in
config.json and its environment is the shared one, which other programs may be using. Every other account ("zrok_accounts") has a
folder of its own, given to zrok2 as if it were the user's: changing account here never touches the one of the PC.
The program never changes account on its own: the terms of zrok forbid getting around the limits of a plan. When the account in
use is over its limit it says so and stops, or opens with Cloudflare if the owner ticked it ("zrok_fallback")."""
import os
import re
import secrets
from pathlib import Path

from lingua import t

__all__ = ["CARTELLA", "elenco", "scelto", "nome", "chiave", "aggiungi", "togli", "ambiente", "stato", "voce", "separa"]  # it: function names

CARTELLA = Path.home() / ".lmstudionet" / "zrok"  # outside the program: the keys of zrok do not travel with its folder
MASSIMO = 10
_CHIAVE = re.compile(r"[A-Za-z0-9_-]{8,80}")


def _altri(cfg):
    return [c for c in cfg.get("zrok_accounts") or [] if isinstance(c, dict) and c.get("id") and c.get("token")]


def elenco(cfg):
    """[(id, name)], the one of the PC first."""
    return [("", t("Account of this PC")), *((c["id"], str(c.get("name") or c["id"])) for c in _altri(cfg))]


def scelto(cfg):
    """The id of the account to use; the one of the PC if the chosen one is no longer there."""
    return next((c["id"] for c in _altri(cfg) if c["id"] == cfg.get("zrok_account")), "")


def nome(cfg, conto):
    return dict(elenco(cfg)).get(conto, conto)


def chiave(cfg, conto):
    return next((c["token"] for c in _altri(cfg) if c["id"] == conto), "") if conto else str(cfg.get("zrok_token") or "")


def aggiungi(cfg, nome_conto, token):
    """Saves an account and gives its id. ValueError with the reason if it cannot."""
    nome_conto, token = " ".join(str(nome_conto).split())[:40], str(token).strip()
    if not _CHIAVE.fullmatch(token):
        raise ValueError(t("the key is not complete: copy it from your zrok account, without spaces"))
    if not nome_conto:
        raise ValueError(t("the account needs a name"))
    altri = _altri(cfg)
    if token == str(cfg.get("zrok_token") or "") or any(c["token"] == token for c in altri):
        raise ValueError(t("this key is already saved"))
    if nome_conto.casefold() in (n.casefold() for _, n in elenco(cfg)):
        raise ValueError(t("there is already an account called {name}", name=nome_conto))
    if len(altri) + 1 >= MASSIMO:
        raise ValueError(t("at most {n} accounts", n=MASSIMO))
    conto = secrets.token_hex(4)
    cfg["zrok_accounts"] = [*altri, {"id": conto, "name": nome_conto, "token": token}]
    return conto


def togli(cfg, conto):
    """Forgets the account (never the one of the PC)."""
    cfg["zrok_accounts"] = [c for c in _altri(cfg) if c["id"] != conto]
    if cfg.get("zrok_account") == conto:
        cfg["zrok_account"] = ""


def ambiente(conto):
    """Environment variables for zrok2 with this account; None = those of the program."""
    if not conto:
        return None
    casa = CARTELLA / re.sub(r"\W", "", conto)
    casa.mkdir(parents=True, exist_ok=True)
    return dict(os.environ, USERPROFILE=str(casa), HOME=str(casa))


def stato(esegui, exe, conto):
    """One of the keys of finestra_zrok.STATI: never enabled on this PC, over the limits of its plan, ready, no answer."""
    env = ambiente(conto)
    if "zrok2 enable" in esegui([exe, "status"], 30, env)[1]:
        return "nuovo"  # it: value
    codice, testo = esegui([exe, "overview"], 30, env)
    if "account limited" in testo.lower():
        return "bloccato"  # it: value
    return "errore" if codice else "pronto"  # it: value


def voce(conto, token):
    """How a share is noted in zrok_shares.json: with its account, because only that one can delete it."""
    return f"{conto}:{token}" if conto else token


def separa(scritta):
    conto, _, token = str(scritta).rpartition(":")
    return conto, token
