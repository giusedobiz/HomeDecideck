"""From what arrives on the wire to the file that TRIBE analyzes (tribe.py). It is not a block and does not use the model.

What can arrive:
    data:image/... data:audio/... data:video/...;base64   a photo (screenshot, frame, photo uploaded in Run), an audio or
                                                           a video passed by the API
    https://... or http://...   downloaded by the PC with the home network rule (as in the HTTP block: IP fixed after the
                                check, redirects checked), at most BYTE_MAX and TEMPO_DOWNLOAD seconds in all, stopped if
                                the flow is cancelled, refused if cut short
    video/spot.mp4, foto/a.jpg  a file in the assets folder next to the program (never outside: no .. and no absolute
                                paths, the page is reachable from the Internet)
    a text                      with type "testo": TRIBE reads it aloud (speech synthesis) and analyzes it

The type (video, audio, photo, text) is chosen in the block or, with "auto", worked out from the extension or the data URL.
What comes from outside (address or data URL) cannot be a playlist: ffmpeg would open the files of the PC written in
it, even outside assets."""
import base64
import re
import urllib.parse
from pathlib import Path

from lingua import t

from . import rete
from .profondita_immagini import Assente

__all__ = ["TIPI", "ESTENSIONI", "BYTE_MAX", "TESTO_MAX", "TEMPO_DOWNLOAD", "Assente",  # it: names
           "tipo_da_nome", "risolvi", "scarica"]

