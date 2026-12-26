// ---------- shorter prompt: the texts of the module shortened by an LLM and checked on the answers (package accorcia/ on the PC)
// An LLM writes shorter versions of the fixed text of the input, of the instructions, of the yes and no texts and of the
// descriptions; the decision model evaluates the same examples with the original and with the short version, and only what
// does not change the answers stays. Here: the panel “Shorter prompt” under the speed of the module, Shorten prompt (response
// with events) with the steps, the report with the changes to choose and the totals, Apply / Discard / Back to the original and
// the box “Shorten automatically”. In the saved module: prompt_originale (the user's text and the last application) and
// prompt_auto. Names, types, values, labels and {{variables}} never change: the PC checks it. The check uses the decision
// model the module runs on (the module's or the default one, as through the API and in the flows), not the menu of
// Evaluate: the checked answers are the ones the module will really give.
let shortenRun = null;  // the last run: {name, busy, lines, fatte, totale, report, failure, scelte: Set(id), all}
let shortenLlm = "", shortenDefaultLlm = "";  // LLM chosen in the menu ("" = default) and which one the default is, if known

const SHORTEN_ESITI = { accettata: t("checked"), cambia: t("different answers"), soglia: t("changes side of a threshold"),
                        vincoli: t("discarded by the rules"), non_provata: t("not tried"), ritirata: t("withdrawn by the final check") };
const SHORTEN_PARTI = { testo: t("text##part"), istruzioni: t("instructions##part"), se_vero: t("when it is yes"),
                        se_falso: t("when it is no"), descrizione: t("description##part") };
const SHORTEN_CAMPI = { instructions: t("instructions##part"), if_true: t("when it is yes"), if_false: t("when it is no") };
const SHORTEN_LIVELLI = { forte: t("strong"), media: t("medium"), leggera: t("light"), singoli: t("one at a time##texts") };
const SHORTEN_TOO_SMALL = /ripaghi la verifica|would pay for the check/;  // it: the note of accorcia/servizio.py, in both languages

// program on the PC of an older version: the endpoint is not there yet (403)
const shortenOld = (e) => olderProgram(e)
  ? t("the program on the PC is an older version: update it to shorten the modules") : e.message;
const shortenMine = (run) => !!run && currentTemplate === run.name && !$("shorten-panel").hidden;
const shortenDollars = (x) => t("${n}", { n: (x || 0).toLocaleString(LOCALE, { maximumFractionDigits: 4 }) });
// the report was checked on a model that is not the one the module runs on (only from the API): it is not applied
const shortenOtherModel = (r) => !!r?.modello_modulo && r.modello_modulo !== r.modello;

// "q:refund" -> “refund”, "d:department" -> “department, descriptions”, "testo" -> “text of the input”
function shortenUnit(u) {
  if (u?.startsWith("q:")) return u.slice(2);
  if (u?.startsWith("d:")) return t("{name}, descriptions", { name: u.slice(2) });
  return t("text of the input");
}
// path of a saved part -> “refund, instructions”, “department, technical”, “text of the input”
function shortenPlace(dove) {
  if (!Array.isArray(dove) || dove[0] !== "domande") return t("text of the input");  // it: key
  return dove.length > 3 ? `${dove[1]}, ${dove[3]}` : `${dove[1]}, ${SHORTEN_CAMPI[dove[2]] || dove[2]}`;
}
function shortenSource(fonte) {
  if (fonte === "valuta") return t("the values of Evaluate");
  if (fonte === "pagina") return t("the CSV uploaded here");  // it: value
  if (fonte === "llm") return t("the LLM");
  if (fonte === "fisso") return t("the fixed input");
  return String(fonte || "").replace(/^csv\//, "");
}

// ---------- differences word by word: [["=", the same], ["-", removed], ["+", added]], from the PC or computed here for the
// changes saved in the module. The texts go in with textContent, never as HTML.
function shortenDiffHtml(diff) {
  const box = el("span", "shorten-diff");
  for (const [op, text] of diff || []) {
    box.append(op === "=" ? document.createTextNode(text) : el(op === "-" ? "del" : "ins", "", text));
  }
  return box;
}
function shortenWordDiff(prima, dopo) {
  const a = String(prima ?? "").split(/(\s+)/).filter(Boolean), b = String(dopo ?? "").split(/(\s+)/).filter(Boolean);
  const out = [], put = (op, text) => {
    const last = out[out.length - 1];
    if (last && last[0] === op) last[1] += text;
    else out.push([op, text]);
  };
  if (a.length * b.length > 250000) {  // very long texts: everything removed and everything added
    if (a.length) put("-", a.join(""));
    if (b.length) put("+", b.join(""));
    return out;
  }
  const n = a.length, m = b.length, lcs = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
  }
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) { put("=", a[i]); i++; j++; }
    else if (lcs[i + 1][j] >= lcs[i][j + 1]) put("-", a[i++]);
    else put("+", b[j++]);
  }
  while (i < n) put("-", a[i++]);
  while (j < m) put("+", b[j++]);
  return out;
}

