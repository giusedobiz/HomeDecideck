// ---------- Switch block (like strumenti/smista.py): one branch for every value that arrives on valore, plus altro. The
// cases fill in by themselves when a choice, a yes/no or a level is connected; they can also be written by hand.
function switchCases(node) {
  if (node.cases?.length) return node.cases;
  const src = sourceOf(node.id, "valore");  // it: input name
  return switchOptions(src && possibleValues(src.from, src.output));
}
// a branch as it is shown: sì/no and the values of the program in the page's language, the other cases as they are written
function caseName(node, value) {
  const src = sourceOf(node.id, "valore");  // it: input name
  return value === "altro" ? portName(value) : src ? valueName(src.from, src.output, value) : value;
}
// what a person types for a branch: the shown word of a value of the source is that value
function typedCase(node, typed) {
  const src = sourceOf(node.id, "valore"), same = (v) => caseName(node, v).toLowerCase() === typed.toLowerCase();  // it: input name
  return (src && possibleValues(src.from, src.output)?.find((v) => v !== caseName(node, v) && same(v))) || typed;
}
// options of the source as branches: an option altro already goes to the altro branch (as in strumenti/smista.py)
const switchOptions = (values) => (values || []).filter((v) => String(v).trim().toLowerCase() !== "altro");
function renameSwitchCase(node, i, name) {
  const old = node.cases[i];
  if (!name || name === old) return renderFlowSoon();
  if (node.cases.some((c, j) => j !== i && c.trim().toLowerCase() === name.toLowerCase()) || name.toLowerCase() === "altro") {
    setStatus(name.toLowerCase() === "altro" ? t("other is already the branch for all the other values.") : t("The value “{value}” is already there.", { value: name }), true);
    return renderFlowSoon();
  }
  node.cases[i] = name;
  for (const l of flowDraft.links) if (l.from === node.id && l.output === old) l.output = name;  // the wires follow the branch
  renderFlowSoon();
}
function removeSwitchCase(node, i) {
  const name = node.cases.splice(i, 1)[0];
  flowDraft.links = flowDraft.links.filter((l) => !(l.from === node.id && l.output === name));
  flowSel = null;
  renderFlow();
}
function switchText(node, output) {
  const src = sourceOf(node.id, "valore");  // it: input name
  const what = src ? outputName(flowNode(src.from), src.output) : t("the value");
  return output === "altro" ? t("{what} is none of the values of the branches", { what })
                            : t("{what} is {value}", { what, value: caseName(node, output) });
}
NODE_KIND.switch = t("Switch");
TOOLS.switch = {
  label: t("Switch"), desc: t("one branch for every value (choice, yes/no, level or written values), plus other"),
  title: portName("smista"), prefix: "s",
  create: () => ({ title: "", cases: [] }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    node.cases ||= [];
    const cfg = el("div", "hcfg");
    cfg.append(toolTitle(node, t("name of the block, e.g. department")),
               el("p", "enc", t("Every value is a branch: take it to the activate dot of the blocks to run in that case. " +
                                "Upper and lower case and spaces do not matter; other is for everything else.")));
    body.append(cfg, gateInfo(node));
    renderValueInput(node, body);
    body.append(el("p", "fnode-section", t("branches")));
    const auto = !node.cases.length;
    switchCases(node).forEach((value, i) => {
      const row = el("div", "prow out");
      Object.assign(row.dataset, { output: value, tip: "out", node: node.id, name: value });
      if (auto) row.append(el("span", "res"), el("span", "", `${caseName(node, value)} `), el("span", "fnode-section", t("branch")));
      else {
        const field = toolField("input", { value: caseName(node, value), className: "field" }, `case.${i}`,
                                t("Value of the branch {value}", { value: caseName(node, value) }));
        field.addEventListener("change", () => renameSwitchCase(node, i, typedCase(node, field.value.trim())));
        const x = el("button", "quiet", "×");
        x.type = "button";
        x.setAttribute("aria-label", t("Remove the branch {value}", { value: caseName(node, value) }));
        x.addEventListener("click", () => removeSwitchCase(node, i));
        row.append(el("span", "res"), field, x);
      }
      row.append(port(node.id, "out", value));
      body.append(row);
    });
    const other = el("div", "prow out");
    Object.assign(other.dataset, { output: "altro", tip: "out", node: node.id, name: "altro" });
    other.append(el("span", "res"), el("span", "", `${portName("altro")} `),
                 el("span", "fnode-section", t("anything else##branch")), port(node.id, "out", "altro"));
    body.append(other);
    const add = el("button", "quiet", t("+ add a value"));
    add.type = "button";
    add.addEventListener("click", () => {
      if (!node.cases.length) node.cases = [...switchCases(node)];  // from automatic to written: it starts from the options
      const base = portName("valore");  // it: input name
      let name = base;
      for (let i = 2; node.cases.includes(name); i++) name = `${base}${i}`;
      node.cases.push(name);
      renderFlow();
      $("board").querySelector(`.fnode[data-id="${node.id}"] [data-focus="case.${node.cases.length - 1}"]`)?.select();
    });
    body.append(add);
  },
  outputs: (node) => [...switchCases(node).map((c) => [c, t("branch")]), ["altro", t("branch")]],
  kind: () => "gate",
  values: () => null,
  shape: (node) => JSON.stringify([node.title, switchCases(node)]),
  cell: () => "",
  tipOutput(node, output, card) {
    card.title = t("branch {name}", { name: caseName(node, output) });
    card.sub = t("taken when {when}", { when: switchText(node, output) });
    card.lines.push(t("Connect it to the activate dot of a block: that block runs only on this branch. To bring the " +
                      "branches together use Merge."));
    const ev = flowLastRun[node.id];
    if (ev?.status === "done") card.now = t("Last run: {outcome} (it was “{value}”)",
                                            { outcome: ev.branch === output ? t("taken") : t("not taken"),
                                              value: short(caseName(node, ev.value), 60) });
  },
  tipInput(node, input, card) {
    const src = sourceOf(node.id, "valore");  // it: input name
    card.title = t("value to sort");
    card.sub = src ? `${sourceName(src)}, ${KIND_TEXT[outputKind(src.from, src.output)] || t("text")}` : t("not connected");
    card.lines.push(src ? t("With a choice, a yes/no or a level the branches are its options; with a free text you write " +
                            "the values.")
                        : t("Connect the output to sort here: an answer of a module, a field that was read, a " +
                            "transformed text."));
    card.values = src && valuesOf(src.from, src.output);
    const ev = flowLastRun[node.id];
    if (ev?.status === "done") card.now = t("Last run: it was “{value}”, branch {branch}",
                                            { value: short(caseName(node, ev.value), 60), branch: caseName(node, ev.branch) });
  },
  outputName: caseName,
  branches: true,
  branchText: (node, output) => switchText(node, output),  // "department is billing"
  onConnect(node, input, from, output) {  // the branches from the options of the source, if there are none yet
    if (input === "valore" && !node.cases?.length) node.cases = switchOptions(possibleValues(from, output));  // it: input name
  },
};
