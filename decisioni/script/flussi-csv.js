// ---------- CSV for the flows: one row = one run, results saved on the PC
let fcsv = null, fbatch = { running: false, cancel: false, results: [], columns: [] };
function fcsvMissing() {
  return fcsv ? flowDraft.inputs.filter((f) => !fcsv.header.includes(f)) : [];
}
function renderFcsvInfo() {
  const show = !!fcsv;
  for (const id of ["f-batch-run", "f-batch-speed", "f-batch-par"]) $(id).hidden = !show;
  if (!show) { $("f-csv-info").textContent = ""; return; }
  const missing = fcsvMissing();
  $("f-csv-info").textContent = tn("{name}: {n} row, columns {columns}.", "{name}: {n} rows, columns {columns}.", fcsv.rows.length,
                                   { name: fcsv.name, columns: fcsv.header.join(", ") }) +
    (missing.length ? tn(" The field {fields} is missing.", " The fields {fields} are missing.", missing.length, { fields: missing.join(", ") }) : "");
  $("f-csv-info").classList.toggle("bad", missing.length > 0);
  $("f-batch-run").textContent = tn("Run on {n} row", "Run on {n} rows", fcsv.rows.length);
  renderFlowCheck();
}
// The results name the columns after the blocks and their outputs, with the stored (Italian) names: the files keep them, the
// table shows them like the canvas. [column, value] as they are shown
const COLUMN_WORDS = { stato: t("state"), salvato: t("saved##column") };  // columns that are not outputs
const STATE_WORDS = { eseguito: t("done##state"), saltato: t("skipped"), saltata: t("skipped##condition") };
function shownCell(flow, column, value) {
  if (language === "it" || flow.inputs.includes(column)) return [column, value];
  const [block, ...rest] = column.split("."), output = rest.join("."), [, base, twin = ""] = /^(.*?)(_\d+)?$/s.exec(block);
  const n = flow.nodes.find((x) => [block, base].includes(x.title || x.template)), title = n ? block : portName(base) + twin;
  if (n?.type === "module" && !(output in COLUMN_WORDS)) return [`${title}.${output}`, value];
  const words = !output || output in COLUMN_WORDS || value in STATE_WORDS ||  // a condition, a state or a yes/no; the texts stay as they are
    (value === "sì" && output !== "testo" && output !== "risposta");  // it: stored names
  const text = typeof value !== "string" ? value : value.startsWith("errore: ") ? t("error: {reason}", { reason: value.slice(8) })  // it: stored value
    : words ? STATE_WORDS[value] ?? portName(value) : value;
  return [output ? `${title}.${COLUMN_WORDS[output] ?? outputName(n || { type: "" }, output)}` : title, text];
}
function fbatchRow(entry) {
  if (!fbatch.columns.length && entry.result) {
    fbatch.columns = Object.keys(entry.result).filter((k) => !fbatch.csv.header.includes(k));
    const head = el("tr");
    for (const h of ["#", ...fbatch.csv.header, ...fbatch.columns.map((c) => shownCell(fbatch.corsa.flow, c)[0]), t("error")]) head.append(el("th", "", h));
    $("f-batch-table").tHead.replaceChildren(head);
  }
  tableRow("f-batch-table", "f-batch-more", entry, fbatch.csv.header, fbatch.columns.map((c) => {
    const v = entry.result?.[c];
    return typeof v === "number" ? decimal(v, 3) : shownCell(fbatch.corsa.flow, c, v ?? "")[1];
  }));
}
// long outputs of the tool blocks (longOutputs: text, HTML, screenshot of the Browser...): whole only in the highest row in
// CSV order, the one that ends up in flowLastRun when the CSV is over; shortened in the others, so 1000 screenshots do not
// stay in memory (the columns of the CSV already arrive short from the PC)
function fbatchLighten(entry) {
  if (!entry.nodes) return;
  const keep = fbatch.keep;
  if (keep && keep.index > entry.index) return shortenLong(entry.nodes);
  fbatch.keep = entry;
  if (keep) shortenLong(keep.nodes);
}
function shortenLong(nodes) {
  for (const [id, res] of Object.entries(nodes || {})) {
    const long = TOOLS[fbatch.corsa.flow.nodes.find((n) => n.id === id)?.type]?.longOutputs;
    if (!long || !res?.outputs) continue;
    for (const name of long) if (typeof res.outputs[name] === "string") res.outputs[name] = short(res.outputs[name]);
  }
}
function fbatchCsv() {
  const { header, delim } = fbatch.csv, cols = [...header, ...fbatch.columns, "errore"];  // it: column of the results file
  const lines = [cols.map((c) => csvCell(c, delim)).join(delim)];
  for (const r of fbatch.results) {
    const cells = [...header.map((h) => r.row[h]), ...fbatch.columns.map((c) => formatNumber(r.result?.[c] ?? "", delim)), r.error || ""];
    lines.push(cells.map((c) => csvCell(c, delim)).join(delim));
  }
  return "﻿" + lines.join("\r\n") + "\r\n";
}
async function runFlowBatch() {
  if (fbatch.running || !fcsv) return;
  const missing = fcsvMissing();
  if (missing.length) return setStatus(tn("The CSV does not have the field {fields}.", "The CSV does not have the fields {fields}.", missing.length,
                                          { fields: missing.join(", ") }), true);
  // everything needed is fixed now (also for the table and the files to download later): meanwhile something else can be opened
  const corsa = nuovaCorsa($("f-batch-speed").value === "anim"), animated = corsa.animata, dati = fcsv, nomeFlusso = $("flow-name").value.trim() || t("flow");
  fbatch = { running: true, cancel: false, results: [], columns: [], keep: null, corsa, csv: dati };
  flowRunning = true;
  $("f-batch-stop").hidden = false; $("f-batch-stop").textContent = t("Stop"); $("f-batch-progress").hidden = false; $("flow-run").disabled = $("flow-run-top").disabled = $("f-batch-run").disabled = true;
  $("f-batch-panel").hidden = false;
  $("f-batch-table").tHead.replaceChildren(); $("f-batch-table").tBodies[0].replaceChildren();
  $("f-dl-csv").disabled = true; $("f-dl-json").disabled = true; $("f-batch-saved").textContent = $("f-batch-more").textContent = "";
  const total = dati.rows.length, started = performance.now();
  const group = `csv:${dati.name}:${Date.now()}`;  // the rows of this CSV are a single entry in the history
  // with the animation one row at a time; at full speed several rows together in the parallel slots of the model
  const together = animated ? 1 : batchParallel($("f-batch-par").value, null, flowPlan?.max_rows);
  let errors = 0, next = 0, interrotte = 0, motore = 0;
  $("f-batch-progress").max = total; $("f-batch-progress").value = 0;
  const worker = async () => {
    while (next < total && !fbatch.cancel) {
      const i = next++, row = dati.rows[i];
      if (together === 1) raccontaCorsa(corsa, t("Row {n} of {total}", { n: i + 1, total }) + (errors ? tn(", {n} with an error", ", {n} with errors", errors) : ""));
      const entry = { index: i + 1, row };
      try {
        const inputs = Object.fromEntries(corsa.flow.inputs.map((f) => [f, row[f] ?? ""]));
        if (animated && corsaInVista(corsa)) { flowRunValues = { ...flowRunValues, ...inputs }; renderRunFields(); }
        const tag = { group, row: i + 1, area: corsa.area, signal: corsa.stop.signal };
        const final = together > 1 ? await runFlowQuiet(inputs, corsa.flow, corsa.immagini, tag) : await runFlowOnce(corsa, inputs, tag);
        entry.result = final.row;
        entry.nodes = final.nodes;
      } catch (e) {
        if (corsa.stop.signal.aborted) { interrotte++; break; }  // Stop at once: the row is not finished, it is not a result
        entry.error = e.message;
        errors++;
      }
      motore += corsa.durata;
      fbatch.results.push(entry);
      fbatchRow(entry);
      fbatchLighten(entry);
      $("f-batch-progress").value = fbatch.results.length;
      if (together > 1) raccontaCorsa(corsa, t("{n} of {total} rows, {together} at a time", { n: fbatch.results.length, total, together }) +
                                             (errors ? tn(", {n} with an error", ", {n} with errors", errors) : ""));
    }
  };
  await Promise.all(Array.from({ length: Math.min(together, total) }, worker));
  fbatch.results.sort((a, b) => a.index - b.index);  // the results file follows the order of the CSV
  const lastDone = fbatch.results.findLast((r) => r.nodes);
  const inVista = corsaInVista(corsa);
  if (interrotte) segnaInterrotti(corsa);
  if (together > 1 && inVista && lastDone) Object.assign(flowLastRun, lastDone.nodes);
  if (together > 1 && inVista) paintSaved(fbatch.results);  // Save results blocks: the last row written
  if (fbatch.results.some((r) => Object.values(r.nodes || {}).some((n) => n.saved))) outputsChanged();
  const done = fbatch.results.length;
  $("f-batch-progress").value = done;
  raccontaCorsa(corsa, (fbatch.cancel ? t("Stopped after {n} of {total} rows", { n: done, total }) : tn("Completed: {n} row", "Completed: {n} rows", done)) +
    ` in ${decimal((performance.now() - started) / 1000, 1)} s` + (animated ? t(" ({s} s without the animation)", { s: decimal(motore / 1000, 1) }) : "") +
    (interrotte ? tn(", one row interrupted", ", {n} rows interrupted", interrotte) : "") + (errors ? tn(", {n} with an error.", ", {n} with errors.", errors) : "."));
  fbatch.running = false; flowRunning = false;
  $("f-batch-stop").hidden = true;
  if (inVista && formaFlusso(flowDraft) === formaFlusso(corsa.flow)) {  // the counts are on these blocks and these wires
    flowSorting = computeSorting(fbatch.results, corsa.flow);
    flowSortingShown = true;
    paintSorting();
  }
  $("f-dl-csv").disabled = !done; $("f-dl-json").disabled = !done;
  renderFlowCheck();
  if (done) {
    try {
      const { saved } = await e2eJson("POST", "/lmsnet/save_csv", { name: `${nomeFlusso}_${dati.name.replace(/\.[^.]+$/, "")}`,
                                                                    input: dati.text, output: fbatchCsv() });
      $("f-batch-saved").textContent = t("Saved on the PC in {folder}: {files}.", { folder: saved.folder, files: saved.files.join(t(" and ")) });
      setStatus(t("Input and results saved in the csv folder of the PC."));
    } catch (e) {
      $("f-batch-saved").textContent = t("Not saved on the PC: {error}", { error: e.message });
    }
  }
}

