// ---------- Merge block (like strumenti/unisci.py): first available (brings the branches together), text with the
// {{variables}}, JSON object. It runs if at least one input arrives; the skipped branches count as empty in the text and
// null in the JSON.
const MERGE_MODES = [["first", t("first available: joins the branches")], ["text", t("text with the {{variables}}")],
                     ["json", t("JSON object {name: value}")]];
const MERGE_HELP = {
  first: t("Passes on the first input, in order, that arrived from a block that ran; an input with a fixed value is the " +
           "reserve."),
  text: t("Write the text: every {{name}} becomes an input. Skipped branches count as empty."),
  json: t("An object with one key per input, to send as an HTTP body ({{json}}) or to save. Skipped branches count as null."),
};
function mergeInputs(node) {
  if (node.mode !== "text") return node.inputs || [];
  const names = [];
  for (const m of (node.template || "").matchAll(LLM_VAR_RE)) if (!names.includes(m[1])) names.push(m[1]);
  return names;
}
function mergeCommon(node) {
  // common kind of the sources (as in the program): same options -> it keeps them, all numbers -> number
  const kinds = (node.inputs || []).map((name) => {
    const src = sourceOf(node.id, name);
    if (src) return [wireKind(src.from, src.output), possibleValues(src.from, src.output)];
    const fixed = String(node.values?.[name] ?? "").trim();
    if (fixed && /^[+-]?(\d+([.,]\d+)?|\d{1,3}([.,]\d{3})+([.,]\d+)?)$/.test(fixed)) return ["number", null];  // fixed number
    return fixed ? ["choice", [fixed]] : ["text", null];
  });
  if (kinds.length && kinds.every(([k]) => k === "image")) return ["image", null];  // two photos from different branches
  if (kinds.length && kinds.every(([k]) => k === "number")) return ["number", null];
  if (kinds.length && kinds.every(([k, v]) => (k === "choice" || k === "bool") && v)) {
    const union = [];
    for (const [, v] of kinds) for (const x of v) if (!union.includes(x)) union.push(x);
    return [union.every((x) => x === "sì" || x === "no") ? "bool" : "choice", union];
  }
  return ["text", null];
}
NODE_KIND.merge = t("Merge");
TOOLS.merge = {
  label: t("Merge"), desc: t("brings the branches together or joins several values (text, JSON)"), title: portName("unisci"), prefix: "u",
  create: () => ({ title: "", mode: "first", inputs: [], template: "", values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    node.mode ||= "first";
    node.inputs ||= [];
    node.values ||= {};
    const cfg = el("div", "hcfg");
    const mode = toolField("select", {}, "mode", t("How to merge"));
    for (const [v, text] of MERGE_MODES) mode.add(new Option(text, v));
    mode.value = node.mode;
    mode.addEventListener("change", () => { node.mode = mode.value; renderFlow(); });
    cfg.append(toolTitle(node, t("name of the block, e.g. outcome")), mode);
    if (node.mode === "text") {
      const text = toolField("textarea", { rows: 3, value: node.template || "",
                                           placeholder: t("{{customer}} ({{plan}}): department {{department}}") },
                             "template", t("Text to compose, with the {{variables}}"));
      text.addEventListener("change", () => editHttp(node, () => { node.template = text.value; }));
      cfg.append(text);
    }
    cfg.append(el("p", "enc", MERGE_HELP[node.mode]));
    body.append(cfg, gateInfo(node));
    if (node.mode === "text") inputRows(node, mergeInputs(node), body);
    else renderInputList(node, body);
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: (node) => node.mode === "text" ? [["testo", t("text")]] : node.mode === "json" ? [["json", "JSON"]]  // it: stored names
    : [["valore", KIND_TEXT[mergeCommon(node)[0]] || t("text")], ["da", t("input##section")]],  // it: stored names
  kind: (node, output) => node.mode === "first" && output === "valore" ? mergeCommon(node)[0] : output === "da" ? "choice" : "text",  // it: stored names
  values(node, output) {
    if (node.mode !== "first") return null;
    if (output === "da") return (node.inputs || []).map((n) => [n, t("the value arrived from the input {name}", { name: n })]);
    const [, list] = mergeCommon(node);
    return list ? list.map((v) => [v, ""]) : null;
  },
  shape: (node) => JSON.stringify([node.title, node.mode, mergeInputs(node)]),
  cell(output, value) {
    return output === "valore" || output === "da" ? short(cellValue(this, output, value), 18)  // it: stored names
      : t("“{text}”", { text: short(String(value ?? "").replace(/\s+/g, " "), 14) });
  },
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push({ valore: t("the first input that arrived from a block that ran, in the order of the inputs"),
                      da: t("the name of the input the value arrived from"), testo: t("the text composed with the inputs"),
                      json: t("the JSON object with one key per input") }[output] || t("output that is no longer in the block"));
    card.values = this.values(node, output);
    const last = toolLast(node, output);
    if (last != null) card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    if (input === NEW_INPUT) return newInputTip(node, card);
    const src = sourceOf(node.id, input);
    card.title = node.mode === "text" ? `{{${input}}}` : t("input {name}", { name: input });
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source} ({kind}).",
                               { source: sourceName(src), kind: KIND_TEXT[outputKind(src.from, src.output)] || t("text") }),
                             t("If that block is skipped, Merge runs all the same with the other inputs."));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: fixed value “{value}”, always available.",
                                                                          { value: short(node.values[input], 80) }));
    else card.lines.push(t("It receives no value: connect an output or write a fixed value."));
    const last = arrivedValue(node, input);
    if (last != null) card.now = t("Last run: “{value}”", { value: short(last, 160) });
  },
  longOutputs: ["testo", "json"],  // it: stored names
  imageInputs: (node) => (node.mode === "first" ? node.inputs || [] : []),  // brings together two branches that give a photo  // long texts: no counts, shortened in the CSV in memory
  branches: false,
};