// ---------- texts of the panel: summary from the saved module and applied changes
function shortenSummary(modulo) {
  const rec = modulo.prompt_originale, u = rec?.ultimo;
  if (!rec) {
    return t("An LLM writes shorter versions of the text, instructions and descriptions of the module; the decision model tries them on " +
             "the examples and only what does not change the answers stays. Names, types, values and {{variables}} are not touched.");
  }
  if (!u) return t("Shortened: the original text stays saved in the module.");
  const tokens = u.token_prima != null && u.token_dopo != null;
  const pct = tokens && u.token_prima ? decimal(100 * (u.token_prima - u.token_dopo) / u.token_prima, 1) : "0";
  const values = { when: speedWhen(u.quando) || t("recently"), model: u.modello || "?" };
  return (u.auto ? t("Shortened automatically {when} on {model}", values) : t("Shortened {when} on {model}", values)) +
         (tokens ? t(": {old} → {new} tokens per call (−{pct}%)",
                     { old: fullNumber(u.token_prima), new: fullNumber(u.token_dopo), pct }) : "") +
         (u.esempi ? tn(", checked on {n} example", ", checked on {n} examples", u.esempi) : "") +
         t(". The original stays saved in the module.");
}
function shortenApplied(modulo) {
  const box = $("shorten-applied"), mods = modulo.prompt_originale?.ultimo?.modifiche || [];
  box.hidden = !mods.length;
  if (!mods.length) return;
  box.querySelector("summary").textContent = t("Changed texts ({n})", { n: mods.length });
  const list = box.querySelector("ul");
  list.replaceChildren();
  for (const m of mods) {
    const li = el("li");
    li.append(el("b", "", shortenPlace(m.dove)), el("span", "fine", m.token ? t("−{n} tokens", { n: fullNumber(m.token) }) : ""),
              shortenDiffHtml(shortenWordDiff(m.prima, m.dopo)));
    list.append(li);
  }
}
function shortenLlmOptions() {
  const select = $("shorten-llm");
  select.replaceChildren(new Option(shortenDefaultLlm ? t("default ({name})", { name: shortenDefaultLlm })
                                                      : t("the program's default"), ""));
  for (const m of llms) {
    select.add(new Option(m.provider !== "lmstudio" ? `${m.name} (cloud)` : m.loaded ? m.name
                                                    : t("{name} (to load)", { name: m.name }), m.id));
  }
  if (shortenLlm && !llms.some((m) => m.id === shortenLlm)) shortenLlm = "";
  select.value = shortenLlm;
}

