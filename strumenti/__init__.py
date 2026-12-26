"""Tool blocks of the flows: one module per block, all with the same interface. The engine (LMStudioNet.pyw)
uses them only through TOOLS; to add a block a new module and one line here are enough.

Every module exposes:
    TYPE, TITLE        type of the node and default title (columns of the CSV, messages): a stored name, the messages
                       show it with lingua.port
    LENIENT            True: it runs if at least one input arrives (Merge); otherwise it is skipped if one is missing
    BRANCHES           True: the outputs are branches to connect to @attiva (Switch)
    THREADED           (optional) True: slow work (Browser), run in the thread pool of the engine like HTTP
    clean(n)           its own fields validated for FlowStore.validate (readable ValueError)
    inputs(node)       value inputs
    outputs(node, sources)               {output: (type, possible values or None)}; sources = {input: (type, values)}
    check(node, title, sources, fixed, fields)   [("error"|"warning"|"info", message)]
    run(node, arrived, sources)          outputs (or {"branch", "value"} for the branches); arrived = {input: raw value}
    run(node, arrived, sources, ctx)     like this for the THREADED blocks: ctx = {allow_local, allow_webcam, deny_ports,
                                         log, browser_idle, browser_tabs, tmp_dir, run_flow_body, immagini, is_cancelled}
                                         (network policy, log of the program; run_flow_body runs a saved flow: the body
                                         of Loop and Video; immagini: the photos of this run; is_cancelled(): the page
                                         has stopped it). An unexpected error becomes the error of the block; BRANCHES
                                         holds for the THREADED blocks too
    loop_orchestratore.py is not a block: rounds, terminators and writing to tmp/<loop_id>/ for loop.py.
    row(node, title, res)                columns of the results row
    IMMAGINI                             (optional) inputs that accept an image wire (Depth, TRIBE), a tuple or a
                                         function of the node (Merge in first mode: all of its inputs)
    riserva(node)                        (optional) True: an input that does not arrive because its block failed is
                                         expected (Merge in first mode): in a body flow that error does not count, the
                                         body succeeded
    voce_gpu(node)                       (optional) the entry in the GPU plan of a block with a model of the PC
                                         ("pc:timestral", "pc:profondita/esterni", "pc:tribe"): the plan uses it
    CORPO                                (optional) fields of the body flow: (name of the flow, outputs id.output...);
                                         check_flow with get_flow checks that the body exists, has no errors, is not the
                                         flow itself and that the chosen outputs exist (Loop, Video)

The Video goes through video_rete.py: a local proxy checks every address ffmpeg opens by itself (redirects, HLS segments).
The browser_* modules (shared Chrome, CDP client, network filter, tab) are not blocks: they serve browser.py.
timestral_modello.py (the model on the GPU) and timestral_serie.py (reading the numbers) serve timestral.py, which
runs only if the program allows it (configura). The same for profondita.py, with profondita_modello.py (the Depth Anything
models of the DEPTH folder) and profondita_immagini.py (photo, coloured map, summary, saving). Every photo is opened
upright and without transparency with foto_rgb.py (in the process of the Python block too).
php_lessico.py (PHP tokenizer in Python) and php_analisi.py (rules and score) serve php_audit.py.
tribe.py (Brain activity) uses tribe_modello.py (TRIBE v2 in a separate process, with its own Python),
tribe_lavoratore.py (the script that runs in that Python), tribe_ingresso.py (file, address or data URL) and
tribe_uscite.py (CSV, JSON, summary, saving).
voce.py (Speech: microphone of the page or file -> text) uses voce_modello.py (Voxtral Realtime in streaming),
voce_sessioni.py (the microphone sessions) and voce_audio.py (PCM, files with ffmpeg, silence).
chiamata.py (Call: a spoken conversation in a loop with a flow that answers) uses the same model and the sessions
in call mode (a pause closes the turn, the answer goes back to the page that reads it aloud).
maschera.py (cutout), rileva.py (objects written in words) and classifica.py (labels written in words) use
visione.py (photos, labels, saving), their *_modello.py on the common manager gestore_pc.py (like Timestral and
Depth), and etichette_it.py (the Italian labels in English for Detect).
musica.py (Music: style + text -> a song with YuE2) uses musica_modello.py (the musica_lavoratore.py process);
testo3d_modello.py and musica_modello.py are built on the common manager of the worker processes lavoratore_pc.py.
testo3d.py (Text to 3D: a sentence -> a .glb with TRELLIS) uses testo3d_modello.py (the testo3d_lavoratore.py process in
the Python of the TRELLIS folder, running as long as it is needed).
python_blocco.py (Python: a function of the files in the funzioni/ folder of the PC) uses python_funzioni.py (the
signatures read with ast: parameters = inputs, return = outputs) and python_esecutore.py (the python_lavoratore.py
processes that are already waiting).
"""
from . import (browser, calcola, loop, php_audit, profondita, smista, timestral, trasforma, tribe, unisci, video,
               voce, chiamata, maschera, rileva, classifica, python_blocco, testo3d, musica)

TOOLS = {m.TYPE: m for m in (unisci, smista, trasforma, calcola, browser, loop, video, timestral, profondita,
                             php_audit, tribe, voce, chiamata, maschera, rileva, classifica, python_blocco, testo3d,
                             musica)}
