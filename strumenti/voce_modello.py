"""The speech recognition model on the PC (Voxtral Mini 4B Realtime by Mistral, Apache 2.0, folder
models/automatic_speech_recognition/VOXTRAL_REALTIME): voice -> text in real time, excellent in Italian. It is not a
block: voce.py and the microphone sessions (voce_sessioni.py) use it.

One manager for the program (Modello): the model is loaded on the GPU at the first use (bfloat16, ~9 GB) and unloaded
after INATTIVO_S without work. Two ways:
    trascrivi(audio)          a whole audio (float32, 16 kHz, mono) -> text
    flusso(on_testo)          a streaming session: the audio is pushed as it comes (spingi), the text comes out while it
                              arrives (on_testo and .testo), chiudi() waits for the end. The model receives the audio as a
                              generator that waits for the new pieces: one token every 80 ms of audio, with the delay
                              chosen by the model (480 ms by default).
One session or one transcription at a time (lock). The libraries (transformers, mistral-common, torch) are imported at
the first use: the program starts just the same without them."""
import importlib.util
import threading
import time
from pathlib import Path

from lingua import language, t

from . import gestore_pc, gpu_pc

__all__ = ["INATTIVO_S", "FILE_MODELLO", "FREQUENZA", "Modello", "Flusso"]  # it: names

INATTIVO_S = 900                     # 15 minutes without work: it is unloaded
FREQUENZA = 16000                    # the model wants 16 kHz mono audio
FILE_MODELLO = ("config.json", "processor_config.json", "tekken.json", "model.safetensors")
LIBRERIE = ("torch", "transformers", "mistral_common", "numpy")
_CONTROLLO_S = 30


def _carica_vero(cartella):
    """(processor, model, device): GPU in bfloat16 if there is one."""
    import torch
    from transformers import VoxtralRealtimeForConditionalGeneration, VoxtralRealtimeProcessor
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    processore = VoxtralRealtimeProcessor.from_pretrained(str(cartella))
    modello = VoxtralRealtimeForConditionalGeneration.from_pretrained(
        str(cartella), dtype=torch.bfloat16 if dispositivo == "cuda" else torch.float32).to(dispositivo).eval()
    return processore, modello, dispositivo


def _libera_vero():
    import gc
    gc.collect()  # circular references (generate, streamer) before giving the memory back
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except ImportError:
        pass


def streamer_subito(tokenizer):
    """A streamer that gives every piece of text right away, the last word too: TextIteratorStreamer holds it until a space
    arrives, and in a pause (the end of a turn of the Call) it would stay there until the next word, ending up in the wrong
    turn. Tekken text can be decoded token by token (it joins the same way): only a character split between two tokens (half
    of its UTF-8, "\\ufffd") is held until the rest arrives."""
    from transformers import TextIteratorStreamer

    class Subito(TextIteratorStreamer):
        def put(self, value):
            if len(value.shape) > 1:
                value = value[0]
            self.token_cache.extend(value.tolist())
            testo = self.tokenizer.decode(self.token_cache, **self.decode_kwargs)
            if testo.endswith("\ufffd"):
                return
            self.token_cache = []
            if testo:
                self.on_finalized_text(testo)
    return Subito(tokenizer, skip_special_tokens=True)


SCARTO = FREQUENZA * 10              # most samples already given to the model that are kept (then dropped together)


