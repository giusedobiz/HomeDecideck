"""The microphone sessions of the page (Speech and Call blocks): the page opens a session, sends the audio in pieces (PCM
16 bit, 16 kHz, every ~250 ms) and receives the text so far in reply; the running flow (voce.py, chiamata.py) waits for the
sentences or the turns as they are completed, and for the end. It is not a block; the model is given by flusso(on_testo)
(voce_modello.Modello.flusso).

Two modes:
    dictation (Speech)   ends with Stop (fine), after `silenzio_s` seconds of silence after talking, or at
                         `durata_max_s`. Sentences are closed by the final punctuation (. ? ! …) followed by a space,
                         or by the end of the session.
    call (pausa_s)       a pause of `pausa_s` seconds after talking closes the TURN, not the session: the flow replies
                         (rispondi) and the page reads the reply aloud, then it listens again. It ends with Hang up
                         (fine), after `silenzio_s` seconds with nobody talking or at `durata_max_s`."""
import re
import threading
import time
import uuid

from lingua import t

from . import voce_audio as A
__all__ = ["SILENZIO_S", "DURATA_MAX_S", "SCADENZA_S", "SESSIONI_MAX", "ABBANDONO_S", "RITARDO_TAGLIO_S", "frasi_di",
           "turni_di", "Sessione", "Sessioni"]

SILENZIO_S = 3.0          # seconds of silence (after talking) that close the session
DURATA_MAX_S = 120.0      # a session lasts this long at most
SCADENZA_S = 600.0        # a finished session can be read for 10 minutes, then it is removed
SESSIONI_MAX = 4
ABBANDONO_S = 30.0        # an open session that has received no audio for so long (page closed) closes by itself
SORVEGLIA_S = 2.0         # how often the open sessions are checked (as long as there is one)
RITARDO_TAGLIO_S = 0.5    # call: the turn is closed when the model has processed the audio up to half a second
# past the end of the voice plus its own delay (num_delay_tokens): this way it has already written
# the last word too, even if with a busy GPU it lags behind the page. A stream without progress
# (letti) closes half a second of received audio after the pause
# from the first visible character to the punctuation followed by a space: "3.5" or "www.x.it" do not close the sentence
_FRASE = re.compile(r"\S.*?[.!?…]+(?=\s)", re.S)


def frasi_di(testo, finita=False):
    """The complete sentences of a text; with finita also the last piece without punctuation."""
    frasi, fine = [], 0
    for m in _FRASE.finditer(testo):
        frasi.append(m.group().strip())
        fine = m.end()
    if finita and testo[fine:].strip():
        frasi.append(testo[fine:].strip())
    return frasi


def turni_di(testo, tagli, finita=False):
    """The turns of a call: the text between one cut and the next (positions in the text); with finita also the last piece.
    Empty turns (a pause without understood words) do not count."""
    turni, prima = [], 0
    for t in tagli:
        if testo[prima:t].strip():
            turni.append(testo[prima:t].strip())
        prima = max(prima, t)
    if finita and testo[prima:].strip():
        turni.append(testo[prima:].strip())
    return turni


