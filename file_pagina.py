"""The page and the other files served by the proxy: compressed (gzip) and with a fingerprint (ETag). The browser asks every
time if the file has changed (Cache-Control: no-cache): if it is the same it receives a 304 of a few hundred bytes, if it was
updated the new version right away. The page is a single file of about 800 KB (215 compressed): from a slow tunnel you waited
for all of it every time."""
import gzip
import hashlib
import threading

_letti, _lock = {}, threading.Lock()  # path -> (date and size of the file, data, compressed data, fingerprint)


def leggi(percorso, lingua="en"):
    """(data, compressed data, fingerprint) of the file, read again only if it changed. OSError if it is missing. An html
    page goes out in the program's language: <html lang="en"> is the one of the sources (decisioni/script/lingua.js reads it
    there)."""
    st = percorso.stat()
    stato = (st.st_mtime_ns, st.st_size)
    with _lock:
        letto = _letti.get((percorso, lingua))
        if not letto or letto[0] != stato:
            dati = percorso.read_bytes()
            if percorso.suffix == ".html":
                dati = dati.replace(b'<html lang="en">', f'<html lang="{lingua}">'.encode(), 1)
            letto = _letti[percorso, lingua] = (stato, dati, gzip.compress(dati, 6, mtime=0), hashlib.sha256(dati).hexdigest()[:32])
    return letto[1:]


def risposta(percorso, headers, lingua="en"):
    """(status, body, headers) for whoever asks for the file with these headers."""
    dati, compressi, impronta = leggi(percorso, lingua)
    accetta = {a.partition(";")[0].strip(): a.partition("q=")[2].strip() for a in
               (headers.get("Accept-Encoding") or "").lower().split(",")}
    gz = "gzip" in accetta and accetta["gzip"] not in ("0", "0.0", "0.00", "0.000")
    comuni = {"ETag": f'"{impronta}{"-gz" if gz else ""}"', "Vary": "Accept-Encoding", "Cache-Control": "no-cache"}
    # a tunnel may compress again and mark the fingerprint as weak (W/): the content is the same
    note = {t.strip().removeprefix("W/").strip('"').removesuffix("-gz") for t in (headers.get("If-None-Match") or "").split(",")}
    if impronta in note or "*" in note:
        return 304, b"", comuni
    return 200, compressi if gz else dati, {**comuni, **({"Content-Encoding": "gzip"} if gz else {})}
