// ---------- cards shown when the mouse passes over: what goes in, what comes out, which values can travel and what traveled
const tipBox = el("div", "hovercard");
tipBox.hidden = true;
tipBox.setAttribute("role", "tooltip");
tipBox.id = "flow-tip";
document.body.append(tipBox);
let tipTimer = 0, tipTarget = null, tipPointer = "mouse", tipFissa = false;  // fissa (pinned): opened with a click on a wire

// what a variable or a file receives is the stored value: a yes/no is written «sì» or «no» there, whatever the language of the page
const TRAVEL = {
  predicate: t("A variable receives “sì” (yes) or “no”; a condition the probability from 0 to 1, with ≥ or <."),
  choice: t("A variable receives the chosen option; a condition compares it with = or ≠."),
  score: t("A variable receives the nearest level; a condition the score from 0 to n-1, with ≥ or <."),
  number: t("A variable receives it as text (e.g. “200”); a condition compares it with ≥, <, = or ≠."),
  bool: t("A variable receives “sì” (yes) or “no”; a condition compares it with = or ≠."),
  text: t("A variable receives it as it is; a condition compares it with = or ≠ (or ≥ and < if it is a number)."),
  image: t("It goes to the images dot of a module (the decision model looks at it together with the text) or to an input that accepts images (Depth, Brain activity...). In the CSV of the results it becomes its size."),
};
function linksFrom(nodeId, output) {
  return flowDraft.links.filter((l) => l.from === nodeId && l.output === output);
}
function linkEnd(l) {
  const n = flowNode(l.to);
  if (l.input === IMAGES_IN) return `${nodeLabel(n)}.${portName("immagini")}`;  // it: stored name
  if (n?.type === "condition") return t("If {condition}", { condition: conditionText(n.id) });
  const gate = portName("attiva");  // it: stored name
  if (n?.type === "output") return `${outputFileName(n)}, ${l.input === GATE ? gate : t("column {name}", { name: l.input })}`;
  if (n?.type === "parse" || TOOLS[n?.type]) return `${nodeLabel(n)}.${l.input === GATE ? gate : inputName(n, l.input)}`;
  return `${nodeLabel(n)}.${l.input === GATE ? gate : `{{${l.input}}}`}`;
}
function lastOutput(nodeId, output) {
  const ev = flowLastRun[nodeId];
  if (!ev || ev.status !== "done") return ev?.status === "skipped" ? t("skipped") : ev?.status === "error" ? t("error: {reason}", { reason: short(ev.reason, 80) }) : null;
  if (ev.answers) return ev.answers[output] ? cellSummary(ev.answers[output]) : null;
  if (ev.outputs && flowNode(nodeId)?.type === "parse") return parseLast(nodeId, output, ev);
  if (ev.outputs && outputKind(nodeId, output) === "image") return output in ev.outputs ? imageText(ev.outputs[output]) || t("no image") : null;
  if (ev.outputs) return output in ev.outputs ? short(valueName(nodeId, output, ev.outputs[output]), 160) : null;
  if (ev.values) return short(ev.values[output], 160);
  if ("result" in ev || "branch" in ev) return branchOf(ev) === output ? t("taken") : t("not taken");
  return null;
}
// Read the response block: what came out the last time, and whether the field was there
const FORMAT_TEXT = { json: "JSON", form: t("key=value"), testo: t("free text") };
function parseLast(nodeId, output, ev) {
  if (!Object.hasOwn(ev.outputs, output)) return null;
  const info = parseOutput(flowNode(nodeId), output), value = ev.outputs[output];
  if (!info.field || info.exists) return short(valueName(nodeId, output, value), 160);
  if (ev.outputs[output + PARSE_EXISTS] === "sì") return t("“{text}” (found)", { text: short(value, 160) });
  return ev.outputs.valido === "sì" ? t("not found (or null), it came out empty") : t("text not read, it came out empty");
}
function sortingCounts(nodeId, output) {
  if (!flowSorting || !flowSortingShown) return null;
  const n = flowSorting.nodes[nodeId];
  if (!n) return null;
  const node = flowNode(nodeId), branch = isBranchSource(node), counts = branch ? { [output]: n.outputs.__branch?.[output] || 0 } : n.outputs[output];
  const shown = (label) => branch ? outputName(node, label) : valueName(nodeId, output, label);
  return counts && Object.keys(counts).length ? t("In the CSV: {counts}", { counts: Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([k, c]) => `${shown(k)} ${c}`).join(", ") }) : null;
}
function whereUsed(n, name) {
  if (n.type === "http") {
    const uses = httpUses(n, name);
    return uses.length ? t("Used in: {places}.", { places: uses.map(([where, f]) => f ? t("{where} (encoding {filter})", { where, filter: f }) : where).join(", ") }) : null;
  }
  if (n.type === "llm") {
    const re = new RegExp(`\\{\\{\\s*${name}\\s*\\}\\}`), parts = [];
    if (re.test(n.system || "")) parts.push(t("system instructions"));
    if (re.test(n.prompt || "")) parts.push(t("prompt"));
    return parts.length ? t("Used in: {places}.", { places: parts.join(t(" and ")) }) : null;
  }
  const tpl = templates[n.template];
  if (!tpl) return null;
  const text = typeof tpl.input === "string" ? tpl.input : JSON.stringify(tpl.input);
  const at = text.search(new RegExp(`\\{\\{\\s*${name}\\s*\\}\\}`));
  if (at < 0) return t("Used in the questions or in the options of the module.");
  const from = Math.max(0, at - 50);
  return t("In the prompt: “{text}…”", { text: (from ? "…" : "") + text.slice(from, at + name.length + 60).replace(/\s+/g, " ") });
}

