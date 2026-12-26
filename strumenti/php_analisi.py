"""Static security analysis of a PHP file (heuristic, defensive): on the tokens of php_lessico it counts the sensitive
functions and recognizes the typical patterns of webshells, as Wordfence, Imunify360 and ImunifyAV do, to predict whether a
file will be flagged. It does NOT say "it is malware": a high score means "it deserves a review by hand", and false
positives are normal (a lot of legitimate code uses files, network and even exec). It does not replace those tools. This
file necessarily contains the names of the dangerous functions: it is the scanner, not malware. Pure functions.

Categories (each signal has its weight; each category has a cap):
    critico    execution of code or commands: eval, assert, create_function, exec, shell_exec, system, passthru,
               proc_open, popen, pcntl_exec, dl, the `backtick` operator (10)
    decoder    obfuscation: base64_decode, gzinflate, gzuncompress, gzdecode, str_rot13, convert_uudecode, hex2bin (3)
    dinamico   $var(...) (2; 6 if it receives user data), call_user_func(_array) (2), variable variables ($$x,
               ${...}) (3), preg_replace with /e (10: it runs code)
    file_rete  fopen, file_get_contents, file_put_contents, fwrite, unlink, rename, copy, chmod, mkdir, rmdir,
               move_uploaded_file, curl_exec, fsockopen, stream_socket_client, symlink (1; never enough on their own)
    input      $_POST, $_GET, $_REQUEST, $_COOKIE, $_FILES, $GLOBALS, php://input, extract( (1)
    flag       error_reporting(0), ignore_user_abort, many @, long base64 strings, high-entropy strings, very long
               lines (3), set_time_limit(0) (2), chains of chr() (5)
Verdict: CLEAN below SOGLIA_REVIEW, REVIEW, SUSPICIOUS from SOGLIA_SOSPETTO but only with a strong signal (execution,
preg_replace /e, $var(...) with user data, a combination): weak signals on their own reach REVIEW at most.
Combinations: a decoder inside an execution (+15), user data straight into an execution (+15) or into $var(...)
(+10). The webshell pattern (score ×2) is an execution or a dynamic call with a decoder AND user data CLOSE by (within
VICINO lines) or, in short files (up to FILE_CORTO lines, like real webshells), in the same file: so a large legitimate
file (WordPress) that uses them in distant places does not look like a webshell. Execution or dynamic call close to user
data: ×1.5. A real call is a name followed by "(" and not preceded by -> ?-> :: function new (methods and definitions do
not count)."""
import bisect
import json
import math
import re

from lingua import N_, t

from .php_lessico import significativi, tokenizza

__all__ = ["CATEGORIE", "PESI", "TETTI", "SOGLIA_REVIEW", "SOGLIA_SOSPETTO", "VICINO", "FILE_CORTO", "VERDETTI",
           "analizza", "riassunto", "estratto"]

CRITICO = {"eval", "assert", "create_function", "exec", "shell_exec", "system", "passthru", "proc_open", "popen",
           "pcntl_exec", "dl"}
DECODER = {"base64_decode", "gzinflate", "gzuncompress", "gzdecode", "str_rot13", "convert_uudecode", "hex2bin"}
DINAMICO = {"call_user_func", "call_user_func_array"}
FILE_RETE = {"fopen", "file_get_contents", "file_put_contents", "fwrite", "unlink", "rename", "copy", "chmod", "mkdir",
             "rmdir", "move_uploaded_file", "curl_exec", "fsockopen", "stream_socket_client", "symlink"}
