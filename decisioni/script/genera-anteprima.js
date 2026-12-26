// Generate with the LLM: the preview of what the LLM designed, before saving it. Read only: to change it use “Edit with
// the LLM” or open it in the editor (Modules or Flows). The flow is drawn like the maps of the Guide (renderFlowMap), with
// the list of blocks and wires below, which can be closed.
const GEN_TIPI_DOMANDA = { predicate: t("yes/no"), choice: t("choice"), score: t("level") };

function genAnteprimaModulo(modulo) {
  const box = el("div", "gen-modulo");
  const input = el("pre", "gen-input", typeof modulo.input === "string" ? modulo.input : JSON.stringify(modulo.input, null, 1));
  box.append(el("h3", "", t("Text read by the decision model")), input, el("h3", "", t("Questions ({n})", { n: modulo.questions.length })));
  const lista = el("ol", "gen-domande");
  for (const q of modulo.questions) {
    const li = el("li");
    li.append(nameEl("tpl-name", q.name), el("span", "gen-badge", GEN_TIPI_DOMANDA[q.type] || q.type), el("p", "", q.instructions || ""));
    const valori = q.type === "choice" ? (q.choices || []).map((c) => c.value) : q.type === "score" ? (q.levels || []).map((l) => l.label) : [];
    if (valori.length) li.append(el("p", "fine", valori.join(" · ")));
    lista.append(li);
  }
  box.append(lista);
  return box;
}

function genNomeBlocco(n) {
  if (n.type === "module") return n.title || n.template || t("module");
  return n.title || (TOOLS[n.type] ? portName(TOOLS[n.type].title) : NODE_KIND[n.type]) || n.type;
}

// moduli: the ones of the area plus the new ones (the map needs them for the outputs and the thresholds of the conditions)
function genAnteprimaFlusso(flusso, nuovi = [], moduli = []) {
  const box = el("div", "gen-flusso");
  const mappa = el("div", "flowmap gen-mappa");
  try {
    mappa.append(renderFlowMap({ flow: flusso, templates: moduli }));
  } catch {
    mappa.append(el("p", "fine", t("Map not available: look at the list below.")));
  }
  box.append(mappa);
  const nodi = Object.fromEntries(flusso.nodes.map((n) => [n.id, n])), nome = (id) => (nodi[id]?.type === "start" ? portName("ingresso") : id);  // it: stored name
  const det = el("details", "gen-dettagli");
  det.append(el("summary", "", t("Blocks ({blocks}) and wires ({wires})", { blocks: flusso.nodes.length - 1, wires: flusso.links.length })),
             el("p", "fine", t("Inputs: {names}", { names: flusso.inputs.join(", ") || t("none##inputs") })));
  const lista = el("ol", "gen-blocchi");
  for (const n of flusso.nodes) {
    if (n.type === "start") continue;
    const li = el("li");
    const kind = TOOLS[n.type] ? portName(TOOLS[n.type].title) : NODE_KIND[n.type];
    li.append(nameEl("tpl-name", n.id), el("span", "gen-badge", kind || n.type));
    if (n.type === "module") {
      li.append(el("span", "fine", ` ${n.template}${nuovi.includes(n.template) ? t(" (new, already saved in the area)") : ""}`));
    } else if (genNomeBlocco(n) !== kind) {
      li.append(el("span", "fine", ` ${genNomeBlocco(n)}`));
    }
    lista.append(li);
  }
  const fili = el("ul", "gen-fili");
  for (const l of flusso.links) fili.append(el("li", "", `${nome(l.from)}.${offCanvasName(nodi[l.from], l.output)} → ${nome(l.to)}.${inputName(nodi[l.to], l.input)}`));
  det.append(lista, fili);
  box.append(det);
  return box;
}
