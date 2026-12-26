"""Child processes tied to the program (Windows): a "Job object" with KILL_ON_JOB_CLOSE. If the program closes, crashes
or is killed, Windows closes the job and stops the children (and their children, e.g. whisperx): a heavy model does not
stay on the GPU without an owner. Used by the models that run in a separate process (TRIBE). It is not a block.
On other systems, or if the job cannot be created, it does nothing: the program goes on all the same."""
import ctypes
import subprocess
import sys
import threading

__all__ = ["popen_legato"]

_JOB = None
_LOCK = threading.Lock()
_JobObjectExtendedLimitInformation = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_CREATE_SUSPENDED = 0x4


class _Base(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32),
                ("SchedulingClass", ctypes.c_uint32)]


class _Io(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                               "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class _Esteso(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _Base), ("IoInfo", _Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


def _job():
    """The job of the program (only one, created at the first use), or None."""
    global _JOB
    with _LOCK:
        if _JOB is None and sys.platform == "win32":
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateJobObjectW.restype = ctypes.c_void_p
            job = k32.CreateJobObjectW(None, None)
            if job:
                info = _Esteso()
                info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                k32.SetInformationJobObject.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)
                if k32.SetInformationJobObject(job, _JobObjectExtendedLimitInformation, ctypes.byref(info),
                                               ctypes.sizeof(info)):
                    _JOB = job  # it stays open as long as the program lives: when it closes Windows stops the children
        return _JOB


def popen_legato(comando, **kw):
    """subprocess.Popen, with the process in the job of the program before it starts: it is created suspended, put in the job
    and then resumed (so the processes it creates right away, e.g. the real Python behind the one of the venv, are in the job
    too)."""
    job = _job() if sys.platform == "win32" else None
    if not job:
        return subprocess.Popen(comando, **kw)
    kw["creationflags"] = kw.get("creationflags", 0) | _CREATE_SUSPENDED
    proc = subprocess.Popen(comando, **kw)
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.AssignProcessToJobObject.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
        k32.AssignProcessToJobObject(job, int(proc._handle))
    finally:  # it always resumes, even if the job did not take it
        ntdll = ctypes.WinDLL("ntdll")
        ntdll.NtResumeProcess.argtypes = (ctypes.c_void_p,)
        ntdll.NtResumeProcess(int(proc._handle))
    return proc
