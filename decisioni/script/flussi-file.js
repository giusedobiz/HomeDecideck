// ---------- files saved on the PC by the Save results blocks (risultati folder), downloaded through the encrypted channel
function sizeText(bytes) {
  return bytes < 1024 ? tn("{n} byte", "{n} bytes", bytes) : bytes < 1048576 ? `${decimal(bytes / 1024, 1)} KB` : `${decimal(bytes / 1048576, 1)} MB`;
}
async function refreshOutputs() {
  const list = $("f-outputs-list"), note = $("f-outputs-note");
  note.textContent = t("Reading from the PC...");
  try {
    const { files } = await e2eJson("GET", "/lmsnet/outputs");
    list.textContent = "";
    for (const f of files) {
      const item = el("li"), info = el("span", "out-info");
      const rows = f.rows == null ? t("rows not readable") : tn("{n} row", "{n} rows", f.rows, { n: decimal(f.rows, 0) });
      info.append(nameEl("tpl-name", f.name), el("span", "tpl-desc", t("{rows}, {size}, modified {when}", { rows, size: sizeText(f.size), when: f.modified })));
      const get = el("button", "", t("Download")), del = el("button", "quiet", t("Delete"));
      get.type = del.type = "button";
      get.setAttribute("aria-label", t("Download {name}", { name: f.name }));
      del.setAttribute("aria-label", t("Delete {name} from the PC", { name: f.name }));
      get.addEventListener("click", () => downloadOutput(f.name, get));
      del.addEventListener("click", () => deleteOutput(f.name));
      const actions = el("span", "out-actions");
      actions.append(get, del);
      item.append(info, actions);
      list.append(item);
    }
    note.textContent = files.length ? "" : t("No files yet: add the Save results block to a flow and run it.");
  } catch (e) {
    note.textContent = e.message;
  }
}
async function downloadOutput(name, button) {
  button.disabled = true;
  try {
    const { content } = await e2eJson("POST", "/lmsnet/outputs/read", { name });
    const isCsv = name.endsWith(".csv");  // BOM: Excel reads the accents
    download(name, isCsv ? "﻿" + content : content, isCsv ? "text/csv;charset=utf-8" : "application/x-ndjson;charset=utf-8");
    setStatus(t("{name} downloaded.", { name }));
  } catch (e) {
    setStatus(e.message, true);
  } finally {
    button.disabled = false;
  }
}
async function deleteOutput(name) {
  if (!confirm(t("Delete {name} from the PC? The saved rows will be lost.", { name }))) return;
  try {
    await e2eJson("POST", "/lmsnet/outputs/delete", { name });
    setStatus(t("{name} deleted from the PC.", { name }));
    refreshOutputs();
  } catch (e) {
    setStatus(e.message, true);
  }
}
function outputsChanged() {
  if ($("f-outputs").open) refreshOutputs();
}
$("f-outputs").addEventListener("toggle", () => { if ($("f-outputs").open) refreshOutputs(); });
$("f-outputs-refresh").addEventListener("click", refreshOutputs);
// the blocks without a file name use the name of the flow: the title follows the name
$("flow-name").addEventListener("change", () => { if (flowDraft?.nodes.some((n) => n.type === "output" && !n.file)) renderFlowSoon(); });
