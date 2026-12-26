# HomeDecideck: API guide

Guide for programs and LLM agents that want to use the models of this PC over the Internet.

- `SERVER` = the address you read this file from, without `/llms-guide.md` (e.g. `https://xxxx.shares.zrok.io`). It may change when Internet access is restarted.
- `PASSWORD` = the encryption password, given to you by the owner of the PC. It is not written here. Keep it in an environment variable (`LMSNET_PASSWORD`), never in the code or in a URL.
- Everything travels encrypted (AES-256-GCM). **There is no plain OpenAI endpoint**: calling `SERVER/v1/...` directly answers 403. Use the Python client or the protocol at the bottom.

## Models available now

List updated every time this page is read. The first column is the value to pass in `model`, written exactly like that.

<!-- MODELLI -->

- `decision` answers questions with probabilities (`dc.ask`); `llm` writes text (`llm` block of a flow).
- "Images" says whether you can send it images with this API.

## Which call to use

| I want | Call |
|---|---|
| To know which models there are | `GET /api/v1/models` |
| A yes/no, a choice or a score on text, JSON or images | `POST /v1/systemone` (`dc.ask`) with a `type: "decision"` model |
| An LLM to write a text | `POST /lmsnet/run_flow` with an `llm` block (`type: "llm"` model) |
| To run a module saved on the PC | `POST /lmsnet/run` (`dc.run`) |
| To run a flow saved on the PC | `POST /lmsnet/run_flow` (`dc.run_flow`) |

The paths of the table always go inside the encrypted request, never in the URL.

## Python

```bash
pip install cryptography
curl -H "skip_zrok_interstitial: 1" -o decision_client.py SERVER/decision_client.py
```

### List of the models

```python
import os
from decision_client import DecisionClient, predicate, choice, score, llm_node

dc = DecisionClient("SERVER", os.environ["LMSNET_PASSWORD"])

for m in dc._request("GET", "/api/v1/models")["models"]:
    print(m["type"], m["key"], "loaded" if m.get("loaded_instances") else "to be loaded")
```

- The list shows only the models the owner has allowed. Use `key` as the name of the model, exactly as it is written (e.g. `name@q8_0`).
- `type` is `decision` (answers questions with probabilities) or `llm` (writes text). The two types are not interchangeable.
- A decision model reads images only if `has_vision_adapter` is `true`.
- A model "to be loaded" loads by itself at the first request, which can therefore take even a few minutes.
- `dc.models()` lists only the decision models already loaded.

### Questions to a decision model

```python
text = "You charged me twice, and it is the third time it happens!"

answers = dc.ask(text, [
    predicate("angry", "Is the customer angry?"),
    choice("department", "Who takes care of it?", {"billing": "payments and refunds", "technical": "faults"}),
    score("urgency", "How urgent is it?", ["low", "medium", "high"]),
])
print(answers["angry"]["probability"])   # probability of yes, from 0 to 1
print(answers["department"]["choice"], answers["department"]["confidence"])
print(answers["urgency"]["score"])       # from 0 (low) to 2 (high), with decimals too
```

- Without `model=` the PC chooses. To choose it yourself: `dc.ask(..., model="KEY")`.
- The input can be a text, a JSON object or list, or a conversation `[{"role": "user", "content": "..."}]`.
- Images: `dc.ask(None, [predicate("broken", "Is the parcel broken?")], images=["photo.jpg"])`.
- Limits: from 2 to 255 options for `choice`, from 2 to 10 levels for `score`, 16 MB per request.
- Several questions on the same input go in a single call.

### Text from an LLM

An LLM is used with a flow made of a single block, which does not need to be saved:

```python
def ask_llm(prompt, model="", system="", max_tokens=512):
    flow = {"name": "chat", "inputs": ["prompt"],
            "nodes": [{"id": "start", "type": "start"},
                      llm_node("g1", "{{prompt}}", model=model, system=system, max_tokens=max_tokens)],
            "links": [{"from": "start", "output": "prompt", "to": "g1", "input": "prompt"}]}
    return dc.run_flow(flow, {"prompt": prompt})["nodes"]["g1"]["outputs"]["testo"]

print(ask_llm("Write a welcome sentence for a shoe shop."))
```

- The names of the block outputs are Italian: `testo` is the text.
- `model=""` uses the loaded LLM or the default one of the PC.
- The LLM block accepts **only text**, even if the model can read images. For images use a decision model.
- The answer arrives whole, at most 20,000 characters. There is no memory between one call and the next: put the context you need in the prompt.

### Saved modules and flows

```python
print([t["name"] for t in dc.templates()])     # modules
print([f["name"] for f in dc.flows()])         # flows
```

- Module: `dc.run("NAME", variable="value")` returns the answers like `dc.ask`.
- Flow: `dc.run_flow("NAME", field="value")["row"]` returns one column for each output.
- Modules and flows of another area: `DecisionClient(SERVER, PASSWORD, area="AREA_ID")`; `dc.areas()` lists the areas.

