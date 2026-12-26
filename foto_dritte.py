"""The photos of phones held upright are saved rotated, with the orientation written in the EXIF: the page and the Windows
viewer show them straight, the models with vision read the pixels and see them sideways. Here, in one single place (the
arrival of a decrypted request), rotated JPEG photos become straight before they go to LM Studio, to the cloud providers and
to the blocks; those already straight are not touched (only the beginning is read: less than a thousandth of a second each).

    raddrizza(body) -> the JSON body with the rotated photos made straight; the same object if there are none"""
import base64
import io

from strumenti import foto_rgb

__all__ = ["raddrizza"]

_INIZIO = "data:image/jp"      # image/jpeg or image/jpg: only the photos of phones have the orientation
_TESTA = 88_000                # base64 characters (66 KB): the EXIF is at the beginning and is at most 64 KB
_QUALITA = 95
_PIXEL_MAX = 60_000_000        # a larger photo passes as it is: opening it would take too much memory


def _orientamento(testa):
    """The orientation from the beginning of a JPEG, without opening the image (1 if it is not there)."""
    i = 2
    while testa[:2] == b"\xff\xd8" and i + 4 <= len(testa) and testa[i] == 0xFF:
        tipo, lungo = testa[i + 1], int.from_bytes(testa[i + 2:i + 4], "big")
        if tipo == 0xE1 and testa[i + 4:i + 10] == b"Exif\x00\x00":
            from PIL import Image
            exif = Image.Exif()
            exif.load(testa[i + 4:i + 2 + lungo])
            return exif.get(foto_rgb.ORIENTAMENTO, 1)
        if tipo == 0xDA or lungo < 2:  # the pixels begin
            break
        i += 2 + lungo
    return 1


def _dritta(b64):
    """The rotated photo made straight (base64), or None if it is already fine or cannot be read."""
    try:
        if _orientamento(base64.b64decode(b64[:_TESTA])) not in range(2, 9):
            return None
        from PIL import Image, ImageOps
        im = Image.open(io.BytesIO(base64.b64decode(b64)))
        if im.width * im.height > _PIXEL_MAX:
            return None
        im = ImageOps.exif_transpose(im)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=_QUALITA, icc_profile=im.info.get("icc_profile"))
    except Exception:  # noqa: BLE001 - damaged photo or EXIF: it passes as it is, the error comes from whoever uses it
        return None
    return base64.b64encode(buf.getvalue()).decode()


def raddrizza(corpo):
    i = corpo.find(_INIZIO) if corpo else -1
    pezzi, copiato = [], 0
    while i >= 0:
        virgola, fine = corpo.find(";base64,", i, i + 40), corpo.find('"', i)
        if fine < 0:
            break
        if 0 <= virgola < fine:
            nuova = _dritta(corpo[virgola + 8:fine])
            if nuova:
                pezzi += [corpo[copiato:virgola + 8], nuova]
                copiato = fine
        i = corpo.find(_INIZIO, fine)
    return "".join([*pezzi, corpo[copiato:]]) if pezzi else corpo
