"""Browser block: opens a page in Chrome on the PC, like a Chrome used by hand but without your session
(minimized window, new temporary profile, user agent of Chrome itself), does the written actions (clicks,
typing, keys, scrolling, waits) and reads the page: title, text, HTML, fields chosen with the CSS selectors,
a JS expression, a screenshot.

Only one Chrome for the whole program (browser_chrome.POOL): the rows of a CSV and the flows reuse it, each one
with a clean context (no shared cookies). The network follows the rule of the HTTP block: the home network only
with the permission, never LM Studio nor the program. Outputs: status, ok, titolo, url, then testo, html, js,
screenshot and one for every extraction."""
import json
import re
import time
from urllib.parse import quote, urlsplit

from lingua import N_, request, t, tn

from . import browser_chrome, browser_scheda, comune

TYPE, TITLE = "browser", "browser"
LENIENT = BRANCHES = False
THREADED = True    # seconds of work: the engine runs it in its thread pool, like HTTP
WAITS = ("load", "idle", "selector", "ms")
ACTIONS = ("click", "type", "key", "scroll", "wait")
ACTION_TEXT = {"click": N_("click##action"), "type": N_("type##action"), "key": N_("key##action"),
               "scroll": N_("scroll##action"), "wait": N_("wait##action")}
KEYS = tuple(browser_scheda.KEYS)
SCROLL_TO = ("pagina", "fondo")  # it: stored values
SHOTS = ("", "viewport", "full")
FIXED = ("status", "ok", "titolo", "url")  # it: output names
RESERVED = ("status", "ok", "titolo", "url", "testo", "html", "js", "screenshot", "avviso")  # it: output names
URL_MAX, SELECTOR_MAX, TEXT_MAX_ACTION, JS_MAX = 2000, 500, 5000, 5000
ACTIONS_MAX, EXTRACT_MAX = 30, 50   # with all: at most 1000 elements per extraction (browser_scheda)
TIMEOUT_DEFAULT, TIMEOUT_MAX = 30, 120
WAIT_MS_DEFAULT, WAIT_MS_MAX, ACTION_MS_MAX = 1000, 60000, 30000
VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:\|\s*([A-Za-z0-9_]+)\s*)?\}\}")  # like HTTP_VAR_RE
ANY_RE = re.compile(r"\{\{([^{}]*)\}\}")
VAR_OK_RE = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:\|\s*([A-Za-z0-9_]+)\s*)?")
BAD_SCHEME_RE = re.compile(r"\s*(file|chrome|chrome-extension|chrome-untrusted|about|data|javascript|view-source|blob|ftp|"
                           r"wss?|devtools|edge|filesystem)\s*:", re.I)
MB = comune.TEXT_MAX // (1024 * 1024)


def _intero(value, default, low, high):
    """Integer within the limits (outside: the limit); not a number, "inf" and 1e999: the default value."""
    try:
        return min(max(int(float(value)), low), high) if value not in (None, "") else default
    except (TypeError, ValueError, OverflowError):
        return default


def _flag(n, key, default):
    return default if n.get(key) is None else comune.flag(n.get(key))


def _action(a):
    if not isinstance(a, dict):
        raise ValueError(t("Browser: every action is an object {do, selector, text, key, ms, to}"))
    do = str(a.get("do") or "").strip().lower()
    if do not in ACTIONS:
        raise ValueError(t('Browser: unknown action "{action}" ({actions})', action=do, actions=', '.join(ACTIONS)))
    key = str(a.get("key") or "").strip()
    if key and key not in KEYS:
        raise ValueError(t('Browser: unknown key "{key}" ({keys})', key=key, keys=', '.join(KEYS)))
    to = str(a.get("to") or "pagina").strip().lower()  # it: stored value
    return {"do": do, "selector": str(a.get("selector") or "")[:SELECTOR_MAX],
            "text": str(a.get("text") or "")[:TEXT_MAX_ACTION], "key": key,
            "ms": _intero(a.get("ms"), 0, 0, ACTION_MS_MAX), "to": to if to in SCROLL_TO else "pagina"}  # it: stored value


def _extract(e):
    if isinstance(e, (list, tuple)) and len(e) in (2, 3):
        e = {"name": e[0], "selector": e[1], "attr": e[2] if len(e) == 3 else ""}
    if not isinstance(e, dict):
        raise ValueError(t("Browser: every value to read is {name, selector, attr, all} or [name, selector, attribute]"))
    return {"name": str(e.get("name") or "").strip(), "selector": str(e.get("selector") or "")[:SELECTOR_MAX],
            "attr": str(e.get("attr") or "").strip()[:100], "all": comune.flag(e.get("all"))}


