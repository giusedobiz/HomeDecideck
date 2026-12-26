// ---------- Browser block (like strumenti/browser.py): opens a page in Chrome on the PC, with the window minimized and a
// temporary profile (without the session of who uses the PC). It waits for the page to load, does the actions (clicks,
// typing, keys, scrolling), then reads text, HTML, elements chosen with a CSS selector, a JS expression and a screenshot. On
// the PC a single Chrome serves all the rows of a CSV (an isolated context and a tab per row) and closes by itself after a
// while without pages: here only the block is drawn.
NODE_KIND.browser = "Browser";
KIND_TEXT.image ||= t("image");
const BROWSER_OUT = {
  status: ["number", t("the HTTP code of the page, after the redirects: 200 loaded, 404 not found, 500 error of the site")],
  ok: ["bool", t("yes if the code is from 200 to 299, otherwise no")],
  titolo: ["text", t("the title of the page, the one of the tab")],
  url: ["text", t("the final address, after the redirects and the actions")],
  testo: ["text", t("the visible text of the page, up to 1 MB (beyond that the block warns that it is cut)")],
  html: ["text", t("the HTML of the page as the scripts left it, up to 1 MB")],
  js: ["text", t("the result of the JS expression: a text, a number, yes/no or a compact JSON")],
  screenshot: ["image", t("a JPEG image of the page, 1280 pixels wide")],
};
const BROWSER_RESERVED = [...Object.keys(BROWSER_OUT), "avviso"];   // names not allowed for the elements to read
const BROWSER_WAITS = [["load", t("page loaded")], ["idle", t("network idle")], ["selector", t("an element")], ["ms", t("a fixed time")]];
const BROWSER_ACTIONS = [["click", t("click")], ["type", t("type")], ["key", t("key")], ["scroll", t("scroll")], ["wait", t("wait")]];
const BROWSER_KEYS = ["Enter", "Tab", "Escape", "Backspace", "Delete", "Space", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
                      "PageUp", "PageDown", "Home", "End"];
const BROWSER_SHOTS = [["", t("no screenshot")], ["viewport", t("screenshot: visible part")], ["full", t("screenshot: whole page")]];
const BROWSER_ATTRS = { "": t("the visible text"), html: t("the HTML"), value: t("the current value of the field"),
                        href: t("the link, as a complete address"), src: t("the source, as a complete address") };
const BROWSER_SELECTOR_HINT = {
  click: t("element to click, e.g. button[type=submit]"), type: t("field, e.g. input[name=q] (empty: the active one)"),
  scroll: t("element to show (empty: the page)"), wait: t("element to wait for (empty: the milliseconds)"),
};
const BROWSER_MAX_ACTIONS = 30, BROWSER_MAX_EXTRACT = 50;
const browserNewAction = () => ({ do: "click", selector: "", text: "", key: "Enter", ms: 1000, to: "fondo" });

