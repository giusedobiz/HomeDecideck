// ---------- live check (the program on the PC does it, same rules as the API)
let flowCheckSeq = 0;  // a response that left before the last change is about a flow that is gone: it is ignored
function scheduleFlowCheck() {
  flowCheckSeq++;
  clearTimeout(flowCheckTimer);
  flowCheckTimer = setTimeout(runFlowCheck, 350);
}
async function runFlowCheck() {
  if (!key || !flowDraft) return;
  const seq = ++flowCheckSeq;
  let check;
  try {
    check = (await e2eJson("POST", "/lmsnet/flows/check", draftForServer())).check;
  } catch (e) {
    check = { errors: [{ node: "", message: e.message }], warnings: [], infos: [] };
  }
  if (seq !== flowCheckSeq) return;
  flowCheck = check;
  renderFlowCheck();
  schedulePlan();  // memory and requests together: computed again only if the models used change
}
// the box of the check is above the canvas: if its height changes while a wire is pulled or a block is moved, the canvas
// slides under the mouse. During the drag it waits for the release (pointerHeld is in flussi-blocchi.js).
let flowCheckHeld = false;
for (const fine of ["pointerup", "pointercancel"]) {
  document.addEventListener(fine, () => {
    if (flowCheckHeld) { flowCheckHeld = false; setTimeout(renderFlowCheck, 0); }
  }, true);
}
function renderFlowCheck() {
  if (pointerHeld) { flowCheckHeld = true; return; }
  const box = $("flow-check"), c = flowCheck;
  box.textContent = "";
  for (const n of $("board").querySelectorAll(".fnode.has-error")) n.classList.remove("has-error");
  if (!c) return;
  for (const e of c.errors) {
    box.append(el("p", "err", e.message));
    $("board").querySelector(`.fnode[data-id="${e.node}"]`)?.classList.add("has-error");
  }
  for (const w of c.warnings) box.append(el("p", "warn", w.message));
  const modules = flowDraft.nodes.filter((n) => ["module", "http", "output", "parse", "llm"].includes(n.type) || TOOLS[n.type]).length;
  if (!c.errors.length && !c.warnings.length && modules) {
    box.append(el("p", "ok", t("No mismatch: every input receives a compatible value.")));
  }
  if (c.infos?.length) {
    const d = el("details");
    d.append(el("summary", "", t("What travels on the wires ({n})", { n: c.infos.length })));
    for (const i of c.infos) d.append(el("p", "", i.message));
    box.append(d);
  }
  $("flow-run").disabled = flowRunning || c.errors.length > 0 || !modules;
  $("flow-run-top").disabled = $("flow-run").disabled;
  $("f-batch-run").disabled = flowRunning || c.errors.length > 0 || !modules || fcsvMissing().length > 0;
}