// ---------- steps of the run: one line per step and per proposal tried, with the outcome
function shortenSay(text, cls = "") {
  const run = shortenRun;
  if (!run) return;
  run.lines.push({ text, cls });
  if (shortenMine(run)) shortenPaintLog(run);
}
function shortenPaintLog(run) {
  const log = $("shorten-log");
  log.replaceChildren(...run.lines.map((l) => el("li", l.cls, l.text)));
  log.scrollTop = log.scrollHeight;
  $("shorten-steps").hidden = !run.lines.length;
  $("shorten-steps-title").textContent = run.busy && run.totale
    ? t("Steps: run {n} of {total}", { n: Math.min(run.fatte, run.totale), total: run.totale }) : t("Steps ({n})", { n: run.lines.length });
  const bar = $("shorten-bar");
  bar.hidden = !run.busy;
  if (run.totale) { bar.max = run.totale; bar.value = Math.min(run.fatte, run.totale); } else bar.removeAttribute("value");
  const last = run.lines[run.lines.length - 1];
  $("shorten-progress").hidden = !run.busy;
  $("shorten-progress").textContent = run.busy && last ? last.text : "";
}
function shortenEvent(ev) {
  const run = shortenRun;
  if (!run) return;
  if (typeof ev.fatte === "number") run.fatte = ev.fatte;
  if (typeof ev.totale === "number") run.totale = Math.max(ev.totale, run.fatte);
  const diff = (d) => d == null ? "" : t(" (difference {diff})", { diff: speedDiff(d) });
  if (ev.event === "start") {
    if (!run.llm && ev.modello_llm) shortenDefaultLlm = ev.modello_llm;
    const p = ev.potenziale || {};
    shortenSay(t("Proposals by {llm}, check on {model}: {n} texts to shorten, estimated −{tokens} tokens ({pct}%).",
                 { llm: ev.modello_llm || t("no LLM"), model: ev.modello, n: ev.elementi, tokens: fullNumber(p.token),
                   pct: decimal(p.percento, 1) }));
  } else if (ev.event === "esempi") {
    const fonti = (ev.fonti || []).map(shortenSource).join(", ");
    shortenSay(t("Examples: {n} real", { n: ev.veri }) + (ev.creati ? t(", {n} written by the LLM", { n: ev.creati }) : "") +
               t(", {n} for the search", { n: ev.totale }) +
               (ev.riserva ? t(" and {n} set aside for the final check", { n: ev.riserva }) : "") +
               (fonti ? t(" (from {list})", { list: fonti }) : "") + ".");
  } else if (ev.event === "riferimento") {
    shortenSay(tn("Reference: the module as it is evaluates {n} example twice ({ms}): noise {noise}, tolerance {tolerance}.",
                  "Reference: the module as it is evaluates {n} examples twice ({ms}): noise {noise}, tolerance {tolerance}.", ev.esempi,
                  { ms: speedMs(ev.ms), noise: speedDiff(ev.rumore), tolerance: speedDiff(ev.tolleranza) }));
  } else if (ev.event === "copertura") {
    const manc = (ev.mancanti || []).map(([q, e]) => `${q} = ${e}`).join(", ");
    shortenSay(manc ? t("Answers that did not come out: {list}; {n} aimed examples added.", { list: manc, n: ev.aggiunti })
                    : t("Every possible answer comes out at least once in the examples."));
  } else if (ev.event === "scartata") {
    shortenSay(t("Discarded by the rules: {what}, {why}.", { what: shortenUnit(ev.unita), why: ev.motivo }), "bad");
  } else if (ev.event === "proposte") {
    shortenSay(t("The LLM wrote {n} shorter versions for {parts} parts", { n: ev.totale, parts: ev.unita }) +
               (ev.scartate ? tn("; {n} discarded by the rules##one", "; {n} discarded by the rules", ev.scartate) : "") + ".");
  } else if (ev.event === "blocco") {  // it: name of the event
    const what = (ev.unita || []).map(shortenUnit).join(", ");
    const level = (SHORTEN_LIVELLI[ev.livello] || ev.livello) + (ev.tentativo > 1 ? t(", attempt {n}", { n: ev.tentativo }) : "");
    const ok = ev.esito === "passa";
    const result = ok ? t("same answers, accepted##several") : (ev.cattive || []).length
      ? t("{list} change: trying again without", { list: ev.cattive.join(", ") }) : t("different answers");
    shortenSay(t("Tried together ({level}): {what} → {result}.", { level, what, result: result + diff(ev.diff) }), ok ? "ok" : "bad");
  } else if (ev.event === "prova") {
    const ok = ev.esito === "accettata";
    const result = ok ? t("same answers, accepted") + diff(ev.diff)
                      : (SHORTEN_ESITI[ev.esito] || ev.esito) + (ev.motivo ? `: ${ev.motivo}` : "");
    shortenSay(tn("Tried {what} ({level}) on {n} example → {result}.", "Tried {what} ({level}) on {n} examples → {result}.",
                  ev.esempi ?? "?", { what: shortenUnit(ev.unita), level: SHORTEN_LIVELLI[ev.livello] || ev.livello, result }), ok ? "ok" : "bad");
  } else if (ev.event === "finale") {
    const values = { k: ev.passaggio, n: ev.esempi, diff: speedDiff(ev.diff) };
    shortenSay(ev.esito ? t("Final check {k}: {n} examples, difference {diff} → it passes.", values)
                        : t("Final check {k}: {n} examples, difference {diff} → it does not pass.", values), ev.esito ? "ok" : "bad");
  } else if (ev.event === "done") {
    run.report = ev.rapporto || null;
    shortenSay(t("Done in {s} s.", { s: decimal((Date.now() - run.t0) / 1000, 1) }));
  } else if (ev.event === "error") {
    run.failure = ev.message || t("shortening failed");
  }
}

