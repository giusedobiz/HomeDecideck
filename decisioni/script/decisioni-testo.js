// ---------- decisions as text: the questions of the module written as text, in step with the diagram
// One question per line ("name: text", the name can be left out); below it, indented or with the mark:
//   yes: … / no: …   meaning of true and false (yes/no question; with no lines below it is a yes/no); sì: … is read too
//   - option: …      a choice (optional description after the colon); "-" alone = a choice still without options
//   1. level: …      a score, from the lowest level; "1." alone = a score still without levels
// A line break inside the text of a question is written ⏎. Empty lines and lines starting with # do not count.
// It is imported and exported as .txt; "Export module" saves the whole module (input and questions) in .json, to import
// here again or to use with decision_client.save_template.
const QTEXT_NAME_RE = /^([^\s:]{1,64})\s*:\s*(.*)$/;
const QTEXT_TRUE_RE = /^(?:sì|si|vero|true|yes)\s*:\s*(.*)$/i;  // both languages, whatever the page's one is
const QTEXT_FALSE_RE = /^(?:no|falso|false)\s*:\s*(.*)$/i;
const QTEXT_NEWLINE = " ⏎ ";
let qtextTimer = 0, qtextDirty = false, qtextBroken = false;

function splitItem(text) {
  const cut = text.indexOf(":");
  return cut > 0 ? [text.slice(0, cut).trim(), text.slice(cut + 1).trim() || null] : [text.trim(), null];
}

// text -> questions in the internal format; an error with the line number if a line cannot be understood
function parseDecisionText(text) {
  const questions = [], warnings = [];
  let q = null;
  text.split("\n").forEach((raw, i) => {
    const line = raw.replace(/\s+$/, ""), text = line.trim(), row = i + 1;
    if (!text || text.startsWith("#")) return;
    const indented = /^\s/.test(line);
    // "1. level" (or "1." alone); "1._first: ..." without a space after the dot is the name of a question
    const bullet = /^[-*•]\s*(.*)$/.exec(text), level = /^\d+\s*[.)](?:\s+(.*)|)$/.exec(text);
    if (bullet || level || (indented && (QTEXT_TRUE_RE.test(text) || QTEXT_FALSE_RE.test(text)))) {
      if (!q) throw new Error(t("Line {row}: write the question first, then its options below it.", { row }));
      const kind = bullet ? "choice" : level ? "score" : "predicate";
      if (q.kind && q.kind !== kind) {
        throw new Error(t("Line {row}: the question \"{name}\" mixes different kinds (- for choices, 1. for scores, yes:/no: for yes/no).",
                          { row, name: q.name || q.instructions }));
      }
      q.kind = kind;
      if (kind === "predicate") {
        const m = QTEXT_TRUE_RE.exec(text);
        if (m) q.if_true = m[1].trim(); else q.if_false = QTEXT_FALSE_RE.exec(text)[1].trim();
      } else {
        const [value, description] = splitItem((bullet || level)[1] || "");
        if (value) q.items.push([value, description]);
      }
      return;
    }
    if (indented && q) {
      throw new Error(t("Line {row}: below a question write \"- option\", \"1. level\" or \"yes: …\" / \"no: …\".", { row }));
    }
    const named = QTEXT_NAME_RE.exec(text);
    const instructions = (named ? named[2] : text).trim().replace(/\s*⏎\s*/g, "\n");
    q = { name: named ? named[1] : "", instructions, items: [], kind: null };
    questions.push(q);
  });
  const names = new Set();
  const result = questions.map((q, n) => {
    const name = q.name || questionName(n + 1);
    if (names.has(name)) warnings.push(t("the name {name} appears twice", { name }));
    names.add(name);
    if (!q.instructions) warnings.push(t("the text of the question {name} is missing", { name }));
    if (q.kind === "choice") {
      if (q.items.length < 2) warnings.push(t("{name} needs at least 2 options", { name }));
      return { type: "choice", name: q.name, instructions: q.instructions,
               choices: q.items.map(([value, description]) => ({ value, description })) };
    }
    if (q.kind === "score") {
      if (q.items.length < 2 || q.items.length > 10) warnings.push(t("{name} needs from 2 to 10 levels", { name }));
      return { type: "score", name: q.name, instructions: q.instructions,
               levels: q.items.map(([label, description]) => ({ label, description })) };
    }
    const item = { type: "predicate", name: q.name, instructions: q.instructions };
    if (q.if_true) item.if_true = q.if_true;
    if (q.if_false) item.if_false = q.if_false;
    return item;
  });
  return { questions: result, warnings };
}

