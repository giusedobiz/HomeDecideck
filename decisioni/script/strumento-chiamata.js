// ---------- Call block (like strumenti/chiamata.py): a voice conversation in real time with a flow, like a phone call. In
// Run (Microphone section) "Call": every pause closes your turn, the chosen flow replies, the page reads the reply aloud and
// listens again, until Hang up. Same model as the Speech block: in the palette only if speech is allowed on the page and the
// model is there.
NODE_KIND.chiamata = t("Call##block");
const CHIAMATA_OUT = {
  trascrizione: ["text", t("the whole conversation, “You: ...” and “Reply: ...” one per line")],
  turni: ["text", t("the turns as a JSON list of {numero, tu, risposta} (number, you, reply)")],
  n_turni: ["number", t("how many turns you spoke")],
  durata: ["number", t("the seconds of the call")],
  ultima_frase: ["text", t("the last thing you said")],
  ultima_risposta: ["text", t("the last reply of the flow")],
  motivo: ["text", t("why it ended: stopped (Hang up), closing word, silence, maximum length")],
};
const CHIAMATA_AIUTO = [
  t("In Run press “Call” (Microphone section) and talk: when you pause, your turn goes to the flow chosen in “Who " +
    "replies”, the reply is read aloud and the microphone listens again. Like a phone call, in a loop."),
  t("The flow that replies receives “frase” (what you said), “numero” (the turn) and “storia” (the conversation so far): " +
    "put them among its input fields. It can be an LLM, a module with Switch and Transform, an HTTP request..."),
  t("It ends with Hang up, when you say a closing word, after the seconds of silence or at the maximum length. While the " +
    "reply is read the microphone is paused (no echo)."),
  t("The microphone works with the page open in https (tunnel) or on this PC (127.0.0.1); the browser asks for permission."),
];
function chiamataDefaults(node) {
  node.inputs ||= []; node.values ||= {};
  node.pausa_s ??= 1.2; node.silenzio_s ??= 60; node.durata_max ??= 600;
  node.saluto ??= ""; node.parole_fine ??= t("hang up, end the call, close the call");
  node.body_flow ??= ""; node.body_output ??= "";
}
TOOLS.chiamata = {
  label: t("Call (speech in a loop)"),
  desc: t("voice conversation in real time: you talk, a flow replies and the reply is read aloud, in a loop"),
  title: portName("chiamata"), prefix: "ch",
  hidden: () => !strumentiStato.voce?.consentito,
  gpu: true,              // the same Voxtral as the Speech block: it counts in the GPU plan
  usaMicrofono: true,     // the Microphone section of Run, handled by flussi-voce.js, opens in call mode
  chiamata: true,
  create: () => ({ title: "", inputs: [], values: {}, pausa_s: 1.2, silenzio_s: 60, durata_max: 600, saluto: "",
                   parole_fine: t("hang up, end the call, close the call"), body_flow: "", body_output: "" }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    chiamataDefaults(node);
    const cfg = el("div", "hcfg"), stato = strumentiStato.voce;
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               campo(t("Output of the flow"), campoUscita(node, "body_output", t("Output of the flow that replies"), t("e.g. g1.text")),
                     t("empty: the last output of the flow")),
               campo(t("Closing words"), campoTesto(node, "parole_fine", t("Words that close the call"), t("separated by commas")),
                     t("said in a turn, they close the call after the reply")),
               griglia(campo(t("Silence"), campoNumero(node, "silenzio_s", t("Seconds with nobody talking"), 10, 600, 60),
                             t("seconds to hang up")),
                       campo(t("At most"), campoNumero(node, "durata_max", t("Seconds of call at most"), 10, 3600, 600), t("seconds"))));
    cfg.append(toolTitle(node, t("name of the block, e.g. assistant")),
               el("p", "lead", t("You talk, the flow replies aloud, and again: like a phone call.")),
               campo(t("Who replies"), sceltaFlusso(node, "body_flow", t("Flow that replies at every turn"), t("choose a saved flow")),
                     t("receives frase, numero, storia; gives the reply")),
               griglia(campo(t("Pause"), campoNumero(node, "pausa_s", t("Seconds of pause that close your turn"), 0.3, 5, 1.2, 0.1),
                             t("seconds and it replies")),
                       campo(t("Greeting"), campoTesto(node, "saluto", t("First sentence said by the call"), t("e.g. Hi, go ahead")), t("optional"))),
               spiega(t("How it works"), ...CHIAMATA_AIUTO), adv);
    if (stato && !stato.consentito) cfg.append(el("p", "fine bad", stato.motivo || t("Speech is not allowed on the PC.")));
    body.append(cfg, gateInfo(node));
    renderInputList(node, body);
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(CHIAMATA_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => CHIAMATA_OUT[output]?.[0] === "number" ? "number" : "text",
  values: () => null,
  fixedValues: ["motivo"],
  shape: (node) => JSON.stringify([node.title, node.inputs]),
  cell(output, value) { return short(cellValue(this, output, value), 18); },
  longOutputs: ["trascrizione", "turni", "ultima_frase", "ultima_risposta"],  // it: stored names
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push(CHIAMATA_OUT[output]?.[1] || t("output that is no longer in the block"));
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null) card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    if (input === NEW_INPUT) return newInputTip(node, card);
    const src = sourceOf(node.id, input);
    card.title = t("input {name}", { name: input });
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source}.", { source: sourceName(src) }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: “{value}”.", { value: short(node.values[input], 80) }));
    else card.lines.push(t("It receives no value: connect an output or write a fixed value."));
    card.after.push(t("It goes to the flow that replies at every turn."));
  },
  branches: false,
};
