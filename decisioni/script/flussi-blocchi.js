// ---------- drawing the blocks
const openParts = {};   // open sections of the HTTP blocks ("id:part"): they stay as they are when the canvas is drawn again
function renderFlowNode(node) {
  const box = el("div", `fnode fnode-${node.type}${TOOLS[node.type] ? " fnode-tool" : ""}`);
  box.dataset.id = node.id;
  box.style.left = `${node.x}px`;
  box.style.top = `${node.y}px`;
  const head = el("div", "fnode-head"), body = el("div", "fnode-body");
  box.append(head, body);
  const removable = node.type !== "start";
  const titleText = TOOLS[node.type] ? node.title || TOOLS[node.type].title
    : { start: t("flow fields"), condition: t("If"), http: node.title || t("request"),
        output: node.type === "output" ? outputFileName(node) : "", parse: node.title || portName("lettura"),  // it: stored name
        llm: node.title || portName("genera") }[node.type] ?? node.template;  // it: stored name
  head.append(el("span", "kind", NODE_KIND[node.type]), el("strong", "", titleText));
  if (removable) {
    const x = el("button", "quiet", "×");
    x.type = "button";
    x.setAttribute("aria-label", t("Remove {name}##block", { name: titleText }));
    x.addEventListener("click", () => removeFlowNode(node.id));
    head.append(x);
  }

  if (node.type === "start") {
    flowDraft.inputs.forEach((field, i) => {
      const row = el("div", "prow out");
      Object.assign(row.dataset, { tip: "out", node: node.id, name: field });
      const name = Object.assign(el("input", "field"), { value: field, spellcheck: false });
      name.setAttribute("aria-label", t("Field name"));
      name.addEventListener("change", () => renameField(i, name.value.trim()));
      const x = el("button", "quiet", "×");
      x.type = "button";
      x.setAttribute("aria-label", t("Remove the field {name}", { name: field }));
      x.addEventListener("click", () => removeField(i));
      row.append(name, x, port(node.id, "out", field));
      body.append(row);
    });
    const add = el("button", "quiet", t("Add field"));
    add.type = "button";
    add.addEventListener("click", () => addField());
    body.append(add);
  } else if (node.type === "module") {
    const tpl = templates[node.template];
    box.append(port(node.id, "in", GATE, "gate"));
    if (!tpl) {
      body.append(el("p", "fnode-section", t("Module not found: it was deleted or renamed.")));
      return box;
    }
    // “4.5×”: the questions of the module start divided into parallel calls on this model (velocita-moduli.js)
    const chip = typeof speedChip === "function" && speedChip(tpl, node.model || tpl.model);
    if (chip) head.insertBefore(chip, head.querySelector("button"));
    // model of this block: the one chosen in the module, or another decision model (e.g. Clef for the delicate cases)
    const pick = el("div", "prow");
    const modelSelect = el("select");
    modelSelect.setAttribute("aria-label", t("Decision model of this block"));
    modelSelect.add(new Option(tpl.model ? t("same as the module: {model}", { model: tpl.model }) : t("same as the module"), ""));
    for (const m of models) modelSelect.add(new Option(m.loaded ? m.name : t("{name} (to load)", { name: m.name }), m.id));
    if (node.model && !models.some((m) => m.id === node.model)) modelSelect.add(new Option(t("{name} (not found)", { name: node.model }), node.model));
    modelSelect.value = node.model || "";
    modelSelect.addEventListener("change", () => { node.model = modelSelect.value; scheduleFlowCheck(); });
    pick.append(el("span", "fnode-section", t("model")), modelSelect);
    body.append(pick, gateInfo(node));
    inputRows(node, tpl.variables, body);
    // images dot: the screenshot of a Browser block, looked at by the decision model together with the text (optional).
    // It appears only if the canvas has an image output (or the wire is already there): without the Browser it is not seen
    const shot = sourceOf(node.id, IMAGES_IN);
    if (shot || canvasHasImages()) {
      const images = el("div", "prow img");
      Object.assign(images.dataset, { tip: "in", node: node.id, name: IMAGES_IN });
      images.append(port(node.id, "in", IMAGES_IN, "img"), el("span", "name", portName("immagini")),  // it: stored name
                    el("span", "via", shot ? sourceName(shot) : t("bring an image here: screenshot, frame, map (optional)")));
      body.append(images);
    }
    body.append(el("p", "fnode-section", t("outputs")));
    for (const q of tpl.questions) body.append(outRow(node.id, q.name, { predicate: t("yes/no"), choice: t("choice"), score: t("score") }[q.type]));
  } else if (node.type === "http") {
    renderHttp(node, box, body);
  } else if (node.type === "output") {
    renderOutput(node, box, body);
  } else if (node.type === "parse") {
    renderParse(node, box, body);
  } else if (node.type === "llm") {
    renderLlm(node, box, body);
  } else if (TOOLS[node.type]) {
    TOOLS[node.type].render(node, box, body);
  } else {
    renderCondition(node, body);
  }
  return box;
}