// questions -> text (the same format that is read). The name is always written (without a name: question_N, as when
// saving), so the text of a question that contains ":" does not become a name when it is read again
function decisionText(questions) {
  return questions.map((q, i) => {
    // a name starting with -, * or • would look like an option: it is written with _ in front (the status says so)
    const name = (q.name || questionName(i + 1)).replace(/[\s:]+/g, "_").replace(/^(?=[-*•])/, "_");
    const lines = [`${name}: ${(q.instructions || "").replace(/\s*\n\s*/g, QTEXT_NEWLINE)}`.trimEnd()];
    if (q.type === "predicate") {
      if (q.if_true) lines.push(`  ${t("yes")}: ${q.if_true}`);
      if (q.if_false) lines.push(`  ${t("no")}: ${q.if_false}`);
    } else if (q.type === "choice") {
      for (const c of q.choices || []) lines.push(`  - ${c.value}${c.description ? `: ${c.description}` : ""}`);
      if (!q.choices?.length) lines.push("  -");
    } else {
      (q.levels || []).forEach((l, i) => lines.push(`  ${i + 1}. ${l.label}${l.description ? `: ${l.description}` : ""}`));
      if (!q.levels?.length) lines.push("  1.");
    }
    return lines.join("\n");
  }).join("\n\n");
}
// names that the text cannot write as they are (spaces or colons): the status below the text says so
function renamedInText(questions) {
  const written = (name) => name.replace(/[\s:]+/g, "_").replace(/^(?=[-*•])/, "_");
  return questions.filter((q) => q.name && written(q.name) !== q.name).map((q) => `${q.name} → ${written(q.name)}`);
}

// questions as they are now in the diagram, even incomplete (collectQuestions stops at the first error instead)
function questionsFromNodes() {
  return [...$("questions").children].map((box) => {
    const get = (name) => box.querySelector(`[data-f="${name}"]`).value.trim();
    const type = questionType(box), q = { type, name: get("name"), instructions: get("instructions") };
    if (type === "predicate") {
      if (get("if_true")) q.if_true = get("if_true");
      if (get("if_false")) q.if_false = get("if_false");
    } else {
      const items = parseLines(get("lines"));
      if (type === "choice") q.choices = items.map(([value, description]) => ({ value, description }));
      else q.levels = items.map(([label, description]) => ({ label, description }));
    }
    return q;
  });
}

// diagram -> text. Not while it is being written, nor if the text has a change not applied yet or an error to
// correct: otherwise the work on the text would be lost
function syncDecisionText() {
  const area = $("qtext");
  if (!area || document.activeElement === area || qtextDirty || qtextBroken) return;
  const questions = questionsFromNodes();
  area.value = decisionText(questions);
  try {
    showDecisionStatus(parseDecisionText(area.value), null, renamedInText(questions));
  } catch (e) {
    showDecisionStatus(null, e);
  }
}
function showDecisionStatus(parsed, error, renamed = []) {
  const status = $("qtext-status");
  status.classList.toggle("bad", Boolean(error));
  if (error) {
    status.textContent = t("{error} The diagram stays as it was until the line is corrected.", { error: error.message });
    return;
  }
  const n = parsed.questions.length, notes = [...parsed.warnings];
  if (renamed.length) notes.push(t("in the text the names with spaces or colons become {list}", { list: renamed.join(", ") }));
  status.textContent = notes.length ? tn("{n} decision. To fix: {list}.", "{n} decisions. To fix: {list}.", n, { list: notes.join("; ") })
                                    : tn("{n} decision.", "{n} decisions.", n);
}

// text -> diagram: the questions are created again while you type (after a short pause), only if the text says something else
function applyDecisionText() {
  clearTimeout(qtextTimer);
  qtextDirty = false;
  let parsed;
  try {
    parsed = parseDecisionText($("qtext").value);
  } catch (e) {
    qtextBroken = true;
    return showDecisionStatus(null, e);
  }
  qtextBroken = false;
  showDecisionStatus(parsed);
  if (JSON.stringify(parsed.questions) === JSON.stringify(questionsFromNodes())) return;  // the results stay
  $("questions").textContent = "";
  for (const q of parsed.questions) addQuestion(q);
  renderVars();
}
function scheduleDecisionText() {
  qtextDirty = true;
  clearTimeout(qtextTimer);
  qtextTimer = setTimeout(applyDecisionText, 250);
}
// before evaluating, saving or exporting: the text just written (less than 250 ms ago) must already be in the diagram
function flushDecisionText() {
  if (qtextDirty) applyDecisionText();
}
// Tab and Shift+Tab indent the lines or remove the indent (several selected lines too); they can be undone
function indentDecisionText(outdent) {
  const area = $("qtext"), { value, selectionStart: start, selectionEnd: end } = area;
  if (!outdent && start === end) {
    if (!document.execCommand("insertText", false, "  ")) area.setRangeText("  ", start, end, "end");
  } else {
    const from = value.lastIndexOf("\n", start - 1) + 1, to = end > start && value[end - 1] === "\n" ? end - 1 : end;
    const stop = value.indexOf("\n", to) === -1 ? value.length : value.indexOf("\n", to);
    const block = value.slice(from, stop).split("\n").map((l) => (outdent ? l.replace(/^ {1,2}/, "") : `  ${l}`)).join("\n");
    area.setSelectionRange(from, stop);
    if (!document.execCommand("insertText", false, block)) area.setRangeText(block, from, stop, "end");
    area.setSelectionRange(from, from + block.length);
  }
  scheduleDecisionText();
}