function browserDefaults(node) {
  // a flow saved before a field existed, or arrived from the API with the extractions as [name, selector, attribute]
  node.url ??= "";
  node.wait ||= "load";
  node.wait_selector ??= "";
  node.wait_ms ??= 1000;
  node.timeout ??= 30;
  node.actions ||= [];
  node.extract = (node.extract || []).map((e) => Array.isArray(e) ? { name: e[0] ?? "", selector: e[1] ?? "", attr: e[2] ?? "", all: false } : e);
  node.text ??= true;
  node.html ??= false;
  node.js ??= "";
  node.screenshot ??= "";
  node.light ??= true;
  node.values ||= {};
}
function browserVars(node) {
  // inputs: the {{variables}} of the address, then those of every action (selector, then text), like inputs() on the PC
  const names = [];
  for (const text of [node.url || "", ...(node.actions || []).flatMap((a) => [a.selector || "", a.text || ""])]) {
    for (const m of String(text).matchAll(HTTP_VAR_RE)) if (!names.includes(m[1])) names.push(m[1]);
  }
  return names;
}
function browserUses(node, name) {
  // where a variable appears: "address", "action 2 (selector)"...
  const uses = [], has = (text) => [...String(text || "").matchAll(HTTP_VAR_RE)].some((m) => m[1] === name);
  if (has(node.url)) uses.push(t("address"));
  (node.actions || []).forEach((a, i) => {
    if (has(a.selector)) uses.push(t("action {n} (selector)", { n: i + 1 }));
    if (has(a.text)) uses.push(t("action {n} (text)", { n: i + 1 }));
  });
  return uses;
}
function browserExtracts(node) {
  // elements to read with a valid name, not reserved and not repeated: each one is an output
  return (node.extract || []).filter((e, i, all) => INPUT_NAME_RE.test(e.name || "") && !BROWSER_RESERVED.includes(e.name) &&
                                                    all.findIndex((x) => x.name === e.name) === i);
}
function browserExtractText(e) {
  const what = Object.hasOwn(BROWSER_ATTRS, e.attr || "") ? BROWSER_ATTRS[e.attr || ""] : t("the attribute {name}", { name: e.attr });
  return e.all ? t("{what} of all the elements “{selector}”, as a JSON list (at most 1000)", { what, selector: e.selector || "?" })
               : t("{what} of the first element “{selector}”; empty if there is none", { what, selector: e.selector || "?" });
}
function browserSelectorOk(selector) {
  // check in the browser of who draws the flow: the {{variables}} count as any word
  const s = String(selector || "").replace(HTTP_VAR_RE, "x").trim();
  if (!s) return true;
  try {
    document.createDocumentFragment().querySelector(s);
    return true;
  } catch {
    return false;
  }
}
function browserSelector(node, obj, key, focus, placeholder, label) {
  // field for a CSS selector, with the red hint if it is not valid; it returns [field, hint]
  const f = toolField("input", { value: obj[key] || "", placeholder }, focus, label);
  f.classList.add("sel");
  const hint = el("span", "browser-bad");
  const mark = () => {
    const ok = browserSelectorOk(f.value);
    f.classList.toggle("bad", !ok);
    hint.hidden = ok;
    hint.textContent = ok ? "" : t("“{selector}” is not a valid CSS selector: check parentheses and quotes", { selector: short(f.value.trim(), 60) });
  };
  mark();
  f.addEventListener("input", mark);
  f.addEventListener("change", () => editHttp(node, () => { obj[key] = f.value.trim(); }));
  return [f, hint];
}
function browserNumber(node, obj, key, focus, label, min, max, fallback) {
  const f = toolField("input", { type: "number", min, max, step: 1, value: obj[key] ?? fallback }, focus, label);
  f.addEventListener("change", () => {
    const n = f.value === "" ? fallback : Math.round(Number(f.value));
    obj[key] = Number.isFinite(n) ? Math.max(min, Math.min(max, n)) : fallback;
    f.value = obj[key];
    scheduleFlowCheck();
  });
  return f;
}
function browserCheckbox(node, key, text) {
  // like toolCheckbox, but text and HTML add or remove an output: it draws again if needed
  const label = el("label", "think");
  const box = toolField("input", { type: "checkbox", checked: Boolean(node[key]) }, key, text);
  box.addEventListener("change", () => editHttp(node, () => { node[key] = box.checked; }));
  label.append(box, document.createTextNode(` ${text}`));
  return label;
}
function browserAttrList() {
  // suggestions for "what to read" of an element (only one per page, shared by the blocks)
  if (!$("browser-attrs")) {
    const list = el("datalist");
    list.id = "browser-attrs";
    for (const [v, text] of Object.entries(BROWSER_ATTRS)) if (v) list.append(Object.assign(el("option"), { value: v, label: text }));
    document.body.append(list);
  }
  return "browser-attrs";
}

