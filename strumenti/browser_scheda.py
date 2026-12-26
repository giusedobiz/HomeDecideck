"""A tab of the Browser block: an isolated context (its own cookies, storage and cache, like a new incognito
window) with only one tab, minimized, in the shared Chrome of the process (browser_chrome.POOL).

The waits are driven by the events of Chrome (life cycle of the page, navigations), never fixed pauses except
the ones requested ("wait N ms"). The commands of the preparation go in a pipeline: they are all sent, then the
responses are awaited. Every expected error becomes a ValueError with a readable message."""
import json
import queue
import threading
import time
from urllib.parse import urlsplit

from lingua import N_, t

from . import browser_cdp, comune

GIRO = 0.25                           # seconds: how often, while waiting for the page, to check whether the flow was stopped
LARGHEZZA, ALTEZZA = 1280, 800        # area of the page (the same with any scale of the screen)
FINESTRA = (1280, 900)
SHOT_MAX = 4 * 1024 * 1024            # data URL of the screenshot: beyond it a lower quality is tried, then it is discarded
SHOT_ALTEZZA_MAX = 10000              # whole page: at most 10,000 pixels high
PREPARA_TIMEOUT = 10                  # seconds for the opening and closing commands (outside the time of the block)
LETTURA_EXTRA = 5                     # seconds granted to the final reads even when the time is over
RISERVA_IDLE = 2                      # waiting for the network to be idle: this margin is left for reading
BLOCCATE = ("Image", "Font", "Media")  # light page: resources not needed for text and fields
FETCH_LUCE = {"patterns": [{"resourceType": r, "requestStage": "Request"} for r in BLOCCATE]}
# iframes of other sites (in their own processes, where Page.addScriptToEvaluateOnNewDocument of the tab does not
# reach): attached while paused, they receive the same NIENTE_FINESTRE script and the light page before starting (see
# Scheda._figlio)
AUTO_IFRAME = {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True, "filter": [{"type": "iframe"}]}

ERRORI_RETE = {
    "net::ERR_NAME_NOT_RESOLVED": N_("address not found"),
    "net::ERR_NAME_RESOLUTION_FAILED": N_("address not found"),
    "net::ERR_CONNECTION_REFUSED": N_("connection refused"),
    "net::ERR_CONNECTION_TIMED_OUT": N_("the server does not respond"),
    "net::ERR_TIMED_OUT": N_("the server does not respond"),
    "net::ERR_CONNECTION_RESET": N_("connection interrupted by the server"),
    "net::ERR_CONNECTION_CLOSED": N_("connection closed by the server"),
    "net::ERR_EMPTY_RESPONSE": N_("the server sent nothing"),
    "net::ERR_ADDRESS_UNREACHABLE": N_("unreachable address"),
    "net::ERR_INTERNET_DISCONNECTED": N_("the PC is not connected to the Internet"),
    "net::ERR_TOO_MANY_REDIRECTS": N_("too many redirects"),
    "net::ERR_SSL_PROTOCOL_ERROR": N_("error in the secure connection (TLS)"),
    "net::ERR_BLOCKED_BY_CLIENT": N_("page blocked"),
    "net::ERR_BLOCKED_BY_RESPONSE": N_("the site does not allow the page to be opened like this"),
    "net::ERR_UNSAFE_PORT": N_("port not allowed by Chrome"),
    "net::ERR_INVALID_URL": N_("invalid address"),
    "net::ERR_UNSAFE_REDIRECT": N_("redirect to an address that is not allowed (file://, chrome://, data: and similar)"),
    "net::ERR_INVALID_AUTH_CREDENTIALS": N_("the site asks for a user name and password"),
    "net::ERR_ABORTED": N_("the server did not send a page to show (e.g. response 204) or the navigation was canceled"),
}
DOWNLOAD = N_("the page is a file to download: downloads are off")


class NonRisponde(ValueError):
    """Chrome did not answer a command in time: maybe it is stuck (the pool checks it and restarts it)."""

class ChromeChiuso(ValueError):
    """Chrome closed while a page was open."""
    def __init__(self):
        super().__init__(t("Chrome closed while the page was open"))


# waits for an element (that exists and is visible, if vis): MutationObserver plus a check every 50 ms, never
# requestAnimationFrame (with the window minimized it may not run). null if it does not arrive within ms.
_ATTENDI = """const __attendi = (sel, ms, vis) => new Promise((ok, ko) => {
  const trova = () => { const e = document.querySelector(sel); return e && (!vis || e.getClientRects().length) ? e : null; };
  let el;
  try { el = trova(); } catch (e) { return ko(e); }
  if (el || ms <= 0) return ok(el);
  let fatto = false, obs = null, t = 0, s = 0;
  const fine = v => { if (fatto) return; fatto = true; if (obs) obs.disconnect(); clearInterval(t); clearTimeout(s); ok(v); };
  const prova = () => { try { const e = trova(); if (e) fine(e); } catch (e) { fine(null); } };
  obs = new MutationObserver(prova);
  obs.observe(document, {childList: true, subtree: true, attributes: true, characterData: true});
  t = setInterval(prova, 50);
  s = setTimeout(() => fine(null), ms);
});
const __cerca = async (sel, ms, vis) => {
  let el;
  try { el = await __attendi(sel, ms, vis); } catch (e) { return [null, "selettore"]; }
  if (el) return [el, null];
  return [null, document.querySelector(sel) ? "invisibile" : "manca"];
};
"""  # it: JavaScript code