// ---------- import and export
function moduleBaseName() {
  return ($("tpl-name").value.trim() || currentTemplate || t("module##file name")).replace(/[^A-Za-z0-9_-]+/g, "_");
}
function exportDecisionText() {
  flushDecisionText();
  const text = $("qtext").value.trim();
  if (!text) return setStatus(t("There are no decisions to export."), true);
  download(`${moduleBaseName()}_${t("decisions##file name")}.txt`, text + "\n", "text/plain;charset=utf-8");
  setStatus(t("Decisions exported as text."));
}
function exportModule() {
  flushDecisionText();
  let module;
  try {
    module = { name: moduleBaseName(), description: $("tpl-desc").value.trim(), model: $("tpl-model").value,
               state_format: stateFormat(), input: rawState(), questions: collectQuestions() };
  } catch (e) {
    return setStatus(e.message, true);
  }
  download(`${module.name}.json`, JSON.stringify(module, null, 2) + "\n", "application/json;charset=utf-8");
  setStatus(t("Module exported: input and decisions in one .json file, to import here again or to use through the API."));
}
// questions from a JSON: internal or OpenAI list ([{type, name, ...}]) or System One object ({name: {type: noul…}})
const JSON_TYPES = { noul: "predicate", predicate: "predicate", choice: "choice", score: "score" };
function questionsFromJson(data) {
  const typeOf = (q, where) => {
    if (!q || typeof q !== "object" || !JSON_TYPES[q.type]) {
      throw new Error(t("{what} is not a question (it needs \"type\": predicate, noul, choice or score).", { what: where }));
    }
    return JSON_TYPES[q.type];
  };
  if (Array.isArray(data)) {
    return data.map((q, i) => ({ ...q, type: typeOf(q, t("item {n}", { n: i + 1 })),
                                 choices: q.choices && q.choices.map((c) => (typeof c === "string" ? { value: c } : c)),
                                 levels: q.levels && q.levels.map((l) => (typeof l === "string" ? { label: l } : l)) }));
  }
  return Object.entries(data).map(([name, q]) => {
    const type = typeOf(q, t("“{name}”", { name })), item = { type, name, instructions: typeof q.instructions === "string" ? q.instructions : "" };
    if (type === "predicate" && q.criteria) { item.if_true = q.criteria.true; item.if_false = q.criteria.false; }
    if (type === "choice") item.choices = Object.entries(q.criteria || {}).map(([value, description]) => ({ value, description }));
    if (type === "score") item.levels = (q.criteria || []).map((text) => ({ label: splitItem(String(text))[0], description: splitItem(String(text))[1] }));
    return item;
  });
}
async function importDecisions(file) {
  // UTF-8 if valid, otherwise Windows-1252 (a .txt saved by Notepad in ANSI): the accents stay right
  const bytes = await file.arrayBuffer();
  let text;
  try { text = new TextDecoder("utf-8", { fatal: true }).decode(bytes); } catch { text = new TextDecoder("windows-1252").decode(bytes); }
  text = text.replace(/^﻿/, "").replace(/\r\n?/g, "\n");
  let data = null;
  try { data = JSON.parse(text); } catch {}
  if (data && typeof data === "object" && !Array.isArray(data) && Array.isArray(data.questions)) {  // a whole module
    const questions = questionsFromJson(data.questions);  // it checks first: a wrong file does not touch the editor
    if (!lasciaModifiche({ modulo: true })) return;
    applyTemplate({ name: "", description: "", model: "", state_format: "text", input: "", ...data, questions });
    markCurrent(templates[data.name] ? data.name : "");
    segnaModulo("");
    return setStatus(t("Module {name} imported: press Save module to keep it on the PC.", { name: data.name || file.name }));
  }
  if (data && typeof data === "object" && !Array.isArray(data) && data.questions && typeof data.questions === "object") {
    data = data.questions;  // body of a /v1/systemone request: {model, state, questions: {...}}
  }
  const questions = data && typeof data === "object" ? questionsFromJson(data) : null;
  if (!lasciaModifiche({ modulo: true })) return;  // the questions of now are replaced
  $("qtext").value = questions ? decisionText(questions) : text;
  applyDecisionText();
  if (!qtextBroken) setStatus(t("Decisions imported from {file}.", { file: file.name }));
}
