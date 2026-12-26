// ---------- Detect block (like strumenti/rileva.py): finds in the photo the objects written in words (zero-shot) with
// OmDet-Turbo (fast) or LLMDet (accurate) on the PC. Labels in Italian: the most common ones are translated by themselves.
// After a run the photo with the boxes is shown on the block.
NODE_KIND.rileva = t("Detect");
const RILEVA_OUT = {
  oggetti: ["text", t("the objects found, from the most certain: label, score and box in pixels, JSON")],
  n: ["number", t("how many objects were found")],
  trovato: ["bool", t("yes if it found at least one object")],
  etichette_trovate: ["text", t("the labels found, without duplicates, JSON list")],
  conteggi: ["text", t("how many per label, JSON {label: how many}")],
  migliore: ["choice", t("the label of the most certain object: a choice among the written ones, it goes to Switch")],
  punteggio: ["number", t("the score of the most certain object, from 0 to 1")],
  centro_x: ["number", t("where the most certain object is, in % of the width")],
  centro_y: ["number", t("where the most certain object is, in % of the height")],
  ritaglio: ["image", t("the most certain object cut out: for Classify, Mask or a module")],
  riquadri: ["image", t("the photo with the boxes and the labels drawn on it")],
  larghezza: ["number", t("the width in pixels of the processed photo")],
  altezza: ["number", t("the height in pixels of the processed photo")],
};
const RILEVA_AIUTO = [
  t("Write the objects to look for separated by commas: “person, dog, red car”. Common words in Italian are translated " +
    "by themselves; write the others in English (“forklift”). They can also arrive from a wire on “labels”."),
  t("Fast (OmDet-Turbo) is made for real time; accurate (LLMDet) makes fewer mistakes on small or rare objects."),
  t("Threshold: below this score an object does not count. A lower one finds more, but also wrong things."),
];
function rilevaDefaults(node) {
  node.values ||= {};
  node.modello ||= "veloce"; node.etichette ??= t("person, car"); node.soglia ??= 30; node.max ??= 50; node.lato_max ??= 1280;
}
TOOLS.rileva = {
  label: t("Detect (objects)"),
  desc: t("finds in the photo the objects written in words: how many, where, the most certain one cut out"),
  title: portName("rileva"), prefix: "rl",
  hidden: () => !visioneDisponibile("rileva"),
  gpu: true,
  imageInputs: ["immagine"],  // it: stored names
  usaFotoEsecuzione: true,
  create: () => ({ title: "", modello: "veloce", etichette: t("person, car"), soglia: 30, max: 50, lato_max: 1280, values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    rilevaDefaults(node);
    const cfg = el("div", "hcfg"), presenti = strumentiStato.visione?.rileva || [];
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               griglia(campo(t("At most"), campoNumero(node, "max", t("How many objects at most"), 1, 300, 50), t("objects")),
                       campo(t("Longest side"), campoNumero(node, "lato_max", t("Longest side of the photo in pixels"), 256, 4096, 1280), "px")));
    cfg.append(toolTitle(node, t("name of the block, e.g. people")),
               el("p", "lead", t("Finds the objects you write, even ones never seen before.")),
               campo(t("Look for"), visioneCampoEtichette(node, t("Objects to look for"), t("person, dog, red car")),
                     t("separated by commas##objects")),
               griglia(campo(t("Model"), campoScelta(node, "modello", t("Model"),  // it: stored names
                                                     [["veloce", t("fast (OmDet-Turbo)")],
                                                      ["preciso", t("accurate (LLMDet)")]]), ""),
                       campo(t("Threshold"), campoNumero(node, "soglia", t("Lowest score in percent"), 5, 95, 30), t("% at least"))),
               spiega(t("How it works"), ...RILEVA_AIUTO), adv);
    if (!strumentiStato.visione?.consentito) cfg.append(el("p", "fine bad", strumentiStato.visione?.motivo || t("Vision is not allowed on the PC.")));
    else if (!presenti.includes(node.modello)) cfg.append(el("p", "fine bad", t("The {model} model is not in " +
                                                                                "models/zero_shot_object_detection/RILEVA.",
                                                                                { model: portName(node.modello) })));
    body.append(cfg, el("div", "browser-view"), gateInfo(node));
    renderTextInput(node, body, "immagine");  // it: stored names
    renderTextInput(node, body, "etichette");
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(RILEVA_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind(node, output) {
    const k = RILEVA_OUT[output]?.[0];
    if (output === "migliore") return visioneScelte(node) ? "choice" : "text";
    return k === "image" ? "image" : k === "number" ? "number" : k === "bool" ? "bool" : "text";
  },
  values: (node, output) => output === "migliore" ? (visioneScelte(node) || []).map((e) => [e, e]) || null : null,
  shape: (node) => JSON.stringify([node.title, node.modello, node.etichette]),
  cell(output, value) { return ["ritaglio", "riquadri"].includes(output) ? imageText(value) : short(cellValue(this, output, value), 18); },
  longOutputs: ["oggetti", "conteggi", "etichette_trovate", "ritaglio", "riquadri"],
  paint(box, ev) { visionePaint(box, ev, "riquadri", (o) => t("{n} objects found: {counts}", { n: o.n, counts: o.conteggi })); },
  tipOutput(node, output, card) { visioneTipOutput(this, RILEVA_OUT, node, output, card); },
  tipInput(node, input, card) { visioneTipInput(node, input, card, t("photo to search in")); },
  branches: false,
};