// ---------- report: verdict, table of the changes with the boxes, totals, warnings and notes
function shortenVerdict(run) {
  const r = run.report, usable = (r.modifiche || []).filter((m) => m.scelta).length;
  const tooSmall = !r.totali && (r.note || []).some((n) => SHORTEN_TOO_SMALL.test(n));
  $("shorten-force").hidden = !tooSmall;
  if (tooSmall) return t("Nothing to shorten that would pay for the check: the texts are already short.");
  if (!r.totali) return t("Nothing to shorten in this module.");
  if (shortenOtherModel(r)) {
    return t("Checked on {model}, but the module runs on {runs}: the changes cannot be applied. Run Shorten prompt again on that model.",
             { model: r.modello, runs: r.modello_modulo });
  }
  if (usable && r.finale?.esito) {
    return tn("{n} change checked: {old} → {new} tokens per call (−{pct}%). Choose which ones to use and press Apply.",
              "{n} changes checked: {old} → {new} tokens per call (−{pct}%). Choose which ones to use and press Apply.", usable,
              { old: fullNumber(r.totali.token_prima), new: fullNumber(r.totali.token_dopo), pct: decimal(r.totali.percento, 1) });
  }
  return t("No change passes the check: the module stays as it is.");
}
function shortenCell(className, label, text) {
  const td = el("td", className, text);
  td.dataset.label = label;
  return td;
}
function shortenPaintTable(run) {
  const rows = run.report.modifiche || [], others = rows.filter((m) => !m.scelta).length;
  const body = $("shorten-table").tBodies[0];
  body.replaceChildren();
  for (const m of rows) {
    if (!m.scelta && !run.all) continue;
    const tr = el("tr", m.scelta ? "" : ["ritirata", "non_provata"].includes(m.esito) ? "out" : "bad");
    tr.dataset.id = m.id;
    const parti = m.parti || [];
    const part = shortenCell("shorten-part", t("Part"));
    part.append(el("b", "", shortenUnit(m.unita)),
                el("span", "fine", [...new Set(parti.map((p) => SHORTEN_PARTI[p.parte] || p.parte))].join(", ") +
                                   (m.livello ? ` · ${SHORTEN_LIVELLI[m.livello] || m.livello}` : "")));
    const text = shortenCell("shorten-text", t("Before → after"));
    for (const p of parti) {
      const line = el("div", "shorten-line");
      if (parti.length > 1) line.append(el("span", "fine", `${SHORTEN_PARTI[p.parte] || p.parte}: `));
      line.append(shortenDiffHtml(p.diff || shortenWordDiff(p.prima, p.dopo)));
      text.append(line);
    }
    const verdict = shortenCell("verdict", t("Outcome"), SHORTEN_ESITI[m.esito] || m.esito);
    if (m.motivo) verdict.append(el("span", "fine", m.motivo));
    const use = shortenCell("use", t("Use"));
    const box = el("input");
    box.type = "checkbox";
    box.dataset.id = m.id;
    box.checked = !!m.scelta && run.scelte.has(m.id);
    box.disabled = !m.scelta || run.busy || !run.report.finale?.esito || shortenOtherModel(run.report);
    box.setAttribute("aria-label", t("Use the change of {what}", { what: shortenUnit(m.unita) }));
    if (!m.scelta) box.title = m.motivo || SHORTEN_ESITI[m.esito] || t("not checked");
    use.append(box);
    tr.append(part, text, shortenCell("num", t("Tokens"), m.token_tolti ? `−${fullNumber(m.token_tolti)}` : "—"),
              shortenCell("num", t("Difference"), m.diff == null ? "—" : speedDiff(m.diff)), verdict, use);
    body.append(tr);
  }
  $("shorten-table").closest(".table-wrap").hidden = !body.children.length;
  const all = $("shorten-all");
  all.hidden = !others;
  all.textContent = run.all ? t("Hide the unused proposals")
                            : tn("Show the {n} unused proposal too", "Show the {n} unused proposals too", others);
  all.setAttribute("aria-expanded", String(run.all));
}
function shortenTotals(report) {
  const tot = report.totali, box = $("shorten-totals");
  box.replaceChildren();
  box.hidden = !tot;
  if (!tot) return;
  const item = (label, value, sub) => {
    const d = el("div");
    d.append(el("dt", "", label), el("dd", "", value));
    if (sub) d.append(el("dd", "fine", sub));
    box.append(d);
  };
  const tolti = (tot.token_prima ?? 0) - (tot.token_dopo ?? 0);
  item(t("Tokens per call"), tot.token_prima == null ? "—" : `${fullNumber(tot.token_prima)} → ${fullNumber(tot.token_dopo)}`,
       `−${fullNumber(tolti)} (−${decimal(tot.percento, 1)}%)`);
  item(t("Time per call"),
       tot.ms_prima != null && tot.ms_dopo != null ? `${speedMs(tot.ms_prima)} → ${speedMs(tot.ms_dopo)}` : t("not estimated"),
       tot.ms_prima != null ? t("expected from the calibration of the model")
                            : report.cloud ? t("in the cloud the limit of tokens per minute is what counts")
                                           : t("it needs the calibration of the model (System area)"));
  item(t("Every 1,000 calls"), t("−{n} tokens", { n: fullNumber(tot.ogni_1000) }),
       tot.costo ? t("{cost} less", { cost: shortenDollars(tot.costo.dollari_1000) }) : "");
  if (tot.csv) item(t("On the CSV of the module"), t("−{n} tokens", { n: fullNumber(tot.csv.token) }),
                    tn("{n} row##csv", "{n} rows", tot.csv.righe, { n: fullNumber(tot.csv.righe) }));
  const v = tot.verifica || {};
  item(t("Cost of the check"), t("{n} calls", { n: fullNumber(v.chiamate) }),
       (v.token_llm ? t("{n} tokens plus {llm} of the LLM", { n: fullNumber(v.token), llm: fullNumber(v.token_llm) })
                    : t("{n} tokens", { n: fullNumber(v.token) })) +
       (tot.costo?.dollari_verifica ? ` (${shortenDollars(tot.costo.dollari_verifica)})` : "") +
       (v.pareggio ? t("; it pays for itself in {n} calls", { n: fullNumber(v.pareggio) }) : ""));
  const f = report.finale || {};
  item(t("Final check"), f.esito ? tn("passed {n} time", "passed {n} times", f.passaggi) : t("not passed"),
       t("{n} examples, largest difference {diff} ({allowed} allowed)",
         { n: f.esempi || 0, diff: speedDiff(f.diff), allowed: speedDiff(report.tolleranza) }));
}
function shortenNotes(report) {
  const box = $("shorten-notes");
  box.replaceChildren(...(report.avvisi || []).map((a) => el("li", "warn", a)),
                      ...(report.modello_llm ? [el("li", "", t("Proposals written by {llm}.", { llm: report.modello_llm }))] : []),
                      ...(report.note || []).map((n) => el("li", "", n)));
}
function shortenChoiceNote(run) {
  const verified = (run.report.modifiche || []).filter((m) => m.scelta).length, n = run.scelte.size;
  const ok = verified > 0 && !!run.report.finale?.esito && !shortenOtherModel(run.report);
  $("shorten-apply").hidden = !ok;
  $("shorten-apply").disabled = run.busy || !n;
  $("shorten-discard").disabled = run.busy;
  $("shorten-choice").textContent = !ok ? "" : !n ? t("No change chosen.")
    : n === verified ? tn("{n} change chosen, already checked.", "{n} changes chosen, already checked together.", n)
    : t("{n} of {total} changes chosen: Apply does the final check again with these only (a few seconds).", { n, total: verified });
}

