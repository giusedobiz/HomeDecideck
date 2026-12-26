"""Only one Chrome per process for the Browser block (POOL): it starts at the first page and is reused by all the
rows of a CSV, by all the flows and by all the requests; every row has its own context (browser_scheda).

Real Chrome, not headless: minimized window of the tabs, user agent of Chrome itself, new temporary profile
(--user-data-dir in a temporary folder, deleted at the end), never the user's profile. It closes
after browser_idle seconds without pages, at the end of the program (atexit) and, if the program is killed,
Windows closes it (Job Object with KILL_ON_JOB_CLOSE). ONLY the processes started here are closed: never chrome.exe by
name, never the user's Chrome. If Chrome dies or gets stuck, the next request restarts it; after RICICLO
pages it restarts anyway (Chrome keeps a bit of memory and of handles for every window opened and closed)."""
import atexit
import collections
import concurrent.futures.thread  # noqa: F401 - its wait for the threads at the end must be registered before ours
import contextlib
import ctypes
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from lingua import request, t
from . import browser_cdp, browser_rete
from .browser_scheda import ChromeChiuso, NonRisponde, Scheda

TEMP_BASE = None                         # folder of the profiles (None: the temporary folder of the system)
PREFIX = "lmsnet-chrome-"                # lmsnet-chrome-<pid of the program>-<random>
IDLE_DEFAULT, IDLE_MIN, IDLE_MAX = 120, 10, 3600
TABS_DEFAULT, TABS_MAX = 4, 8
START_TIMEOUT = 15                       # seconds to get the DevTools port
SLOT_WAIT = 120                          # seconds to wait for a free tab
TROVA_TTL = 60                           # seconds: the search for Chrome is not repeated more often
PING_TIMEOUT = 3                         # seconds: no response to a command, does Chrome still answer Browser.getVersion?
# for every window opened and closed the main process of Chrome keeps about 3 handles and 0.4 MB (measured on
# Chrome 155: +3,800 handles and +430 MB after 1000 rows): after RICICLO pages it restarts (about 0.3 s). The new rows
# wait for the open ones to finish, at most RICICLO_ATTESA seconds (with long pages it is tried again later)
RICICLO, RICICLO_ATTESA = 200, 5
FLAGS = (
    "--remote-debugging-port=0", "--no-startup-window", "--no-first-run", "--no-default-browser-check",
    "--disable-blink-features=AutomationControlled",   # navigator.webdriver false, like a Chrome used by hand
    "--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
    # PaintHolding: with the window minimized the new page would not paint and Chrome would discard the real clicks
    "--disable-features=CalculateNativeWinOcclusion,IntensiveWakeUpThrottling,AutofillServerCommunication,"
    "OptimizationHints,MediaRouter,Translate,PaintHolding",
    "--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-default-apps",
    "--disable-component-extensions-with-background-pages",
    "--disable-quic", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--mute-audio",
    "--hide-crash-restore-bubble",
)
VIETATI = ("--enable-automation", "--headless", "--user-agent", "--no-sandbox", "--disable-web-security",
           "--remote-allow-origins")

_CREATE_SUSPENDED, _CREATE_NO_WINDOW = 0x4, 0x08000000
_trovato = [0.0, None]


# ---------------------------------------------------------------- search for Chrome (or Edge)
def _app_path(exe):
    """Path registered in HKLM App Paths (never HKCU: another browser with the same name can be there)."""
    try:
        import winreg
    except ImportError:
        return None
    for vista in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}",
                                0, winreg.KEY_READ | vista) as k:
                value = os.path.expandvars(str(winreg.QueryValueEx(k, "")[0]).strip().strip('"'))
                if value:
                    return value
        except OSError:
            continue
    return None


def _candidati():
    env = os.environ
    yield env.get("LMSNET_BROWSER")
    for base in (env.get("ProgramFiles"), env.get("ProgramW6432"), env.get("ProgramFiles(x86)"), env.get("LOCALAPPDATA")):
        if base:
            yield os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")
    yield _app_path("chrome.exe")
    for base in (env.get("ProgramFiles(x86)"), env.get("ProgramFiles"), env.get("ProgramW6432")):
        if base:
            yield os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
    yield _app_path("msedge.exe")


def trova():
    """Path of chrome.exe (or msedge.exe), None if it is not there. The result is valid for 60 s."""
    now = time.monotonic()
    if _trovato[0] and now - _trovato[0] < TROVA_TTL:
        return _trovato[1]
    path = next((c for c in _candidati() if c and os.path.isfile(c)), None)
    _trovato[:] = [now, path]
    return path


