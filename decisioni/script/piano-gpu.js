// ---------- GPU memory and parallel requests: for a flow or a module, the models it uses, whether they fit together in
// the GPU and how many rows of a CSV it can run together (the program on the PC computes it: /lmsnet/plan)
let flowPlan = null, flowPlanKey = "", planTimer = 0, modulePlanKey = "", modulePlan = null;
let flowPlanSeq = 0, modulePlanSeq = 0, planUnsupported = false;  // responses overtaken by a newer one: they are ignored
const gbText = (mib) => `${decimal(mib / 1024, 1)} GB`;
// the program on the PC is a version without /lmsnet/plan (it answers 403): no box and no new requests
const planRefused = (e) => e.status === 403 ||
  e.message === t("Request not allowed: only decision models and saved modules are accepted.");

function planModels() {
  // the models asked for by the blocks: it is computed again only if they change (not at every letter written in a prompt)
  // also the blocks with a model on the PC (gpu: true in their TOOLS: Forecast, Depth, Brain activity...): they take the GPU
  // like the ones of LM Studio
  // and the blocks with a body flow (Loop, Video): the PC counts the models of the body too
  return JSON.stringify(flowDraft.nodes.filter((n) => ["module", "llm"].includes(n.type) || TOOLS[n.type]?.gpu || n.body_flow)
    .map((n) => [n.type, n.model || (n.type === "module" ? templates[n.template]?.model || "" : n.scena || ""),
                 n.template || n.body_flow || ""]));
}
function schedulePlan() {
  clearTimeout(planTimer);
  planTimer = setTimeout(() => refreshFlowPlan(), 600);
}
async function refreshFlowPlan(force = false) {
  if (!key || !flowDraft || planUnsupported) return;
  const models = planModels();
  if (!force && models === flowPlanKey) return;
  const seq = ++flowPlanSeq;
  flowPlanKey = models;
  if (models === "[]") { flowPlan = null; return renderPlan($("flow-plan"), null); }
  $("flow-plan").hidden = false;
  $("flow-plan").replaceChildren(el("p", "fine", t("Computing the GPU memory...")));
  let plan;
  try {
    plan = (await e2eJson("POST", "/lmsnet/plan", { flow: draftForServer() })).plan;
  } catch (e) {
    if (seq !== flowPlanSeq) return;
    flowPlan = null;
    if (planRefused(e)) { planUnsupported = true; return renderPlan($("flow-plan"), null); }
    // no new attempts at every change: it tries again when the models change or with Recalculate
    const again = el("button", "quiet", t("Recalculate"));
    again.type = "button";
    again.addEventListener("click", () => refreshFlowPlan(true));
    $("flow-plan").replaceChildren(el("p", "fine bad", t("Memory not computed: {error}", { error: e.message })), again);
    return;
  }
  if (seq !== flowPlanSeq) return;  // the models have changed in the meantime: the newer request counts
  flowPlan = plan;
  renderPlan($("flow-plan"), flowPlan);
}