// ---------- panel: called when the module, the area, the models or the report change
function renderShorten() {
  const panel = $("shorten-panel"), modulo = key ? templates[currentTemplate] : null;
  if (!modulo) { panel.hidden = true; return; }
  panel.hidden = false;
  const run = shortenRun, busy = !!run?.busy, mine = run?.name === modulo.name;
  shortenLlmOptions();
  $("shorten-run").disabled = busy;
  $("shorten-run").textContent = busy && mine ? t("Shortening...") : t("Shorten prompt");
  $("shorten-original").hidden = !modulo.prompt_originale;
  $("shorten-original").disabled = busy;
  $("shorten-llm").disabled = busy;
  $("shorten-auto").checked = modulo.prompt_auto === true;
  $("shorten-auto").disabled = busy;
  $("shorten-summary").textContent = busy && !mine ? t("Shorten prompt is running on {name}: wait until it ends.", { name: run.name })
                                                   : shortenSummary(modulo);
  shortenApplied(modulo);
  if (mine) shortenPaintLog(run);
  else {
    $("shorten-steps").hidden = true; $("shorten-bar").hidden = true; $("shorten-progress").hidden = true;
  }
  const report = mine ? run.report : null;
  $("shorten-result").hidden = !report;
  if (!report) return;
  $("shorten-verdict").textContent = shortenVerdict(run);
  shortenPaintTable(run);
  shortenTotals(report);
  shortenNotes(report);
  shortenChoiceNote(run);
}

