// ---------- the parts shared by the blocks that look at a photo (Mask, Detect, Classify; like strumenti/visione.py): the
// labels written in words, the output image shown on the block after a run, the cards of the image and labels inputs. In the
// palette only if Vision is allowed and the model of the block is there.
KIND_TEXT.image ||= t("image");

function visioneEtichette(testo) {
  // like visione.etichette: "cat, dog" or one per line, or a JSON list; without duplicates, in order
  let parti = null;
  const s = String(testo ?? "").trim();
  if (s.startsWith("[")) {
    try { const d = JSON.parse(s); if (Array.isArray(d)) parti = d.map(String); } catch (e) { /* normal text */ }
  }
  parti ||= s.split(/[,;\n]+/);
  const visti = new Set(), out = [];
  for (const p of parti) {
    const e = p.split(/\s+/).filter(Boolean).join(" ").slice(0, 80);
    if (e && !visti.has(e.toLowerCase())) { visti.add(e.toLowerCase()); out.push(e); }
  }
  return out;
}

// the labels written in the block (fixed value or field), null if they arrive from a wire: then classe/migliore is a free
// text, otherwise a choice that Switch divides into branches
function visioneScelte(node) {
  if (sourceOf(node.id, "etichette")) return null;
  const scritte = visioneEtichette(String(node.values?.etichette ?? "").trim() || node.etichette);
  return scritte.length ? scritte : null;
}

function visioneCampoEtichette(node, label, placeholder) {
  const f = toolField("textarea", { value: node.etichette ?? "", rows: 2, placeholder }, "etichette", label);
  f.addEventListener("change", () => {
    node.etichette = visioneEtichette(f.value).join(", ");
    f.value = node.etichette;
    renderFlow();  // the choices of the output change: Switch and the hints read them again
  });
  return f;
}

function visioneDisponibile(tipo) {
  const st = strumentiStato.visione;
  return Boolean(st?.consentito && (st[tipo] || []).length);
}

function visionePaint(box, ev, uscita, alt) {
  // the output image on the block after a run (like the map of Depth); ev null removes it
  const view = box.querySelector(".browser-view");
  if (!view) return;
  view.textContent = "";
  const src = ev?.status === "done" ? ev.outputs?.[uscita] : null;
  if (typeof src === "string" && src.startsWith("data:image/")) {
    const img = el("img", "browser-shot");
    img.src = src;
    img.alt = alt(ev.outputs);
    img.title = img.alt;
    view.append(img);
  }
}

function visioneTipInput(node, input, card, cosa) {
  const src = sourceOf(node.id, input);
  card.sub = t("of {block}", { block: nodeLabel(node) });
  if (input === "etichette") {
    card.title = t("labels (optional)");
    if (src) card.lines.push(t("Receives {source}: it wins over the field of the block.", { source: sourceName(src) }));
    else if (String(node.values?.etichette ?? "").trim()) card.lines.push(t("No wire: “{text}”.", { text: short(node.values.etichette, 80) }));
    else card.lines.push(t("No wire: the field of the block is used ({labels}).", { labels: short(node.etichette || t("empty"), 60) }));
    card.after.push(t("Text with the labels separated by commas (or one per line), or a JSON list."));
    return;
  }
  card.title = cosa;
  if (src) card.lines.push(t("Receives {source} ({kind}).", { source: sourceName(src),
                                                              kind: KIND_TEXT[outputKind(src.from, src.output)] || t("text") }));
  else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: the photo “{photo}”.", { photo: short(node.values[input], 80) }));
  else if (flowDraft.inputs.includes(input)) card.lines.push(t("No wire: it takes the field {field} of the Input (file, " +
                                                               "address or image).", { field: input }));
  else card.lines.push(t("No wire: it uses the photo uploaded in Run (or passed by the API)."));
  card.after.push(t("A screenshot, a frame, a cutout, a mask, a file in assets (foto/name.jpg) or an https address."));
}

function visioneTipOutput(tool, uscite, node, output, card) {
  card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[tool.kind(node, output)] || t("text") });
  card.lines.push(uscite[output]?.[1] || t("output that is no longer in the block"));
  const valori = tool.values(node, output);
  if (valori) card.values = valori;
  card.after.push(TRAVEL[tool.kind(node, output)] || TRAVEL.text);
  const last = toolLast(node, output);
  if (last != null && tool.kind(node, output) !== "image") card.now = t("Last run: {value}", { value: last });
}
