// Generate with the LLM (Generate tab): modules and flows in one place. You describe in words what you need, choose the
// LLM on the PC (default flint) and the area; the program has the LLM design it (crea_modulo / crea_flusso), checks it and
// shows the preview (genera-anteprima.js). There you try it (genera-prova.js), ask the LLM to change something (“Edit with
// the LLM”), save it in the chosen area, open it in the editor, optimize prompt and questions (the Shorter prompt of the
// Modules tab, with its changes to accept or not).
// A flow uses the modules of the chosen area and saves the new ones there at once (without them, the check and Run would
// not work): so, with a generated flow, the area can no longer be changed (Discard and generate again in another one).
let genBusy = false, genRis = null;  // it: names. genRis: {tipo, area, oggetto, esempio, moduli, errori, note, salvato, descrizione}
const GEN_FLOW = "flusso", GEN_MODULE = "modulo";  // it: internal names of the two kinds (also the keys of lasciaModifiche)
const GEN_PATH = { modulo: "/lmsnet/templates/crea", flusso: "/lmsnet/flows/crea" };

const genTipo = () => ($("gen-tipo-flusso").checked ? GEN_FLOW : GEN_MODULE);

function genPasso(testo) {
  const ol = $("gen-passi");
  ol.hidden = false;
  ol.append(el("li", "", testo));
}

function openGenera() {
  fillGenAreas(genRis?.tipo === GEN_FLOW ? genRis.area : undefined);
  if (!genLlmPronti) loadGenLlm();
  renderGenEsempi();
  syncGenArea();
}

// from Modules and Flows (“Generate”): the Generate tab with the chosen kind and the open area (if it can be written)
function showGenera(tipo) {
  $(tipo === GEN_FLOW ? "gen-tipo-flusso" : "gen-tipo-modulo").checked = true;
  showView("genera");
  if (!genRis && !isLockedArea()) fillGenAreas(currentArea);
  $("gen-desc").focus();
}

function syncGenArea() {
  const bloccata = genRis?.tipo === GEN_FLOW;
  $("gen-area").disabled = genBusy || bloccata;
  $("gen-vai").disabled = genBusy;
  $("gen-modifica-vai").disabled = genBusy;
  $("gen-nota-area").textContent = bloccata
    ? t("The flow uses the modules of the area {area} (the new ones are already saved there): it is saved there. For another area, Discard and generate again.",
        { area: genAreaName(genRis.area) })
    : genTipo() === GEN_FLOW ? t("The flow will use the modules of this area; it creates the missing ones and saves them here.") : "";
}

function genEvento(ev, tipo, stato) {
  const llm = stato.llm, flow = tipo === GEN_FLOW;
  if (ev.event === "start") {
    stato.llm = (ev.llm || "").split("/").pop() || llm;
    const now = { llm: stato.llm };
    genSay(ev.modifica ? (flow ? t("{llm} is editing the flow…", now) : t("{llm} is editing the module…", now))
                       : (flow ? t("{llm} is designing the flow…", now) : t("{llm} is designing the module…", now)));
  } else if (ev.event === "carico") {
    genSay(t("Loading {llm} in LM Studio: it can take a minute, and to make room for it the program may unload other models…", { llm }));
    genPasso(t("Loading {llm}", { llm }));
  } else if (ev.event === "scrittura" || ev.event === "passo") {
    const step = ev.event === "passo" ? t(" (answer {n} of at most {max})", { n: ev.n, max: ev.di }) : "";
    genSay(flow ? t("{llm} is working on the flow{step}…", { llm, step }) : t("{llm} is working on the module{step}…", { llm, step }));
    if (ev.event === "passo") genPasso(t("Answer {n} of {llm}", { n: ev.n, llm }));
  } else if (ev.event === "moduli") {  // it: event of the program
    genSay(tn("{llm} is creating a missing module…", "{llm} is creating {n} missing modules…", ev.n, { llm }));
  } else if (ev.event === "modulo") {  // it: event of the program
    genPasso(ev.nome ? tn("Module {name} created ({n} question)", "Module {name} created ({n} questions)", ev.domande, { name: ev.nome })
                     : t("Module not created: {error}", { error: ev.errore }));
  } else if (ev.event === "correzione") {
    const reason = ev.motivo || `${tn("{n} error", "{n} errors", ev.n)}: ${(ev.errori || []).slice(0, 2).join("; ")}`;
    genSay(t("{llm} is correcting ({reason})…", { llm, reason }));
    genPasso(t("Correction: {reason}", { reason }));
  } else if (ev.event === "done") stato.fine = ev;
  else if (ev.event === "error") throw new Error(ev.message);
}