INPUT = {"$_POST", "$_GET", "$_REQUEST", "$_COOKIE", "$_FILES", "$GLOBALS"}
CATEGORIE = ("critico", "decoder", "dinamico", "file_rete", "input", "flag")  # it: keys
PESI = {"critico": 10, "decoder": 3, "dinamico": 2, "file_rete": 1, "input": 1, "flag": 3}  # it: keys; normal weight
TETTI = {"critico": 60, "decoder": 12, "dinamico": 20, "file_rete": 8, "input": 6, "flag": 15}  # it: keys
SOGLIA_REVIEW, SOGLIA_SOSPETTO = 15, 40
VICINO, FILE_CORTO = 3, 200  # lines: "close" for the combinations; a short file counts all together
VERDETTI = ("CLEAN", "REVIEW", "SUSPICIOUS")
_NON_CHIAMATA = {"->", "?->", "::", "function", "new", "const", "fn"}
_BASE64 = re.compile(r"[A-Za-z0-9+/=\s]{100,}\Z")


def _entropia(testo):
    if not testo:
        return 0.0
    conta = {}
    for c in testo:
        conta[c] = conta.get(c, 0) + 1
    n = len(testo)
    return -sum(v / n * math.log2(v / n) for v in conta.values())


def _chiuse(tok):
    """{position of each "(": position of the ")" that closes it} (the last token if it is not closed), in a single pass:
    looking for it from every parenthesis would cost the square of the length with parentheses that are never closed."""
    chiuse, aperte = {}, []
    for i, (tipo, testo, _) in enumerate(tok):
        if tipo == "op" and testo == "(":
            aperte.append(i)
        elif tipo == "op" and testo == ")" and aperte:
            chiuse[aperte.pop()] = i
    chiuse.update(dict.fromkeys(aperte, len(tok) - 1))
    return chiuse


def _tra(posizioni, da, a):
    """Is there one of these positions (in order) between da (included) and a (excluded)?"""
    k = bisect.bisect_left(posizioni, da)
    return k < len(posizioni) and posizioni[k] < a


def _nome_funzione(testo):
    return testo.lstrip("\\").split("\\")[-1].lower()


