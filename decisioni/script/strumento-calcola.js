// ---------- Calculate block (like strumenti/calcola.py): a formula with the names of the inputs, checked on the PC
NODE_KIND.calc = t("Calculate");
TOOLS.calc = {
  label: t("Calculate"), desc: t("a formula with the outputs: + - * / %, min, max, media (average), somma (sum), " +
                                 "arrotonda (round)"), title: portName("calcola"), prefix: "k",
  create: () => ({ title: "", formula: "", inputs: [], values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    node.inputs ||= [];
    node.values ||= {};
    const cfg = el("div", "hcfg");
    const formula = toolField("input", { value: node.formula || "", placeholder: t("urgency * 2 + refund") }, "formula", t("Formula"));
    formula.classList.add("formula");
    formula.addEventListener("change", () => editHttp(node, () => { node.formula = formula.value; }));
    cfg.append(toolTitle(node, t("name of the block, e.g. priority")), formula,
               el("p", "enc", t("Use the names of the inputs, + - * / %, parentheses and min max media (average) somma " +
                                "(sum) arrotonda(x, digits) (round) abs. A yes/no answer counts as its probability " +
                                "(0-1), a level as its position (0 the lowest), yes/no as 1 or 0, 3,5 as 3.5.")));
    body.append(cfg, gateInfo(node));
    renderInputList(node, body);
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => [["risultato", t("number")]],
  kind: () => "number",
  values: () => null,
  shape: (node) => JSON.stringify([node.title, node.inputs]),
  cell: (output, value) => short(value, 18),
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, number", { block: nodeLabel(node) });
    card.lines.push(node.formula?.trim() ? t("result = {formula}", { formula: node.formula.trim() }) : t("write the formula in the block"));
    card.after.push(TRAVEL.number);
    const last = toolLast(node, output);
    if (last != null) card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    if (input === NEW_INPUT) return newInputTip(node, card);
    const src = sourceOf(node.id, input), kind = src && outputKind(src.from, src.output);
    card.title = t("input {name}", { name: input });
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source} ({kind}).", { source: sourceName(src), kind: KIND_TEXT[kind] || t("text") }),
      { predicate: t("In the formula the probability counts, from 0 to 1."), score: t("In the formula the position of the level counts: " +
                                                                                      "0 is the lowest."),
        bool: t("In the formula it counts as 1 (yes) or 0 (no)."), choice: t("A choice is not a number: the check points it out."),
        number: t("In the formula the number counts."), text: t("It must contain a number, also with a comma (3,5).") }[kind] || "");
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: fixed value “{value}”.",
                                                                          { value: short(node.values[input], 80) }));
    else card.lines.push(t("It receives no value: connect an output or write a fixed value."));
    const last = arrivedValue(node, input);
    if (last != null) card.now = t("Last run: “{value}”", { value: short(last, 160) });
  },
  branches: false,
};