class Flusso:
    """A streaming session: spingi(audio) adds samples (float32 16 kHz), chiudi() adds the final silence that empties the
    delay of the model and waits for the last text. on_testo(piece, text) at every new piece."""

    def __init__(self, caricato, on_testo=lambda pezzo, testo: None, fine_lavoro=lambda: None):
        import numpy as np
        self._np = np
        self.processore, self.modello, self.dispositivo = caricato
        self.on_testo, self._fine_lavoro = on_testo, fine_lavoro
        self._audio, self._da = np.zeros(0, dtype=np.float32), 0  # the audio not heard yet and the sample it starts from
        self._cv = threading.Condition()
        self._chiuso = self._finito = False
        self.testo, self.errore, self.campioni = "", None, 0
        self.letti = 0              # samples already given to the model (how far it got: with a busy GPU it lags behind)
        self.ritardo_s = 0.5        # the model writes a word about this long after hearing it (from the first piece)
        self.al_progresso = None    # al_progresso(letti) at every window given to the model (the Call closes the turns)
        self._thread = threading.Thread(target=self._genera, daemon=True)
        self._thread.start()

    def spingi(self, audio):
        audio = self._np.asarray(audio, dtype=self._np.float32).reshape(-1)
        with self._cv:
            if self._chiuso:
                return
            self._audio = self._np.concatenate([self._audio, audio])
            self.campioni += audio.size
            self._cv.notify_all()

    def chiudi(self, attesa=60.0):
        """End of the audio: the final silence, then it waits for the last text (`attesa` seconds at most)."""
        p = self.processore
        with self._cv:
            if not self._chiuso and not self._finito:
                coda = p.num_right_pad_tokens * p.raw_audio_length_per_tok
                self._audio = self._np.concatenate([self._audio, self._np.zeros(coda, dtype=self._np.float32)])
                self._chiuso = True
                self._cv.notify_all()
        self._thread.join(attesa)
        return self.testo

    @property
    def finito(self):
        return self._finito

    def _aspetta(self, fine):
        """Waits until there are at least `fine` samples; False if the session is closed and there will not be."""
        with self._cv:
            while self._da + self._audio.size < fine and not self._chiuso:
                self._cv.wait(0.5)
            return self._da + self._audio.size >= fine

    def _tratto(self, inizio, fine):
        """The samples from inizio to fine; the ones before are no longer needed: in a long call, copying the whole audio at
        every piece from the microphone would cost more and more."""
        with self._cv:
            pezzo = self._audio[inizio - self._da:fine - self._da]
            if inizio - self._da > SCARTO:
                self._audio, self._da = self._audio[inizio - self._da:].copy(), inizio
            return pezzo

    def _pezzi(self, primo):
        """The generator of the features: the first piece (already there), then a window every 80 ms of audio."""
        p, torch_dtype = self.processore, self.modello.dtype
        yield primo.input_features
        fe = p.feature_extractor
        mel = p.num_mel_frames_first_audio_chunk
        while True:
            inizio = mel * fe.hop_length - fe.win_length // 2
            fine = inizio + p.num_samples_per_audio_chunk
            if not self._aspetta(fine):
                return
            pezzo = self._tratto(inizio, fine)
            x = p(pezzo, is_streaming=True, is_first_audio_chunk=False, return_tensors="pt")
            self.letti = fine
            if self.al_progresso:  # here the text of the audio up to letti - delay has already left the streamer
                self.al_progresso(fine)
            yield x.input_features.to(self.dispositivo, dtype=torch_dtype)
            mel += p.audio_length_per_tok

    def _genera(self):
        try:
            p = self.processore
            if not self._aspetta(p.num_samples_first_audio_chunk):
                return  # closed before half a second of audio: nothing to transcribe
            with self._cv:
                inizio = self._audio[:p.num_samples_first_audio_chunk]
            primo = p(inizio, is_streaming=True, is_first_audio_chunk=True, return_tensors="pt")
            primo = primo.to(self.dispositivo, dtype=self.modello.dtype)
            try:  # the delay chosen by the model: num_delay_tokens tokens of 80 ms (480 ms by default)
                self.ritardo_s = int(primo.num_delay_tokens) * p.raw_audio_length_per_tok / FREQUENZA
            except (TypeError, ValueError, AttributeError):
                pass
            streamer = streamer_subito(p.tokenizer)

            def genera():
                try:
                    self.modello.generate(input_ids=primo.input_ids, input_features=self._pezzi(primo),
                                          num_delay_tokens=primo.num_delay_tokens, streamer=streamer)
                except Exception as exc:  # noqa: BLE001 - without end() the streamer would wait forever
                    self.errore = f"{type(exc).__name__}: {exc}"[:300]
                    streamer.end()
            lavoro = threading.Thread(target=genera, daemon=True)
            lavoro.start()
            for pezzo in streamer:
                if pezzo:
                    self.testo += pezzo
                    self.on_testo(pezzo, self.testo)
            lavoro.join()
        except Exception as exc:  # noqa: BLE001 - the error stays in the session, the program goes on
            self.errore = f"{type(exc).__name__}: {exc}"[:300]
        finally:
            with self._cv:
                self._chiuso = self._finito = True
                self._audio = self._np.zeros(0, dtype=self._np.float32)
            # a finished session can still be read for minutes (voce_sessioni): it must not hold the model on the GPU
            self.modello = None
            self._fine_lavoro()


