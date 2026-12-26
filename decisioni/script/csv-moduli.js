// ---------- CSV of variables: one evaluation per row, with animation and results file
let csvData = null, batch = { running: false, cancel: false, results: [], questions: [] };
const flowing = new Set();
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function parseCsv(text) {
  text = text.replace(/^\uFEFF/, "");
  const first = text.split(/\r?\n/, 1)[0];
  const count = (ch) => first.split(ch).length - 1;
  const delim = [";", ",", "\t"].sort((a, b) => count(b) - count(a))[0];
  const rows = [];
  let row = [], field = "", quoted = false, inizio = true;  // quotes enclose only at the start of the cell: monitor 27" is text
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') quoted = false;
      else field += c;
    } else if (c === '"' && inizio) { quoted = true; inizio = false; }
    else if (c === delim) { row.push(field); field = ""; inizio = true; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(field); rows.push(row); row = []; field = ""; inizio = true;
    } else { field += c; inizio = false; }
  }
  if (field !== "" || row.length) { row.push(field); rows.push(row); }
  const filled = rows.filter((r) => r.some((v) => v.trim() !== ""));
  if (filled.length < 2) throw new Error(t("The CSV must have a row with the names of the columns and at least one row of data."));
  const header = filled.shift().map((h) => h.trim());
  return { delim, header, rows: filled.map((r) => Object.fromEntries(header.map((h, i) => [h, r[i] ?? ""]))) };
}
function csvMissing() {
  return csvData ? variableNames(editorTexts()).filter((v) => !csvData.header.includes(v)) : [];
}
function renderCsvInfo() {
  if (!csvData) {
    $("csv-info").textContent = t("A CSV with one column per variable: every row becomes an evaluation.");
    $("csv-info").classList.remove("bad");
    $("csv-clear").hidden = true; $("batch-box").hidden = true;
    scheduleWires();
    return;
  }
  const missing = csvMissing();
  const unusable = csvData.header.filter((h) => !VAR_NAME_RE.test(h));
  $("csv-info").textContent = tn("{name}: {n} row, columns {list}.", "{name}: {n} rows, columns {list}.", csvData.rows.length,
                                 { name: csvData.name, list: csvData.header.join(", ") }) +
    (unusable.length ? t(" Columns that cannot be used as variables: {list}.", { list: unusable.join(", ") }) : "") +
    (missing.length ? t(" Missing columns: {list}.", { list: missing.join(", ") }) : "");
  $("csv-info").classList.toggle("bad", missing.length > 0);
  $("csv-clear").hidden = false; $("batch-box").hidden = false;
  $("batch-run").textContent = tn("Run on {n} row", "Run on {n} rows", csvData.rows.length);
  $("batch-run").disabled = missing.length > 0 || batch.running;
  scheduleWires();
}
function fillVarFields(values) {
  for (const field of $("vars").querySelectorAll("textarea")) {
    if (!(field.dataset.var in values)) continue;
    field.value = values[field.dataset.var];
    varValues[field.dataset.var] = field.value;
    field.classList.add("changed");
    setTimeout(() => field.classList.remove("changed"), 450);
  }
}
async function pulse(nodes, keys, ms) {
  for (const n of nodes) n.classList.add("active");
  for (const k of keys) flowing.add(k);
  scheduleWires();
  await sleep(ms);
  for (const n of nodes) n.classList.remove("active");
  for (const k of keys) flowing.delete(k);
  scheduleWires();
}

