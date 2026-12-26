// ---------- Brain activity block (like strumenti/tribe.py): from a video, an audio, a photo or a text, the activity of the
// cortex that Meta's TRIBE v2 predicts for an "average subject", on the PC (models/brain_encoding/TRIBEV2, with its own
// Python). It comes out as 18 constructs, indexes, verdicts and signals per second, in CSV and JSON. In the palette only if
// the program allows it (Allowed on the page) and the folder of the model is there. Slow: minutes for a video.
NODE_KIND.tribe = t("Brain activity");
KIND_TEXT.image ||= t("image");
const TRIBE_OUT = {
  valenza: ["choice", t("positive, neutral or negative: network of positive value (vmPFC/OFC) against the aversive one " +
                        "(insula)")],
  approach: ["choice", t("approach, neutral or avoidance: the stimulus attracts or repels (proxy: the amygdala is missing)")],
  wanting: ["choice", t("high, average or low: desire to get something (cortical proxy: the accumbens is not visible)")],
  modalita: ["choice", t("visual, balanced or auditory: which sensory channel drives the stimulus")],
  engagement: ["number", t("z: attention + salience + arousal (each parcel counted once). 0 = typical, +1 = above 84%")],
  impact: ["number", t("z: memorability + attention, how much it stays in mind")],
  efficiency: ["number", t("z: engagement minus cognitive load, it hooks without tiring")],
  persuasion_index: ["number", t("z: persuasion (vmPFC) + personal relevance + positive valence")],
  social_understanding: ["number", t("z: mentalizing + empathy + faces")],
  durata: ["number", t("the seconds of the stimulus that were analyzed")],
  riassunto: ["text", t("a few lines with verdicts, indexes, highs and lows, drops and words: to give to a module or an LLM")],
  punti_deboli: ["text", t("where the key constructs drop the most, in seconds (e.g. engagement from second 3 to 9)")],
  trascrizione: ["text", t("the words said in the video or the audio (whisperx)")],
  segnali_csv: ["text", t("CSV: one second per row, the z of every construct and index (the charts over time)")],
  costrutti_csv: ["text", t("CSV: one row per construct and index with z, percentile, verdict, confidence, hook, peak, drop")],
  json: ["text", t("the complete report in JSON (with the words and their times too)")],
  file: ["text", t("with “save”: the files written in risultati/tribe (JSON and/or CSV)")],
};
const TRIBE_AIUTO = [
  t("On “file”: a file of the assets folder (video/spot.mp4, audio/voice.mp3, foto/poster.jpg), an https address or an " +
    "image from a wire. With “text”, the text itself: Google's speech synthesis reads it aloud (it needs the Internet, " +
    "the text leaves the PC). Without a wire, the photo of Run."),
  t("A photo becomes a still video of a few seconds: TRIBE is made for video, audio and words."),
  t("The numbers are z against random groups of parcels of the same stimulus: 0 = like the typical cortex, +1 = above " +
    "84%. They are relative comparisons of the average subject, not sales or clicks."),
  t("It is slow: about 10 seconds of computing per second of video on the GPU, plus a minute to load the encoders. The " +
    "same file is not computed again: the second time it comes out of the cache in a moment."),
];
function tribeDefaults(node) {
  node.values ||= {};
  node.media ||= node.tipo || "auto"; delete node.tipo; node.formato ||= "entrambi"; node.durata_foto ??= 5; node.aggancio_s ??= 3;
  node.tempo_max ??= 30; node.salva ??= false; node.nome ??= "";
}
TOOLS.tribe = {
  label: t("Brain activity (TRIBE)"),
  desc: t("from video, audio or photo the brain activity predicted with TRIBE v2 on the PC: constructs, indexes and " +
          "signals in CSV/JSON"),
  title: portName("cervello"), prefix: "tb",
  hidden: () => !strumentiStato.tribe?.consentito,
  gpu: true,  // a model on the PC (a separate process): it counts in the GPU plan
  imageInputs: ["file"],
  usaFotoEsecuzione: true,  // without a wire: the photo of Run  // an image wire (screenshot, frame) is a photo to analyze
  create: () => ({ title: "", media: "auto", formato: "entrambi", durata_foto: 5, aggancio_s: 3, tempo_max: 30,
                   salva: false, nome: "", values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    tribeDefaults(node);
    const cfg = el("div", "hcfg"), stato = strumentiStato.tribe;
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               griglia(campo(t("Photo"), campoNumero(node, "durata_foto", t("Seconds of the still video made from a photo"),  // it: stored names
                                                     1, 60, 5), t("seconds of still video")),
                       campo(t("Hook"), campoNumero(node, "aggancio_s", t("The first seconds that count for the hook"), 1, 10, 3),
                             t("first seconds")),
                       campo(t("Time limit"), campoNumero(node, "tempo_max", t("Minutes at most for an analysis"), 1, 180, 30), t("minutes")),
                       campo(t("Name of the files"), campoTesto(node, "nome", t("Start of the name of the saved files"),
                                                                t("e.g. ad")), t("with “save”"))));
    cfg.append(toolTitle(node, t("name of the block, e.g. brain")),
               el("p", "lead", t("Predicts the brain activity of a video, an audio or a photo and turns it into " +
                                 "constructs and signals.")),
               griglia(campo(t("Media"), campoScelta(node, "media", t("What arrives"), [["auto", t("by extension")], ["video", "video"],
                                                                                      ["audio", "audio"],
                                                                                      ["foto", t("photo")],  // it: stored names
                                                                                      ["testo", t("text")]]),  // it: stored names
                             t("auto: from the file")),
                       campo(t("Format"), campoScelta(node, "formato", t("Which files to save"),
                                                      [["entrambi", t("JSON and CSV")], ["json", "JSON"], ["csv", "CSV"]]),
                             t("with “save”"))),
               toolCheckbox(node, "salva", "salva", t("save the signals on the PC (risultati/tribe)")),  // it: stored names
               spiega(t("How it works"), ...TRIBE_AIUTO), adv);
    if (stato && !stato.consentito) cfg.append(el("p", "fine bad", stato.motivo || t("TRIBE is not allowed on the PC.")));
    else if (stato?.in_corso) cfg.append(el("p", "fine", t("TRIBE is already analyzing on the PC: this analysis waits " +
                                                           "for its turn.")));
    body.append(cfg, gateInfo(node));
    renderTextInput(node, body, "file");
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(TRIBE_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => ["valenza", "approach", "wanting", "modalita"].includes(output) ? "choice"
    : TRIBE_OUT[output]?.[0] === "number" ? "number" : "text",
  values: (node, output) => ({
    valenza: [["positive", t("positive valence")], ["neutral", t("neutral##valence")], ["negative", t("negative valence")]],
    approach: [["approach", t("it attracts")], ["neutral", t("neutral##stimulus")], ["avoidance", t("it repels")]],
    wanting: [["high", t("high##level")], ["average", t("medium##level")], ["low", t("low##level")]],
    modalita: [["visual", t("visual")], ["balanced", t("balanced")], ["auditory", t("auditory")]],
  })[output] || null,
  shape: (node) => JSON.stringify([node.title, node.media]),
  cell: (output, value) => short(value, 18),
  longOutputs: ["riassunto", "punti_deboli", "trascrizione", "segnali_csv", "costrutti_csv", "json"],
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push(TRIBE_OUT[output]?.[1] || t("output that is no longer in the block"));
    card.values = this.values(node, output);
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null) card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    const src = sourceOf(node.id, input);
    card.title = node.media === "testo" ? t("text to analyze") : t("video, audio or photo to analyze");  // it: stored names
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source} ({kind}).",
                               { source: sourceName(src), kind: KIND_TEXT[outputKind(src.from, src.output)] || t("text") }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: “{value}”.", { value: short(node.values[input], 80) }));
    else if (flowDraft.inputs.includes(input)) card.lines.push(t("No wire: it takes the field {field} of the Input " +
                                                                 "(file, address or image).", { field: input }));
    else card.lines.push(t("No wire: it uses the photo uploaded in Run (or passed by the API)."));
    card.after.push(t("A file in assets (video/spot.mp4), an https address, an image; with media “text” the text."));
  },
  branches: false,
};
