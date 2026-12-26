"""The examples of the Music block (YuE2) in the "Music" area: a song from a style and its lyrics; the lyrics written by an
LLM on a theme; a 20-second jingle for a product; an instrumental; three variants with a Loop that changes the seed at every
round (a body); the same melody played again in another style (the score of a Music block to another one). The
songs in risultati/musica, the data in CSV. New names: the ones that are already there are not touched. Written once per
VERSIONE (esempi_area.semina, mark "musica"). Texts and names in English here, translated by lingue/<code>/data."""
import esempi_area
from crea_flusso.bozza import disponi
from lingua import N_

__all__ = ["VERSIONE", "SEME", "semina"]  # and `AREA`, `MODULI`, `FLUSSI`: see __getattr__

VERSIONE, SEME = 1, "musica"
_AREA, _MODULI = "Music", []


def _filo(da, uscita, a, ingresso):
    return {"from": da, "output": uscita, "to": a, "input": ingresso}


def _flusso(nome, descrizione, ingressi, nodi, fili):
    nodi = [{"id": "start", "type": "start"}] + nodi
    return {"name": nome, "description": descrizione, "inputs": ingressi, "nodes": disponi(nodi, fili), "links": fili}


def _musica(id_="m1", **campi):
    base = {"id": id_, "type": "musica", "title": "song", "stile": "English pop, female vocal, acoustic guitar, 100 BPM",
            "testo": "", "max_secondi": 0, "formato": "wav", "cot": "full", "seme": "", "low_vram": False,  # it: key
            "nome": "",
            "values": {}}
    return {**base, **campi}


def _llm(id_, titolo, prompt, max_tokens=300):
    return {"id": id_, "type": "llm", "title": titolo, "model": "", "system": "", "max_tokens": max_tokens,
            "temperature": 0.7, "reasoning": False, "values": {}, "prompt": prompt}


def _salva(id_, file, colonne):
    return {"id": id_, "type": "output", "file": file, "format": "csv", "values": {}, "columns": colonne}


