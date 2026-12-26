// ---------- work not saved: a question before losing it, and only if there really is something to lose.
// Of what is opened a fingerprint is taken (module: name, input and questions; flow: name, blocks, positions and wires):
// as long as it is the same you move on without questions, also after evaluating or running. The trial values of the
// variables do not count: they are not part of the module.
let improntaModulo = null, improntaFlusso = null;  // null: nothing open; "": there is something never saved
let moduloSalvato = "";                            // name of the saved module being edited ("" if it is new)
let pyNonSalvato = () => false;                    // the open editor of the Python code (python-codice.js)

function improntaEditor() {
  const campi = [...$("questions").children].map((q) => [questionType(q), ...[...q.querySelectorAll("[data-f]")].map((f) => f.value ?? "")]);
  const chat = [...$("messages").children].map((r) => [r.querySelector("select").value, r.querySelector("textarea").value]);
  return JSON.stringify([$("tpl-name").value, $("tpl-desc").value, $("tpl-model").value, stateFormat(), $("input-text").value,
                         $("input-json").value, chat, campi, qtextDirty || qtextBroken ? $("qtext").value : ""]);
}
// except for empty fields: a value written and then removed is the same as before
const improntaTela = () => flowDraft && JSON.stringify([$("flow-name").value, $("flow-desc").value, flowDraft.inputs, flowDraft.nodes, flowDraft.links],
                                                       (k, v) => (v === "" || v === null ? undefined : v));
const moduloSporco = () => improntaModulo !== null && improntaModulo !== improntaEditor();
const flussoSporco = () => improntaFlusso !== null && improntaFlusso !== improntaTela();
function segnaModulo(nome) {
  improntaModulo = improntaEditor();
  moduloSalvato = nome;
}
function segnaFlusso() {
  improntaFlusso = improntaTela();
}

// true: you can go on, because nothing is lost or because the user said yes
function lasciaModifiche({ modulo = false, flusso = false }) {
  const persi = [], nomeModulo = $("tpl-name").value.trim(), nomeFlusso = $("flow-name").value.trim();
  if (modulo && moduloSporco()) persi.push(nomeModulo ? t("the module {name}", { name: nomeModulo }) : t("the new module"));
  if (flusso && flussoSporco()) persi.push(nomeFlusso ? t("the flow {name}", { name: nomeFlusso }) : t("the new flow"));
  if (!persi.length) return true;
  const cosa = persi.length > 1 ? t("{a} and {b}", { a: persi[0], b: persi[1] }) : persi[0];
  const what = `${cosa[0].toUpperCase()}${cosa.slice(1)}`;
  if (confirm(persi.length > 1 ? t("{what} have unsaved changes. Continue and lose them?", { what })
                               : t("{what} has unsaved changes. Continue and lose them?", { what }))) return true;
  setStatus(t("The changes are still here: save them before opening something else."));
  return false;
}
// the rest that closing the page would lose: Python code not saved, a CSV half way, a result of Generate not saved
const altroInCorso = () => pyNonSalvato() || batch.running || fbatch.running || Boolean(genRis && !genRis.salvato && !genRis.aperto);
// when the page is closed or loaded again the question is written by the browser. A CSV half way would stop
let linguaScelta = false;  // the questions have already been asked by cambiaLingua: the browser does not ask again
window.addEventListener("beforeunload", (e) => {
  if (linguaScelta || (!moduloSporco() && !flussoSporco() && !altroInCorso())) return;
  e.preventDefault();
  e.returnValue = "";  // less recent browsers
});
// EN / IT at the top: the page loads again in the other language, so first the questions about what would be lost
function cambiaLingua(codice) {
  if (codice === language) return;
  if (!lasciaModifiche(TUTTO) || (altroInCorso() && !confirm(t("There is other work not saved or not finished (Python code, a CSV " +
      "or a result of Generate). Continue and lose it?")))) {
    $("language").value = language;
    return;
  }
  linguaScelta = true;
  chooseLanguage(codice);
}
