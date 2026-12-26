// ---------- Text to 3D block (like strumenti/testo3d.py): from a sentence in English to a 3D object (.glb) with TRELLIS on
// the PC. After a run the preview of the object is shown on the block.
NODE_KIND.testo3d = t("Text to 3D");
KIND_TEXT.image ||= t("image");
const TESTO3D_OUT = {
  anteprima: ["image", t("the object seen from three quarters: it goes to a module, to Classify, to Mask")],
  glb: ["text", t("the .glb file saved in risultati/3d (Blender, 3D Viewer, browser)")],
  vertici: ["number", t("how many vertices the object has")],
  facce: ["number", t("how many faces (triangles) the object has")],
  secondi: ["number", t("how long it took")],
  seme: ["number", t("the seed used: with the same sentence it gives the same object")],
};
const TESTO3D_AIUTO = [
  t("Write the object in English: “a red wooden chair”, “an old green camping lantern”. TRELLIS understands only " +
    "English: to write in another language put an LLM block that translates before it (example text3d_any_language)."),
  t("The sentence can also arrive from a wire on “text”; the seed from a wire on “seed” (the round of a Loop: one " +
    "variant per round)."),
  t("Low ~4 s, medium ~7 s, high ~8 s. The first time the model starts up (~22 s) and stays ready for 10 minutes."),
];
function testo3dDefaults(node) {
  node.values ||= {};
  node.descrizione ??= ""; node.qualita ||= "media"; node.seme ??= 42; node.nome ??= "";
}
TOOLS.testo3d = {
  label: t("Text to 3D (object)"),
  desc: t("from a sentence in English to a 3D object (.glb) with its preview, with TRELLIS on the PC"),
  title: portName("3d"), prefix: "td",
  hidden: () => !strumentiStato.testo3d?.consentito,
  gpu: true,
  create: () => ({ title: "", descrizione: "", qualita: "media", seme: 42, nome: "", values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    testo3dDefaults(node);
    const cfg = el("div", "hcfg");
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               griglia(campo(t("Seed"), campoNumero(node, "seme", t("Seed (same seed, same object)"), 0, 2147483647, 42),
                             t("change it for a variant")),
                       campo(t("Name of the file"), campoTesto(node, "nome", t("Start of the name of the .glb file"),
                                                               t("e.g. chair")), t("in risultati/3d"))));
    cfg.append(toolTitle(node, t("name of the block, e.g. chair")),
               el("p", "lead", t("A 3D object from a sentence, in English.")),
               campo(t("Object"), campoTesto(node, "descrizione", t("Description of the object in English"),
                                             t("a red wooden chair")), t("in English")),
               campo(t("Quality"), campoScelta(node, "qualita", t("Quality"),
                                               [["bassa", t("low (~4 s)")], ["media", t("medium (~7 s)")],
                                                ["alta", t("high (~8 s)")]]), ""),
               spiega(t("How it works"), ...TESTO3D_AIUTO), adv);
    if (!strumentiStato.testo3d?.consentito) cfg.append(el("p", "fine bad",
                                                           strumentiStato.testo3d?.motivo || t("Text to 3D is not allowed on the PC.")));
    body.append(cfg, el("div", "browser-view"), gateInfo(node));
    renderTextInput(node, body, "testo");  // it: stored names
    renderTextInput(node, body, "seme");
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(TESTO3D_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => output === "anteprima" ? "image" : TESTO3D_OUT[output]?.[0] === "number" ? "number" : "text",
  values: () => null,
  shape: (node) => JSON.stringify([node.title, node.qualita]),
  cell: (output, value) => output === "anteprima" ? imageText(value) : output === "glb" ? short(String(value).split(/[\\/]/).pop(), 24) : short(value, 18),
  longOutputs: ["anteprima", "glb"],
  paint(box, ev) { visionePaint(box, ev, "anteprima", (o) => t("3D object: {faces} faces in {s} s", { faces: o.facce, s: o.secondi })); },
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push(TESTO3D_OUT[output]?.[1] || t("output that is no longer in the block"));
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null && output !== "anteprima") card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    const src = sourceOf(node.id, input);
    card.title = input === "seme" ? t("seed (optional)") : t("description (optional)");
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source}: it wins over the field of the block.", { source: sourceName(src) }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: “{value}”.", { value: short(node.values[input], 80) }));
    else card.lines.push(input === "seme" ? t("No wire: the seed of the block is used ({seed}).", { seed: node.seme })
                                          : t("No wire: the description of the block is used."));
    if (input === "testo") card.after.push(t("In English: TRELLIS understands only English."));  // it: stored names
  },
  branches: false,
};