TIPI = ("auto", "video", "audio", "foto", "testo")  # it: stored values
ESTENSIONI = {
    "video": (".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"),
    "audio": (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus"),
    "foto": (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"),  # it: stored value
}
_ALTRE = (".mpg", ".mpeg", ".ts", ".wmv", ".wma", ".flv", ".3gp", ".aiff", ".amr", ".tif", ".tiff")
SCARICABILI = {e for es in ESTENSIONI.values() for e in es} | set(_ALTRE)  # the other extensions become .bin
# how the files that open other files begin (HLS, ffconcat, DASH and the XMLs, Windows playlists) and web pages
_RIMANDI = (b"#EXTM3U", b"ffconcat", b"<", b"[playlist]")
BYTE_MAX = 500 * 1024 * 1024     # a larger file is not analyzed (not even from an address)
TESTO_MAX = 20000                # characters, when the type is a text
TEMPO_DOWNLOAD = 600             # seconds in all to download a file
_DATA_RE = re.compile(r"data:(image|audio|video)/([a-zA-Z0-9.+-]+);base64,(.*)\Z", re.S)
_MIME_EST = {"jpeg": ".jpg", "png": ".png", "webp": ".webp", "gif": ".gif", "bmp": ".bmp", "mpeg": ".mp3",
             "mp3": ".mp3", "wav": ".wav", "x-wav": ".wav", "ogg": ".ogg", "flac": ".flac", "mp4": ".mp4",
             "webm": ".webm", "quicktime": ".mov", "x-matroska": ".mkv", "aac": ".aac", "x-m4a": ".m4a"}


def tipo_da_nome(nome):
    """video, audio or foto from the extension; None if it cannot be told."""
    est = Path(str(nome).split("?")[0]).suffix.lower()
    return next((t for t, es in ESTENSIONI.items() if est in es), None)


def _tipo(voluto, trovato, da_dove):
    if voluto != "auto":
        return voluto
    if not trovato:
        raise ValueError(t('cannot tell whether "{what}" is a video, an audio or a photo: choose the type in the block or '
                           "use a known extension ({names})", what=str(da_dove)[:80],
                           names=", ".join(e for es in ESTENSIONI.values() for e in es)))
    return trovato


def _inizio(p, quanto=256):
    """The beginning of the content, after the ID3 tags: ffmpeg skips them and recognizes what comes next."""
    with open(p, "rb") as f:
        testa = f.read(10)
        while testa[:3] == b"ID3" and len(testa) == 10:
            f.seek(sum((b & 0x7F) << s for b, s in zip(testa[6:], (21, 14, 7, 0)))
                   + (10 if testa[5] & 0x10 else 0), 1)  # the length, plus the footer if there is one
            testa = f.read(10)
        return testa + f.read(quanto)


def controlla(p):
    """ValueError if a file that came from outside is a playlist (or a web page instead of the file)."""
    testa = _inizio(p).lstrip(b"\xef\xbb\xbf \t\r\n\x00")
    if testa.lower().startswith(tuple(r.lower() for r in _RIMANDI)):
        raise ValueError(t("what arrived is a playlist or a web page, not an audio, a video or a photo: the address of the "
                           "file is needed"))


def scarica(url, destinazione, allow_local=False, deny_ports=(), annullato=lambda: False, tempo_max=TEMPO_DOWNLOAD):
    """Downloads an http(s) file into `destinazione` with rete.scarica_get; returns the Content-Type."""
    with open(destinazione, "wb") as f:
        return rete.scarica_get(url, f.write, allow_local=allow_local, deny_ports=deny_ports, byte_max=BYTE_MAX,
                                tempo_max=tempo_max, annullato=annullato)


def _da_assets(nome, cartella):
    nome = str(nome).strip().replace("\\", "/")
    if not nome or nome.startswith("/") or re.match(r"[A-Za-z]:", nome) or ".." in nome.split("/"):
        raise ValueError(t("the file is in the assets folder (e.g. video/spot.mp4), an https address or a data URL"))
    base = Path(cartella).resolve()
    p = (base / nome).resolve()
    if base not in p.parents:
        raise ValueError(t('"{name}": the file must be in the assets folder', name=nome))
    if not p.is_file():
        raise Assente(t('the file "{name}" is not in the assets folder', name=nome))
    if p.stat().st_size > BYTE_MAX:
        raise ValueError(t('"{name}" is too large (more than {mb} MB)', name=nome, mb=BYTE_MAX // 2 ** 20))
    return p


def risolvi(valore, tipo, assets, tmp, allow_local=False, deny_ports=(), scaricatore=scarica,
            annullato=lambda: False):
    """(path of the file to analyze, type) from what arrived; tmp is the folder for the temporary files."""
    if valore is None or not str(valore).strip():
        raise ValueError(t("nothing arrived to analyze"))
    testo = str(valore).strip()
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    if tipo == "testo":  # it: stored value
        if len(testo) > TESTO_MAX:
            raise ValueError(t("text too long (at most {n} characters)", n=TESTO_MAX))
        p = tmp / "testo.txt"  # it: file name
        p.write_text(testo, encoding="utf-8")
        return p, "testo"  # it: stored value
    m = _DATA_RE.match(testo)
    if m:
        genere, sotto, corpo = m.groups()
        try:
            dati = base64.b64decode(corpo, validate=False)
        except ValueError:
            raise ValueError(t("the data URL is not valid base64")) from None
        if len(dati) > BYTE_MAX:
            raise ValueError(t("file too large (more than {mb} MB)", mb=BYTE_MAX // 2 ** 20))
        trovato = {"image": "foto", "audio": "audio", "video": "video"}[genere]  # it: stored values
        est = {"foto": ".png", "audio": ".wav", "video": ".mp4"}[trovato]  # it: stored values
        p = tmp / ("ingresso" + _MIME_EST.get(sotto.lower(), est))  # it: file name
        p.write_bytes(dati)
        controlla(p)
        return p, _tipo(tipo, trovato, "data URL")
    if testo.startswith("data:"):
        raise ValueError(t("a data URL of an image, an audio or a video is needed (data:image/..., data:audio/..., "
                           "data:video/...)"))
    if re.match(r"https?://", testo, re.I):
        trovato = tipo_da_nome(urllib.parse.urlsplit(testo).path)
        est = Path(urllib.parse.urlsplit(testo).path).suffix.lower()
        p = tmp / ("scaricato" + (est if est in SCARICABILI else ".bin"))
        ctype = scaricatore(testo, p, allow_local, deny_ports, annullato)
        controlla(p)
        if not trovato and ctype:
            genere, _, sotto = ctype.split(";")[0].strip().lower().partition("/")
            trovato = {"image": "foto", "audio": "audio", "video": "video"}.get(genere)  # it: stored values
            if trovato and _MIME_EST.get(sotto) and p.suffix != _MIME_EST[sotto]:
                p = p.rename(p.with_suffix(_MIME_EST[sotto]))
        return p, _tipo(tipo, trovato, testo)
    p = _da_assets(testo, assets)
    return p, _tipo(tipo, tipo_da_nome(p.name), p.name)
