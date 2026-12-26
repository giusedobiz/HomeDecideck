"""PHP tokenizer (in Python, like PHP's token_get_all as far as the security analysis needs): it splits the source into
tokens with their line number, so the rules look only at the real code. Function names inside strings and comments do not
become calls; variables inside double-quoted strings and heredocs do (PHP really uses them). A pure function, no
dependencies: PHP is not needed on the PC.

Kinds of token: html (outside <?php), apertura, chiusura, commento, stringa (content without quotes), backtick (`...`: it
runs a command), variabile ($name), varvar ($$x or ${...}), nome (functions, keywords, constants; with the namespace
\\Foo\\bar too), numero, op (punctuation: -> ?-> :: and one character)."""
import re

__all__ = ["tokenizza", "significativi"]

_APERTURA = re.compile(r"<\?php(?=\s|$)|<\?=|<\?(?=\s)", re.I)
_NOME = re.compile(r"\\?[A-Za-z_\x80-\U0010ffff][\w\x80-\U0010ffff]*(?:\\[A-Za-z_\x80-\U0010ffff][\w\x80-\U0010ffff]*)*")
_VAR = re.compile(r"\$[A-Za-z_\x80-\U0010ffff][\w\x80-\U0010ffff]*")
_NUMERO = re.compile(r"\d[\w.]*")
_OP = re.compile(r"\?->|->|::|[^\s\w]")
_HEREDOC = re.compile(r"<<<[ \t]*([\"']?)([A-Za-z_]\w*)\1\r?\n")
_INTERPOLATE = re.compile(r"(?<!\\)\$\{?([A-Za-z_\x80-\U0010ffff][\w\x80-\U0010ffff]*)")


def _fine_stringa(src, i, apice):
    """Index after the quote that closes the string beginning at i (escapes \\ count)."""
    j, n = i + 1, len(src)
    while j < n:
        c = src[j]
        if c == "\\":
            j += 2
            continue
        if c == apice:
            return j + 1
        j += 1
    return n


def _variabili_dentro(testo, riga, out):
    """The variables interpolated in a string (double quotes, heredoc, backtick): a token variabile with their line."""
    fin_qui = 0
    for m in _INTERPOLATE.finditer(testo):
        riga += testo.count("\n", fin_qui, m.start())
        fin_qui = m.start()
        out.append(("variabile", "$" + m.group(1), riga))


def tokenizza(src):
    """[(kind, text, line)] of the PHP source (see the comment of the module)."""
    src = src.replace("\r\n", "\n").replace("\r", "\n")
    out, i, n, riga, php = [], 0, len(src), 1, False
    while i < n:
        if not php:
            m = _APERTURA.search(src, i)
            fine = m.start() if m else n
            if fine > i:
                out.append(("html", src[i:fine], riga))
                riga += src.count("\n", i, fine)
            if not m:
                break
            out.append(("apertura", m.group(0), riga))
            i, php = m.end(), True
            continue
        c = src[i]
        if c in " \t\n\f\v":
            j = i
            while j < n and src[j] in " \t\n\f\v":
                j += 1
            riga += src.count("\n", i, j)
            i = j
            continue
        if src.startswith("?>", i):
            out.append(("chiusura", "?>", riga))
            i, php = i + 2, False
            if i < n and src[i] == "\n":  # PHP eats the newline right after ?>
                i, riga = i + 1, riga + 1
            continue
        if src.startswith("#[", i):  # a PHP 8 attribute, not a comment
            out.append(("op", "#[", riga))
            i += 2
            continue
        if c == "#" or src.startswith("//", i):
            j = i
            while j < n and src[j] != "\n" and not src.startswith("?>", j):
                j += 1
            out.append(("commento", src[i:j], riga))
            i = j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append(("commento", src[i:j], riga))
            riga += src.count("\n", i, j)
            i = j
            continue
        if c in "'\"`":
            j = _fine_stringa(src, i, c)
            testo = src[i + 1:j - 1] if j <= n and src[j - 1:j] == c else src[i + 1:j]
            out.append(("backtick" if c == "`" else "stringa", testo, riga))
            if c != "'":
                _variabili_dentro(testo, riga, out)
            riga += src.count("\n", i, j)
            i = j
            continue
        if src.startswith("<<<", i):
            m = _HEREDOC.match(src, i)
            if m:
                chiusura = re.compile(r"^[ \t]*" + re.escape(m.group(2)) + r"\b", re.M)
                fine = chiusura.search(src, m.end())
                j = fine.start() if fine else n
                testo = src[m.end():j]
                out.append(("stringa", testo, riga))
                if m.group(1) != "'":  # nowdoc: no interpolation
                    _variabili_dentro(testo, riga + 1, out)
                k = fine.end() if fine else n
                riga += src.count("\n", i, k)
                i = k
                continue
        if c == "$":
            if src.startswith("$$", i) or src.startswith("${", i):
                out.append(("varvar", src[i:i + 2], riga))
                i += 1 if src.startswith("$$", i) else 2
                continue
            m = _VAR.match(src, i)
            if m:
                out.append(("variabile", m.group(0), riga))
                i = m.end()
                continue
        m = _NOME.match(src, i)
        if m:
            out.append(("nome", m.group(0), riga))
            i = m.end()
            continue
        m = _NUMERO.match(src, i)
        if m:
            out.append(("numero", m.group(0), riga))  # it: kind of token
            i = m.end()
            continue
        m = _OP.match(src, i)
        if m:
            out.append(("op", m.group(0), riga))
            i = m.end()
        elif c.isspace():  # \x1c-\x1f and other Unicode spaces: Python sees them as spaces, no rule takes them
            i += 1
        else:  # any other character (binary bytes in a .php file): an operator of one character, never a crash
            out.append(("op", c, riga))
            i += 1
    return out


def significativi(token):
    """The tokens of the code (without comments and HTML outside <?php): the ones the rules run on."""
    return [t for t in token if t[0] not in ("commento", "html")]
