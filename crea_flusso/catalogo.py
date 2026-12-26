"""The catalog of the blocks of the flows explained to the LLM that designs a flow: for every type what it is for, the
fields (with the names the engine uses, so the block passes FlowStore.validate without translations), the inputs, the
outputs and an example. The tests check that it covers all the NODE_TYPES of the program and that every example is a valid
block: a new block without an entry here makes the tests fail, it does not silently disappear from the prompt.

The texts are in the language of the program: BLOCCHI, AVANZATI, OPZIONALI and REGOLE are built when they are read (see
__getattr__). Types, fields, values, inputs and outputs are the ones stored in the flows (Italian): the English texts
explain them, they do not translate them."""
from lingua import t

__all__ = ["testo_catalogo"]  # the lists and the rules: `catalogo.BLOCCHI` and the others, see __getattr__  # it: names


# (type, name, what it is for, fields, inputs, outputs, example): example without id, x and y (bozza adds them)
def _blocchi():
    return [
        ("module", t("Module"),
         t("a decision model reads the text of the module and answers its questions"),
         {"template": t("the name of the module (one of those listed or created with crea_moduli)"),
          "values": t("fixed values of the variables that get no wire, {variable: value} (optional)")},
         t("the variables of the module; @attiva (a branch that decides whether to run it)"),
         t("one per question, with the name of the question: yes/no (towards a condition it is the probability from 0 to 1, "
           'towards a text variable it becomes "sì" or "no"), choice (the chosen value), level (towards a condition the index '
           "from 0, towards a text variable the label)"),
         {"template": "sort_email"}),
        ("condition", t("Condition"),
         t("compares a value and activates a branch"),
         {"op": t("gte (≥), lt (<), eq (=) or ne (≠)"),
          "value": t("what to compare with: threshold 0-1 for a yes/no (usually 0.5), a value for a choice, an index for "
                     'a level, a number for status or calculations, "sì"/"no" (yes/no) for ok, valido, trovato')},
         t("valore (the value, only one); @attiva"),
         t("vero and falso (true and false): they are branches, wire them only to the @attiva input of the blocks to run in "
           "that case"),
         {"op": "gte", "value": 0.5}),
        ("switch", t("Switch"),
         t("one branch for every value of a choice, of a yes/no or of a level"),
         {"cases": t("the values of the branches; empty = the options of what arrives")},
         t("valore (the value); @attiva"),
         t("one branch per case plus altro (anything else) (branches: only towards @attiva)"),
         {"cases": []}),
        ("merge", t("Merge"),
         t("brings the branches together (it passes the first value that arrived) or composes a text or a JSON with several "
           "values"),
         {"mode": t("first (the first available), text (text with the variables) or json"),
          "inputs": t("the names of the inputs (for first and json)"),
          "template": t("for text: the text, with the variables in double braces (they are the inputs)")},
         t("the written inputs (or the variables of the text); @attiva"),
         t("first: valore (the value) and da (which input arrived); text: testo (the text); json: json"),
         {"mode": "text", "template": "Customer: {{customer}}, department: {{department}}"}),
        ("transform", t("Transform text"),
         t("one operation on the text"),
         {"op": t("extract (with a regular expression), replace, upper, lower, title, clean (spaces), truncate, map "
                  "(table value → result)"),
          "pattern": t("what to look for (extract, replace)"),
          "regex": t("true if pattern is a regular expression (replace)"),
          "ignore_case": t("true to ignore upper and lower case"), "replacement": t("the new text (replace)"),
          "length": t("characters kept (truncate)"), "table": t("for map: [[value, result], ...]"),
          "fallback": t("map without a match: empty or original")},
         t("testo (the text); @attiva"),
         t("testo (the resulting text) and trovato (found: yes/no)"),
         {"op": "map", "table": [["high", "3"], ["medium", "2"], ["low", "1"]], "fallback": "original"}),
        ("calc", t("Calculate"),
         t("a formula with the numbers that arrive (+ - * / %, brackets, min max media (mean) somma (sum) arrotonda (round) "
           "abs)"),
         {"inputs": t("the names of the inputs"), "formula": t("e.g. urgency * 2 + refund")},
         t("the written inputs; @attiva"), t("risultato (the result, a number)"),
         {"inputs": ["a", "b"], "formula": "a + b"}),
        ("http", t("HTTP request"),
         t("calls a web service"),
         {"method": t("GET, POST, PUT, PATCH or DELETE"),
          "url": t("http:// or https://, with the variables in double braces (|url to encode them)"),
          "params": t("[[name, value], ...]"), "headers": t("[[name, value], ...]"),
          "body_type": t("json, text or form"), "body": t("the body (JSON: the variables between quotes)"),
          "form": t("[[name, value], ...] for body_type form"),
          "extract": t("[[name, path.in.the.json], ...]: every name becomes an output"), "timeout": t("seconds (1-60)")},
         t("the variables used in the request; @attiva"),
         t("status (number), ok (yes/no), risposta (the response, text), plus one for every name of extract"),
         {"method": "GET", "url": "https://api.example.com/customers/{{customer|url}}", "extract": [["name", "data.name"]]}),
        ("parse", t("Read the response"),
         t("reads a JSON or a key=value text and outputs its fields"),
         {"format": t("auto, json or form"), "fields": t("[[name, path], ...] (e.g. [\"id\", \"ticket.id\"])")},
         t("testo (the text); @attiva"),
         t("valido (valid: yes/no), formato (the format), then every name of fields and name_esiste (it exists: yes/no)"),
         {"format": "auto", "fields": [["id", "ticket.id"]]}),
        ("llm", t("LLM##block"),
         t("a language model writes a text (summary, reply, translation...)"),
         {"model": t("empty = the default LLM"), "system": t("system instructions (optional)"),
          "prompt": t("what to ask, with the variables in double braces"), "max_tokens": t("maximum length (e.g. 512)"),
          "temperature": t("0-2 (e.g. 0.3 for precise texts)")},
         t("the variables of the prompt and of the system; @attiva"),
         t("testo (the text) and token (how many it wrote)"),
         {"prompt": "Write a short and polite reply to this email:\n{{email}}", "max_tokens": 400, "temperature": 0.3}),
        ("output", t("Save results"),
         t("at every run it adds a row to a file on the PC (folder risultati)"),
         {"file": t("name of the file without extension (empty = the name of the flow)"), "format": t("csv or jsonl"),
          "columns": t("the names of the columns (letters, digits and _)")},
         t("one per column; @attiva"),
         t("none (final block)"),
         {"file": "sorted_emails", "format": "csv", "columns": ["department", "urgency"]}),
        ("browser", t("Browser"),
         t("opens a page in Chrome on the PC, performs actions and reads the page"),
         {"url": t("the address, with the variables"), "wait": t("load, idle, selector or ms"),
          "wait_selector": t("CSS selector to wait for (wait selector)"), "wait_ms": t("milliseconds (wait ms)"),
          "actions": t("[{do: click|type|key|scroll|wait, selector, text, key, ms}, ...]"),
          "extract": t("[[name, CSS selector], ...] or [[name, selector, attribute], ...]"),
          "text": t("true for the testo output (default)"), "html": t("true for the html output"),
          "screenshot": t("empty, viewport or full (it goes to the @immagini input of a module)")},
         t("the variables used; @attiva"),
         t("status, ok (yes/no), titolo (the title), url, testo (the text), html and screenshot if requested, plus one for "
           "every name of extract"),
         {"url": "https://example.com/{{page}}", "wait": "load", "extract": [["price", ".price"]]}),
        ("php_audit", t("PHP analysis"),
         t("static security analysis of a PHP file before the decision model: dangerous functions, obfuscation, user input, "
           "webshell patterns, verdict CLEAN/REVIEW/SUSPICIOUS"),
         {"soglia_review": t("score from which it is REVIEW (e.g. 15)"),
          "soglia_sospetto": t("score from which it is SUSPICIOUS (e.g. 40)"),
          "contesto": t("lines around the flagged ones (e.g. 1)"),
          "max_righe": t("lines at most in the excerpt (e.g. 80)")},  # it: key
         t("codice (the text of the file, for example the response of an HTTP request); nome (the name, optional); @attiva"),
         t("verdetto (the verdict, a choice: CLEAN, REVIEW, SUSPICIOUS), punteggio (score), critiche (critical), decoder, "
           "dinamiche (dynamic calls), file_rete (file and network), input, flag (numbers), webshell (yes/no), riassunto "
           "(summary) and estratto (excerpt) (texts to give to a module), righe (lines), json"),
         {"soglia_review": 15, "soglia_sospetto": 40}),
    ]


