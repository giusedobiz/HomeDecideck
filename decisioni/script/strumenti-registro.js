// ---------- tool blocks from the registry (like the package strumenti/ of the program on the PC): one file per block,
// strumento-*.js, which registers itself in TOOLS. The canvas draws them, connects them and shows their outputs and cards
// only through TOOLS[type]. Every block has:
//   label, desc            in the palette
//   title, prefix          default title (as in the program, shown in the page's language) and letter of the ids (u1, s1...)
//   create()               fields of a new block
//   render(node, box, body)
//   outputs(node)          [[output, kind in words]]
//   kind(node, output)     kind for the check and the cards (text, number, bool, choice, gate...)
//   values(node, output)   [[value, description]] or null if free
//     fixedValues            outputs with words of the program (sale, completato...), shown in the page's language
//   shape(node)            changes when different inputs or outputs are needed (it is drawn again)
//   cell(output, value)    short text on the row after a run
//   tipOutput / tipInput(node, name, card)   cards shown when the mouse passes over
//   branches               true if the outputs are branches to take to activate (Switch)
// Optional:
//   hidden()               true: not offered in the palette (e.g. Forecast without Timestral allowed)
//   imageInputs            inputs that accept an image wire (e.g. "immagine" of Depth), or a function of the node
//   usaFotoEsecuzione      without a wire it uses the photo uploaded in Run (Depth, Brain activity)
//   longOutputs            long outputs (text, HTML, screenshot of the Browser): no counts in the routing,
//                          shortened in the rows of the CSV kept in memory (whole only in the last one, the one on the canvas)
//   paint(box, ev)         drawn again after a done event or a try (e.g. the thumbnail of the screenshot); ev null cleans up
//   vars(node), tryBusy, tryText(res)   to try the block alone (tryBlock): inputs, waiting message, summary
const TOOLS = {};

// ---------- what a person reads: the names of the built-in blocks and some of their values are stored in Italian and shown in
// the page's language (outputName, inputName, sourceName and valueName in flussi-stato.js)
const OUT_WORDS = { text: t("text"), number: t("number"), image: t("image"), choice: t("choice"), yesno: t("yes/no"), bool: t("yes/no") };
const outWord = (kind) => OUT_WORDS[kind] ?? kind;  // the word next to an output, from the kind in the table of its block
const cellValue = (tool, output, value) => (tool.fixedValues?.includes(output) || value === "sì" ? portName(value) : value);
function arrivedValue(node, input) {  // what arrived on an input in the last run, null if nothing did
  const value = flowLastRun[node.id]?.variables?.[input], src = sourceOf(node.id, input);
  return value != null && src ? valueName(src.from, src.output, value) : value;
}
// blocks that depend on the PC (Forecast: Timestral allowed and installed), from /lmsnet/strumenti; a block with hidden()
// true does not appear in the palette (the ones already on the canvas stay, and the check says why they do not run)
let strumentiStato = {};
async function refreshStrumenti() {
  try {
    strumentiStato = await e2eJson("GET", "/lmsnet/strumenti");
  } catch {
    strumentiStato = {};  // earlier version of the program: no blocks of the PC
  }
  return strumentiStato;
}
const NEW_INPUT = "@ingresso";  // it: name of a dot
const INPUT_NAME_RE = /^[A-Za-z_][A-Za-z0-9_]*$/;
const isBranchSource = (n) => n?.type === "condition" || Boolean(TOOLS[n?.type]?.branches);
function branchOf(res) {
  // branch taken by a condition (vero/falso) or by Switch
  if (!res) return null;
  if ("branch" in res) return res.branch;
  return "result" in res ? (res.result ? "vero" : "falso") : null;
}
function toolField(tag, props, focus, label) {
  const f = Object.assign(el(tag), props, { spellcheck: false });
  f.dataset.focus = focus;
  f.setAttribute("aria-label", label);
  return f;
}
function toolTitle(node, placeholder) {
  const title = toolField("input", { value: node.title || "", placeholder }, "title", t("Name of the block, used in the columns of the CSV"));
  title.addEventListener("change", () => { node.title = title.value.trim().replace(/[^A-Za-z0-9_-]+/g, "_").slice(0, 40); renderFlowSoon(); });
  return title;
}
function toolCheckbox(node, key, focus, text) {
  const label = el("label", "think");
  const box = toolField("input", { type: "checkbox", checked: Boolean(node[key]) }, focus, text);
  box.addEventListener("change", () => { node[key] = box.checked; scheduleFlowCheck(); });
  label.append(box, document.createTextNode(` ${text}`));
  return label;
}

// the inputs of a block that accept an image: imageInputs is a list or a function of the node (Merge)
function imageInputsOf(node) {
  const ii = TOOLS[node?.type]?.imageInputs;
  return (typeof ii === "function" ? ii(node) : ii) || [];
}
// the blocks with fixed image inputs, for the messages: "Depth.image, Brain activity.file"
function ingressiImmagine() {
  return Object.values(TOOLS).flatMap((tool) => (Array.isArray(tool.imageInputs) ? tool.imageInputs : []).map((i) => `${tool.label}.${portName(i)}`))
    .join(", ");
}

// card of the "new input" dot, the same for all the blocks with a list of inputs
function newInputTip(node, card) {
  card.title = t("new input");
  card.sub = t("of {block}", { block: nodeLabel(node) });
  card.lines.push(t("Pull a wire here from an output: it becomes an input with the same name. With + new input you add " +
                    "an empty one."));
}