class Sessione:
    def __init__(self, flusso, silenzio_s=SILENZIO_S, durata_max_s=DURATA_MAX_S, orologio=time.monotonic, pausa_s=None):
        self.id = uuid.uuid4().hex[:16]
        self.flusso, self.silenzio_s, self.durata_max_s, self.orologio = flusso, silenzio_s, durata_max_s, orologio
        self.pausa_s = pausa_s      # None: dictation; a number: call (the pause closes the turn)
        self.inizio = self.ultima = orologio()
        self.secondi = 0.0          # seconds of audio received
        self._silenzio = 0.0        # seconds of silence in a row
        self._parlato = False
        self._taglio_a = None       # call: seconds of audio at which the pending turn is closed
        self.tagli = []             # call: where each turn ends in the text
        self.risposte = []          # call: [{"numero", "testo"}] from the body flow, the page reads them aloud
        self.motivo = ""
        self.cv = threading.Condition()
        self._dal_modello = pausa_s is not None and hasattr(flusso, "letti")  # the cut follows the model
        if self._dal_modello:
            flusso.al_progresso = self._progresso

    @property
    def finita(self):
        return self.flusso.finito

    @property
    def chiamata(self):
        return self.pausa_s is not None

    def audio(self, campioni):
        """A piece from the microphone; closes the turn (call) or the session after the silence or the maximum length."""
        if self.motivo:
            return
        self.ultima = self.orologio()
        durata = len(campioni) / A.FREQUENZA
        self.secondi += durata
        if A.silenzioso(campioni):
            self._silenzio += durata
        else:
            self._silenzio, self._parlato = 0.0, True
        self.flusso.spingi(campioni)
        if self.chiamata:
            if not self._dal_modello and self._taglio_a is not None and self.secondi >= self._taglio_a:
                self._taglia()
            if self._parlato and self._silenzio >= self.pausa_s:
                fine_voce = self.secondi - self._silenzio
                self._parlato = False
                self._taglio_a = (fine_voce + RITARDO_TAGLIO_S + self.flusso.ritardo_s if self._dal_modello
                                  else self.secondi + RITARDO_TAGLIO_S)
            if self._silenzio >= self.silenzio_s:
                self.fine("silenzio")
        elif self._parlato and self._silenzio >= self.silenzio_s:
            self.fine("silenzio")
        if not self.motivo and self.secondi >= self.durata_max_s:
            self.fine("durata massima")  # it: stored value

    def _progresso(self, letti):
        """From the model, at every window: closes the pending turn when it has processed enough audio."""
        if self._taglio_a is not None and letti / A.FREQUENZA >= self._taglio_a:
            self._taglia()

    def _taglia(self):
        with self.cv:
            if self._taglio_a is None:
                return
            self._taglio_a = None
            self.tagli.append(len(self.flusso.testo))
            self.cv.notify_all()

    def rispondi(self, numero, testo):
        """Call: the reply to a turn (0 = the greeting), which the page reads aloud."""
        with self.cv:
            self.risposte.append({"numero": numero, "testo": str(testo)})  # it: keys

    def fine(self, motivo="ferma"):  # it: stored value
        """Closes the audio (the model finishes the text in a separate thread)."""
        if self.motivo:
            return
        self.motivo = motivo
        threading.Thread(target=self.flusso.chiudi, daemon=True).start()

    def nuovo_testo(self):
        with self.cv:
            self.cv.notify_all()

    def stato(self):
        testo = self.flusso.testo
        out = {"sessione": self.id, "testo": testo, "frasi": frasi_di(testo, self.finita), "finita": self.finita,  # it: keys
               "motivo": self.motivo, "secondi": round(self.secondi, 2), "errore": self.flusso.errore}  # it: keys
        if self.chiamata:
            with self.cv:
                out.update(turni=turni_di(testo, self.tagli, self.finita), risposte=list(self.risposte))
        return out

    def _attendi(self, pezzi_di, annullato, tempo_max):
        date, limite = 0, self.orologio() + (tempo_max or self.durata_max_s + 120)
        while True:
            with self.cv:
                finita = self.finita
                pezzi = pezzi_di(self.flusso.testo, finita)
                if len(pezzi) <= date and not finita:
                    self.cv.wait(0.25)
            for p in pezzi[date:]:
                yield p
            date = max(date, len(pezzi))
            if finita:
                return
            if annullato() or self.orologio() > limite:
                self.fine("annullata" if annullato() else "tempo massimo")  # it: stored value
                if annullato():
                    raise ValueError(t("Speech: cancelled"))
            if not self.motivo and self.orologio() - self.ultima > self.silenzio_s + 5:
                self.fine("la pagina non manda più audio")  # it: stored value; page closed or network down

    def attendi_frasi(self, annullato=lambda: False, tempo_max=None):
        """Generator: every sentence as soon as it is complete, until the end of the session (or cancelled / time limit)."""
        return self._attendi(frasi_di, annullato, tempo_max)

    def attendi_turni(self, annullato=lambda: False, tempo_max=None):
        """Call, generator: every turn just closed by the pause, until the end (Hang up, silence, length)."""
        return self._attendi(lambda testo, finita: turni_di(testo, list(self.tagli), finita), annullato, tempo_max)


class Sessioni:
    """The microphone sessions opened by the page, each one with its own stream of the model, which apri_flusso opens."""

    def __init__(self, apri_flusso, orologio=time.monotonic, sorveglia_s=SORVEGLIA_S):
        self.apri_flusso, self.orologio, self.sorveglia_s = apri_flusso, orologio, sorveglia_s
        self._s, self._lock = {}, threading.Lock()
        self._sorvegliante = None

    def _pulisci(self):
        adesso = self.orologio()
        for sid, s in list(self._s.items()):
            if s.finita and adesso - s.ultima > SCADENZA_S:
                del self._s[sid]
            elif not s.motivo and adesso - s.ultima > s.silenzio_s + ABBANDONO_S:
                s.fine("la pagina non manda più audio")  # it: stored value; opened and never used by a flow, or page closed

    def apri(self, silenzio_s=SILENZIO_S, durata_max_s=DURATA_MAX_S, pausa_s=None):
        with self._lock:
            self._pulisci()
            if sum(1 for s in self._s.values() if not s.finita) >= SESSIONI_MAX:
                raise ValueError(t("Speech: too many microphone sessions open"))
        sessione = None

        def on_testo(pezzo, testo):
            if sessione:
                sessione.nuovo_testo()
        flusso = self.apri_flusso(on_testo)
        sessione = Sessione(flusso, silenzio_s, durata_max_s, self.orologio, pausa_s)
        with self._lock:
            self._s[sessione.id] = sessione
            if not (self._sorvegliante and self._sorvegliante.is_alive()):
                self._sorvegliante = threading.Thread(target=self._sorveglia, daemon=True)
                self._sorvegliante.start()
        return sessione

    def _sorveglia(self):
        """As long as there is an open session: closes the abandoned ones (the model stays busy while they are open)."""
        while True:
            time.sleep(self.sorveglia_s)
            with self._lock:
                self._pulisci()
                if all(s.motivo for s in self._s.values()):
                    self._sorvegliante = None
                    return

    def get(self, sid):
        s = self._s.get(str(sid or ""))
        if not s:
            raise ValueError(t("Speech: microphone session not found (expired or never opened)"))
        return s
