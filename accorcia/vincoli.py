"""The checks of the code on every proposal and on the whole module, before spending a call: a proposal that breaks
one of them is dropped without trying it (like the force_tokens of LLMLingua). Pure functions.

controlla(elemento, nuovo, template) drops it, with the reason, if:
    1. it is empty, not shorter than the original or below (1 − TAGLIO_MAX) of its length;
    2. the {{variables}} are different (same ones, same number and same order: the order is part of the structure);
    3. a negation or a quantifier (Italian and English, whole words) of before is missing, or a new one appears:
       they are COUNTED, so "non A e non B" -> "non A e B" is dropped even if "non" remains;
    4. the numbers are different or in another order ("almeno 2, al massimo 5" -> "almeno 5, al massimo 2");
    5. a text between backticks or quotes of before is missing;
    6. a choice value or a level label quoted before is missing;
    7. the yes text says "falso"/"false" (or the no text "vero"/"true") without saying it before;
    8. the language has changed;
    9. a description becomes equal to its value or its label (the program would remove it: normalize_options);
   10. a code identifier of before ($_POST, move_uploaded_file(, PDO::exec, $obj->x, tmp_name, innerHTML,
       php://input) is missing or written differently, or a new one appears: measured on Oct 27, on d1-3b
       "$_GET, $_POST or $_REQUEST" -> "$_GET, POSTPOST, $_REQUEST" had passed (the brackets of a function can be removed).
controlla_modulo(prima, dopo): same structure (names, types, values, labels, variables, order), same format,
same parts present (no text that disappears or appears)."""
import re
from collections import Counter

from lingua import N_, t

from .elementi import VAR_RE, variabili_di
from .originale import struttura

__all__ = ["TAGLIO_MAX", "NEGAZIONI", "QUANTIFICATORI", "termini", "numeri", "citati", "identificatori",  # it: names
           "controlla", "controlla_modulo"]  # it: names

TAGLIO_MAX = 0.75  # never more than 75% of a text
# written form -> canonical form (`nessuno` and `nessuna` count as `nessun`, `nobody` and `nowhere` as `no`)
NEGAZIONI = {"non": "non", "mai": "mai", "nessun": "nessun", "nessuno": "nessun", "nessuna": "nessun",  # it: words
             "niente": "niente", "nulla": "nulla", "senza": "senza", "tranne": "tranne", "eccetto": "eccetto",  # it: words
             "salvo": "salvo", "né": "né", "neanche": "neanche", "nemmeno": "neanche", "neppure": "neanche",
             "a meno che": "a meno che",  # it: words
             "not": "not", "no": "no", "never": "never", "none": "none", "nothing": "nothing", "without": "without",
             "except": "except", "unless": "unless", "nor": "nor", "neither": "neither", "cannot": "not",
             "nobody": "no", "nowhere": "no", "excluding": "except", "apart from": "except", "aside from": "except",
             "other than": "other than"}
QUANTIFICATORI = {"solo": "solo", "soltanto": "solo", "almeno": "almeno", "al massimo": "al massimo",  # it: words
                  "al più": "al più", "tutti": "tutti", "tutte": "tutti", "ogni": "ogni", "ciascun": "ciascun",  # it: words
                  "ciascuno": "ciascun", "ciascuna": "ciascun", "entrambi": "entrambi", "entrambe": "entrambi",
                  "qualsiasi": "qualsiasi", "qualunque": "qualsiasi", "sempre": "sempre",  # it: words
                  "only": "only", "solely": "only", "exclusively": "only", "at least": "at least", "at most": "at most",
                  "up to": "at most", "all": "all", "every": "every", "everyone": "every", "everybody": "every",
                  "everything": "every", "each": "each", "any": "any", "anyone": "any", "anybody": "any",
                  "anything": "any", "either": "either", "both": "both", "always": "always"}
_SI_NO = re.compile(r"(?<!\w)(sì|si|yes|vero|true)\s*(?:/|o|or)\s*(no|falso|false)(?!\w)", re.IGNORECASE)  # it: words
_NT = re.compile(r"(?<=\w)n['’]t(?!\w)", re.IGNORECASE)
_NUMERO = re.compile(r"\d+(?:[.,]\d+)?")
_CITATI = (re.compile(r"`[^`\n]+`"), re.compile(r"\"[^\"\n]+\""), re.compile(r"«[^»\n]+»"), re.compile(r"“[^”\n]+”"),
           re.compile(r"(?<![\w'])'[^'\n]+'(?![\w'])"))
