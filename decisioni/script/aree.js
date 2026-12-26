// ---------- areas: tabs like the browser's, each one with its modules and its flows on the PC.
// The open area travels in every request (field area: see e2eJson/e2eStream) and the program uses the archives of that
// area; the active area is remembered by this page (localStorage), the program keeps no sessions.
let areasList = [];
const AREA_KEY = "lmsnet-area";
const TUTTO = { modulo: true, flusso: true };  // changing area empties both editors (non-salvato.js)
// Examples, General, the user's areas and at the end System 🔒, the read-only area of the program (sistema.py)
const areaRank = (a) => (a.id === "esempi" ? 0 : a.id === "generale" ? 1 : a.locked ? 3 : 2);
const sortAreas = (list) => [...list].sort((a, b) => areaRank(a) - areaRank(b));
const isLockedArea = (id = currentArea) => Boolean(areaById(id)?.locked);
const areaById = (id) => areasList.find((a) => a.id === id);
const defaultArea = () => (areaById("generale") ? "generale" : areasList[0]?.id || "generale");

async function fetchAreas() {
  const { areas } = await e2eJson("GET", "/lmsnet/areas");
  areasList = sortAreas(areas || []);
  if (!areaById(currentArea)) currentArea = defaultArea();
  renderAreas();
}

function renderAreas() {
  const box = $("area-tabs");
  box.textContent = "";
  for (const a of areasList) {
    const tab = el("span", a.id === currentArea ? "area-tab on" : "area-tab");
    tab.dataset.id = a.id;
    const name = el("button", "area-name", a.locked ? `🔒 ${a.name}` : a.name);
    name.type = "button";
    name.setAttribute("role", "tab");
    name.setAttribute("aria-selected", String(a.id === currentArea));
    const counts = `${tn("{n} module##count", "{n} modules", a.templates ?? 0)}, ${tn("{n} flow##count", "{n} flows", a.flows ?? 0)}`;
    name.title = a.locked ? t("{name}: area of the program, read only ({counts}). It can be copied to another area.",
                                     { name: a.name, counts })
                          : t("{name}: {counts}. Double click to rename it.", { name: a.name, counts });
    name.setAttribute("aria-label", t("Area {name}, {counts}", { name: a.name, counts }));
    name.addEventListener("click", () => { if (a.id === currentArea || lasciaModifiche(TUTTO)) switchArea(a.id, { focusTab: true }); });
    if (!a.locked) name.addEventListener("dblclick", () => startRenameArea(a.id));
    if (a.locked) tab.classList.add("locked");
    tab.append(name);
    if (a.id !== "generale" && !a.locked) {  // it: area id. General cannot be deleted: it holds the usual modules and flows
      const x = el("button", "area-x", "×");
      x.type = "button";
      x.title = t("Delete the area {name}", { name: a.name });
      x.setAttribute("aria-label", x.title);
      x.addEventListener("click", () => deleteArea(a.id));
      tab.append(x);
    }
    box.append(tab);
  }
}

// at the connection: list of the areas, active area remembered, and the first time the examples of the guide in “Examples”
async function loadAreas() {
  await fetchAreas();
  let stored = "";
  try { stored = localStorage.getItem(AREA_KEY) || ""; } catch {}
  if (areaById(stored)) currentArea = stored;
  showAreaLock();
  renderAreas();
  const examples = areaById("esempi");
  if (examples && seededVersion(examples) < examplesVersion()) {
    try { await seedExamples(seededVersion(examples)); }
    catch (e) { setStatus(t("Examples not ready ({error}): the next connection tries again.", { error: e.message }), true); }
  }
  // a block of the PC just allowed (Forecast, Depth, Brain activity...): the program writes its area with the examples
  // and sends its name; it applies to any block, without listing them here
  const stato = await refreshStrumenti(), nuove = [];
  for (const [tipo, s] of Object.entries(stato || {})) {
    if (s?.area_esempi) nuove.push(t("{area} (examples of the block {block})",
                                     { area: s.area_nome || s.area_esempi, block: TOOLS[tipo]?.label || tipo }));
  }
  if (nuove.length) {
    await fetchAreas();
    renderAreas();
    setStatus(tn("New area: {list}.", "New areas: {list}.", nuove.length, { list: nuove.join(", ") }));
  }
}