function canvasHasImages() {
  // a tool block on the canvas has an image output (the screenshot of the Browser)
  return flowDraft.nodes.some((n) => TOOLS[n.type]?.outputs(n).some(([name]) => TOOLS[n.type].kind(n, name) === "image"));
}
function gateInfo(node) {
  const gate = sourceOf(node.id, GATE);
  const info = el("p", gate ? "gate-info on" : "gate-info",
    gate ? t("It activates only if {branch}.", { branch: branchText(gate.from, gate.output) })
         : t("Always active. To run it only in certain cases bring a true or false branch to the blue dot above."));
  Object.assign(info.dataset, { tip: "in", node: node.id, name: GATE });
  return info;
}
function inputRows(node, vars, body) {
  if (!vars.length) return;
  body.append(el("p", "fnode-section", t("inputs")));
  for (const v of vars) {
    const row = el("div", "prow");
    Object.assign(row.dataset, { tip: "in", node: node.id, name: v });
    row.append(port(node.id, "in", v), el("span", "name", `{{${v}}}`));
    const src = sourceOf(node.id, v);
    if (src) {
      row.append(el("span", "via", sourceName(src)));
      body.append(row);
      const values = valuesOf(src.from, src.output)?.map(([v, , shown]) => shown ?? v);
      if (values) {
        const hint = el("div", "prow vals", t("will receive: {values}", { values: values.join(" / ") }));
        Object.assign(hint.dataset, { tip: "in", node: node.id, name: v });
        body.append(hint);
      }
      continue;
    }
    const fixed = Object.assign(el("input", "fixed"), { value: node.values?.[v] ?? "",
      placeholder: flowDraft.inputs.includes(v) ? `= ${portName("ingresso")}.${v}` : t("fixed value") });  // it: stored name. Without a wire: field with the same name or fixed value
    fixed.setAttribute("aria-label", t("Fixed value for {name}", { name: v }));
    fixed.addEventListener("input", () => { node.values = { ...(node.values || {}), [v]: fixed.value }; scheduleFlowCheck(); });
    row.append(fixed);
    body.append(row);
  }
}
function outRow(nodeId, name, kind) {
  const row = el("div", "prow out");
  Object.assign(row.dataset, { output: name, tip: "out", node: nodeId, name });
  row.append(el("span", "res"), el("span", "", `${outputName(flowNode(nodeId), name)} `), el("span", "fnode-section", kind), port(nodeId, "out", name));
  return row;
}