// "Receives the output ticket.response (text).": where the value of an input comes from
function receivesText(src) {
  const values = { source: sourceName(src), kind: KIND_TEXT[outputKind(src.from, src.output)] || t("text") };
  return flowNode(src.from)?.type === "start" ? t("Receives the field {source} ({kind}).", values) : t("Receives the output {source} ({kind}).", values);
}
// the state of a block in its last run
const ranText = (last) => t("Last run: {result}", { result: last.status === "skipped" ? t("skipped ({reason})", { reason: last.reason })
  : last.status === "done" ? t("done##state") : last.status });

function tipOutput(nodeId, output) {
  const n = flowNode(nodeId);
  if (!n) return null;
  const card = { title: outputName(n, output), lines: [], values: null, after: [] };  // after: lines below the list of the values
  if (n.type === "start") {
    card.sub = t("field of the Input, free text");
    const typed = $("run-fields").querySelector(`textarea[data-field="${output}"]`)?.value;
    if (typed) card.lines.push(t("In the Run section: “{text}”", { text: short(typed, 120) }));
    card.after.push(TRAVEL.text);
  } else if (n.type === "condition") {
    card.title = t("branch {name}", { name: portName(output) });
    card.sub = t("taken when {condition}", { condition: branchText(nodeId, output) });
    card.lines.push(t("Connect it to the blue dot at the top of a module or of an HTTP request: that block runs only on this branch."));
  } else if (n.type === "http") {
    const fixed = HTTP_OUT[output];
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(n), kind: KIND_TEXT[fixed?.[0] || "text"] });
    card.lines.push(fixed ? fixed[1] : t("the value at “{path}” in the JSON of the response", { path: (n.extract || []).find(([k]) => k === output)?.[1] || "?" }));
    card.values = valuesOf(nodeId, output);
    card.after.push(TRAVEL[fixed?.[0] || "text"]);
  } else if (n.type === "llm") {
    const fixed = LLM_OUT[output];
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(n), kind: KIND_TEXT[fixed?.[0] || "text"] });
    card.lines.push(fixed ? fixed[1] : t("output that the block no longer has"));
    if (output === "testo") card.lines.push(t("Written by {model}, at most {n} tokens.", { model: n.model || t("the default LLM##block"), n: n.max_tokens || 512 }));  // it: output name
    card.after.push(TRAVEL[fixed?.[0] || "text"]);
  } else if (n.type === "parse") {
    const info = parseOutput(n, output), path = (info.field?.[1] || "").trim(), where = path ? t("“{text}”", { text: path }) : t("the whole text that was read");
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(n), kind: KIND_TEXT[info.kind] });
    if (!info.field) card.lines.push(PARSE_OUT[output]?.[1] || t("output that the block no longer has"));
    else if (info.exists) card.lines.push(t("yes if {where} is in the text that was read; a null value counts as missing", { where }));
    else card.lines.push(path ? t("the value at {where} of the text that was read", { where }) : t("the whole text that was read"),
                         t("An object or a list comes out as compact JSON; if it is missing it comes out empty."));
    card.values = valuesOf(nodeId, output);
    card.after.push(output === "formato" ? t("A variable receives json, form or testo (text); a condition compares it with = or ≠.")  // it: stored name
                                         : TRAVEL[info.kind]);
  } else if (TOOLS[n.type]) {
    TOOLS[n.type].tipOutput(n, output, card);
    card.values &&= card.values.map(([v, text, shown]) => [v, text, shown ?? valueName(nodeId, output, v)]);
  } else {
    const q = questionOf(nodeId, output);
    card.sub = t("{kind} of {module}", { kind: KIND_TEXT[q?.type] || t("output"), module: n.template });
    if (q) card.lines.push(t("“{text}”", { text: short(q.instructions, 160) }));
    card.values = valuesOf(nodeId, output);
    if (q) card.after.push(TRAVEL[q.type]);
  }
  const to = linksFrom(nodeId, output).map(linkEnd);
  card.after.push(to.length ? t("Goes to: {list}.", { list: to.join(", ") }) : t("Not connected: pull a wire from here to an input."));
  const last = lastOutput(nodeId, output);
  card.now = [last != null ? t("Last run: {result}", { result: last }) : null, sortingCounts(nodeId, output)].filter(Boolean).join("\n");
  return card;
}