# ---------------------------------------------------------------- Job Object (Windows)
if os.name == "nt":
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ntdll = ctypes.WinDLL("ntdll")

    class _IO(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

    class _BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class _EXTENDED(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _BASIC), ("IoInfo", _IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    _k32.CreateJobObjectW.restype = wintypes.HANDLE
    _k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    _k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    _k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]


def _job_crea():
    """Job Object that closes all its processes when the last handle is closed (also if the program dies)."""
    if os.name != "nt":
        return None
    job = _k32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = _EXTENDED()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not _k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):  # ExtendedLimitInformation
        _k32.CloseHandle(job)
        return None
    return job


def _job_termina(job):
    if job:
        _k32.TerminateJobObject(job, 1)


def _job_chiudi(job):
    if job:
        _k32.CloseHandle(job)


def _pid_vivo(pid):
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    h = _k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ctypes.get_last_error() == 5   # access denied: it exists
    try:
        code = wintypes.DWORD()
        return bool(_k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
    finally:
        _k32.CloseHandle(h)


def _lancia(args, log):
    """Starts Chrome suspended, puts it in the Job Object and only then lets it run: so the child processes too are born
    inside the job. Returns (process, job or None)."""
    if os.name != "nt":
        return subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), None
    proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=_CREATE_SUSPENDED | _CREATE_NO_WINDOW)
    job = None
    try:
        job = _job_crea()
        if job and not _k32.AssignProcessToJobObject(job, int(proc._handle)):
            with request(None):  # the log is the owner's: the program's language
                log(t("Browser: Job Object not available (error {code}): Chrome closes with atexit",
                      code=ctypes.get_last_error()))
            _job_chiudi(job)
            job = None
    finally:
        if _ntdll.NtResumeProcess(int(proc._handle)) != 0:
            proc.kill()
            proc.wait(5)
            _job_chiudi(job)
            raise ValueError(t("Chrome did not start (the system did not let it start)"))
    return proc, job


