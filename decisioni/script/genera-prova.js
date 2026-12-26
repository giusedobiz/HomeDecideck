// Generate with the LLM: “Try before saving”. A module is evaluated with the chosen decision model on the test values (the
// example of the LLM, which can be edited), like Evaluate in the Modules tab; a flow runs on the test inputs like Run in the
// Flows tab, in the chosen area (its modules; the rows of the Save results blocks go into the files as always). Nothing is
// saved: you look at the result and then decide.
let genProvaBusy = false;

function genProvaCampi(r) {
  const nomi = r.tipo === GEN_FLOW ? r.oggetto.inputs : (r.oggetto.variables || []);
  const box = $("gen-prova-campi");
  box.textContent = "";
  for (const nome of nomi) {
    const label = el("label", "", nome);
    const field = Object.assign(el("textarea"), { rows: 2, value: r.prova?.[nome] ?? r.esempio?.[nome] ?? "" });
    field.dataset.campo = nome;
    field.addEventListener("input", () => { r.prova = { ...(r.prova || {}), [nome]: field.value }; });
    label.append(field);
    box.append(label);
  }
  if (!nomi.length) box.append(el("p", "fine", r.tipo === GEN_FLOW ? t("The flow has no input fields.") : t("The module has no variables.")));
}

function genProvaModelli(r) {
  const sel = $("gen-prova-modello"), prima = sel.value;
  sel.textContent = "";
  for (const m of models) sel.add(new Option(`${m.name || m.id}${m.loaded ? "" : t(" · to load")}`, m.id));
  const voluto = r.oggetto.model || prima;
  const caricato = models.find((m) => m.loaded)?.id;
  sel.value = models.some((m) => m.id === voluto) ? voluto : caricato || models[0]?.id || "";
}

function renderGenProva() {
  const r = genRis;
  if (!r) return;
  const flusso = r.tipo === GEN_FLOW;
  genProvaCampi(r);
  $("gen-prova-modello-l").hidden = flusso;
  if (!flusso) genProvaModelli(r);
  $("gen-prova-vai").textContent = flusso ? t("Run") : t("Evaluate");
  $("gen-prova-nota").textContent = flusso
    ? t("It runs in the area {area} with its modules; the Save results blocks write the row in the files as always.", { area: genAreaName(r.area) })
    : t("The answers of the decision model on the test values, without saving the module.");
  $("gen-prova-esito").textContent = "";
}

function genValori() {
  const valori = {};
  for (const field of $("gen-prova-campi").querySelectorAll("textarea")) valori[field.dataset.campo] = field.value;
  return valori;
}

async function genProvaModulo(r, esito) {
  const m = r.oggetto, valori = genValori(), modello = $("gen-prova-modello").value;
  const vuoti = Object.keys(valori).filter((k) => !valori[k].trim());
  if (vuoti.length) throw new Error(t("Write a value for {fields}.", { fields: vuoti.join(", ") }));
  if (!modello) throw new Error(t("No decision model downloaded in LM Studio."));
  const domande = substitute(m.questions, valori), stato = substitute(m.input, valori);
  const t0 = performance.now();
  const res = await e2eJson("POST", "/v1/systemone", { model: modello, state: stato, questions: toSystemOne(domande) },
                            r.area, { label: t("{name} (try from Generate)", { name: m.name }) });
  const risposte = fromSystemOne(res.answers, domande);
  const lista = el("ul", "gen-risposte");
  risposte.forEach((a, i) => {
    const li = el("li");
    li.append(nameEl("tpl-name", domande[i].name), renderAnswer(a));
    lista.append(li);
  });
  esito.append(el("p", "fine", t("Evaluated by {model} in {s} s.", { model: modello, s: decimal((performance.now() - t0) / 1000, 1) })), lista);
}

async function genProvaFlusso(r, esito) {
  const valori = genValori(), nodi = {};
  let fine = null;
  const t0 = performance.now();
  await e2eStream("POST", "/lmsnet/run_flow", { flow: r.oggetto, inputs: valori, images: [] }, (ev) => {
    if (ev.event === "node" && ev.status !== "running") nodi[ev.id] = ev;
    else if (ev.event === "done") fine = ev;
    else if (ev.event === "error") throw new Error(ev.message);
  }, { area: r.area, label: t("{name} (try from Generate)", { name: r.oggetto.name }) });
  const stati = fine?.nodes || nodi;
  const lista = el("ul", "gen-esecuzione");
  for (const n of r.oggetto.nodes) {
    if (n.type === "start") continue;
    const s = stati[n.id] || { status: "skipped" };
    const li = el("li", `gen-stato-${s.status}`);
    const segno = { done: "✓", error: "✗", skipped: "–" }[s.status] || "?";
    li.append(el("span", "gen-segno", segno), nameEl("tpl-name", n.id), el("span", "gen-badge", genNomeBlocco(n)));
    const cosa = s.status === "error" || s.status === "skipped" ? s.reason || s.error || ""
      : s.answers ? Object.entries(s.answers).map(([k, a]) => `${k}: ${answerText(a)}`).join(", ")
        : "result" in s ? portName(s.result ? "vero" : "falso") : s.branch ? t("branch {name}", { name: offCanvasName(n, s.branch) })  // it: stored names
          : s.outputs ? Object.entries(s.outputs).filter(([, v]) => v !== "" && v != null).slice(0, 4)
            .map(([k, v]) => `${offCanvasName(n, k)}: ${short(k === "ok" || k === "valido" ? portName(v) : String(v), 60)}`).join(", ") : s.saved ? t("row saved") : "";
    if (cosa) li.append(el("span", "fine", ` ${cosa}`));
    lista.append(li);
  }
  const errori = Object.values(stati).filter((s) => s.status === "error").length;
  esito.append(el("p", errori ? "fine bad" : "fine", t("Done in {s} s", { s: decimal((performance.now() - t0) / 1000, 1) }) +
                  (errori ? tn(": {n} block failed.", ": {n} blocks failed.", errori) : ".")), lista);
}

// short text of an answer of a module (yes/no with the probability, the choice, the level)
function answerText(a) {
  if (!a || typeof a !== "object") return String(a ?? "");
  if (a.type === "predicate") return `${portName(a.probability >= 0.5 ? "sì" : "no")} (${Math.round((a.probability || 0) * 100)}%)`;
  if (a.type === "choice") return a.choice ?? "";
  if (a.type === "score") return a.probabilities?.[Math.round(a.score || 0)]?.label ?? String(a.score ?? "");
  return "";
}

async function genProva() {
  const r = genRis;
  if (!r || genProvaBusy) return;
  const esito = $("gen-prova-esito"), bottone = $("gen-prova-vai"), testo = bottone.textContent;
  esito.textContent = "";
  genProvaBusy = true;
  bottone.disabled = true;
  bottone.textContent = r.tipo === GEN_FLOW ? t("Running...") : t("Evaluating...");
  try {
    if (r.tipo === GEN_FLOW) await genProvaFlusso(r, esito);
    else await genProvaModulo(r, esito);
    r.provato = true;
  } catch (e) {
    esito.append(el("p", "fine bad", e.message));
  } finally {
    genProvaBusy = false;
    bottone.disabled = false;
    bottone.textContent = testo;
  }
}

$("gen-prova-vai").addEventListener("click", genProva);
