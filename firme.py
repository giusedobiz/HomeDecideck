"""Digital signature of the downloaded programs (ngrok, cloudflared): their authors do not publish a fixed hash for the
latest version, but they sign the executable. Before it is used Windows verifies the signature (Authenticode) and here it is
checked that it really is theirs; otherwise the file is thrown away. ffmpeg and zrok, which are not signed, are verified with
their SHA-256."""
import json
import os
import subprocess

from lingua import N_, t

__all__ = ["FIRMATARI", "firma", "controlla"]

FIRMATARI = {"ngrok": "ngrok, Inc.", "cloudflared": "Cloudflare, Inc."}
SCONOSCIUTA = N_("unknown##signature")
# the path goes through an environment variable: no character of the name can become a command
COMANDO = ("$f = Get-AuthenticodeSignature -LiteralPath $env:LMSNET_FIRMA; @{stato=[string]$f.Status; "
           "nome=$(if ($f.SignerCertificate) {$f.SignerCertificate.GetNameInfo('SimpleName', $false)})} | ConvertTo-Json -Compress")


def firma(file):
    """(state, signer) according to Windows: ("Valid", "ngrok, Inc."), ("NotSigned", ""), ("HashMismatch", ...)."""
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", COMANDO], capture_output=True, timeout=60,
                       stdin=subprocess.DEVNULL, env={**os.environ, "LMSNET_FIRMA": str(file)},
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        d = json.loads(r.stdout.decode("utf-8", "replace"))
        return str(d["stato"]), str(d["nome"] or "")
    except (ValueError, KeyError, TypeError):
        return t(SCONOSCIUTA), ""


def controlla(nome, file):
    """RuntimeError if `file` is not signed, has been changed or was signed by someone else."""
    atteso = FIRMATARI[nome]
    stato, chi = firma(file)
    if stato != "Valid" or chi != atteso:
        raise RuntimeError(t("{name} downloaded but discarded: the digital signature is not {signer}'s ({state}). Try again, "
                             "or install it from the official site.", name=nome, signer=atteso,
                             state=stato + (f", {chi}" if chi else "")))