function tipInput(nodeId, input) {
  const n = flowNode(nodeId);
  if (!n) return null;
  const card = { lines: [], values: null, after: [] };
  if (input === GATE) {
    const g = sourceOf(nodeId, GATE);
    card.title = t("activate dot");
    card.sub = n.type === "output" ? t("decides when the row is saved in {file}", { file: outputFileName(n) }) : t("decides when {block} runs", { block: nodeLabel(n) });
    card.lines.push(g ? t("It runs only if {branch}; otherwise it is skipped, and with it the blocks that use its outputs.", { branch: branchText(g.from, g.output) })
                      : t("No branch connected: the block always runs. Pull a branch here (true or false of a condition, a branch of Switch) to run it only in certain cases."));
    const last = flowLastRun[nodeId];
    if (last) card.now = ranText(last);
    return card;
  }
  if (input === IMAGES_IN) return tipImages(n, card);
  if (TOOLS[n.type]) {
    TOOLS[n.type].tipInput(n, input, card);
    return card;
  }
  const src = sourceOf(nodeId, input);
  const kind = src && outputKind(src.from, src.output);
  if (n.type === "condition") {
    card.title = t("value to check");
    card.sub = src ? `${sourceName(src)}, ${KIND_TEXT[kind] || t("text")}` : t("not connected");
    card.lines.push(src ? (TRAVEL[kind] || TRAVEL.text) : t("Connect here the output of a module, of an HTTP request or a field of the Input."));
    card.values = src && valuesOf(src.from, src.output);
    const last = flowLastRun[nodeId];
    if (last?.status === "done") {
      const value = short(src ? valueName(src.from, src.output, last.value) : last.value, 60);
      card.now = last.result ? t("Last run: it was {value}, condition true", { value }) : t("Last run: it was {value}, condition false", { value });
    }
    return card;
  }
  if (n.type === "output") return tipColumn(n, input, src, kind, card);
  if (n.type === "parse") return tipParseInput(n, src, card);
  card.title = `{{${input}}}`;
  card.sub = t("variable of {block}", { block: nodeLabel(n) });
  if (src) {
    card.lines.push(receivesText(src));
    card.values = valuesOf(src.from, src.output);
    if (card.values) card.lines.push(t("One of these values can arrive:"));
  } else if (String(n.values?.[input] ?? "").trim()) {
    card.lines.push(t("No wire: it uses the fixed value “{value}”.", { value: short(n.values[input], 80) }));
  } else if (flowDraft.inputs.includes(input)) {
    card.lines.push(t("No wire: it takes the field {field} of the Input.", { field: input }));
  } else {
    card.lines.push(t("It receives no value: connect an output, write a fixed value or add the field to the Input."));
  }
  const used = whereUsed(n, input);
  if (used) card.after.push(used);
  const last = flowLastRun[nodeId]?.variables?.[input];
  if (last != null) card.now = t("Last run: “{text}”", { text: short(last, 160) });
  return card;
}

// images dot of a module: the screenshot of a Browser block, looked at by the decision model together with the text
function tipImages(n, card) {
  const src = sourceOf(n.id, IMAGES_IN);
  card.title = t("images dot");
  card.sub = t("of {block}, optional", { block: nodeLabel(n) });
  card.lines.push(src ? t("Receives the screenshot {source}: the decision model looks at the page together with the text of the module.", { source: sourceName(src) })
                      : t("No image: the module evaluates only the text. Pull an image here (the screenshot of the Browser, a frame of the Video, a map of Depth) to have it looked at."));
  card.after.push(t("It needs a decision model that reads images. If the Browser block fails or is skipped, the module is skipped."));
  const last = flowLastRun[n.id];
  if (last) card.now = ranText(last);
  return card;
}