def analizza(codice, soglia_review=SOGLIA_REVIEW, soglia_sospetto=SOGLIA_SOSPETTO):
    """The report of the analysis: a dict with verdetto, punteggio, conteggi, occorrenze (a list of {categoria, nome, riga,
    peso}), combinazioni, webshell and righe. What each of them means is written in the comment of the module."""
    tok = significativi(tokenizza(codice))
    chiuse = _chiuse(tok)
    decoder = [i for i, t in enumerate(tok) if t[0] == "nome" and _nome_funzione(t[1]) in DECODER]
    dati_utente = [i for i, t in enumerate(tok) if t[0] == "variabile" and t[1] in INPUT]
    occ = []

    def segna(categoria, nome, riga, peso=None):
        occ.append({"categoria": categoria, "nome": nome, "riga": riga,  # it: keys
                    "peso": PESI[categoria] if peso is None else peso})

    combinazioni, extra = [], 0
    for i, (tipo, testo, riga) in enumerate(tok):
        dopo = tok[i + 1] if i + 1 < len(tok) else ("", "", 0)
        prima = tok[i - 1] if i else ("", "", 0)
        chiamata = dopo[0] == "op" and dopo[1] == "("
        if tipo == "nome" and chiamata and prima[1].lower() not in _NON_CHIAMATA:
            nome = _nome_funzione(testo)
            fine = chiuse[i + 1]
            primo = tok[i + 2] if i + 2 < fine else ("", "", 0)  # the first token between the parentheses
            if nome in CRITICO:
                segna("critico", nome, riga)
                if _tra(decoder, i + 2, fine):
                    extra += 15
                    combinazioni.append(t("line {line}: {name}() with a decoder inside (hidden code is executed)", line=riga,
                                          name=nome))
                if _tra(dati_utente, i + 2, fine):
                    extra += 15
                    combinazioni.append(t("line {line}: {name}() executed with user data", line=riga, name=nome))
            elif nome in DECODER:
                segna("decoder", nome, riga)
            elif nome in DINAMICO:
                segna("dinamico", nome, riga)
            elif nome in FILE_RETE:
                segna("file_rete", nome, riga)  # it: key
            elif nome == "extract":
                segna("input", "extract(", riga)
            elif nome == "preg_replace" and primo[0] == "stringa":
                if "e" in _modificatori_preg(primo[1]):
                    segna("dinamico", "preg_replace /e", riga, 10)
            elif nome == "error_reporting" and primo[1] == "0":
                segna("flag", "error_reporting(0)", riga)
            elif nome == "set_time_limit" and primo[1] == "0":
                segna("flag", "set_time_limit(0)", riga, 2)
            elif nome == "ignore_user_abort":
                segna("flag", nome, riga)
        elif tipo == "variabile" and chiamata:
            con_input = _tra(dati_utente, i + 2, chiuse[i + 1])
            segna("dinamico", f"{testo}(", riga, 6 if con_input else 2)
            if con_input:
                extra += 10
                combinazioni.append(t("line {line}: {name}() dynamic call with user data", line=riga, name=testo))
        elif tipo == "varvar":
            segna("dinamico", t("variable variable"), riga, 3)
        elif tipo == "backtick":
            segna("critico", "`backtick`", riga)
        elif tipo == "variabile" and testo in INPUT:
            segna("input", testo, riga)
        elif tipo == "stringa":
            if "php://input" in testo.lower():
                segna("input", "php://input", riga)
            pulito = re.sub(r"\s", "", testo)
            if len(pulito) >= 100 and _BASE64.match(testo):
                segna("flag", t("long base64 string"), riga)
            elif len(testo) >= 100 and _entropia(testo) >= 4.5:
                segna("flag", t("high-entropy string"), riga)
    # chains of chr(): chr(..).chr(..)... at least 5 in a row
    catena, inizio, fine_ultima = 0, 0, -9
    for i, pezzo in enumerate(tok):
        if pezzo[0] == "nome" and _nome_funzione(pezzo[1]) == "chr" and i + 1 < len(tok) and tok[i + 1][1] == "(":
            unita = catena and i - 2 == fine_ultima and tok[i - 1][1] == "."  # chr(..) . chr(..)
            catena, inizio = (catena + 1, inizio) if unita else (1, pezzo[2])
            fine_ultima = chiuse.get(i + 1, len(tok) - 1)
            if catena == 5:
                segna("flag", t("chain of chr()"), inizio, 5)
    chiocciole = sum(1 for x in tok if x[0] == "op" and x[1] == "@")
    righe = codice.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if chiocciole >= 5 and chiocciole / max(1, len(righe)) > 0.05:
        segna("flag", t("{n} error suppressions @", n=chiocciole), 1)
    for n, r in enumerate(righe, 1):
        if len(r) > 1000:
            segna("flag", t("line of {n} characters", n=len(r)), n)

    conteggi = {c: sum(1 for o in occ if o["categoria"] == c) for c in CATEGORIE}
    punteggio = sum(min(TETTI[c], sum(o["peso"] for o in occ if o["categoria"] == c)) for c in CATEGORIE) + extra
    pericolose = [o for o in occ if o["categoria"] in ("critico", "dinamico")]
    corto = len(righe) <= FILE_CORTO

    righe_per = {}
    for x in occ:
        righe_per.setdefault(x["categoria"], []).append(x["riga"])  # it: keys
    for elenco in righe_per.values():
        elenco.sort()

    def vicino(o, categoria):
        """Is there an occurrence of the category within VICINO lines (or in the short file)? Binary search."""
        righe = righe_per.get(categoria)
        if not righe:
            return False
        if corto:
            return True
        i = bisect.bisect_left(righe, o["riga"] - VICINO)  # it: key
        return i < len(righe) and righe[i] <= o["riga"] + VICINO  # it: key

    webshell = any(vicino(p, "decoder") and vicino(p, "input") for p in pericolose)
    if webshell:
        punteggio *= 2
        combinazioni.insert(0, t("execution or dynamic call + decoder + user input {where} (classic webshell pattern)",
                                 where=t("in the same short file") if corto else t("a few lines apart")))
    elif any(vicino(p, "input") for p in pericolose):
        punteggio = round(punteggio * 1.5)
        combinazioni.append(t("execution or dynamic call close to user data"))
    verdetto = "SUSPICIOUS" if punteggio >= soglia_sospetto else "REVIEW" if punteggio >= soglia_review else "CLEAN"
    # SUSPICIOUS only with a strong signal (an execution, preg_replace /e, a dynamic call with user data, a
    # combination): many weak signals in a large file (callbacks, base64_decode, files and network) reach REVIEW at most
    forte = bool(conteggi["critico"] or extra or webshell or any(o["peso"] >= 6 for o in occ if o["categoria"] == "dinamico"))
    if verdetto == "SUSPICIOUS" and not forte:
        verdetto = "REVIEW"
    return {"verdetto": verdetto, "punteggio": int(punteggio), "conteggi": conteggi, "occorrenze": occ,
            "combinazioni": combinazioni, "webshell": webshell, "righe": len(righe)}  # it: keys


