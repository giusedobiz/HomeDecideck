// ---------- Classify block (like strumenti/classifica.py): which label written in words a photo matches (zero-shot), with
// SigLIP 2 on the PC, multilingual: the labels can be written in Italian. classe is a choice among the written labels:
// Switch divides it into branches.
NODE_KIND.classifica = t("Classify");
const CLASSIFICA_OUT = {
  classe: ["choice", t("the label that fits best: a choice among the written ones, it goes to Switch")],
  punteggio: ["number", t("the probability of the class against the other labels, from 0 to 1")],
  certezza: ["number", t("how much the photo really matches the class, from 0 to 1 (on its own, without comparison)")],
  punteggi: ["text", t("the probability of every label against the others, JSON")],
  classi: ["text", t("in “several” mode the labels above the threshold, JSON list (in “one” mode the class)")],
  trovato: ["bool", t("yes if at least one label is above the threshold")],
};
const CLASSIFICA_AIUTO = [
  t("Write the labels to choose from, in your language, separated by commas: “receipt, invoice, product, landscape”. " +
    "They can also arrive from a wire on “labels”."),
  t("Mode one: the label that fits best (the probabilities add up to 1). Mode several: all the ones above the threshold, " +
    "each on its own (to put more than one tag on a photo)."),
  t("The sentence around the label helps the model: “a photo of {}.” is good for photos, “a screenshot of {}.” for web " +
    "pages, “a {} car.” for the colors of a car."),
];
function classificaDefaults(node) {
  node.values ||= {};
  node.modello ||= "veloce"; node.modo ||= "una"; node.soglia ??= 50; node.frase ??= t("a photo of {}.");  // it: stored names
  node.etichette ??= t("cat, dog"); node.lato_max ??= 1024;
}
TOOLS.classifica = {
  label: t("Classify (photo)"),
  desc: t("which label written in words a photo matches: a choice to give to Switch"),
  title: portName("classifica"), prefix: "cl",
  hidden: () => !visioneDisponibile("classifica"),
  gpu: true,
  imageInputs: ["immagine"],  // it: stored names
  usaFotoEsecuzione: true,
  create: () => ({ title: "", modello: "veloce", modo: "una", soglia: 50, frase: t("a photo of {}."),  // it: stored names
                   etichette: t("cat, dog"), lato_max: 1024, values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    classificaDefaults(node);
    const cfg = el("div", "hcfg"), presenti = strumentiStato.visione?.classifica || [];
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               campo(t("Sentence"), campoTesto(node, "frase", t("Sentence around the label"), t("a photo of {}.")), t("{} = the label")),
               campo(t("Longest side"), campoNumero(node, "lato_max", t("Longest side of the photo in pixels"), 256, 4096, 1024), "px"));
    cfg.append(toolTitle(node, t("name of the block, e.g. kind of photo")),
               el("p", "lead", t("Says which label the photo matches.")),
               campo(t("Labels"), visioneCampoEtichette(node, t("Labels to choose from"), t("receipt, invoice, product")), t("separated by commas")),
               griglia(campo(t("Model"), campoScelta(node, "modello", t("Model"),  // it: stored names
                                                     [["veloce", t("fast (SigLIP 2 base)")],
                                                      ["preciso", t("accurate (SigLIP 2 large)")]]), ""),
                       campo(t("Mode"), campoScelta(node, "modo", t("Mode"),
                                                    [["una", t("one (the best fit)")],  // it: stored names
                                                     ["più", t("several (above the threshold)")]]), ""),  // it: stored names
                       campo(t("Threshold"), campoNumero(node, "soglia", t("Threshold in percent"), 1, 99, 50), "%")),
               spiega(t("How it works"), ...CLASSIFICA_AIUTO), adv);
    const variante = node.modello === "preciso" ? "siglip2_large" : "siglip2_base";
    if (!strumentiStato.visione?.consentito) cfg.append(el("p", "fine bad", strumentiStato.visione?.motivo || t("Vision is not allowed on the PC.")));
    else if (!presenti.includes(variante)) cfg.append(el("p", "fine bad", t("The {model} model is not in " +
                                                                            "models/zero_shot_image_classification/CLASSIFICA.", { model: portName(node.modello) })));
    body.append(cfg, gateInfo(node));
    renderTextInput(node, body, "immagine");  // it: stored names
    renderTextInput(node, body, "etichette");
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(CLASSIFICA_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind(node, output) {
    const k = CLASSIFICA_OUT[output]?.[0];
    if (output === "classe") return visioneScelte(node) ? "choice" : "text";
    return k === "number" ? "number" : k === "bool" ? "bool" : "text";
  },
  values: (node, output) => output === "classe" ? (visioneScelte(node) || []).map((e) => [e, e]) : null,
  shape: (node) => JSON.stringify([node.title, node.modello, node.modo, node.etichette]),
  cell(output, value) { return short(cellValue(this, output, value), 18); },
  longOutputs: ["punteggi", "classi"],
  tipOutput(node, output, card) { visioneTipOutput(this, CLASSIFICA_OUT, node, output, card); },
  tipInput(node, input, card) { visioneTipInput(node, input, card, t("photo to classify")); },
  branches: false,
};