## Other languages: the protocol

1. `GET SERVER/e2e/info` returns `{"v", "salt", "iterations"}`.
2. 32-byte AES key = PBKDF2-SHA256(password, salt decoded from base64, iterations). Work it out only once. If `iterations` is below 600,000 stop: somebody in the middle has changed the answer.
3. Prepare the JSON `{"ts": milliseconds, "method": "POST", "path": "/v1/systemone", "body": "<JSON as a string, or null>", "pad": ""}`. Add `"language": "en"` (or `"it"`) to choose the language of the program's messages.
4. Encrypt it with AES-256-GCM: random 12-byte iv, AAD = `lmsnet-req`. Send `POST SERVER/e2e` with body `base64(iv + encrypted)`.
5. The answer is made of lines `base64(iv + encrypted)`. The AAD of line n (from 0) is `lmsnet-res` + iv of the request + n in 4 big-endian bytes.
6. Each decrypted line is: 1 byte of type, 4 big-endian bytes of length, the data, padding zeros. Types: `H` = `{"status"}`, `D` = a piece of the answer, `T` = times, `E` = end. Join the `D` pieces. If `E` is missing, the answer is truncated.

Use a new iv for each request and keep the clock right: beyond 5 minutes of difference the request is refused.

```javascript
// Node 20+ or browser
const enc = new TextEncoder(), dec = new TextDecoder();
const from64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const to64 = (b) => { let s = ""; for (const x of b) s += String.fromCharCode(x); return btoa(s); };
const join = (...p) => { const r = new Uint8Array(p.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of p) { r.set(x, i); i += x.length; } return r; };
const H = { "Content-Type": "text/plain", skip_zrok_interstitial: "1" };

async function connect(server, password) {
  const info = await (await fetch(`${server}/e2e/info`, { headers: { skip_zrok_interstitial: "1" } })).json();
  if (!(info.iterations >= 600000)) throw new Error("too few rounds: answer changed by somebody in the middle");
  const base = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveKey"]);
  const key = await crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt: from64(info.salt), iterations: info.iterations },
    base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  return async (method, path, body = null) => {
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const inner = { ts: Date.now(), method, path, body: body === null ? null : JSON.stringify(body), pad: "" };
    const encrypted = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: enc.encode("lmsnet-req") }, key, enc.encode(JSON.stringify(inner)));
    const r = await fetch(`${server}/e2e`, { method: "POST", headers: H, body: to64(join(iv, new Uint8Array(encrypted))) });
    if (!r.ok) throw new Error(`HTTP ${r.status}: ${await r.text()}`);
    let status = 0, data = new Uint8Array(), n = 0, ended = false;
    for (const line of (await r.text()).split("\n").filter(Boolean)) {
      const raw = from64(line), index = new Uint8Array(4);
      new DataView(index.buffer).setUint32(0, n++);
      const p = new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: raw.slice(0, 12), additionalData: join(enc.encode("lmsnet-res"), iv, index) }, key, raw.slice(12)));
      const type = String.fromCharCode(p[0]), piece = p.slice(5, 5 + new DataView(p.buffer).getUint32(1));
      if (type === "H") status = JSON.parse(dec.decode(piece)).status;
      if (type === "D") data = join(data, piece);
      if (type === "E") ended = true;
    }
    if (!ended) throw new Error("truncated answer");
    const text = dec.decode(data);
    if (status >= 400) throw new Error(`${status}: ${text}`);
    return text;  // JSON; for run_flow one JSON line per event, the last one is "done" or "error"
  };
}

const call = await connect("SERVER", process.env.LMSNET_PASSWORD);
const result = JSON.parse(await call("POST", "/v1/systemone", {
  state: "You charged me twice!",
  questions: {
    angry: { type: "noul", instructions: "Is the customer angry?" },
    department: { type: "choice", instructions: "Who takes care of it?", criteria: { billing: "payments", technical: "faults" } },
    urgency: { type: "score", instructions: "How urgent is it?", criteria: ["low", "medium", "high"] },
  },
}));
console.log(result.answers.angry.noul, result.answers.department.choice, result.answers.urgency.score);
```

In `/v1/systemone` the yes/no is called `noul` (in the Python client it is `predicate`). Optional fields: `model` and `images`, a list of URLs `data:image/...;base64,...`.

## Errors

| Answer | Meaning |
|---|---|
| HTTP 401 | wrong password, wrong clock or iv already used |
| HTTP 403 | request not encrypted, or path not allowed |
| HTTP 413 | request over 16 MB |
| status 502 in the `H` line | no model available, model not allowed or LM Studio off |
| `error` event of a flow | the message says which block has a problem |

If the server does not answer at all, Internet access is off or the address has changed: ask the owner for the new one.