# blocks that run another saved flow: only if the request asks for them and the body flow already exists
def _avanzati():
    return [
        ("loop", t("Loop"),
         t("runs a saved flow (the body) round after round until a terminator stops it"),
         {"body_flow": t("the name of the body flow (it must exist)"), "inputs": t("the names of the inputs"),
          "max_giri": t("maximum of the rounds (1-1000)"),
          "terminatore": t("json (the body gives a JSON {\"status\": \"ok\", \"data\": ...}: it stops with status ok) or "
                           "decisione (it stops with the answer of a module)"),
          "campo": t("with json: the field that stops it (status)"), "atteso": t("with json: the value that stops it (ok)"),
          "campo_dati": t("with json: the field with the data (data)"),
          "modo": t("with decisione: sino (yes/no) or soglia (threshold)"),
          "soglia": t("with decisione and soglia: 0-1"),
          "gate_output": t("with decisione: the output of the body that decides (e.g. m1.ready)"),
          "body_output": t("the output of the body to read (id.output)")},
         t("the written inputs; @attiva"),
         t("dato (the data), ultimo (last), esito (outcome), completato (completed: yes/no), giri (rounds), cartella (folder)"),
         {"body_flow": "body", "max_giri": 10, "terminatore": "json"}),
        ("video", t("Video"),
         t("extracts the frames of a video or of a stream and gives them one by one to a saved flow"),
         {"sorgente": t('file in assets/, address or stream (or empty and "sorgente" among the inputs, from a wire)'),
          "inputs": t("names of the inputs passed to the body (sorgente among them to take it from a wire)"),
          "modo": t("tutti (all), ogni_n (every n) or ogni_t (every t seconds)"), "n": t("with ogni_n: one frame every n"),
          "t_secondi": t("with ogni_t: one frame every t seconds"),  # it: key
          "body_flow": t("the name of the body flow (it must exist)"),
          "body_output": t("the output of the body to read (id.output)"),
          "max_fotogrammi": t("maximum (1-10000)")},
         t("the written inputs; @attiva"),
         t("immagine (the last image), risultati (results), fotogrammi (frames), saltati (skipped), falliti (failed), "
           "cartella (folder), esito (outcome)"),
         {"sorgente": "video.mp4", "modo": "ogni_t", "t_secondi": 1, "body_flow": "body"}),  # it: key
    ]