def _righe_per_nome(occ, categoria):
    per = {}
    for o in occ:
        if o["categoria"] == categoria:
            per.setdefault(o["nome"], []).append(o["riga"])  # it: keys
    return per


def riassunto(rapporto, nome=""):
    """The report in a few lines for the decision model (it goes into the module's input, before the lines of code)."""
    r = rapporto
    righe = [(f"{nome}: " if nome else "")
             + t("score {score}, verdict {verdict} ({lines} lines; token analysis: strings and comments excluded).",
                 score=r["punteggio"], verdict=r["verdetto"], lines=r["righe"])]  # it: keys
    etichette = {"critico": N_("Execution of code or commands"), "decoder": N_("Decoding/obfuscation"),
                 "dinamico": N_("Dynamic calls"), "file_rete": N_("Files and network"),  # it: keys
                 "input": N_("User input"), "flag": N_("Suspicious signs")}
    for c in CATEGORIE:
        per = _righe_per_nome(r["occorrenze"], c)
        if per:
            parti = [t("{name} (line {lines})", name=n, lines=", ".join(map(str, v[:6])) + ("…" if len(v) > 6 else ""))
                     for n, v in per.items()]
            righe.append(f"{t(etichette[c])}: {'; '.join(parti)}.")
    if not any(r["conteggi"].values()):
        righe.append(t("No sensitive function found."))
    for c in r["combinazioni"]:
        righe.append(t("Combination: {what}.", what=c))
    return "\n".join(righe)


def estratto(codice, rapporto, contesto=1, massimo=80, larghezza=300):
    """The flagged lines (except files and network, if there are other categories) with contesto lines around them,
    numbered: the decision model reads these instead of the whole file. At most massimo lines; "…" between distant pieces."""
    righe = codice.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    occ = rapporto["occorrenze"]
    forti = [o for o in occ if o["categoria"] != "file_rete"] or occ  # it: key
    scelte = sorted({n for o in forti for n in range(max(1, o["riga"] - contesto),  # it: key
                                                     min(len(righe), o["riga"] + contesto) + 1)})  # it: key
    if not scelte:  # nothing flagged: the beginning of the file
        scelte = list(range(1, min(len(righe), 20) + 1))
    out, prima = [], None
    for n in scelte[:massimo]:
        if prima is not None and n != prima + 1:
            out.append("…")
        testo = righe[n - 1]
        out.append(f"{n}: {testo[:larghezza]}{'…' if len(testo) > larghezza else ''}")
        prima = n
    if len(scelte) > massimo:
        out.append(t("… ({n} more flagged lines)", n=len(scelte) - massimo))
    return "\n".join(out)


def _modificatori_preg(modello):
    """The modifiers of a PCRE regex (after the closing delimiter, which for brackets is the opposite one)."""
    s = str(modello).strip()
    if len(s) < 2:
        return ""
    chiusa = {"(": ")", "{": "}", "[": "]", "<": ">"}.get(s[0], s[0])
    fine = s.rfind(chiusa)
    return s[fine + 1:] if fine > 0 and re.fullmatch(r"[a-zA-Z]*", s[fine + 1:]) else ""


def in_json(rapporto):
    return json.dumps(rapporto, ensure_ascii=False)