def clean(n):
    wait = str(n.get("wait") or "load").strip().lower()
    if wait not in WAITS:
        raise ValueError(t("Browser: invalid wait ({waits})", waits=', '.join(WAITS)))
    shot = n.get("screenshot") or ""
    shot = "" if shot is False else str(shot).strip().lower()
    if shot not in SHOTS:
        raise ValueError(t("Browser: invalid screenshot (none, viewport or full)"))
    actions = n.get("actions") or []
    if not isinstance(actions, list) or len(actions) > ACTIONS_MAX:
        raise ValueError(t("Browser: the actions are a list (at most {n})", n=ACTIONS_MAX))
    extract = n.get("extract") or []
    if isinstance(extract, dict):  # {name: selector} or {name: [selector, attribute]}
        extract = [[k, *(v if isinstance(v, (list, tuple)) else [v])] for k, v in extract.items()]
    if not isinstance(extract, list) or len(extract) > EXTRACT_MAX:
        raise ValueError(t("Browser: the values to read are a list (at most {n})", n=EXTRACT_MAX))
    return {"url": str(n.get("url") or "")[:URL_MAX], "wait": wait,
            "wait_selector": str(n.get("wait_selector") or "")[:SELECTOR_MAX],
            "wait_ms": _intero(n.get("wait_ms"), WAIT_MS_DEFAULT, 0, WAIT_MS_MAX),
            "timeout": _intero(n.get("timeout"), TIMEOUT_DEFAULT, 1, TIMEOUT_MAX),
            "actions": [_action(a) for a in actions], "extract": [_extract(e) for e in extract],
            "text": _flag(n, "text", True), "html": _flag(n, "html", False), "js": str(n.get("js") or "")[:JS_MAX * 4],
            "screenshot": shot, "light": _flag(n, "light", True), "values": comune.fixed_values(n.get("values"), "Browser")}


def _texts(node):
    """Texts with {{variables}}: the address, then selector and text of every action."""
    out = [node.get("url") or ""]
    for a in node.get("actions") or []:
        out += [a.get("selector") or "", a.get("text") or ""]
    return out


def inputs(node):
    names = []
    for text in _texts(node):
        names.extend(n for n in (m.group(1) for m in VAR_RE.finditer(text)) if n not in names)
    return names


def outputs(node, sources):
    out = {"status": ("number", None), "ok": comune.BOOL, "titolo": ("text", None),  # it: output names
           "url": ("text", None)}
    if node.get("text"):
        out["testo"] = ("text", None)  # it: output name
    if node.get("html"):
        out["html"] = ("text", None)
    if str(node.get("js") or "").strip():
        out["js"] = ("text", None)
    if node.get("screenshot"):
        out["screenshot"] = ("image", None)
    for e in node.get("extract") or []:
        if e["name"]:
            out.setdefault(e["name"], ("text", None))
    return out


def riempi_url(url, valori):
    """Address with the {{variables}}: {{name}} at the start as it is (it contains the scheme), elsewhere encoded for
    the URL; {{name|url}} always encoded, {{name|raw}} never."""
    def one(m):
        value, filt = str(valori.get(m.group(1), "")), m.group(2)
        if filt == "raw" or (m.start() == 0 and not filt):
            return value
        return quote(value, safe="")
    return VAR_RE.sub(one, url)


def _riempi(text, valori):
    """Selectors and texts of the actions: the variables as they are."""
    return VAR_RE.sub(lambda m: str(valori.get(m.group(1), "")), text)


def _check_vars(text, title, where, allowed, result):
    for m in ANY_RE.finditer(text):
        inner = m.group(1).strip()
        ok = VAR_OK_RE.fullmatch(m.group(1))
        if not ok:
            result.append(("error", t('{name}: "{{{{{variable}}}}}" {where} is not a valid variable (letters, numbers '
                                      "and _, e.g. {{{{text}}}} or {{{{text|raw}}}})", name=title, variable=inner,
                                      where=where)))
        elif ok.group(2) and ok.group(2) not in allowed:
            valori = {"name": title, "encoding": ok.group(2), "where": where}
            result.append(("error", t('{name}: encoding "{encoding}" {where} is not allowed (use {allowed})',
                                      allowed=f" {t('or')} ".join(allowed), **valori) if allowed else
                           t('{name}: encoding "{encoding}" {where} is not allowed (in the actions the variables go without '
                             "an encoding)", **valori)))