// ---------- Shorten prompt: examples from the values of Evaluate and from the uploaded CSV (only the columns of the variables)
async function shortenNow(force = false) {
  if (shortenRun?.busy) return;
  let modulo = templates[currentTemplate];
  if (!modulo) return setStatus(t("Save the module before shortening it: the check uses the module saved on the PC."), true);
  if (isLockedArea()) return setStatus(t("System 🔒: copy the module to another area to shorten it."), true);
  if (speedEdited(modulo)) {
    if (!confirm(t("The module has unsaved changes: save them and shorten?"))) return;
    await saveTemplate();
    modulo = templates[currentTemplate];
    if (!modulo || speedEdited(modulo)) return;  // not saved: saveTemplate has already written the error
  }
  // the decision model of the module (empty: the default one, chosen by the PC as through the API and in the flows)
  const model = modulo.model || "";
  if (model && !models.some((m) => m.id === model)) {
    return setStatus(t("The decision model of the module ({model}) is not there: download it, or choose another one in the module.",
                       { model }), true);
  }
  if (!model && !models.length) return setStatus(t("No decision model to check the answers."), true);
  const who = model || t("the default decision model");
  const names = modulo.variables || [], typed = currentValues(), variables = {};
  for (const name of names) variables[name] = typed[name] ?? "";
  const righe = csvData && names.length && names.every((v) => csvData.header.includes(v))
    ? csvData.rows.slice(0, 200).map((r) => Object.fromEntries(names.map((v) => [v, r[v] ?? ""]))) : [];
  const name = modulo.name, llm = shortenLlm;
  const run = { name, busy: true, lines: [], fatte: 0, totale: 0, report: null, failure: null, scelte: new Set(), all: false,
                llm, t0: Date.now() };
  shortenRun = run;
  renderShorten();
  $("shorten-steps").open = true;
  shortenSay(t("Preparing the examples for {model}...", { model: who }));
  setStatus(t("Shortening {name}: the LLM proposes shorter texts, {model} checks them on the examples.", { name, model: who }));
  try {
    await e2eStream("POST", "/lmsnet/templates/accorcia", { name, modello_llm: llm, variables, righe,
                                                           images: images.map((i) => i.data), forza: force }, shortenEvent);
  } catch (e) {
    run.failure = run.failure || shortenOld(e);
  }
  run.busy = false;
  if (shortenRun !== run) return;  // logged out in the meantime
  if (run.report) run.scelte = new Set((run.report.modifiche || []).filter((m) => m.scelta).map((m) => m.id));
  if (run.failure) shortenSay(t("Stopped: {error}.", { error: run.failure }), "bad");
  else if (!run.report) shortenSay(t("Stopped before the end."), "bad");
  renderShorten();
  if (shortenMine(run)) $("shorten-steps").open = !run.report?.totali;  // with the report the steps close
  if (run.failure) setStatus(t("Shorten prompt failed: {error}", { error: run.failure }), true);
  else if (!run.report) setStatus(t("Shorten prompt stopped before the end."), true);
  else setStatus(shortenVerdict(run));
}

