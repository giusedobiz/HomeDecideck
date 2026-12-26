// ---------- Mask block (like strumenti/maschera.py): removes the background of a photo (cutout) with BiRefNet or MODNet on
// the PC. After a run the cutout is shown on the block.
NODE_KIND.maschera = t("Mask");
const MASCHERA_OUT = {
  ritaglio: ["image", t("the photo with the background removed (transparent) or changed (white, black, gray, blurred)")],
  soggetto: ["image", t("only the box of the subject, cut out: for Classify, Detect or a module")],
  maschera: ["image", t("the mask: white the subject, black the background")],
  copertura: ["number", t("how much of the photo the subject takes up, in %")],
  riquadro: ["text", t("the box of the subject [x0, y0, x1, y1] in pixels, JSON")],
  centro_x: ["number", t("where the center of the subject is, in % of the width (50 = in the middle)")],
  centro_y: ["number", t("where the center of the subject is, in % of the height")],
  larghezza: ["number", t("the width in pixels of the processed photo")],
  altezza: ["number", t("the height in pixels of the processed photo")],
  file: ["text", t("with “save”: the cutout saved in risultati/maschera (next to it the mask and the numbers)")],
};
const MASCHERA_AIUTO = [
  t("The photo arrives on “image”: a screenshot of the Browser, a frame of the Video, the cutout of Detect, a file in " +
    "assets (e.g. foto/shoe.jpg) or an https address. Without a wire or a value it uses the photo uploaded in Run."),
  t("Objects (BiRefNet) is good for almost everything, hair and nets too; fast is the light version; portrait (MODNet) " +
    "is made for people and is very fast."),
  t("Threshold 0 leaves soft edges (shaded hair); raising it makes the edges sharp."),
];
const MASCHERA_MODELLI = { oggetti: "birefnet", veloce: "birefnet_lite", ritratto: "modnet" };
function mascheraDefaults(node) {
  node.values ||= {};
  node.modello ||= "oggetti"; node.sfondo ||= "trasparente"; node.soglia ??= 0; node.lato_max ??= 1536;
  node.salva ??= false; node.nome ??= "";
}
TOOLS.maschera = {
  label: t("Mask (cutout)"),
  desc: t("removes the background of a photo: transparent cutout, mask and where the subject is"),
  title: portName("maschera"), prefix: "ms",
  hidden: () => !visioneDisponibile("maschera"),
  gpu: true,
  imageInputs: ["immagine"],  // it: stored names
  usaFotoEsecuzione: true,
  create: () => ({ title: "", modello: "oggetti", sfondo: "trasparente", soglia: 0, lato_max: 1536, salva: false, nome: "", values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    mascheraDefaults(node);
    const cfg = el("div", "hcfg"), presenti = strumentiStato.visione?.maschera || [];
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               griglia(campo(t("Threshold"), campoNumero(node, "soglia", t("Threshold of the edges in percent"), 0, 99, 0), t("% (0 = soft edges)")),
                       campo(t("Longest side"), campoNumero(node, "lato_max", t("Longest side of the photo in pixels"), 256, 4096, 1536), "px"),
                       campo(t("Name of the files"), campoTesto(node, "nome", t("Start of the name of the saved files"),
                                                                t("e.g. product")), t("with “save”"))));
    cfg.append(toolTitle(node, t("name of the block, e.g. cutout")),
               el("p", "lead", t("Removes the background and says where the subject is.")),
               griglia(campo(t("Model"), campoScelta(node, "modello", t("Model"),  // it: stored names
                                                     [["oggetti", t("objects (BiRefNet)")],
                                                      ["veloce", t("fast (BiRefNet lite)")],
                                                      ["ritratto", t("portraits (MODNet)")]]),
                             t("good for most photos")),
                       campo(t("Background"), campoScelta(node, "sfondo", t("Background of the cutout"),
                                                          [["trasparente", t("transparent")], ["bianco", t("white")],
                                                           ["nero", t("black")], ["grigio", t("gray")],
                                                           ["sfocato", t("blurred")]]),
                             t("of the cutout"))),
               toolCheckbox(node, "salva", "salva", t("save cutout and mask on the PC (risultati/maschera)")),  // it: stored names
               spiega(t("How it works"), ...MASCHERA_AIUTO), adv);
    if (!strumentiStato.visione?.consentito) cfg.append(el("p", "fine bad", strumentiStato.visione?.motivo || t("Vision is not allowed on the PC.")));
    else if (!presenti.includes(MASCHERA_MODELLI[node.modello])) cfg.append(el("p", "fine bad", t("The {model} model is not in " +
                                                                                                  "models/image_segmentation/MASCHERA.", { model: portName(node.modello) })));
    body.append(cfg, el("div", "browser-view"), gateInfo(node));
    renderTextInput(node, body, "immagine");  // it: stored names
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(MASCHERA_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => MASCHERA_OUT[output]?.[0] === "image" ? "image" : MASCHERA_OUT[output]?.[0] === "number" ? "number" : "text",
  values: () => null,
  shape: (node) => JSON.stringify([node.title, node.modello, node.sfondo]),
  cell: (output, value) => ["ritaglio", "soggetto", "maschera"].includes(output) ? imageText(value) : short(value, 18),
  longOutputs: ["ritaglio", "soggetto", "maschera", "riquadro"],
  paint(box, ev) { visionePaint(box, ev, "ritaglio", (o) => t("cutout: the subject takes up {percent}% of the photo", { percent: o.copertura })); },
  tipOutput(node, output, card) { visioneTipOutput(this, MASCHERA_OUT, node, output, card); },
  tipInput(node, input, card) { visioneTipInput(node, input, card, t("photo to cut out")); },
  branches: false,
};
