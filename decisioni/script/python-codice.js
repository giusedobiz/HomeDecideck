// ---------- writing the functions of the Python block from this page (from a distance), only after the approval: a dialog
// asks for the password, which travels encrypted and is checked by the PC (strumenti/python_codice.py); the page does not
// know it and does not save it. Unlocked for 15 minutes (a token kept only in memory); after 5 wrong passwords the PC
// locks everything for 15 minutes. Then an editor: name of the file, code, Save on the PC (the previous version stays on
// the PC in funzioni/.versioni), Delete.
let pyGettone = null;  // {valore, scade}: only in memory, it disappears when the page is loaded again

const PY_NUOVO = t(`"""My functions: every public function is a Python block (parameters = inputs, return = outputs)."""


def repeat(text: str, times: int = 2) -> str:
    """Repeats the text, separated by spaces."""
    return " ".join([text] * times)
`);

function pyDialogo(titolo) {
  const d = el("dialog", "py-dialogo");
  d.append(el("h3", "", titolo));
  document.body.append(d);
  d.addEventListener("close", () => d.remove());
  return d;
}

function pySblocca() {
  // the password dialog: it resolves with the token, null if it is closed
  return new Promise((risolvi) => {
    const d = pyDialogo(t("Approve the change of the Python code"));
    const campo = Object.assign(el("input"), { type: "password", autocomplete: "off", placeholder: t("password of the code") });
    campo.setAttribute("aria-label", t("Password to edit the Python functions"));
    const nota = el("p", "fine", t("Whoever knows this password can run any code on the PC. It stays unlocked for 15 minutes."));
    const errore = el("p", "fine bad py-errore");
    const ok = el("button", "primary", t("Unlock")), annulla = el("button", "quiet", t("Cancel"));
    ok.type = annulla.type = "button";
    const riga = el("div", "py-azioni");
    riga.append(ok, annulla);
    d.append(nota, campo, errore, riga);
    let fatto = null;
    const prova = async () => {
      if (!campo.value) return;
      ok.disabled = true; errore.textContent = "";
      try {
        const r = await e2eJson("POST", "/lmsnet/python/sblocca", { password: campo.value });
        pyGettone = { valore: r.gettone, scade: Date.now() + (r.scade_s - 10) * 1000 };
        fatto = pyGettone.valore;
        d.close();
      } catch (e) {
        errore.textContent = e.message;
        campo.select();
      } finally {
        ok.disabled = false;
        campo.value = fatto ? "" : campo.value;
      }
    };
    ok.addEventListener("click", prova);
    campo.addEventListener("keydown", (e) => { if (e.key === "Enter") prova(); });
    annulla.addEventListener("click", () => d.close());
    d.addEventListener("close", () => { campo.value = ""; risolvi(fatto); });
    d.showModal();
    campo.focus();
  });
}

async function pyChiama(percorso, corpo) {
  // a request with the token; if it has expired (or the PC has forgotten it) it asks for the password once
  for (let volta = 0; volta < 2; volta++) {
    if (!pyGettone || pyGettone.scade < Date.now()) {
      pyGettone = null;
      if (!(await pySblocca())) return null;
    }
    try {
      return await e2eJson("POST", percorso, { ...corpo, gettone: pyGettone.valore });
    } catch (e) {
      if (!e.data?.sblocca) throw e;
      pyGettone = null;
    }
  }
  return null;
}

async function pyEditor(file, nodo) {
  // the editor of a file of the funzioni folder (empty file: a new file)
  let codice = PY_NUOVO;
  try {
    if (file) {
      const r = await pyChiama("/lmsnet/python/leggi", { file });
      if (!r) return;
      codice = r.codice;
    } else if (!(pyGettone && pyGettone.scade > Date.now()) && !(await pySblocca())) {
      return;
    }
  } catch (e) {
    return setStatus(e.message, true);
  }
  const d = pyDialogo(file ? t("Edit funzioni/{file}.py", { file }) : t("New file of Python functions"));
  const nome = Object.assign(el("input"), { value: file || "", placeholder: t("name of the file, e.g. prices"), spellcheck: false });
  nome.setAttribute("aria-label", t("Name of the file (without .py)"));
  nome.disabled = Boolean(file);
  const testo = Object.assign(el("textarea", "py-codice"), { value: codice, rows: 22, spellcheck: false });
  testo.setAttribute("aria-label", t("Python code"));
  testo.addEventListener("keydown", (e) => {  // Tab writes 4 spaces, like in an editor
    if (e.key !== "Tab") return;
    e.preventDefault();
    testo.setRangeText("    ", testo.selectionStart, testo.selectionEnd, "end");
  });
  const esito = el("p", "fine py-errore");
  const salva = el("button", "primary", t("Save on the PC")), elimina = el("button", "danger", t("Delete the file")),
        chiudi = el("button", "quiet", t("Close"));
  for (const b of [salva, elimina, chiudi]) b.type = "button";
  elimina.hidden = !file;
  const riga = el("div", "py-azioni");
  riga.append(salva, elimina, chiudi);
  // Esc, Close or the back button of the phone: with unsaved changes it asks, and if you cancel the editor comes back
  let salvato = codice;
  const daSalvare = () => testo.value !== salvato;
  const chiudere = () => !daSalvare() || confirm(t("The code has unsaved changes. Close and lose them?"));
  let deciso = false;
  d.addEventListener("cancel", (e) => {
    if (!e.cancelable) return;  // the second Esc in a row closes anyway: “close” asks, just below
    if (chiudere()) deciso = true; else e.preventDefault();
  });
  d.addEventListener("close", () => {
    if (!deciso && !chiudere()) { document.body.append(d); d.showModal(); return testo.focus(); }
    pyNonSalvato = () => false;
  });
  pyNonSalvato = daSalvare;
  d.append(el("p", "fine", t("Every public function is a block: the parameters are the inputs, the return the outputs. " +
                             "The previous version stays on the PC in funzioni/.versioni.")), nome, testo, esito, riga);
  salva.addEventListener("click", async () => {
    salva.disabled = true; esito.className = "fine py-errore"; esito.textContent = "";
    const mandato = testo.value;
    try {
      const r = await pyChiama("/lmsnet/python/salva", { file: nome.value.trim(), codice: mandato });
      if (!r) return;
      salvato = mandato;
      nome.disabled = true; elimina.hidden = false; file = r.file;
      await pyAggiorna();  // first the menu, then “Saved”: when it is read the function can already be chosen
      esito.className = "fine ok py-errore";
      esito.textContent = t("Saved funzioni/{file}.py: {functions}.", { file: r.file, functions: r.funzioni.map((f) => f.nome.split(".")[1]).join(", ") || t("no public function") });
      if (nodo && !nodo.funzione && r.funzioni.length) { nodo.funzione = r.funzioni[0].nome; renderFlow(); scheduleFlowCheck(); }
    } catch (e) {
      esito.textContent = e.message;
    } finally {
      salva.disabled = false;
    }
  });
  elimina.addEventListener("click", async () => {
    if (!confirm(t("Delete funzioni/{file}.py? (a copy stays on the PC in funzioni/.versioni)", { file }))) return;
    try {
      if (await pyChiama("/lmsnet/python/elimina", { file })) { deciso = true; await pyAggiorna(); d.close(); }
    } catch (e) { esito.textContent = e.message; }
  });
  chiudi.addEventListener("click", () => { if (chiudere()) { deciso = true; d.close(); } });
  d.showModal();
  (file ? testo : nome).focus();
}