function renderCondition(node, body) {
  const inRow = el("div", "prow");
  Object.assign(inRow.dataset, { tip: "in", node: node.id, name: "valore" });  // it: input name
  inRow.append(port(node.id, "in", "valore"));  // it: input name
  const src = sourceOf(node.id, "valore");  // it: input name
  const q = src && questionOf(src.from, src.output);
  const kind = src ? outputKind(src.from, src.output) : null;  // kind of the source: it decides comparisons and values
  inRow.append(el("span", "", src ? sourceName(src) : t("connect the output to check here")));
  body.append(inRow);
  const rule = el("div", "prow");
  const op = el("select");
  op.setAttribute("aria-label", t("Comparison"));
  // without a wire, or with the module deleted or renamed, it is not known which values arrive: the rule stays as it is written
  const ignota = !kind;
  const ops = kind === "choice" || kind === "bool" ? [["eq", "="], ["ne", "≠"]]
            : ignota || kind === "number" || kind === "text" ? [["gte", "≥"], ["lt", "<"], ["eq", "="], ["ne", "≠"]]
            : [["gte", "≥"], ["lt", "<"]];
  for (const [v, sign] of ops) op.add(new Option(sign, v));
  if (!ignota && !ops.some(([v]) => v === node.op)) node.op = ops[0][0];
  // a threshold written with a decimal comma (3,5: from the API or from an LLM) is the same number for the program
  const threshold = !ignota && kind !== "choice" && kind !== "bool" && (kind !== "text" || node.op === "gte" || node.op === "lt");
  if (threshold && /^\s*[+-]?\d+,\d+\s*$/.test(node.value)) node.value = Number(node.value.replace(",", "."));
  op.value = node.op;
  op.addEventListener("change", () => { node.op = op.value; if (kind === "text") renderFlow(); else scheduleFlowCheck(); });
  let value;
  if (ignota) {
    value = Object.assign(el("input", "cond"), { type: "text", value: node.value ?? "" });
    op.disabled = value.disabled = true;
    op.title = value.title = src ? t("The connected module is gone: the rule stays as it was.") : t("Connect the output to check first.");
  } else if (q?.type === "choice") {
    value = el("select");
    for (const c of q.choices) value.add(new Option(c.value, c.value));
    if (!q.choices.some((c) => c.value === node.value)) {
      if (node.value !== "" && node.value != null) flowNotices.push(t("The condition on {output} used “{old}”, which is no longer a possible value: now it is “{value}”.", { output: src.output, old: node.value, value: q.choices[0]?.value }));
      node.value = q.choices[0]?.value ?? "";
    }
    value.value = node.value;
  } else if (q?.type === "score") {
    // score: the levels by name (the value stays the index of the level, 0 = the lowest)
    value = el("select");
    q.levels.forEach((l, i) => value.add(new Option(l.label, String(i))));
    const index = node.value === "" || node.value == null ? Math.min(1, q.levels.length - 1) : Math.round(Number(node.value));
    if (!(index >= 0 && index < q.levels.length)) {
      if (node.value !== "" && node.value != null && !isNaN(Number(node.value))) flowNotices.push(t("The condition on {output} used a level that no longer exists: now it is “{level}”.", { output: src.output, level: q.levels[Math.floor((q.levels.length - 1) / 2)].label }));
      node.value = Math.floor((q.levels.length - 1) / 2);
    } else node.value = index;
    value.value = String(node.value);
  } else if (kind === "bool") {
    value = el("select");
    for (const v of ["sì", "no"]) value.add(new Option(portName(v), v));
    if (!["sì", "no"].includes(node.value)) node.value = yesNo(node.value) ?? "sì";
    value.value = node.value;
  } else if (kind === "choice") {
    // choice with fixed values that does not come from a module: the format of the Read block (json, form, testo)
    const list = possibleValues(src.from, src.output) || [];
    value = el("select");
    for (const v of list) value.add(new Option(valueName(src.from, src.output, v), v));
    if (list.length && !list.includes(node.value)) node.value = list[0];
    value.value = node.value;
  } else if (kind === "number" || kind === "text") {
    // HTTP code or text: ≥ and < need a number, with = and ≠ a text is fine too
    const numeric = kind === "number" || node.op === "gte" || node.op === "lt";
    value = Object.assign(el("input", "cond"), { type: numeric ? "number" : "text", step: "any" });
    if (numeric && (node.value === "" || node.value == null || isNaN(Number(node.value)))) node.value = kind === "number" ? 200 : 0;
    if (!numeric) value.placeholder = t("text");
    value.value = node.value ?? "";
  } else {
    value = Object.assign(el("input", "cond"), { type: "number", min: 0, max: 1, step: 0.05 });
    if (node.value === "" || node.value == null || isNaN(Number(node.value))) node.value = 0.5;
    value.value = node.value;
  }
  value.setAttribute("aria-label", t("Comparison value"));
  value.addEventListener("change", () => {
    node.value = value.type === "number" || q?.type === "score" ? Number(value.value) : value.value;
    scheduleFlowCheck();
  });
  rule.append(el("span", "", q?.type === "predicate" ? t("probability") : q?.type === "score" ? t("level") : t("value")), op, value);
  body.append(rule);
  for (const branch of ["vero", "falso"]) {  // it: stored names
    const row = el("div", "prow out");
    Object.assign(row.dataset, { output: branch, tip: "out", node: node.id, name: branch });
    row.append(el("span", "", portName(branch)), port(node.id, "out", branch));
    body.append(row);
  }
}

// HTTP request block: the request leaves from the PC with the {{variables}} replaced (and encoded if needed)
const httpShape = (n) => JSON.stringify([httpVars(n), n.method, n.body_type, n.title, n.extract.map(([k]) => k),
                                         n.params.length, n.headers.length, n.form.length]);
