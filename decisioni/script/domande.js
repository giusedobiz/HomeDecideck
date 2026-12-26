// ---------- questions
const TYPES = [["predicate", t("Yes / No")], ["choice", t("Choice")], ["score", t("Score")]];
const OPTION_HINTS = {
  choice: t("Options, one per line (from 2 to 255). After the colon, an optional description."),
  score: t("Levels from the lowest to the highest, one per line (from 2 to 10). After the colon, an optional description."),
};
const questionName = (n) => t("question_{n}", { n });  // a question left without a name
let questionCounter = 0;

function addQuestion(q = { type: "predicate", name: "", instructions: "" }) {
  const id = `q${++questionCounter}`;
  const box = el("section", "node node-q");
  box.innerHTML = `
    <header>
      <div class="seg" role="radiogroup" aria-label="${t("Kind of question")}"></div>
      <button type="button" class="quiet q-remove" data-f="remove" aria-label="${t("Remove question")}">×</button>
    </header>
    <div class="node-body">
      <div class="q-fields">
        <label class="q-name">${t("Name")} <input data-f="name" placeholder="${t("angry")}" spellcheck="false"></label>
        <label>${t("Question")} <textarea data-f="instructions" rows="2" placeholder="${t("Is the customer angry?")}"></textarea></label>
      </div>
      <details class="extra" data-f="truth">
        <summary>${t("What true and false mean")}</summary>
        <div class="q-fields">
          <label>${t("True means")} <input data-f="if_true" placeholder="${t("optional")}"></label>
          <label>${t("False means")} <input data-f="if_false" placeholder="${t("optional")}"></label>
        </div>
      </details>
      <label data-f="lines-label"><span></span><textarea data-f="lines" rows="3"></textarea></label>
      <div class="node-result" data-f="result"></div>
    </div>`;
  const f = (name) => box.querySelector(`[data-f="${name}"]`);
  const seg = box.querySelector(".seg");
  for (const [value, text] of TYPES) {
    const label = el("label");
    label.innerHTML = `<input type="radio" name="${id}" value="${value}"><span></span>`;
    label.querySelector("span").textContent = text;
    label.querySelector("input").checked = value === q.type;
    seg.append(label);
  }
  f("name").value = q.name || "";
  f("instructions").value = typeof q.instructions === "string" ? q.instructions : JSON.stringify(q.instructions ?? "");
  f("if_true").value = q.if_true || "";
  f("if_false").value = q.if_false || "";
  if (q.if_true || q.if_false) f("truth").open = true;
  const items = q.type === "choice" ? q.choices : q.type === "score" ? q.levels : null;
  f("lines").value = items ? optionLines(items, q.type === "choice" ? "value" : "label") : (q.lines || "");
  const sync = () => {
    const type = questionType(box);
    f("lines-label").hidden = type === "predicate";
    f("truth").hidden = type !== "predicate";
    f("lines-label").querySelector("span").textContent = OPTION_HINTS[type] || "";
    f("result").textContent = "";
  };
  seg.addEventListener("change", () => { sync(); renderVars(); });
  f("remove").addEventListener("click", () => { box.remove(); renderVars(); scheduleWires(); });
  sync();
  $("questions").append(box);
  wireObserver.observe(box);
  return box;
}
function questionType(box) {
  return box.querySelector(".seg input:checked")?.value || "predicate";
}
function optionLines(items, field) {
  return (items || []).map((o) => (o.description && o.description !== o[field] ? `${o[field]}: ${o.description}` : o[field])).join("\n");
}
function parseLines(text) {
  return text.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
    const cut = l.indexOf(":");
    return cut > 0 ? [l.slice(0, cut).trim(), l.slice(cut + 1).trim() || null] : [l, null];
  });
}
function collectQuestions() {
  const questions = [], names = new Set();
  for (const box of $("questions").children) {
    const get = (name) => box.querySelector(`[data-f="${name}"]`).value.trim();
    const type = questionType(box), name = get("name") || questionName(questions.length + 1), instructions = get("instructions");
    if (!instructions) throw new Error(t("Write the text of the question \"{name}\".", { name }));
    if (names.has(name)) throw new Error(t("The name \"{name}\" appears twice: give every question a different name.", { name }));
    names.add(name);
    const q = { type, name, instructions };
    if (type === "predicate") {
      if (get("if_true")) q.if_true = get("if_true");
      if (get("if_false")) q.if_false = get("if_false");
    } else {
      const items = parseLines(get("lines"));
      const [low, high] = type === "choice" ? [2, 255] : [2, 10];
      if (items.length < low || items.length > high) {
        throw new Error(type === "choice" ? t("The question \"{name}\" needs from {low} to {high} options.", { name, low, high })
                                          : t("The question \"{name}\" needs from {low} to {high} levels.", { name, low, high }));
      }
      if (type === "choice") q.choices = items.map(([value, description]) => ({ value, description }));
      else q.levels = items.map(([label, description]) => ({ label, description }));
    }
    questions.push(q);
  }
  if (!questions.length) throw new Error(t("Add at least one question."));
  return questions;
}

// native format of /v1/systemone <-> format of the responses of /v1/decisions (like in decision_client.py)
function toSystemOne(questions) {
  const out = {};
  for (const q of questions) {
    const item = { type: q.type === "predicate" ? "noul" : q.type, instructions: q.instructions };
    if (q.type === "predicate" && (q.if_true || q.if_false)) {
      item.criteria = { true: q.if_true || "vero", false: q.if_false || "falso" };  // it: for the model, like the PC and the client
    }
    if (q.type === "choice") item.criteria = Object.fromEntries(q.choices.map((c) => [c.value, c.description || null]));
    if (q.type === "score") item.criteria = q.levels.map((l) => (l.description ? `${l.label}: ${l.description}` : l.label));
    out[q.name] = item;
  }
  return out;
}
function fromSystemOne(answers, questions) {
  return questions.map((q) => {
    const a = (answers || {})[q.name];
    if (!a) return { type: "refusal", name: q.name };
    if (a.type === "noul") return { type: "predicate", name: q.name, probability: a.noul };
    const probs = a.probabilities || {};
    if (a.type === "choice") {
      return { type: "choice", name: q.name, choice: a.choice, confidence: a.confidence,
               probabilities: q.choices.map((c) => ({ value: c.value, probability: probs[c.value] ?? 0 })) };
    }
    if (a.type === "score") {
      return { type: "score", name: q.name, score: a.score, confidence: a.confidence,
               probabilities: q.levels.map((l, i) => ({ value: i, label: l.label, probability: probs[String(i)] ?? 0 })) };
    }
    return { ...a, name: q.name };
  });
}

