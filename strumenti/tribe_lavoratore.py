"""Worker of TRIBE v2: it runs with the Python of the model's folder (models/brain_encoding/TRIBEV2/.venv: Python 3.12 with
torch CUDA, neuralset, whisperx), NOT with the program's one, and imports nothing of the program. It is launched by
tribe_modello.py, one analysis per process (at the end the GPU memory is free again):

    <TRIBEV2>/.venv/Scripts/python.exe -I tribe_lavoratore.py richiesta.json

richiesta.json: {"cartella": TRIBEV2, "file": path, "tipo": "video" | "audio" | "foto" | "testo",
                 "durata_foto": seconds, "aggancio_s": seconds, "uscita": folder of the results}
Steps: file -> events (whisperx transcription; for a photo, first a still video with silent audio) -> TRIBE prediction
(n_segments × 20,484 vertices) -> tribe_singolo.analizza (null model, time, confidence). It writes in uscita preds.npy,
times.npy and report.json (the report with the transcription and the data of the file).

On stdout one JSON line per step, {"fase", "pct"}, and every 10 s {"fase", "secondi", "gpu_mib"}; at the end
{"fatto": true, "report": path, "picco_mib": ...} or {"errore": message}. The real stdout is only for these lines (JSON in
ASCII); what the libraries print (MoviePy, tqdm...) goes to stderr, that is to the log of the run."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import traceback

VERSIONE = 2
_FASE = {"nome": "avvio", "da": time.time()}
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_PROTOCOLLO = None  # the real stdout, only for the JSON lines (see _separa_stdout)


def _separa_stdout():
    """Descriptor 1 (stdout) goes to stderr: what the libraries print ends up in the log, not in the protocol."""
    global _PROTOCOLLO
    _PROTOCOLLO = os.fdopen(os.dup(1), "w", encoding="ascii", errors="backslashreplace", buffering=1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr


def di(**campi):
    """A JSON line for tribe_modello.py (real stdout, at once, in ASCII: no encoding problems)."""
    out = _PROTOCOLLO or sys.stdout
    out.write(json.dumps(campi, ensure_ascii=True) + "\n")
    out.flush()


def fase(nome, pct):
    _FASE.update(nome=nome, da=time.time())
    di(fase=nome, pct=pct)


def _battito(ferma, torch_mod):
    inizio = time.time()
    while not ferma.wait(10):
        gpu = None
        if torch_mod is not None and torch_mod.cuda.is_available():
            gpu = round(torch_mod.cuda.memory_allocated() / 2 ** 20)
        di(fase=_FASE["nome"], secondi=round(time.time() - inizio), gpu_mib=gpu)


def _prepara(cartella):
    """Paths, ffmpeg in the PATH (whisperx), whisperx on the same Python and on the GPU: like run_test.py."""
    sys.path.insert(0, str(cartella))
    os.chdir(cartella)
    if sys.platform == "win32":
        pathlib.PosixPath = pathlib.WindowsPath  # config.yaml written on Linux
    import imageio_ffmpeg
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    dove = pathlib.Path(exe).parent
    os.environ["PATH"] = str(dove) + os.pathsep + os.environ.get("PATH", "")
    if sys.platform == "win32" and not (dove / "ffmpeg.exe").exists():
        shutil.copy(exe, dove / "ffmpeg.exe")
    import torch
    os.environ["TRIBE_WHISPERX_PYTHON"] = sys.executable
    os.environ["TRIBE_WHISPERX_DEVICE"] = "cuda" if torch.cuda.is_available() else "cpu"
    return exe, torch


def foto_in_video(ffmpeg, foto, secondi, uscita):
    """A still video of `secondi` from the photo, with a silent audio track (TRIBE always reads the audio of the video)."""
    video = pathlib.Path(uscita) / "foto.mp4"  # it: file name
    comando = [ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-i", str(foto),
               "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", f"{float(secondi):g}",
               "-vf", "scale=trunc(min(iw\\,1280)/2)*2:-2", "-r", "24", "-pix_fmt", "yuv420p",
               "-c:v", "libx264", "-c:a", "aac", "-shortest", str(video)]
    subprocess.run(comando, check=True, capture_output=True, creationflags=_NO_WINDOW)
    return video


def parole(df):
    """The transcribed words with their times (seconds)."""
    righe = df[df["type"] == "Word"]
    return [{"start": round(float(r["start"]), 3), "duration": round(float(r["duration"]), 3), "text": str(r["text"])}
            for _, r in righe.iterrows()]


def esegui(richiesta):
    cartella = pathlib.Path(richiesta["cartella"]).resolve()  # it: protocol
    uscita = pathlib.Path(richiesta["uscita"]).resolve()  # it: protocol
    uscita.mkdir(parents=True, exist_ok=True)
    tipo, file = richiesta["tipo"], pathlib.Path(richiesta["file"]).resolve()
    fase("preparazione", 2)
    ffmpeg, torch = _prepara(cartella)
    ferma = threading.Event()
    threading.Thread(target=_battito, args=(ferma, torch), daemon=True).start()
    try:
        import numpy as np
        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
        fase("modello", 5)  # it: protocol
        from tribev2 import TribeModel
        # the features of the encoders are saved for each stimulus: in a folder of the run, removed at the end (the result
        # stays in the cache of tribe_modello.py, which does not compute the same file again)
        # num_workers 0: for a single file the DataLoader processes are not needed, and on Windows (spawn) 8 processes of
        # ~800 MB start slowly and can get stuck
        modello = TribeModel.from_pretrained(str(cartella), cache_folder=str(uscita / "feature"),
                                             config_update={"data.num_workers": 0})
        fase("eventi", 12)  # transcription and alignment of the words (whisperx)
        if tipo == "foto":  # it: protocol
            durata = richiesta.get("durata_foto", 5)  # it: protocol
            df = modello.get_events_dataframe(video_path=str(foto_in_video(ffmpeg, file, durata, uscita)))
        elif tipo == "video":
            df = modello.get_events_dataframe(video_path=str(file))
        elif tipo == "audio":
            df = modello.get_events_dataframe(audio_path=str(file))
        elif tipo == "testo":  # it: protocol
            df = modello.get_events_dataframe(text_path=str(file))
        else:
            raise ValueError(f"unknown type: {tipo}")
        fase("previsione", 30)  # the three encoders (V-JEPA2, Wav2Vec-BERT, Llama 3.2) and TRIBE: the long part
        preds, segmenti = modello.predict(events=df, verbose=False)
        inizi = [getattr(s, "start", None) for s in segmenti]
        tempi = np.asarray(inizi, dtype=float) if inizi and all(v is not None for v in inizi) else None
        np.save(uscita / "preds.npy", preds)
        if tempi is not None:
            np.save(uscita / "times.npy", tempi)
        fase("analisi", 92)
        from tribe_singolo import analizza
        report = analizza(preds, inizi=tempi, aggancio_s=float(richiesta.get("aggancio_s") or 3.0))
        dette = parole(df)
        audio = df[df["type"] == "Audio"]
        report["trascrizione"] = " ".join(p["text"] for p in dette)
        report["parole"] = dette
        report["sorgente"] = {"tipo": tipo, "nome": file.name,
                              "durata_s": round(float(audio["duration"].iloc[0]), 3) if len(audio) else None}
        report["meta"]["versione_lavoratore"] = VERSIONE
        (uscita / "report.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        picco = round(torch.cuda.max_memory_allocated() / 2 ** 20) if torch.cuda.is_available() else None
        di(fatto=True, report=str(uscita / "report.json"), picco_mib=picco, segmenti=int(preds.shape[0]))
    finally:
        ferma.set()
        shutil.rmtree(uscita / "feature", ignore_errors=True)


def main():
    _separa_stdout()
    try:
        richiesta = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
        esegui(richiesta)
        return 0
    except Exception as exc:  # any error goes back to the program as readable text
        traceback.print_exc(file=sys.stderr)
        di(errore=f"{type(exc).__name__}: {exc}"[:600], fase=_FASE["nome"])
        return 1


if __name__ == "__main__":
    sys.exit(main())
