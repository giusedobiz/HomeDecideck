// ---------- Speech block (like strumenti/voce.py): speech -> text with Voxtral Realtime on the PC, in real time from the
// microphone of this page (Microphone section of Run: "Talk") or from an audio/video file on the audio input. With a body
// flow, every sentence runs it while the person is still talking (voice commands). In the palette only if the program allows
// it (Allowed on the page) and the model is there.
NODE_KIND.voce = t("Speech");
const VOCE_OUT = {
  testo: ["text", t("everything that was said, transcribed")],
  frasi: ["text", t("the sentences one by one, as a JSON list")],
  n_frasi: ["number", t("how many sentences")],
  durata: ["number", t("the seconds of audio listened to")],
  parole: ["number", t("how many words")],
  risultati: ["text", t("with a body flow: its outputs, one per sentence, as a JSON list")],
};
const VOCE_AIUTO = [
  t("With nothing on the audio input the block listens to the microphone of this page: in Run press “Talk”, talk, and " +
    "the text appears while you talk. It stops with Stop or after a few seconds of silence."),
  t("The microphone works with the page open in https (tunnel) or on this PC (127.0.0.1); the browser asks for permission."),
  t("With a flow chosen in “For every sentence run”, that flow runs at every complete sentence, while you are still " +
    "talking: it receives “frase” (the sentence) and “numero” (its number), to declare among its input fields, plus the " +
    "inputs of the block."),
  t("With a file on the audio input (in assets, e.g. audio/meeting.mp3, or an https address) it transcribes the whole file."),
];
function voceDefaults(node) {
  node.inputs ||= []; node.values ||= {};
  node.silenzio_s ??= 3; node.durata_max ??= 120; node.body_flow ??= ""; node.body_output ??= "";
}
TOOLS.voce = {
  label: t("Speech (microphone)"),
  desc: t("speech -> text in real time from the microphone of the page or from a file, with Voxtral on the PC"),
  title: portName("voce"), prefix: "vc",
  hidden: () => !strumentiStato.voce?.consentito,
  gpu: true,              // a model on the PC: it counts in the GPU plan
  usaMicrofono: true,     // the Microphone section of Run, handled by flussi-voce.js, opens for this block
  create: () => ({ title: "", inputs: [], values: {}, silenzio_s: 3, durata_max: 120, body_flow: "", body_output: "" }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    voceDefaults(node);
    const cfg = el("div", "hcfg"), stato = strumentiStato.voce;
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               campo(t("Output of the flow"), campoUscita(node, "body_output", t("Output of the body flow"), t("e.g. m1.action")),
                     t("empty: the last output of the flow")));
    cfg.append(toolTitle(node, t("name of the block, e.g. dictation")),
               el("p", "lead", t("Transcribes what you say, while you say it.")),
               griglia(campo(t("Silence"), campoNumero(node, "silenzio_s", t("Seconds of silence that close the microphone"),
                                                       1, 30, 3), t("seconds and it stops")),
                       campo(t("At most"), campoNumero(node, "durata_max", t("Seconds of microphone at most"), 5, 3600, 120), t("seconds"))),
               campo(t("For every sentence run"),
                     sceltaFlusso(node, "body_flow", t("Flow to run for every sentence"), t("no flow: only the text at the end")),
                     t("a saved flow: it receives “frase” and “numero”")),
               spiega(t("How it works"), ...VOCE_AIUTO), adv);
    if (stato && !stato.consentito) cfg.append(el("p", "fine bad", stato.motivo || t("Speech is not allowed on the PC.")));
    body.append(cfg, gateInfo(node));
    renderTextInput(node, body, "audio");
    renderInputList(node, body);
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(VOCE_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => VOCE_OUT[output]?.[0] === "number" ? "number" : "text",
  values: () => null,
  shape: (node) => JSON.stringify([node.title, node.inputs]),
  cell: (output, value) => short(value, 18),
  longOutputs: ["testo", "frasi", "risultati"],  // it: stored names
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push(VOCE_OUT[output]?.[1] || t("output that is no longer in the block"));
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null) card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    if (input === NEW_INPUT) return newInputTip(node, card);
    const src = sourceOf(node.id, input);
    card.title = input === "audio" ? t("audio or video file (optional)") : t("input {name}", { name: input });
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source}.", { source: sourceName(src) }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: “{value}”.", { value: short(node.values[input], 80) }));
    else if (input === "audio") card.lines.push(t("No file: it listens to the microphone of this page (Run > Microphone)."));
    else card.lines.push(t("It receives no value: connect an output or write a fixed value."));
    if (input !== "audio") card.after.push(t("It goes to the body flow at every sentence."));
  },
  branches: false,
};