# blocks that are there only if the program allows them (Forecast: Timestral among those allowed on the page)
def _opzionali():
    return [
        ("timestral", t("Forecast (Timestral)"),
         t("forecasts the next values of a series of numbers (sales, consumption, prices, temperatures) with the Timestral "
           "model"),
         {"orizzonte": t("how many steps to forecast (1-1024)"),
          "banda": t("80, 90 or 98 (width of the band basso-alto)"),
          "soglia": t("change % below which the trend is stable (e.g. 1)"),
          "log": t("true for always positive series that grow in percentage (prices)"),
          "inputs": t("names of the covariates (other series that go with the series, optional)"),
          "campo": t("for a JSON of objects or lists: the field or the column (0, 1...) to read")},
         t("serie (the series, numbers: 1, 2, 3 or one per line, CSV or JSON, for example the response of an HTTP request); "
           "the written covariates; @attiva"),
         t("previsione (forecast), basso (low), alto (high) (JSON lists), prossimo (next), finale (final), ultimo (last), "
           "variazione (change, %), prob_sale (probability of a rise, 0-1), incertezza (uncertainty, %), punti (points) "
           "(numbers), tendenza (trend, a choice: sale = up, scende = down, stabile = stable)"),
         {"orizzonte": 12, "banda": "80", "soglia": 1}),
        ("profondita", t("Depth"),
         t("measures how far every point of a photo is, in meters (Depth Anything on the PC)"),
         {"scena": t("interni (indoors) or esterni (outdoors) (the right model)"),
          "punto": t("\"x,y\" in percent for al_punto (e.g. \"50,50\")"),
          "salva": t("true to save photo, map and numbers on the PC"),  # it: key
          "colori": t("turbo or grigio (gray) (the map)")},
         t("immagine (the image: screenshot of the Browser, frame of the Video, file in assets like foto/x.jpg or an "
           "address; without a wire the photo loaded with the run); @attiva"),
         t("mappa (the map, an image, it goes to the @immagini dot of a module), vicino (nearest), lontano (farthest), "
           "media (mean), al_punto (at the point), sinistra (left), centro (center), destra (right) (meters), larghezza "
           "(width), altezza (height), griglia (grid, 8x8 meters, JSON), file"),
         {"scena": "interni", "punto": "50,50"}),
        ("tribe", t("Brain activity (TRIBE v2)"),
         t("from a video, an audio or a photo the predicted brain activity (average subject, TRIBE v2 on the PC): 18 "
           "constructs (attention, valence, language, persuasion...), indexes, verdicts and signals over time in CSV and "
           "JSON; slow (about 10 s of computing per second of video, plus one minute)"),
         {"media": t("auto, video, audio, foto (photo) or testo (text, read aloud with Google's speech synthesis)"),
          "durata_foto": t("seconds of the still video made from a photo (5)"),  # it: key
          "salva": t("true to save JSON and CSV in risultati/tribe"),  # it: key
          "formato": t("entrambi (both), json or csv"),
          "nome": t("beginning of the name of the saved files")},
         t("file (a file in assets like video/spot.mp4, an https address, an image from a wire; with type testo the "
           "text; without a wire the photo loaded with the run); @attiva"),
         t("valenza (valence, a choice: positive, neutral, negative), approach (choice: approach, neutral, avoidance), "
           "wanting (choice: high, average, low), modalita (mode, a choice: visual, balanced, auditory), engagement, "
           "impact, efficiency, persuasion_index, social_understanding (z, numbers), durata (duration, seconds), riassunto "
           "(summary, a short text to give to a module), punti_deboli (weak points), trascrizione (transcript), segnali_csv "
           "(signals), costrutti_csv (constructs), json, file"),
         {"media": "auto", "salva": True, "formato": "entrambi"}),  # it: key
        ("voce", t("Speech (microphone)"),
         t("transcribes speech into text in real time with Voxtral on the PC: from the microphone of the page (in Run: "
           "Speak and run) or from an audio/video file; with a body flow it runs that flow at every sentence while you speak"),
         {"silenzio_s": t("seconds of silence that close the microphone (1-30, 3)"),
          "durata_max": t("seconds of microphone at most (5-3600, 120)"),
          "body_flow": t("optional: saved flow to run for every sentence (it gets frase = the sentence and numero = its "
                         "number)"),
          "inputs": t("names of other inputs passed to the body flow")},
         t("audio (optional: a file in assets like audio/riunione.mp3 or an https address; without it, the microphone of "
           "the page); @attiva"),
         t("testo (the whole text), frasi (sentences, JSON list), n_frasi (how many), parole (words), durata (duration, "
           "seconds), risultati (with the body: its outputs, one per sentence, JSON list)"),
         {"silenzio_s": 3, "durata_max": 120}),
        ("chiamata", t("Call (speech in a loop)"),
         t("spoken conversation in real time, like a phone call: every spoken turn goes to the body flow that replies, the "
           "reply is read aloud and it listens again, until Hang up (same model as Speech)"),
         {"body_flow": t("required: saved flow that replies (it gets frase = the sentence, numero = its number, storia = "
                         "the conversation so far; its last output is the reply)"),
          "body_output": t("optional: id.output of the body to say (e.g. g1.testo)"),
          "pausa_s": t("seconds of pause that close the turn (0.3-5, 1.2)"),
          "saluto": t("optional: the first sentence said"),
          "silenzio_s": t("seconds without anyone speaking that close the call (10-600, 60)"),
          "durata_max": t("seconds at most (10-3600, 600)"), "inputs": t("names of other inputs passed to the body")},
         t('the inputs written in inputs (the microphone is the one of the page: in Run "Call"); @attiva'),
         t("trascrizione (transcript), turni (turns, JSON list), n_turni (how many), durata (duration), ultima_frase (last "
           "sentence), ultima_risposta (last reply), motivo (reason of the end)"),
         {"pausa_s": 1.2, "silenzio_s": 60, "durata_max": 600}),
        ("maschera", t("Mask (cutout)"),
         t("removes the background of a photo (BiRefNet on the PC): cutout transparent or on a color, mask, where the subject "
           "is"),
         {"modello": t("oggetti (objects, default), veloce (fast) or ritratto (portrait, people)"),  # it: key
          "sfondo": t("trasparente (transparent), bianco (white), nero (black), grigio (gray) or sfocato (blurred)"),
          "salva": t("true to save cutout and mask")},  # it: key
         t("immagine (the image: screenshot, frame, cutout, file in assets like foto/x.jpg or an address; without a wire "
           "the photo loaded with the run); @attiva"),
         t("ritaglio (cutout), soggetto (subject), maschera (mask) (images), copertura (coverage, %), riquadro (box, JSON), "
           "centro_x, centro_y (center, %), larghezza (width), altezza (height), file"),
         {"modello": "oggetti", "sfondo": "trasparente"}),  # it: key
        ("rileva", t("Detect (objects)"),
         t("finds in the photo the objects written in words, even never seen before (zero-shot, on the PC): how many, "
           "where, the most certain one"),
         {"etichette": t("the objects to look for separated by commas (e.g. person, dog, red car)"),
          "modello": t("veloce (fast) or preciso (accurate)"), "soglia": t("minimum score in % (30)")},  # it: key
         t("immagine (the image, as in Mask); etichette (labels, optional: a wire wins over the field); @attiva"),
         t("oggetti (objects, JSON), n (how many), trovato (found: yes/no), etichette_trovate (labels found), conteggi "
           "(counts, JSON), migliore (best, a choice among the labels: it goes to a Switch), punteggio (score), centro_x, "
           "centro_y (center), ritaglio (cutout, image of the most certain object), riquadri (boxes, image), larghezza "
           "(width), altezza (height)"),
         {"etichette": "person, car", "modello": "veloce", "soglia": 30}),  # it: key
        ("classifica", t("Classify (photo)"),
         t("tells which label written in words matches a photo (zero-shot, SigLIP 2 on the PC)"),
         {"etichette": t("the labels to choose from separated by commas (e.g. receipt, invoice, product)"),
          "modo": t("una (one, the best match) or più (several, all those above the threshold)"), "soglia": t("in % (50)"),
          "frase": t("the sentence around the label (a photo of {}.)"),
          "modello": t("veloce (fast) or preciso (accurate)")},  # it: key
         t("immagine (the image, as in Mask); etichette (labels, optional); @attiva"),
         t("classe (class, a choice among the labels: it goes to a Switch), punteggio (score, 0-1), certezza (certainty, "
           "0-1), punteggi (scores, JSON), classi (classes, JSON list), trovato (found: yes/no)"),
         {"etichette": "cat, dog", "modo": "una"}),  # it: stored value
        ("python", t("Python (function of the PC)"),
         t("runs a Python function of the files in the folder funzioni/ of the PC: the parameters are the inputs, the "
           "return value the outputs (one value, several values or a dict)"),
         {"funzione": t("file.name of a function in the folder funzioni (e.g. numeri.sconto, numeri.statistiche, "
                        "testi.parole_chiave, immagini.colore_medio)"), "tempo_max": t("seconds at most (30)")},
         t("the parameters of the function (those with a default value are optional); @attiva"),
         t("those of the function: risultato (the result), or risultato_1, risultato_2…, or the names of the fields"),
         {"funzione": "numeri.sconto"}),  # it: stored value
        ("testo3d", t("Text to 3D (object)"),  # it: stored value
         t("from a sentence IN ENGLISH to a 3D object (.glb with its colors) and its preview, with TRELLIS on the PC (~7 "
           "s); a sentence in another language must first be translated with an llm block"),
         {"descrizione": t("the object in English (e.g. a red wooden chair)"),
          "qualita": t("bassa (low), media (medium) or alta (high)"),
          "seme": t("integer: same seed, same object (change it for a variant)"),
          "nome": t("beginning of the name of the file")},
         t("testo (the description, optional: a wire or a value wins over the field), seme (the seed, optional); @attiva"),
         t("anteprima (preview, image), glb (the file in risultati/3d), vertici (vertices), facce (faces), secondi "
           "(seconds), seme (seed)"),
         {"descrizione": "a red wooden chair", "qualita": "media"}),
        ("musica", t("Music (song)"),
         t("a song (48 kHz, in risultati/musica) from a style and a text with YuE2 on the PC; empty text = instrumental; "
           "~0.4 s of computing per second of song"),
         {"stile": t("genre, voice, instruments, language and tempo (e.g. English pop, female vocal, acoustic guitar, 100 "
                     "BPM)"),
          "testo": t("the lyrics with the sections [Verse] and [Chorus] (empty: instrumental)"),  # it: key
          "max_secondi": t("0 = as long as the score (~60 s), otherwise 10-360"), "formato": t("wav or flac")},  # it: key
         t("testo (the lyrics), stile (the style), seme (the seed), spartito (the score) (optional: a wire wins over the "
           "field, e.g. the lyrics written by an llm or the score of another song); @attiva"),
         t("audio (the file), secondi (seconds), troncata (cut: yes/no), strumentale (instrumental: yes/no), seme (seed), "
           "spartito (the score: it goes to the spartito of another Music block for the same melody)"),
         {"stile": "English pop, female vocal, 100 BPM", "max_secondi": 0}),  # it: key
    ]


