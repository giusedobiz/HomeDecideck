// ---------- fields of the tool blocks, the same for all of them (Video, Loop and the next ones): short label above,
// control, one-line hint below; two-column grids; explanations that can be closed instead of long paragraphs; a menu of the
// saved flows instead of a name written from memory. Every control saves in the block and has the flow checked again.
function campo(etichetta, controllo, suggerimento = "") {
  const box = el("label", "campo");
  box.append(el("span", "campo-nome", etichetta), controllo);
  if (suggerimento) {
    const aiuto = el("span", "campo-aiuto", suggerimento);
    aiuto.title = suggerimento;
    box.append(aiuto);
  }
  return box;
}
function griglia(...campi) {
  const g = el("div", "campi");
  g.append(...campi.filter(Boolean));
  return g;
}
function spiega(sommario, ...paragrafi) {
  const d = el("details", "spiega");
  d.append(el("summary", "", sommario), ...paragrafi.map((text) => el("p", "", text)));
  return d;
}
function campoTesto(node, key, label, placeholder = "") {
  const f = toolField("input", { value: node[key] ?? "", placeholder }, key, label);
  f.addEventListener("change", () => { node[key] = f.value.trim(); scheduleFlowCheck(); });
  return f;
}
// an output of the body flow, written as block.output (m1.urgent): its stored name is Italian if it belongs to a built-in block,
// so g1.text of an English page is stored as g1.testo. The names written in the flow (questions, fields) stay as they are
function bodyOutput(node, text, convert) {
  const [, id, name] = /^\s*([\w-]+)\.(.+?)\s*$/.exec(text) || [], block = flowsSaved[node.body_flow]?.nodes.find((n) => n.id === id);
  return block && !["module", "start"].includes(block.type) ? `${id}.${convert(block, name)}` : text;
}
function storedOutput(block, name) {
  const written = ["fields", "extract", "cases", "inputs"].flatMap((k) => block[k] || []).map((x) => (Array.isArray(x) ? x[0] : x?.name ?? x));
  return written.includes(name) ? name : Object.keys(PORTS).find((k) => portName(k) === name) ?? name;
}
function campoUscita(node, key, label, placeholder) {
  const f = toolField("input", { value: bodyOutput(node, node[key] ?? "", outputName), placeholder }, key, label);
  f.addEventListener("change", () => { node[key] = bodyOutput(node, f.value.trim(), storedOutput); scheduleFlowCheck(); });
  return f;
}
function campoNumero(node, key, label, min, max, fallback, step = 1) {
  const f = toolField("input", { type: "number", min, max, step, value: node[key] ?? fallback }, key, label);
  f.addEventListener("change", () => {
    const n = Number(f.value);
    node[key] = f.value.trim() !== "" && Number.isFinite(n) ? Math.max(min, Math.min(max, n)) : fallback;
    f.value = node[key]; scheduleFlowCheck();
  });
  return f;
}
function campoScelta(node, key, label, options) {
  const f = toolField("select", {}, key, label);
  for (const [v, text] of options) f.add(new Option(text, v));
  f.value = node[key];
  f.addEventListener("change", () => editHttp(node, () => { node[key] = f.value; }));  // draws again if the shape changes
  return f;
}
function sceltaFlusso(node, key, label, vuoto) {
  // the saved flows of the open area, except the one being built (it cannot repeat itself); a name that is no longer there
  // stays visible and marked, so the block does not lose the choice silently
  const f = toolField("select", {}, key, label);
  f.add(new Option(vuoto, ""));
  const proprio = $("flow-name")?.value.trim();
  const nomi = Object.keys(typeof flowsSaved !== "undefined" ? flowsSaved : {}).filter((n) => n !== proprio).sort();
  for (const nome of nomi) f.add(new Option(nome, nome));
  if (node[key] && !nomi.includes(node[key])) f.add(new Option(t("{name} (not found)", { name: node[key] }), node[key]));
  f.value = node[key] || "";
  f.classList.toggle("bad", Boolean(node[key]) && !nomi.includes(node[key]));
  f.addEventListener("change", () => editHttp(node, () => { node[key] = f.value; }));
  return f;
}