// a run of the LLM: new (base null) or a change of what is there (base + modifica)
async function generaCon(tipo, area, descrizione, base = null, modifica = "") {
  genBusy = true;
  syncGenArea();
  $("gen-passi").textContent = "";
  $("gen-passi").hidden = true;
  const t0 = performance.now(), stato = { llm: ($("gen-llm").value || "").split("/").pop() || t("the LLM"), fine: null };
  const body = { descrizione, esempio: $("gen-esempio").value, llm: $("gen-llm").value, ...(base ? { base, modifica } : {}) };
  try {
    await e2eStream("POST", GEN_PATH[tipo], body, (ev) => genEvento(ev, tipo, stato), { area });
    const f = stato.fine;
    if (!f) throw new Error(t("generation interrupted before the end"));
    const prima = base ? genRis : null;
    genRis = { tipo, area, descrizione, oggetto: tipo === GEN_FLOW ? f.flusso : f.modulo,
               esempio: { ...(prima?.prova || prima?.esempio || {}), ...(f.esempio || {}) },
               moduli: [...new Set([...(prima?.moduli || []), ...(f.moduli || []).map((m) => m.name)])],
               errori: f.errori || [], note: f.note || [], salvato: false, moduliArea: [] };
    const s = decimal((performance.now() - t0) / 1000, 1);
    const done = { name: genRis.oggetto.name, llm: stato.llm, s }, flow = tipo === GEN_FLOW;
    genSay((base ? (flow ? t("Flow {name} edited by {llm} in {s} s.", done) : t("Module {name} edited by {llm} in {s} s.", done))
                 : (flow ? t("Flow {name} designed by {llm} in {s} s.", done) : t("Module {name} designed by {llm} in {s} s.", done))) +
           t(" Try it below, then save it in {area} or open it in the editor.", { area: genAreaName(area) }));
    if (flow) genRis.moduliArea = (await e2eJson("GET", "/lmsnet/templates", null, area)).templates || [];
    renderGenRisultato();
    if (genRis.moduli.length && area === currentArea) refreshTemplates().catch(() => {});
    return true;
  } catch (e) {
    genSay(e.message, true);
    return false;
  } finally {
    genBusy = false;
    syncGenArea();
  }
}

async function genera() {
  if (genBusy) return;
  const tipo = genTipo(), area = $("gen-area").value, descrizione = $("gen-desc").value.trim();
  if (!area || area === GEN_NUOVA_AREA) return genSay(t("Choose the area to save in (or create one)."), true);
  if (descrizione.length < 10) {
    $("gen-desc").focus();
    return genSay(tipo === GEN_FLOW ? t("Describe what the flow must do (at least a few words).") : t("Describe what the module must do (at least a few words)."), true);
  }
  genRis = null;
  $("gen-risultato").hidden = true;
  await generaCon(tipo, area, descrizione);
}

// “Edit with the LLM”: the LLM receives what is there (with the name typed) and what to change
async function genModifica() {
  const r = genRis, modifica = $("gen-modifica").value.trim();
  if (!r || genBusy) return;
  if (modifica.length < 3) {
    $("gen-modifica").focus();
    return genSay(t("Write what to change."), true);
  }
  let nome;
  try { nome = genNome(); } catch (e) { return genSay(e.message, true); }
  const area = r.tipo === GEN_FLOW ? r.area : $("gen-area").value;
  if (await generaCon(r.tipo, area, r.descrizione, { ...r.oggetto, name: nome }, modifica)) $("gen-modifica").value = "";
}