async function switchArea(id, { focusTab = false } = {}) {
  if (!areaById(id)) id = defaultArea();
  if (id === currentArea && !focusTab) { renderAreas(); return; }
  if (id === currentArea) return;  // already open: a click on its tab loads nothing again
  currentArea = id;
  try { localStorage.setItem(AREA_KEY, id); } catch {}
  showAreaLock();
  renderAreas();
  newTemplate();  // the editor starts empty: no modules of the previous area saved into this one by mistake
  newFlow();
  try {
    await refreshTemplates();  // it also builds the palette of the flows again: only the modules of this area
    if (!$("flows-view").hidden) await refreshFlows();
    if (currentArea !== id) return;  // meanwhile another area was opened
    const n = Object.keys(templates).length;
    setStatus(tn("Area {name}: {n} module.", "Area {name}: {n} modules.", n, { name: areaById(id)?.name || id }));
  } catch (e) {
    setStatus(e.message, true);
  }
  if (focusTab) $("area-tabs").querySelector(`.area-tab[data-id="${CSS.escape(id)}"] .area-name`)?.focus({ preventScroll: true });
}

// read-only area (System): the page hides what edits it and says so once at the top
function showAreaLock() {
  const locked = isLockedArea();
  document.body.classList.toggle("area-locked", locked);
  let note = $("area-lock-note");
  if (!note) {
    note = el("p", "area-lock-note");
    note.id = "area-lock-note";
    note.setAttribute("role", "note");
    $("areas").after(note);
  }
  note.hidden = !locked;
  note.textContent = locked ? t("🔒 System area: modules and flows of the program. You can look at them, run them and copy them to " +
                                "another area with “Copy to another area”; to change them, work on the copy.") : "";
  if (typeof showTaratura === "function") showTaratura(locked);  // taratura.js: the profiles of the decision models
}

async function createArea() {
  if (!lasciaModifiche(TUTTO)) return;
  const taken = new Set(areasList.map((a) => a.name.toLowerCase()));
  let name = t("New area");
  for (let i = 2; taken.has(name.toLowerCase()); i++) name = t("New area {n}", { n: i });
  try {
    const { area } = await e2eJson("POST", "/lmsnet/areas", { name });
    await fetchAreas();
    await switchArea(area.id);
    startRenameArea(area.id);  // just created: it can get its real name at once (Esc leaves “New area”)
  } catch (e) {
    setStatus(e.message, true);
  }
}

function startRenameArea(id) {
  const a = areaById(id);
  const tab = $("area-tabs").querySelector(`.area-tab[data-id="${CSS.escape(id)}"]`);
  const button = tab?.querySelector(".area-name");
  if (!a || !button) return;
  const input = Object.assign(el("input", "area-rename"), { value: a.name, maxLength: 40 });
  input.setAttribute("aria-label", t("Name of the area {name}", { name: a.name }));
  let done = false;
  const finish = async (save) => {
    if (done) return;
    done = true;
    const name = input.value.trim();
    if (!save || !name || name === a.name) return renderAreas();
    try {
      await e2eJson("POST", "/lmsnet/areas/rename", { id, name });
      await fetchAreas();
      setStatus(t("Area renamed to {name}.", { name }));
    } catch (e) {
      renderAreas();
      setStatus(e.message, true);
    }
  };
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") finish(true);
    else if (e.key === "Escape") finish(false);
    e.stopPropagation();
  });
  input.addEventListener("blur", () => finish(true));
  button.replaceWith(input);
  input.focus();
  input.select();
}

async function deleteArea(id) {
  if (id === currentArea && !lasciaModifiche(TUTTO)) return;
  try {
    await fetchAreas();  // fresh counts: the confirmation depends on what it really holds now
    const a = areaById(id);
    if (!a) return;
    const n = a.templates || 0, m = a.flows || 0;
    if ((n || m) && !confirm(t("Delete the area {name}? It holds {modules} and {flows}. Its files are not lost: the program " +
        "moves them to the folder aree/_eliminate next to the program, where they can be recovered.",
        { name: a.name, modules: tn("{n} module##count", "{n} modules", n), flows: tn("{n} flow##count", "{n} flows", m) }))) return;
    await e2eJson("POST", "/lmsnet/areas/delete", { id });
    const wasCurrent = currentArea === id;
    await fetchAreas();
    if (wasCurrent) { currentArea = ""; await switchArea(defaultArea()); }
    setStatus(t("Area {name} deleted.", { name: a.name }));
  } catch (e) {
    setStatus(e.message, true);
  }
}

