// ---------- flows: modules connected like in n8n (the engine and the check run in the program on the PC)
const GATE = "@attiva";  // it: stored name
const IMAGES_IN = "@immagini";  // it: stored name. Images dot of a module: a screenshot (data URL) given to the decision model with the text
let flowDraft = null, flowsSaved = {}, currentFlow = "", flowCheck = null, flowSel = null, flowRunning = false;
let flowRunValues = {}, flowCheckTimer = 0;
const flowFlowing = new Set(), flowLive = new Set();   // indexes of the wires moving now / already travelled

// Encrypted request with a response made of events: one JSON line per event, delivered as they arrive
async function e2eStream(method, path, body, onEvent, tag) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const request = { ts: Date.now(), method, path, body: body == null ? null : JSON.stringify(body), language, pad: "" };
  const where = tag?.area === undefined ? currentArea : tag.area;  // usually the open area (Generate chooses its own)
  if (where) request.area = where;  // the flow runs with the modules of that area
  if (tag?.label) request.label = String(tag.label);  // history: the CSV it belongs to and the row
  if (tag?.group) request.group = String(tag.group);
  if (Number.isInteger(tag?.row)) request.row = tag.row;
  request.pad = " ".repeat((1024 - (enc.encode(JSON.stringify(request)).length % 1024)) % 1024);
  const ct = await sealBytes(key, iv, enc.encode(JSON.stringify(request)), REQ_AAD);
  const res = await fetch(server + "/e2e", { method: "POST", headers: { "Content-Type": "text/plain", ...SKIP_INTERSTITIAL },
                                             body: bytesToB64(concat(iv, ct)), signal: tag?.signal });  // signal: to stop it
  if (res.status === 401) throw new Error(t("Wrong password, or the clock of this device is wrong."));
  if (res.status === 403) throw new Error(t("Request not allowed."));
  if (res.status === 413) throw new Error(t("Request too large: about 9 MB of images at most, all together."));
  if (!res.ok) throw new Error(t("The server answered with error {status}.", { status: res.status }));
  const reader = res.body.getReader(), lines = new TextDecoder(), payloads = new TextDecoder();
  let buffer = "", events = "", index = 0, ended = false;
  while (!ended) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += lines.decode(value, { stream: true });
    let nl;
    while (!ended && (nl = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, nl).trim();
      buffer = buffer.slice(nl + 1);
      if (!line) continue;
      const frame = b64ToBytes(line);
      let plain;
      try {
        plain = await openBytes(key, frame.subarray(0, 12), frame.subarray(12), responseAad(iv, index));
      } catch {
        throw new Error(t("Response not valid: it was altered, or encrypted with another password."));
      }
      index++;
      const type = String.fromCharCode(plain[0]);
      const length = new DataView(plain.buffer, plain.byteOffset + 1, 4).getUint32(0);
      if (type === "D") {
        events += payloads.decode(plain.subarray(5, 5 + length), { stream: true });
        let cut;
        while ((cut = events.indexOf("\n")) >= 0) {
          const ev = events.slice(0, cut).trim();
          events = events.slice(cut + 1);
          if (ev) onEvent(JSON.parse(ev));
        }
      } else if (type === "E") ended = true;
    }
  }
  if (DECISION_PATHS.includes(path)) usageSoon();
  if (!ended) throw new Error(t("The run stopped before the end."));
}

function newFlowDraft() {
  return { name: "", description: "", inputs: [], nodes: [{ id: "start", type: "start", x: 40, y: 60 }], links: [] };
}
const flowNode = (id) => flowDraft.nodes.find((n) => n.id === id);
function nextNodeId(prefix) {
  let i = 1;
  while (flowNode(`${prefix}${i}`)) i++;
  return `${prefix}${i}`;
}
function draftForServer() {
  return { ...flowDraft, name: $("flow-name").value.trim() || t("draft"), description: $("flow-desc").value.trim() };
}
function svgEl(tag, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== "" && v != null) node.setAttribute(k, v);
  return node;
}
function port(nodeId, side, name, extra = "") {
  const p = el("span", `port ${side} ${extra}`.trim()), node = flowNode(nodeId);
  Object.assign(p.dataset, { node: nodeId, side, name });
  // the full explanation is in the card shown when the mouse passes over it (flussi-schede.js)
  p.setAttribute("aria-label", side === "in" ? (name === GATE ? t("activate: connect a true/false branch here")
    : name === IMAGES_IN ? t("images: connect an image here (screenshot, frame, map)")
    : name === NEW_COLUMN ? t("new column: connect an output here") : name === NEW_INPUT ? t("new input: connect an output here")
    : t("input {name}", { name: inputName(node, name) })) : t("output {name}", { name: outputName(node, name) }));
  return p;
}
const NODE_KIND = { start: t("Input##block"), module: t("Module"), condition: t("Condition"), http: "HTTP", output: t("Save results"),
                    parse: t("Read##block"), llm: "LLM" };