function genLista(id, righe) {
  const ul = $(id);
  ul.textContent = "";
  for (const r of righe) ul.append(el("li", "", r));
  ul.hidden = !righe.length;
}

function renderGenRisultato() {
  const r = genRis;
  $("gen-risultato").hidden = !r;
  if (!r) return;
  const o = r.oggetto, flow = r.tipo === GEN_FLOW;
  $("gen-titolo").textContent = flow ? t("Flow {name}", { name: o.name }) : t("Module {name}", { name: o.name });
  $("gen-sommario").textContent = [o.description,
    flow ? tn("{n} block##summary", "{n} blocks", o.nodes.length - 1) + ", " + tn("{n} wire##summary", "{n} wires", o.links.length)
         : tn("{n} question##summary", "{n} questions", o.questions.length),
    r.moduli.length ? t("new modules saved in {area}: {names}", { area: genAreaName(r.area), names: r.moduli.join(", ") }) : ""].filter(Boolean).join(" · ");
  $("gen-anteprima").textContent = "";
  $("gen-anteprima").append(flow ? genAnteprimaFlusso(o, r.moduli, r.moduliArea) : genAnteprimaModulo(o));
  genLista("gen-errori", r.errori.map((e) => t("To fix: {error}", { error: e })));
  genLista("gen-note", r.note);
  $("gen-nome").value = o.name;
  $("gen-salva").textContent = t("Save in {area}", { area: genAreaName(flow ? r.area : $("gen-area").value) });
  $("gen-esito").textContent = "";
  renderGenProva();
  renderGenOttimizza();
  syncGenArea();
}

// “Optimize prompt and questions”: the module (or the new modules of the flow) in the Shorter prompt of the Modules tab
function renderGenOttimizza() {
  const r = genRis, box = $("gen-ottimizza");
  box.textContent = "";
  const nomi = r.tipo === GEN_FLOW ? r.moduli : [null];
  if (!nomi.length) return;
  box.append(el("span", "fine", r.tipo === GEN_FLOW ? t("Optimize prompt and questions of the new modules:") : ""));
  for (const nome of nomi) {
    const b = el("button", "", nome ? t("Optimize {name}", { name: nome }) : t("Optimize prompt and questions"));
    b.type = "button";
    b.title = t("Shorter prompt: the same answers with fewer tokens. It opens in the Modules tab, where you accept or discard the changes.");
    b.addEventListener("click", () => genOttimizza(nome));
    box.append(b);
  }
}

async function genOttimizza(nome) {
  const r = genRis;
  if (!r || !genLascia(GEN_MODULE, r.area)) return;
  if (!nome) {  // the generated module: first it is saved (the optimization checks on the saved module)
    if (!r.salvato && !(await genSalva())) return;
    nome = r.oggetto.name;
  }
  const area = r.area;
  await switchArea(area);
  showView("work");
  loadTemplate(nome);
  if (!templates[nome]) return setStatus(t("The module {name} is not in the area {area}.", { name: nome, area: genAreaName(area) }), true);
  const valori = r.tipo === GEN_MODULE ? (r.prova || r.esempio || {}) : {};
  for (const [k, v] of Object.entries(valori)) setVar(k, v);
  $("shorten-panel")?.scrollIntoView({ block: "start" });
  shortenNow();  // the Shorter prompt box shows steps, table and Apply / Discard
}

function genNome() {
  const nome = $("gen-nome").value.trim();
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(nome)) {
    $("gen-nome").focus();
    throw new Error(t("Name: letters, numbers, _ and -, at most 64 characters."));
  }
  return nome;
}

