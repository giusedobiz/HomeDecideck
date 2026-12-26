"use strict";
// Protocol (it must match E2ECrypto in LMStudioNet.pyw and decision_client.py):
//   key      = PBKDF2-SHA256(password, salt from /e2e/info, iterations) -> AES-256-GCM
//   request  : POST /e2e, body = base64(iv12 || AES-GCM(JSON{ts,method,path,body,language,pad}, aad "lmsnet-req"))
//              JSON padded with spaces to multiples of 1024 bytes: the tunnel does not see the length
//   response : lines base64(iv12 || AES-GCM(type1 + length u32 + data + zeros up to multiples of 256,
//              aad "lmsnet-res" || iv of the request || index u32)); H heading, D data, T times, E end
const enc = new TextEncoder();
const REQ_AAD = enc.encode("lmsnet-req");
const RES_AAD = enc.encode("lmsnet-res");
const $ = (id) => document.getElementById(id);
// free zrok shows browsers a warning page: this header skips it (page opened as a local file)
const SKIP_INTERSTITIAL = { "skip_zrok_interstitial": "1" };
let key = null, server = "", models = [], llms = [], images = [], busy = false, statusTimer = null;
let currentArea = "generale";  // open area (tab): it travels in every request, the PC uses its archives (aree.js); it: area id
// requests that can use Inception tokens: afterwards the usage at the top is refreshed
const DECISION_PATHS = ["/v1/systemone", "/v1/decisions", "/lmsnet/run", "/lmsnet/run_flow",  // the LLM blocks too
                        "/lmsnet/templates/optimize"];  // the speed runs of the module

function b64ToBytes(s) {
  const bin = atob(s);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}
function bytesToB64(bytes) {
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}
function concat(a, b) {
  const out = new Uint8Array(a.length + b.length);
  out.set(a); out.set(b, a.length);
  return out;
}
function responseAad(reqIv, index) {
  const aad = new Uint8Array(RES_AAD.length + 12 + 4);
  aad.set(RES_AAD); aad.set(reqIv, RES_AAD.length);
  new DataView(aad.buffer).setUint32(RES_AAD.length + 12, index);
  return aad;
}
function setStatus(text, isError = false) {
  clearTimeout(statusTimer);
  $("status").textContent = text;
  $("status").classList.toggle("error", isError);
  $("status").setAttribute("role", isError ? "alert" : "status");
  if (text && !isError) statusTimer = setTimeout(() => { $("status").textContent = ""; }, 4500);
}
const percent = (p) => `${Math.round((p || 0) * 100)}%`;
const decimal = (n, digits = 2) => (n || 0).toLocaleString(LOCALE, { maximumFractionDigits: digits });
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}
// a long name (example_page_loop_body) wraps after _ - . and not in the middle of a word
function nameEl(className, name) {
  const node = el("span", className);
  for (const part of String(name).split(/(?<=[_\-.])/)) node.append(part, document.createElement("wbr"));
  node.lastChild?.remove();
  node.title = name;
  return node;
}

// LM Studio errors that depend on the loading settings: what to do (like lms_error_hint on the PC)
function lmsHint(text) {
  if (/physical batch size/.test(text)) {
    return t(" — the model reads each input in one go and this one is longer than the physical batch: in the program on the PC leave " +
             "Physical batch empty (automatic) or raise it, then load the model again");
  }
  if (/Context size has been exceeded/.test(text)) {
    return t(" — context full: too many long requests together. Leave the context automatic or raise it, or lower the parallel requests");
  }
  if (/exceeds the available context size/.test(text)) {
    return t(" — this text on its own is longer than the model's context: raise the context (Model settings) or shorten the text");
  }
  return "";
}

// The HTTP errors of a sealed request carry their status. 403: the program does not know the request, it is an older version
// (the text is the one of e2eStream)
const requestError = (status, text) => Object.assign(new Error(text), { status });
const olderProgram = (e) => e.status === 403 || e.message === t("Request not allowed.");

