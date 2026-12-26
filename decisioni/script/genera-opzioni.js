// Generate with the LLM (Generate tab): the menus and the example requests. The LLMs of the PC that the page can use, plus
// the default one (flint) even if it is not loaded yet; the areas to save in, without System 🔒 (it cannot be written), plus
// “+ new area”; the example requests to click (the one with Timestral only if it is allowed).
let genLlmPronti = false;
const GEN_NUOVA_AREA = "@nuova";
const GEN_ESEMPI = {
  modulo: [
    [t("Customer emails"), t("I read customer emails: I want to know if they ask for a refund, which department they go to " +
     "(billing, technical, sales) and how urgent they are.")],
    [t("Reviews"), t("I read the reviews of a product: is the opinion positive? what is it about (price, quality, " +
     "shipping, support) and how angry is the customer?")],
    [t("Suspicious code"), t("I read a PHP code file: does it run system commands? does it use user input without filtering it? " +
     "how risky is it to put it online?")],
  ],
  flusso: [
    [t("Sort and reply"), t("Sort the customer emails: if they ask for a refund an LLM writes a kind reply; save " +
     "department and urgency in a CSV.")],
    [t("Web page"), t("Download a web page from the address I receive, evaluate whether it talks about job offers and, if so, " +
     "save the title of the page and the address.")],
    [t("Sales forecast"), t("I receive the monthly sales: forecast the next 3 months and, if a drop is likely, have an LLM write " +
     "two lines of warning and save them."), () => strumentiStato.timestral?.consentito],
  ],
};

function genSay(testo, errore = false) {
  const m = $("gen-msg");
  m.textContent = testo;
  m.classList.toggle("error", errore);
}

async function loadGenLlm() {
  const sel = $("gen-llm");
  try {
    const data = await e2eJson("GET", "/lmsnet/templates/crea/opzioni");
    const prima = sel.value;
    sel.textContent = "";
    const voci = (data.llm || []).filter((m) => m.consentito || m.id === data.predefinito);
    if (data.predefinito && !voci.some((m) => m.id === data.predefinito)) voci.unshift({ id: data.predefinito, caricato: false });
    voci.sort((a, b) => (b.id === data.predefinito) - (a.id === data.predefinito));
    for (const m of voci) {
      sel.add(new Option(`${m.id.split("/").pop()}${m.id === data.predefinito ? t(" (default)") : ""}${m.caricato ? "" : t(" · to load")}`, m.id));
    }
    if (prima && voci.some((m) => m.id === prima)) sel.value = prima;
    genLlmPronti = true;
  } catch (e) {
    genSay(t("LLMs not listed: {error}", { error: e.message }), true);
  }
}

// the areas that can be written; scelta = the one to set (otherwise the one of before stays, then the open area, then General)
function fillGenAreas(scelta) {
  const sel = $("gen-area");
  const prima = scelta || (sel.value !== GEN_NUOVA_AREA && sel.value) || currentArea;
  sel.textContent = "";
  for (const a of sortAreas(areasList).filter((a) => !a.locked)) sel.add(new Option(a.name || a.id, a.id));
  sel.add(new Option(t("+ new area…"), GEN_NUOVA_AREA));
  const ids = [...sel.options].map((o) => o.value).filter((v) => v !== GEN_NUOVA_AREA);
  sel.value = ids.includes(prima) ? prima : ids.includes(defaultArea()) ? defaultArea() : ids[0] || "";
  sel.dataset.prima = sel.value;
}

// “+ new area” in the menu: it asks for the name, creates it and chooses it (cancelling goes back to the area of before)
async function genNuovaArea() {
  const sel = $("gen-area");
  const nome = (prompt(t("Name of the new area:")) || "").trim();
  if (!nome) { sel.value = sel.dataset.prima || ""; return; }
  try {
    const { area } = await e2eJson("POST", "/lmsnet/areas", { name: nome });
    await fetchAreas();
    renderAreas();
    fillGenAreas(area.id);
    genSay(t("Area {name} created: what you generate is saved there.", { name: area.name }));
  } catch (e) {
    sel.value = sel.dataset.prima || "";
    genSay(e.message, true);
  }
}

const genAreaName = (id) => areaById(id)?.name || id;

function renderGenEsempi() {
  const box = $("gen-esempi");
  box.textContent = "";
  box.append(el("span", "fine", t("Examples:")));
  for (const [titolo, testo, quando] of GEN_ESEMPI[genTipo()]) {
    if (quando && !quando()) continue;
    const b = el("button", "quiet gen-chip", titolo);
    b.type = "button";
    b.title = testo;
    b.addEventListener("click", () => { $("gen-desc").value = testo; $("gen-desc").focus(); });
    box.append(b);
  }
}