async function genSalva() {
  const r = genRis;
  if (!r) return false;
  const esito = $("gen-esito");
  try {
    const nome = genNome(), flow = r.tipo === GEN_FLOW, area = flow ? r.area : $("gen-area").value;
    if (!area || area === GEN_NUOVA_AREA) throw new Error(t("Choose the area to save in."));
    const [lista, salva] = flow ? ["flows", "/lmsnet/flows"] : ["templates", "/lmsnet/templates"];
    const esistenti = (await e2eJson("GET", salva, null, area))[lista] || [];
    if (esistenti.some((x) => x.name === nome) && !confirm(t("{area} already has {name}: replace it?", { area: genAreaName(area), name: nome }))) return false;
    r.oggetto = { ...r.oggetto, name: nome };
    const data = await e2eJson("POST", salva, r.oggetto, area);
    r.salvato = true;
    r.area = area;
    if (area === currentArea) {
      if (flow) await refreshFlows().catch(() => {});
      else await refreshTemplates().catch(() => {});
    }
    const errori = data.check?.errors?.length || 0;
    esito.classList.toggle("error", errori > 0);
    const saved = { name: nome, area: genAreaName(area) };
    esito.textContent = (flow ? t("Flow {name} saved in {area}", saved) : t("Module {name} saved in {area}", saved)) +
      (errori ? tn(", with {n} error to fix in the editor before running it.", ", with {n} errors to fix in the editor before running it.", errori) : ".");
    return true;
  } catch (e) {
    esito.classList.add("error");
    esito.textContent = e.message;
    return false;
  }
}

// opening what was generated in the editor removes what is there: in another area from the other editor too
const genLascia = (tipo, area) => lasciaModifiche(area === currentArea ? { [tipo]: true } : TUTTO);
// opens the area and the editor (Modules or Flows) with what was generated, saved or not
async function genApri() {
  const r = genRis;
  if (!r) return;
  let nome;
  try { nome = genNome(); } catch (e) { $("gen-esito").textContent = e.message; return; }
  const area = r.tipo === GEN_FLOW ? r.area : $("gen-area").value;
  const valori = r.prova || r.esempio || {};
  if (!genLascia(r.tipo, area)) return;
  await switchArea(area);
  r.aperto = true;  // from here on the editor keeps it
  if (r.tipo === GEN_FLOW) {
    showView("flows");
    const o = r.oggetto;
    flowDraft = JSON.parse(JSON.stringify({ name: nome, description: o.description, inputs: o.inputs, nodes: o.nodes, links: o.links }));
    currentFlow = r.salvato && r.area === area ? nome : "";
    $("flow-name").value = nome;
    $("flow-desc").value = o.description || "";
    flowRunValues = { ...valori };
    flowSel = null;
    improntaFlusso = r.salvato ? improntaTela() : "";  // never saved: it asks before losing it
    renderFlow();
    setStatus(r.salvato ? t("Flow {name} on the canvas. The test values are in Run.", { name: nome })
                        : t("Flow {name} on the canvas: it is not saved, press Save flow. The test values are in Run.", { name: nome }));
  } else {
    showView("work");
    applyTemplate({ ...r.oggetto, name: nome });
    for (const [k, v] of Object.entries(valori)) setVar(k, v);
    markCurrent(r.salvato && templates[nome] ? nome : "");
    segnaModulo(r.salvato && templates[nome] ? nome : "");
    if (!r.salvato) improntaModulo = "";  // never saved: it asks before losing it
    setStatus(r.salvato ? t("Module {name} in the editor, with an example in the variables.", { name: nome })
                        : t("Module {name} in the editor, with an example in the variables: it is not saved, press Save module.", { name: nome }));
  }
}

function genScarta() {
  genRis = null;
  renderGenRisultato();
  genSay("");
  $("gen-passi").textContent = "";
  $("gen-passi").hidden = true;
  syncGenArea();
}

$("gen-vai").addEventListener("click", genera);
$("gen-salva").addEventListener("click", genSalva);
$("gen-apri").addEventListener("click", genApri);
$("gen-scarta").addEventListener("click", genScarta);
$("gen-modifica-vai").addEventListener("click", genModifica);
for (const id of ["gen-tipo-modulo", "gen-tipo-flusso"]) $(id).addEventListener("change", () => { renderGenEsempi(); syncGenArea(); });
$("gen-area").addEventListener("change", () => {
  if ($("gen-area").value === GEN_NUOVA_AREA) return genNuovaArea();
  $("gen-area").dataset.prima = $("gen-area").value;
  if (genRis) renderGenRisultato();
});
$("tpl-genera").addEventListener("click", () => showGenera(GEN_MODULE));
$("flow-genera").addEventListener("click", () => showGenera(GEN_FLOW));
