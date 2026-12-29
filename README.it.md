<div align="center">

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/hero-it-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/hero-it-dark.webp">
  <img src="docs/images/film/hero-it-light.webp" width="100%" alt="Il programma come un piccolo diagramma in 3D: i modelli scendono sulla scheda grafica, i cavi si accendono, si accendono la rete di casa, Internet e un cloud, e una richiesta va dal mappamondo alla scheda e torna">
</picture>

# HomeDecideck

**Automazioni con i modelli AI del tuo PC, da usare ovunque.**

Automazioni con l'AI locale su Windows, open source e senza codice: un'alternativa a n8n per gli LLM e i decision model di LM Studio, con visione, voce, musica, 3D e previsioni.<br>Disegni un flusso, gira sulla tua scheda grafica, lo avvii dal telefono: tutto cifrato.

[![Licenza: MIT](https://img.shields.io/badge/licenza-MIT-1e4e8c)](LICENSE)
![Piattaforma: Windows 11](https://img.shields.io/badge/piattaforma-Windows%2011-1e4e8c)
![Python 3.14](https://img.shields.io/badge/python-3.14-1e4e8c)

**[In una pagina, che cosa fa](https://giusedobiz.github.io/HomeDecideck/it/)** · [Per cominciare](#per-cominciare) · [Guardalo al lavoro](#guardalo-al-lavoro) · [Che cosa ci puoi fare](#che-cosa-ci-puoi-fare) · [Guide](#guide) · [Modelli e numeri](#modelli-usati-e-provati) · [Sicurezza](#sicurezza) · [Discussioni](https://github.com/giusedobiz/HomeDecideck/discussions) · [English](README.md)

</div>

> [!NOTE]
> Progetto non ufficiale. Non è affiliato a LM Studio, né approvato o sponsorizzato. Usa LM Studio dall'esterno, con il suo comando da terminale e il suo server locale.

**Hardware di prova.** Tutto è stato sviluppato e provato su **un solo PC con Windows 11 e una NVIDIA GeForce RTX 5090 (32 GB)**. Nessun'altra scheda grafica è stata provata. [Macchina, modelli e numeri misurati](#hardware-di-prova-e-prestazioni).

## Per cominciare

Servono **Windows 11**, **Python 3.14** con Tkinter (compreso nell'installazione di python.org) e **[LM Studio](https://lmstudio.ai)** aperto almeno una volta, perché ci sia il suo comando `lms`, con almeno un decision model scaricato. Provato con LM Studio 0.4.32.

```powershell
git clone https://github.com/giusedobiz/HomeDecideck
cd HomeDecideck
py -m pip install -r requirements.txt
py LMStudioNet.pyw
```

1. Il primo avvio compone la pagina, crea `config.json` con una password casuale e accende il server di LM Studio **solo su questo PC**. Niente è aperto alla rete finché non lo chiedi tu.
2. Nella scheda **Modelli** scegli un modello e caricalo. I campi vuoti sono automatici.
3. Nella scheda **Internet** scegli un tunnel e avvialo. Apri l'indirizzo, o inquadra il QR col telefono, e scrivi la password: sono in **Panoramica**. A casa puoi accendere invece la pagina locale, nella scheda **Rete di casa**: senza tunnel.

Senza finestra: `py LMStudioNet.pyw --help`, per esempio `py LMStudioNet.pyw --public --tunnel cloudflare`.

## Guardalo al lavoro

Sette disegni che si muovono, con dati d'esempio: persone, prezzi e percentuali sono inventati, i blocchi sono quelli del programma. La pagina vera è in [Più da vicino](#più-da-vicino).

### Leggere un messaggio, decidere, agire

Un decision model risponde con probabilità, non con un testo, e una regola le può usare: qui il rimborso spetta, e un modello linguistico prepara la risposta.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/text-it-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/text-it-dark.webp">
  <img src="docs/images/film/text-it-light.webp" width="100%" alt="Un messaggio su un doppio addebito riceve tre risposte, rimborso 97 per cento, squadra fatturazione, molto urgente; poi viene scritta una risposta e salvata una riga">
</picture>

### Guardare una foto

Rileva trova gli oggetti che scrivi a parole, Maschera ne scontorna uno, Classifica sceglie un'etichetta, e una decisione dice se è pronto.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/photo-it-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/photo-it-dark.webp">
  <img src="docs/images/film/photo-it-light.webp" width="100%" alt="Una strada in miniatura dove vengono trovati un'auto, un furgone e una persona; l'auto viene scontornata, è blu e si può mettere in vendita">
</picture>

### Parlare e sentire la risposta

Voce scrive mentre stai ancora parlando; alla pausa una decisione sceglie una delle frasi che hai preparato, e il browser la legge ad alta voce.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/voice-it-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/voice-it-dark.webp">
  <img src="docs/images/film/voice-it-light.webp" width="100%" alt="Un microfono, le parole che compaiono mentre vengono dette, la decisione promemoria 95 per cento e la risposta letta ad alta voce">
</picture>

### Passare un file intero

Carichi un CSV: ogni riga passa nel flusso, più righe insieme, e scarichi lo stesso file con le risposte.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/csv-it-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/csv-it-dark.webp">
  <img src="docs/images/film/csv-it-light.webp" width="100%" alt="Una tabella di messaggi di clienti che si riempie con rimborso, squadra e urgenza, più righe insieme">
</picture>

### Vedere che cosa viene dopo

Previsione dà i prossimi valori di una serie con la loro incertezza; uno smistamento prende il ramo: sale, stabile o scende.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/forecast-it-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/forecast-it-dark.webp">
  <img src="docs/images/film/forecast-it-light.webp" width="100%" alt="Tre anni di prezzi, i prossimi dodici mesi con la loro banda, e il ramo sale scelto">
</picture>

### Usarlo dal telefono

Inquadri il codice nella finestra, scrivi, e la risposta arriva dal tuo PC. Il tunnel in mezzo vede solo dati cifrati.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/phone-it-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/phone-it-dark.webp">
  <img src="docs/images/film/phone-it-light.webp" width="100%" alt="Un telefono inquadra un codice, manda una domanda su un messaggio sospetto in un tunnel cifrato e riceve la risposta dal PC di casa">
</picture>

### Fare un jingle e un oggetto 3D

Una riga diventa un annuncio, un jingle cantato e un oggetto da girare.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/film/idea-it-still.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/film/idea-it-dark.webp">
  <img src="docs/images/film/idea-it-light.webp" width="100%" alt="Un annuncio scritto parola per parola, un'onda sonora che suona e un'auto giocattolo blu che gira">
</picture>

## Che cosa ci puoi fare

Ogni riga è un blocco. Colleghi i blocchi su una tela: quello che esce da uno entra nel successivo. Tempi e memoria della GPU sono misurati sulla RTX 5090; una casella vuota vuol dire che non c'è un numero registrato.

| | Che cosa fa | Modello | Memoria GPU | Tempo | Si combina con |
|---|---|---|--:|---|---|
| **Decisioni** (moduli) | Sì/no, scelta multipla o punteggio, ognuno con una probabilità, su testo, JSON, conversazioni e immagini. Tante domande insieme; i testi più lunghi del contesto del modello si dividono e le risposte si uniscono | un decision model in LM Studio | [per modello](#modelli-usati-e-provati) | da 50 a 170 ms, mediana | una condizione o Smista, per agire sulla risposta |
| **Testo** (LLM) | Scrive testo. Crea anche bozze di moduli e di flussi interi da una descrizione a parole | un modello linguistico in LM Studio | per modello | | una decisione che sceglie quando vale la pena scrivere |
| **Maschera** | Toglie lo sfondo | BiRefNet, BiRefNet lite, MODNet&nbsp;\* | 1,7, 0,9 GB; MODNet sulla CPU | circa 0,1 s a foto | Classifica, sul solo soggetto |
| **Rileva** | Trova gli oggetti che scrivi a parole, senza addestramento | OmDet-Turbo, LLMDet tiny&nbsp;\* | 0,6, 1,9 GB | centesimi di secondo | il ritaglio va a Classifica o a Maschera |
| **Classifica** | Dice quale delle tue etichette corrisponde a una foto | SigLIP 2 base, large&nbsp;\* | 0,8, 1,8 GB | centesimi di secondo | Smista: un ramo per etichetta |
| **Profondità** | Stima in metri la distanza di ogni punto di una foto, in interni o all'aperto | Depth Anything V2 Metric Large&nbsp;\* | 2,0 GB | meno di 0,1 s a foto | una decisione che guarda la mappa |
| **Video** | Esegue un flusso su ogni fotogramma di un file, di uno stream o della webcam | nessuno; usa ffmpeg | | | un blocco di visione o una decisione sulle immagini |
| **Voce** | Trascrive il microfono mentre parli, oppure un file audio | Voxtral Mini 4B Realtime&nbsp;\* | 8,7 GB | prime parole dopo 1,5-2 s | un flusso per ogni frase, mentre parli ancora |
| **Chiamata** | Una conversazione a voce: parli, un flusso risponde, il browser legge la risposta | Voxtral Mini 4B Realtime&nbsp;\* | 8,7 GB | | un LLM, o una decisione con frasi pronte |
| **Musica** | Una canzone cantata da uno stile e un testo, o uno strumentale; dà anche lo spartito | YuE2-3B&nbsp;\* | 11,7 GB di picco | 0,4 s per secondo di musica | un LLM che scrive il testo |
| **Testo→3D** | Un oggetto `.glb` a colori da una frase in inglese | TRELLIS-text xlarge&nbsp;\* | 15,1 GB di picco | circa 7 s a oggetto | un LLM che traduce, un Loop per le varianti |
| **Previsione** | I prossimi valori di una serie temporale, con l'incertezza | Timestral 209M&nbsp;\* | 0,9 GB | si carica in 2,5 s, poi circa 37 ms | una richiesta HTTP prima, una decisione dopo |
| **Attività cerebrale** | Prevede come risponde la corteccia di una persona media a un video, un audio, un testo o una foto | TRIBE v2&nbsp;\* | 14,3 GB di picco | 10 s per secondo di video, più un minuto | una decisione che legge il riassunto |
| **Analisi PHP** | Cerca segni di codice malevolo in un file PHP, poi un decision model giudica i casi dubbi | nessuno | | | HTTP, per scaricare il file |
| **Python** | Esegue le tue funzioni: i parametri sono gli ingressi, il return le uscite | nessuno | | | tutto |
| **Browser** | Apre una pagina in un vero Chrome con un profilo pulito: clicca, scrive, legge, fa screenshot | nessuno | | | Classifica, sullo screenshot |
| **HTTP, Loop, condizioni, Smista, Unisci, formule, testi, risultati salvati** | Il collante: chiamare un servizio, ripetere finché qualcosa è vero, scegliere un ramo, calcolare, pulire un testo, scrivere una riga CSV o JSONL | nessuno | | | tutto quello che c'è sopra |

\* **Facoltativi, solo in locale.** Questi modelli non sono inclusi in questo repository e girano solo sul tuo PC. Ognuno li scarica dagli autori originali, alle condizioni degli autori: i collegamenti sono in [Modelli usati e provati](#modelli-usati-e-provati), fonti e licenze in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

![Rileva, Maschera e Classifica al lavoro su una foto, poi una decisione](docs/images/04-vision-it.webp)

**Da una nota vocale a un annuncio, un jingle e un modello 3D.** Voce scrive quello che dici, un modello linguistico scrive l'annuncio, Musica lo canta, Testo→3D crea l'oggetto.

![Voce, un modello linguistico, Musica e Testo→3D in un solo flusso](docs/images/07-voice-music-3d-it.webp)

| Profondità: quanto è lontano? | Previsione: quando vendere? |
|:---:|:---:|
| ![Una mappa di profondità, una condizione sulla distanza e una riga salvata](docs/images/05-depth-it.webp) | ![Una serie di prezzi, la previsione con la banda di incertezza e uno smistamento sulla tendenza](docs/images/06-forecast-it.webp) |

Queste immagini sono la pagina vera, con dati d'esempio e foto disegnate.

### Tre esempi già dentro il programma

**La scheda di un prodotto da una foto.** `foto → Maschera su sfondo bianco → Classifica il soggetto → Unisci in JSON → una riga CSV`<br>
Carichi una foto: ottieni il prodotto su sfondo bianco, la sua categoria e una riga pronta per un negozio online. *(`visione_scheda_prodotto`)*

**Un centralino con cui parli, senza modello generativo.** `la tua voce → Voxtral → decisione: promemoria, domanda, appunto? urgente? → la frase giusta → letta ad alta voce → una riga CSV per turno`<br>
Parli, fai una pausa e senti la risposta; va avanti finché riattacchi. *(`chiamata_centralino`)*

**Che cosa c'è davanti alla telecamera.** `video, un fotogramma al secondo → Profondità → decisione sulla mappa: ostacolo? dove c'è spazio? → un LLM racconta tutto il video`<br>
Due fotogrammi alla volta; quelli con un ostacolo finiscono in un CSV. *(`depth_video`)*

## Guide

Quattro domande, con una risposta anche per chi non installerà mai questo programma.

- **[Che cos'è un decision model e come usarlo in LM Studio](https://giusedobiz.github.io/HomeDecideck/it/guide/decision-model-lm-studio/)**. Probabilità al posto di un testo: sì o no, una scelta, un punteggio. Quando batte un modello linguistico, quando no, e la richiesta per provarlo subito.
- **[Usare LM Studio dal telefono, in casa e fuori](https://giusedobiz.github.io/HomeDecideck/it/guide/lm-studio-dal-telefono/)**. L'app di LM Studio, la rete di casa, una rete privata, un tunnel, una pagina nel browser. Chi può leggere quello che mandi, e i passaggi di ognuna.
- **[Automazioni con modelli AI locali, senza codice](https://giusedobiz.github.io/HomeDecideck/it/guide/automazioni-ai-locale-senza-codice/)**. Email, foto e voce: tre esempi completi, che cosa resta sul tuo PC, e quando conviene scegliere n8n, Node-RED o Langflow.
- **[Quanta memoria GPU serve ai modelli AI locali?](https://giusedobiz.github.io/HomeDecideck/it/guide/memoria-gpu-ai-locale/)**. Numeri misurati su una scheda, che cosa ci sta insieme, come leggerli per una più piccola, e come misurare la tua.

## Perché esiste

[LM Studio](https://lmstudio.ai) fa girare i modelli sul PC. HomeDecideck aggiunge quello che manca per usarli ogni giorno, anche lontano dalla scrivania:

- **Risposte su cui agire.** I *decision model* non scrivono testo: leggono un input e danno probabilità. «Il cliente chiede un rimborso? 0,97» può comandare una regola.
- **Raggiungibile da ovunque, leggibile solo da te.** La pagina passa da un tunnel pubblico, ma domande e risposte si cifrano nel tuo browser e si aprono sul tuo PC.
- **I dati restano a casa.** I modelli girano sulla tua macchina. Non c'è telemetria: prima di ogni versione il programma viene avviato da una cartella pulita, e se tenta di collegarsi da qualche parte la versione non esce. I modelli cloud esistono, ma solo se aggiungi la tua chiave API.

## Più da vicino

**Al lavoro.** Un flusso che trova l'auto in una foto, la ritaglia, ne dice il colore, decide se è pronta e salva una riga. Il blocco che lavora ha il bordo color ottone, e un filo diventa blu quando ci è passato un valore.

![Un flusso al lavoro: trova l'auto in una foto, la ritaglia, ne dice il colore, decide se è pronta e salva una riga](docs/images/demo-it.webp)

**La finestra sul PC.** Dice chi può entrare, carica e libera i modelli, e ha il codice da inquadrare col telefono. Il diagramma è quello in cima a questa pagina.

![La finestra del programma, con il diagramma, i modelli in memoria e il codice per il telefono](docs/images/13-window-it.webp)

**Tutto insieme.** Entrano una foto, una nota vocale e i prezzi passati; escono un annuncio, un jingle, un modello 3D e una riga di CSV.

![Un flusso che da una foto, una nota vocale e i prezzi passati ricava un annuncio, un jingle, un modello 3D e una riga di CSV](docs/images/00-hero-it.webp)

**Flussi.** I blocchi indipendenti girano in parallelo e ogni filo mostra il valore che ci è passato.

![L'editor dei flussi con il risultato di ogni blocco](docs/images/01-flow-editor-it.webp)

**Moduli.** Scrivi l'input una volta con le `{{variabili}}`, aggiungi le domande, lo riusi ovunque. Il programma può misurare se conviene dividere le domande in chiamate parallele, e tiene una divisione solo se le risposte restano le stesse.

![L'editor dei moduli con domande, probabilità e risposte](docs/images/02-module-editor-it.webp)

**Genera.** Descrivi a parole che cosa ti serve: un modello linguistico del tuo PC prepara il modulo o il flusso intero, il programma lo controlla e tu lo provi prima di salvarlo.

![Un modulo nato da una descrizione, con le domande e una risposta di prova](docs/images/09-generate-it.webp)

**CSV.** Carichi un file, colleghi le colonne, esegui un modulo o un flusso su ogni riga, scarichi i risultati.

![I risultati di un CSV, una riga per volta](docs/images/03-csv-results-it.webp)

**Storico e consumi.** Ogni esecuzione resta registrata sul PC: durata, passi, modelli, token, errori. La finestra conta anche i token per modello e misura l'energia usata dalla GPU.

![Lo storico con i passi di un'esecuzione](docs/images/08-history-it.webp)

| Tema scuro | Telefono | Telefono, scuro |
|:---:|:---:|:---:|
| <img src="docs/images/10-dark-flow-it.webp" alt="Un flusso nel tema scuro" height="300"> | <img src="docs/images/11-phone-module-it.webp" alt="Un modulo sul telefono" height="300"> | <img src="docs/images/12-phone-flow-dark-it.webp" alt="Un flusso sul telefono, tema scuro" height="300"> |

## Come funziona

```mermaid
flowchart LR
  subgraph FUORI["Telefono, portatile, script"]
    PAGINA["Pagina web o decision_client.py<br/>cifra con la tua password"]
  end
  TUNNEL(["Tunnel: cloudflared, ngrok o zrok<br/>porta solo dati cifrati"])
  subgraph PC["Il tuo PC Windows"]
    PROXY["Proxy cifrato<br/>decifra, controlla che cosa è consentito"]
    MOTORE["Motore dei flussi<br/>moduli, condizioni, strumenti, Loop"]
    LMS["LM Studio<br/>decision model e LLM"]
    LOCALI["Modelli nel programma<br/>visione, voce, profondità, 3D, musica"]
    FINESTRA["Finestra sul PC<br/>modelli, accesso, limiti"]
  end
  CLOUD(["API cloud, facoltative<br/>la tua chiave, la tua scelta"])
  PAGINA <--> TUNNEL <--> PROXY
  PAGINA <-. "rete di casa, stessa cifratura" .-> PROXY
  PROXY --> MOTORE
  PROXY --> LMS
  MOTORE --> LMS
  MOTORE --> LOCALI
  MOTORE -.-> CLOUD
  FINESTRA --- PROXY
```

La pagina è un file solo, `decisioni.html`, composto dai pezzi della cartella `decisioni/`. Che cosa può usare lo decide la finestra sul PC.

## Da fuori e dal tuo codice

| Tunnel | Account | Indirizzo |
|---|---|---|
| cloudflared | nessuno | nuovo a ogni avvio; serve la porta 7844 |
| ngrok | gratuito | può restare lo stesso con un dominio fisso |
| zrok | gratuito, 5 GB in 24 ore | nuovo a ogni avvio |

Il programma del tunnel si scarica la prima volta che lo usi. `ngrok` e `cloudflared` si accettano solo se Windows verifica la firma digitale della loro azienda; `zrok` solo se corrisponde all'impronta pubblicata con la sua versione; `ffmpeg`, usato dai blocchi video e audio, solo se corrisponde a un'impronta scritta nei sorgenti.

### Da Python

```python
from decision_client import DecisionClient, predicate, choice

dc = DecisionClient("https://il-tuo-indirizzo", "la tua password")
risposte = dc.ask("Mi avete addebitato due volte, rivoglio i soldi!", [
    predicate("rimborso", "Il cliente chiede un rimborso?"),
    choice("reparto", "Chi se ne occupa?", ["fatturazione", "tecnico", "vendite"]),
])
finale = dc.run_flow("il_mio_flusso", messaggio="...")
```

A `decision_client.py` basta `cryptography`. La guida per programmi e agenti è su `/llms-guide.md`, con i modelli consentiti in quel momento.

## Hardware di prova e prestazioni

| | L'unico PC su cui è stato provato tutto |
|---|---|
| GPU | NVIDIA GeForce RTX 5090, 32 GB (driver 621.01) |
| CPU, memoria | AMD Ryzen 9 9900X (12 core), 64 GB |
| Software | Windows 11 Pro, Python 3.14, LM Studio con il suo motore llama.cpp per CUDA 12 |

### Modelli usati e provati

**Decision model, in LM Studio.** Sono numeri d'uso reale tra il 23 e il 26 dicembre 2026, **non un benchmark**: il tempo di ogni valutazione come lo registra il programma, molte in parallelo tra loro.

| Decision model | Valutazioni (errori) | Mediana | 90° percentile | Input mediano | Ritmo massimo |
|---|--:|--:|--:|--:|--:|
| vllm-d3-flash 9B, Q8 | 139.577 (5) | 167 ms | 566 ms | 588 token | 32 al secondo |
| NVIDIA Nemotron 3.5 Decision 8B, Q8 | 40.010 (42) | 114 ms | 324 ms | 985 token | 55 al secondo |
| Liquid AI d1-2B, F16 | 7.393 (1) | 68 ms | 108 ms | 978 token | 18 al secondo |
| Liquid AI d1-3B, Q4_K_M | 677 (76) | 50 ms | 271 ms | 235 token | |

Usati anche: span-02 (128x2.6B, 14,7 GB), per lo sviluppo e la taratura; Cloudflare Clef 27B, durante lo sviluppo.

Immagini: d1-3B le sa leggere, ed è quello usato negli esempi di Profondità.

Due misure controllate fatte durante lo sviluppo, sullo stesso PC: con d1-3B e testi corti, 32 richieste alla volta davano da 98 a 130 valutazioni al secondo; un testo di 3.300 token con 8 domande impiegava 0,21 s in una chiamata.

**Modelli linguistici, in LM Studio**, usati nel blocco LLM o per creare bozze di moduli e flussi: Gemma 4 12B QAT, Flint 40B (Q4_K_M, circa 24 GB), Muse Glimmer 28B. Installati anche Qwen3 0.6B e 1.7B, Spark X2.5 4B, FunctionGemma 270M. GUI-Decisions 2B è stato provato; LM Studio lo tratta come un modello linguistico.

**Cloud, facoltativo:** Inception `mercury-decide`, 10 valutazioni.

**Modelli che girano dentro il programma.** Memoria della GPU letta con PyTorch o `nvidia-smi` tra ottobre e novembre 2026. I tempi sono a modello già caricato.

| Modello | Compito | Memoria GPU | Tempo e condizioni |
|---|---|--:|---|
| [Voxtral Mini 4B Realtime](https://huggingface.co/mistralai/Voxtral-Mini-4B-Realtime-2602) | da voce a testo | 8,7 GB | primo testo dopo 1,5-2 s, dal vivo dal microfono |
| [BiRefNet](https://huggingface.co/ZhengPeng7/BiRefNet), [lite](https://huggingface.co/ZhengPeng7/BiRefNet_lite) | togliere lo sfondo | 1,7, 0,9 GB | circa 0,1 s a foto, a 1024×1024 |
| [MODNet](https://huggingface.co/Xenova/modnet) | togliere lo sfondo, ritratti | nessuna | gira sulla CPU |
| [OmDet-Turbo](https://huggingface.co/omlab/omdet-turbo-swin-tiny-hf), [LLMDet tiny](https://huggingface.co/iSEE-Laboratory/llmdet_tiny) | trovare oggetti | 0,6, 1,9 GB | centesimi di secondo a foto |
| SigLIP 2 [base](https://huggingface.co/google/siglip2-base-patch16-224), [large](https://huggingface.co/google/siglip2-large-patch16-256) | classificare foto | 0,8, 1,8 GB | centesimi di secondo a foto |
| Depth Anything V2 Metric Large, [interni](https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Indoor-Large-hf), [esterni](https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Outdoor-Large-hf) | distanza in metri | 2,0 GB l'uno | meno di 0,1 s a foto |
| [Timestral 209M](https://huggingface.co/mistralai/Timestral-209M) | previsione di serie temporali | 0,9 GB | si carica in 2,5 s, circa 37 ms a previsione |
| [TRELLIS-text xlarge](https://github.com/microsoft/TRELLIS) | da testo a 3D | 15,1 GB di picco, 7 GB da acceso | circa 4 s con 12 passi, 7 s con 25; 22 s per accendersi |
| [YuE2-3B](https://huggingface.co/m-a-p/YuE2-3B) | musica | 11,7 GB di picco | 0,4 s per secondo di canzone |
| [TRIBE v2](https://huggingface.co/facebook/tribev2) | attività cerebrale prevista | 14,3 GB di picco | 10 s per secondo di video, più circa un minuto per caricarsi |

### Su una scheda più piccola

**Non provato.** Decide la memoria. Per i blocchi più pesanti il programma controlla prima quella libera e avvisa se non basta. Guardando solo le dimensioni, d1-3B (5,1 GB misurati con le impostazioni automatiche) potrebbe stare in una scheda da 8 GB, mentre Testo→3D e TRIBE v2 non stanno in una da 12 GB. Aspettati tempi più lunghi di quelli qui sopra. Anche le GPU AMD e Intel non sono provate: la memoria si legge con `nvidia-smi`, e senza il programma usa impostazioni automatiche ridotte.

## Sicurezza

**Come funziona la cifratura.** La password diventa una chiave con PBKDF2-SHA256 (600.000 giri, sale casuale). Richieste e risposte usano AES-256-GCM. Una richiesta vale solo entro 5 minuti dall'ora che porta scritta, e una volta sola. Le risposte sono arrotondate, così il tunnel non ne vede la lunghezza esatta. La password generata è casuale; se ne scegli una tu, usa almeno 12 caratteri casuali, perché chi registra il traffico può provare a indovinarla con calma.

![La schermata di accesso: chiede l'indirizzo e la password; accanto, questo dispositivo, un lucchetto sul cavo e il programma sul PC](docs/images/14-access-it.webp)

La prima cosa che vede chi apre l'indirizzo: la password resta sul dispositivo, e quello che passa dal tunnel è già cifrato.

**Da che cosa non protegge.**

- Il servizio di tunnel sa il tuo indirizzo, quando lo usi e più o meno quanti dati passano.
- Se la pagina stessa arriva dal tunnel, un gestore disonesto potrebbe cambiarla. Per la massima riservatezza salva `decisioni.html` sul dispositivo e aprila da lì.
- La chiave viene solo dalla password: chi la ottiene dopo può leggere il traffico registrato prima.
- Il server di LM Studio non ha password. Se scegli di aprirlo alla rete di casa, chiunque sia su quella rete lo può usare direttamente.
- `config.json` contiene password e chiavi API in chiaro. Git lo ignora, come le sue copie rovinate (`*.bad-*`): lascialo così e non condividere la cartella.

**La password dà l'uso completo della pagina. Non ci sono account separati per gli ospiti.** Chi ce l'ha può:

- usare tutti i modelli che consenti, compresi quelli cloud pagati con la tua chiave;
- leggere, cambiare ed eliminare moduli, flussi, risultati, foto salvate e storico;
- eseguire flussi, che possono chiamare indirizzi web, aprire pagine in Chrome ed eseguire le funzioni Python di `funzioni/` **sul tuo PC**.

Dalla quindi solo a chi ti fidi, e nella finestra limita i modelli consentiti a quelli che servono.

**Lascia spenti questi per gli ospiti** (in un'installazione nuova sono tutti e tre spenti):

| Interruttore | Che cosa apre |
|---|---|
| Password delle funzioni Python | scrivere ed eseguire **qualsiasi codice sul PC** dalla pagina. Non c'è una password predefinita: finché non ne scegli una, le funzioni si scrivono solo sul PC |
| Richieste HTTP verso la rete di casa | router, NAS, telecamere e altri servizi locali. |
| Webcam | le telecamere collegate al PC, con il blocco Video |

**Che cosa esce dal PC**, oltre al tunnel: le richieste dei blocchi HTTP, Browser e Video agli indirizzi che scrivi tu; i modelli cloud, se aggiungi una chiave; il testo dato a TRIBE v2, letto ad alta voce dal servizio vocale di Google; i download descritti sopra. LM Studio, Chrome e i programmi dei tunnel sono software di altri e seguono le loro regole.

## Blocchi facoltativi e che cosa serve

Il programma parte con il solo `requirements.txt`. I blocchi senza modello restano nascosti o dicono che cosa manca. Le loro librerie sono in `requirements-models.txt`; ogni modello va nella sua cartella:

```powershell
hf download google/siglip2-base-patch16-224 --local-dir models/zero_shot_image_classification/CLASSIFICA/siglip2_base
```

| Blocco | Cartella dentro `models/` | Pesi | Senza GPU NVIDIA |
|---|---|--:|---|
| Previsione | `timeseries_forecasting/TIMESTRAL` | 0,8 GB | passa alla CPU, non provato |
| Profondità | `depth_estimation/DEPTH/interni`, `.../esterni` | 1,2 GB l'uno | passa alla CPU, non provato |
| Voce, Chiamata | `automatic_speech_recognition/VOXTRAL_REALTIME` | 8,3 GB | passa alla CPU, non provato |
| Maschera | `image_segmentation/MASCHERA/birefnet`, `birefnet_lite`, `modnet` | 0,4, 0,2, meno di 0,1 GB | MODNet gira sempre sulla CPU; BiRefNet ci passa, non provato |
| Rileva | `zero_shot_object_detection/RILEVA/omdet_turbo`, `llmdet_tiny` | 0,4, 0,6 GB | passa alla CPU, non provato |
| Classifica | `zero_shot_image_classification/CLASSIFICA/siglip2_base`, `siglip2_large` | 1,4, 3,3 GB | passa alla CPU, non provato |
| Testo→3D | `text_to_3d/TRELLIS`, con il suo Python 3.12 in `.venv` | 5,3 GB | non funziona |
| Musica | `text_to_audio/YUE2`, con il suo Python 3.12 in `.venv` | 7,3 GB | non funziona |
| Attività cerebrale | `brain_encoding/TRIBEV2`, con il suo Python 3.12 in `.venv` | | vedi sotto |

- **Senza nessun blocco da GPU funzionano:** moduli, flussi, condizioni, testi, formule, HTTP, Browser (serve Chrome o Edge), Video, CSV, funzioni Python, Analisi PHP. Quanto va veloce LM Studio senza GPU dipende da LM Studio, e qui non è provato.
- **Testo→3D e Musica** si installano a mano: che cosa deve esserci nella cartella è scritto in cima a `strumenti/testo3d_lavoratore.py` e `strumenti/musica_lavoratore.py`.
- **Attività cerebrale (TRIBE v2)** ha bisogno anche di codice di analisi che non è in questo repository: per ora, dopo un'installazione nuova, il blocco resta non disponibile.
- Fonti e licenze di ogni modello e programma: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Com'è fatto il progetto

| Percorso | Contenuto |
|---|---|
| `LMStudioNet.pyw` | finestra, comandi da terminale, proxy cifrato, motore dei flussi |
| `decisioni/` | sorgenti della pagina; `build_page.py` li unisce in `decisioni.html` |
| `decision_client.py` | client Python, anche da terminale |
| `strumenti/` | un modulo per blocco, più i gestori dei modelli locali |
| `ottimizza/`, `accorcia/` | moduli più veloci (domande divise) e prompt più corti, verificati sulle risposte |
| `crea_modulo/`, `crea_flusso/` | bozze di moduli e flussi con un modello linguistico locale |
| `lingua.py`, `lingue/` | le due lingue: cataloghi dei testi |
| `funzioni/` | le tue funzioni Python; ci sono tre file d'esempio |
| `esempi_*.py` | moduli e flussi d'esempio, aggiunti quando un blocco è disponibile |

L'interfaccia è in inglese e in italiano: il programma parte in inglese e la lingua si cambia nella finestra; la pagina ha il suo menù EN / IT. Nel codice i testi e i commenti sono in inglese; molti nomi di file e identificatori sono ancora in italiano, come alcuni nomi salvati: per esempio il `sì` di una risposta sì/no nei prompt, nei CSV e nell'API.

## Partecipa

È stato provato su un solo PC: quello che vedi sul tuo qui vale molto.

| Hai | Cosa aiuta |
|---|---|
| 10 secondi | **Metti la stella** per ritrovarlo: funziona da segnalibro e aiuta gli altri a trovarlo. Oppure **Watch > Custom > Releases** per sapere solo delle versioni nuove |
| 1 minuto | [Vota cosa viene dopo](https://github.com/giusedobiz/HomeDecideck/discussions/categories/ideas) |
| 2 minuti | [Dicci come va sulla tua scheda](https://github.com/giusedobiz/HomeDecideck/issues/new?template=card.yml): finora è stata provata solo una RTX 5090 |
| una domanda | [Chiedi in Q&A](https://github.com/giusedobiz/HomeDecideck/discussions/categories/q-a), anche se è da principiante e in italiano |
| un flusso che funziona | [Mostralo](https://github.com/giusedobiz/HomeDecideck/discussions/categories/show-and-tell): può diventare un esempio per tutti |
| un pomeriggio | i [compiti adatti per cominciare](https://github.com/giusedobiz/HomeDecideck/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) e [CONTRIBUTING.md](CONTRIBUTING.md) |

Per agenti AI e modelli linguistici: [llms.txt](llms.txt). Novità: [CHANGELOG.md](CHANGELOG.md).

## Limiti noti

- Solo Windows.
- Una password sola, nessun ruolo.
- Il microfono funziona solo in `https` (dal tunnel) o sul PC stesso: è una regola dei browser.
- I decision model sono un tipo di modello recente: ne serve uno che LM Studio sappia usare con `/v1/systemone`.

## Licenza

Codice distribuito con [licenza MIT](LICENSE), copyright 2026 Giuseppe Bisceglia. I modelli e i programmi che può usare hanno le loro licenze e non sono inclusi: vedi [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

LM Studio, NVIDIA, Windows e gli altri nomi appartengono ai rispettivi proprietari. Questo è un progetto indipendente e non ufficiale.

[![As seen on Open Source Alternatives](https://www.opensourcealternatives.to/badge-osa.svg)](https://www.opensourcealternatives.to)