def _rimuovi(path, tentativi=20):
    for _ in range(tentativi):
        try:
            shutil.rmtree(path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            time.sleep(0.1)
    return not os.path.exists(path)


def pulisci_vecchi(base):
    """Profiles left by a killed program: only the folders not in use are removed (Chrome keeps its lockfile
    open, which then cannot be deleted) and never the ones of another live instance that is starting."""
    try:
        cartelle = [p for p in Path(base).glob(PREFIX + "*") if p.is_dir()]
    except OSError:
        return
    for p in cartelle:
        m = re.match(re.escape(PREFIX) + r"(\d+)-", p.name)
        pid = int(m.group(1)) if m else None
        try:
            os.remove(p / "lockfile")
        except FileNotFoundError:
            if pid is not None and (pid == os.getpid() or _pid_vivo(pid)):
                continue  # profile just created by a live program: Chrome has not opened it yet
        except OSError:
            continue      # in use by a live Chrome
        _rimuovi(p, 5)


def _leggi_porta(profilo, proc):
    """DevToolsActivePort: line 1 the port, line 2 the path of the browser. While Chrome writes it the read can
    give access denied: it is tried again every 20 ms."""
    fine = time.monotonic() + START_TIMEOUT
    path = Path(profilo) / "DevToolsActivePort"
    while time.monotonic() < fine:
        if proc.poll() is not None:
            raise ValueError(t("Chrome closed right after starting (code {code})", code=proc.returncode))
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
            if len(lines) >= 2 and lines[0].strip().isdigit():
                return int(lines[0]), lines[1].strip()
        except OSError:
            pass
        time.sleep(0.02)
    raise ValueError(t("Chrome did not start within {s} s (maybe remote debugging is turned off by a company policy)",
                       s=START_TIMEOUT))


class _Istanza:
    def __init__(self, proc, job, profilo, conn, porta, nome):
        self.proc, self.job, self.profilo, self.conn, self.porta, self.nome = proc, job, profilo, conn, porta, nome
        self.schede = 0                  # pages opened on this Chrome (for the restart after RICICLO)
        self.soglia, self.svuota_da = RICICLO, None
        self.guasta = False              # stuck: it no longer answers the commands

    def viva(self):
        return not self.guasta and self.conn.viva and self.proc.poll() is None


class Pool:
    """Shared Chrome. scheda(ctx) opens a context with one tab (at most browser_tabs together); Chrome
    starts at the first request and closes after browser_idle seconds without tabs. Counters for the tests:
    avvii, attive, picco, pid."""

    def __init__(self):
        self._lock = threading.RLock()
        self._libero = threading.Condition(self._lock)
        self._fila = collections.deque()  # requests waiting for a tab, in order of arrival
        self._ist = None
        self._filtri = {}
        self._negate = set()       # ports never reachable from the pages: DevTools and filters
        self._guardia = None
        self._sveglia = threading.Event()
        self._contesti = {}        # context -> [first page (the tab of the block), pages seen]
        self.popup_chiusi = 0
        self._atexit = False
        self._uscita = False       # the program is exiting (atexit): no restarts
        self._log = None
        self.avvii = self.attive = self.picco = 0
        self.idle, self.tabs = IDLE_DEFAULT, TABS_DEFAULT
        self.ultimo_uso = time.monotonic()

    @property
    def pid(self):
        ist = self._ist
        return ist.proc.pid if ist else None

    @property
    def _proc(self):
        ist = self._ist
        return ist.proc if ist else None

    @property
    def profilo(self):
        ist = self._ist
        return ist.profilo if ist else None

    def log(self, message):
        fn = self._log
        if fn:
            try:
                fn(message)
            except Exception:  # noqa: BLE001 - the log must never stop a page
                pass

    def _configura(self, ctx):
        if ctx.get("log"):
            self._log = ctx["log"]
        idle = _limite(ctx.get("browser_idle"), IDLE_DEFAULT, IDLE_MIN, IDLE_MAX)
        if idle < self.idle:
            self._sveglia.set()  # the guard recalculates its interval at once
        self.idle = idle
        self.tabs = _limite(ctx.get("browser_tabs"), TABS_DEFAULT, 1, TABS_MAX)

    @contextlib.contextmanager
    def scheda(self, ctx=None, luce=False):
        """A ready tab (isolated context, minimized window) for one row. Readable ValueErrors."""
        ctx = ctx or {}
        annullato = ctx.get("is_cancelled") or (lambda: False)
        with self._libero:
            self._configura(ctx)
            fine = time.monotonic() + SLOT_WAIT
            turno = object()  # in line: the free tabs go to whoever has been waiting longer (rows of the CSV in order)
            self._fila.append(turno)
            try:
                while True:
                    if self._uscita:
                        raise ValueError(t("the program is closing: Chrome does not open again"))
                    svuota = self.attive > 0 and self._svuotando()  # Chrome to restart: the open tabs finish first
                    if self._fila[0] is turno and self.attive < self.tabs and not svuota:
                        break
                    if annullato():
                        raise ValueError(t("page canceled while it was waiting for a free tab"))
                    rimasto = fine - time.monotonic()
                    if rimasto <= 0:
                        raise ValueError(t("too many pages open together: no free tab within {s} s", s=SLOT_WAIT))
                    self._libero.wait(min(rimasto, 0.5))
            finally:
                self._fila.remove(turno)
                self._libero.notify_all()  # the next in line checks whether there is still a free tab
            self.attive += 1
            self.picco = max(self.picco, self.attive)
        try:
            s = self._apri_scheda(ctx, luce)
            s.annullato = annullato
            try:
                yield s
            finally:
                contesto = s.contesto
                s.chiudi()
                self._contesti.pop(contesto, None)
        finally:
            with self._libero:
                self.attive -= 1
                self.ultimo_uso = time.monotonic()
                self._libero.notify_all()  # wakes the line up: only the first gets in (no overtaking)

    def _filtro(self, ctx):
        chiave = (bool(ctx.get("allow_local")), frozenset(int(p) for p in ctx.get("deny_ports") or ()  # it knows its own
                                                          if p and p not in self._negate))
        f = self._filtri.get(chiave)
        if f is None or not f.aperto:
            f = self._filtri[chiave] = browser_rete.filtro(chiave[0], chiave[1], self._negate)
        return f

    def _apri_scheda(self, ctx, luce):
        """Tab ready on the current Chrome (started or restarted here). If Chrome no longer answers even
        Browser.getVersion it is stuck: it is restarted and the row tries again once on the new Chrome."""
        for tentativo in (1, 2):
            with self._lock:  # start or restart under the lock: the guard does not close it while a tab is about to open
                ist = self._pronto()
                filtro = self._filtro(ctx)
                ist.schede += 1
            try:
                return Scheda(ist.conn, filtro, luce)
            except browser_cdp.Chiusa:
                raise ChromeChiuso() from None
            except NonRisponde:
                if tentativo == 2 or not self._bloccato(ist):
                    raise

    def _bloccato(self, ist):
        """After a command without a response: True (and Chrome to be restarted) if it does not answer getVersion either."""
        try:
            ist.conn.chiama("Browser.getVersion", timeout=PING_TIMEOUT)
            return False
        except browser_cdp.CDPErrore:
            return False
        except (TimeoutError, OSError):  # Chiusa too: the connection is gone
            ist.guasta = True
            return True

    def _svuotando(self):
        """Chrome to restart (RICICLO pages): the new rows wait for the open tabs to finish, at most
        RICICLO_ATTESA seconds; if a long page does not finish in time it goes on and tries again later."""
        ist = self._ist
        if not ist or ist.schede < ist.soglia:
            return False
        now = time.monotonic()
        if ist.svuota_da is None:
            ist.svuota_da = now
        if now - ist.svuota_da < RICICLO_ATTESA:
            return True
        ist.soglia, ist.svuota_da = ist.schede + RICICLO, None
        return False

    def _pronto(self):
        ist = self._ist
        viva = bool(ist and ist.viva())
        if viva and not (ist.schede >= RICICLO and self.attive <= 1):  # attive includes this row
            return ist
        if ist:  # dead, stuck, closed from outside or to recycle (no other tab open): clean up and start again
            self._ist = None
            with request(None):  # the log is the owner's: the program's language
                self.log(t("Browser: {browser} restarted after {n} pages (it frees the memory kept for every window)",
                           browser=ist.nome, n=ist.schede) if viva else
                         t("Browser: Chrome was no longer responding, restarting it") if ist.guasta else
                         t("Browser: Chrome had closed, restarting it"))
            self._spegni(ist, browser_close=not ist.guasta)
        if self._uscita:  # after the program closes no new Chrome (the profile would stay on the disk)
            raise ValueError(t("the program is closing: Chrome does not open again"))
        self._contesti = {}
        self._ist = self._avvia()
        self.avvii += 1
        if not self._atexit:
            atexit.register(self._alla_fine)
            # atexit comes only after Python has waited for the threads of the ThreadPoolExecutors (the rows in progress
            # and in line): once the window is closed, the program would stay alive with Chrome until they all finish. This
            # hook runs before that wait: Chrome closes at once and the rows end with an error
            try:
                threading._register_atexit(self._alla_fine)
            except (AttributeError, RuntimeError):
                pass
            self._atexit = True
        if self._guardia is None or not self._guardia.is_alive():
            self._guardia = threading.Thread(target=self._guarda, name="browser-guardia", daemon=True)
            self._guardia.start()
        return self._ist

    def _avvia(self):
        exe = trova()
        if not exe:
            raise ValueError(t("Chrome not found on this PC (nor Edge)"))
        base = Path(TEMP_BASE or tempfile.gettempdir())
        base.mkdir(parents=True, exist_ok=True)
        pulisci_vecchi(base)
        profilo = Path(tempfile.mkdtemp(prefix=f"{PREFIX}{os.getpid()}-", dir=base))
        args = [exe, f"--user-data-dir={profilo}", *FLAGS]
        try:
            proc, job = _lancia(args, self.log)
        except OSError as exc:
            _rimuovi(profilo)
            raise ValueError(t("Chrome did not start: {error}", error=exc)) from None
        except BaseException:
            _rimuovi(profilo)
            raise
        conn = None
        try:
            porta, percorso = _leggi_porta(profilo, proc)
            try:
                conn = browser_cdp.Connessione(porta, percorso)
                versione = conn.chiama("Browser.getVersion", timeout=START_TIMEOUT)
                conn.gestore(None, lambda m, c=conn: self._evento_browser(c, m))
                try:  # safety net: the pages opened by a page (popups) are closed at once
                    conn.chiama("Target.setDiscoverTargets", {"discover": True, "filter": [{"type": "page"}]}, timeout=START_TIMEOUT)
                except browser_cdp.CDPErrore:
                    conn.chiama("Target.setDiscoverTargets", {"discover": True}, timeout=START_TIMEOUT)
            except (OSError, TimeoutError, browser_cdp.CDPErrore) as exc:
                raise ValueError(t("Chrome does not respond on the DevTools port ({error})", error=exc)) from None
        except BaseException:
            self._spegni(_Istanza(proc, job, profilo, conn or _Morta(), 0, ""), browser_close=False)
            raise
        nome = "Edge" if "edge" in os.path.basename(exe).lower() else "Chrome"
        major = str(versione.get("product") or "").split("/")[-1].split(".")[0]
        self._negate.add(porta)
        with request(None):
            self.log(t("Browser: {browser} {version} started (PID {pid}, temporary profile)", browser=nome, version=major,
                       pid=proc.pid))
        return _Istanza(proc, job, profilo, conn, porta, nome)

    def _evento_browser(self, conn, m):
        """In the reader thread. The first page of a context is the tab of the block; any other one was opened by the page
        (a popup that escaped the NIENTE_FINESTRE script): it is closed and the window of the tab is minimized again."""
        if m.get("method") != "Target.targetCreated":
            return
        info = (m.get("params") or {}).get("targetInfo") or {}
        contesto = info.get("browserContextId")
        if info.get("type") != "page" or not contesto:
            return
        visto = self._contesti.setdefault(contesto, [info.get("targetId"), 0])
        visto[1] += 1
        if visto[1] > 1:
            threading.Thread(target=self._chiudi_popup, args=(conn, info.get("targetId"), visto[0]), daemon=True).start()

    def _chiudi_popup(self, conn, popup, scheda):
        try:
            conn.invia("Target.closeTarget", {"targetId": popup}, risposta=False)
            win = conn.chiama("Browser.getWindowForTarget", {"targetId": scheda}, timeout=5)
            if (win.get("bounds") or {}).get("windowState") != "minimized":
                conn.chiama("Browser.setWindowBounds", {"windowId": win["windowId"], "bounds": {"windowState": "minimized"}}, timeout=5)
            self.popup_chiusi += 1
        except Exception:  # noqa: BLE001 - tab already closed or Chrome gone
            pass

    def _spegni(self, ist, browser_close=True):
        """Closes an instance: Browser.close, wait for the process, then the job (only our processes) and the profile."""
        if browser_close and ist.conn.viva:
            try:
                ist.conn.chiama("Browser.close", timeout=1)
            except Exception:  # noqa: BLE001 - Chrome closes the connection before answering
                pass
        ist.conn.chiudi()
        try:
            ist.proc.wait(3 if browser_close else 0.2)
        except subprocess.TimeoutExpired:
            pass
        if ist.job:
            _job_termina(ist.job)      # only the processes of our job
            _job_chiudi(ist.job)
            ist.job = None
        if ist.proc.poll() is None:
            ist.proc.kill()            # only the PID started here
        try:
            ist.proc.wait(5)
        except subprocess.TimeoutExpired:
            pass
        self._negate.discard(ist.porta)
        _rimuovi(ist.profilo)

    def _alla_fine(self):
        """atexit: closes Chrome and does not let it start again (threads still asking for pages while the program
        exits would open it again, and its temporary profile would stay on the disk)."""
        self._uscita = True
        with self._libero:
            self._libero.notify_all()  # the rows in line for a tab finish at once
        self.chiudi()

    def chiudi(self, motivo=None):
        """Closes Chrome (if there is one) and the network filters. The pages in progress end with an error."""
        with self._lock:
            ist, self._ist = self._ist, None
            filtri, self._filtri = self._filtri, {}
        if ist:
            self._spegni(ist)
            if motivo:
                self.log(motivo)
        for f in filtri.values():
            f.chiudi()

    def _guarda(self):
        """Every few seconds: a Chrome idle for browser_idle seconds without tabs is closed; a dead one is cleaned up."""
        while True:
            with self._lock:
                ist = self._ist
                if ist is None:
                    self._guardia = None
                    return
                intervallo = min(5.0, max(0.25, self.idle / 4))
                ferma = self.attive == 0 and time.monotonic() - self.ultimo_uso >= self.idle
                morta = self.attive == 0 and not ist.viva()
                if ferma or morta:
                    self._ist = None
                    filtri, self._filtri = self._filtri, {}
                else:
                    ist = None
            if ist:
                self._spegni(ist, browser_close=not morta)
                for f in filtri.values():
                    f.chiudi()
                self.log(t("Browser: Chrome had closed, temporary profile removed") if morta else
                         t("Browser: {browser} closed after {s} s without pages", browser=ist.nome, s=self.idle))
                continue
            self._sveglia.wait(intervallo)
            self._sveglia.clear()


class _Morta:
    """Missing connection (the start failed before the WebSocket)."""
    viva = False

    def chiudi(self):
        pass


def _limite(value, default, low, high):
    try:
        return min(max(int(float(value)), low), high) if value not in (None, "") else default
    except (TypeError, ValueError, OverflowError):
        return default


POOL = Pool()
