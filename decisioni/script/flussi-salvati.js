// ---------- saved flows
async function refreshFlows() {
  const data = await elencoNuovo("/lmsnet/flows");
  if (!data) return;
  const { flows } = data;
  flowsSaved = Object.fromEntries(flows.map((f) => [f.name, f]));
  const list = $("flow-items");
  list.textContent = "";
  for (const f of flows) {
    const item = el("li"), button = el("button");
    button.type = "button";
    button.dataset.name = f.name;
    const errori = f.check.errors.length, moduli = f.nodes.filter((n) => n.type === "module").length;
    const state = errori ? tn("{n} error", "{n} errors", errori) : tn("{n} module", "{n} modules", moduli);
    button.append(nameEl("tpl-name", f.name), el("span", "tpl-desc", f.description || state));
    if (f.description) button.title = f.description;  // the whole description (in the list it is cut at three lines)
    button.addEventListener("click", () => { if (lasciaModifiche({ flusso: true })) loadFlow(f.name); });
    item.append(button);
    list.append(item);
  }
  $("flow-empty").hidden = flows.length > 0;
  segnaFlussoAperto();
}
function segnaFlussoAperto() {  // in the list and in the buttons: opening a flow does not read and check all the others again
  for (const b of $("flow-items").querySelectorAll("button")) b.setAttribute("aria-current", String(b.dataset.name === currentFlow));
  $("flow-delete").hidden = $("flow-copy-area").hidden = !flowsSaved[currentFlow];
}
function renderPalette() {
  const list = $("palette");
  list.textContent = "";
  const entries = [["condition", null, t("Condition"), t("if an output is..., runs a branch")],
                   ...Object.entries(TOOLS).filter(([, tool]) => !tool.hidden?.()).map(([type, tool]) => [type, null, tool.label, tool.desc]),
                   ["http", null, t("HTTP request"), t("calls a web service (GET, POST...) with the variables")],
                   ["parse", null, t("Read the response"), t("reads a JSON or key=value and outputs the chosen fields")],
                   ["llm", null, t("LLM##block"), t("a language model writes a text from the prompt, with the variables")],
                   ["output", null, t("Save results"), t("at every run it adds a row to a CSV file on the PC")],
                   ...Object.values(templates).map((tpl) => ["module", tpl.name, tpl.name, tn("{n} input##palette", "{n} inputs##palette", tpl.variables.length) + ", " +
                                                                                           tn("{n} output##palette", "{n} outputs##palette", tpl.questions.length)])];
  let section = null;
  for (const [type, template, name, desc] of entries) {
    // first the standard tools, then the saved modules; every kind has its drawing, the same as on the canvas (icone.css)
    const kind = type === "module" ? "module" : "tool";
    if (kind !== section) {
      section = kind;
      list.append(el("li", "pal-section", kind === "tool" ? t("Tools") : t("Saved modules##flows")));
    }
    const item = el("li"), button = el("button", kind === "tool" ? `pal-tool tool-${type}` : "pal-module");
    button.type = "button";
    button.append(nameEl("tpl-name", name), el("span", "tpl-desc", desc));
    button.title = desc;  // the whole description: in the list it stops at two lines
    button.addEventListener("click", () => { if (!flowDraft) flowDraft = newFlowDraft(); addFlowNode(type, template); });
    item.append(button);
    list.append(item);
  }
}
function loadFlow(name) {
  const f = flowsSaved[name];
  if (!f) return;
  flowDraft = JSON.parse(JSON.stringify({ name: f.name, description: f.description, inputs: f.inputs, nodes: f.nodes, links: f.links }));
  // the outcome of the last run belonged to another flow (the ids of the blocks repeat: o1, m1…): away
  for (const id of Object.keys(flowLastRun)) delete flowLastRun[id];
  currentFlow = name;
  $("flow-name").value = f.name;
  $("flow-desc").value = f.description || "";
  flowSel = null;
  segnaFlusso();
  renderFlow();
  segnaFlussoAperto();
  raccontaAltro();
  if (matchMedia("(max-width: 760px)").matches) {  // on the phone the canvas is below the list: it goes there by itself
    $("flow-name").scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }
}
function newFlow() {
  flowDraft = newFlowDraft();
  for (const id of Object.keys(flowLastRun)) delete flowLastRun[id];  // no outcomes of the flow before
  currentFlow = "";
  $("flow-name").value = ""; $("flow-desc").value = "";
  segnaFlusso();
  renderFlow();
  segnaFlussoAperto();
  raccontaAltro();
}
async function saveFlow() {
  const name = $("flow-name").value.trim();
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(name)) {
    $("flow-name").focus();
    return setStatus(t("Give the flow a name: letters, numbers, _ and -, at most 64 characters."), true);
  }
  if (name !== currentFlow && flowsSaved[name] && !confirm(t("There is already a flow {name}: replace it with this one?", { name }))) return $("flow-name").focus();
  const mandato = improntaTela();
  try {
    const { flow, check } = await e2eJson("POST", "/lmsnet/flows", draftForServer());
    currentFlow = flow.name;
    improntaFlusso = mandato;
    await refreshFlows();
    $("flow-title").textContent = t("Flow {name}", { name: flow.name });
    setStatus(check.errors.length ? tn("Flow saved, but with {n} error to fix before running it.", "Flow saved, but with {n} errors to fix before running it.", check.errors.length)
                                  : t("Flow {name} saved on the PC.", { name: flow.name }), check.errors.length > 0);
  } catch (e) {
    setStatus(e.message, true);
  }
}
async function deleteFlow() {
  const name = currentFlow;
  if (!flowsSaved[name] || !confirm(t("Delete the flow {name}? Whoever uses it through the API will get an error.", { name }))) return;
  try {
    await e2eJson("POST", "/lmsnet/flows/delete", { name });
    newFlow();
    await refreshFlows();
    setStatus(t("Flow {name} deleted.", { name }));
  } catch (e) {
    setStatus(e.message, true);
  }
}
function openFlows() {
  if (!flowDraft) flowDraft = newFlowDraft();
  flowPlanKey = "";  // coming back to the flows the memory is computed again: models may have been loaded in the meantime
  renderPalette();
  refreshStrumenti().then(renderPalette);  // the blocks of the PC (Forecast) may have been allowed in the meantime
  refreshFlowFotoSalvate(flowFoto?.salvata ? flowFoto.nome : "");  // photos saved for the run (flussi-foto.js)
  renderFlow();
  refreshFlows().catch((e) => setStatus(e.message, true));
}

