// ---------- gauges of the results (inside every question node)
function setLevel(node, value) {
  node.style.setProperty("--v", "0");
  requestAnimationFrame(() => requestAnimationFrame(() => node.style.setProperty("--v", String(Math.max(0, Math.min(1, value || 0))))));
}
function distribution(items, topIndex) {
  const list = el("ol", "dist");
  items.forEach((item, i) => {
    const row = el("li", i === topIndex ? "top" : "");
    const bar = el("span", "bar"), fill = el("span");
    bar.append(fill);
    const label = el("span", "label", item.label);
    label.title = item.label;
    row.append(label, bar, el("span", "pct", percent(item.probability)));
    setLevel(fill, item.probability);
    list.append(row);
  });
  return list;
}
function renderAnswer(answer) {
  const box = document.createDocumentFragment();
  const reading = el("div", "reading");
  box.append(reading);
  if (answer.type === "predicate") {
    reading.append(el("span", "num", percent(answer.probability)), el("span", "unit", t("probability of being true")));
    const scale = el("div", "scale");
    scale.append(el("span", "fill"), el("span", "needle"));
    scale.setAttribute("role", "img");
    scale.setAttribute("aria-label", t("{p} yes", { p: percent(answer.probability) }));
    setLevel(scale, answer.probability);
    const ticks = el("div", "ticks");
    ticks.append(el("span", "", t("no")), el("span", "", "50"), el("span", "", t("yes")));
    box.append(scale, ticks);
  } else if (answer.type === "choice") {
    const probs = answer.probabilities || [];
    reading.append(el("span", "num word", answer.choice), el("span", "unit", t("confidence {p}", { p: percent(answer.confidence) })));
    box.append(distribution(probs.map((p) => ({ label: p.value, probability: p.probability })),
                            probs.findIndex((p) => p.value === answer.choice)));
  } else if (answer.type === "score") {
    const probs = answer.probabilities || [], max = Math.max(probs.length - 1, 1), nearest = Math.round(answer.score || 0);
    reading.append(el("span", "num", decimal(answer.score)),
                   el("span", "unit", t("of {max}, closest to {label}, confidence {p}",
                                        { max, label: probs[nearest]?.label ?? "?", p: percent(answer.confidence) })));
    const ruler = el("div", "ruler"), labels = el("div", probs.length > 5 ? "ruler-labels dense" : "ruler-labels");
    probs.forEach((p, i) => {
      const mark = el("span", "mark");
      mark.style.left = `${(i / max) * 100}%`;
      ruler.append(mark);
      const label = el("span", "", p.label);
      label.style.left = `${(i / max) * 100}%`;
      labels.append(label);
    });
    ruler.append(el("span", "needle"));
    ruler.setAttribute("role", "img");
    ruler.setAttribute("aria-label", t("score {score} of {max}", { score: decimal(answer.score), max }));
    setLevel(ruler, (answer.score || 0) / max);
    box.append(ruler, labels, distribution(probs.map((p) => ({ label: p.label, probability: p.probability })), nearest));
  } else {
    reading.append(el("span", "unit", answer.type === "refusal" ? t("The model did not answer this question.") : JSON.stringify(answer)));
  }
  return box;
}
function markStale() {
  for (const r of $("questions").querySelectorAll(".node-result")) if (r.children.length) r.classList.add("stale");
  wiresLive = false;
  scheduleWires();
}

// plan = questions and input still with the {{variables}}; bodyFor fills it with the values of one evaluation
function buildPlan() {
  const questions = collectQuestions(), state = rawState(), model = $("model").value;
  if (!model) throw new Error(t("No decision model downloaded in LM Studio: download one from the LM Studio app on the PC."));
  const m = models.find((x) => x.id === model);
  if (images.length && m && !m.vision) {
    throw new Error(t("{name} does not see images: remove them or choose a model with vision.", { name: m.name }));
  }
  return { questions, state, model, immagini: images.map((i) => i.data) };
}
function bodyFor(plan, values) {
  const questions = substitute(plan.questions, values), state = substitute(plan.state, values);
  if (typeof state === "string" && !state.trim() && !plan.immagini.length) {
    throw new Error(t("The input is empty: write a text or add an image."));
  }
  const body = { model: plan.model, state, questions: toSystemOne(questions) };
  if (plan.immagini.length) body.images = plan.immagini;
  return { body, questions };
}
function showAnswers(answers) {
  // by name: if meanwhile a question was removed or added, the answers do not slide onto the wrong one
  const conNome = answers.some((a) => a.name);
  [...$("questions").children].forEach((box, i) => {
    const nome = box.querySelector('[data-f="name"]').value.trim() || questionName(i + 1);
    const answer = conNome ? answers.find((a) => a.name === nome) : answers[i], slot = box.querySelector(".node-result");
    if (!answer) return;
    slot.textContent = "";
    slot.classList.remove("stale");
    slot.append(renderAnswer(answer));
  });
  wiresLive = true;
  scheduleWires();
}

async function evaluate() {
  if (busy || batch.running) return;
  flushDecisionText();  // Ctrl+Enter right after writing in the text of the decisions
  let plan, request;
  try {
    plan = buildPlan();
    const values = currentValues();
    const empty = Object.keys(values).filter((name) => !values[name].trim());
    if (empty.length) throw new Error(t("Write a value for {list}.", { list: empty.join(", ") }));
    request = bodyFor(plan, values);
  } catch (e) {
    return setStatus(e.message, true);
  }
  busy = true; $("evaluate").disabled = true; $("evaluate").textContent = t("Evaluating...");
  $("node-model").classList.add("thinking");
  const started = performance.now(), aperto = editorAperto;
  // the label is the name of the module: in the history “module X” instead of “direct questions”
  const label = currentTemplate || $("tpl-name").value.trim() || t("no name");
  try {
    const result = await e2eJson("POST", "/v1/systemone", request.body, undefined, { label });
    if (!models.find((x) => x.id === plan.model)?.loaded) loadModels().catch(() => {});  // it has been loaded now
    if (aperto !== editorAperto) {  // its questions are no longer in the editor
      setStatus(t("Module {name} evaluated: you opened something else, the answers are not shown here. Open it again to evaluate it again.",
                  { name: label }));
      return;
    }
    showAnswers(fromSystemOne(result.answers, request.questions));
    const tokens = result.usage?.input_tokens, pieces = result.pieces;
    // questions split into parallel calls (speed of the module): how many calls and the tokens of all of them together
    const groups = typeof speedGroupsText === "function" ? speedGroupsText(result) : "";
    $("stats").textContent = t("Evaluated in {s} s", { s: decimal((performance.now() - started) / 1000) }) +
                             (groups || (tokens != null ? tn(" on {n} input token", " on {n} input tokens", tokens) : "")) +
                             (pieces ? tn(", in pieces: the text was longer than the model's context and was split into {n} part " +
                                          "({list}); for every question the piece with the highest answer counts.",
                                          ", in pieces: the text was longer than the model's context and was split into {n} parts " +
                                          "({list}); for every question the piece with the highest answer counts.",
                                          pieces.count, { list: pieces.labels.join(", ") }) : ".") +
                             (typeof speedNewsText === "function" ? speedNewsText(result) : "");  // e2eJson loads the plan again
    setStatus("");
  } catch (e) {
    setStatus((aperto === editorAperto ? "" : t("Module {name}: ", { name: label })) + e.message, true);
  } finally {
    $("node-model").classList.remove("thinking");
    busy = false; $("evaluate").disabled = false; $("evaluate").textContent = t("Evaluate");
  }
}