_PAROLE = re.compile(r"[^\W\d_]+", re.UNICODE)
_IDENTIFICATORI = (  # upper and lower case matter: $_POST is not $_post
    re.compile(r"[a-z][a-z0-9+.\-]*://[^\s,;)\]}'\"«»/]+"),          # php://input, data://... (not "http://" alone)
    re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*(?:->[A-Za-z_][A-Za-z0-9_]*)*"),  # $_POST, $this->db
    re.compile(r"(?<![\w$])[A-Za-z_][A-Za-z0-9_]*(?:::|->)[A-Za-z_][A-Za-z0-9_]*"),  # PDO::exec, obj->x
    re.compile(r"(?<![\w$])[A-Za-z0-9]*_[A-Za-z0-9_]*[A-Za-z0-9](?!\w)|(?<![\w$])_[A-Za-z0-9_]+(?!\w)"),  # snake_case
    re.compile(r"(?<![\w$])[a-z]+[A-Z][A-Za-z0-9]*(?!\w)"),              # camelCase
    re.compile(r"(?<![\w$])[A-Za-z_][A-Za-z0-9_]*(?=\()"),              # function(
)
ITALIANO = {"il", "lo", "la", "gli", "le", "di", "del", "della", "dei", "delle", "che", "è", "per", "con", "un", "una",  # it: words
            "uno", "non", "sono", "questo", "questa", "nel", "nella", "al", "alla", "se", "oppure", "anche", "come",  # it: words
            "quando", "ma", "più"}  # it: words
INGLESE = {"the", "an", "of", "is", "are", "and", "or", "to", "for", "with", "that", "this", "if", "it", "does", "not",
           "be", "from", "by", "when", "only", "any"}
FALSI, VERI = ("falso", "false"), ("vero", "true")


def _basso(testo):
    basso = _SI_NO.sub(" ", (testo or "").lower())  # "sì o no", "yes or no" are meta-instructions, not a negation
    return _NT.sub(" not", basso)


def _trova(testo, parola):
    return re.search(r"(?<!\w)" + re.escape(parola) + r"(?!\w)", testo) is not None


def _conta(testo, parola):
    return len(re.findall(r"(?<!\w)" + re.escape(parola) + r"(?!\w)", testo))


def termini(testo, elenco):
    """Counter of the canonical forms of the words of the list in the text (whole words, same capitals): how many
    times each one appears, because two negations are not worth one."""
    basso = _basso(testo)
    out = Counter()
    for scritta, canonica in elenco.items():
        n = _conta(basso, scritta)
        if n:
            out[canonica] += n
    return out


def numeri(testo):
    """The numbers of the text in the order they appear (outside the {{variables}}: {{var1}} is not a number)."""
    return _NUMERO.findall(VAR_RE.sub(" ", testo or ""))


def citati(testo):
    """The texts between backticks or quotes (with the quotes)."""
    return [m.group(0) for r in _CITATI for m in r.finditer(testo or "")]


def identificatori(testo):
    """The code identifiers of the text (a set, without the {{variables}}): PHP variables, Class::method,
    object->field, snake_case, camelCase, names followed by "(" and addresses with "://"."""
    pulito = VAR_RE.sub(" ", testo or "")
    out = set()
    for r in _IDENTIFICATORI:
        for m in r.finditer(pulito):
            v = m.group(0).rstrip(".:")
            if len(v) >= 2 and not v.isdigit():
                out.add(v)
    return out


def _c_e(testo, ident):
    """The identifier appears whole in the text (not inside a longer word)."""
    return re.search(r"(?<![\w$])" + re.escape(ident) + r"(?![\w])", testo or "") is not None


def _valori(template, domanda):
    """Values and labels not to lose if quoted: those of the question, plus the "code-like" ones (with _ or digits) of
    all the questions."""
    out = set()
    for q in template.get("questions") or []:
        opz = q.get("choices") if q.get("type") == "choice" else q.get("levels") if q.get("type") == "score" else []
        for o in opz or []:
            v = str(o.get("value") if q.get("type") == "choice" else o.get("label") or "").strip()
            if len(v) >= 2 and (q.get("name") == domanda or re.search(r"[_\d]", v)):
                out.add(v)
    return out