// Encrypted API request: returns the decrypted JSON response. area is usually the open one; it is given only to work
// in another one (the examples at the first connection), without changing tab.
// tag: {label, group, row} for the history: the name of the module, the CSV the request belongs to and its row.
async function e2eJson(method, path, body, area, tag) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const request = { ts: Date.now(), method, path, body: body == null ? null : JSON.stringify(body), language, pad: "" };
  const where = area === undefined ? currentArea : area;
  if (where) request.area = where;
  if (tag?.label) request.label = String(tag.label);
  if (tag?.group) request.group = String(tag.group);
  if (Number.isInteger(tag?.row)) request.row = tag.row;
  request.pad = " ".repeat((1024 - (enc.encode(JSON.stringify(request)).length % 1024)) % 1024);
  const inner = enc.encode(JSON.stringify(request));
  const ct = await sealBytes(key, iv, inner, REQ_AAD);
  const res = await fetch(server + "/e2e", { method: "POST", headers: { "Content-Type": "text/plain", ...SKIP_INTERSTITIAL },
                                             body: bytesToB64(concat(iv, ct)) });
  if (res.status === 401) throw requestError(401, t("Wrong password, or the clock of this device is wrong."));
  if (res.status === 403) throw requestError(403, t("Request not allowed: only decision models and saved modules are accepted."));
  if (res.status === 413) throw requestError(413, t("Request too large: about 9 MB of images at most, all together."));
  if (!res.ok) throw requestError(res.status, t("The server answered with error {status}.", { status: res.status }));
  const lines = (await res.text()).split("\n").map((l) => l.trim()).filter(Boolean);
  let status = null, named = false, data = new Uint8Array(), ended = false;
  for (let index = 0; index < lines.length && !ended; index++) {
    const frame = b64ToBytes(lines[index]);
    let plain;
    try {
      plain = await openBytes(key, frame.subarray(0, 12), frame.subarray(12), responseAad(iv, index));
    } catch {
      throw new Error(t("Response not valid: it was altered, or encrypted with another password."));
    }
    const type = String.fromCharCode(plain[0]);
    const length = new DataView(plain.buffer, plain.byteOffset + 1, 4).getUint32(0);
    const payload = plain.subarray(5, 5 + length);
    if (type === "H") ({ status, named = false } = JSON.parse(new TextDecoder().decode(payload)));
    else if (type === "D") data = concat(data, payload);
    else if (type === "E") ended = true;
  }
  if (!ended) throw new Error(t("The response stopped before the end. Try again."));
  if (DECISION_PATHS.includes(path)) usageSoon();  // after an error too: a 402 means that the Inception credit is used up
  let parsed;
  try { parsed = JSON.parse(new TextDecoder().decode(data)); } catch { parsed = null; }
  // an evaluation (Evaluate or a row of the CSV) has just measured the speed of the module: badge and panel
  if (parsed?.ottimizzazione && typeof speedMeasured === "function") speedMeasured();
  if (status >= 400 || parsed === null) {
    const message = parsed?.error?.message || parsed?.error || t("response not valid");
    const text = typeof message === "string" ? message : JSON.stringify(message);
    // the errors of the saved modules come from the program on the PC, those of the cloud providers already say it
    // ("Name 401: ...", "Name: the API key is missing...", "Name cannot be reached: ..."), the others from LM Studio
    // (named: the program says so in the heading, whatever its language; the texts are for the programs before it)
    const fromCloud = named || text.startsWith("Inception") || /^[A-Z][\w .-]* \d{3}: /.test(text) ||
                      /^[\w .-]+: (manca la chiave API|provider solo chat)/.test(text) ||
                      /^[\w .-]+ non raggiungibile: /.test(text);
    throw Object.assign(new Error(path.startsWith("/lmsnet/") && status !== 502 || fromCloud ? text
                                  : `LM Studio ${status}: ${text}${lmsHint(text)}`), { data: parsed });
  }
  return parsed;
}