$("flow-new").addEventListener("click", () => { if (lasciaModifiche({ flusso: true })) newFlow(); });
$("flow-save").addEventListener("click", saveFlow);
$("flow-delete").addEventListener("click", deleteFlow);
$("flow-run").addEventListener("click", () => flowEseguiOParla());
$("flow-run-top").addEventListener("click", () => {
  const empty = flowDraft.inputs.filter((f) => !(document.querySelector(`#run-fields textarea[data-field="${f}"]`)?.value || "").trim());
  if (empty.length) {
    document.querySelector(`#run-fields textarea[data-field="${empty[0]}"]`)?.focus();
    return setStatus(t("Write a value for {fields} in the Run section.", { fields: empty.join(", ") }), true);
  }
  flowEseguiOParla();
});
$("flow-sorting").addEventListener("click", () => {
  flowSortingShown = !flowSortingShown;
  paintSorting();
});
$("f-csv-file").addEventListener("change", async () => {
  const file = $("f-csv-file").files[0];
  $("f-csv-file").value = "";
  if (!file) return;
  try {
    const bytes = await file.arrayBuffer();
    let text;
    try { text = new TextDecoder("utf-8", { fatal: true }).decode(bytes); } catch { text = new TextDecoder("windows-1252").decode(bytes); }
    fcsv = { ...parseCsv(text), name: file.name, text };
    velocitaCsv("f-", fcsv.rows.length);
    renderFcsvInfo();
  } catch (e) {
    setStatus(e.message, true);
  }
});
$("f-batch-run").addEventListener("click", runFlowBatch);
$("f-batch-stop").addEventListener("click", () => {
  if (fbatch.cancel) return fermaCorsa(fbatch.corsa);  // second click: the running rows too (a Loop can last minutes)
  fbatch.cancel = true;
  $("f-batch-stop").textContent = t("Stop at once");
  raccontaCorsa(fbatch.corsa, t("It stops when the running rows finish. Stop at once interrupts them."));
});
// the files are those of the last CSV run, even if another one is loaded now
const nomeRisultati = (est) => `${(fbatch.csv?.name || t("flow")).replace(/\.[^.]+$/, "")}_risultati.${est}`;  // it: file name
$("f-dl-csv").addEventListener("click", () => download(nomeRisultati("csv"), fbatchCsv(), "text/csv;charset=utf-8"));
$("f-dl-json").addEventListener("click", () => download(nomeRisultati("json"),
  JSON.stringify({ flow: fbatch.corsa.flow, rows: fbatch.results }, null, 2), "application/json"));
window.addEventListener("resize", () => { if (flowDraft && !$("flows-view").hidden) drawFlowWires(); });

