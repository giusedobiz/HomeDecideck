// ---------- dynamic variables {{name}}
const VAR_RE = /\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}/g;
let varValues = {}, templates = {}, currentTemplate = "";

function editorTexts() {
  const texts = stateTexts();
  for (const elx of $("questions").querySelectorAll('[data-f="instructions"], [data-f="lines"], [data-f="if_true"], [data-f="if_false"]')) {
    texts.push(elx.value);
  }
  return texts;
}
function variableNames(texts) {
  const names = [];
  for (const text of texts) for (const m of text.matchAll(VAR_RE)) if (!names.includes(m[1])) names.push(m[1]);
  return names;
}
function currentValues() {
  const values = {};
  for (const field of $("vars").querySelectorAll("textarea")) values[field.dataset.var] = field.value;
  return values;
}
const VAR_NAME_RE = /^[A-Za-z_][A-Za-z0-9_]*$/;
function csvVarNames() {
  // columns of the uploaded CSV that can be used as {{variable}}: valid names, without duplicates
  return csvData ? [...new Set(csvData.header.filter((h) => VAR_NAME_RE.test(h)))] : [];
}
function renderVars() {
  Object.assign(varValues, currentValues());
  const names = variableNames(editorTexts());
  for (const name of csvVarNames()) if (!names.includes(name)) names.push(name);
  $("vars").textContent = "";
  for (const name of names) {
    const label = el("label", "", `{{${name}}}`);
    const field = Object.assign(el("textarea"), { rows: 2, value: varValues[name] ?? "" });
    field.dataset.var = name;
    label.append(field);
    $("vars").append(label);
  }
  $("vars-empty").hidden = names.length > 0;
  if (typeof renderCsvInfo === "function" && csvData) renderCsvInfo();
  markStale();
  renderDocs();
  syncDecisionText();
  scheduleWires();
}
function setVar(name, value) {
  varValues[name] = value;
  const field = $("vars").querySelector(`textarea[data-var="${name}"]`);
  if (field) field.value = value;
}
function substitute(value, values) {
  if (typeof value === "string") return value.replace(VAR_RE, (all, name) => (name in values ? String(values[name]) : all));
  if (Array.isArray(value)) return value.map((v) => substitute(v, values));
  if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, substitute(v, values)]));
  return value;
}