// list of inputs (Merge, Calculate): name, wire or fixed value, ×; a wire on "new input" creates one
function uniqueInput(node, base) {
  const name = String(base || "valore").replace(/[^A-Za-z0-9_]+/g, "_").replace(/^(?=\d)/, "_").slice(0, 40) || "valore";  // it: stored name
  let found = name;
  const fissi = TOOLS[node.type]?.fixedInputs || [];  // e.g. "serie" of Forecast: it does not become a covariate
  for (let i = 2; node.inputs.includes(found) || fissi.includes(found); i++) found = `${name}${i}`;
  return found;
}
function addToolInput(node) {
  node.inputs.push(uniqueInput(node, portName("valore")));  // it: stored name
  renderFlow();
  const f = $("board").querySelector(`.fnode[data-id="${node.id}"] [data-focus="in.${node.inputs.length - 1}"]`);
  f?.focus({ preventScroll: true });
  f?.select();
}
function renameToolInput(node, i, name) {
  const old = node.inputs[i];
  if (name === old) return;
  if (!INPUT_NAME_RE.test(name) || node.inputs.includes(name)) {
    setStatus(t("Name of the input: letters, numbers and _, without spaces and without a number at the start, different " +
                "from the others."), true);
    return renderFlowSoon();
  }
  node.inputs[i] = name;
  for (const l of flowDraft.links) if (l.to === node.id && l.input === old) l.input = name;
  if (old in node.values) { node.values[name] = node.values[old]; delete node.values[old]; }
  renderFlowSoon();
}
function removeToolInput(node, i) {
  const name = node.inputs.splice(i, 1)[0];
  flowDraft.links = flowDraft.links.filter((l) => !(l.to === node.id && l.input === name));
  delete node.values[name];
  flowSel = null;
  renderFlow();
}
function renderInputList(node, body) {
  node.inputs ||= [];
  node.values ||= {};
  body.append(el("p", "fnode-section", t("inputs")));
  node.inputs.forEach((name, i) => {
    const row = el("div", "prow ocol");
    Object.assign(row.dataset, { tip: "in", node: node.id, name });
    const field = toolField("input", { value: name, className: "field" }, `in.${i}`, t("Name of the input {name}", { name }));
    field.addEventListener("change", () => renameToolInput(node, i, field.value.trim()));
    row.append(port(node.id, "in", name), field);
    const src = sourceOf(node.id, name);
    if (src) row.append(el("span", "via", sourceName(src)));
    else {
      const fixed = toolField("input", { value: node.values[name] ?? "", className: "fixed",
        placeholder: flowDraft.inputs.includes(name) ? t("= input.{field}", { field: name }) : t("fixed value") }, `val.${i}`,
        t("Fixed value for {name}", { name }));
      fixed.addEventListener("input", () => { node.values = { ...node.values, [name]: fixed.value }; scheduleFlowCheck(); });
      row.append(fixed);
    }
    const x = el("button", "quiet", "×");
    x.type = "button";
    x.setAttribute("aria-label", t("Remove the input {name}", { name }));
    x.addEventListener("click", () => removeToolInput(node, i));
    row.append(x);
    body.append(row);
  });
  const add = el("div", "prow newcol");
  Object.assign(add.dataset, { tip: "in", node: node.id, name: NEW_INPUT });
  const button = el("button", "quiet", t("+ new input"));
  button.type = "button";
  button.addEventListener("click", () => addToolInput(node));
  add.append(port(node.id, "in", NEW_INPUT, "newcol"), button, el("span", "via", t("or pull a wire here")));
  body.append(add);
}
// a text input with a wire, a fixed text or the input field with the same name (Transform text, like Read the response)
function renderTextInput(node, body, name) {
  node.values ||= {};
  body.append(el("p", "fnode-section", t("input##section")));
  const row = el("div", "prow");
  Object.assign(row.dataset, { tip: "in", node: node.id, name });
  row.append(port(node.id, "in", name), el("span", "name", inputName(node, name)));
  const src = sourceOf(node.id, name);
  if (src) row.append(el("span", "via", sourceName(src)));
  else {
    const fixed = toolField("input", { value: node.values[name] ?? "", className: "fixed",
      placeholder: flowDraft.inputs.includes(name) ? t("= input.{field}", { field: name }) : t("fixed text") },
      `fixed.${name}`, t("Fixed text for {input}, if none arrives from a wire", { input: inputName(node, name) }));
    fixed.addEventListener("input", () => { node.values = { ...node.values, [name]: fixed.value }; scheduleFlowCheck(); });
    row.append(fixed);
  }
  body.append(row);
}
// the valore input of Switch (like the one of a condition: it needs a wire)
function renderValueInput(node, body) {
  const row = el("div", "prow");
  Object.assign(row.dataset, { tip: "in", node: node.id, name: "valore" });  // it: input name
  const src = sourceOf(node.id, "valore");  // it: input name
  row.append(port(node.id, "in", "valore"), el("span", "", src ? sourceName(src) : t("connect the output to sort here")));  // it: input name
  body.append(row);
}
// kind of an output as it arrives at a text input: a yes/no answer becomes sì/no, a level its name
function wireKind(nodeId, output) {
  const kind = outputKind(nodeId, output);
  return kind === "predicate" ? "bool" : kind === "score" ? "choice" : kind;
}
function toolLast(node, output) {
  const ev = flowLastRun[node.id];
  if (!ev || ev.status !== "done" || !ev.outputs || !(output in ev.outputs)) return null;
  return short(valueName(node.id, output, ev.outputs[output]), 160);
}