// applies without a check (back to the original, box “Shorten automatically”): the done event, or null with the error written
async function shortenSet(body) {
  let done = null, failure = null;
  try {
    await e2eStream("POST", "/lmsnet/templates/accorcia/applica", body, (ev) => {
      if (ev.event === "done") done = ev;
      else if (ev.event === "error") failure = ev.message;
    });
  } catch (e) {
    failure = shortenOld(e);
  }
  if (!done) setStatus(failure || t("Request stopped before the end."), true);
  return done;
}
async function shortenReload(name) {
  try { await refreshTemplates(); } catch {}
  if (currentTemplate === name && templates[name]) loadTemplate(name);
  renderShorten();
}

// ---------- Applies the chosen changes: if the choice is not the checked one, the PC does the final check again
async function shortenApply() {
  const run = shortenRun;
  if (!run?.report || run.busy || run.name !== currentTemplate) return;
  const scelte = [...run.scelte];
  if (!scelte.length) return setStatus(t("Choose at least one change to apply."), true);
  if (speedEdited(templates[run.name]) && !confirm(t("The module has unsaved changes: applying loses them. Continue?"))) return;
  const verified = run.report.modifiche.filter((m) => m.scelta).length;
  run.busy = true;
  run.totale = 0;
  if (scelte.length !== verified) shortenSay(tn("Doing the final check again with the {n} chosen change...",
                                                "Doing the final check again with the {n} chosen changes...", scelte.length));
  renderShorten();
  let done = null, failure = null;
  try {
    await e2eStream("POST", "/lmsnet/templates/accorcia/applica", { name: run.name, rapporto: run.report.id, scelte }, (ev) => {
      if (ev.event === "finale") shortenEvent(ev);
      else if (ev.event === "done") done = ev;
      else if (ev.event === "error") failure = ev.message;
    });
  } catch (e) {
    failure = failure || shortenOld(e);
  }
  run.busy = false;
  if (shortenRun !== run) return;  // logged out in the meantime
  if (!done) {
    const error = failure || t("stopped before the end");
    shortenSay(t("Not applied: {error}.", { error }), "bad");
    renderShorten();
    return setStatus(t("Changes not applied: {error}", { error }), true);
  }
  shortenRun = null;
  await shortenReload(run.name);
  const u = done.modulo?.prompt_originale?.ultimo;
  setStatus(tn("Done: {n} change applied to {name}", "Done: {n} changes applied to {name}", scelte.length, { name: run.name }) +
            (u?.token_prima != null && u?.token_dopo != null
              ? t(", {old} → {new} tokens", { old: fullNumber(u.token_prima), new: fullNumber(u.token_dopo) }) : "") +
            t(". The original stays: “Back to the original” puts it back."));
}
function shortenPick(e) {
  const box = e.target.closest('input[type="checkbox"][data-id]');
  const run = shortenRun;
  if (!box || !run?.report) return;
  if (box.checked) run.scelte.add(box.dataset.id);
  else run.scelte.delete(box.dataset.id);
  shortenChoiceNote(run);
}
function shortenToggleAll() {
  if (!shortenRun?.report) return;
  shortenRun.all = !shortenRun.all;
  shortenPaintTable(shortenRun);
}
function shortenDiscard() {
  const run = shortenRun;
  if (!run || run.busy) return;
  shortenRun = null;
  renderShorten();
  setStatus(t("Proposals discarded: {name} stays as it is.", { name: run.name }));
}