const parseShape = (n) => JSON.stringify([n.title, n.format, n.fields.map(([k]) => k)]);
const llmShape = (n) => JSON.stringify([n.title, llmVars(n)]);
function editHttp(node, change) {
  // draws again only if inputs, outputs or shape of the block change: so the click after a change is not lost
  const shape = TOOLS[node.type]?.shape || (node.type === "parse" ? parseShape : node.type === "llm" ? llmShape : httpShape);
  const before = shape(node);
  change();
  if (shape(node) !== before) renderFlowSoon();
  else scheduleFlowCheck();
}
// "change" fires before the focus moves to the next field (Tab) and before the click that caused it: the drawing waits
// until the focus has moved and the click has reached its button, then it finds the right field again
let pointerHeld = false, renderPending = false;
document.addEventListener("pointerdown", () => { pointerHeld = true; }, true);
// pointercancel: the finger has started to scroll the page, the browser will not send pointerup
for (const fine of ["pointerup", "pointercancel"]) {
  document.addEventListener(fine, () => { pointerHeld = false; if (renderPending) setTimeout(flushRender, 0); }, true);
}
function renderFlowSoon() {
  renderPending = true;
  if (!pointerHeld) setTimeout(flushRender, 0);
}
function flushRender() {
  if (renderPending) renderFlow();
}
function httpPart(node, key, summary, defaultOpen, fill) {
  const d = el("details", "hpart");
  const id = `${node.id}:${key}`;
  d.open = openParts[id] ?? defaultOpen;
  d.addEventListener("toggle", () => { openParts[id] = d.open; });
  d.append(el("summary", "", summary));
  fill(d);
  return d;
}
function kvEditor(node, field, keyHint, valueHint, onRename) {
  // onRename(old, new): when a name changes (the fields of the Read block move their wires)
  const pairs = node[field];
  const box = el("div", "kv");
  pairs.forEach((pair, i) => {
    const k = Object.assign(el("input"), { value: pair[0], placeholder: keyHint, spellcheck: false });
    const v = Object.assign(el("input"), { value: pair[1], placeholder: valueHint, spellcheck: false });
    k.dataset.focus = `${field}.${i}.k`;
    v.dataset.focus = `${field}.${i}.v`;
    k.setAttribute("aria-label", `${keyHint} ${i + 1}`);
    v.setAttribute("aria-label", `${valueHint} ${i + 1}`);
    k.addEventListener("change", () => editHttp(node, () => { const old = pair[0]; pair[0] = k.value.trim(); onRename?.(old, pair[0]); }));
    v.addEventListener("change", () => editHttp(node, () => { pair[1] = v.value; }));
    const x = el("button", "quiet", "×");
    x.type = "button";
    x.setAttribute("aria-label", t("Remove {name}##block", { name: pair[0] || keyHint }));
    x.addEventListener("click", () => { pairs.splice(i, 1); renderFlow(); });
    box.append(k, v, x);
  });
  const add = el("button", "quiet", t("Add"));
  add.type = "button";
  add.addEventListener("click", () => {
    pairs.push(["", ""]);
    renderFlow();
    $("board").querySelector(`.fnode[data-id="${node.id}"] [data-focus="${field}.${pairs.length - 1}.k"]`)?.focus({ preventScroll: true });
  });
  box.append(add);
  return box;
}
function renderHttp(node, box, body) {
  box.append(port(node.id, "in", GATE, "gate"));
  node.method ||= "GET";
  node.body_type ||= "json";
  for (const f of ["params", "headers", "form", "extract"]) node[f] ||= [];
  const field = (tag, props, focus, label) => {
    const f = Object.assign(el(tag), props, { spellcheck: false });
    f.dataset.focus = focus;
    f.setAttribute("aria-label", label);
    return f;
  };
  const cfg = el("div", "hcfg");
  const title = field("input", { value: node.title || "", placeholder: t("name of the block, e.g. ticket") }, "title",
                      t("Name of the block, used in the columns of the CSV"));
  title.addEventListener("change", () => { node.title = title.value.trim().replace(/[^A-Za-z0-9_-]+/g, "_").slice(0, 40); renderFlowSoon(); });
  const line = el("div", "line");
  const method = field("select", {}, "method", t("HTTP method"));
  for (const m of HTTP_METHODS) method.add(new Option(m, m));
  method.value = node.method;
  method.addEventListener("change", () => { node.method = method.value; renderFlow(); });
  const url = field("input", { value: node.url || "", placeholder: t("https://…/customers/{{customer}}") }, "url",
                    t("Address of the request, also with {{variables}}"));
  url.addEventListener("change", () => editHttp(node, () => { node.url = url.value.trim(); }));
  line.append(method, url);
  cfg.append(title, line);
  const extras = node.params.length + node.headers.length;
  cfg.append(httpPart(node, "req", t("Parameters and headers ({n})", { n: extras }), extras > 0, (d) => {
    d.append(el("p", "fnode-section", t("parameters, added to the address after ?")), kvEditor(node, "params", t("name"), t("value or {{variable}}")),
             el("p", "fnode-section", t("headers")), kvEditor(node, "headers", "Authorization", t("Bearer {{key}}")));
  }));
  if (HTTP_BODY_METHODS.includes(node.method)) {
    const kind = field("select", {}, "body_type", t("Body type"));
    for (const [v, label] of [["json", t("JSON body")], ["text", t("text body")], ["form", t("form body")]]) kind.add(new Option(label, v));
    kind.value = node.body_type;
    kind.addEventListener("change", () => { node.body_type = kind.value; renderFlow(); });
    cfg.append(kind);
    if (node.body_type === "form") cfg.append(kvEditor(node, "form", t("field"), t("value or {{variable}}")));
    else {
      const text = field("textarea", { rows: 4, value: node.body || "",
        placeholder: node.body_type === "json" ? t('{"customer": "{{customer}}"}') : t("text with {{variables}}") }, "body", t("Body of the request"));
      text.addEventListener("change", () => editHttp(node, () => { node.body = text.value; }));
      cfg.append(text);
    }
  }
  cfg.append(httpPart(node, "extract", t("Values to extract from the response ({n})", { n: node.extract.length }), node.extract.length > 0, (d) => {
    d.append(el("p", "fnode-section", t("name of the output and path in the JSON, e.g. ticket.id or list[0].name")),
             kvEditor(node, "extract", t("name"), t("path")));
  }));
  cfg.append(httpPart(node, "enc", t("Encoding of special characters"), false, (d) => {
    for (const [f, desc] of Object.entries(HTTP_FILTERS)) {
      const r = el("p", "enc");
      r.append(el("code", "", `{{${t("name")}|${f}}}`), document.createTextNode(` ${desc}`));
      d.append(r);
    }
    d.append(el("p", "enc", t("Without encoding: in the address percent-encoding, in the parameters and in the forms urlencode, " +
                              "in the JSON body the JSON escape, in the headers and in the text as it is.")));
  }));
  body.append(cfg, gateInfo(node));
  inputRows(node, httpVars(node), body);
  body.append(el("p", "fnode-section", t("outputs")));
  const extracted = node.extract.map(([k]) => k).filter((k) => /^[A-Za-z_][A-Za-z0-9_]*$/.test(k) && !(k in HTTP_OUT));
  for (const [name, kind] of [["status", t("number")], ["ok", t("yes/no")], ["risposta", t("text")], ...extracted.map((k) => [k, t("extracted")])]) {  // it: output name
    body.append(outRow(node.id, name, kind));
  }
  const tryRow = el("div", "prow try");
  const tryButton = el("button", "quiet", t("Try the request"));
  tryButton.type = "button";
  const result = el("span", "http-try");
  tryButton.addEventListener("click", () => tryBlock(node, tryButton, result));
  tryRow.append(tryButton, result);
  body.append(tryRow);
}

