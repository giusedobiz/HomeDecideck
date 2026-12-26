# HomeDecideck: guida API

Guida per programmi e agenti LLM che vogliono usare i modelli di questo PC da internet.

- `SERVER` = l'indirizzo da cui hai letto questo file, senza `/llms-guide.md` (es. `https://xxxx.shares.zrok.io`). Può cambiare quando l'accesso pubblico viene riavviato.
- `PASSWORD` = la password di cifratura, che ti dà il proprietario del PC. Non è scritta qui. Tienila in una variabile d'ambiente (`LMSNET_PASSWORD`), mai nel codice o in un URL.
- Tutto viaggia cifrato (AES-256-GCM). **Non c'è un endpoint OpenAI in chiaro**: chiamare `SERVER/v1/...` direttamente risponde 403. Usa il client Python oppure il protocollo in fondo.

## Modelli disponibili adesso

Elenco aggiornato a ogni lettura di questa pagina. La prima colonna è il valore da passare in `model`, scritto esattamente così.

<!-- MODELLI -->

- `decision` risponde a domande con probabilità (`dc.ask`); `llm` scrive testo (blocco `llm` di un flusso).
- «Immagini» dice se con questa API gli puoi mandare immagini.

## Quale chiamata usare

| Voglio | Chiamata |
|---|---|
| Sapere quali modelli ci sono | `GET /api/v1/models` |
| Un sì/no, una scelta o un punteggio su testo, JSON o immagini | `POST /v1/systemone` (`dc.ask`) con un modello `type: "decision"` |
| Far scrivere un testo a un LLM | `POST /lmsnet/run_flow` con un blocco `llm` (modello `type: "llm"`) |
| Eseguire un modulo salvato sul PC | `POST /lmsnet/run` (`dc.run`) |
| Eseguire un flusso salvato sul PC | `POST /lmsnet/run_flow` (`dc.run_flow`) |

I percorsi della tabella vanno sempre dentro la richiesta cifrata, mai nell'URL.

## Python

```bash
pip install cryptography
curl -H "skip_zrok_interstitial: 1" -o decision_client.py SERVER/decision_client.py
```

### Elenco dei modelli

```python
import os
from decision_client import DecisionClient, predicate, choice, score, llm_node

dc = DecisionClient("SERVER", os.environ["LMSNET_PASSWORD"])

for m in dc._request("GET", "/api/v1/models")["models"]:
    print(m["type"], m["key"], "caricato" if m.get("loaded_instances") else "da caricare")
```

- L'elenco mostra solo i modelli che il proprietario ha consentito. Usa `key` come nome del modello, esattamente com'è scritto (es. `nome@q8_0`).
- `type` è `decision` (risponde a domande con probabilità) o `llm` (scrive testo). I due tipi non sono intercambiabili.
- Un modello di decisione legge le immagini solo se `has_vision_adapter` è `true`.
- Un modello "da caricare" si carica da solo alla prima richiesta, che quindi può durare anche qualche minuto.
- `dc.models()` elenca solo i modelli di decisione già caricati.

### Domande a un modello di decisione

```python
testo = "Mi avete addebitato due volte, è la terza volta che succede!"

risposte = dc.ask(testo, [
    predicate("arrabbiato", "Il cliente è arrabbiato?"),
    choice("reparto", "Chi se ne occupa?", {"fatturazione": "pagamenti e rimborsi", "tecnico": "guasti"}),
    score("urgenza", "Quanto è urgente?", ["bassa", "media", "alta"]),
])
print(risposte["arrabbiato"]["probability"])   # probabilità del sì, da 0 a 1
print(risposte["reparto"]["choice"], risposte["reparto"]["confidence"])
print(risposte["urgenza"]["score"])            # da 0 (bassa) a 2 (alta), anche con decimali
```

- Senza `model=` sceglie il PC. Per sceglierlo tu: `dc.ask(..., model="CHIAVE")`.
- L'input può essere un testo, un oggetto o una lista JSON, oppure una conversazione `[{"role": "user", "content": "..."}]`.
- Immagini: `dc.ask(None, [predicate("rotto", "Il pacco è rotto?")], images=["foto.jpg"])`.
- Limiti: da 2 a 255 opzioni per `choice`, da 2 a 10 livelli per `score`, 16 MB per richiesta.
- Più domande sullo stesso input vanno in una sola chiamata.

### Testo da un LLM

Un LLM si usa con un flusso di un solo blocco, che non serve salvare:

```python
def chiedi(prompt, model="", system="", max_tokens=512):
    flusso = {"name": "chat", "inputs": ["prompt"],
              "nodes": [{"id": "start", "type": "start"},
                        llm_node("g1", "{{prompt}}", model=model, system=system, max_tokens=max_tokens)],
              "links": [{"from": "start", "output": "prompt", "to": "g1", "input": "prompt"}]}
    return dc.run_flow(flusso, {"prompt": prompt})["nodes"]["g1"]["outputs"]["testo"]

print(chiedi("Scrivi una frase di benvenuto per un negozio di scarpe."))
```

- `model=""` usa l'LLM caricato o quello predefinito del PC.
- Il blocco LLM accetta **solo testo**, anche se il modello sa leggere le immagini. Per le immagini usa un modello di decisione.
- La risposta arriva intera, al massimo 20.000 caratteri. Non c'è memoria tra una chiamata e l'altra: metti nel prompt il contesto che serve.

### Moduli e flussi salvati

```python
print([t["name"] for t in dc.templates()])     # moduli
print([f["name"] for f in dc.flows()])         # flussi
```