class Modello:
    def __init__(self, cartella, log=lambda t: None, inattivo_s=INATTIVO_S, carica=_carica_vero, libera=_libera_vero,
                 orologio=time.monotonic, misure=None, prima=lambda: None):
        self.misure = misure or gpu_pc.Misure()
        self.prima = prima      # from the program, before loading: room on the GPU (ValueError if there is none)
        self.cartella = cartella if callable(cartella) else (lambda: cartella)
        self.log, self.inattivo_s, self.orologio = log, inattivo_s, orologio
        self._carica, self._libera = carica, libera
        self._caricato, self._da, self._dove, self._timer = None, None, None, None
        self._lock = threading.Lock()          # one session or transcription at a time
        self._in_uso = False
        self._controllo = (None, 0.0, None)

    def _dir(self):
        return Path(self.cartella() or "")

    def disponibile(self):
        """(True, "") if it can be used, otherwise (False, reason for the page, without paths of the PC)."""
        cartella = self._dir()
        prima, quando, esito = self._controllo
        chiave = str(cartella), language()
        if prima == chiave and self.orologio() - quando < _CONTROLLO_S:
            return esito
        if not str(cartella) or not cartella.is_dir():
            esito = (False, t("Speech: model not installed (models/automatic_speech_recognition/VOXTRAL_REALTIME)"))
        elif any(not (cartella / f).is_file() for f in FILE_MODELLO):
            esito = (False, t("Speech: the model folder needs {files}", files=", ".join(FILE_MODELLO)))
        elif not gestore_pc.safetensors_completo(cartella / "model.safetensors"):
            esito = (False, t("Speech: the model file is incomplete (download interrupted or in progress)"))
        else:
            manca = [m for m in LIBRERIE if importlib.util.find_spec(m) is None]
            esito = (False, t("Speech: the library {libraries} is missing (python -m pip install transformers "
                              "\"mistral-common[audio]\")", libraries=", ".join(manca))) if manca else (True, "")
        self._controllo = (chiave, self.orologio(), esito)
        return esito

    def stato(self):
        return {"caricato": self._caricato is not None, "in_uso": self._in_uso, "dispositivo": self._dove,  # it: keys
                "memoria_mib": self.misure.memoria("voce")[0]}

    def _modello(self):
        cartella = str(self._dir())
        if self._caricato is not None and self._da == cartella:
            return self._caricato
        ok, motivo = self.disponibile()
        if not ok:
            raise ValueError(motivo)
        self.prima()
        t0 = self.orologio()
        with gpu_pc.LAVORO:  # the load with the GPU measurements: no other model of the program in the meantime
            prima, rotto = self.misure.prima_del_carico(), None
            try:
                caricato = self._carica(cartella)
            except Exception as exc:  # noqa: BLE001 - broken libraries or files: an error of the block
                rotto = t("Speech: the model does not load: {type}", type=type(exc).__name__)
            if rotto:  # outside the except: while the error is alive it holds the pieces of the model already on the GPU
                self._libera()
                raise ValueError(rotto)
            self.misure.dopo_il_carico("voce", prima)
        self._caricato, self._da, self._dove = caricato, cartella, caricato[-1]
        self.log(t("Speech: Voxtral loaded on {device} in {s} s", device=self._dove, s=f"{self.orologio() - t0:.1f}"))
        return caricato

    def _rimanda_scarico(self):
        if self._timer:
            self._timer.cancel()
        if self.inattivo_s:
            self._timer = threading.Timer(self.inattivo_s, self.scarica)
            self._timer.daemon = True
            self._timer.start()

    def scarica(self):
        """Takes the model off the GPU (not during a session): the next use loads it again."""
        if not self._lock.acquire(blocking=False):
            return
        try:
            if self._caricato is None:
                return
            self._caricato = None
            self._libera()
            self.log(t("Speech: Voxtral unloaded (idle)"))
        finally:
            self._lock.release()

    def trascrivi(self, audio, annullato=None):
        """The text of a whole audio (float32, 16 kHz, mono); annullato(): the flow has been stopped."""
        fermo = annullato or (lambda: False)
        while not self._lock.acquire(timeout=0.5):  # a microphone session in progress: it can be stopped while it waits
            if fermo():
                raise ValueError(t("Speech: transcription cancelled"))
        try:
            self._in_uso = True
            try:
                processore, modello, dispositivo = self._modello()
                prima = self.misure.prima_dell_uso()
                try:
                    import torch
                    x = processore(audio, return_tensors="pt").to(dispositivo, dtype=modello.dtype)
                    # one token every 80 ms of audio (plus delay and tail): without it, generate stops at 238 tokens (~19 s)
                    per_tok = getattr(processore, "raw_audio_length_per_tok", 1280) or 1280
                    criteri = {}
                    if annullato:  # checked at every token (80 ms of audio)
                        from transformers import StoppingCriteriaList
                        criteri["stopping_criteria"] = StoppingCriteriaList([lambda ids, punteggi, **k: torch.full(
                            (ids.shape[0],), fermo(), dtype=torch.bool, device=ids.device)])
                    with torch.inference_mode():
                        uscita = modello.generate(**x, max_new_tokens=len(audio) // per_tok + 256, **criteri)
                    if fermo():
                        raise ValueError(t("transcription cancelled"))
                    testo = processore.batch_decode(uscita, skip_special_tokens=True)[0]
                except (RuntimeError, ValueError) as exc:
                    raise ValueError(t("Speech: {error}", error=exc)) from None
                self.misure.dopo_l_uso("voce", prima)
                return testo.strip()
            finally:
                self._in_uso = False
                self._rimanda_scarico()
        finally:
            self._lock.release()

    def flusso(self, on_testo=lambda pezzo, testo: None, attesa=30.0):
        """A streaming session (Flusso); ValueError if another one has been in progress for more than `attesa` seconds."""
        if not self._lock.acquire(timeout=attesa):
            raise ValueError(t("Speech: the microphone is already in use in another session"))
        try:
            caricato = self._modello()
        except Exception:
            self._lock.release()
            raise
        self._in_uso = True

        def fine():
            self._in_uso = False
            self._rimanda_scarico()
            self._lock.release()
        return Flusso(caricato, on_testo, fine)