_FLUSSI = [
    _flusso("music_song",
            "The simplest one: write the style (genre, voice, instruments, language, tempo) and the lyrics with [Verse] and "
            "[Chorus]; YuE2 sings the song (~1 minute for a verse and a chorus) in risultati/musica. File and duration in "
            "music_songs.csv.",
            ["style", "lyrics"], [_musica(nome="song"), _salva("o1", "music_songs", ["style", "audio", "seconds"])],
            [_filo("start", "style", "m1", "stile"), _filo("start", "lyrics", "m1", "testo"),  # it: names of the blocks
             _filo("start", "style", "o1", "style"), _filo("m1", "audio", "o1", "audio"),
             _filo("m1", "secondi", "o1", "seconds")]),  # it: names of the blocks
    _flusso("music_from_theme",
            'You give a theme ("summer at the seaside with friends"): an LLM writes the lyrics in English (a verse and a '
            "chorus of four lines), YuE2 sings them in pop style. Theme, lyrics and file in music_from_theme.csv.",
            ["theme"],
            [_llm("g1", "lyrics", "Write the lyrics of a pop song in English about: {{theme}}.\nUse exactly this format, "
                                  "nothing else:\n[Verse]\n4 lines\n\n[Chorus]\n4 lines"),
             _musica(nome="theme"), _salva("o1", "music_from_theme", ["theme", "lyrics", "audio", "seconds"])],
            [_filo("start", "theme", "g1", "theme"), _filo("g1", "testo", "m1", "testo"),  # it: names of the blocks
             _filo("start", "theme", "o1", "theme"),
             _filo("g1", "testo", "o1", "lyrics"), _filo("m1", "audio", "o1", "audio"),  # it: names of the blocks
             _filo("m1", "secondi", "o1", "seconds")]),  # it: names of the blocks
    _flusso("music_jingle",
            "A 20-second jingle for a product: an LLM writes two catchy lines, YuE2 sings them and stops at "
            "20 seconds (fading out). In music_jingle.csv.",
            ["product"],
            [_llm("g1", "jingle", "Write an advertising jingle in English for: {{product}}.\nOnly this format, "
                                   "nothing else:\n[Chorus]\n2 short, catchy lines", 120),
             _musica(nome="jingle", stile="English jingle, upbeat, catchy, male and female vocals, 120 BPM", max_secondi=20),
             _salva("o1", "music_jingle", ["product", "lyrics", "audio"])],
            [_filo("start", "product", "g1", "product"), _filo("g1", "testo", "m1", "testo"),  # it: names of the blocks
             _filo("start", "product", "o1", "product"), _filo("g1", "testo", "o1", "lyrics"),  # it: names of the blocks
             _filo("m1", "audio", "o1", "audio")]),
    _flusso("music_instrumental",
            "A 30-second instrumental (empty lyrics) in the written style, for a video or a presentation. In "
            "music_instrumentals.csv.",
            ["style"], [_musica(nome="instrumental", testo="", max_secondi=30),
                        _salva("o1", "music_instrumentals", ["style", "audio", "seconds"])],
            [_filo("start", "style", "m1", "stile"), _filo("start", "style", "o1", "style"),
             _filo("m1", "audio", "o1", "audio"), _filo("m1", "secondi", "o1", "seconds")]),  # it: names of the blocks
    # the body of the Loop: a variant with the seed of the round (giro: the name the Loop gives it)
    _flusso("music_variant",
            "The body of music_variants: the same song with the seed of the round (20 seconds to be quick). The file "
            "in music_variants.csv.",
            ["style", "lyrics", "giro"],
            [_musica(nome="variant", max_secondi=20), _salva("o1", "music_variants", ["round", "audio", "seed"])],
            [_filo("start", "style", "m1", "stile"), _filo("start", "lyrics", "m1", "testo"),  # it: names of the blocks
             _filo("start", "giro", "m1", "seme"),
             _filo("start", "giro", "o1", "round"), _filo("m1", "audio", "o1", "audio"), _filo("m1", "seme", "o1", "seed")]),
    _flusso("music_variants",
            "Three versions of the same lyrics to choose from: a Loop runs music_variant three times with different seeds. "
            "One row per version in music_variants.csv.",
            ["style", "lyrics"],
            [{"id": "l1", "type": "loop", "title": "versions", "inputs": ["style", "lyrics"], "values": {},
              "body_flow": "music_variant", "body_output": "m1.audio", "max_giri": 3, "terminatore": "json",
              "campo": "status", "errori": "ferma"},  # it: key
             _salva("o1", "music_versions", ["rounds", "last"])],
            [_filo("start", "style", "l1", "style"), _filo("start", "lyrics", "l1", "lyrics"),
             _filo("l1", "giri", "o1", "rounds"),
             _filo("l1", "ultimo", "o1", "last")]),
    _flusso("music_two_styles",
            "The same melody in two styles: the first block sings the lyrics in acoustic pop, its score goes to the "
            "second one, which plays it again in a rock version. The two files in music_two_styles.csv.",
            ["lyrics"],
            [_musica("m1", nome="acoustic", title="acoustic", max_secondi=30),
             _musica("m2", nome="rock", title="rock", stile="English rock, male vocal, electric guitar, drums, 130 BPM",
                     max_secondi=30),
             _salva("o1", "music_two_styles", ["acoustic", "rock"])],
            [_filo("start", "lyrics", "m1", "testo"), _filo("start", "lyrics", "m2", "testo"),  # it: names of the blocks
             _filo("m1", "spartito", "m2", "spartito"), _filo("m1", "audio", "o1", "acoustic"),
             _filo("m2", "audio", "o1", "rock")]),
]


def __getattr__(nome):
    return esempi_area.letto(__name__, nome, AREA=_AREA, MODULI=_MODULI, FLUSSI=_FLUSSI)


def semina(areas, log=lambda testo: None):
    """Adds the example flows to the "Music" area, once per VERSIONE; the id of the area or None."""
    return esempi_area.semina(areas, _AREA, SEME, VERSIONE, _MODULI, _FLUSSI, log,
                              N_("examples of the Music block"), __name__)