def check(node, title, sources, fixed, fields):
    result = []
    url = (node.get("url") or "").strip()
    if not url:
        result.append(("error", t("{name}: write the address of the page to open", name=title)))
    elif BAD_SCHEME_RE.match(url):
        result.append(("error", t("{name}: only http:// and https:// pages: file://, chrome://, about:, data:, "
                                  "javascript: and similar are not allowed", name=title)))
    elif not (re.match(r"https?://[^/\s]", url, re.I) or re.match(r"\{\{", url)):
        result.append(("error", t("{name}: the address must start with http:// or https:// (or with a {{{{variable}}}} "
                                  "that contains it)", name=title)))
    _check_vars(node.get("url") or "", title, t("in the address"), ("url", "raw"), result)
    for i, a in enumerate(node.get("actions") or [], 1):
        for text in (a.get("selector") or "", a.get("text") or ""):
            _check_vars(text, title, t("in action {n}", n=i), (), result)
    comune.check_sources(inputs(node), title, sources, fixed, fields, result)
    if node.get("wait") == "selector" and not (node.get("wait_selector") or "").strip():
        result.append(("error", t("{name}: write the selector of the element to wait for (e.g. #results, .price)",
                                  name=title)))
    for i, a in enumerate(node.get("actions") or [], 1):
        label = t("{name}: action {n} ({action})", name=title, n=i, action=t(ACTION_TEXT[a['do']]))
        if a["do"] == "click" and not a["selector"].strip():
            result.append(("error", t("{action}: write the selector of the element to click", action=label)))
        elif a["do"] == "key" and a["key"] not in KEYS:
            result.append(("error", t("{action}: choose the key ({keys})", action=label, keys=', '.join(KEYS))))
        elif a["do"] == "wait" and not a["ms"] and not a["selector"].strip():
            result.append(("error", t("{action}: write how many milliseconds to wait or the selector of the element",
                                      action=label)))
    seen = set()
    for e in node.get("extract") or []:
        name = e["name"]
        if not comune.NAME_RE.match(name):
            result.append(("error", t('{name}: the name "{value}" of a value to read must have only letters, numbers and '
                                      "_, without spaces and without a number at the start", name=title, value=name)))
        elif name in RESERVED:
            result.append(("error", t("{name}: {value} is already an output of the block, choose another name for the "
                                      "value to read", name=title, value=name)))
        elif name in seen:
            result.append(("error", t("{name}: there are two values to read {value}, the names must be different",
                                      name=title, value=name)))
        elif not e["selector"].strip():
            result.append(("error", t("{name}: write the selector of {value} (e.g. h1, .price, #title, a.link)",
                                      name=title, value=name)))
        seen.add(name)
    if len(node.get("js") or "") > JS_MAX:
        result.append(("error", t("{name}: the JS expression is too long (at most {n} characters)", name=title,
                                  n=JS_MAX)))
    if node.get("screenshot") == "full":
        result.append(("warning", t("{name}: screenshot of the whole page: a large image, slower to take and to send",
                                    name=title)))
    if not browser_chrome.trova():
        result.append(("warning", t("{name}: Chrome is not installed on this PC (nor Edge): the block will fail: install "
                                    "Google Chrome", name=title)))
    if url:
        reads = [w for w, on in ((t("the text"), node.get("text")), (t("the HTML"), node.get("html")),
                                 (t("the result of the JS"), (node.get("js") or "").strip()),
                                 (t("a screenshot"), node.get("screenshot"))) if on]
        n = len(node.get("extract") or [])
        if n:
            reads.append(tn("{n} value with the selectors", "{n} values with the selectors", n))
        result.append(("info", t("{name}: it opens {url} in Chrome on the PC (minimized window, temporary profile, without "
                                 "your session)", name=title, url=url[:80])
                       + (t("; it reads {what}", what=", ".join(reads)) if reads else "")))
    if node.get("screenshot") and node.get("light"):
        result.append(("info", t("{name}: with the screenshot the images are loaded anyway", name=title)))
    return result