// Save results block: at every run a row in the file on the PC (risultati folder); every column is an input
function renderOutput(node, box, body) {
  box.append(port(node.id, "in", GATE, "gate"));
  node.format ||= "csv";
  node.columns ||= [];
  node.values ||= {};
  const cfg = el("div", "hcfg"), line = el("div", "line");
  const file = Object.assign(el("input"), { value: node.file || "", placeholder: outputBase({}), spellcheck: false });
  file.dataset.focus = "file";
  file.setAttribute("aria-label", t("Name of the file, without extension (empty: the name of the flow)"));
  file.addEventListener("change", () => {
    node.file = file.value.trim().replace(/\.(csv|jsonl)$/i, "").replace(/[^A-Za-z0-9_-]+/g, "_").slice(0, 64);
    renderFlowSoon();
  });
  const format = el("select");
  format.dataset.focus = "format";
  format.setAttribute("aria-label", t("File format"));
  for (const [v, label] of [["csv", "CSV"], ["jsonl", "JSONL"]]) format.add(new Option(label, v));
  format.value = node.format;
  format.addEventListener("change", () => { node.format = format.value; renderFlowSoon(); });
  line.append(file, format);
  cfg.append(line, el("p", "enc", t("Every run adds a row to risultati/{file} on the PC, with date and time in the column {column}.",
                                    { file: outputFileName(node), column: OUTPUT_TIME })));
  body.append(cfg, gateInfo(node), el("p", "fnode-section", t("columns")));
  node.columns.forEach((col, i) => {
    const row = el("div", "prow ocol");
    Object.assign(row.dataset, { tip: "in", node: node.id, name: col });
    const name = Object.assign(el("input", "field"), { value: col, spellcheck: false });
    name.dataset.focus = `col.${i}`;
    name.setAttribute("aria-label", t("Name of the column {name}", { name: col }));
    name.addEventListener("change", () => renameColumn(node, i, name.value.trim()));
    row.append(port(node.id, "in", col), name);
    const src = sourceOf(node.id, col);
    if (src) row.append(el("span", "via", sourceName(src)));
    else {
      const fixed = Object.assign(el("input", "fixed"), { value: node.values[col] ?? "", placeholder: t("fixed value") });
      fixed.dataset.focus = `val.${i}`;
      fixed.setAttribute("aria-label", t("Fixed value for the column {name}", { name: col }));
      fixed.addEventListener("input", () => { node.values = { ...node.values, [col]: fixed.value }; scheduleFlowCheck(); });
      row.append(fixed);
    }
    const x = el("button", "quiet", "×");
    x.type = "button";
    x.setAttribute("aria-label", t("Remove the column {name}", { name: col }));
    x.addEventListener("click", () => removeColumn(node, i));
    row.append(x);
    body.append(row);
  });
  const add = el("div", "prow newcol");
  Object.assign(add.dataset, { tip: "in", node: node.id, name: NEW_COLUMN });
  const addButton = el("button", "quiet", t("+ new column"));
  addButton.type = "button";
  addButton.addEventListener("click", () => addColumn(node));
  add.append(port(node.id, "in", NEW_COLUMN, "newcol"), addButton, el("span", "via", t("or pull a wire here")));
  const saved = el("div", "prow saved");
  saved.append(el("span", "res", savedText(flowLastRun[node.id])));
  body.append(add, saved);
}