// ---------- Back to the original and box “Shorten automatically”
async function shortenOriginal() {
  const modulo = templates[currentTemplate];
  if (!modulo?.prompt_originale || shortenRun?.busy) return;
  if (!confirm(speedEdited(modulo)
      ? t("Go back to the original text of {name}? The shortened texts become again as you had written them (those edited by hand " +
          "afterwards stay as they are) and the unsaved changes are lost.", { name: modulo.name })
      : t("Go back to the original text of {name}? The shortened texts become again as you had written them (those edited by hand " +
          "afterwards stay as they are).", { name: modulo.name }))) return;
  const name = modulo.name, done = await shortenSet({ name, originale: true });
  if (!done) return;
  if (shortenRun?.name === name) shortenRun = null;
  await shortenReload(name);
  const kept = done.ritoccati || 0;
  setStatus((kept ? tn("{name} is back to the original text: {n} text edited by hand after the shortening stays as you wrote it.",
                       "{name} is back to the original text: {n} texts edited by hand after the shortening stay as you wrote them.",
                       kept, { name }) : t("{name} is back to the original text.", { name })) +
            (modulo.prompt_auto ? t(" The automatic shortening does not shorten it again until you change the text.") : ""));
}
async function toggleShortenAuto() {
  const modulo = templates[currentTemplate], on = $("shorten-auto").checked;
  if (!modulo || shortenRun?.busy) return;
  $("shorten-auto").disabled = true;
  const done = await shortenSet({ name: modulo.name, auto: on });
  if (done?.modulo && typeof done.modulo.prompt_auto === "boolean") modulo.prompt_auto = done.modulo.prompt_auto;
  else if (done) delete modulo.prompt_auto;
  renderShorten();
  if (done) {
    setStatus(on ? t("Automatic shortening on: when the module changes the program tries by itself and applies only the checked changes.")
                 : t("Automatic shortening off for this module."));
  }
}