function browserActions(node, d) {
  const list = el("div", "browser-acts");
  node.actions.forEach((a, i) => {
    const row = el("div", "browser-act"), fields = el("div", "browser-fields"), hints = [];
    const kind = toolField("select", {}, `act.${i}.do`, t("Action {n}", { n: i + 1 }));
    for (const [v, text] of BROWSER_ACTIONS) kind.add(new Option(text, v));
    kind.value = a.do;
    kind.addEventListener("change", () => editHttp(node, () => {
      a.do = kind.value;
      if (a.do !== "type") a.text = "";        // fields the new action does not use: no hidden variables
      if (a.do === "key") a.selector = "";
    }));
    if (a.do !== "key") {
      const [f, hint] = browserSelector(node, a, "selector", `act.${i}.selector`, BROWSER_SELECTOR_HINT[a.do] || t("CSS selector"),
                                        t("CSS selector of action {n}", { n: i + 1 }));
      fields.append(f);
      hints.push(hint);
    }
    if (a.do === "type") {
      const text = toolField("input", { value: a.text || "", placeholder: t("text to type, also {{variable}}") }, `act.${i}.text`,
                             t("Text to type in action {n}", { n: i + 1 }));
      text.addEventListener("change", () => editHttp(node, () => { a.text = text.value; }));
      fields.append(text);
    } else if (a.do === "key") {
      const key = toolField("select", {}, `act.${i}.key`, t("Key of action {n}", { n: i + 1 }));
      for (const k of BROWSER_KEYS) key.add(new Option(k, k));
      key.value = BROWSER_KEYS.includes(a.key) ? a.key : "Enter";
      key.addEventListener("change", () => { a.key = key.value; scheduleFlowCheck(); });
      fields.append(key);
    } else if (a.do === "scroll") {
      const to = toolField("select", {}, `act.${i}.to`, t("Without an element, how far to scroll in action {n}", { n: i + 1 }));
      for (const [v, text] of [["fondo", t("to the bottom")], ["pagina", t("one screen")]]) to.add(new Option(text, v));  // it: stored names
      to.value = a.to === "pagina" ? "pagina" : "fondo";  // it: stored names
      to.addEventListener("change", () => { a.to = to.value; scheduleFlowCheck(); });
      fields.append(to);
    } else if (a.do === "wait") {
      fields.append(browserNumber(node, a, "ms", `act.${i}.ms`, t("Milliseconds to wait in action {n}", { n: i + 1 }), 0, 30000, 1000),
                    el("span", "browser-unit", "ms"));
    }
    const x = el("button", "quiet", "×");
    x.type = "button";
    x.setAttribute("aria-label", t("Remove action {n}", { n: i + 1 }));
    x.addEventListener("click", () => { node.actions.splice(i, 1); renderFlow(); });
    row.append(el("span", "browser-n", `${i + 1}.`), kind, fields, x, ...hints);
    list.append(row);
  });
  const add = el("button", "quiet browser-add", t("+ action"));
  add.type = "button";
  add.disabled = node.actions.length >= BROWSER_MAX_ACTIONS;
  add.addEventListener("click", () => {
    node.actions.push(browserNewAction());
    openParts[`${node.id}:acts`] = true;
    renderFlow();
    $("board").querySelector(`.fnode[data-id="${node.id}"] [data-focus="act.${node.actions.length - 1}.do"]`)?.focus({ preventScroll: true });
  });
  d.append(list, add, el("p", "enc", t("In order, after the wait. Every action waits for its element to be there and " +
                                       "visible; if a click or Enter opens another page, the block waits for it to load.")));
}
function renameBrowserExtract(node, e, name) {
  // the wires that started from the element follow the new name (if it is a free name)
  const old = e.name, others = node.extract.filter((x) => x !== e);
  e.name = name;
  if (!old || old === name || !INPUT_NAME_RE.test(name) || BROWSER_RESERVED.includes(name) || others.some((x) => x.name === name) ||
      BROWSER_RESERVED.includes(old) || others.some((x) => x.name === old)) return;
  for (const l of flowDraft.links) if (l.from === node.id && l.output === old) l.output = name;
}
function removeBrowserExtract(node, i) {
  const [e] = node.extract.splice(i, 1);
  if (e?.name && !BROWSER_RESERVED.includes(e.name) && !node.extract.some((x) => x.name === e.name)) {
    flowDraft.links = flowDraft.links.filter((l) => !(l.from === node.id && l.output === e.name));
  }
  flowSel = null;
  renderFlow();
}
function browserExtractRows(node, d) {
  const list = el("div", "browser-exts"), attrs = browserAttrList();
  node.extract.forEach((e, i) => {
    const row = el("div", "browser-ext");
    const name = toolField("input", { value: e.name || "", placeholder: t("name"), className: "field" }, `ext.${i}.name`,
                           t("Name of the output of element {n}", { n: i + 1 }));
    name.addEventListener("change", () => editHttp(node, () => renameBrowserExtract(node, e, name.value.trim())));
    const [sel, hint] = browserSelector(node, e, "selector", `ext.${i}.selector`, t("selector, e.g. .price"),
                                        t("CSS selector of element {n}", { n: i + 1 }));
    const attr = toolField("input", { value: e.attr || "", placeholder: t("text") }, `ext.${i}.attr`,
                           t("What to read of element {n}: empty for the text, or html, value, href, src or an attribute", { n: i + 1 }));
    attr.setAttribute("list", attrs);
    attr.addEventListener("change", () => { e.attr = attr.value.trim(); scheduleFlowCheck(); });
    const all = el("label", "think");
    const box = toolField("input", { type: "checkbox", checked: Boolean(e.all) }, `ext.${i}.all`,
                          t("All the elements {n}, as a JSON list", { n: i + 1 }));
    box.addEventListener("change", () => editHttp(node, () => { e.all = box.checked; }));
    all.append(box, document.createTextNode(t(" all (list)")));
    const x = el("button", "quiet", "×");
    x.type = "button";
    x.setAttribute("aria-label", t("Remove the element {name}", { name: e.name || i + 1 }));
    x.addEventListener("click", () => removeBrowserExtract(node, i));
    row.append(name, sel, x, attr, all, hint);
    list.append(row);
  });
  const add = el("button", "quiet browser-add", t("+ element to read"));
  add.type = "button";
  add.disabled = node.extract.length >= BROWSER_MAX_EXTRACT;
  add.addEventListener("click", () => {
    node.extract.push({ name: "", selector: "", attr: "", all: false });
    openParts[`${node.id}:read`] = true;
    renderFlow();
    $("board").querySelector(`.fnode[data-id="${node.id}"] [data-focus="ext.${node.extract.length - 1}.name"]`)?.focus({ preventScroll: true });
  });
  d.append(list, add);
}
function browserReads(node, d) {
  const checks = el("div", "browser-checks");
  checks.append(browserCheckbox(node, "text", t("text of the page")), browserCheckbox(node, "html", "HTML"));
  const shot = toolField("select", {}, "screenshot", t("Screenshot of the page"));
  for (const [v, text] of BROWSER_SHOTS) shot.add(new Option(text, v));
  shot.value = node.screenshot || "";
  shot.addEventListener("change", () => editHttp(node, () => { node.screenshot = shot.value; }));
  d.append(checks, shot);
  if (!node.screenshot) d.append(browserCheckbox(node, "light", t("light page: no images, fonts and videos (faster)")));
  else d.append(el("p", "enc", t("The screenshot goes to the images dot of a module: the decision model looks at the " +
                                 "page together with the text.")));
  d.append(el("p", "fnode-section", t("elements to read: name of the output, CSS selector, what to read")));
  browserExtractRows(node, d);
  d.append(el("p", "fnode-section", t("JS expression (optional), with valori = the inputs")));
  const js = toolField("textarea", { rows: 2, value: node.js || "", placeholder: t("document.querySelectorAll('.result').length") }, "js",
                       t("JS expression to run in the page; valori contains the inputs"));
  js.addEventListener("change", () => editHttp(node, () => { node.js = js.value; }));
  d.append(js);
}
function browserReadSummary(node) {
  const parts = [];
  if (node.text !== false) parts.push(t("text"));
  if (node.html) parts.push("HTML");
  const n = browserExtracts(node).length;
  if (n) parts.push(n === 1 ? t("1 element") : t("{n} elements", { n }));
  if (String(node.js || "").trim()) parts.push("JS");
  if (node.screenshot) parts.push("screenshot");
  return parts.length ? parts.join(", ") : t("only title and code");
}