// Read the response block: it reads the text that arrives on "testo" (JSON or key=value); every field becomes an output
function renderParse(node, box, body) {
  box.append(port(node.id, "in", GATE, "gate"));
  node.format ||= "auto";
  node.fields ||= [];
  node.values ||= {};
  const cfg = el("div", "hcfg");
  const title = Object.assign(el("input"), { value: node.title || "", placeholder: t("name of the block, e.g. ticket"), spellcheck: false });
  title.dataset.focus = "title";
  title.setAttribute("aria-label", t("Name of the block, used in the columns of the CSV"));
  title.addEventListener("change", () => { node.title = title.value.trim().replace(/[^A-Za-z0-9_-]+/g, "_").slice(0, 40); renderFlowSoon(); });
  const format = el("select");
  format.dataset.focus = "format";
  format.setAttribute("aria-label", t("How to read the text"));
  for (const [v, label] of PARSE_FORMATS) format.add(new Option(label, v));
  format.value = node.format;
  format.addEventListener("change", () => { node.format = format.value; scheduleFlowCheck(); });
  cfg.append(title, format, el("p", "enc", t("Fields to read: the name of the output and the path in the text that was read, " +
                                             "e.g. ticket.id or list[0].name. Empty path: the whole text.")),
             kvEditor(node, "fields", t("name"), t("path"), (old, name) => renameParseField(node, old, name)));
  body.append(cfg, gateInfo(node), el("p", "fnode-section", t("input")));
  const row = el("div", "prow");
  Object.assign(row.dataset, { tip: "in", node: node.id, name: PARSE_INPUT });
  row.append(port(node.id, "in", PARSE_INPUT), el("span", "name", portName(PARSE_INPUT)));
  const src = sourceOf(node.id, PARSE_INPUT);
  if (src) row.append(el("span", "via", sourceName(src)));
  else {  // without a wire: a fixed text, or the field of the Input that has the stored name of this input
    const fixed = Object.assign(el("input", "fixed"), { value: node.values[PARSE_INPUT] ?? "", spellcheck: false,
      placeholder: flowDraft.inputs.includes(PARSE_INPUT) ? `= ${portName("ingresso")}.${PARSE_INPUT}` : t("fixed text") });  // it: stored name
    fixed.dataset.focus = "fixed";
    fixed.setAttribute("aria-label", t("Fixed text to read, if it does not come from a wire"));
    fixed.addEventListener("input", () => { node.values = { ...node.values, [PARSE_INPUT]: fixed.value }; scheduleFlowCheck(); });
    row.append(fixed);
  }
  body.append(row, el("p", "fnode-section", t("outputs")));
  const rows = [["valido", t("yes/no")], ["formato", t("json/form/text")]], shown = new Set();
  for (const [k] of parseFields(node)) rows.push([k, t("field")], [k + PARSE_EXISTS, t("yes/no")]);
  for (const [name, kind] of rows) {
    if (shown.has(name)) continue;  // a field named like a name_esiste: the check reports it
    shown.add(name);
    body.append(outRow(node.id, name, kind));
  }
}
// LLM block: a language model (LM Studio on the PC or Inception in the cloud) writes a text from the prompt
function renderLlm(node, box, body) {
  box.append(port(node.id, "in", GATE, "gate"));
  node.values ||= {};
  if (node.max_tokens == null) node.max_tokens = 512;
  if (node.temperature == null) node.temperature = 0.7;
  const field = (tag, props, focus, label) => {
    const f = Object.assign(el(tag), props, { spellcheck: false });
    f.dataset.focus = focus;
    f.setAttribute("aria-label", label);
    return f;
  };
  const cfg = el("div", "hcfg");
  const title = field("input", { value: node.title || "", placeholder: t("name of the block, e.g. reply") }, "title",
                      t("Name of the block, used in the columns of the CSV"));
  title.addEventListener("change", () => { node.title = title.value.trim().replace(/[^A-Za-z0-9_-]+/g, "_").slice(0, 40); renderFlowSoon(); });
  const model = field("select", {}, "model", t("LLM that writes the text"));
  model.add(new Option(t("Default LLM (the loaded one)"), ""));
  for (const m of llms) model.add(new Option(m.loaded || m.provider !== "lmstudio" ? m.name : t("{name} (to load)", { name: m.name }), m.id));
  if (node.model && !llms.some((m) => m.id === node.model)) model.add(new Option(t("{name} (not found)##LLM", { name: node.model }), node.model));
  model.value = node.model || "";
  model.addEventListener("change", () => { node.model = model.value; scheduleFlowCheck(); schedulePlan(); });
  const system = field("textarea", { rows: 2, value: node.system || "", placeholder: t("You are an assistant that replies in English, short and polite.") },
                       "system", t("System instructions, also with {{variables}}"));
  system.addEventListener("change", () => editHttp(node, () => { node.system = system.value; }));
  const prompt = field("textarea", { rows: 4, value: node.prompt || "",
    placeholder: t("Write a reply to the customer {{customer}}, department {{department}}:\n{{message}}") }, "prompt", t("Prompt, with the {{variables}}"));
  prompt.addEventListener("change", () => editHttp(node, () => { node.prompt = prompt.value; }));
  const line = el("div", "line");
  const tokens = field("input", { type: "number", min: 1, max: 32768, step: 1, value: node.max_tokens }, "max_tokens", t("Max tokens of the response"));
  tokens.addEventListener("change", () => { node.max_tokens = Math.max(1, Math.min(32768, Math.round(Number(tokens.value) || 512))); scheduleFlowCheck(); });
  const temp = field("input", { type: "number", min: 0, max: 2, step: 0.1, value: node.temperature }, "temperature", t("Temperature: 0 precise, 1 creative"));
  temp.addEventListener("change", () => { node.temperature = Math.max(0, Math.min(2, Number(temp.value) || 0)); scheduleFlowCheck(); });
  const lt = el("label", "num", t("max tokens")), lp = el("label", "num", t("temperature"));
  lt.append(tokens); lp.append(temp);
  line.append(lt, lp);
  // the models that reason (Qwen3, intern-decision...) first "think": hundreds of tokens and seconds more
  const think = el("label", "think");
  const thinkBox = field("input", { type: "checkbox", checked: Boolean(node.reasoning) }, "reasoning",
                         t("Reasoning: the model thinks before answering, slower"));
  thinkBox.addEventListener("change", () => { node.reasoning = thinkBox.checked; scheduleFlowCheck(); });
  think.append(thinkBox, document.createTextNode(t(" reasoning (slower, for the models that think)")));
  cfg.append(title, model, httpPart(node, "system", t("System instructions") + (node.system?.trim() ? t(" (written)") : ""), Boolean(node.system?.trim()),
                                    (d) => d.append(system)), prompt, line, think);
  body.append(cfg, gateInfo(node));
  inputRows(node, llmVars(node), body);
  body.append(el("p", "fnode-section", t("outputs")));
  for (const [name, kind] of [["testo", t("text")], ["token", t("number")]]) body.append(outRow(node.id, name, kind));  // it: output names
  const tryRow = el("div", "prow try");
  const tryButton = el("button", "quiet", t("Try the block"));
  tryButton.type = "button";
  const result = el("span", "http-try");
  tryButton.addEventListener("click", () => tryBlock(node, tryButton, result));
  tryRow.append(tryButton, result);
  body.append(tryRow);
}
function renameParseField(node, old, name) {
  // the wires that started from the field (and from field_esiste) follow the new name
  if (!old || !name || old === name) return;
  for (const l of flowDraft.links) {
    if (l.from !== node.id) continue;
    if (l.output === old) l.output = name;
    else if (l.output === old + PARSE_EXISTS) l.output = name + PARSE_EXISTS;
  }
}

