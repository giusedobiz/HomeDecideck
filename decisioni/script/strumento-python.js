// ---------- Python block (like strumenti/python_blocco.py): runs a function of the files of the folder funzioni/ of the PC.
// The page chooses and connects it: the parameters are the inputs, the return gives the outputs (with their types). The code
// is written only on the PC. The list arrives with the state of the tools (strumentiStato.python.funzioni).
NODE_KIND.python = "Python";
const PY_TIPO = { number: "number", bool: "bool", image: "image", json: "text", text: "text", any: "text" };
const PY_TESTO_TIPO = { number: t("number"), bool: t("yes/no"), image: t("image"), json: "JSON", text: t("text"), any: t("any##kind") };
const PY_AIUTO = [
  t("The functions are in the .py files of the folder funzioni next to the program, on the PC: every public function is " +
    "a block. They are written on the PC, or from here with “New function” / “Edit the file” after the password chosen " +
    "on the PC (the PC verifies it; without a chosen password they are written only there)."),
  t("The parameters are the inputs: the ones with a default value are optional. The type in the annotation converts the " +
    "value (number, yes/no, text, JSON, image)."),
  t("The return gives the outputs: a value on “result”, a tuple on risultato_1, risultato_2…, a TypedDict or a dict with " +
    "written keys on one output per field."),
];
function pyFunzioni() { return strumentiStato.python?.funzioni || []; }
function pyFunzione(node) { return pyFunzioni().find((f) => f.nome === node.funzione) || null; }
function pyScelta(node) {
  const f = toolField("select", {}, "funzione", t("Function to run"));
  f.add(new Option(t("choose a function…"), ""));
  const perFile = {};
  for (const fn of pyFunzioni()) (perFile[fn.nome.split(".")[0]] ||= []).push(fn);
  for (const [file, fns] of Object.entries(perFile)) {
    const g = document.createElement("optgroup");
    g.label = `${file}.py`;
    for (const fn of fns) g.append(new Option(fn.nome.split(".")[1], fn.nome));
    f.append(g);
  }
  if (node.funzione && !pyFunzione(node)) f.add(new Option(t("{name} (no longer there)", { name: node.funzione }), node.funzione));
  f.value = node.funzione || "";
  f.addEventListener("change", () => {
    node.funzione = f.value;
    // the wires to parameters the new function does not have stay: the check points them out
    renderFlow();
    scheduleFlowCheck();
  });
  return f;
}
async function pyAggiorna() {
  try { strumentiStato = await e2eJson("GET", "/lmsnet/strumenti"); renderPalette(); renderFlow(); scheduleFlowCheck(); setStatus(t("Python functions read again from the PC.")); }
  catch (e) { setStatus(e.message, true); }
}
TOOLS.python = {
  label: t("Python (function)"),
  desc: t("runs a Python function of yours on the PC: parameters = inputs, return = outputs"),
  title: portName("python"), prefix: "py",
  hidden: () => !strumentiStato.python?.consentito,
  imageInputs: (node) => (pyFunzione(node)?.parametri || []).filter((p) => p.tipo === "image").map((p) => p.nome),
  usaFotoEsecuzione: (node) => (pyFunzione(node)?.parametri || []).some((p) => p.tipo === "image"),
  create: () => ({ title: "", funzione: "", tempo_max: 30, values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    node.values ||= {}; node.tempo_max ??= 30; node.funzione ??= "";
    const cfg = el("div", "hcfg"), fn = pyFunzione(node);
    const aggiorna = el("button", "quiet", t("Refresh"));
    aggiorna.type = "button";
    aggiorna.title = t("Read the functions again from the files of the PC");
    aggiorna.addEventListener("click", pyAggiorna);
    // writing the code from here: only with the password (python-codice.js), which the PC verifies
    const nuovo = el("button", "quiet", t("New function")), modifica = el("button", "quiet", t("Edit the file"));
    nuovo.type = modifica.type = "button";
    nuovo.title = t("Write a file of functions on the PC (the password is needed)");
    modifica.title = t("Change the file of the chosen function (the password is needed)");
    nuovo.addEventListener("click", () => pyEditor("", node));
    modifica.addEventListener("click", () => pyEditor(node.funzione.split(".")[0], node));
    const spenta = strumentiStato.python?.modifica === false;  // there is no password on the PC: it is written only there
    nuovo.hidden = spenta;
    modifica.hidden = spenta || !fn;
    const bottoni = el("div", "py-azioni");
    bottoni.append(aggiorna, nuovo, modifica);
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               campo(t("Time limit"), campoNumero(node, "tempo_max", t("Seconds at most for the function"), 1, 600, 30), t("seconds")));
    cfg.append(toolTitle(node, t("name of the block, e.g. quote")),
               el("p", "lead", t("Runs a Python function of yours on the PC.")),
               campo(t("Function"), pyScelta(node), t("file.name, from the folder funzioni")), bottoni);
    if (spenta) cfg.append(el("p", "fine", t("They cannot be written from here: no password was chosen on the PC. Choose " +
                                             "it in HomeDecideck, Models tab > Allowed on the page, next to Python " +
                                             "functions; then press Refresh.")));
    if (fn?.doc) cfg.append(el("p", "fine", fn.doc));
    cfg.append(spiega(t("How it works"), ...PY_AIUTO), adv);
    for (const errore of strumentiStato.python?.errori || []) cfg.append(el("p", "fine bad", errore));
    if (!strumentiStato.python?.consentito) cfg.append(el("p", "fine bad",
                                                          strumentiStato.python?.motivo || t("Python functions are not allowed on the PC.")));
    else if (node.funzione && !fn) cfg.append(el("p", "fine bad",
                                                 t("The function {name} is no longer in the folder funzioni.",
                                                   { name: node.funzione })));
    body.append(cfg, gateInfo(node));
    if (fn?.parametri.length) {
      body.append(el("p", "fnode-section", t("parameters")));
      for (const p of fn.parametri) {
        renderTextInput(node, body, p.nome);
        const fixed = body.lastElementChild?.querySelector("input.fixed");
        if (fixed && p.facoltativo) fixed.placeholder = t("default {value}", { value: p.predefinito });
        else if (fixed && p.tipo === "image") fixed.placeholder = t("photo of Run");
      }
    }
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: (node) => (pyFunzione(node)?.uscite || [["risultato", "any"]]).map(([n, tipo]) => [n, PY_TESTO_TIPO[tipo] || t("text")]),
  kind: (node, output) => PY_TIPO[(pyFunzione(node)?.uscite || []).find(([n]) => n === output)?.[1]] || "text",
  values: () => null,
  shape: (node) => JSON.stringify([node.title, node.funzione, pyFunzione(node)?.parametri.map((p) => p.nome), pyFunzione(node)?.uscite]),
  cell(output, value) { return typeof value === "string" && value.startsWith("data:image/") ? imageText(value) : short(cellValue(this, output, value), 18); },
  longOutputs: [],
  tipOutput(node, output, card) {
    const tipo = (pyFunzione(node)?.uscite || []).find(([n]) => n === output)?.[1];
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: PY_TESTO_TIPO[tipo] || t("text") });
    card.lines.push(tipo ? t("From the return of {name}.", { name: node.funzione }) : t("output that is no longer in the function"));
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null && this.kind(node, output) !== "image") card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    const p = (pyFunzione(node)?.parametri || []).find((x) => x.nome === input);
    const src = sourceOf(node.id, input);
    card.title = t("parameter {name}", { name: input });
    card.sub = t("of {block}, {kind}{more}", { block: nodeLabel(node), kind: PY_TESTO_TIPO[p?.tipo] || t("any##kind"),
                                               more: p?.facoltativo ? t(", optional (default {value})",
                                                                        { value: p.predefinito }) : "" });
    if (src) card.lines.push(t("Receives {source}.", { source: sourceName(src) }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: “{value}”.", { value: short(node.values[input], 80) }));
    else if (p?.tipo === "image") card.lines.push(t("No wire: it uses the photo uploaded in Run."));
    else if (p?.facoltativo) card.lines.push(t("No wire: the default {value} is used.", { value: p.predefinito }));
    else card.lines.push(t("It receives no value: connect an output or write a fixed value."));
    if (!p) card.lines.push(t("The function no longer has this parameter: remove the wire."));
  },
  branches: false,
};