function nodeLabel(n) {
  if (!n) return "?";
  if (TOOLS[n.type]) return n.title || portName(TOOLS[n.type].title);
  return { start: portName("ingresso"), condition: portName("condizione"), http: n.title || "http",  // it: stored names
           output: n.title || portName("risultati"), parse: n.title || portName("lettura"),  // it: stored names
           llm: n.title || portName("genera") }[n.type] ?? n.template;  // it: stored name
}
// Inputs, outputs and values as they are shown: the names of the built-in blocks are stored in Italian and shown in the
// language of the page; the ones written by the user (fields, questions, variables, branches, labels) stay as they are.
// The same rule as the messages of the check («_uscita», «_ingresso» and «_valori» in the program)
function outputName(n, name) {
  if (!n || n.type === "module" || n.type === "start") return name;
  if (TOOLS[n.type]?.outputName) return TOOLS[n.type].outputName(n, name);  // Switch: the branches are values of its source
  const written = [n.fields, n.extract].flatMap((list) => (list || []).map((x) => (Array.isArray(x) ? x[0] : x?.name)));
  if (written.includes(name)) return name;
  if (n.type === "python") return name === "risultato" ? portName(name) : name;  // it: stored name
  if (n.type === "parse" && name.endsWith(PARSE_EXISTS)) return t("{field}_exists", { field: name.slice(0, -PARSE_EXISTS.length) });
  return portName(name);
}
function inputName(n, name) {
  const tool = TOOLS[n?.type];
  const own = name === GATE || name === IMAGES_IN || n?.type === "condition" || n?.type === "parse" ||
    (tool && !["merge", "python"].includes(n.type) && !(n.inputs || []).includes(name) && !(tool.vars?.(n) || []).includes(name));
  return own ? portName(name) : name;
}
const sourceName = (src) => `${nodeLabel(flowNode(src.from))}.${outputName(flowNode(src.from), src.output)}`;  // «ticket.response»
function valueName(nodeId, output, value) {
  const kind = outputKind(nodeId, output), chosen = ["module", "merge", "python", "classifica", "rileva"];  // options written by the user
  const type = flowNode(nodeId)?.type, words = kind === "choice" ? !chosen.includes(type) : TOOLS[type]?.fixedValues?.includes(output);
  return kind === "predicate" || kind === "bool" || words ? portName(value) : value;
}
// a yes/no however it is written (sì/no, yes/no, true/false: like si_no in the program) -> as it is stored, null if it is not one
function yesNo(value) {
  const text = String(value ?? "").trim().toLowerCase();
  return ["sì", "yes", "true"].includes(text) ? "sì" : ["no", "false"].includes(text) ? "no" : null;
}
// an output or a branch of a flow that is not on the canvas (history, preview of Generate): there the branches of a Switch
// are shown as they are written, without looking for the block they come from
const offCanvasName = (n, name) => (n?.type !== "switch" ? outputName(n, name) : ["altro", "sì"].includes(name) ? portName(name) : name);  // it: stored values
// LLM block: a language model writes a text from the prompt (with the {{variables}}), like on the PC
const LLM_OUT = {
  testo: ["text", t("the text written by the model, up to 20,000 characters")],
  token: ["number", t("how many tokens it generated: it measures the length and the cost of the response")],
};
const LLM_VAR_RE = /\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}/g;
function llmVars(node) {
  const names = [];
  for (const text of [node.system || "", node.prompt || ""]) for (const m of text.matchAll(LLM_VAR_RE)) if (!names.includes(m[1])) names.push(m[1]);
  return names;
}
// Save results block: every column is an input; a wire on the "new column" dot creates one
const NEW_COLUMN = "@colonna", OUTPUT_TIME = "quando";  // it: stored names (column of the file)
const COLUMN_RE = /^[\p{L}_][\p{L}\p{N}_]{0,63}$/u;
const outputBase = (n) => n.file || ($("flow-name").value.trim() || t("draft"));   // without a name: the name of the flow
const outputFileName = (n) => `${outputBase(n)}.${n.format || "csv"}`;
// HTTP request block: fixed outputs and encodings of the variables (like in the program on the PC)
const HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"], HTTP_BODY_METHODS = ["POST", "PUT", "PATCH"];
const HTTP_OUT = {
  status: ["number", t("the code of the response: 200 successful, 404 not found, 500 error of the service")],
  ok: ["bool", t("yes if the code is from 200 to 299, otherwise no")],
  risposta: ["text", t("the text of the response, whole up to 1 MB (beyond that, the block warns that it is cut)")],
};
const HTTP_FILTERS = {
  raw: t("as it is, without encoding"),
  url: t("percent-encoding (space = %20, à = %C3%A0)"),
  hex: t("UTF-8 bytes in hexadecimal (à = c3a0)"),
  base64: t("Base64 of the UTF-8 bytes"),
  json: t("escaped to fit inside a JSON string"),
};
const HTTP_VAR_RE = /\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:\|\s*([A-Za-z0-9_]+)\s*)?\}\}/g;
function httpTexts(node) {
  const texts = [[t("address"), node.url || ""]];
  for (const [k, v] of node.params || []) for (const text of [k, v]) texts.push([t("parameter {name}", { name: k || "?" }), text]);
  for (const [k, v] of node.headers || []) for (const text of [k, v]) texts.push([t("header {name}", { name: k || "?" }), text]);
  if (HTTP_BODY_METHODS.includes(node.method)) {
    if (node.body_type === "form") for (const [k, v] of node.form || []) for (const text of [k, v]) texts.push([t("field {name}", { name: k || "?" }), text]);
    else texts.push([t("body"), node.body || ""]);
  }
  return texts;
}
function httpVars(node) {
  const names = [];
  for (const [, text] of httpTexts(node)) for (const m of text.matchAll(HTTP_VAR_RE)) if (!names.includes(m[1])) names.push(m[1]);
  return names;
}
function httpUses(node, name) {
  // where the variable appears and with which encoding: [["address", "hex"], ["body", ""]]
  const uses = [];
  for (const [where, text] of httpTexts(node)) {
    for (const m of text.matchAll(HTTP_VAR_RE)) {
      if (m[1] === name && !uses.some(([w, f]) => w === where && f === (m[2] || ""))) uses.push([where, m[2] || ""]);
    }
  }
  return uses;
}
// Read the response block: it reads a text (JSON or key=value) and outputs the chosen fields (like in the program on the PC)
const PARSE_INPUT = "testo", PARSE_EXISTS = "_esiste";  // it: stored names
const PARSE_FORMATS = [["auto", t("automatic: JSON, otherwise key=value")], ["json", t("only JSON")], ["form", t("only key=value")]];
const PARSE_OUT = {
  valido: ["bool", t("yes if the text was read as JSON or as key=value")],
  formato: ["choice", t("how the text was read: json, form or text")],
};
const PARSE_VALUES = {
  valido: [["sì", t("text read as JSON or key=value")], ["no", t("empty text, invalid JSON or free text")]],
  formato: [["json", t("a JSON: object {...} or list [...]")], ["form", t("key=value: a=1&b=2 or one pair per line")],
            ["testo", t("neither JSON nor key=value: the fields come out empty")]],  // it: stored value
  esiste: [["sì", t("the path is there and the value is not null")], ["no", t("it is missing, it is null or the text could not be read")]],
};
function parseFields(n) {
  // fields with a valid name and not repeated: each one has two outputs, the value and name_esiste
  return (n.fields || []).filter(([k], i, all) => /^[A-Za-z_][A-Za-z0-9_]*$/.test(k) && !Object.hasOwn(PARSE_OUT, k) &&
                                                  all.findIndex(([j]) => j === k) === i);
}
function parseOutput(n, output) {
  // what an output of the block is: kind, field [name, path] (null for valido and formato), exists for name_esiste
  if (Object.hasOwn(PARSE_OUT, output)) return { kind: PARSE_OUT[output][0], field: null, exists: false };
  const fields = parseFields(n), field = fields.find(([k]) => k === output);
  if (field) return { kind: "text", field, exists: false };
  const base = fields.find(([k]) => k + PARSE_EXISTS === output);
  return base ? { kind: "bool", field: base, exists: true } : { kind: "text", field: null, exists: false };
}
function outputKind(nodeId, output) {
  const n = flowNode(nodeId);
  if (!n) return null;
  if (n.type === "start") return "text";
  if (n.type === "condition") return "gate";
  if (n.type === "http") return HTTP_OUT[output]?.[0] || "text";
  if (n.type === "llm") return LLM_OUT[output]?.[0] || "text";
  if (n.type === "parse") return parseOutput(n, output).kind;
  if (TOOLS[n.type]) return TOOLS[n.type].kind(n, output);
  return questionOf(nodeId, output)?.type || null;
}
const KIND_TEXT = { predicate: t("yes/no"), choice: t("choice"), score: t("score"), number: t("number"), bool: t("yes/no"), text: t("text"), gate: t("branch") };
const flowLastRun = {};   // last outcome of every block: the cards show it
// an image (data URL, e.g. the screenshot of the Browser block) in words: “image 85 KB”
const imageText = (value) => value ? t("image {size} KB", { size: decimal(Math.max(1, Math.round((String(value).length - String(value).indexOf(",") - 1) * 0.75 / 1024)), 0) }) : "";
function short(value, max = 80) {
  const s = typeof value === "string" ? value : value == null ? "" : typeof value === "object" ? JSON.stringify(value) : String(value);
  return s.length > max ? s.slice(0, max - 1) + "…" : s;
}
function sourceOf(nodeId, input) {
  return flowDraft.links.find((l) => l.to === nodeId && l.input === input);
}
let flowNotices = [];
function conditionText(id) {
  const c = flowNode(id), src = c && sourceOf(id, "valore"), qn = src && questionOf(src.from, src.output);  // it: input name
  if (!c || !src) return t("a condition not connected yet");
  let value = valueName(src.from, src.output, c.value);
  if (qn?.type === "score") value = qn.levels[Math.round(Number(c.value))]?.label ?? c.value;
  if (qn?.type === "predicate") value = `${Math.round(Number(c.value) * 100)}%`;
  return `${outputName(flowNode(src.from), src.output)} ${{ gte: "≥", lt: "<", eq: "=", ne: "≠" }[c.op] || c.op} ${value}`;
}
function branchText(fromId, output) {
  // when a branch is taken: "urgency ≥ high is true" for a condition, "department is billing" for Switch
  const n = flowNode(fromId);
  const tool = TOOLS[n?.type];
  return tool?.branchText ? tool.branchText(n, output) : t("{condition} is {outcome}", { condition: conditionText(fromId), outcome: portName(output) });
}
function valuesOf(nodeId, output) {
  // the values an output can give, with their meaning: [[value, description, value as it is shown]]; null if the value is free
  return fixedValues(nodeId, output)?.map(([v, text]) => [v, text, valueName(nodeId, output, v)]) ?? null;
}
function fixedValues(nodeId, output) {
  const strumento = TOOLS[flowNode(nodeId)?.type];
  if (strumento) {  // a yes/no output always has its two values, like on the PC: in Switch they are two branches
    return strumento.values(flowNode(nodeId), output) ??
      (strumento.kind(flowNode(nodeId), output) === "bool" ? [["sì", ""], ["no", ""]] : null);
  }
  if (flowNode(nodeId)?.type === "http") return output === "ok" ? [["sì", t("code from 200 to 299")], ["no", t("any other code")]] : null;
  if (flowNode(nodeId)?.type === "parse") {
    if (Object.hasOwn(PARSE_OUT, output)) return PARSE_VALUES[output];
    return parseOutput(flowNode(nodeId), output).exists ? PARSE_VALUES.esiste : null;
  }
  const qn = questionOf(nodeId, output);
  if (!qn) return null;
  if (qn.type === "predicate") return [["sì", qn.if_true || t("probability of 50% or more")], ["no", qn.if_false || t("probability below 50%")]];
  // options with {{variable}}: they change at every run, they are not fixed values (like outputs_of in the engine)
  if (qn.type === "choice") return qn.choices.some((c) => /\{\{.*\}\}/.test(c.value)) ? null
    : qn.choices.map((c) => [c.value, c.description || ""]);
  return qn.levels.map((l, i) => [l.label, t("level {n}", { n: i }) + (l.description ? ": " + l.description : "")]);
}
function possibleValues(nodeId, output) {
  return valuesOf(nodeId, output)?.map(([v]) => v) ?? null;
}
function questionOf(nodeId, output) {
  const n = flowNode(nodeId);
  return n?.type === "module" ? templates[n.template]?.questions.find((q) => q.name === output) : null;
}

