// ---------- Loop block (like strumenti/loop.py): repeats a saved flow round after round until the terminator stops it (JSON
// signal or yes/no/threshold decision), with a mandatory maximum of rounds. In every round the body also receives
// "precedente" (output of the round before) and "giro" (1, 2, 3...).
NODE_KIND.loop = "Loop";
const LOOP_OUT = {
  dato: ["text", t("the data that came out when the Loop stopped (the data field of the JSON, or the output of the body)")],
  ultimo: ["text", t("the output of the last round, even if the Loop did not stop by itself")],
  esito: ["choice", t("completed, max_reached (no rounds left), error or cancelled")],
  completato: ["yesno", t("yes if the terminator stopped the Loop before the maximum")],
  giri: ["number", t("how many rounds were run")],
  cartella: ["text", t("the folder tmp/<loop_id> on the PC with the data of every round")],
};
function loopDefaults(node) {
  node.inputs ||= []; node.values ||= {};
  node.body_flow ??= ""; node.body_output ??= ""; node.gate_output ??= "";
  node.max_giri ??= 10; node.terminatore ||= "json";
  node.campo ??= "status"; node.atteso ??= "ok"; node.campo_dati ??= "data";
  node.campo_decisione ??= ""; node.modo ||= "sino"; node.soglia ??= 0.5; node.errori ||= "ferma";  // it: stored names
}
const LOOP_AIUTO = [
  t("It runs the chosen flow round after round, for example Browser → LLM until the page shows the result."),
  t("In every round the flow receives the inputs of this block plus “giro” (the round: 1, 2, 3...) and “precedente” (the " +
    "output of the round before): declare them among its input fields to use them in the {{variables}}."),
  t("It stops when the JSON that comes out has the field with the chosen value (e.g. {\"status\": \"ok\", \"data\": " +
    "...}: data comes out of the Loop), or when a decision says yes; in any case, at most after the rounds you wrote. " +
    "Stop or closing the page stops it at the next round. Every round stays saved on the PC in tmp/ for 7 days."),
];
TOOLS.loop = {
  label: t("Loop (repeat a flow)"),
  desc: t("runs a saved flow again until a JSON {status: ok, data} or a yes/no decision stops it (a maximum is mandatory)"),
  title: portName("loop"), prefix: "l",
  create: () => ({ title: "", inputs: [], values: {}, body_flow: "", body_output: "", gate_output: "", max_giri: 10,
                   terminatore: "json", campo: "status", atteso: "ok", campo_dati: "data", campo_decisione: "",
                   modo: "sino", soglia: 0.5, errori: "ferma" }),  // it: stored names
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    loopDefaults(node);
    const cfg = el("div", "hcfg");
    const fine = node.terminatore === "json"
      ? griglia(campo(t("Field"), campoTesto(node, "campo", t("Field of the JSON signal"), "status"), t("in the output JSON")),
                campo(t("Value that stops it"), campoTesto(node, "atteso", t("Expected value of the field"), "ok")),
                campo(t("Field that comes out"), campoTesto(node, "campo_dati", t("Data field that comes out"), "data"), t("the data of the Loop")))
      : griglia(campo(t("Decision"), campoScelta(node, "modo", t("Kind of decision"), [["sino", t("yes/no")], ["soglia", t("threshold")]])),
                node.modo === "soglia" ? campo(t("Threshold"), campoNumero(node, "soglia", t("Value to reach"), -1e9, 1e9, 0.5, "any")) : null,
                campo(t("Output that decides"), campoUscita(node, "gate_output", t("Output of the decision"), t("e.g. m1.ready")),
                      t("empty: flow output")));
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               griglia(campo(t("Output of the flow"), campoUscita(node, "body_output", t("Output of the body flow"), t("e.g. g1.text")),
                             t("empty: the first one of the last block")),
                       campo(t("If a round fails"), campoScelta(node, "errori", t("What to do if a round ends with an error"),  // it: stored names
                                                               [["ferma", t("stop")], ["continua", t("go on")]]))));  // it: stored names
    cfg.append(toolTitle(node, t("name of the block, e.g. repeat")),
               el("p", "lead", t("Repeats a flow until the result arrives.")),
               campo(t("Flow to repeat"), sceltaFlusso(node, "body_flow", t("Which flow to repeat"), t("choose a saved flow")),
                     t("it also receives “giro” and “precedente”")),
               griglia(campo(t("Rounds at most"), campoNumero(node, "max_giri", t("Maximum number of rounds (mandatory)"), 1, 1000, 10)),
                       campo(t("It stops when"), campoScelta(node, "terminatore", t("How the Loop stops"),
                                                            [["json", t("JSON says ok")], ["decisione", t("decision is yes")]]))),
               fine, spiega(t("How it works"), ...LOOP_AIUTO), adv);
    body.append(cfg, gateInfo(node));
    renderInputList(node, body);
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(LOOP_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => output === "giri" ? "number" : output === "completato" ? "bool" : output === "esito" ? "choice" : "text",
  values: (node, output) => output === "completato" ? [["sì", t("the terminator stopped the Loop")], ["no", t("no rounds left, error or cancelled")]]
    : output === "esito" ? ["completato", "max_reached", "errore", "cancellato"].map((v) => [v, ""]) : null,  // it: stored names
  fixedValues: ["esito"],
  shape: (node) => JSON.stringify([node.title, node.inputs, node.terminatore, node.modo]),
  cell(output, value) { return short(cellValue(this, output, value), 18); },
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push(LOOP_OUT[output]?.[1] || t("output that is no longer in the block"));
    card.values = this.values(node, output);
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null) card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    if (input === NEW_INPUT) return newInputTip(node, card);
    const src = sourceOf(node.id, input);
    card.title = t("input {name}", { name: input }); card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source} and passes it to the body in every round.", { source: sourceName(src) }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: fixed value “{value}”.",
                                                                          { value: short(node.values[input], 80) }));
    else card.lines.push(t("It receives no value: connect an output or write a fixed value."));
    if (input === "precedente" || input === "giro") card.after.push(t("“{input}” is a feedback variable: the body gets " +
                                                                      "the value of the round, not this input.", { input }));
    const last = arrivedValue(node, input);
    if (last != null) card.now = t("Last run: “{value}”", { value: short(last, 160) });
  },
  branches: false,
};
