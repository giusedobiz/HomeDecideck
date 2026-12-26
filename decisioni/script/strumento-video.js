// ---------- Video block (like strumenti/video.py): frames from a file in assets/, an http/HLS address or a stream,
// extracted on the PC with ffmpeg (downloaded at the first use). Every frame runs the body flow once, like the rows of a
// CSV, and reaches the modules on the images dot (@immagini). The frames do not go through the page.
NODE_KIND.video = "Video";
KIND_TEXT.image ||= t("image");
const VIDEO_OUT = {
  immagine: ["image", t("the first frame: connect it to the images dot of a module, like the screenshot of the Browser")],
  risultati: ["text", t("the outputs of the body flow, one per frame, in order, as a JSON list")],
  fotogrammi: ["number", t("how many frames were extracted")],
  saltati: ["number", t("in real time: the frames skipped because the model was slower (the last one is kept)")],
  falliti: ["number", t("with “go on”: the frames whose flow ended with an error (in the results the reason is in their place)")],
  cartella: ["text", t("the folder tmp/<loop_id> on the PC with the frames and the results of each one")],
  esito: ["choice", t("completed (if the body fails or you press Stop the block ends with an error)")],
};
const VIDEO_MODI = [["tutti", t("all the frames")], ["ogni_n", t("one every N frames")], ["ogni_t", t("one every T seconds")]];  // it: stored names
const VIDEO_AIUTO = [
  t("The block extracts the frames on the PC with ffmpeg (downloaded at the first use) and does not send them to this page."),
  t("With a flow chosen in “For every frame run”, that flow runs once for every frame, like the rows of a CSV: it " +
    "receives the frame as an image (its modules look at it) plus “fotogramma” (the number of the frame: 1, 2, 3...) and " +
    "“file_fotogramma” (its file), to declare among its input fields. The results come back in order in the output " +
    "results."),
  t("If the chosen output is on a branch that is not taken for that frame, its result is empty. If instead the flow ends " +
    "with an error, the block stops; with “go on” (in Advanced) the other frames go on."),
  t("Without a flow only the first frame comes out, on the output image: connect it to the images dot of a module."),
  t("The webcam of the PC turns on only if it is allowed in the program, Internet access tab (“Webcam in flows”)."),
  t("Streams and webcam: if the model is slower than the frames the last one is always kept and the skipped ones are " +
    "counted, without piling up delay. No frame of a file is lost."),
];
function videoDefaults(node) {
  node.inputs ||= []; node.values ||= {};
  node.sorgente ??= ""; node.modo ||= "ogni_t"; node.n ??= 10; node.t_secondi ??= 1;  // it: stored names
  node.inizio ??= 0; node.durata ??= 0; node.max_fotogrammi ??= 100; node.resize ??= 768;
  node.body_flow ??= ""; node.body_output ??= ""; node.paralleli ??= 4;
  node.tempo_reale ??= false; node.hwaccel ??= false; node.errori ||= "ferma";  // it: stored names
}
TOOLS.video = {
  label: t("Video (frames)"),
  desc: t("frames from assets/, http/HLS or a stream: each one goes to the modules as an image, one run per frame, in parallel"),
  title: portName("video"), prefix: "v",
  create: () => ({ title: "", inputs: [], values: {}, sorgente: "", modo: "ogni_t", n: 10, t_secondi: 1, inizio: 0,  // it: stored names
                   durata: 0, max_fotogrammi: 100, resize: 768, body_flow: "", body_output: "", paralleli: 4,
                   tempo_reale: false, hwaccel: false, errori: "ferma" }),  // it: stored names
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    videoDefaults(node);
    const cfg = el("div", "hcfg");
    const ogni = node.modo === "ogni_n" ? campo(t("One every"), campoNumero(node, "n", t("One frame every how many"), 1, 100000, 10), t("frames"))  // it: stored names
      : node.modo === "ogni_t" ? campo(t("One every"), campoNumero(node, "t_secondi", t("One frame every how many seconds"),  // it: stored names
                                                                   0.01, 3600, 1, "any"), t("seconds"))
        : null;
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               campo(t("Output of the flow"), campoUscita(node, "body_output", t("Output of the body flow"), t("e.g. m1.present")),
                     t("empty: the first one of the last block of the flow")),
               campo(t("If a frame fails"), campoScelta(node, "errori", t("What to do if a frame ends with an error"),  // it: stored names
                                                             [["ferma", t("stop")], ["continua", t("go on")]])),  // it: stored names
               toolCheckbox(node, "hwaccel", "hwaccel", t("ffmpeg hardware acceleration")));
    cfg.append(toolTitle(node, t("name of the block, e.g. camera")),
               el("p", "lead", t("Takes the frames of a video and has them analyzed one at a time.")),
               campo(t("Source"), campoTesto(node, "sorgente", t("Where to take the video from"), "esempio.mp4"),
                     t("file in assets/, https://…, rtsp://…, webcam:Name")),
               campo(t("Frames"), campoScelta(node, "modo", t("Which frames to take"), VIDEO_MODI)),
               griglia(ogni,
                       campo(t("At most"), campoNumero(node, "max_fotogrammi", t("Maximum number of frames"), 1, 10000, 100), t("frames")),
                       campo(t("Start"), campoNumero(node, "inizio", t("From which second to start"), 0, 86400, 0, "any"), t("seconds")),
                       campo(t("Duration"), campoNumero(node, "durata", t("For how many seconds"), 0, 86400, 0, "any"), t("seconds, 0 = all")),
                       campo(t("Longest side"), campoNumero(node, "resize", t("Longest side of the image in pixels"), 0, 8192, 768),
                             t("px, 0 = original")),
                       campo(t("Together"), campoNumero(node, "paralleli", t("How many frames together"), 1, 32, 4), t("frames in parallel"))),
               campo(t("For every frame run"),
                     sceltaFlusso(node, "body_flow", t("Flow to run for every frame"), t("no flow: only the first frame")),
                     t("a saved flow: it receives the frame as an image")),
               toolCheckbox(node, "tempo_reale", "tempo_reale", t("real time: if the model is slow it keeps the last one")),
               spiega(t("How it works"), ...VIDEO_AIUTO), adv);
    body.append(cfg, gateInfo(node));
    renderInputList(node, body);
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(VIDEO_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => output === "immagine" ? "image" : ["fotogrammi", "saltati", "falliti"].includes(output) ? "number"  // it: stored names
    : output === "esito" ? "choice" : "text",
  values: (node, output) => output === "esito" ? [["completato", t("all the frames processed")]] : null,
  fixedValues: ["esito"],
  shape: (node) => JSON.stringify([node.title, node.inputs, node.modo]),
  cell(output, value) { return output === "immagine" ? imageText(value) : short(cellValue(this, output, value), 18); },  // it: stored names
  longOutputs: ["immagine", "risultati"],  // it: stored names
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push(VIDEO_OUT[output]?.[1] || t("output that is no longer in the block"));
    card.values = this.values(node, output);
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null) card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    if (input === NEW_INPUT) return newInputTip(node, card);
    const src = sourceOf(node.id, input);
    card.title = t("input {name}", { name: input }); card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source} and passes it to the body for every frame.", { source: sourceName(src) }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: fixed value “{value}”.",
                                                                          { value: short(node.values[input], 80) }));
    else card.lines.push(t("It receives no value: connect an output or write a fixed value."));
    if (input === "sorgente") card.after.push(t("The input “sorgente” can give the source instead of the field written " +
                                                "in the block."));
    const last = arrivedValue(node, input);
    if (last != null) card.now = t("Last run: “{value}”", { value: short(last, 160) });
  },
  branches: false,
};
