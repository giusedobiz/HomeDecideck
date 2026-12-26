// ---------- events
for (const b of $("views").querySelectorAll("button")) b.addEventListener("click", () => showView(b.dataset.view));
$("server").addEventListener("input", renderDocs);
$("model").addEventListener("change", () => { showModelInfo(); renderDocs(); });
$("ms-apply").addEventListener("click", applyModelSettings);
for (const id of ["ms-parallel", "ms-context"]) {
  $(id).addEventListener("keydown", (e) => { if (e.key === "Enter") applyModelSettings(); });
}
$("connect").addEventListener("click", connect);
$("password").addEventListener("keydown", (e) => { if (e.key === "Enter") connect(); });
$("reload").addEventListener("click", () => loadModels().then(() => models.length && setStatus(t("List refreshed."))).catch((err) => setStatus(err.message, true)));
$("example").addEventListener("click", () => { if (lasciaModifiche({ modulo: true })) loadExample(); });
// on a phone there is no mouse over: a tap on the usage shows the details at the bottom
$("usage").addEventListener("click", () => setStatus($("usage").title.split("\n").join(" · ")));
$("state-format").addEventListener("change", syncStateFormat);
$("input-text").addEventListener("input", renderVars);
$("input-json").addEventListener("input", () => { checkJson(); renderVars(); });
$("messages").addEventListener("input", renderVars);
$("messages").addEventListener("change", markStale);
$("add-message").addEventListener("click", () => { addMessage().querySelector("textarea").focus(); renderVars(); });
$("questions").addEventListener("input", (e) => {
  if (e.target.matches('[data-f="instructions"], [data-f="lines"], [data-f="if_true"], [data-f="if_false"]')) renderVars();
  else { markStale(); syncDecisionText(); }
});
// decisions as text: the questions are created again while you type; imports a .txt or a .json module, exports
$("qtext").addEventListener("input", scheduleDecisionText);
$("qtext").addEventListener("keydown", (e) => {
  if (e.key !== "Tab" || e.ctrlKey || e.altKey || e.metaKey) return;
  e.preventDefault();  // Tab indents the lines (for the options), Shift+Tab removes the indent
  indentDecisionText(e.shiftKey);
});
$("qtext").addEventListener("blur", () => { if (qtextDirty) { clearTimeout(qtextTimer); applyDecisionText(); } });
$("qtext-file").addEventListener("change", async () => {
  const file = $("qtext-file").files[0];
  $("qtext-file").value = "";
  if (!file) return;
  try { await importDecisions(file); } catch (e) { setStatus(t("Import failed: {error}", { error: e.message }), true); }
});
$("qtext-export").addEventListener("click", exportDecisionText);
$("qtext-export-json").addEventListener("click", exportModule);
$("vars").addEventListener("input", () => { markStale(); renderDocs(); });
$("tpl-name").addEventListener("input", renderDocs);
$("tpl-new").addEventListener("click", () => { if (lasciaModifiche({ modulo: true })) newTemplate(); });
$("tpl-save").addEventListener("click", saveTemplate);
$("tpl-delete").addEventListener("click", deleteTemplate);
$("add-question").addEventListener("click", () => { addQuestion().querySelector('[data-f="name"]').focus(); renderVars(); });
$("evaluate").addEventListener("click", evaluate);
$("csv-file").addEventListener("change", async () => {
  const file = $("csv-file").files[0];
  $("csv-file").value = "";
  if (!file) return;
  try {
    // UTF-8 if valid, otherwise Windows-1252 (the CSV of an Italian Excel): the accents stay right
    const bytes = await file.arrayBuffer();
    let text;
    try { text = new TextDecoder("utf-8", { fatal: true }).decode(bytes); } catch { text = new TextDecoder("windows-1252").decode(bytes); }
    csvData = { ...parseCsv(text), name: file.name, text };
    velocitaCsv("", csvData.rows.length);
    // the variables follow the columns of the CSV: first the fields (renderVars), then the values of the first row
    renderVars();
    for (const name of csvVarNames()) setVar(name, csvData.rows[0][name] ?? "");
    renderCsvInfo();
    const missing = csvMissing();
    setStatus(missing.length ? t("Columns missing from the CSV: {list}.", { list: missing.join(", ") })
                             : tn("{n} row ready from {file}.", "{n} rows ready from {file}.", csvData.rows.length, { file: file.name }),
              missing.length > 0);
  } catch (e) {
    setStatus(e.message, true);
  }
});
$("csv-clear").addEventListener("click", () => { csvData = null; renderVars(); renderCsvInfo(); });
$("batch-run").addEventListener("click", runBatch);
// the speed chosen by the user stays for the next CSVs too (velocitaCsv in csv-moduli.js)
for (const p of ["", "f-"]) $(`${p}batch-speed`).addEventListener("change", (e) => { e.target.dataset.scelta = "sì"; velocitaCsv(p); });
$("batch-stop").addEventListener("click", () => { batch.cancel = true; $("batch-status").textContent = t("Stopping after the current row..."); });
$("batch-goto").addEventListener("click", () => $("batch-panel").scrollIntoView({ behavior: "smooth", block: "start" }));
// module speed (velocita-moduli.js): Optimize now, Remove, automatic measurement, “details” under the model
$("speed-run").addEventListener("click", optimizeNow);
$("speed-clear").addEventListener("click", clearOptimization);
$("speed-auto").addEventListener("change", toggleAuto);
$("speed-line").addEventListener("click", (e) => {
  if (!e.target.closest(".speed-link")) return;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  $("speed-panel").scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
});
// shorter prompt (accorcia-moduli.js): Shorten prompt, choices of the report, Apply, Discard, original, automatic
$("shorten-run").addEventListener("click", () => shortenNow(false));
$("shorten-force").addEventListener("click", () => shortenNow(true));
$("shorten-llm").addEventListener("change", () => { shortenLlm = $("shorten-llm").value; });
$("shorten-table").addEventListener("change", shortenPick);
$("shorten-all").addEventListener("click", shortenToggleAll);
$("shorten-apply").addEventListener("click", shortenApply);
$("shorten-discard").addEventListener("click", shortenDiscard);
$("shorten-original").addEventListener("click", shortenOriginal);
$("shorten-auto").addEventListener("change", toggleShortenAuto);
$("dl-csv").addEventListener("click", downloadCsv);
$("save-pc").addEventListener("click", saveToPc);
$("dl-json").addEventListener("click", downloadJson);
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && !$("work").hidden) { e.preventDefault(); evaluate(); }
});
$("language").value = language;
$("language").addEventListener("change", (e) => cambiaLingua(e.target.value));
$("logout").addEventListener("click", () => {
  key = null; models = []; templates = {}; currentTemplate = "";
  for (const id of ["work", "flows-view", "genera-view", "history", "guide", "docs"]) $(id).hidden = true;
  $("login").hidden = false;
  $("views").hidden = true; $("logout").hidden = true; $("areas").hidden = true; closeCopyMenu();
  $("badge").classList.remove("on"); $("badge-text").textContent = t("not connected");
  usageOn = false; $("usage").hidden = true;
  modelProfiles = null; $("model-settings").hidden = true;
  modulePlanKey = ""; flowPlanKey = ""; flowPlan = null; planUnsupported = false;
  $("model-plan").textContent = ""; $("flow-plan").hidden = true;
  for (const r of $("questions").querySelectorAll(".node-result")) r.textContent = "";
  $("stats").textContent = "";
  renderSpeed();  // without a key: line and panel of the speed hidden
  shortenRun = null; shortenDefaultLlm = "";
  renderShorten();  // and the panel of the shorter prompt
  setStatus("");
});

if (!window.crypto?.getRandomValues) {  // without crypto.subtle (http at home) the encryption in JS is enough: cifratura.js
  setStatus(t("This browser is too old for the encryption: update it or use another browser."), true);
}
if (location.protocol.startsWith("http")) {
  $("server").value = location.origin;  // page served by the tunnel: the server is the same address
} else {
  try { $("server").value = localStorage.getItem("lmsnet-server") || ""; } catch {}
}
syncStateFormat();
renderDocs();
// QR of the program with the password inside: it is in the fragment #pw=..., which the browser never sends to the server
// or to the tunnel. It is removed at once from the address bar and the history, then the page connects by itself.
function loginFromLink() {
  const qrPassword = new URLSearchParams(location.hash.slice(1)).get("pw");
  if (!qrPassword) return;
  history.replaceState(null, "", location.pathname + location.search);
  if (key) return;  // already connected
  $("password").value = qrPassword;
  if (window.crypto?.getRandomValues) connect();
}
loginFromLink();
window.addEventListener("hashchange", loginFromLink);  // link opened in a tab where the page already was