def _regole():
    return t("""How a flow works:
- The start block (the input, it is already there: do not put it in blocchi) has one output for every input field of the flow.
- A wire takes an output to an input: "from_id.output -> to_id.input" (start.email -> classify.email).
- Every variable of a block gets only one wire, or a fixed value (values), or, if it has the same name as an input field,
  it takes it on its own without a wire.
- The branches (vero/falso of a condition, the branches of a Switch) go only to the @attiva input: the block runs only
  if that branch is taken. Never a branch on a variable. To bring two branches together: Merge (mode first).
- The value of a condition arrives on the valore input. The yes/no of a MODULE (a probability) is compared with
  gte and a threshold between 0 and 1; the yes/no of the BLOCKS (ok, valido, trovato, webshell, completato...) are text: eq
  or ne with "sì" or "no". A choice with eq or ne and one of its values, a level with gte or lt and an index from 0.
- No cycles: the wires always go forward. Independent blocks run together on their own.
- Use the modules that are already there when they do what is needed; otherwise create them with crea_moduli.""")


_LISTE = {"BLOCCHI": _blocchi, "AVANZATI": _avanzati, "OPZIONALI": _opzionali, "REGOLE": _regole}  # it: key


def __getattr__(nome):  # the lists in the language of the program, when they are read: at import it is not known yet
    if nome in _LISTE:
        return _LISTE[nome]()
    raise AttributeError(nome)


def _voce(tipo, nome, uso, campi, ingressi, uscite):
    righe = [f"- {tipo} ({nome}): {uso}."]
    if campi:
        righe.append(t("  fields: {list}", list="; ".join(f"{k}: {v}" for k, v in campi.items())))
    righe += [t("  inputs: {list}", list=ingressi), t("  outputs: {list}", list=uscite)]
    return "\n".join(righe)


def testo_catalogo(avanzati=False, opzionali=()):
    """The catalog as text for the prompt (the advanced blocks only if there are flows that can be the body, the optional
    ones only if allowed: opzionali = their types)."""
    voci = _blocchi() + [v for v in _opzionali() if v[0] in opzionali] + (_avanzati() if avanzati else [])
    testo = t("Blocks (type and fields to use exactly as they are written):") + "\n" + "\n".join(_voce(*v[:6]) for v in voci)
    if avanzati:
        testo += t("\n(loop and video only if the request asks for them: the body flow must be among those listed)")
    return testo + "\n\n" + _regole()