def _js_value(value):
    """Result of the JS as a value on the wire: texts and numbers as they are, sì/no, objects as compact JSON."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return comune.SI if value else comune.NO
    if isinstance(value, float) and value.is_integer() and abs(value) <= 2 ** 53:
        return int(value)
    if isinstance(value, int) and abs(value) > 2 ** 53:
        return str(value)
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _taglia(value, what, avvisi):
    if isinstance(value, str) and len(value) > comune.TEXT_MAX:
        avvisi.append(t("{what} longer than {mb} MB: only the first MB travels on the wire", what=what, mb=MB))
        return value[:comune.TEXT_MAX]
    return value


def run(node, arrived, sources, ctx=None):
    ctx = ctx or {}
    log = ctx.get("log") or (lambda message: None)
    valori = {nome: comune.testo(arrived.get(nome, "")) for nome in inputs(node)}
    url = riempi_url((node.get("url") or "").strip(), valori)
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        parts, host = None, None
    if not parts or parts.scheme not in ("http", "https") or not host:
        raise ValueError(t("invalid address: {url} (it needs http:// or https://)", url=url[:120]))
    t0 = time.monotonic()
    tempo = node.get("timeout") or TIMEOUT_DEFAULT
    luce = bool(node.get("light")) and not node.get("screenshot")
    try:
        with browser_chrome.POOL.scheda(ctx, luce=luce) as s:
            fino = time.monotonic() + tempo  # the time counts from the opening of the tab
            s.naviga(url, node.get("wait") or "load", node.get("wait_selector") or "", node.get("wait_ms") or 0, fino, tempo)
            for i, a in enumerate(node.get("actions") or [], 1):
                s.controlla_annullo()
                s.azione(i, {**a, "selector": _riempi(a.get("selector") or "", valori), "text": _riempi(a.get("text") or "", valori)},
                         fino)
            letto = s.leggi(node.get("text"), node.get("html"), [e for e in node.get("extract") or [] if e["name"]], fino)
            risultato_js = s.js(node["js"], valori, fino) if str(node.get("js") or "").strip() else None
            shot = s.screenshot(node["screenshot"] == "full", fino) if node.get("screenshot") else None
            status, avvisi = s.status, list(s.avvisi)
    except ValueError as exc:
        with request(None):  # the log is the owner's: the program's language
            log(t("[public] Browser {host}: {error}", host=host, error=exc))
        raise
    except Exception as exc:  # noqa: BLE001 - only ValueError comes out of the block (the engine catches that one)
        with request(None):
            log(t("[public] Browser {host}: {error}", host=host, error=repr(exc)))
        raise ValueError(t("browser error: {error}", error=exc)) from None
    status = status if isinstance(status, int) else 0
    out = {"status": status, "ok": comune.SI if 200 <= status < 300 else comune.NO,
           "titolo": str(letto.get("titolo") or "")[:comune.TEXT_MAX],  # it: output name
           "url": str(letto.get("url") or "")[:comune.TEXT_MAX]}
    if node.get("text"):
        out["testo"] = _taglia(str(letto.get("testo") or ""), t("text of the page"), avvisi)  # it: output name
    if node.get("html"):
        out["html"] = _taglia(str(letto.get("html") or ""), t("HTML of the page"), avvisi)
    if risultato_js is not None or str(node.get("js") or "").strip():
        out["js"] = _taglia(_js_value(risultato_js), t("result of the JS"), avvisi)
    if node.get("screenshot"):
        out["screenshot"] = shot or ""
    estratti = letto.get("estr") or {}
    for e in node.get("extract") or []:
        if not e["name"] or e["name"] in out:
            continue
        value = estratti.get(e["name"], [] if e["all"] else "")
        if isinstance(value, list):
            value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        out[e["name"]] = _taglia(str(value), e["name"], avvisi)
    if avvisi:
        out["avviso"] = "; ".join(dict.fromkeys(avvisi))
    with request(None):
        log(t("[public] Browser {host} -> {status} ({ms} ms)", host=host, status=status,
              ms=round((time.monotonic() - t0) * 1000)))
    return out


def row(node, title, res):
    o = res.get("outputs") or {}
    out = {f"{title}.stato": comune.stato(res), f"{title}.status": o.get("status", ""), f"{title}.ok": o.get("ok", ""),
           f"{title}.titolo": str(o.get("titolo", ""))[:500], f"{title}.url": str(o.get("url", ""))[:500]}
    for name in outputs(node, {}):
        if name in FIXED:
            continue
        value = o.get(name, "")
        if name == "screenshot":  # never the data URL in the CSV: only its size
            b64 = str(value).partition(",")[2]
            peso = max(1, round(len(b64) * 3 / 4 / 1024))
            out[f"{title}.{name}"] = f"immagine {peso} KB" if b64 else ""  # it: stored value
        else:
            out[f"{title}.{name}"] = value if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)[:500]
    return out