def _parole(testo, insieme):
    return sum(1 for p in _PAROLE.findall((testo or "").lower()) if p in insieme)


def controlla(elemento, nuovo, template):
    """None if the proposal respects the constraints, otherwise the reason."""
    prima = elemento["testo"]  # it: key
    if not isinstance(nuovo, str) or not nuovo.strip():
        return t("empty text")
    n, p = len(nuovo.strip()), len(prima.strip())
    if n >= p:
        return t("not shorter than the original")
    if n < (1 - TAGLIO_MAX) * p:
        return t("cut too much (more than {n}%)", n=round(TAGLIO_MAX * 100))
    if VAR_RE.findall(prima) != VAR_RE.findall(nuovo):
        return t("variables {{…}} different or in another order")
    for elenco, persa, aggiunta in ((NEGAZIONI, N_('negation lost: "{word}"'), N_('negation added: "{word}"')),
                                    (QUANTIFICATORI, N_('quantifier lost: "{word}"'), N_('quantifier added: "{word}"'))):
        a, b = termini(prima, elenco), termini(nuovo, elenco)
        if a - b:
            return t(persa, word=sorted(a - b)[0])
        if b - a:
            return t(aggiunta, word=sorted(b - a)[0])
    if numeri(prima) != numeri(nuovo):
        return t("numbers different or in another order")
    valore = elemento.get("valore") if elemento.get("parte") == "descrizione" else None  # it: key
    if isinstance(valore, str) and nuovo.strip() == valore.strip():
        return t("description equal to the value: the program would remove it")
    for c in citati(prima):
        if c not in nuovo:
            return t("quoted text lost: {text}", text=c[:60])
    for x in sorted(identificatori(prima)):
        if not _c_e(nuovo, x):
            return t('code identifier lost or changed: "{name}"', name=x[:60])
    for x in sorted(identificatori(nuovo)):
        if not _c_e(prima, x):
            return t('new code identifier: "{name}"', name=x[:60])
    for v in _valori(template, elemento.get("domanda")):  # it: key
        if _trova(prima.lower(), v.lower()) and not _trova(nuovo.lower(), v.lower()):
            return t('quoted value lost: "{value}"', value=v[:60])
    contrari = FALSI if elemento.get("parte") == "se_vero" else VERI if elemento.get("parte") == "se_falso" else ()
    if any(_trova(_basso(nuovo), c) for c in contrari) and not any(_trova(_basso(prima), c) for c in contrari):
        return t("yes and no swapped")
    for messaggio, insieme in ((N_("language changed (it was Italian)"), ITALIANO),
                               (N_("language changed (it was English)"), INGLESE)):
        if _parole(prima, insieme) >= 3 and _parole(nuovo, insieme) == 0:
            return t(messaggio)
    return None


def _forma(valore):
    """The input without the texts (keys, lists and roles): it must stay the same."""
    if isinstance(valore, str):
        return ""
    if isinstance(valore, list):
        return [_forma(v) for v in valore]
    if isinstance(valore, dict):
        return {k: (v if k == "role" else _forma(v)) for k, v in valore.items()}
    return valore


def _parti(template):
    """Which texts are there (not empty) for every question: instructions, yes/no, descriptions."""
    out = []
    for q in template.get("questions") or []:
        opz = q.get("choices") or q.get("levels") or []
        out.append([bool(q.get("instructions")), bool(q.get("if_true")), bool(q.get("if_false")),
                    [bool(o.get("description")) for o in opz]])
    return out


def controlla_modulo(prima, dopo):
    """None if the shortened module has the same structure as the original, otherwise the reason."""
    if (prima.get("state_format") or "text") != (dopo.get("state_format") or "text"):
        return t("format of the input changed")
    if struttura(prima) != struttura(dopo):
        return t("structure of the module changed (names, types, values, labels, variables or order)")
    if variabili_di([prima.get("input"), prima.get("questions")]) != variabili_di([dopo.get("input"),
                                                                                   dopo.get("questions")]):
        return t("variables changed")
    if _forma(prima.get("input")) != _forma(dopo.get("input")):
        return t("shape of the input changed")
    if _parti(prima) != _parti(dopo):
        return t("a text has disappeared or appeared")
    return None
