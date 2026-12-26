// ---------- PHP analysis block (like strumenti/php_audit.py): static security analysis of a PHP file before the decision
// model, only Python on the PC (strings and comments excluded). Verdict CLEAN / REVIEW / SUSPICIOUS and, for the module
// after it, the summary and only the flagged lines. Heuristic: a high score means "to be reviewed by hand".
NODE_KIND.php_audit = t("PHP analysis");
const PHP_OUT = {
  verdetto: ["choice", t("CLEAN (nothing relevant), REVIEW (to be looked at) or SUSPICIOUS (only with a strong sign: " +
                         "execution, input in a dynamic call, webshell pattern)")],
  punteggio: ["number", t("the weighted sum: execution 10, dynamic call with user data 6, decoder 3, signs 2-5, files " +
                          "and input 1; combinations close together multiply it")],
  critiche: ["number", t("calls that run code or commands: eval, assert, exec, system, shell_exec, passthru, popen, `…`")],
  decoder: ["number", t("decoders used to hide code: base64_decode, gzinflate, str_rot13, hex2bin…")],
  dinamiche: ["number", t("dynamic calls: $f(…), call_user_func, $$variables, preg_replace with /e")],
  file_rete: ["number", t("file and network functions: on their own they never raise the verdict")],
  input: ["number", t("user data: $_GET, $_POST, $_COOKIE, $_FILES, $_REQUEST, $GLOBALS, php://input, extract")],
  flag: ["number", t("suspicious signs: error_reporting(0), set_time_limit(0), many @, long base64, chains of chr()…")],
  webshell: ["yesno", t("yes if execution or dynamic call + decoder + input are close together (or in the same short file)")],
  riassunto: ["text", t("the report in a few lines, with the lines of every function: to give to the module")],
  estratto: ["text", t("only the flagged lines with some context, numbered: the module reads these, not the whole file")],
  righe: ["text", t("the serious occurrences as name:line (eval:4, $f(:6)")],
  json: ["text", t("the complete report in JSON")],
};
const PHP_AIUTO = [
  t("The code is read by tokens, as PHP does: function names inside strings and comments do not count, nor do methods " +
    "(->exec, ::system); variables inside strings do."),
  t("A high score means “worth a review by hand”, not “it is malware”: false positives are normal. It helps to predict " +
    "what Wordfence or Imunify will flag, it does not replace them."),
  t("In the example flow a CLEAN file does not go to the decision model: no calls and no tokens."),
];
function phpDefaults(node) {
  node.values ||= {};
  node.soglia_review ??= 15; node.soglia_sospetto ??= 40; node.contesto ??= 1; node.max_righe ??= 80;
}
TOOLS.php_audit = {
  label: t("PHP analysis"),
  desc: t("static security analysis of a PHP file before the decision model: dangerous functions, obfuscation, webshells"),
  title: portName("analisi_php"), prefix: "ph",
  create: () => ({ title: "", soglia_review: 15, soglia_sospetto: 40, contesto: 1, max_righe: 80, values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    phpDefaults(node);
    const cfg = el("div", "hcfg");
    cfg.append(toolTitle(node, t("name of the block, e.g. analysis")),
               el("p", "lead", t("Analyzes the PHP code before the decision model and prepares the lines for it to read.")),
               griglia(campo(t("REVIEW from"), campoNumero(node, "soglia_review",
                                                           t("Score from which the file is to be reviewed"), 1, 1000, 15),
                             t("points")),
                       campo(t("SUSPICIOUS from"), campoNumero(node, "soglia_sospetto",
                                                               t("Score from which the file is suspicious"), 1, 1000, 40),
                             t("points")),
                       campo(t("Context"), campoNumero(node, "contesto", t("Lines around the flagged ones"), 0, 10, 1), t("lines around")),
                       campo(t("At most"), campoNumero(node, "max_righe", t("Lines at most in the excerpt"), 5, 1000, 80), t("lines to the model"))),  // it: stored names
               spiega(t("How it works"), ...PHP_AIUTO));
    body.append(cfg, gateInfo(node));
    renderTextInput(node, body, "codice");
    renderTextInput(node, body, "nome");
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(PHP_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => output === "verdetto" ? "choice" : output === "webshell" ? "bool"
    : ["riassunto", "estratto", "righe", "json"].includes(output) ? "text" : "number",  // it: stored names
  values: (node, output) => output === "verdetto" ? [["CLEAN", t("nothing relevant")], ["REVIEW", t("to be looked at")],
                                                     ["SUSPICIOUS", t("very risky")]]
    : output === "webshell" ? [["sì", t("webshell pattern")], ["no", t("no webshell combination")]] : null,
  shape: (node) => JSON.stringify([node.title]),
  cell(output, value) { return short(cellValue(this, output, value), 18); },
  longOutputs: ["riassunto", "estratto", "json"],
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push(PHP_OUT[output]?.[1] || t("output that is no longer in the block"));
    card.values = this.values(node, output);
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null) card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    const src = sourceOf(node.id, input);
    card.title = input === "codice" ? t("PHP code to analyze") : t("name of the file (optional)");
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source}.", { source: sourceName(src) }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: the fixed text “{text}”.",
                                                                          { text: short(node.values[input], 80) }));
    else if (flowDraft.inputs.includes(input)) card.lines.push(t("No wire: it takes the field {field} of the Input.", { field: input }));
    else card.lines.push(input === "codice" ? t("It receives no code: connect an output (e.g. the HTTP response) or add " +
                                                "the field.") : t("Without a name: the report does not mention it."));
  },
  branches: false,
};
