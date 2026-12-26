// ---------- Depth block (like strumenti/profondita.py): how far every point of a photo is, in meters, with Depth Anything
// V2 on the PC (one model for indoor and one for outdoor). In the palette only if the program allows it (Allowed on the
// page) and the models are there. After a run the colored map is shown on the block.
NODE_KIND.profondita = t("Depth");
KIND_TEXT.image ||= t("image");
const PROF_OUT = {
  mappa: ["image", t("the colored map: red near, blue far (or grays: light near). It goes to the images dot of a module")],
  vicino: ["number", t("the meters of the nearest part (2nd percentile: one wrong pixel does not count)")],
  lontano: ["number", t("the meters of the farthest part (98th percentile)")],
  media: ["number", t("the average distance, in meters")],
  al_punto: ["number", t("the distance at the point chosen in the block, in meters (the center if you do not change it)")],
  sinistra: ["number", t("the typical distance of the left third of the photo, in meters")],
  centro: ["number", t("the typical distance of the middle third, in meters")],
  destra: ["number", t("the typical distance of the right third, in meters")],
  larghezza: ["number", t("the width in pixels of the measured photo (made smaller to fit the longest side)")],
  altezza: ["number", t("the height in pixels of the measured photo")],
  griglia: ["text", t("the distances in meters on an 8×8 grid (rows from the top), as a JSON list")],
  file: ["text", t("with “save”: the file of the photo saved in risultati/profondita (next to it the map and the numbers)")],
};
const PROF_AIUTO = [
  t("The photo arrives on “image”: a screenshot of the Browser, a frame of the Video, a file in the assets folder (e.g. " +
    "foto/kitchen.jpg) or an https address. Without a wire or a value it uses the photo uploaded in Run."),
  t("Indoor and outdoor are two different models, trained on rooms or on streets and landscapes: choose the one of the photo."),
  t("The distances are estimates in meters from a single photo: they are good for near/far and for comparisons, not as a " +
    "tape measure."),
  t("With “save” the photo, the map and the numbers stay on the PC in risultati/profondita; without it, the photo is only used."),
];
function profonditaDefaults(node) {
  node.values ||= {};
  node.scena ||= "interni"; node.punto ??= [50, 50]; node.colori ||= "turbo"; node.salva ??= false; node.nome ??= "";
  node.lato_max ??= 1024;
}
function profonditaPunto(node) {
  const f = toolField("input", { value: (node.punto || [50, 50]).join(", "), placeholder: "50, 50" }, "punto",
                      t("Point to measure: x, y in percent"));
  f.addEventListener("change", () => {
    // like _punto on the PC: it splits at ; or spaces if there are any (the comma stays decimal), otherwise at the comma
    const s = f.value.trim();
    const n = (/[;\s]/.test(s) ? s.split(/[;\s]+/) : s.split(",")).map((p) => p.replace(/,$/, "").replace(",", "."))
      .filter(Boolean).map(Number);
    if (n.length === 2 && n.every((v) => Number.isFinite(v) && v >= 0 && v <= 100)) node.punto = n;
    else setStatus(t("Point: two numbers from 0 to 100, x and y in percent (50, 50 is the center)."), true);
    f.value = node.punto.join(", ");
    scheduleFlowCheck();
  });
  return f;
}
TOOLS.profondita = {
  label: t("Depth (photo)"),
  desc: t("how far every point of a photo is, in meters, with Depth Anything on the PC"),
  title: portName("profondità"), prefix: "pr",  // it: stored names
  hidden: () => !strumentiStato.profondita?.consentito,
  gpu: true,  // a model on the PC: it counts in the GPU plan
  imageInputs: ["immagine"],  // it: stored names
  usaFotoEsecuzione: true,  // without a wire: the photo of Run  // an image wire can arrive (screenshot, frame, map), like on the images dot
  create: () => ({ title: "", scena: "interni", punto: [50, 50], colori: "turbo", salva: false, nome: "", lato_max: 1024, values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    profonditaDefaults(node);
    const cfg = el("div", "hcfg"), stato = strumentiStato.profondita;
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               griglia(campo(t("Longest side"), campoNumero(node, "lato_max", t("Longest side of the photo in pixels"), 256, 4096, 1024),
                             t("px: large photos are made smaller")),
                       campo(t("Name of the files"), campoTesto(node, "nome", t("Start of the name of the saved files"),
                                                                t("e.g. kitchen")), t("with “save”"))));
    cfg.append(toolTitle(node, t("name of the block, e.g. distance")),
               el("p", "lead", t("Measures in meters how far every point of the photo is.")),
               griglia(campo(t("Scene"), campoScelta(node, "scena", t("What kind of photo"), [["interni", t("indoor")], ["esterni", t("outdoor")]]),
                             t("rooms, or streets and landscapes")),
                       campo(t("Point"), profonditaPunto(node), t("x, y %: 50, 50 = center")),
                       campo(t("Colors"), campoScelta(node, "colori", t("Colors of the map"), [["turbo", t("in color")], ["grigio", t("grays")]]),
                             t("red near, blue far"))),
               toolCheckbox(node, "salva", "salva", t("save photo, map and numbers on the PC (risultati/profondita)")),  // it: stored names
               spiega(t("How it works"), ...PROF_AIUTO), adv);
    if (stato && !stato.consentito) cfg.append(el("p", "fine bad", stato.motivo || t("Depth is not allowed on the PC.")));
    else if (stato && !(stato.scene || []).includes(node.scena)) cfg.append(el("p", "fine bad",
                                                                               t("The {scene} model is not in models/depth_estimation/DEPTH.", { scene: portName(node.scena) })));
    body.append(cfg, el("div", "browser-view"), gateInfo(node));
    renderTextInput(node, body, "immagine");  // it: stored names
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(PROF_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => output === "mappa" ? "image" : output === "griglia" || output === "file" ? "text" : "number",
  values: () => null,
  shape: (node) => JSON.stringify([node.title, node.scena]),
  cell: (output, value) => output === "mappa" ? imageText(value) : output === "griglia" ? "8×8" : short(value, 18),
  longOutputs: ["mappa", "griglia"],
  paint(box, ev) {
    // the colored map on the block after a run; ev null removes it
    const view = box.querySelector(".browser-view");
    if (!view) return;
    view.textContent = "";
    const mappa = ev?.status === "done" ? ev.outputs?.mappa : null;
    if (typeof mappa === "string" && mappa.startsWith("data:image/")) {
      const img = el("img", "browser-shot");
      img.src = mappa;
      img.alt = t("depth map: {point} m at the point, from {near} to {far} m",
                  { point: ev.outputs.al_punto, near: ev.outputs.vicino, far: ev.outputs.lontano });
      img.title = img.alt;
      view.append(img);
    }
  },
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push(PROF_OUT[output]?.[1] || t("output that is no longer in the block"));
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null && output !== "mappa") card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    const src = sourceOf(node.id, input);
    card.title = t("photo to measure");
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source} ({kind}).",
                               { source: sourceName(src), kind: KIND_TEXT[outputKind(src.from, src.output)] || t("text") }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: the photo “{photo}”.", { photo: short(node.values[input], 80) }));
    else if (flowDraft.inputs.includes(input)) card.lines.push(t("No wire: it takes the field {field} of the Input " +
                                                                 "(file, address or image).", { field: input }));
    else card.lines.push(t("No wire: it uses the photo uploaded in Run (or passed by the API)."));
    card.after.push(t("A screenshot, a frame, a file in assets (foto/name.jpg) or an https address."));
  },
  branches: false,
};