# in every document, before the scripts of the page: no new windows or tabs (a new tab would bring the minimized
# window to the front). window.open answers like the popup blocker of Chrome (null); links and forms
# with target=_blank (also from <base target>) open in the same tab, as if the click followed them. The real click
# of the actions gives the page the "user gesture": full screen and picture-in-picture would bring the window
# in front of the user (refused as when the permission is denied), window.print() would block the page (it does nothing).
NIENTE_FINESTRE = """(() => {
  const def = (o, k, f) => { try { if (o && k in o) Object.defineProperty(o, k, {value: f, writable: true, configurable: true}); } catch (e) {} };
  const no = () => Promise.reject(new DOMException("Permissions check failed", "NotAllowedError"));
  def(window, "open", function open() { return null; });
  def(window, "print", function print() {});
  def(Element.prototype, "requestFullscreen", function requestFullscreen() { return no(); });
  def(Element.prototype, "webkitRequestFullscreen", function webkitRequestFullscreen() {});
  def(Element.prototype, "webkitRequestFullScreen", function webkitRequestFullScreen() {});
  if (window.HTMLVideoElement) def(HTMLVideoElement.prototype, "requestPictureInPicture", function requestPictureInPicture() { return no(); });
  if (window.DocumentPictureInPicture) def(DocumentPictureInPicture.prototype, "requestWindow", function requestWindow() { return no(); });
  const nuova = t => { t = String(t || "").trim().toLowerCase(); if (!t || t === "_self" || t === "_top" || t === "_parent") return false;
    try { return !document.querySelector('iframe[name="' + CSS.escape(t) + '"], frame[name="' + CSS.escape(t) + '"]'); } catch (e) { return true; } };
  const base = () => { const b = document.querySelector("base[target]"); return b ? b.getAttribute("target") : ""; };
  addEventListener("click", ev => {
    const a = ev.target && ev.target.closest ? ev.target.closest("a[href], area[href]") : null;
    if (a && nuova(a.getAttribute("target") || base())) a.setAttribute("target", "_self");
  }, true);
  addEventListener("submit", ev => {
    const f = ev.target, s = ev.submitter;
    if (s && s.getAttribute && nuova(s.getAttribute("formtarget"))) s.setAttribute("formtarget", "_self");
    if (f && f.getAttribute && nuova(f.getAttribute("target") || base())) f.setAttribute("target", "_self");
  }, true);
})();"""  # it: JavaScript code

_LEGGI = """(() => {
  const MAX = %(max)d, spec = %(spec)s, out = {titolo: document.title || "", url: location.href, estr: {}};
  try { const n = performance.getEntriesByType("navigation")[0]; out.stato = n && n.responseStatus || 0; } catch (e) { out.stato = 0; }
  if (%(testo)s) out.testo = String((document.body || document.documentElement || {}).innerText || "").slice(0, MAX + 1);
  if (%(html)s) out.html = String(document.documentElement ? document.documentElement.outerHTML : "").slice(0, MAX + 1);
  const val = (el, attr) => {
    if (attr === "") return String(el.innerText ?? el.textContent ?? "").trim();
    if (attr === "html") return el.outerHTML;
    if (attr === "value") return String(el.value ?? el.getAttribute("value") ?? "");
    if ((attr === "href" || attr === "src") && typeof el[attr] === "string") return el[attr];
    return el.getAttribute(attr) ?? "";
  };
  for (const [name, sel, attr, all] of spec) {
    let els;
    try { els = all ? Array.from(document.querySelectorAll(sel)).slice(0, 1000) : [document.querySelector(sel)].filter(Boolean); }
    catch (e) { out.errore = sel; return out; }
    if (!all) { out.estr[name] = els.length ? String(val(els[0], attr)).slice(0, MAX + 1) : ""; continue; }
    const lista = []; let tot = 0;
    for (const el of els) { const v = String(val(el, attr)); tot += v.length + 3; if (tot > MAX + 1) { lista.push(v.slice(0, MAX)); break; } lista.push(v); }
    out.estr[name] = lista;
  }
  return out;
})()"""  # it: JavaScript code


