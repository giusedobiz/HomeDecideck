// ---------- run with an animation driven by the events of the engine
function renderRunFields() {
  // the values typed end up at once in flowRunValues: when drawing again the fields are not read again (it would erase the
  // values set by the code, for example the test ones of an example of the guide)
  $("run-fields").textContent = "";
  for (const field of flowDraft.inputs) {
    const label = el("label", "", field);
    const area = Object.assign(el("textarea"), { rows: 2, value: flowRunValues[field] ?? "" });
    area.dataset.field = field;
    area.addEventListener("input", () => { flowRunValues[field] = area.value; });
    label.append(area);
    $("run-fields").append(label);
  }
  // the hint about the fields is not needed if you talk into the microphone
  $("run-empty").hidden = flowDraft.inputs.length > 0 || (typeof flowUsaVoce === "function" && flowUsaVoce());
  if (typeof renderFlowFoto === "function") renderFlowFoto();  // photo for the run (flussi-foto.js)
  if (typeof renderFlowVoce === "function") renderFlowVoce();  // microphone for the Speech block (flussi-voce.js)
}
let flowSorting = null, flowSortingShown = false;
function answerLabel(answer) {
  if (!answer) return null;
  if (answer.type === "predicate") return answer.probability >= 0.5 ? "sì" : "no";
  if (answer.type === "choice") return answer.choice;
  if (answer.type === "score") return answer.probabilities?.[Math.round(answer.score || 0)]?.label ?? null;
  return null;
}
function computeSorting(results, flow) {
  const stats = { total: results.length, nodes: {}, links: flow.links.map(() => 0) };
  const tipi = Object.fromEntries(flow.nodes.map((n) => [n.id, n.type]));
  for (const r of results) {
    const nodes = r.nodes || {};
    for (const [id, res] of Object.entries(nodes)) {
      const n = stats.nodes[id] ||= { done: 0, skipped: 0, error: 0, outputs: {} };
      n[res.status === "done" ? "done" : res.status === "skipped" ? "skipped" : "error"]++;
      if (res.status !== "done") continue;
      if ("result" in res || "branch" in res) {  // condition or Switch: rows per branch
        const key = branchOf(res);
        (n.outputs.__branch ||= {})[key] = (n.outputs.__branch[key] || 0) + 1;
      }
      for (const [name, answer] of Object.entries(res.answers || {})) {
        const label = answerLabel(answer);
        if (label != null) (n.outputs[name] ||= {})[label] = (n.outputs[name][label] || 0) + 1;
      }
      for (const [name, value] of Object.entries(res.outputs || {})) {  // HTTP request: codes, yes/no, extracted values
        const type = tipi[id];  // long texts: no counts
        if (name === "risposta" || name === "avviso" || (name === "testo" && type === "llm")) continue;  // it: stored names
        if (TOOLS[type]?.longOutputs?.includes(name)) continue;  // e.g. text, HTML and screenshot of the Browser
        const label = short(value, 40);
        (n.outputs[name] ||= {})[label] = (n.outputs[name][label] || 0) + 1;
      }
    }
    flow.links.forEach((l, i) => {
      const a = nodes[l.from], b = nodes[l.to];
      if (a?.status !== "done") return;
      if (l.input === GATE ? branchOf(a) === l.output : b?.status === "done") stats.links[i]++;
    });
  }
  return stats;
}
function miniBars(counts, total, shown = (label) => label) {
  const box = el("div", "mini");
  for (const [label, count] of Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 5)) {
    const row = el("div"), bar = el("i"), fill = el("b");
    fill.style.width = `${Math.round((count / total) * 100)}%`;
    bar.append(fill);
    row.append(el("span", "", shown(label)), bar, el("span", "", String(count)));
    row.title = t("{label}: {n} of {total} ({percent}%)", { label: shown(label), n: count, total, percent: Math.round((count / total) * 100) });
    box.append(row);
  }
  return box;
}
function paintSorting() {
  for (const old of $("board").querySelectorAll(".fnode-count, .mini")) old.remove();
  $("flow-sorting").hidden = !flowSorting;
  $("flow-sorting").textContent = flowSortingShown ? t("Hide the routing") : t("Show the routing");
  if (flowSorting && flowSortingShown) {
    for (const box of $("board").querySelectorAll(".fnode")) {
      const n = flowSorting.nodes[box.dataset.id];
      if (!n) continue;
      const parts = [t("{n} done##rows", { n: n.done })];
      if (n.skipped) parts.push(t("{n} skipped", { n: n.skipped }));
      if (n.error) parts.push(tn("{n} with an error", "{n} with errors", n.error));
      box.querySelector(".fnode-head strong").after(el("span", "fnode-count", parts.join(", ")));
      for (const row of box.querySelectorAll(".prow[data-output]")) {
        const name = row.dataset.output, node = flowNode(box.dataset.id), branch = isBranchSource(node);
        const counts = branch ? { [name]: n.outputs.__branch?.[name] || 0 } : n.outputs[name];
        if (counts) row.after(miniBars(counts, Math.max(n.done, 1), (label) => branch ? outputName(node, label) : valueName(node.id, name, label)));
      }
    }
  }
  drawFlowWires();
}
function resetFlowRun() {
  flowFlowing.clear(); flowLive.clear();
  for (const id of Object.keys(flowLastRun)) delete flowLastRun[id];
  for (const n of $("board").querySelectorAll(".fnode")) n.classList.remove("active", "running", "skipped", "failed");
  for (const r of $("board").querySelectorAll(".prow .res")) r.textContent = "";
  for (const r of $("board").querySelectorAll(".branch-on")) r.classList.remove("branch-on");
  for (const r of $("board").querySelectorAll(".fnode-note")) r.remove();
  for (const box of $("board").querySelectorAll(".fnode")) TOOLS[flowNode(box.dataset.id)?.type]?.paint?.(box, null);
  drawFlowWiresSoon();
}
function nodeNote(box, text) {
  // why a block was skipped or failed, written under its heading
  box.querySelector(".fnode-note")?.remove();
  box.querySelector(".fnode-head").after(el("p", "fnode-note", text));
}
function httpCell(name, value) {
  if (value == null) return "";
  if (name === "risposta") return t("{n} char.", { n: decimal(String(value).length, 0) });  // it: output name
  return short(name === "ok" ? portName(value) : value, 18);
}
function llmCell(name, value) {
  if (value == null) return "";
  return name === "testo" ? t("“{text}”", { text: short(String(value).replace(/\s+/g, " "), 14) }) : String(value);  // it: output name
}
function linksInto(id) {
  return flowDraft.links.map((l, i) => [l, i]).filter(([l]) => l.to === id).map(([, i]) => i);
}
// Save results block: which row went to which file
function savedText(res) {
  return res?.status === "done" && res.saved ? t("row {n} saved in {file}", { n: decimal(res.saved.rows, 0), file: res.saved.file }) : "";
}
function paintSaved(results) {
  // after a CSV at full speed: for every block the last row written (the events did not pass through the canvas)
  for (const r of results || []) {
    for (const [id, res] of Object.entries(r.nodes || {})) {
      if (res.saved && !(flowLastRun[id]?.saved?.rows >= res.saved.rows)) flowLastRun[id] = res;
    }
  }
  for (const n of flowDraft.nodes.filter((n) => n.type === "output")) {
    const res = $("board").querySelector(`.fnode[data-id="${n.id}"] .prow.saved .res`);
    if (res) res.textContent = savedText(flowLastRun[n.id]);
  }
}
async function applyFlowEvent(ev, corsa) {
  if (ev.status !== "running") corsa.esiti[ev.id] = ev;
  if (!corsaInVista(corsa)) return;  // another flow is open: its blocks can have the same ids
  const box = $("board").querySelector(`.fnode[data-id="${ev.id}"]`);
  const incoming = linksInto(ev.id);
  if (ev.status === "running") {
    box?.classList.add("active", "running");
    for (const i of incoming) flowFlowing.add(i);
    drawFlowWiresSoon();
    return pausaCorsa(corsa, 260);
  }
  box?.classList.remove("running");
  flowLastRun[ev.id] = ev;
  for (const i of incoming) { flowFlowing.delete(i); if (ev.status === "done") flowLive.add(i); }
  if (ev.status === "done" && ev.saved) {
    const res = box?.querySelector(".prow.saved .res");
    if (res) res.textContent = savedText(ev);
  } else if (ev.status === "done" && ev.answers) {
    for (const row of box?.querySelectorAll(".prow[data-output]") || []) {
      row.querySelector(".res").textContent = cellSummary(ev.answers[row.dataset.output]);
    }
  } else if (ev.status === "done" && ev.outputs) {  // HTTP request, Read the response or LLM
    const type = flowNode(ev.id)?.type;
    if (ev.outputs.avviso && box) nodeNote(box, ev.outputs.avviso);  // e.g. HTTP response longer than 1 MB, cut
    for (const row of box?.querySelectorAll(".prow[data-output]") || []) {
      const v = ev.outputs[row.dataset.output];
      row.querySelector(".res").textContent = TOOLS[type] ? (v == null ? "" : TOOLS[type].cell(row.dataset.output, v))
        : type === "parse" ? (v == null ? "" : short(valueName(ev.id, row.dataset.output, v), 18)) : type === "llm" ? llmCell(row.dataset.output, v) : httpCell(row.dataset.output, v);
    }
    if (box) TOOLS[type]?.paint?.(box, ev);  // e.g. the thumbnail of the screenshot of the Browser
  } else if (ev.status === "done" && ("result" in ev || "branch" in ev)) {  // condition or Switch: the branch taken
    box?.querySelector(`.prow[data-output="${CSS.escape(branchOf(ev))}"]`)?.classList.add("branch-on");
    if (ev.avviso && box) nodeNote(box, ev.avviso);  // e.g. ≥ on a text that is not a number: it counts as false
  } else if (ev.status === "skipped") {
    box?.classList.add("skipped");
    if (box) nodeNote(box, t("Skipped: {reason}.", { reason: ev.reason }));
  } else if (ev.status === "error") {
    box?.classList.add("failed");
    if (box) nodeNote(box, t("Error: {reason}", { reason: ev.reason }));
  }
  drawFlowWiresSoon();
  if (!ev.values) await pausaCorsa(corsa, ev.status === "done" ? 220 : 120);  // values: the Input, which does no work
  box?.classList.remove("active");
}
async function runFlowOnce(corsa, inputs, tag) {
  if (corsaInVista(corsa)) resetFlowRun();
  let chain = Promise.resolve(), final = null, failure = null;
  const inizio = performance.now();
  Object.assign(corsa, { esiti: {}, finita: false, salta: false, resto: CODA_MS });
  try {
    await e2eStream("POST", "/lmsnet/run_flow", { flow: corsa.flow, inputs, images: corsa.immagini, ...corsa.voce }, (ev) => {
      if (ev.event === "error") failure = ev.message;
      if (ev.event === "done") { final = ev; corsa.finita = true; }
      if (ev.event === "node") corsa.coda++;
      corsa.sveglia?.();
      if (ev.event !== "node") return;
      chain = chain.then(() => { corsa.coda--; return applyFlowEvent(ev, corsa); });
    }, { ...tag, area: corsa.area, signal: corsa.stop.signal });
  } finally {
    corsa.durata = performance.now() - inizio;  // the real time: the animation can finish a moment later
    await chain;
  }
  if (failure || !final) throw new Error(failure || t("The run stopped before the end."));
  return final;
}
async function runFlowQuiet(inputs, flow, immagini = flowFotoImmagini(), tag) {
  // without animation: for the rows of the CSV run in parallel and for trying an HTTP request
  let final = null, failure = null;
  // eventi: false = the outcomes of the blocks only once, in the final summary
  await e2eStream("POST", "/lmsnet/run_flow", { flow, inputs, images: immagini, eventi: false }, (ev) => {
    if (ev.event === "error") failure = ev.message;
    if (ev.event === "done") final = ev;
  }, tag);
  if (failure) throw new Error(failure);
  return final;
}
async function tryBlock(node, button, out) {
  // tries the block alone (HTTP request, LLM or a tool with vars and tryText, like Browser): the values of the last run,
  // otherwise those of the Run section or the fixed ones
  const llm = node.type === "llm", tool = TOOLS[node.type];
  const vars = tool ? tool.vars(node) : llm ? llmVars(node) : httpVars(node), last = flowLastRun[node.id]?.variables || {}, values = {}, empty = [];
  const typed = (field) => $("run-fields").querySelector(`textarea[data-field="${field}"]`)?.value ?? flowRunValues[field];
  for (const v of vars) {
    const src = sourceOf(node.id, v);
    let value = last[v];
    if (value == null && src && flowNode(src.from)?.type === "start") value = typed(src.output);
    else if (value == null && !src) value = String(node.values?.[v] ?? "").trim() ? node.values[v] : typed(v);
    if (value == null || value === "") empty.push(v);
    values[v] = value ?? "";
  }
  const mini = { name: `${t("try##flow name")}_${tool ? node.type : llm ? "llm" : "http"}`, inputs: vars,
                 nodes: [{ id: "start", type: "start", x: 0, y: 0 }, { ...node, id: "h", x: 300, y: 0 }],
                 links: vars.map((v) => ({ from: "start", output: v, to: "h", input: v })) };
  if (tryRunning.has(node)) return;  // one try at a time per block, even if it was drawn again in the meantime
  tryRunning.add(node);
  // the block can be drawn again while the try is running: button and message are found again every time
  const live = (sel) => (flowDraft?.nodes.includes(node) ? $("board").querySelector(`.fnode[data-id="${node.id}"] ${sel}`) : null);
  const say = (text, bad = false) => { const o = live(".http-try") || out; o.textContent = text; o.classList.toggle("bad", bad); };
  const setBusy = (on) => { const b = live(".prow.try button") || button; b.disabled = on; };
  setBusy(true);
  say(tool ? tool.tryBusy || t("Trying...") : llm ? t("The model is writing...") : t("Request in progress..."));
  try {
    const res = (await runFlowQuiet(values, mini)).nodes.h;
    if (res.status !== "done") throw new Error(res.reason || (tool ? t("block not run") : llm ? t("text not written") : t("request not run")));
    if (!flowDraft?.nodes.includes(node)) return;  // another flow was opened: the result does not go on one of its blocks
    flowLastRun[node.id] = res;
    const empties = empty.length ? t(". Empty: {names}", { names: empty.join(", ") }) : "";
    if (tool) {
      say(tool.tryText(res) + empties);
    } else if (llm) {
      say(t("{model}: {n} tokens, “{text}”", { model: res.request?.model || "LLM", n: decimal(res.outputs.token, 0), text: short(res.outputs.testo, 220) }) + empties);
    } else {
      const extra = Object.entries(res.outputs).filter(([k]) => !(k in HTTP_OUT)).map(([k, v]) => `${k} = ${short(v, 30)}`);
      say(t("Response {status}, ok {ok}, {n} characters", { status: res.outputs.status, ok: portName(res.outputs.ok), n: decimal(res.outputs.risposta.length, 0) }) +
          (extra.length ? `; ${extra.join(", ")}` : "") + empties);
    }
    const box = $("board").querySelector(`.fnode[data-id="${node.id}"]`);
    for (const row of box?.querySelectorAll(".prow[data-output]") || []) {
      const v = res.outputs[row.dataset.output];
      row.querySelector(".res").textContent = tool ? (v == null ? "" : tool.cell(row.dataset.output, v))
        : llm ? llmCell(row.dataset.output, v) : httpCell(row.dataset.output, v);
    }
    if (box) tool?.paint?.(box, res);
  } catch (e) {
    say(e.message, true);
  } finally {
    tryRunning.delete(node);
    setBusy(false);
  }
}
const tryRunning = new Set();
async function runFlowManual() {
  if (flowRunning) return;
  renderRunFields();
  const inputs = Object.fromEntries(flowDraft.inputs.map((f) => [f, flowRunValues[f] ?? ""]));
  const corsa = nuovaCorsa(true);
  flowRunning = true; $("flow-run").disabled = $("flow-run-top").disabled = true; $("flow-run").textContent = t("Running...");
  $("flow-stats").textContent = "";
  mostraFerma(corsa);
  try {
    const final = await runFlowOnce(corsa, inputs);
    raccontaFine(corsa, final);
    if (Object.values(final.nodes).some((n) => n.saved)) outputsChanged();
  } catch (e) {
    if (corsa.stop.signal.aborted) raccontaFermata(corsa);
    else setStatus((corsaInVista(corsa) ? "" : t("Flow {name}: ", { name: corsa.flow.name })) + e.message, true);
  } finally {
    mostraFerma(null);
    flowRunning = false; $("flow-run").textContent = t("Run the flow");
    renderFlowCheck();
  }
}

