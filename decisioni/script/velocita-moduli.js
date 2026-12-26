// ---------- speed of the modules: the questions split into parallel calls (package ottimizza/ on the PC)
// The plan is in the saved module: ottimizzazione = {auto, piani: {model: plan}}. A “diviso” plan has the groups of
// questions that start together, an “una” one says that a single call is already the fastest. Here: the line under the
// model, the panel with the table of the runs, the badge in the list of the modules and in the blocks of the flows,
// Optimize now (response with events), Remove optimization and the box of the automatic measurement.
const SPEED_FASCIA = 2;  // the plan applies to texts from half to twice the measured tokens (like FASCIA on the PC)
let speedRun = null;     // Optimize now in progress: {name, model, rows: Map(id -> row), fatte, totale}

const speedMs = (ms) => ms == null ? "—" : ms < 1000 ? `${Math.round(ms)} ms`
  : `${(ms / 1000).toLocaleString(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`;
const speedTimes = (g) => (g || 0).toLocaleString(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const speedDiff = (d) => (d || 0).toLocaleString(LOCALE, { minimumFractionDigits: 3, maximumFractionDigits: 3 });
const speedSizes = (gruppi) => (gruppi || []).map((g) => g.length).join(" + ");
const speedHundreds = (n) => fullNumber(Math.max(100, Math.round((n || 0) / 100) * 100));
function speedMedian(values) {
  const v = (values || []).filter((x) => typeof x === "number").sort((a, b) => a - b);
  if (!v.length) return null;
  const mid = Math.floor(v.length / 2);
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
}
function speedWhen(at) {  // "2026-10-25 11:30:00" -> "on 25 Oct at 11:30"
  const time = /[ T](\d{2}:\d{2})/.exec(at || ""), day = speedDay(at);
  return time && day ? t("on {day} at {time}", { day, time: time[1] }) : "";
}
function speedDay(at) {  // day/month in Italian; the other way round is read as another date elsewhere, so a word in English
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(at || "");
  if (!m) return "";
  return language === "it" ? `${m[3]}/${m[2]}`
                           : new Date(m[1], m[2] - 1, m[3]).toLocaleDateString(LOCALE, { day: "numeric", month: "short" });
}

// model for badge and chip: the one given, otherwise the module's, otherwise the first loaded one of LM Studio
function speedDefaultModel(modulo) {
  return modulo?.model || models.find((m) => m.loaded && m.provider === "lmstudio")?.id || "";
}
// the PC has already checked the signature of the questions; here it shows if the model was loaded again with other values
function speedStale(piano, m) {
  if (!m?.loaded) return null;  // not in memory: the PC will say so at the next load
  if (piano.parallel != null && m.parallel != null && piano.parallel !== m.parallel) {
    return t("the model now runs with {n} parallel requests instead of {old}", { n: m.parallel, old: piano.parallel });
  }
  if (piano.context != null && m.context != null && piano.context !== m.context) {
    return t("the model now has a context of {n} tokens instead of {old}", { n: fullNumber(m.context), old: fullNumber(piano.context) });
  }
  return null;
}
// state of the module on the model modelId: nomodel, cloud, none (to measure), stale (no longer valid), diviso, una
function speedState(modulo, modelId) {
  if (!modulo || !modelId) return { kind: "nomodel" };
  const m = models.find((x) => x.id === modelId);
  if (m && m.provider !== "lmstudio") return { kind: "cloud", m, model: modelId };
  const piano = modulo.ottimizzazione?.piani?.[modelId];
  if (!piano) return { kind: "none", m, model: modelId };
  const reason = speedStale(piano, m);
  if (reason) return { kind: "stale", m, model: modelId, piano, reason };
  const diviso = piano.esito === "diviso" && Array.isArray(piano.gruppi) && piano.gruppi.length > 1;
  return { kind: diviso ? "diviso" : "una", m, model: modelId, piano };  // it: kind of plan
}
const speedTitle = (s) => t("Split into {n} calls together on {model}: {x} times faster",
                            { n: s.piano.gruppi.length, model: s.model, x: speedTimes(s.piano.guadagno) });

// badge “4.5×” next to the name of the module (list of the modules) and chip in the module blocks of the flows
function speedBadge(modulo, modelId) {
  const s = speedState(modulo, modelId || speedDefaultModel(modulo));
  if (s.kind !== "diviso") return null;
  const badge = el("span", "speed-badge", `${speedTimes(s.piano.guadagno)}×`);
  badge.title = speedTitle(s);
  badge.setAttribute("aria-label", badge.title);
  return badge;
}
function speedChip(modulo, modelId) {
  const chip = speedBadge(modulo, modelId);
  chip?.classList.add("speed-chip");
  return chip;
}
function refreshSpeedBadges() {
  for (const button of $("tpl-items").querySelectorAll("button[data-name]")) {
    button.querySelector(".speed-badge")?.remove();
    const badge = speedBadge(templates[button.dataset.name]);
    if (badge) button.querySelector(".tpl-name").append(badge);
  }
}

// ---------- texts of the panel
function speedSummary(modulo, s) {
  const p = s.piano, n = modulo.questions.length, auto = modulo.ottimizzazione?.auto !== false;
  const when = p ? speedWhen(p.quando) : "";
  if (s.kind === "cloud") {
    return t("Models in the cloud are not optimized: they have limits of requests per minute and are paid by the token.");
  }
  if (s.kind === "none") {
    return t("Not measured yet on {model}. ", { model: s.model }) + (auto
      ? t("At the first evaluation the program tries by itself to split the questions into parallel calls (only once, a few " +
          "seconds more) and keeps the fastest way. Optimize now does the complete test with the table.")
      : t("The automatic measurement is off: press Optimize now to try to split the questions into parallel calls."));
  }
  if (s.kind === "stale") {
    return t("The plan for {model} is no longer valid: {reason}. ", { model: s.model, reason: s.reason }) +
           (auto ? t("At the next evaluation it is measured again by itself, or press Optimize now.")
                 : t("Meanwhile the questions start in a single call: press Optimize now to measure again."));
  }
  if (s.kind === "una") {  // it: kind of plan
    const motivo = String(p.motivo || "").replace(/\.$/, "");
    const slower = /^(?:dividere non accelera|splitting is not faster): (.*)$/.exec(motivo);  // it: from ottimizza/misura.py
    const head = slower ? t("On {model} a single call is already the fastest: splitting the questions is not faster ({why}).",
                            { model: s.model, why: slower[1] })
               : motivo ? t("On {model} the questions stay in a single call: {why}.", { model: s.model, why: motivo })
               : t("On {model} the questions stay in a single call.", { model: s.model });
    return head + (when ? t(" Measured {when}.", { when }) : "");
  }
  const band = p.token ? t("; it applies to texts of about {from} to {to} tokens",
                           { from: speedHundreds(p.token / SPEED_FASCIA), to: speedHundreds(p.token * SPEED_FASCIA) }) : "";
  const where = [p.parallel ? tn("{n} parallel request", "{n} parallel requests", p.parallel) : "",
                 p.context ? t("context {n}", { n: fullNumber(p.context) }) : ""].filter(Boolean).join(t(" and "));
  return t("On {model} the {n} questions start in {k} calls together ({split}): {ms} instead of {one}, {x} times faster, with the " +
           "same answers (largest difference {diff}, {allowed} allowed). ",
           { model: s.model, n, k: p.gruppi.length, split: speedSizes(p.gruppi), ms: speedMs(p.piano_ms), one: speedMs(p.una_ms),
             x: speedTimes(p.guadagno), diff: speedDiff(p.diff), allowed: decimal(p.tolleranza ?? 0.02, 3) }) +
         t("Measured {when}{where}{band}. ", { when: when || t("recently"), band,
                                               where: where ? t(" with {list}", { list: where }) : "" }) +
         (auto ? t("It is measured again by itself if the model, the parallel requests or the context change, or if the text is " +
                   "outside this size.")
               : t("The automatic measurement is off: if the model, the parallel requests or the context change, the questions go " +
                   "back to one call until you press Optimize now."));
}
const speedLimit = (max, why) => t("At most {n} calls together: {why}.", { n: max ?? "?", why: String(why).replace(/\.$/, "") });
function speedNote(s) {
  const p = s.piano;
  if (!p || s.kind === "stale") return "";
  const limit = p.perche ? speedLimit(p.max_gruppi, p.perche) : "";
  const tokens = s.kind === "diviso"
    ? t(" Every call reads the text again: with {n} calls the input tokens counted in Usage are about {n} times those of one.",
        { n: p.gruppi.length }) : "";
  return (limit + tokens).trim();
}
function speedOthers(modulo, modelId) {
  const parts = Object.entries(modulo.ottimizzazione?.piani || {}).filter(([m]) => m !== modelId).map(([m, p]) => {
    const day = speedDay(p.quando);
    const what = p.esito === "diviso" && p.gruppi?.length > 1
      ? t("{n} calls together, {x}× faster", { n: p.gruppi.length, x: speedTimes(p.guadagno) }) : t("one call");
    return `${m} ${what}${day ? t(" (measured on {day})", { day }) : ""}`;
  });
  return parts.length ? t("Also: {list}.", { list: parts.join("; ") }) : "";
}
function speedLine(text, details) {
  const line = $("speed-line");
  line.replaceChildren(el("span", "", text));
  if (details) {
    const link = el("button", "speed-link", t("details"));
    link.type = "button";
    link.setAttribute("aria-controls", "speed-panel");
    line.append(link);
  }
}
function speedLineText(s) {
  return { cloud: t("Speed: in the cloud the questions are not split."), none: t("Speed: to measure."),
           stale: t("Speed: to measure again (the model has changed)."), una: t("Speed: one call, already the fastest."),
           diviso: s.piano ? t("Speed: {n} calls together, {x}× faster.",
                               { n: s.piano.gruppi?.length, x: speedTimes(s.piano.guadagno) }) : "" }[s.kind] || "";
}

// ---------- table of the runs: from the runs saved in the plan, or row by row during Optimize now
// stopped only because slow (not repeated, or not tried after the early stop): gray, not an error
const speedOut = (motivo) => /non ripetut|non provat|stop anticipato|not repeated|not tried|early stop/.test(motivo || "");  // it: PC
function speedRowFrom(prova) {
  return { id: prova.id, nome: prova.nome, tipo: prova.tipo, chiamate: prova.chiamate, gruppi: prova.gruppi,
           campioni: Array.isArray(prova.campioni) ? prova.campioni.slice() : prova.ms != null ? [prova.ms] : [],
           ms: prova.ms ?? null, diff: prova.diff ?? null, valida: prova.valida ?? null, scelta: !!prova.scelta,
           motivo: prova.motivo || null, out: speedOut(prova.motivo) };
}
function speedPrecision(r) {
  if (r.tipo === "una") return r.diff ? t("noise {diff}", { diff: speedDiff(r.diff) }) : t("reference");  // it: kind
  if (r.diff == null) return "—";
  return `${r.valida === false ? t("different##answers") : t("same##answers")} · ${speedDiff(r.diff)}`;
}
function speedVerdict(r, final) {
  if (r.scelta) return t("chosen");
  if (r.motivo) return r.motivo;
  if (r.valida === false) return t("different answers");
  if (r.tipo === "una") return t("base of the comparison");  // it: kind
  if (!final) return !r.campioni.length ? t("waiting") : r.diff != null ? t("same answers") : t("time measured");
  return r.diff != null ? t("valid, slower") : "—";
}
function speedPaint(rows, final) {
  const body = $("speed-table").tBodies[0];
  body.replaceChildren();
  for (const r of rows) {
    const tr = el("tr", r.scelta ? "best" : r.valida === false || (r.motivo && !r.out) ? "bad" : r.out ? "out"
                        : !final && !r.campioni.length ? "wait" : "");
    tr.dataset.id = String(r.id);
    const ms = speedMedian(r.campioni) ?? r.ms;
    const cells = [[r.nome, "", r.gruppi ? r.gruppi.map((g) => g.join(", ")).join(" | ") : ""], [String(r.chiamate ?? ""), "num"],
                   [ms == null ? "—" : speedMs(ms), "num", r.campioni.length > 1 ? r.campioni.map(speedMs).join(", ") : ""],
                   [String(r.campioni.length), "num"], [speedPrecision(r), "num"], [speedVerdict(r, final), "verdict"]];
    for (const [text, className, title] of cells) {
      const td = el("td", className, text);
      if (title) td.title = title;
      tr.append(td);
    }
    body.append(tr);
  }
  $("speed-table").closest(".table-wrap").hidden = !rows.length;
}
function speedPlanRows(s) {
  const prove = s.piano?.prove || [];
  const rows = prove.map(speedRowFrom);
  // with the outcome of one call the chosen one is the single call
  if (s.kind === "una" && !rows.some((r) => r.scelta)) rows.filter((r) => r.tipo === "una").forEach((r) => { r.scelta = true; });  // it: kind
  return rows;
}

// ---------- panel: called when the module, the model, the list of the models or the plan change
function renderSpeed() {
  const modulo = key ? templates[currentTemplate] : null, line = $("speed-line"), panel = $("speed-panel");
  refreshSpeedBadges();  // the badges of the list too depend on models, parallel requests and context
  if (!modulo) { line.hidden = true; panel.hidden = true; return; }
  line.hidden = false;
  if ((modulo.questions || []).length < 2) {
    speedLine(t("Speed: one question, nothing to split."), false);
    panel.hidden = true;
    return;
  }
  const s = speedState(modulo, $("model").value);
  if (s.kind === "nomodel") { speedLine(t("Speed: choose a decision model."), false); panel.hidden = true; return; }
  speedLine(speedLineText(s), true);
  panel.hidden = false;
  const running = !!speedRun, mine = running && speedRun.name === modulo.name;
  const badge = $("speed-badge");
  badge.hidden = !["diviso", "una", "stale"].includes(s.kind);  // it: kind of plan
  badge.classList.toggle("muted", s.kind !== "diviso");
  badge.textContent = s.kind === "diviso"
    ? t("Optimized: {n} calls together, {x}× faster on {model}",
        { n: s.piano.gruppi.length, x: speedTimes(s.piano.guadagno), model: s.model })
    : s.kind === "una" ? t("One call on {model}", { model: s.model }) : s.kind === "stale" ? t("To measure again") : "";  // it: kind of plan
  $("speed-run").disabled = running || s.kind === "cloud";
  $("speed-run").textContent = mine ? t("Optimizing...") : t("Optimize now");
  $("speed-clear").disabled = running || !Object.keys(modulo.ottimizzazione?.piani || {}).length;
  $("speed-auto").checked = modulo.ottimizzazione?.auto !== false;
  $("speed-auto").disabled = running;
  $("speed-summary").textContent = speedSummary(modulo, s);
  $("speed-note").textContent = mine && speedRun.perche ? speedRun.perche : speedNote(s);
  const others = speedOthers(modulo, s.model);
  $("speed-others").textContent = others;
  $("speed-others").hidden = !others;
  if (mine) {  // the table is filled by the events of the test in progress
    speedProgress(speedRun.progress || t("Test in progress..."));
    speedPaint([...speedRun.rows.values()], false);
    return;
  }
  $("speed-progress").hidden = true;
  speedPaint(s.kind === "diviso" || s.kind === "una" ? speedPlanRows(s) : [], true);  // it: kind of plan
}

// ---------- Optimize now: it measures with the input written in the module (or the first row of the uploaded CSV)
function speedCanon(format, input, questions) {
  const items = (q) => (q.choices || q.levels || []).map((o) => [String(o.value ?? o.label ?? "").trim(),
                                                                   String(o.description ?? "").trim()]);
  return JSON.stringify([format || "text", input ?? "", (questions || []).map((q) => [q.type, q.name,
    String(q.instructions ?? "").trim(), String(q.if_true ?? "").trim(), String(q.if_false ?? "").trim(), items(q)])]);
}
function speedEdited(modulo) {
  if (!modulo) return true;
  try {
    flushDecisionText();
    return speedCanon(stateFormat(), rawState(), collectQuestions()) !== speedCanon(modulo.state_format, modulo.input, modulo.questions);
  } catch {
    return true;  // the editor has an error: saving will say it
  }
}
function speedProgress(text) {
  if (speedRun) speedRun.progress = text;  // to draw the panel again when coming back to this module during the test
  $("speed-progress").hidden = false;
  $("speed-progress").textContent = text;
}
function speedEvent(ev) {
  const run = speedRun, show = () => currentTemplate === run.name && !$("speed-panel").hidden;
  const say = (text) => { run.progress = text; if (show()) speedProgress(text); };
  if (ev.event === "start") {
    run.rows = new Map((ev.candidati || []).map((c) => [c.id, speedRowFrom({ ...c, campioni: [] })]));
    run.totale = ev.totale || run.rows.size;
    if (ev.limiti?.perche) run.perche = speedLimit(ev.limiti.max_gruppi, ev.limiti.perche);
    say(t("Run 0 of {total}: single reference call...", { total: run.totale }));
    if (show() && run.perche) $("speed-note").textContent = run.perche;
  } else if (ev.event === "riferimento") {
    const r = run.rows.get(0);
    if (r && ev.ms != null) r.campioni = [ev.ms];
    say(t("Single call: {ms}. Now the splits...", { ms: speedMs(ev.ms) }));
  } else if (ev.event === "prova") {
    const r = run.rows.get(ev.id);
    if (!r) return;
    if (ev.fase === "precisione") {
      if (ev.diff != null) r.diff = ev.diff;
    } else if (Array.isArray(ev.campioni)) r.campioni = ev.campioni.slice();
    else if (ev.ms != null) r.campioni.push(ev.ms);
    if (ev.valida != null) r.valida = ev.valida;
    if (ev.motivo) r.motivo = ev.motivo;
    run.fatte = ev.fatte ?? run.fatte + 1;
    run.totale = Math.max(ev.totale || 0, run.fatte);
    const values = { n: run.fatte, total: run.totale, split: r.nome };
    say(ev.fase === "precisione" ? t("Run {n} of {total}: {split} (check of the answers)...", values)
                                 : t("Run {n} of {total}: {split}...", values));
  } else if (ev.event === "scartata") {
    const r = run.rows.get(ev.id);
    if (!r) return;
    r.motivo = ev.motivo || r.motivo || t("discarded");
    r.out = speedOut(r.motivo);
  } else if (ev.event === "done") run.done = ev;
  else if (ev.event === "error") run.failure = ev.message || t("optimization failed");
  if (show()) speedPaint([...run.rows.values()], false);
}
async function optimizeNow() {
  if (speedRun) return;
  let modulo = templates[currentTemplate];
  if (!modulo) return setStatus(t("Save the module before optimizing it: the measurement uses the module saved on the PC."), true);
  if (speedEdited(modulo)) {
    if (!confirm(t("The module has unsaved changes: save them and optimize?"))) return;
    await saveTemplate();
    modulo = templates[currentTemplate];
    if (!modulo || speedEdited(modulo)) return;  // not saved: saveTemplate has already written the error
  }
  const model = $("model").value, m = models.find((x) => x.id === model);
  if (!m) return setStatus(t("Choose a decision model of LM Studio."), true);
  if (m.provider !== "lmstudio") {
    return setStatus(t("Optimize now is only for the decision models of LM Studio on the PC: the models in the cloud have limits of " +
                       "requests per minute and costs by the token."), true);
  }
  if (modulo.questions.length < 2) return setStatus(t("With only one question there is nothing to split."), true);
  const typed = currentValues(), variables = {};
  for (const name of modulo.variables || []) variables[name] = typed[name] ?? "";
  const empty = Object.keys(variables).filter((name) => !String(variables[name]).trim());
  if (empty.length) return setStatus(t("Write a value for {list}: a real input is needed to measure.", { list: empty.join(", ") }), true);
  const name = modulo.name;
  speedRun = { name, model, rows: new Map(), fatte: 0, totale: 0, done: null, failure: null };
  renderSpeed();
  speedPaint([], false);
  speedProgress(t("Preparing the test: waiting for the model to be free..."));
  setStatus(t("Optimizing {name} on {model}: it tries the splits of the questions, a couple of minutes at most.", { name, model }));
  try {
    await e2eStream("POST", "/lmsnet/templates/optimize", { name, variables, images: images.map((i) => i.data), model }, speedEvent);
  } catch (e) {
    speedRun.failure = speedRun.failure || speedOld(e);
  }
  const { done, failure } = speedRun;
  speedRun = null;
  if (done && templates[name]) {
    if (done.ottimizzazione) templates[name].ottimizzazione = done.ottimizzazione;
    else delete templates[name].ottimizzazione;
  }
  renderSpeed();
  refreshSpeedBadges();
  if (done) {
    if (currentTemplate === name && Array.isArray(done.answers) && done.answers.length === $("questions").children.length) {
      showAnswers(done.answers);  // the single reference call: the answers of the measured input
    }
    const p = done.piano || {};
    setStatus(p.esito === "diviso"
      ? t("Done: from now on {name} on {model} starts in {n} calls together, {x} times faster.",
          { name, model, n: p.gruppi.length, x: speedTimes(p.guadagno) })
      : p.motivo ? t("Done: {name} on {model} stays in one call ({why}).", { name, model, why: p.motivo })
      : t("Done: {name} on {model} stays in one call.", { name, model }));
  } else {
    setStatus(failure ? t("Optimization failed: {error}", { error: failure }) : t("Optimization stopped before the end."), true);
  }
}

// program on the PC of an older version: the endpoint is not there yet (403)
const speedOld = (e) => olderProgram(e)
  ? t("the program on the PC is an older version: update it to optimize the modules") : e.message;

// ---------- Remove optimization and the box “measure automatically”
async function setOptimization(change, done) {
  const modulo = templates[currentTemplate];
  if (!modulo || speedRun) return;
  try {
    const result = await e2eJson("POST", "/lmsnet/templates/optimize/set", { name: modulo.name, ...change });
    if (result.ottimizzazione) modulo.ottimizzazione = result.ottimizzazione;
    else delete modulo.ottimizzazione;
    setStatus(done);
  } catch (e) {
    setStatus(speedOld(e), true);
  }
  renderSpeed();
  refreshSpeedBadges();
}
function clearOptimization() {
  return setOptimization({ clear: true }, $("speed-auto").checked
    ? t("Optimization removed. With “measure automatically” on, the next evaluation measures again.")
    : t("Optimization removed: the questions start in a single call."));
}
function toggleAuto() {
  const on = $("speed-auto").checked;
  return setOptimization({ auto: on }, on ? t("Automatic measurement on for this module.")
                                          : t("Automatic measurement off: this module is measured only with Optimize now."));
}

// ---------- after an evaluation that measured the module (Evaluate, rows of a CSV): the modules are loaded again only once
let speedReload = 0;
function speedMeasured() {
  clearTimeout(speedReload);
  speedReload = setTimeout(() => refreshTemplates().catch(() => {}), 300);
}

// ---------- after Evaluate: the calls together in the statistics and the measurement just made
function speedGroupsText(result) {
  const count = result?.groups?.count;
  if (!(count > 1)) return "";
  const tokens = result.usage?.input_tokens;
  const all = tokens != null ? t(", {n} input tokens in all", { n: fullNumber(tokens) }) : "";
  if (result.groups.motivo === "contesto")  // it: value from capienza.py: together they do not fit, one at a time in a row
    return t(", one question at a time ({n} calls in a row): together they do not fit in the model's context", { n: count }) + all;
  return t(" in {n} calls together (module speed)", { n: count }) + all;
}
function speedNewsText(result) {
  let text = "";
  if (result?.groups?.fallback) text += t(" A group of questions gave an error and was done again in a single call.");
  const o = result?.ottimizzazione;
  if (o) {
    text += o.esito === "diviso"
      ? t(" The program measured the speed of this module: from now on {n} calls together, {x} times faster.",
          { n: o.chiamate, x: speedTimes(o.guadagno) })
      : t(" The program measured the speed of this module: a single call is still the fastest.");
  }
  return text;
}