function renderPlan(box, plan) {
  box.textContent = "";
  box.hidden = !plan;
  if (!plan) return;
  const head = el("div", "plan-head");
  const again = el("button", "quiet", t("Recalculate"));
  again.type = "button";
  again.addEventListener("click", () => refreshFlowPlan(true));
  head.append(el("h3", "", t("GPU memory and parallel requests")), again);
  box.append(head);
  const table = el("table", "plan-table"), top = el("tr");
  for (const h of [t("model"), t("used by"), t("memory"), t("parallel"), t("rows together")]) top.append(el("th", "", h));
  table.append(top);
  for (const r of plan.models) {
    const tr = el("tr", r.missing ? "missing" : "");
    const name = el("td"), pc = r.provider === "pc", cloud = !pc && r.provider !== "lmstudio";
    name.append(el("b", "", r.id), el("span", "fine", pc ? (r.processo ? t(" separate process") : t(" in the program"))
      : cloud ? t(" in the cloud") : r.kind === "llm" ? " LLM" : ""));
    const memory = cloud ? t("in the cloud") : r.missing ? t("not downloaded")
      : r.memory_mib ? `${gbText(r.memory_mib)} (${portName(r.memory_source)})` : "?";
    tr.append(name, el("td", "", r.uses.join(", ")), el("td", "num", memory), el("td", "num", pc ? "1" : r.slots ?? "?"),
              el("td", "num", pc ? "–" : r.max_rows ?? "?"));
    const measured = r.memory_source === "misurata";  // it: stored value
    tr.title = cloud ? (r.provider === "inception" ? t("Runs in the cloud of Inception: no memory on the PC.") : t("Runs in the cloud: no memory on the PC."))
      : pc && r.processo ? (r.loaded ? t("Runs in a separate process on the GPU only while it analyzes (now): when it finishes, the memory is free again.")
                                     : t("Runs in a separate process on the GPU only while it analyzes: when it finishes, the memory is free again.")) +
          (measured ? t(" The memory is the one measured in this session (peak and CUDA context).") : t(" The memory is estimated: it becomes measured at the first use."))
      : pc ? (r.loaded ? t("Runs inside the program (PyTorch) on the GPU: in memory now.") : t("Runs inside the program (PyTorch) on the GPU: it loads at the first use.")) +
          (measured ? t(" The memory is the one measured in this session (weights and peak).") : t(" The memory is estimated: it becomes measured at the first use."))
      : (r.loaded ? t("In memory now, context {n}.", { n: r.context || "?" }) : t("To load, context {n}.", { n: r.context || "?" })) +
          (measured ? t(" The memory is the one measured the last time it was loaded this way.") : t(" The memory is estimated: it becomes measured at the first load."));
    table.append(tr);
  }
  box.append(table);
  if (plan.gpu) {
    const share = Math.min(1, plan.needed_mib / Math.max(1, plan.gpu.available_mib));
    const meter = el("div", `plan-meter ${plan.fits ? "ok" : "over"}`), fill = el("i");
    fill.style.width = `${Math.round(share * 100)}%`;
    meter.append(fill);
    meter.title = t("{needed} needed, {available} available (GPU {total}, other programs {other})",
                    { needed: gbText(plan.needed_mib), available: gbText(plan.gpu.available_mib), total: gbText(plan.gpu.total_mib), other: gbText(plan.gpu.other_mib) });
    box.append(meter);
  }
  for (const note of plan.notes) box.append(el("p", plan.fits === false && note === plan.warning ? "warn" : "fine", note));
  if (plan.max_rows) {
    box.append(el("p", "plan-rows", t("At most {n} rows of the CSV together (limit: {limit}). “Rows together: automatic” uses this number.",
                                      { n: plan.max_rows, limit: plan.bottleneck })));
  }
}

// single module: a line below the chosen model
async function refreshModulePlan() {
  const box = $("model-plan"), model = $("model").value;
  if (!key || !model || planUnsupported) { box.textContent = ""; box.classList.remove("bad"); return; }
  if (model === modulePlanKey) return;
  modulePlanKey = model;
  const seq = ++modulePlanSeq;
  box.classList.remove("bad");
  box.textContent = t("Computing the memory...");
  let plan;
  try {
    plan = (await e2eJson("POST", "/lmsnet/plan", { template: currentTemplate || null, model })).plan;
  } catch (e) {
    if (seq !== modulePlanSeq) return;  // error of an overtaken request: it does not erase the new one
    if (planRefused(e)) planUnsupported = true;
    modulePlan = null;
    box.textContent = "";
    return;
  }
  if (seq !== modulePlanSeq || $("model").value !== model) return;
  modulePlan = plan;
  const r = plan.models[0];
  if (!r) return;
  box.classList.toggle("bad", plan.fits === false || r.missing || r.allowed === false);
  if (r.allowed === false) {
    box.textContent = t("This model is not among the ones the PC allows: the evaluation will give an error.");
    return;
  }
  if (r.provider !== "lmstudio") {
    box.textContent = tn("In the cloud: no memory on the PC. {n} evaluation at a time.", "In the cloud: no memory on the PC. Up to {n} evaluations together.", r.slots);
    return;
  }
  const memory = r.missing ? t("not downloaded") : r.memory_mib ? `${gbText(r.memory_mib)} (${portName(r.memory_source)})` : t("memory ?");
  const available = modulePlan.gpu && gbText(modulePlan.gpu.available_mib);
  const fit = modulePlan.gpu ? (modulePlan.fits ? t(", it fits ({available} available)", { available })
                                                : t(", it does NOT fit ({available} available)", { available })) : "";
  box.textContent = tn("GPU memory: {memory}{fit}. {n} evaluation at a time.", "GPU memory: {memory}{fit}. Up to {n} evaluations together.", r.slots ?? "?", { memory, fit });
}