// input of the Read the response block: where the text comes from and how it was read the last time
function tipParseInput(n, src, card) {
  card.title = t("text to read");
  card.sub = t("of {block}, {format}", { block: nodeLabel(n), format: PARSE_FORMATS.find(([v]) => v === (n.format || "auto"))?.[1] || n.format });
  if (src) card.lines.push(receivesText(src));
  else if (String(n.values?.[PARSE_INPUT] ?? "").trim()) card.lines.push(t("No wire: it reads the fixed text “{text}”.", { text: short(n.values[PARSE_INPUT], 80) }));
  else if (flowDraft.inputs.includes(PARSE_INPUT)) card.lines.push(t("No wire: it reads the field {field} of the Input.", { field: PARSE_INPUT }));
  else card.lines.push(t("It receives no text: connect an output, usually the response of an HTTP request, or write a fixed text."));
  card.after.push(t("It always arrives as text: the HTTP response as it is, a field of the Input, the answer of a module " +
                    "(yes/no, option, level) or a field of another Read block."));
  const last = flowLastRun[n.id];
  if (last?.status === "done" && last.variables) {
    const how = last.outputs?.valido === "sì" ? t("read as {format}", { format: FORMAT_TEXT[last.outputs.formato] || last.outputs.formato }) : t("it could not be read");
    card.now = t("Last run: “{text}”, {n} characters, {how}", { text: short(last.variables[PARSE_INPUT], 160), n: decimal(last.chars ?? 0, 0), how });
  } else if (last?.status === "skipped") card.now = ranText(last);
  return card;
}

// columns of the Save results block: what they receive and how it ends up in the file
const SAVED_AS = {
  predicate: t("“sì” (yes, from 50% probability up) or “no”"), choice: t("the chosen option"), score: t("the name of the level nearest to the score"),
  number: t("the number"), bool: t("“sì” (yes) or “no”"), text: t("the text as it is"),
};
function tipColumn(n, input, src, kind, card) {
  const file = outputFileName(n);
  if (input === NEW_COLUMN) {
    card.title = t("new column");
    card.sub = t("of {file}", { file });
    card.lines.push(t("Pull a wire here from an output (answer of a module, HTTP request or field of the Input): it becomes a column with the same name."),
                    t("With + new column you add an empty one, to connect or with a fixed value."));
    return card;
  }
  card.title = t("column {name}", { name: input });
  card.sub = t("of {file}, after {column} (date and time)", { file, column: OUTPUT_TIME });
  if (src) {
    card.lines.push(receivesText(src), t("In the file it becomes {what}.", { what: SAVED_AS[kind] || SAVED_AS.text }));
    card.values = valuesOf(src.from, src.output);
  } else if (String(n.values?.[input] ?? "").trim()) {
    card.lines.push(t("No wire: every row has the fixed value “{value}”.", { value: short(n.values[input], 80) }));
  } else {
    card.lines.push(t("It receives no value: connect an output or write a fixed value."));
  }
  card.lines.push(t("To rename it write another name in the field; × removes it."));
  const last = flowLastRun[n.id];
  if (last?.status === "done" && last.saved) card.now = t("Last run: “{text}”, row {n} of {file}", { text: short(last.saved.row?.[input], 160), n: last.saved.rows, file: last.saved.file });
  else if (last?.status === "skipped") card.now = t("Last run: not saved ({reason})", { reason: last.reason });
  return card;
}

function tipLink(i) {
  const l = flowDraft.links[i];
  if (!l) return null;
  const from = flowNode(l.from);
  const card = { title: `${nodeLabel(from)}.${outputName(from, l.output)} → ${linkEnd(l)}`, lines: [], values: null, after: [] };
  if (l.input === GATE) {
    card.sub = t("branch {name}", { name: outputName(from, l.output) });
    card.lines.push(t("{block} runs only if {branch}.", { block: nodeLabel(flowNode(l.to)), branch: branchText(l.from, l.output) }));
  } else {
    const kind = outputKind(l.from, l.output);
    card.sub = KIND_TEXT[kind] || t("text");
    card.values = valuesOf(l.from, l.output);
    card.lines.push(card.values ? t("Values that can travel:") : TRAVEL[kind] || TRAVEL.text);
  }
  const last = lastOutput(l.from, l.output);
  const parts = [last != null ? t("Last run: {result}", { result: last }) : null];
  if (flowSorting && flowSortingShown) {
    const count = flowSorting.links[i] || 0;
    parts.push(t("In the CSV: it traveled in {n} of {total} rows ({percent}%)", { n: count, total: flowSorting.total, percent: Math.round((count / Math.max(flowSorting.total, 1)) * 100) }));
  }
  card.now = parts.filter(Boolean).join("\n");
  card.togli = () => togliFilo(i);
  return card;
}

