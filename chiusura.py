"""The end of the program. Once the window is closed, Python would wait for the threads of the ThreadPoolExecutors: with a long
block running (an LLM, TRIBE, a call) the program would stay alive and invisible for minutes, with the GPU busy. Here: the last
saves, then the process really ends. The linked processes (tunnel, workers of the models and of Python, ffmpeg:
strumenti/processi_win.py) are stopped by Windows together with the program."""
import os
import sys
import threading

__all__ = ["esci"]


def esci(codice=0, passi=(), massimo=3.0, termina=os._exit):
    """Runs the steps one after the other (at most `massimo` seconds in all, a step that fails does not stop the others) and
    ends the process with `codice`."""
    def lavoro():
        for passo in passi:
            try:
                passo()
            except Exception:  # noqa: BLE001 - on the way out: the other steps count more
                pass
    filo = threading.Thread(target=lavoro, daemon=True, name="chiusura")
    filo.start()
    filo.join(massimo)
    for uscita in (sys.stdout, sys.stderr):
        try:
            uscita.flush()
        except (AttributeError, OSError, ValueError):  # with pythonw they do not exist
            pass
    termina(codice)