- Modulo: `dc.run("NOME", variabile="valore")` restituisce le risposte come `dc.ask`.
- Flusso: `dc.run_flow("NOME", campo="valore")["row"]` restituisce una colonna per ogni uscita.
- Moduli e flussi di un'altra area: `DecisionClient(SERVER, PASSWORD, area="ID_AREA")`; le aree le elenca `dc.areas()`.

## Altri linguaggi: il protocollo

1. `GET SERVER/e2e/info` restituisce `{"v", "salt", "iterations"}`.
2. Chiave AES di 32 byte = PBKDF2-SHA256(password, salt decodificato da base64, iterations). Calcolala una volta sola. Se `iterations` è sotto 600.000 fermati: qualcuno in mezzo ha cambiato la risposta.
3. Prepara il JSON `{"ts": millisecondi, "method": "POST", "path": "/v1/systemone", "body": "<JSON come stringa, oppure null>", "pad": ""}`. Aggiungi `"language": "it"` (oppure `"en"`) per scegliere la lingua dei messaggi del programma.
4. Cifralo con AES-256-GCM: iv casuale di 12 byte, AAD = `lmsnet-req`. Invia `POST SERVER/e2e` con corpo `base64(iv + cifrato)`.
5. La risposta è fatta di righe `base64(iv + cifrato)`. L'AAD della riga n (da 0) è `lmsnet-res` + iv della richiesta + n in 4 byte big-endian.
6. Ogni riga in chiaro è: 1 byte di tipo, 4 byte di lunghezza big-endian, i dati, zeri di riempimento. Tipi: `H` = `{"status"}`, `D` = un pezzo della risposta, `T` = tempi, `E` = fine. Unisci i pezzi `D`. Se manca `E`, la risposta è troncata.

Usa un iv nuovo per ogni richiesta e tieni l'orologio giusto: oltre 5 minuti di differenza la richiesta è rifiutata.

```javascript
// Node 20+ oppure browser
const enc = new TextEncoder(), dec = new TextDecoder();
const da64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const a64 = (b) => { let s = ""; for (const x of b) s += String.fromCharCode(x); return btoa(s); };
const unisci = (...p) => { const r = new Uint8Array(p.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of p) { r.set(x, i); i += x.length; } return r; };
const H = { "Content-Type": "text/plain", skip_zrok_interstitial: "1" };

async function apri(server, password) {
  const info = await (await fetch(`${server}/e2e/info`, { headers: { skip_zrok_interstitial: "1" } })).json();
  if (!(info.iterations >= 600000)) throw new Error("troppo pochi giri: risposta cambiata da qualcuno in mezzo");
  const base = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveKey"]);
  const key = await crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt: da64(info.salt), iterations: info.iterations },
    base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  return async (method, path, body = null) => {
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const dentro = { ts: Date.now(), method, path, body: body === null ? null : JSON.stringify(body), pad: "" };
    const cifrato = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: enc.encode("lmsnet-req") }, key, enc.encode(JSON.stringify(dentro)));
    const r = await fetch(`${server}/e2e`, { method: "POST", headers: H, body: a64(unisci(iv, new Uint8Array(cifrato))) });
    if (!r.ok) throw new Error(`HTTP ${r.status}: ${await r.text()}`);
    let stato = 0, dati = new Uint8Array(), n = 0, finita = false;
    for (const riga of (await r.text()).split("\n").filter(Boolean)) {
      const raw = da64(riga), indice = new Uint8Array(4);
      new DataView(indice.buffer).setUint32(0, n++);
      const p = new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: raw.slice(0, 12), additionalData: unisci(enc.encode("lmsnet-res"), iv, indice) }, key, raw.slice(12)));
      const tipo = String.fromCharCode(p[0]), pezzo = p.slice(5, 5 + new DataView(p.buffer).getUint32(1));
      if (tipo === "H") stato = JSON.parse(dec.decode(pezzo)).status;
      if (tipo === "D") dati = unisci(dati, pezzo);
      if (tipo === "E") finita = true;
    }
    if (!finita) throw new Error("risposta troncata");
    const testo = dec.decode(dati);
    if (stato >= 400) throw new Error(`${stato}: ${testo}`);
    return testo;  // JSON; per run_flow una riga JSON per evento, l'ultima è "done" o "error"
  };
}

const chiama = await apri("SERVER", process.env.LMSNET_PASSWORD);
const esito = JSON.parse(await chiama("POST", "/v1/systemone", {
  state: "Mi avete addebitato due volte!",
  questions: {
    arrabbiato: { type: "noul", instructions: "Il cliente è arrabbiato?" },
    reparto: { type: "choice", instructions: "Chi se ne occupa?", criteria: { fatturazione: "pagamenti", tecnico: "guasti" } },
    urgenza: { type: "score", instructions: "Quanto è urgente?", criteria: ["bassa", "media", "alta"] },
  },
}));
console.log(esito.answers.arrabbiato.noul, esito.answers.reparto.choice, esito.answers.urgenza.score);
```

In `/v1/systemone` il sì/no si chiama `noul` (nel client Python è `predicate`). Campi facoltativi: `model` e `images`, una lista di URL `data:image/...;base64,...`.

## Errori

| Risposta | Significato |
|---|---|
| HTTP 401 | password sbagliata, orologio sbagliato o iv già usato |
| HTTP 403 | richiesta non cifrata, oppure percorso non ammesso |
| HTTP 413 | richiesta oltre 16 MB |
| stato 502 nella riga `H` | nessun modello disponibile, modello non consentito o LM Studio spento |
| evento `error` di un flusso | il messaggio dice quale blocco ha un problema |

Se il server non risponde affatto, l'accesso pubblico è spento o l'indirizzo è cambiato: chiedi quello nuovo al proprietario.