function renderTip(card) {
  tipBox.textContent = "";
  tipBox.append(el("h4", "", card.title));
  if (card.sub) tipBox.append(el("p", "sub", card.sub));
  for (const line of card.lines) tipBox.append(el("p", "", line));
  if (card.values?.length) {
    const list = el("ul");
    for (const [value, description, shown] of card.values.slice(0, 12)) {
      const item = el("li");
      item.append(el("b", "", shown ?? value), el("span", "", description || ""));
      list.append(item);
    }
    if (card.values.length > 12) list.append(el("li", "more", t("and {n} more", { n: card.values.length - 12 })));
    tipBox.append(list);
  }
  for (const line of card.after || []) tipBox.append(el("p", "", line));
  if (card.togli && !tipFissa) tipBox.append(el("p", "", t("Click the wire to remove it.")));
  if (card.now) tipBox.append(el("p", "now", card.now));
  tipBox.classList.toggle("fissa", tipFissa);
  if (!tipFissa) return;  // when the mouse just passes over, the card cannot be reached: no buttons
  const togli = el("button", "danger", t("Remove wire"));
  togli.type = "button";
  togli.addEventListener("click", card.togli);
  tipBox.append(togli);
}
function placeTip(x, y) {
  tipBox.hidden = false;
  const w = tipBox.offsetWidth, h = tipBox.offsetHeight;
  let left = x + 16, top = y + 14;
  if (left + w > innerWidth - 8) left = Math.max(8, x - w - 16);
  if (top + h > innerHeight - 8) top = Math.max(8, innerHeight - h - 8);
  tipBox.style.left = `${left}px`;
  tipBox.style.top = `${top}px`;
}
function showTipFor(target, x, y, fissa = false) {
  if (!flowDraft || $("flows-view").hidden) return;
  let card;
  if (target.matches("path.hit")) card = tipLink(Number(target.dataset.link));
  else {
    const side = target.dataset.side || target.dataset.tip;
    card = side === "in" ? tipInput(target.dataset.node, target.dataset.name) : tipOutput(target.dataset.node, target.dataset.name);
  }
  if (!card) return hideTip();
  tipFissa = fissa;
  renderTip(card);
  placeTip(x, y);
}
function hideTip() {
  clearTimeout(tipTimer);
  tipTarget = null;
  tipFissa = false;
  tipBox.hidden = true;
}
const tipTargetOf = (node) => node?.closest?.(".port, [data-tip], path.hit[data-link]");

$("board").addEventListener("pointerover", (e) => {
  if (e.pointerType === "touch" || e.buttons || tipFissa) return;
  const target = tipTargetOf(e.target);
  if (!target || target === tipTarget) return;
  hideTip();
  tipTarget = target;
  tipTimer = setTimeout(() => showTipFor(target, e.clientX, e.clientY), 220);
});
$("board").addEventListener("pointerout", (e) => {
  if (tipTarget && !tipFissa && !tipTarget.contains(e.relatedTarget)) hideTip();
});
$("board").addEventListener("pointerdown", (e) => { tipPointer = e.pointerType; if (e.pointerType !== "touch") hideTip(); }, true);
// on the phone a tap on a row opens the card, another tap closes it; on a wire with the mouse too: it has “Remove wire”
$("board").addEventListener("click", (e) => {
  const target = tipTargetOf(e.target), filo = Boolean(target?.matches("path.hit"));
  if (tipPointer !== "touch" && !filo) return;
  if (!target || e.target.closest("input, select, textarea, button") || target === tipTarget) return hideTip();
  clearTimeout(tipTimer);
  tipTarget = target;
  showTipFor(target, e.clientX, e.clientY, filo);
});
document.addEventListener("pointerdown", (e) => { if (tipFissa && !tipBox.contains(e.target) && !$("board").contains(e.target)) hideTip(); });
$("board-wrap").addEventListener("scroll", hideTip, { passive: true });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") hideTip(); });