class Scheda:
    """A context and a tab. naviga, azione, leggi, js, screenshot; chiudi() frees everything (popups too).
    State: status (HTTP code of the document), avvisi (texts for the avviso output), loader (current navigation)."""

    dopo_apertura = None   # hook for the tests: fn(scheda) after the preparation

    def __init__(self, conn, filtro=None, luce=False):
        self.conn, self.filtro = conn, filtro
        self.contesto = self.target = self.session = None
        self.status, self.avvisi, self.loader = None, [], None
        self.finestra = None
        self._coda = None
        self._visti = set()          # (loader, life cycle event) that arrived
        self._nav = False            # navigation requested by the last action (click, key)
        self._navigato = False       # ... and already confirmed (frameNavigated of the main frame)
        self._fermata = False        # loading ended without a new page (navigation canceled)
        self._host_doc = None        # host of the last document requested (also after the redirects)
        self._doc_ids = set()        # requests of the documents of the main frame
        self._fallita = None         # network error of the last failed navigation (Chrome shows its own error page)
        self._download = False
        self._errore_fatale = None
        self._tempo = 30             # seconds of the block, for the messages
        self._loader_prima = None    # page before the current action
        self._inizio_azione = 0.0    # when it started (for the reason of a refusal of the filter)
        self._luce = luce
        self._figli = set()          # sessions of the attached iframes of other sites (setAutoAttach)
        self.annullato = lambda: False  # the flow was stopped (the pool sets it): checked at every wait
        try:
            self._apri(luce)
        except BaseException:
            self.chiudi()
            raise

    # ------------------------------------------------------------ opening and closing
    def _apri(self, luce):
        c, t = self.conn, PREPARA_TIMEOUT
        params = {"disposeOnDetach": True}
        if self.filtro is not None:
            params.update(proxyServer=f"socks5://127.0.0.1:{self.filtro.porta}", proxyBypassList="<-loopback>")
        with self._errori():
            self.contesto = c.chiama("Target.createBrowserContext", params, timeout=t)["browserContextId"]
            r_dl = c.invia("Browser.setDownloadBehavior", {"behavior": "deny", "browserContextId": self.contesto})
            r_tg = c.invia("Target.createTarget", {"url": "about:blank", "browserContextId": self.contesto, "newWindow": True,
                                                   "background": True, "windowState": "minimized",
                                                   "width": FINESTRA[0], "height": FINESTRA[1]})
            self.target = r_tg.risultato(t)["targetId"]
            r_dl.risultato(t)
            r_win = c.invia("Browser.getWindowForTarget", {"targetId": self.target})
            r_at = c.invia("Target.attachToTarget", {"targetId": self.target, "flatten": True})
            self.session = r_at.risultato(t)["sessionId"]
            self._coda = c.eventi(self.session)
            c.gestore(self.session, self._gestore)
            try:
                win = r_win.risultato(t)
            except browser_cdp.CDPErrore:
                win = None
            attese = []
            if win and (win.get("bounds") or {}).get("windowState") != "minimized":  # older Chrome or Edge
                attese.append(c.invia("Browser.setWindowBounds", {"windowId": win["windowId"], "bounds": {"windowState": "minimized"}}))
            self.finestra = dict((win or {}).get("bounds") or {})
            s = self.session
            comandi = [("Page.enable", {}), ("Network.enable", {}), ("Inspector.enable", {}),
                       ("Page.addScriptToEvaluateOnNewDocument", {"source": NIENTE_FINESTRE}),
                       ("Page.setLifecycleEventsEnabled", {"enabled": True}),
                       ("Emulation.setFocusEmulationEnabled", {"enabled": True}),  # hasFocus like a tab in the foreground
                       ("Emulation.setDeviceMetricsOverride", {"width": LARGHEZZA, "height": ALTEZZA,
                                                               "deviceScaleFactor": 1, "mobile": False})]
            if luce:
                comandi.append(("Fetch.enable", FETCH_LUCE))
            attese += [c.invia(m, p, s) for m, p in comandi]
            iframe = c.invia("Target.setAutoAttach", AUTO_IFRAME, s)
            # a "screencast" that is never confirmed: the window stays minimized but Chrome draws the page as if visible
            # (visibilityState visible, rAF, scroll events, IntersectionObserver and immediate screenshots); no
            # frame really arrives (the first one waits for a confirmation we do not send). Optional.
            ripresa = c.invia("Page.startScreencast", {"format": "jpeg", "quality": 1, "maxWidth": 8, "maxHeight": 8,
                                                       "everyNthFrame": 100000}, s)
            for a in attese:
                a.risultato(t)
            try:
                iframe.risultato(t)
            except browser_cdp.CDPErrore:  # Chrome or Edge without the filter by type: all the children (workers too)
                try:
                    c.chiama("Target.setAutoAttach", {k: v for k, v in AUTO_IFRAME.items() if k != "filter"}, s, timeout=t)
                except browser_cdp.CDPErrore:
                    pass
            try:
                ripresa.risultato(t)
            except browser_cdp.CDPErrore:
                pass
        if Scheda.dopo_apertura:
            Scheda.dopo_apertura(self)

    def chiudi(self):
        """Closes the context (windows and popups included). It never raises."""
        c = self.conn
        if self.contesto:
            try:
                c.chiama("Target.disposeBrowserContext", {"browserContextId": self.contesto}, timeout=PREPARA_TIMEOUT)
            except Exception:  # noqa: BLE001 - Chrome already closed or context already gone
                pass
            self.contesto = None
        if self.session:
            c.dimentica(self.session)
        for sid in list(self._figli):
            c.dimentica(sid)
        self._figli.clear()

    # ------------------------------------------------------------ events
    def _subito(self, m, method, p):
        """Events of the tab and of its iframes that are answered at once (True if handled): requests to block,
        alert windows, iframes of other sites attached or detached."""
        sid = m.get("sessionId") or self.session
        if method == "Fetch.requestPaused":  # light page: images, fonts and media are not requested
            self.conn.invia("Fetch.failRequest", {"requestId": p.get("requestId"), "errorReason": "BlockedByClient"},
                            sid, risposta=False)
            return True
        if method == "Page.javascriptDialogOpening":  # alert, confirm, prompt: never a page that is stuck
            self.conn.invia("Page.handleJavaScriptDialog", {"accept": p.get("type") in ("alert", "beforeunload")},
                            sid, risposta=False)
            return True
        if method == "Target.attachedToTarget":
            self._figlio(p)
            return True
        if method == "Target.detachedFromTarget" and p.get("sessionId") not in (None, self.session):  # an iframe
            self._figli.discard(p.get("sessionId"))
            self.conn.dimentica(p.get("sessionId"))
            return True
        return False

    def _figlio(self, p):
        """Iframe of another site attached while paused (AUTO_IFRAME): it resumes after receiving the NIENTE_FINESTRE
        script (full screen requested there would bring the minimized window to the front, also after the click),
        the light page and the attachment of its own iframes. In a thread: the reader cannot wait for responses."""
        sid = p.get("sessionId")
        if not sid:
            return
        self._figli.add(sid)
        self.conn.gestore(sid, self._gestore_figlio)
        tipo = (p.get("targetInfo") or {}).get("type")
        threading.Thread(target=self._prepara_figlio, args=(sid, tipo), name="browser-iframe", daemon=True).start()

    def _prepara_figlio(self, sid, tipo):
        c = self.conn
        try:
            if tipo == "iframe":  # without Page.enable the script does not reach the document of the iframe (Chrome 155)
                attese = [c.invia("Page.enable", {}, sid),
                          c.invia("Page.addScriptToEvaluateOnNewDocument", {"source": NIENTE_FINESTRE}, sid),
                          c.invia("Target.setAutoAttach", AUTO_IFRAME, sid)]
                if self._luce:
                    attese.append(c.invia("Fetch.enable", FETCH_LUCE, sid))
                for a in attese:
                    try:
                        a.risultato(PREPARA_TIMEOUT)
                    except browser_cdp.CDPErrore:
                        pass
        except (browser_cdp.Chiusa, TimeoutError):
            pass
        finally:
            try:  # always: an iframe (or a worker) attached while paused would stay stuck
                c.invia("Runtime.runIfWaitingForDebugger", None, sid, risposta=False)
            except browser_cdp.Chiusa:
                pass

    def _gestore_figlio(self, m):
        """Events of an attached iframe: only the ones to handle at once, the rest is discarded."""
        self._subito(m, m.get("method"), m.get("params") or {})
        return True

    def _gestore(self, m):
        """In the reader thread: answers at once what cannot wait, discards the events that are not needed."""
        method, p = m.get("method"), m.get("params") or {}
        if self._subito(m, method, p):
            return True
        main = self.target
        if method == "Page.lifecycleEvent":
            return p.get("frameId") != main
        if method in ("Page.frameRequestedNavigation", "Page.frameStartedNavigating", "Page.frameStoppedLoading",
                      "Page.navigatedWithinDocument"):
            return p.get("frameId") != main
        if method == "Page.frameNavigated":
            return (p.get("frame") or {}).get("id") != main
        if method in ("Network.responseReceived", "Network.requestWillBeSent"):
            return p.get("type") != "Document" or p.get("frameId") != main
        if method == "Network.loadingFailed":  # without frameId: it is recognized by the request (_registra)
            return p.get("type") != "Document"
        return method not in ("Inspector.targetCrashed", "Inspector.detached", "Target.detachedFromTarget",
                              "Page.downloadWillBegin", browser_cdp.CHIUSA)

    def _registra(self, m):
        method, p = m.get("method"), m.get("params") or {}
        if method == "Page.lifecycleEvent":
            self._visti.add((p.get("loaderId"), p.get("name")))
            if p.get("name") == "init":
                self.loader = p.get("loaderId")
        elif method == "Network.responseReceived":
            status = (p.get("response") or {}).get("status")
            if isinstance(status, int):
                self.status = status
        elif method == "Network.requestWillBeSent":
            self._host_doc = _host((p.get("request") or {}).get("url"))
            self._doc_ids.add(p.get("requestId"))
        elif method == "Network.loadingFailed":
            if p.get("requestId") in self._doc_ids and p.get("errorText") not in (None, "net::ERR_ABORTED"):
                self._fallita = p["errorText"]
        elif method == "Page.frameRequestedNavigation":
            if p.get("disposition", "currentTab") == "currentTab":
                self._nav = True
        elif method == "Page.frameStartedNavigating":
            self._nav = True
        elif method == "Page.frameNavigated":
            self._navigato = True
            self.loader = (p.get("frame") or {}).get("loaderId") or self.loader
        elif method == "Page.frameStoppedLoading":
            if self._nav and not self._navigato:
                self._fermata = True
        elif method == "Page.navigatedWithinDocument":  # only the anchor or pushState: no new page to wait for
            self._fermata = True
        elif method == "Page.downloadWillBegin":
            self._download = True
        elif method == "Inspector.targetCrashed":
            self._errore_fatale = t("the page crashed (crash of the tab)")
        elif method in ("Inspector.detached", "Target.detachedFromTarget"):
            self._errore_fatale = self._errore_fatale or t("the tab was closed")
        elif method == browser_cdp.CHIUSA:
            self._errore_fatale = t("Chrome closed while the page was open")
        if self._errore_fatale:
            raise ValueError(self._errore_fatale)

    def _svuota(self):
        """Processes the events that have already arrived, without waiting."""
        while True:
            try:
                m = self._coda.get_nowait()
            except queue.Empty:
                return
            self._registra(m)

    def _attendi(self, cond, fino):
        """Processes the events until cond() is true (True) or fino arrives (False)."""
        self._svuota()
        while not cond():
            self.controlla_annullo()
            rimasto = fino - time.monotonic()
            if rimasto <= 0:
                return False
            try:
                m = self._coda.get(timeout=min(rimasto, GIRO))
            except queue.Empty:
                continue
            self._registra(m)
        return True

    def controlla_annullo(self):
        if self.annullato():
            raise ValueError(t("page canceled"))

    def _risultato(self, attesa, timeout):
        """The response to a command of the page, which can take the whole time of the block: meanwhile Stop is checked."""
        fine = time.monotonic() + timeout
        try:
            while (rimasto := fine - time.monotonic()) > GIRO:
                if attesa.evento.wait(GIRO):
                    break
                self.controlla_annullo()
            return attesa.risultato(max(rimasto, 0))
        except ValueError:  # stopped: the response is no longer of interest
            self.conn._abbandona(attesa.id)
            raise
        except TimeoutError:
            raise TimeoutError(t("{method}: no response within {s} s", method=attesa.metodo, s=f"{timeout:g}")) from None

    def _dormi(self, secondi, fino):
        fine = min(time.monotonic() + secondi, fino)
        while (rimasto := fine - time.monotonic()) > 0:
            self.controlla_annullo()
            time.sleep(min(rimasto, GIRO))

    # ------------------------------------------------------------ commands
    class _errori:
        """Errors of Chrome as readable ValueErrors."""
        def __enter__(self):
            return self

        def __exit__(self, kind, exc, tb):
            if exc is None or isinstance(exc, ValueError):
                return False
            if isinstance(exc, browser_cdp.Chiusa):
                raise ChromeChiuso() from None
            if isinstance(exc, TimeoutError):
                raise NonRisponde(t("Chrome does not respond ({error})", error=exc)) from None
            if isinstance(exc, browser_cdp.CDPErrore):
                raise ValueError(t("Chrome error: {error}", error=exc.message)) from None
            if isinstance(exc, OSError):
                raise ValueError(t("browser error: {error}", error=exc)) from None
            return False

    def _chiama(self, method, params=None, timeout=PREPARA_TIMEOUT):
        with self._errori():
            return self._risultato(self.conn.invia(method, params, self.session), max(timeout, 0.5))

    def valuta(self, expr, fino, extra=0.0, ripeti=True):
        """Runtime.evaluate (with the promises) within fino: the value, or a ValueError with the text of the JS exception
        (attribute js_errore). If the page is changing (context destroyed) it waits for the load and tries again once."""
        rimasto = max(fino - time.monotonic(), 0) + extra
        if rimasto <= 0.05:
            raise ValueError(t("the page did not finish within {s} s", s=self._tempo))
        try:
            r = self._chiama("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True,
                                                  "timeout": int(rimasto * 1000)}, rimasto + 1)
        except NonRisponde:
            raise ValueError(t("the page did not respond within {s} s", s=self._tempo)) from None
        except ValueError as exc:
            text = str(exc)
            if ripeti and ("context" in text.lower() or "navigated" in text.lower()):  # words of Chrome's own errors
                self._attendi(lambda: (self.loader, "load") in self._visti, fino + extra)
                return self.valuta(expr, fino, extra, ripeti=False)
            raise
        self._svuota()
        if "exceptionDetails" in r:
            det = r["exceptionDetails"]
            text = (det.get("exception") or {}).get("description") or det.get("text") or t("error")
            if ripeti and "context" in text.lower() and "destroyed" in text.lower():
                self._attendi(lambda: (self.loader, "load") in self._visti, fino + extra)
                return self.valuta(expr, fino, extra, ripeti=False)
            err = ValueError(text.splitlines()[0][:300])
            err.js_errore = True
            raise err
        res = r.get("result") or {}
        if "unserializableValue" in res:  # NaN, Infinity, -0, BigInt
            return res["unserializableValue"]
        return res.get("value")

    # ------------------------------------------------------------ navigation
    def naviga(self, url, attesa, selettore, ms, fino, tempo):
        """Opens url and waits: always the DOMContentLoaded, then load, network idle (idle), an element or ms."""
        self._tempo = tempo
        t0 = time.monotonic()
        rimasto = fino - t0
        try:
            r = self._chiama("Page.navigate", {"url": url}, rimasto)
        except NonRisponde:
            self._ferma()
            raise ValueError(t("the page did not finish loading within {s} s", s=tempo)) from None
        self._svuota()
        errore = r.get("errorText")
        if errore and errore != "net::ERR_HTTP_RESPONSE_CODE_FAILURE":  # 404 without a body: there is still the status
            if errore == "net::ERR_ABORTED" and not r.get("isDownload"):  # without isDownload: the event arrives soon
                self._attendi(lambda: self._download, min(fino, time.monotonic() + 0.3))
            if r.get("isDownload") or self._download:
                raise ValueError(t(DOWNLOAD))
            raise ValueError(self._errore_rete(errore, url, t0))
        loader = r.get("loaderId")
        if not loader:  # same page (only the anchor): nothing to wait for
            return
        if (loader, "init") not in self._visti:  # already moved to another page (redirect via JS): follow that one
            self.loader = loader
        # the waits always follow the current page (self.loader, updated by every new page of the main frame):
        # a page that opens another one at once (location.replace, redirect via JS) never reaches its own load
        self._carica(fino, tempo, "DOMContentLoaded")
        if attesa == "load":
            self._carica(fino, tempo, "load")
        elif attesa == "idle":
            if not self._attendi(lambda: (self.loader, "networkIdle") in self._visti, fino - RISERVA_IDLE):
                self.avvisi.append(t("the network did not become idle within {s} s: read as it is now", s=tempo))
        elif attesa == "selector":
            self._aspetta_elemento(selettore, fino, tempo)
        elif attesa == "ms":
            self._dormi(ms / 1000, fino)
        self._controlla_fallita(t0)

    def _errore_rete(self, errore, url, dopo):
        """Readable message for a failed navigation (errorText of Chrome); dopo: start of the navigation."""
        if "SOCKS" in errore and self.filtro is not None:  # refused by the filter: the filter knows why
            motivo = self.filtro.motivo(self._host_doc or _host(url), dopo) or self.filtro.motivo(_host(url), dopo)
            if motivo:
                return motivo
        if errore.startswith("net::ERR_CERT_"):
            return t("page not reachable: the certificate of the site is not valid ({error})", error=errore)
        testo = ERRORI_RETE.get(errore)
        return t("page not reachable: {why} ({detail})", why=t(testo), detail=errore) if testo else \
            t("page not reachable ({detail})", detail=errore)

    def _controlla_fallita(self, dopo):
        """A navigation started by the page (click, submit, redirect via JS) failed: Chrome shows its own error
        page (chrome-error://) with a status and a title that have nothing to do with it; the real error is given."""
        self._svuota()
        if self._fallita:
            raise ValueError(self._errore_rete(self._fallita, "", dopo))

    def _carica(self, fino, tempo, evento):
        if not self._attendi(lambda: (self.loader, evento) in self._visti, fino):
            self._ferma()
            raise ValueError(t("the page did not finish loading within {s} s", s=tempo))

    def _ferma(self):
        try:
            self.conn.invia("Page.stopLoading", None, self.session, risposta=False)
        except browser_cdp.Chiusa:
            pass

    def _aspetta_elemento(self, selettore, fino, tempo):
        ms = int(max(fino - time.monotonic(), 0) * 1000)
        esito = self.valuta(f"(async () => {{ {_ATTENDI} const [el, err] = await __cerca({json.dumps(selettore)}, {ms}, false);"
                            " return el ? 'ok' : err; })()", fino, extra=1)
        if esito == "selettore":  # it: code of the script
            raise ValueError(t('invalid selector "{selector}"', selector=selettore))
        if esito != "ok":
            raise ValueError(t('the element "{selector}" did not appear within {s} s', selector=selettore, s=tempo))

    def _dopo_input(self, fino):
        """After a click or a key: if a navigation of the main frame has started, the load of the new page is
        awaited; otherwise it goes on at once. A clicked link requests the navigation before the response to
        the Input (the event is already in the queue); the submit of a form starts instead in a later task of the page:
        its event loop is left to run twice (a few ms) and it is checked again."""
        self._svuota()
        if not self._nav:
            try:
                self.conn.chiama("Runtime.evaluate", {"expression": "new Promise(r => setTimeout(() => setTimeout(r, 0), 0))",
                                                      "awaitPromise": True}, self.session,
                                 timeout=min(2.0, max(fino - time.monotonic(), 0.1)))
            except (browser_cdp.CDPErrore, TimeoutError):
                pass  # context destroyed: the page is already changing (the events say so)
            except browser_cdp.Chiusa:
                raise ChromeChiuso() from None
            self._svuota()
        if not self._nav:
            return
        vecchio = self._loader_prima  # the new page may already be fully loaded: it is compared with the one before
        if not self._attendi(lambda: (self.loader != vecchio and (self.loader, "load") in self._visti) or self._fermata, fino):
            self._ferma()
            raise ValueError(t("the page did not finish loading within {s} s", s=self._tempo))
        self._controlla_fallita(self._inizio_azione)

    def _minimizzata(self):
        """After a click or a key: if the page brought the window to the front (full screen from an iframe of another
        site, where NIENTE_FINESTRE does not reach) it is minimized again. Only one command if everything is in order."""
        try:
            with self._errori():
                win = self.conn.chiama("Browser.getWindowForTarget", {"targetId": self.target}, timeout=PREPARA_TIMEOUT)
                stato = (win.get("bounds") or {}).get("windowState")
                if stato in (None, "minimized"):
                    return
                if stato == "fullscreen":  # from full screen it cannot be minimized directly
                    self.conn.chiama("Browser.setWindowBounds", {"windowId": win["windowId"], "bounds": {"windowState": "normal"}},
                                     timeout=PREPARA_TIMEOUT)
                self.conn.chiama("Browser.setWindowBounds", {"windowId": win["windowId"], "bounds": {"windowState": "minimized"}},
                                 timeout=PREPARA_TIMEOUT)
        except ChromeChiuso:
            raise
        except ValueError:
            pass

    # ------------------------------------------------------------ actions
    def azione(self, i, a, fino):
        """Runs action i (already with the variables replaced): click, type, key, scroll, wait."""
        do, sel = a["do"], a.get("selector") or ""
        nome = {"click": t("click##action"), "type": t("type##action"), "key": t("key##action"),
                "scroll": t("scroll##action"), "wait": t("wait##action")}[do]
        self._nav = self._navigato = self._fermata = False
        self._svuota()
        self._loader_prima = self.loader
        self._inizio_azione = time.monotonic()

        def input_fatto(attese):
            """Responses to the Input commands: if they do not arrive the page is busy with a script (the click waits)."""
            try:
                with self._errori():
                    for at in attese:
                        self._risultato(at, max(fino - time.monotonic(), 0) + 2)
            except NonRisponde:
                raise ValueError(t("action {n} ({action}): the page does not respond (a script keeps it busy)",
                                   n=i, action=nome)) from None
            self._minimizzata()

        def trova(js_dopo):
            ms = int(max(fino - time.monotonic(), 0) * 1000)
            out = self.valuta(f"(async () => {{ {_ATTENDI} const [el, err] = await __cerca({json.dumps(sel)}, {ms}, true);"
                              f" if (!el) return {{errore: err}}; {js_dopo} }})()", fino, extra=1)
            err = (out or {}).get("errore") if isinstance(out, dict) else None  # it: key
            if err == "selettore":
                raise ValueError(t('action {n} ({action}): invalid selector "{selector}"', n=i, action=nome,
                                   selector=sel))
            if err == "invisibile":
                raise ValueError(t('action {n} ({action}): the element "{selector}" is not visible', n=i, action=nome,
                                   selector=sel))
            if err:
                raise ValueError(t('action {n} ({action}): no element "{selector}" within {s} s', n=i, action=nome,
                                   selector=sel, s=self._tempo))
            return out

        if do == "click":
            out = trova("el.scrollIntoView({block: 'center', inline: 'center'}); const r = el.getBoundingClientRect();"
                        " if (!r.width || !r.height) { el.click(); return {js: true}; }"
                        " return {x: r.left + r.width / 2, y: r.top + r.height / 2};")
            if not out.get("js"):
                x, y = out["x"], out["y"]
                with self._errori():
                    attese = [self.conn.invia("Input.dispatchMouseEvent", {"type": tipo, "x": x, "y": y,
                                                                           "button": "none" if tipo == "mouseMoved" else "left",
                                                                           "buttons": 0 if tipo != "mousePressed" else 1,
                                                                           "clickCount": 0 if tipo == "mouseMoved" else 1},
                                              self.session) for tipo in ("mouseMoved", "mousePressed", "mouseReleased")]
                input_fatto(attese)
            self._dopo_input(fino)
        elif do == "type":
            if sel:
                trova("el.focus(); if (el.select && /^(INPUT|TEXTAREA)$/.test(el.tagName)) el.select(); return {ok: true};")
            self._chiama("Input.insertText", {"text": a.get("text") or ""}, max(fino - time.monotonic(), 0) + 2)
        elif do == "key":
            key, code, vk, text = KEYS[a["key"]]
            giu = {"type": "keyDown", "key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}
            if text:
                giu["text"] = giu["unmodifiedText"] = text
            su = {"type": "keyUp", "key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}
            with self._errori():
                attese = [self.conn.invia("Input.dispatchKeyEvent", giu, self.session),
                          self.conn.invia("Input.dispatchKeyEvent", su, self.session)]
            input_fatto(attese)
            self._dopo_input(fino)
        elif do == "scroll":
            if sel:
                trova("el.scrollIntoView({block: 'center'}); return {ok: true};")
            elif a.get("to") == "fondo":  # it: to the bottom, until the page stops getting longer (lists that load more)
                ms = int(max(fino - time.monotonic(), 0) * 1000)
                self.valuta("(async (ms) => { const fine = Date.now() + ms; const h = () => document.documentElement.scrollHeight;"
                            " for (let giro = 0; giro < 20 && Date.now() < fine; giro++) {"
                            "  const prima = h(); window.scrollTo(0, prima);"
                            "  const stop = Math.min(Date.now() + 1000, fine);"
                            "  while (Date.now() < stop && h() <= prima) await new Promise(r => setTimeout(r, 100));"
                            "  if (h() <= prima) break; }"
                            " window.scrollTo(0, h()); return h(); })(" + str(ms) + ")", fino, extra=1)  # it: code
            else:
                self.valuta("window.scrollBy(0, window.innerHeight)", fino, extra=1)
        elif do == "wait":
            if sel:
                self._aspetta_elemento(sel, fino, self._tempo)
            else:
                self._dormi(a.get("ms", 0) / 1000, fino)
        self._svuota()

    # ------------------------------------------------------------ reads
    def leggi(self, testo, html, estrazioni, fino):
        """Title, url, text, HTML and extractions in a single Runtime.evaluate (texts cut inside the page)."""
        spec = [[e["name"], e["selector"], e["attr"], bool(e["all"])] for e in estrazioni]
        expr = _LEGGI % {"max": comune.TEXT_MAX, "spec": json.dumps(spec, ensure_ascii=False),
                         "testo": "true" if testo else "false", "html": "true" if html else "false"}  # it: key
        out = self.valuta(expr, fino, extra=LETTURA_EXTRA)
        if not isinstance(out, dict):
            raise ValueError(t("the page could not be read"))
        if out.get("errore") is not None:  # it: key
            raise ValueError(t('invalid selector "{selector}"', selector=out['errore']))  # it: key
        if str(out.get("url") or "").startswith("chrome-error:"):  # the page went elsewhere and did not get there
            raise ValueError(self._errore_rete(self._fallita or "net::ERR_FAILED", "", self._inizio_azione))
        if self.status is None and out.get("stato"):
            self.status = out["stato"]
        return out

    def js(self, expr, valori, fino):
        """Expression of the user: (async (valori) => (EXPR))(VALUES). The result as it arrives from Chrome."""
        # a huge text is cut already in the page (one more character gets through: the block adds the note)
        codice = (f"(async (valori) => ({expr}\n))({json.dumps(valori, ensure_ascii=False)})"
                  f".then(v => typeof v === 'string' && v.length > {comune.TEXT_MAX} ? v.slice(0, {comune.TEXT_MAX + 1}) : v)")
        try:
            return self.valuta(codice, fino, extra=LETTURA_EXTRA)
        except ValueError as exc:
            if getattr(exc, "js_errore", False):  # it: key
                raise ValueError(t("the JS expression gave an error: {error}", error=exc)) from None
            raise

    def screenshot(self, intera, fino):
        """jpeg data URL of the visible part (1280×800) or of the whole page (at most 10,000 px high)."""
        params = {"format": "jpeg", "quality": 70, "fromSurface": True}
        tempo = max(fino - time.monotonic(), 0) + LETTURA_EXTRA + 5
        if intera:  # without the scroll bar: the whole page is as wide as the visible part (1280)
            self._chiama("Emulation.setScrollbarsHidden", {"hidden": True}, tempo)
            m = self._chiama("Page.getLayoutMetrics", None, tempo)
            size = m.get("cssContentSize") or m.get("contentSize") or {}
            w = max(LARGHEZZA, min(int(size.get("width") or LARGHEZZA), SHOT_ALTEZZA_MAX))
            h = max(1, min(int(size.get("height") or ALTEZZA), SHOT_ALTEZZA_MAX))
            params.update(clip={"x": 0, "y": 0, "width": w, "height": h, "scale": 1}, captureBeyondViewport=True)
        for qualita in (70, 40):
            params["quality"] = qualita
            data = self._cattura(params, time.monotonic() + tempo)
            if data is None:
                self.avvisi.append(t("screenshot failed: Chrome did not give the image within {s} s", s=round(tempo)))
                return ""
            url = "data:image/jpeg;base64," + data
            if len(url) <= SHOT_MAX:
                return url
        self.avvisi.append(t("screenshot larger than {mb} MB even at low quality: discarded",
                             mb=SHOT_MAX // (1024 * 1024)))
        return ""

    def _cattura(self, params, fino):
        """Page.captureScreenshot. With the screencast on it arrives in a few tens of ms; if the page stayed hidden
        (Chrome or Edge that do not make it visible) Chrome 155 would deliver the image only at the next
        request: if the response is late another one is sent (after 300 ms, then 500, then every second) and the
        first one that arrives counts. The base64 of the image, or None if it does not arrive within fino."""
        pendenti, pause = [], iter((0.3, 0.5))
        prossima = time.monotonic()
        try:
            with self._errori():
                while True:
                    now = time.monotonic()
                    for a in pendenti:
                        if a.evento.is_set():
                            return a.risultato(0).get("data") or ""
                    if now >= fino:
                        return None
                    if now >= prossima:
                        pendenti.append(self.conn.invia("Page.captureScreenshot", params, self.session))
                        prossima = now + next(pause, 1.0)
                    pendenti[-1].evento.wait(min(0.01, max(fino - now, 0)))
        finally:
            for a in pendenti:
                if not a.evento.is_set():
                    self.conn._abbandona(a.id)


KEYS = {  # key: (key, code, windowsVirtualKeyCode, text it writes)
    "Enter": ("Enter", "Enter", 13, "\r"), "Tab": ("Tab", "Tab", 9, "\t"), "Escape": ("Escape", "Escape", 27, ""),
    "Backspace": ("Backspace", "Backspace", 8, ""), "Delete": ("Delete", "Delete", 46, ""),
    "Space": (" ", "Space", 32, " "), "ArrowUp": ("ArrowUp", "ArrowUp", 38, ""),
    "ArrowDown": ("ArrowDown", "ArrowDown", 40, ""), "ArrowLeft": ("ArrowLeft", "ArrowLeft", 37, ""),
    "ArrowRight": ("ArrowRight", "ArrowRight", 39, ""), "PageUp": ("PageUp", "PageUp", 33, ""),
    "PageDown": ("PageDown", "PageDown", 34, ""), "Home": ("Home", "Home", 36, ""), "End": ("End", "End", 35, ""),
}


def _host(url):
    try:
        return (urlsplit(url or "").hostname or "").lower()
    except ValueError:
        return ""