// columns of the results file: the columns of the CSV, then the result for every question
// every column: [heading, question it refers to, how to read the value from the answer, is it a number?]
function outputColumns(questions) {
  const cols = [];
  for (const q of questions) {
    const add = (name, pick, numeric) => cols.push([name, q.name, pick, numeric]);
    if (q.type === "predicate") add(q.name, (a) => a.probability, true);
    else if (q.type === "choice") {
      add(q.name, (a) => a.choice, false);
      add(`${q.name}_confidenza`, (a) => a.confidence, true);  // it: column of the results file, like in the client
      if (q.choices.length <= 10) q.choices.forEach((c, i) => add(`${q.name}_${c.value}`, (a) => a.probabilities?.[i]?.probability, true));
    } else {
      add(q.name, (a) => a.score, true);
      add(`${q.name}_livello`, (a) => a.probabilities?.[Math.round(a.score || 0)]?.label, false);  // it: column of the results file
      add(`${q.name}_confidenza`, (a) => a.confidence, true);  // it: column of the results file
      q.levels.forEach((l, i) => add(`${q.name}_${l.label}`, (a) => a.probabilities?.[i]?.probability, true));
    }
  }
  return cols;
}
const withErrors = (n) => n ? tn(", {n} with an error", ", {n} with errors", n) : "";
function cellSummary(answer) {
  if (!answer) return "";
  if (answer.type === "predicate") return percent(answer.probability);
  if (answer.type === "choice") return `${answer.choice} (${percent(answer.confidence)})`;
  if (answer.type === "score") return `${decimal(answer.score)} ${answer.probabilities?.[Math.round(answer.score || 0)]?.label ?? ""}`;
  return answer.type;
}
const TABLE_LIMIT = 500;
// a row in the results table (modules and flows): only the first TABLE_LIMIT; the scroll to the bottom once per frame,
// because every time the browser computes the whole table again
const daScorrere = new Set();
function tableRow(table, more, entry, header, cells) {
  if (entry.index > TABLE_LIMIT) {
    $(more).textContent = t("The table shows the first {n} rows; the downloaded file holds all of them.", { n: TABLE_LIMIT });
    return;
  }
  const tr = el("tr", "fresh");
  tr.append(el("td", "num", String(entry.index)));
  for (const h of header) {
    const td = el("td", "", entry.row[h]);
    td.title = entry.row[h];
    tr.append(td);
  }
  for (const c of cells) tr.append(el("td", "num", c));
  tr.append(el("td", "err", entry.error || ""));
  $(table).tBodies[0].append(tr);
  requestAnimationFrame(() => requestAnimationFrame(() => tr.classList.remove("fresh")));
  const wrap = $(table).parentElement;  // only the table scrolls: the page stays on the animation of the nodes
  if (daScorrere.has(wrap)) return;
  daScorrere.add(wrap);
  requestAnimationFrame(() => { daScorrere.delete(wrap); wrap.scrollTop = wrap.scrollHeight; });
}
// with many rows the animation is only a wait: above CSV_ANIMATO_MAX it starts at maximum speed, unless the user has made
// a choice (prefisso: "" modules, "f-" flows)
const CSV_ANIMATO_MAX = 20;
function velocitaCsv(prefisso, righe) {
  const velocita = $(`${prefisso}batch-speed`);
  if (!velocita.dataset.scelta) velocita.value = righe > CSV_ANIMATO_MAX ? "fast" : "anim";
  $(`${prefisso}batch-par`).disabled = velocita.value === "anim";  // several rows together only without animation
}
function startTable(questions) {
  const head = el("tr");
  for (const h of ["#", ...batch.header, ...questions.map((q) => q.name), t("error##column")]) head.append(el("th", "", h));
  $("batch-table").tHead.replaceChildren(head);
  $("batch-table").tBodies[0].replaceChildren();
  $("batch-more").textContent = "";
  $("batch-panel").hidden = false;
  $("dl-csv").disabled = true; $("dl-json").disabled = true; $("save-pc").disabled = true;
  $("batch-saved").textContent = "";
}
function appendRow(entry) {
  tableRow("batch-table", "batch-more", entry, batch.header, batch.questions.map((q, i) => cellSummary(entry.answers?.[i])));
}
function setBatchUi(running) {
  batch.running = running;
  if (running) $("batch-goto").hidden = true;
  $("batch-run").disabled = running || csvMissing().length > 0;
  $("batch-stop").hidden = !running;
  $("evaluate").disabled = running;
  $("csv-file").disabled = running;
  $("csv-clear").disabled = running;
}

