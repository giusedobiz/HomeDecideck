"""In-memory index of the history files (storico.py): opening the page no longer reads all the lines again.

The files only grow at the end, so each one is read once for what it holds and then only for the new lines. The lines are
added up in groups by (area, kind, succeeded, models): with those the totals of any filter are made, and for each group it
is remembered where its lines start in the file, so the page reads only the 200 it shows. A text search has its own index
(the lines that contain the text); the last TESTI_MAX are kept.

Measured on 183,000 lines (61 MB, 4 days): before, every opening took 630 ms; now the first one since the program was started
750 ms and the others 2 ms; an evaluation made in the meantime, before 70 ms on average, now 5. If a file changes in another
way (shortened, edited by hand) it notices and reads it again."""
import heapq
import json
import time
from array import array
from bisect import bisect_left
from collections import OrderedDict

TESTI_MAX = 12
BLOCCO = 256 * 1024
RESPIRO_S = 0.001  # pause between one block and the next: reading everything in one go stopped the running evaluations
FIRMA = 96         # last bytes already read, compared at every reading: if they are different, the file is not the same any more


class _Gruppo:
    __slots__ = ("n", "ms", "tokens_in", "tokens_out", "posti")

    def __init__(self):
        self.n, self.ms, self.tokens_in, self.tokens_out, self.posti = 0, 0.0, 0, 0, array("Q")


def _righe(blocco):
    """The JSON lines of a block (None the damaged ones: the program closed halfway through a write)."""
    righe = blocco.split(b"\n")
    try:
        lette = json.loads(b"[" + b",".join(righe) + b"]")  # all together: much faster than one at a time
        if len(lette) == len(righe):
            return righe, lette
    except ValueError:
        pass
    lette = []
    for r in righe:
        try:
            lette.append(json.loads(r))
        except ValueError:
            lette.append(None)
    return righe, lette


class _File:
    """The index of a file for one search (empty text: all the lines)."""

    def __init__(self, percorso, contiene):
        self.percorso, self.contiene = percorso, contiene
        self._azzera()

    def _azzera(self):
        self.fine, self.firma, self.stato, self.gruppi = 0, b"", None, {}

    def aggiorna(self):
        st = self.percorso.stat()
        stato = (st.st_size, st.st_mtime_ns)
        if stato == self.stato:
            return
        with open(self.percorso, "rb") as fh:
            if self.fine:
                fh.seek(max(0, self.fine - len(self.firma)))
                if st.st_size < self.fine or fh.read(len(self.firma)) != self.firma or st.st_size == self.fine:
                    self._azzera()  # shortened or rewritten
                    fh.seek(0)
            resto = b""
            while dati := fh.read(BLOCCO):
                dati = resto + dati
                taglio = dati.rfind(b"\n") + 1
                if taglio:
                    self._leggi(dati[:taglio - 1])
                    self.fine += taglio
                    self.firma = (self.firma + dati[max(0, taglio - FIRMA):taglio])[-FIRMA:]
                resto = dati[taglio:]
                if len(dati) >= BLOCCO:
                    time.sleep(RESPIRO_S)
        self.stato = stato if not resto else None  # a line written halfway: next time it is looked at again

    def _leggi(self, blocco):
        posto = self.fine
        for riga, item in zip(*_righe(blocco)):
            qui, posto = posto, posto + len(riga) + 1
            if not isinstance(item, dict) or not item.get("id") or (self.contiene and not self.contiene(item)):
                continue
            passi = item.get("steps") or ()
            modelli = (passi[0].get("model"),) if len(passi) == 1 else tuple(dict.fromkeys(s.get("model") for s in passi))
            chiave = (item.get("area"), item.get("kind"), item.get("status") == "ok", modelli)
            g = self.gruppi.get(chiave)
            if g is None:
                g = self.gruppi[chiave] = _Gruppo()
            g.n += 1
            g.ms += item.get("ms") or 0
            g.tokens_in += item.get("tokens_in") or 0
            g.tokens_out += item.get("tokens_out") or 0
            g.posti.append(qui)

    def scelti(self, f):
        """The groups that pass the filters area, kind, model and errors."""
        return [(chiave[2], g) for chiave, g in self.gruppi.items()
                if (not f.get("area") or chiave[0] == f["area"]) and (not f.get("kind") or chiave[1] == f["kind"])
                and (not f.get("model") or f["model"] in chiave[3]) and not (f.get("errors") and chiave[2])]

    def voci(self, gruppi, prima_di=None):
        """The lines of the groups, from the most recent; prima_di: only those with a smaller id."""
        with open(self.percorso, "rb") as fh:
            def leggi(posto):
                fh.seek(posto)
                return json.loads(fh.readline())

            def indietro(posti):
                n = len(posti) if prima_di is None else bisect_left(posti, int(prima_di), key=lambda p: int(leggi(p)["id"]))
                return (posti[i] for i in range(n - 1, -1, -1))
            for posto in heapq.merge(*(indietro(g.posti) for _, g in gruppi), reverse=True):
                yield leggi(posto)


class Indice:
    def __init__(self, contiene):
        """contiene(entry, lowercase text) -> the entry passes the search."""
        self.contiene, self.ricerche = contiene, OrderedDict()  # "" or (text, language) -> {name of the file: _File}

    def file(self, percorsi, testo="", lingua=""):
        """[_File] up to date, in the order of the paths. The files that are gone (too old, history emptied) are forgotten.
        lingua: the one of the texts that contiene looks at."""
        chiave = (testo, lingua) if testo else ""
        prima = self.ricerche.pop(chiave, {})
        cerca = (lambda voce: self.contiene(voce, testo)) if testo else None
        ora = self.ricerche[chiave] = {p.name: prima.get(p.name) or _File(p, cerca) for p in percorsi}
        while len(self.ricerche) > TESTI_MAX + 1:
            self.ricerche.pop(next(k for k in self.ricerche if k))  # the one without a text always stays
        out = []
        for p in percorsi:
            try:
                ora[p.name].aggiorna()
                out.append(ora[p.name])
            except OSError:
                ora.pop(p.name)  # removed while it was being read
        return out

    def svuota(self):
        self.ricerche.clear()
