"""Puts decisioni.html together from the pieces in the decisioni/ folder (skeleton, styles, parts of the page, scripts).

The final page is a single file: the program serves it from the tunnel, and it can be saved on the device
and opened from there. Change the pieces, then build it again:

    python build_page.py           builds decisioni.html
    python build_page.py --check   checks that decisioni.html matches the pieces (exits with 1 if not)

In a piece, a line  <!-- @include parti/x.html -->,  /* @include stile/x.css */  or
// @include script/x.js  is replaced by the content of that file (path inside decisioni/).
In a style,  url(@file figure/x.webp)  becomes the picture itself: the page has nothing to ask for."""
import base64
import json
import re
import sys
from pathlib import Path

from lingua import t

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "decisioni"
OUT = ROOT / "decisioni.html"
LANGUAGES = ROOT / "lingue"
CATALOGUE_RE = re.compile(r"^[ \t]*//[ \t]*@catalogue[ \t]+(\w+)[ \t]*\n", re.M)
WORDS_RE = re.compile(r"^[ \t]*//[ \t]*@words[ \t]+(\w+)[ \t]*\n", re.M)
FILE_RE = re.compile(r"url\(@file[ \t]+(\S+?)\)")
INCLUDE_RE = re.compile(r"^[ \t]*(?:<!--|/\*|//)[ \t]*@include[ \t]+(\S+?)[ \t]*(?:-->|\*/)?[ \t]*\n", re.M)


def expand(path, chain=()):
    if path in chain:
        raise SystemExit(t("circular inclusion: {chain}", chain=' -> '.join(p.name for p in (*chain, path))))
    text = path.read_text(encoding="utf-8")
    if "\r" in text:
        raise SystemExit(t("{file}: use LF line endings, not CRLF", file=path))

    def piece(m):
        part = (SRC / m.group(1)).resolve()
        if SRC.resolve() not in part.parents or not part.is_file():
            raise SystemExit(t("{file}: piece not found {piece}", file=path.name, piece=m.group(1)))
        return part

    def one(m):
        content = expand(piece(m), (*chain, path))
        return content if content.endswith("\n") else content + "\n"

    def picture(m):
        part = piece(m)
        return f"url(data:image/{part.suffix[1:]};base64,{base64.b64encode(part.read_bytes()).decode()})"
    return INCLUDE_RE.sub(one, FILE_RE.sub(picture, text))


def catalogues(m):
    """const CATALOGUES = {"it": {"English text": "translation"}} from lingue/<code>/<prefix>*.json."""
    found = {}
    for folder in sorted(p for p in LANGUAGES.iterdir() if p.is_dir()) if LANGUAGES.is_dir() else ():
        words = {}
        for p in sorted(folder.glob(m.group(1) + "*.json")):
            words.update(json.loads(p.read_text(encoding="utf-8")))
        found[folder.name] = words
    text = json.dumps(found, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")  # never closes the script
    ports = json.loads((LANGUAGES / "ports.json").read_text(encoding="utf-8"))  # see lingua.port
    return f"const CATALOGUES = {text};\nconst PORTS = {json.dumps(ports, ensure_ascii=False)};\n"


def words(m):
    """const WORDS_<name> = {"it": {"English": "translation"}} from lingue/<code>/data/<name>.json: names and texts of the
    example data, for deep(). Apart from the texts of the page: there a short entry ("name", "text") would also change the
    keys and the values that make up a flow."""
    found = {p.parents[1].name: json.loads(p.read_text(encoding="utf-8"))
             for p in sorted(LANGUAGES.glob(f"*/data/{m.group(1)}.json"))}
    text = json.dumps(found, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"const WORDS_{m.group(1)} = {text};\n"


def fill(text):
    """The lines  // @catalogue <prefix>  and  // @words <name>  of the scripts replaced by the translations."""
    return WORDS_RE.sub(words, CATALOGUE_RE.sub(catalogues, text))


def build():
    return fill(expand(SRC / "pagina.html"))  # it: file name


def aggiorna():
    """For the program at start: decisioni.html is missing or older than the pieces (a copy just downloaded or updated)."""
    try:
        if not OUT.is_file() or OUT.stat().st_mtime < max(
                p.stat().st_mtime for d in (SRC, LANGUAGES) for p in d.rglob("*") if p.is_file()):
            nuova = OUT.with_suffix(".nuovo")
            nuova.write_bytes(build().encode("utf-8"))
            nuova.replace(OUT)
    except (OSError, ValueError, SystemExit) as exc:  # without the pieces, the page that is there is served
        print(t("decisioni.html not put together: {exc}", exc=exc), file=sys.stderr if sys.stderr else None)


def main(argv):
    page = build()
    if "--check" in argv:
        current = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
        if current != page:
            print(t("decisioni.html does not match the pieces: run python build_page.py"))
            return 1
        print(t("decisioni.html is up to date."))
        return 0
    OUT.write_bytes(page.encode("utf-8"))
    print(t("decisioni.html built ({size} KB).", size=len(page.encode('utf-8')) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