function renderFlow() {
  // the field that had the focus finds it again after the drawing (e.g. moving with Tab from a parameter to the next one)
  const active = document.activeElement, keep = active?.dataset?.focus && active.closest(".fnode")?.dataset.id;
  hideTip();  // the open card described a block that is about to be drawn again
  renderPending = false;
  flowSorting = null; flowSortingShown = false;  // the flow has changed: the routing of before is no longer valid
  const board = $("board"), pulito = !flussoSporco();
  for (const n of board.querySelectorAll(".fnode")) n.remove();
  flowNotices = [];
  for (const node of flowDraft.nodes) board.append(renderFlowNode(node));
  if (pulito) segnaFlusso();  // the default values set by the drawing are not changes made by the user
  if (flowNotices.length) setStatus(flowNotices.join(" "), true);
  $("flow-title").textContent = currentFlow ? t("Flow {name}", { name: currentFlow }) : t("New flow");
  $("flow-delete").hidden = !flowsSaved[currentFlow];
  growBoard();
  renderRunFields();
  paintSorting();
  scheduleFlowCheck();
  if (keep) board.querySelector(`.fnode[data-id="${keep}"] [data-focus="${active.dataset.focus}"]`)?.focus({ preventScroll: true });
}
function growBoard() {
  const board = $("board");
  const maxX = Math.max(...flowDraft.nodes.map((n) => n.x)), maxY = Math.max(...flowDraft.nodes.map((n) => n.y));
  board.style.width = `${Math.max(2400, maxX + 600)}px`;
  board.style.height = `${Math.max(1400, maxY + 700)}px`;
}
function portCenter(p, tela = $("board").getBoundingClientRect()) {
  const r = p.getBoundingClientRect();
  return [r.left - tela.left + r.width / 2, r.top - tela.top + r.height / 2];
}
function flowCurve([x1, y1], [x2, y2]) {
  const dx = Math.max(40, Math.abs(x2 - x1) / 2);
  return `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
}
let wiresFrameFlow = 0;
function drawFlowWiresSoon() {  // during a run: several events together, only one drawing at the next frame
  if (!wiresFrameFlow) wiresFrameFlow = requestAnimationFrame(() => { wiresFrameFlow = 0; if (flowDraft) drawFlowWires(); });
}
// the wires drawn: index, the two dots, where they are and the paths (wire, area for the click, number of the routing)
let fili = [];
function disponiFilo(f) {
  const d = flowCurve(f.p1, f.p2);
  f.filo.setAttribute("d", d);
  f.presa.setAttribute("d", d);
  f.numero?.setAttribute("x", (f.p1[0] + f.p2[0]) / 2);
  f.numero?.setAttribute("y", (f.p1[1] + f.p2[1]) / 2 - 6);
}
function drawFlowWires(temp) {
  const board = $("board"), sorting = flowSorting && flowSortingShown ? flowSorting : null;
  // first it reads where all the dots are, then it writes: alternating, the browser computes the page again at every wire
  const pallini = new Map(), tela = board.getBoundingClientRect();
  for (const p of board.querySelectorAll(".port")) {
    const chiave = `${p.dataset.node}|${p.dataset.side}|${p.dataset.name}`;
    if (!pallini.has(chiave)) pallini.set(chiave, p);
  }
  fili = [];
  flowDraft.links.forEach((l, i) => {
    const a = pallini.get(`${l.from}|out|${l.output}`), b = pallini.get(`${l.to}|in|${l.input}`);
    if (a && b) fili.push({ i, l, a, b, p1: portCenter(a, tela), p2: portCenter(b, tela) });
  });
  const collegati = new Set(fili.flatMap((f) => [f.a, f.b])), tracciati = [];
  for (const p of pallini.values()) p.classList.toggle("linked", collegati.has(p));
  for (const f of fili) {
    const gate = f.l.input === GATE ? "gate" : "";
    if (sorting) {  // routing: thickness proportional to the rows that passed, number halfway along the wire (details in the card)
      const count = sorting.links[f.i] || 0, share = sorting.total ? count / sorting.total : 0;
      f.filo = svgEl("path", { class: `${gate} live`.trim() });
      f.filo.style.strokeWidth = `${1.5 + share * 9}px`;
      f.filo.style.opacity = count ? "1" : ".35";
      f.numero = svgEl("text", { "text-anchor": "middle" });
      f.numero.textContent = String(count);
    } else {
      f.filo = svgEl("path", { class: [gate, flowSel === f.i ? "selected" : "", flowFlowing.has(f.i) ? "flow" : flowLive.has(f.i) ? "live" : ""].join(" ").trim() });
    }
    f.presa = svgEl("path", { class: "hit", "data-link": f.i });
    disponiFilo(f);
    tracciati.push(f.filo, f.presa, ...(f.numero ? [f.numero] : []));
  }
  if (temp) tracciati.push(svgEl("path", { d: flowCurve(temp.from, temp.to), class: "temp" }));
  $("board-wires").replaceChildren(...tracciati);
}
// while a block is dragged only its wires move
function moveFlowWires(id) {
  const tela = $("board").getBoundingClientRect(), suoi = fili.filter((f) => f.l.from === id || f.l.to === id);
  for (const f of suoi) {
    if (f.l.from === id) f.p1 = portCenter(f.a, tela);
    if (f.l.to === id) f.p2 = portCenter(f.b, tela);
  }
  suoi.forEach(disponiFilo);
}