async function runBatch() {
  if (batch.running || !csvData) return;
  flushDecisionText();
  let plan;
  try { plan = buildPlan(); } catch (e) { return setStatus(e.message, true); }
  const missing = csvMissing();
  if (missing.length) return setStatus(t("Columns missing from the CSV: {list}.", { list: missing.join(", ") }), true);
  const vars = variableNames(editorTexts());
  const animated = $("batch-speed").value === "anim" && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  // all that is needed is fixed now (for the table and the files to download later too): meanwhile something else can be opened
  const { rows, header, name: source } = csvData, area = currentArea, aperto = editorAperto;
  const inVista = () => aperto === editorAperto;  // the editor still has this module: animation and answers go there
  batch = { running: true, cancel: false, results: [], questions: plan.questions, model: plan.model, header,
            template: $("tpl-name").value.trim(), source, delim: csvData.delim, inputText: csvData.text };
  setBatchUi(true);
  startTable(plan.questions);
  const total = rows.length, started = performance.now();
  const group = `csv:${source}:${Date.now()}`;  // in the history the rows of this CSV are together
  const qBoxes = () => (inVista() ? [...$("questions").children] : []);
  const qKeys = () => qBoxes().map((_, i) => `model-q${i}`);
  // with the animation one row at a time; at maximum speed several rows together in the parallel slots of the model
  const together = animated ? 1 : batchParallel($("batch-par").value, plan.model);
  let errors = 0, next = 0, working = 0;
  $("batch-progress").max = total; $("batch-progress").value = 0;
  const thinking = (delta) => {
    working += delta;
    $("node-model").classList.toggle("thinking", working > 0);
    if (working > 0) flowing.add("state-model"); else flowing.delete("state-model");
    scheduleWires();
  };
  const worker = async () => {
    while (next < total && !batch.cancel) {
      const i = next++, row = rows[i];
      const values = Object.fromEntries(vars.map((v) => [v, row[v] ?? ""]));
      if (together === 1) $("batch-status").textContent = t("Row {n} of {total}", { n: i + 1, total }) + withErrors(errors);
      const entry = { index: i + 1, row };
      let counted = false;
      try {
        const request = bodyFor(plan, values);
        if (animated && inVista()) {
          fillVarFields(values);
          await pulse([$("node-vars")], [], 170);
          await pulse([$("node-state")], ["vars-state", ...(images.length ? ["images-state"] : [])], 200);
        }
        thinking(1); counted = true;
        const result = await e2eJson("POST", "/v1/systemone", request.body, area,
                                     { label: batch.template || t("no name"), group, row: i + 1 });
        entry.answers = fromSystemOne(result.answers, request.questions);
        thinking(-1); counted = false;
        if (animated && inVista()) {
          showAnswers(entry.answers);
          await pulse(qBoxes(), qKeys(), 280);
        }
      } catch (e) {
        entry.error = e.message;
        errors++;
      } finally {
        if (counted) thinking(-1);
      }
      batch.results.push(entry);
      appendRow(entry);
      $("batch-progress").value = batch.results.length;
      if (together > 1) $("batch-status").textContent = t("{n} rows of {total}, {k} at a time",
                                                          { n: batch.results.length, total, k: together }) + withErrors(errors);
    }
  };
  await Promise.all(Array.from({ length: Math.min(together, total) }, worker));
  batch.results.sort((a, b) => a.index - b.index);  // the results file follows the order of the CSV
  const done = batch.results.length, seconds = decimal((performance.now() - started) / 1000, 1);
  $("batch-progress").value = done;
  const last = batch.results.findLast((r) => r.answers);
  if (last && !animated && inVista()) { fillVarFields(Object.fromEntries(vars.map((v) => [v, last.row[v] ?? ""]))); showAnswers(last.answers); }
  $("batch-status").textContent = (batch.cancel ? tn("Stopped after {n} row of {total}", "Stopped after {n} rows of {total}", done, { total })
                                                : tn("Done: {n} row", "Done: {n} rows", done)) +
                                  t(" in {s} s", { s: seconds }) + withErrors(errors) + ".";
  setBatchUi(false);
  $("dl-csv").disabled = !done; $("dl-json").disabled = !done; $("save-pc").disabled = !done;
  $("batch-goto").hidden = !done;
  if (done) {
    const saved = await saveToPc();
    setStatus(saved ? t("Input and results saved in the csv folder of the PC.")
                    : t("Results ready: download them with Download CSV."), !saved);
  }
}

