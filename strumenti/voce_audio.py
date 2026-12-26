"""The audio for speech recognition (voce.py, voce_sessioni.py): the pieces from the microphone of the page (PCM 16 bit,
16 kHz, mono, in base64), a whole audio or video file converted with ffmpeg (16 kHz mono float32) and the silence
(energy below a threshold). It is not a block and does not use the model: it can be tested without a GPU."""
import base64
import subprocess
import sys

from lingua import t

from . import video_ffmpeg

__all__ = ["FREQUENZA", "PEZZO_MAX", "SOGLIA_SILENZIO", "da_pcm16", "da_file", "energia", "silenzioso"]

FREQUENZA = 16000
PEZZO_MAX = 16000 * 10          # a piece from the page is 10 s at most (the page sends one every ~250 ms)
SOGLIA_SILENZIO = 0.01          # RMS below which a piece is silence (normal voice: 0.03-0.3)
# only containers and codecs with the audio inside: no playlists (hls, concat, dash, sdp…), which open other files
FORMATI = ("aac,ac3,aiff,amr,amrnb,amrwb,ape,asf,au,avi,caf,dsf,dts,dv,eac3,flac,flv,gsm,loas,matroska,mov,mp3,mpc,mpc8,"
           "mpeg,mpegts,mxf,ogg,oma,rm,tta,voc,w64,wav,wv,xwma")
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def da_pcm16(b64):
    """The float32 samples (-1..1) from a piece of little endian PCM 16 bit in base64; a readable ValueError."""
    import numpy as np
    try:
        dati = base64.b64decode(str(b64 or ""), validate=False)
    except ValueError:
        raise ValueError(t("Speech: the piece of audio is not valid base64")) from None
    if len(dati) % 2:
        dati = dati[:-1]
    campioni = np.frombuffer(dati, dtype="<i2").astype(np.float32) / 32768.0
    if campioni.size > PEZZO_MAX:
        raise ValueError(t("Speech: the piece of audio is too long (10 seconds at a time at most)"))
    return campioni


def da_file(percorso, ffmpeg=None, timeout=300):
    """The float32 16 kHz mono samples of an audio or video file (ffmpeg, downloaded next to the program at first use)."""
    import numpy as np
    exe = ffmpeg or video_ffmpeg.assicura()
    comando = [str(exe), "-v", "error", "-format_whitelist", FORMATI, "-i", str(percorso), "-ac", "1", "-ar", str(FREQUENZA), "-f", "f32le", "-"]
    try:
        uscita = subprocess.run(comando, capture_output=True, timeout=timeout, creationflags=_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(t("Speech: the audio could not be read ({type})", type=type(exc).__name__)) from None
    if uscita.returncode != 0:
        raise ValueError(t("Speech: ffmpeg cannot read this file as audio"))
    return np.frombuffer(uscita.stdout, dtype="<f4").copy()


def energia(campioni):
    """RMS of the samples (0 for an empty piece)."""
    import numpy as np
    return float(np.sqrt(np.mean(np.square(campioni)))) if len(campioni) else 0.0


def silenzioso(campioni, soglia=SOGLIA_SILENZIO):
    return energia(campioni) < soglia
