// ---------- Transform text block (like strumenti/trasforma.py): one operation on the text that arrives on testo
const TRANSFORM_OPS = [["extract", t("extract (regular expression)")], ["replace", t("replace")], ["upper", t("UPPER CASE")],
                       ["lower", t("lower case")], ["title", t("Title Case")], ["clean", t("clean spaces and new lines")],
                       ["truncate", t("cut to N characters")], ["map", t("conversion table")]];
const TRANSFORM_FOUND = {
  extract: [t("the expression found something"), t("no match: empty text")],
  replace: [t("at least one replacement"), t("nothing to replace: same text")],
  map: [t("the value is in the table"), t("it is not there: empty or the original text")],
};
NODE_KIND.transform = t("Transform");
TOOLS.transform = {
  label: t("Transform text"), desc: t("extract, replace, upper case, clean, cut or convert with a table"), title: portName("trasforma"), prefix: "t",
  create: () => ({ title: "", op: "extract", pattern: "", regex: false, ignore_case: false, replacement: "", length: 200,
                   table: [], fallback: "empty", values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    node.op ||= "extract";
    node.table ||= [];
    node.values ||= {};
    const cfg = el("div", "hcfg");
    const op = toolField("select", {}, "op", t("Operation"));
    for (const [v, text] of TRANSFORM_OPS) op.add(new Option(text, v));
    op.value = node.op;
    op.addEventListener("change", () => { node.op = op.value; renderFlow(); });
    cfg.append(toolTitle(node, t("name of the block, e.g. order")), op);
    const text = (key, placeholder, label) => {
      const f = toolField("input", { value: node[key] ?? "", placeholder }, key, label);
      f.addEventListener("change", () => editHttp(node, () => { node[key] = f.value; }));
      return f;
    };
    if (node.op === "extract") {
      cfg.append(text("pattern", t("e.g. [A-Z]-\\d{4} or order (\\d+)"), t("Regular expression to look for")),
                 el("p", "enc", t("The piece found comes out; with a group in parentheses only the group comes out.")),
                 toolCheckbox(node, "ignore_case", "ignore_case", t("ignore upper and lower case")));
    } else if (node.op === "replace") {
      cfg.append(text("pattern", t("what to look for"), t("Text to look for")), text("replacement", t("what to replace it with"), t("Replacement")),
                 toolCheckbox(node, "regex", "regex", t("regular expression (in the replacement \\1 is the first group)")),
                 toolCheckbox(node, "ignore_case", "ignore_case", t("ignore upper and lower case")));
    } else if (node.op === "truncate") {
      const len = toolField("input", { type: "number", min: 1, max: 1048576, step: 1, value: node.length ?? 200 }, "length", t("Characters to keep"));
      len.addEventListener("change", () => { node.length = Math.max(1, Math.min(1048576, Math.round(Number(len.value) || 200))); scheduleFlowCheck(); });
      const label = el("label", "num", t("characters to keep"));
      label.append(len);
      cfg.append(label);
    } else if (node.op === "map") {
      const fallback = toolField("select", {}, "fallback", t("If the value is not in the table"));
      for (const [v, text] of [["empty", t("otherwise: empty")], ["original", t("otherwise: the text as it is")]]) fallback.add(new Option(text, v));
      fallback.value = node.fallback || "empty";
      fallback.addEventListener("change", () => { node.fallback = fallback.value; scheduleFlowCheck(); });
      cfg.append(el("p", "enc", t("Value → result (upper case and spaces at the ends do not matter), e.g. billing → desk 3.")),
                 kvEditor(node, "table", t("value"), t("result")), fallback);
    }
    body.append(cfg, gateInfo(node));
    renderTextInput(node, body, "testo");  // it: stored name
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => [["testo", t("text")], ["trovato", t("yes/no")]],  // it: stored name
  kind: (node, output) => output === "trovato" ? "bool" : "text",  // it: stored name
  values(node, output) {
    if (output !== "trovato") return null;  // it: stored name
    const [yes, no] = TRANSFORM_FOUND[node.op] || [t("the text has changed"), t("the text has stayed the same")];
    return [["sì", yes], ["no", no]];
  },
  shape: (node) => JSON.stringify([node.title, node.op]),
  cell(output, value) {
    return output === "testo" ? t("“{text}”", { text: short(String(value ?? "").replace(/\s+/g, " "), 14) })  // it: stored name
      : String(cellValue(this, output, value) ?? "");
  },
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] });
    card.lines.push(output === "testo" ? t("the result of “{operation}”", { operation: TRANSFORM_OPS.find(([v]) => v === node.op)?.[1] || node.op })  // it: stored name
                                       : t("yes or no: a condition can check it"));
    card.values = this.values(node, output);
    const last = toolLast(node, output);
    if (last != null) card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    const src = sourceOf(node.id, input);
    card.title = t("text to transform");
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source} ({kind}).",
                               { source: sourceName(src), kind: KIND_TEXT[outputKind(src.from, src.output)] || t("text") }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: it transforms the fixed text “{text}”.",
                                                                          { text: short(node.values[input], 80) }));
    else if (flowDraft.inputs.includes(input)) card.lines.push(t("No wire: it takes the field {field} of the Input.", { field: input }));
    else card.lines.push(t("It receives no text: connect an output or write a fixed text."));
    const last = arrivedValue(node, input);
    if (last != null) card.now = t("Last run: “{value}”", { value: short(last, 160) });
  },
  longOutputs: ["testo"],  // it: stored name
  branches: false,
};