function csvEscape(value, delim) {
  const text = value == null ? "" : String(value);
  return /["\r\n]/.test(text) || text.includes(delim) ? `"${text.replace(/"/g, '""')}"` : text;
}
// cell of a results file: Excel would run a text that starts with = + - @ as a formula, so it gets an apostrophe in
// front; negative numbers stay numbers (like _csv_cell in the program)
function csvCell(value, delim = ";") {
  const text = value == null ? "" : String(value);
  const formula = /^[=@\t\r]/.test(text) || (/^[+-]/.test(text) && !/^[+-]\d+(?:[.,]\d+)?$/.test(text));
  return csvEscape(formula ? `'${text}` : text, delim);
}
function formatNumber(value, delim) {
  if (typeof value !== "number") return value;
  const text = String(Math.round(value * 10000) / 10000);
  return delim === ";" ? text.replace(".", ",") : text;  // Italian Excel: separator ; and decimal comma
}
function download(name, content, type) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = Object.assign(el("a"), { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function resultBaseName() {
  return (batch.source || "decisioni").replace(/\.[^.]+$/, "") + "_risultati";  // it: file name, like the ones saved on the PC
}
function downloadCsv() {
  download(`${resultBaseName()}.csv`, resultsCsv(), "text/csv;charset=utf-8");
}
// saves input and results in the folder of the program on the PC (encrypted channel)
async function saveToPc() {
  $("batch-saved").textContent = t("Saving on the PC...");
  try {
    const { saved } = await e2eJson("POST", "/lmsnet/save_csv",
                                    { name: (batch.source || "decisioni").replace(/\.[^.]+$/, ""), input: batch.inputText, output: resultsCsv() });
    $("batch-saved").textContent = t("Saved on the PC in {folder}: {files}.",
                                     { folder: saved.folder, files: saved.files.join(t(" and ")) });
    return true;
  } catch (e) {
    $("batch-saved").textContent = t("Not saved on the PC: {error}", { error: e.message });
    return false;
  }
}
function resultsCsv() {
  const delim = batch.delim || ";", cols = outputColumns(batch.questions);
  const header = [...batch.header, ...cols.map(([name]) => name), "errore"];  // it: column of the results file
  const lines = [header.map((h) => csvCell(h, delim)).join(delim)];
  for (const r of batch.results) {
    const byName = Object.fromEntries((r.answers || []).map((a) => [a.name, a]));
    const cells = batch.header.map((h) => r.row[h]);
    for (const [, qName, pick, numeric] of cols) {
      const answer = byName[qName];
      const value = answer ? pick(answer) : "";
      cells.push(numeric ? formatNumber(value, delim) : value);
    }
    cells.push(r.error || "");
    lines.push(cells.map((c) => csvCell(c, delim)).join(delim));
  }
  return "\uFEFF" + lines.join("\r\n") + "\r\n";  // BOM: Excel recognizes UTF-8 and the accents
}
function downloadJson() {
  const data = {
    template: batch.template || null, model: batch.model, source: batch.source, created: new Date().toISOString(),
    questions: batch.questions,
    rows: batch.results.map((r) => ({ index: r.index, variables: r.row,
                                      answers: r.answers ? Object.fromEntries(r.answers.map((a) => [a.name, a])) : null,
                                      error: r.error || null })),
  };
  download(`${resultBaseName()}.json`, JSON.stringify(data, null, 2), "application/json");
}