// ---------- saved modules
function markCurrent(name) {
  currentTemplate = name;
  $("editor-title").textContent = name ? t("Module {name}##saved", { name }) : t("New module");
  $("tpl-delete").hidden = !templates[name];
  $("tpl-copy-area").hidden = !templates[name];
  for (const b of $("tpl-items").querySelectorAll("button")) b.setAttribute("aria-current", String(b.dataset.name === name));
  if (typeof renderSpeed === "function") renderSpeed();  // speed of the open module (velocita-moduli.js)
  if (typeof renderShorten === "function") renderShorten();  // shorter prompt of the open module (accorcia-moduli.js)
}
// a list that arrives late (another area, or asked for before one already shown) does not cover the new one
const elenchi = {};
async function elencoNuovo(percorso) {
  const e = elenchi[percorso] ||= { chiesti: 0, mostrato: 0 }, n = ++e.chiesti, area = currentArea;
  const data = await e2eJson("GET", percorso);
  if (area !== currentArea || n < e.mostrato) return null;
  e.mostrato = n;
  return data;
}
async function refreshTemplates() {
  const data = await elencoNuovo("/lmsnet/templates");
  if (!data) return;
  templates = Object.fromEntries((data.templates || []).map((m) => [m.name, m]));
  const list = $("tpl-items");
  list.textContent = "";
  const formats = { text: t("text##format"), json: "JSON", messages: "chat" };
  for (const m of Object.values(templates)) {
    const item = el("li");
    const button = el("button");
    button.type = "button";
    button.dataset.name = m.name;
    button.append(nameEl("tpl-name", m.name),
                  el("span", "tpl-desc", m.description || tn("{format}, {n} question", "{format}, {n} questions", m.questions.length,
                                                             { format: formats[m.state_format] || formats.text })));
    const badge = typeof speedBadge === "function" && speedBadge(m);  // “4.5×”: questions split into parallel calls
    if (badge) button.querySelector(".tpl-name").append(badge);
    button.addEventListener("click", () => { if (lasciaModifiche({ modulo: true })) loadTemplate(m.name); });
    item.append(button);
    list.append(item);
  }
  $("tpl-empty").hidden = Object.keys(templates).length > 0;
  markCurrent(currentTemplate);
  renderPalette();
}
let editorAperto = 0;  // changes at every module opened: who waits for a response knows if the editor is still its own
function clearEditor() {
  editorAperto++;
  $("input-text").value = ""; $("input-json").value = ""; $("messages").textContent = "";
  $("questions").textContent = "";
  clearTimeout(qtextTimer);
  qtextDirty = false; qtextBroken = false;  // another module: the text of the decisions starts again from the diagram
}
function loadTemplate(name) {
  const m = templates[name];
  if (!m) return;
  applyTemplate(m);
  markCurrent(m.name);
  segnaModulo(m.name);
  setStatus(m.variables.length ? t("Set {list} and press Evaluate.", { list: m.variables.join(", ") }) : t("Module open: press Evaluate."));
}
// a module (saved on the PC or imported from a file) in the editor: name, input and questions
function applyTemplate(m) {
  $("tpl-name").value = m.name || "";
  $("tpl-desc").value = m.description || "";
  if (m.model && ![...$("tpl-model").options].some((o) => o.value === m.model)) {
    $("tpl-model").add(new Option(t("{name} (not loaded)", { name: m.model }), m.model));
  }
  $("tpl-model").value = m.model || "";
  clearEditor();
  const format = ["text", "json", "messages"].includes(m.state_format) ? m.state_format : "text";
  if (format === "json") $("input-json").value = JSON.stringify(m.input ?? {}, null, 2);
  else if (format === "messages") for (const row of Array.isArray(m.input) ? m.input : []) addMessage(row);
  else $("input-text").value = m.input ?? "";
  setStateFormat(format);
  for (const q of m.questions || []) addQuestion(q);
  renderVars();
}
function newTemplate() {
  $("tpl-name").value = ""; $("tpl-desc").value = ""; $("tpl-model").value = "";
  clearEditor();
  setStateFormat("text");
  addQuestion();
  renderVars();
  markCurrent("");
  segnaModulo("");
  $("input-text").focus();
}
async function saveTemplate() {
  flushDecisionText();
  let questions, input;
  try { questions = collectQuestions(); input = rawState(); } catch (e) { return setStatus(e.message, true); }
  const template = { name: $("tpl-name").value.trim(), description: $("tpl-desc").value.trim(), model: $("tpl-model").value,
                     state_format: stateFormat(), input, questions };
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(template.name)) {
    $("tpl-name").focus();
    return setStatus(t("Give the module a name: letters, numbers, _ and -, at most 64 characters."), true);
  }
  if (template.name !== moduloSalvato && templates[template.name] &&
      !confirm(t("There is already a module {name}: replace it with this one?", { name: template.name }))) return $("tpl-name").focus();
  const mandato = improntaEditor();  // what is written while it saves is still to be saved
  try {
    const saved = (await e2eJson("POST", "/lmsnet/templates", template)).template;
    currentTemplate = moduloSalvato = saved.name;
    improntaModulo = mandato;
    await refreshTemplates();
    setStatus(t("Module {name} saved on the PC.", { name: saved.name }));
    renderDocs();
  } catch (e) {
    setStatus(e.message, true);
  }
}
async function deleteTemplate() {
  const name = currentTemplate;
  if (!templates[name] || !confirm(t("Delete the module {name}? Those who use it through the API will get an error.", { name }))) return;
  try {
    await e2eJson("POST", "/lmsnet/templates/delete", { name });
    currentTemplate = moduloSalvato = "";
    await refreshTemplates();
    setStatus(t("Module {name} deleted.", { name }));
  } catch (e) {
    setStatus(e.message, true);
  }
}
function loadExample() {
  const name = t("customer_support");
  $("tpl-name").value = name;
  $("tpl-desc").value = t("Sorts customer messages");
  clearEditor();
  setStateFormat("text");
  $("input-text").value = t("Message from customer {{customer}} ({{plan}} plan):\n{{message}}");
  addQuestion({ type: "predicate", name: t("angry"), instructions: t("Is the customer angry?") });
  addQuestion({ type: "predicate", name: t("refund"), instructions: t("Is the customer asking for a refund?"),
                if_true: t("explicitly asks for the money back"), if_false: t("reports a problem without asking for money") });
  addQuestion({ type: "choice", name: t("department"), instructions: t("Which department should the message go to?"),
                choices: [{ value: t("billing"), description: t("payment problems and charges") },
                          { value: t("technical"), description: t("faults and malfunctions") },
                          { value: t("sales"), description: t("new purchases and offers") }] });
  addQuestion({ type: "score", name: t("urgency"), instructions: t("How urgent is the request?"),
                levels: [{ label: t("low##urgency"), description: t("it can wait") },
                         { label: t("medium##urgency"), description: t("within a few days") },
                         { label: t("high##urgency"), description: t("to be handled at once") }] });
  renderVars();
  setVar(t("customer"), t("John Smith"));
  setVar(t("plan"), "Premium");
  setVar(t("message"), t("Hello, you charged me twice for this month's subscription. " +
                         "It is the third time it happens: if you do not fix it by tomorrow, I cancel everything!"));
  markCurrent(templates[name] ? name : "");
  segnaModulo("");  // the example can always be loaded again; saving it over a module with the same name asks first
  renderDocs();
}