TOOLS.browser = {
  label: t("Browser (Chrome)"),
  desc: t("opens a page in Chrome on the PC (minimized, without your session): clicks, typing, text, fields, screenshot"),
  title: portName("browser"), prefix: "b",
  create: () => ({ title: "", url: "", wait: "load", wait_selector: "", wait_ms: 1000, timeout: 30, actions: [], extract: [],
                   text: true, html: false, js: "", screenshot: "", light: true, values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    browserDefaults(node);
    const cfg = el("div", "hcfg");
    const url = toolField("input", { value: node.url, placeholder: t("https://www.example.com/search?q={{text}}") }, "url",
                          t("Address of the page, also with {{variables}}"));
    url.addEventListener("change", () => editHttp(node, () => { node.url = url.value.trim(); }));
    const line = el("div", "line");
    const wait = toolField("select", {}, "wait", t("What to wait for before reading the page"));
    for (const [v, text] of BROWSER_WAITS) wait.add(new Option(text, v));
    wait.value = node.wait;
    wait.addEventListener("change", () => editHttp(node, () => { node.wait = wait.value; }));
    const lw = el("label", "", t("wait")), lt = el("label", "", t("seconds at most"));
    lw.append(wait);
    lt.append(browserNumber(node, node, "timeout", "timeout", t("Seconds at most for the page"), 1, 120, 30));
    line.append(lw, lt);
    cfg.append(toolTitle(node, t("name of the block, e.g. page")), url,
               el("p", "enc", t("It opens in Chrome on the PC: minimized window, temporary profile, without your session.")), line);
    if (node.wait === "selector") {
      const [f, hint] = browserSelector(node, node, "wait_selector", "wait_selector", t("element to wait for, e.g. #results"),
                                        t("CSS selector of the element to wait for"));
      cfg.append(f, hint);
    } else if (node.wait === "ms") {
      const lm = el("label", "", t("milliseconds after loading"));
      lm.append(browserNumber(node, node, "wait_ms", "wait_ms", t("Milliseconds to wait after loading"), 0, 60000, 1000));
      cfg.append(lm);
    } else if (node.wait === "idle") {
      cfg.append(el("p", "enc", t("For pages that load their data later: it waits until no more requests start. If the " +
                                  "network does not go quiet, it reads the page as it is at the time limit and warns you.")));
    }
    cfg.append(httpPart(node, "acts", t("Actions ({n})", { n: node.actions.length }), node.actions.length > 0, (d) => browserActions(node, d)),
               httpPart(node, "read", t("What to read: {what}", { what: browserReadSummary(node) }), false, (d) => browserReads(node, d)));
    body.append(cfg, gateInfo(node));
    inputRows(node, browserVars(node), body);
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
    const tryRow = el("div", "prow try");
    const tryButton = el("button", "quiet", t("Try the page"));
    tryButton.type = "button";
    const result = el("span", "http-try");
    tryButton.addEventListener("click", () => tryBlock(node, tryButton, result));
    tryRow.append(tryButton, result, el("div", "browser-view"));
    body.append(tryRow);
    this.paint(box, flowLastRun[node.id]);  // the thumbnail of the last run stays after the block is drawn again
  },
  outputs(node) {
    const out = [["status", t("number")], ["ok", t("yes/no")], ["titolo", t("text")], ["url", t("text")]];
    if (node.text !== false) out.push(["testo", t("text")]);  // it: stored names
    if (node.html) out.push(["html", "HTML"]);
    if (String(node.js || "").trim()) out.push(["js", t("JS result")]);
    if (node.screenshot) out.push(["screenshot", t("image")]);
    for (const e of browserExtracts(node)) out.push([e.name, e.all ? t("JSON list") : t("extracted")]);
    return out;
  },
  kind: (node, output) => output === "status" ? "number" : output === "ok" ? "bool" : output === "screenshot" ? "image" : "text",
  values: (node, output) => output === "ok" ? [["sì", t("page loaded, code 200–299")], ["no", t("error code: 404, 500…")]] : null,
  shape: (node) => JSON.stringify([node.title, browserVars(node), node.wait, node.text !== false, Boolean(node.html),
                                   Boolean(String(node.js || "").trim()), node.screenshot || "",
                                   (node.extract || []).map((e) => [e.name, Boolean(e.all)]), (node.actions || []).map((a) => a.do)]),
  cell(output, value) {
    return output === "screenshot" ? imageText(value)
      : output === "testo" || output === "html" ? t("{n} chars", { n: decimal(String(value ?? "").length, 0) })  // it: stored names
      : short(cellValue(this, output, value), 18);
  },
  longOutputs: ["testo", "html", "js", "screenshot"],  // it: stored names
  paint(box, ev) {
    // thumbnail of the screenshot after a run or a try; ev null removes it
    const view = box.querySelector(".browser-view");
    if (!view) return;
    view.textContent = "";
    const shot = ev?.status === "done" ? ev.outputs?.screenshot : null;
    if (typeof shot === "string" && shot.startsWith("data:image/")) {
      const img = el("img", "browser-shot");
      img.src = shot;
      img.alt = t("screenshot of {page}", { page: short(ev.outputs.url || t("the page"), 80) });
      img.title = imageText(shot);
      view.append(img);
    }
  },
  vars: browserVars,
  tryBusy: t("Opening the page in Chrome on the PC..."),
  tryText(res) {
    // "200 · “Title” · 12,345 characters", plus the elements read, the JS, the screenshot and the note
    const o = res.outputs || {}, parts = [String(o.status ?? "?"), t("“{text}”", { text: short(o.titolo || t("no title"), 60) })];
    if (typeof o.testo === "string") parts.push(t("{n} characters", { n: decimal(o.testo.length, 0) }));
    const extra = Object.entries(o).filter(([k]) => !BROWSER_RESERVED.includes(k)).map(([k, v]) => `${k} = ${short(v, 30)}`);
    if (extra.length) parts.push(extra.join(", "));
    if ("js" in o) parts.push(`js = ${short(o.js, 40)}`);
    if (o.screenshot) parts.push(imageText(o.screenshot));
    if (o.avviso) parts.push(t("note: {text}", { text: o.avviso }));
    return parts.join(" · ");
  },
  tipOutput(node, output, card) {
    const kind = this.kind(node, output), ex = browserExtracts(node).find((e) => e.name === output);
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[kind] || t("text") });
    card.lines.push(Object.hasOwn(BROWSER_OUT, output) ? BROWSER_OUT[output][1] : ex ? browserExtractText(ex) : t("output that is no longer in the block"));
    if (output === "js" && String(node.js || "").trim()) card.lines.push(t("Expression: {js}", { js: short(node.js.trim(), 120) }));
    if (output === "screenshot") card.lines.push(node.screenshot === "full" ? t("Whole page, at most 10,000 pixels high.") : t("The visible part, 1280 × 800."));
    card.values = this.values(node, output);
    card.after.push(TRAVEL[kind] || TRAVEL.text);
  },
  tipInput(node, input, card) {
    const src = sourceOf(node.id, input), from = src && flowNode(src.from);
    card.title = `{{${input}}}`;
    card.sub = t("variable of {block}", { block: nodeLabel(node) });
    if (src) {
      card.lines.push(t("Receives {what} {source} ({kind}).",
                        { what: from?.type === "start" ? t("the field") : t("the output"), source: sourceName(src),
                          kind: KIND_TEXT[outputKind(src.from, src.output)] || t("text") }));
      card.values = valuesOf(src.from, src.output);
      if (card.values) card.lines.push(t("One of these values can arrive:"));
    } else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: it uses the fixed value “{value}”.",
                                                                            { value: short(node.values[input], 80) }));
    else if (flowDraft.inputs.includes(input)) card.lines.push(t("No wire: it takes the field {field} of the Input.", { field: input }));
    else card.lines.push(t("It receives no value: connect an output, write a fixed value or add the field to the Input."));
    const uses = browserUses(node, input);
    if (uses.length) card.after.push(t("Used in: {places}.", { places: uses.join(", ") }));
    if (uses.includes(t("address"))) {
      card.after.push(t("In the address: at the start it goes in as it is (it can be a whole address), elsewhere " +
                        "percent-encoded; {{name|raw}} leaves it without encoding."));
    }
    const last = arrivedValue(node, input);
    if (last != null) card.now = t("Last run: “{value}”", { value: short(last, 160) });
  },
  branches: false,
};
