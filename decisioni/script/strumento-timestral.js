// ---------- Forecast block (like strumenti/timestral.py): the next values of a series with the Timestral model on the PC,
// without training. In the palette only if the program allows it (Allowed on the page) and the model is there.
NODE_KIND.timestral = t("Forecast");
const TIMESTRAL_OUT = {
  previsione: ["text", t("the forecast step by step (median), as a JSON list: [101.2, 103.5, ...]")],
  basso: ["text", t("the low limit of the band, step by step (JSON list)")],
  alto: ["text", t("the high limit of the band, step by step (JSON list)")],
  prossimo: ["number", t("the first forecast value")],
  finale: ["number", t("the last forecast value (at the end of the horizon)")],
  ultimo: ["number", t("the last value of the series that arrived")],
  variazione: ["number", t("how much it changes, in %, from last to final")],
  tendenza: ["choice", t("up, down or stable (change within the threshold)")],
  prob_sale: ["number", t("probability (0-1) that at the end of the horizon the value is above the last one: for a " +
                          "condition ≥ 0.7")],
  incertezza: ["number", t("width of the band at the end of the horizon, in % of the final value")],
  punti: ["number", t("how many values of the series the model read")],
};
const TIMESTRAL_BANDE = [["80", "80% (10-90)"], ["90", "90% (5-95)"], ["98", "98% (1-99)"]];
const TIMESTRAL_AIUTO = [
  t("The numbers arrive on “series”: 1, 2, 3 or one per line, a CSV (the last column with numbers is read) or a JSON " +
    "(for example the response of an HTTP request: [[time, value], ...] or {\"prices\": [...]}). At least 8 values are " +
    "needed; empty ones are gaps, the model handles them."),
  t("The model is Timestral, on the PC (on the GPU if there is one): the first use loads it in a few seconds, then a " +
    "forecast takes tens of milliseconds. It is not trained: it reads the history and forecasts."),
  t("The covariates are other series that go with the one to forecast (promotions, temperature, volume): one per input, " +
    "with the same steps as the series."),
  t("Logarithmic scale: for series that are always positive and grow by a percentage, like prices."),
];
function timestralDefaults(node) {
  node.inputs ||= []; node.values ||= {};
  node.orizzonte ??= 12; node.banda ||= "80"; node.soglia ??= 1; node.log ??= false; node.contesto ??= 2048; node.campo ??= "";
}
TOOLS.timestral = {
  label: t("Forecast (Timestral)"),
  desc: t("the next values of a series of numbers (sales, consumption, prices, temperatures) with Timestral on the PC"),
  title: portName("previsione"), prefix: "ts",
  hidden: () => !strumentiStato.timestral?.consentito,
  fixedInputs: ["serie"],  // fixed input of the block: a "new input" cannot have this name
  gpu: true,  // a model on the PC: it counts in the GPU plan
  create: () => ({ title: "", orizzonte: 12, banda: "80", soglia: 1, log: false, contesto: 2048, campo: "", inputs: [], values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    timestralDefaults(node);
    const cfg = el("div", "hcfg");
    const stato = strumentiStato.timestral;
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               griglia(campo(t("History##series"), campoNumero(node, "contesto", t("How many values of history at most"), 32, 32768, 2048),
                             t("values, the most recent")),
                       campo(t("JSON field"), campoTesto(node, "campo", t("Field or column to read in a JSON"), t("e.g. close or 4")),
                             t("for lists of objects or rows"))));
    cfg.append(toolTitle(node, t("name of the block, e.g. next_sales")),
               el("p", "lead", t("Forecasts the next values of the series that arrives on “series”.")),
               griglia(campo(t("Steps"), campoNumero(node, "orizzonte", t("How many steps to forecast"), 1, 1024, 12), t("to forecast (1-1024)")),
                       campo(t("Band"), campoScelta(node, "banda", t("Width of the low-high band"), TIMESTRAL_BANDE)),
                       campo(t("Stable within"), campoNumero(node, "soglia", t("Change below which the trend is stable"), 0, 100, 1, "any"),
                             t("% of change"))),
               toolCheckbox(node, "log", "log", t("logarithmic scale (series always positive, like prices)")),
               spiega(t("How it works"), ...TIMESTRAL_AIUTO), adv);
    if (stato && !stato.consentito) cfg.append(el("p", "fine bad", stato.motivo || t("Timestral is not allowed on the PC.")));
    body.append(cfg, gateInfo(node));
    renderTextInput(node, body, "serie");
    const prima = body.childElementCount;
    renderInputList(node, body);
    body.children[prima].textContent = t("covariates (optional)");  // the heading "inputs" of the list
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(TIMESTRAL_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => output === "tendenza" ? "choice" : ["previsione", "basso", "alto"].includes(output) ? "text" : "number",
  values: (node, output) => output === "tendenza"
    ? [["sale", t("change above the threshold")], ["scende", t("change below minus the threshold")], ["stabile", t("within the threshold")]] : null,
  fixedValues: ["tendenza"],
  shape: (node) => JSON.stringify([node.title, node.inputs]),
  cell(output, value) { return short(cellValue(this, output, value), 18); },
  longOutputs: ["previsione", "basso", "alto"],
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push(TIMESTRAL_OUT[output]?.[1] || t("output that is no longer in the block"));
    card.values = this.values(node, output);
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null) card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    if (input === NEW_INPUT) return newInputTip(node, card);
    const src = sourceOf(node.id, input);
    card.title = input === "serie" ? t("series to forecast") : t("covariate {name}", { name: input });
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source} ({kind}).",
                               { source: sourceName(src), kind: KIND_TEXT[outputKind(src.from, src.output)] || t("text") }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: the fixed series “{values}”.",
                                                                          { values: short(node.values[input], 80) }));
    else if (flowDraft.inputs.includes(input)) card.lines.push(t("No wire: it takes the field {field} of the Input.", { field: input }));
    else card.lines.push(t("It receives no series: connect an output with the numbers or write a fixed series."));
    card.after.push(t("Numbers separated by commas, spaces or new lines; a CSV; a JSON (a list or the response of a service)."));
    const last = arrivedValue(node, input);
    if (last != null) card.now = t("Last run: “{value}”", { value: short(last, 160) });
  },
  branches: false,
};
