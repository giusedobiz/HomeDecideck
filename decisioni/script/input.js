// ---------- input: text, JSON or conversation
const STATE_HINTS = {
  text: t("The text to evaluate. In place of {{name}} goes the value of the variable."),
  json: t("A JSON object or list, read by the model as data. The {{variables}} go inside the strings."),
  messages: t("A conversation: the model evaluates it as a whole. The {{variables}} work here too."),
};
function stateFormat() {
  return document.querySelector('input[name="state-format"]:checked').value;
}
function setStateFormat(format) {
  document.querySelector(`input[name="state-format"][value="${format}"]`).checked = true;
  syncStateFormat();
}
function syncStateFormat() {
  const format = stateFormat();
  $("input-text").hidden = format !== "text";
  $("json-box").hidden = format !== "json";
  $("chat-box").hidden = format !== "messages";
  $("state-hint").textContent = STATE_HINTS[format];
  if (format === "messages" && !$("messages").children.length) addMessage();
  checkJson();
  renderVars();
}
function checkJson() {
  if (stateFormat() !== "json") return;
  const text = $("input-json").value.trim();
  if (!text) { $("json-check").textContent = ""; return; }
  try { JSON.parse(text); $("json-check").textContent = t("Valid JSON."); $("json-check").classList.remove("bad"); }
  catch (e) { $("json-check").textContent = t("JSON not valid: {error}", { error: e.message }); $("json-check").classList.add("bad"); }
}
function addMessage(m = { role: "user", content: "" }) {
  const row = el("div", "msg-row");
  const role = el("select");
  for (const [value, text] of [["system", "system"], ["user", "user"], ["assistant", "assistant"]]) role.add(new Option(text, value));
  role.value = m.role;
  role.setAttribute("aria-label", t("Role of the message"));
  const remove = el("button", "quiet", "×");
  remove.type = "button";
  remove.setAttribute("aria-label", t("Remove message"));
  remove.addEventListener("click", () => { row.remove(); renderVars(); });
  const content = Object.assign(el("textarea"), { rows: 2, value: m.content });
  content.setAttribute("aria-label", t("Text of the message"));
  row.append(role, remove, content);
  $("messages").append(row);
  return row;
}
function rawState() {
  const format = stateFormat();
  if (format === "text") return $("input-text").value;
  if (format === "json") {
    const text = $("input-json").value.trim();
    try { return text ? JSON.parse(text) : {}; }
    catch (e) { throw new Error(t("The JSON input is not valid: {error}", { error: e.message })); }
  }
  const messages = [...$("messages").children].map((row) => ({ role: row.querySelector("select").value, content: row.querySelector("textarea").value }));
  if (!messages.length) throw new Error(t("Add at least one message to the conversation."));
  return messages;
}
function stateTexts() {
  const format = stateFormat();
  if (format === "text") return [$("input-text").value];
  if (format === "json") return [$("input-json").value];
  return [...$("messages").querySelectorAll("textarea")].map((t) => t.value);
}

// ---------- images (more than one too)
$("image").addEventListener("change", () => {
  for (const file of $("image").files) {
    const reader = new FileReader();
    reader.onload = () => { images.push({ name: file.name, data: reader.result }); renderImages(); };
    reader.readAsDataURL(file);
  }
  $("image").value = "";
});
function renderImages() {
  const list = $("image-list");
  list.textContent = "";
  images.forEach((img, i) => {
    const box = el("div", "thumb");
    const pic = Object.assign(el("img"), { src: img.data, alt: img.name });
    const remove = el("button", "", "×");
    remove.type = "button";
    remove.setAttribute("aria-label", t("Remove {name}", { name: img.name }));
    remove.addEventListener("click", () => { images.splice(i, 1); renderImages(); });
    box.append(pic, remove);
    list.append(box);
  });
  markStale();
  scheduleWires();
}