// first connection with the new program: the “Examples” area is filled only once with the examples of the guide.
// The mark is seeded on the PC, not “the area is empty”: the examples you delete later do not come back.
// series of the examples: 1 the first ones, then added in the new ones. seeded on the PC: true (old) = series 1, or the number
const examplesVersion = () => Math.max(1, ...GUIDE_EXAMPLES.map((ex) => ex.added || 1));
const seededVersion = (area) => area.seeded === true ? 1 : Number(area.seeded) || 0;
async function seedExamples(from = 0) {
  // only the examples of the series after “from”: those already prepared and then deleted do not come back
  const fresh = GUIDE_EXAMPLES.filter((ex) => (ex.added || 1) > from);
  setStatus(from ? t("Adding {n} new examples to the Examples area...", { n: fresh.length })
                 : t("Preparing the Examples area with the examples of the guide..."));
  const haveTpl = new Set(((await e2eJson("GET", "/lmsnet/templates", null, "esempi")).templates || []).map((t) => t.name));
  const haveFlow = new Set(((await e2eJson("GET", "/lmsnet/flows", null, "esempi")).flows || []).map((f) => f.name));
  for (const ex of fresh) {
    for (const t of ex.templates) {
      if (haveTpl.has(t.name)) continue;  // never touch a module that is already there (it may have been edited)
      await e2eJson("POST", "/lmsnet/templates", t, "esempi");
      haveTpl.add(t.name);
    }
  }
  for (const ex of fresh) {
    if (haveFlow.has(ex.flow.name)) continue;
    await e2eJson("POST", "/lmsnet/flows", ex.flow, "esempi");
    haveFlow.add(ex.flow.name);
  }
  // last: if it stops before, it is done again
  await e2eJson("POST", "/lmsnet/areas/seeded", { id: "esempi", version: examplesVersion() });
  await fetchAreas();
  if (currentArea === "esempi") await refreshTemplates();
  setStatus(from ? t("New examples in the Examples area: {list}.", { list: fresh.map((ex) => ex.title).join(", ") })
                 : t("Examples area ready: in the first tab there are the examples of the guide, to try and to copy."));
}

// ---------- Copy to another area: a module, or a flow with the modules it uses (the program carries them)
let copyMenu = null;
function closeCopyMenu() {
  copyMenu?.remove();
  copyMenu = null;
}
function openCopyMenu(kind, name, anchor) {
  closeCopyMenu();
  const others = areasList.filter((a) => a.id !== currentArea);
  if (!others.length) return setStatus(t("There are no other areas: create one with the + in the bar of the areas."), true);
  const menu = el("div", "area-copy-menu");
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", t("Copy {name} to another area", { name }));
  menu.append(el("p", "fine", t("Copy “{name}” to:", { name })));
  for (const a of others) {
    const b = el("button", "", a.name);
    b.type = "button";
    b.setAttribute("role", "menuitem");
    b.addEventListener("click", () => copyToArea(kind, name, a));
    menu.append(b);
  }
  document.body.append(menu);
  const r = anchor.getBoundingClientRect();
  menu.style.left = `${Math.max(8, Math.min(r.left, window.innerWidth - menu.offsetWidth - 8))}px`;
  menu.style.top = r.bottom + 4 + menu.offsetHeight <= window.innerHeight
    ? `${r.bottom + 4}px` : `${Math.max(8, r.top - menu.offsetHeight - 4)}px`;
  copyMenu = menu;
  menu.querySelector("button")?.focus();
}
async function copyToArea(kind, name, to) {
  closeCopyMenu();
  try {
    const r = await e2eJson("POST", "/lmsnet/areas/copy", { kind, name, to: to.id });
    setStatus(t("“{name}” copied to the area {area}.", { name: r.copied, area: to.name }) +
              (r.templates?.length ? t(" It brings along the modules: {list}.", { list: r.templates.join(", ") }) : "") +
              (r.flows?.length ? t(" And the body flows: {list}.", { list: r.flows.join(", ") }) : ""));
    await fetchAreas();  // only the counts on the tabs: you stay in the area you are in
  } catch (e) {
    setStatus(e.message, true);
  }
}
document.addEventListener("click", (e) => { if (copyMenu && !copyMenu.contains(e.target)) closeCopyMenu(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeCopyMenu(); });

$("area-new").addEventListener("click", createArea);
$("area-tabs").addEventListener("keydown", (e) => {
  // right/left arrows between the tabs, as in browsers
  if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
  const names = [...$("area-tabs").querySelectorAll(".area-name")];
  const at = names.indexOf(document.activeElement);
  if (at < 0) return;
  e.preventDefault();
  names[(at + (e.key === "ArrowRight" ? 1 : -1) + names.length) % names.length].focus();
});
$("tpl-copy-area").addEventListener("click", (e) => {
  e.stopPropagation();  // the click that opens the menu must not close it (listener on the document)
  if (templates[currentTemplate]) openCopyMenu("template", currentTemplate, e.currentTarget);
});
$("flow-copy-area").addEventListener("click", (e) => {
  e.stopPropagation();
  if (flowsSaved[currentFlow]) openCopyMenu("flow", currentFlow, e.currentTarget);
});
