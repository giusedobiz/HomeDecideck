// ---------- changes: fields, blocks, wires
function addField(name) {
  const base = name || t("field##default name");
  let field = base;
  for (let i = 2; flowDraft.inputs.includes(field); i++) field = `${base}${i}`;
  flowDraft.inputs.push(field);
  renderFlow();
  return field;
}
function renameField(i, name) {
  const old = flowDraft.inputs[i];
  if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(name) || (name !== old && flowDraft.inputs.includes(name))) {
    setStatus(t("Field name: letters, numbers and _, different from the other fields."), true);
    return renderFlowSoon();  // the click that closed the field must reach its button
  }
  flowDraft.inputs[i] = name;
  for (const l of flowDraft.links) if (l.from === "start" && l.output === old) l.output = name;
  flowRunValues[name] = flowRunValues[old];
  renderFlowSoon();
}
function removeField(i) {
  const field = flowDraft.inputs.splice(i, 1)[0];
  flowDraft.links = flowDraft.links.filter((l) => !(l.from === "start" && l.output === field));
  renderFlow();
}
function removeFlowNode(id) {
  flowDraft.nodes = flowDraft.nodes.filter((n) => n.id !== id);
  flowDraft.links = flowDraft.links.filter((l) => l.from !== id && l.to !== id);
  flowSel = null;
  renderFlow();
}
function addFlowNode(type, template) {
  const wrap = $("board-wrap"), shift = (flowDraft.nodes.length % 5) * 28;
  const x = wrap.scrollLeft + 340 + shift, y = wrap.scrollTop + 50 + shift;
  if (type === "condition") {
    flowDraft.nodes.push({ id: nextNodeId("c"), type, op: "eq", value: "", x, y });
  } else if (type === "http") {
    const id = nextNodeId("h");
    flowDraft.nodes.push({ id, type, title: id, method: "GET", url: "", params: [], headers: [], body_type: "json", body: "",
                           form: [], extract: [], values: {}, timeout: 20, x, y });
  } else if (type === "output") {
    flowDraft.nodes.push({ id: nextNodeId("o"), type, file: "", format: "csv", columns: [], values: {}, x, y });
  } else if (type === "parse") {
    const id = nextNodeId("p"), http = flowDraft.nodes.filter((n) => n.type === "http");
    flowDraft.nodes.push({ id, type, title: id, format: "auto", fields: [], values: {}, x, y });
    // with only one HTTP request on the canvas it reads its response (the wire can always be moved)
    if (http.length === 1) flowDraft.links.push({ from: http[0].id, output: "risposta", to: id, input: PARSE_INPUT });  // it: output name
  } else if (type === "llm") {
    const id = nextNodeId("g");
    flowDraft.nodes.push({ id, type, title: id, model: "", system: "", prompt: "", max_tokens: 512, temperature: 0.7, reasoning: false,
                           values: {}, x, y });
  } else if (TOOLS[type]) {
    flowDraft.nodes.push({ id: nextNodeId(TOOLS[type].prefix), type, ...TOOLS[type].create(), x, y });
  } else {
    const tpl = templates[template], id = nextNodeId("m");
    flowDraft.nodes.push({ id, type: "module", template, values: {}, x, y });
    // automatic connection: a variable takes the output with the same name of a module already on the canvas,
    // otherwise the input field with the same name (it can always be connected again by hand)
    for (const v of tpl.variables) {
      const producer = flowDraft.nodes.find((n) => n.type === "module" && n.id !== id && templates[n.template]?.questions.some((q) => q.name === v));
      if (producer) flowDraft.links.push({ from: producer.id, output: v, to: id, input: v });
      else {
        if (!flowDraft.inputs.includes(v)) flowDraft.inputs.push(v);
        flowDraft.links.push({ from: "start", output: v, to: id, input: v });
      }
    }
  }
  renderFlow();
}
function connectPorts(from, output, to, input) {
  if (from === to) return setStatus(t("A block cannot be connected to itself."), true);
  const isBranch = isBranchSource(flowNode(from));
  if (isBranch !== (input === GATE)) {
    return setStatus(isBranch ? t("A branch (true/false of a condition or a branch of Switch) goes to the blue dot at the top left of a block: module, HTTP request, LLM, Read the response, Save results or a tool.")
                              : t("The blue dot at the top accepts only a branch: true/false of a condition or a branch of Switch."), true);
  }
  if (flowNode(to)?.type === "condition" && isBranch) return setStatus(t("Connect the output of a module to value."), true);
  // an image (screenshot, frame, map) goes to the images dot of a module or to an input that accepts them
  // (imageInputs: «immagine» of Depth); the images dot accepts only images
  const img = outputKind(from, output) === "image", perImmagini = imageInputsOf(flowNode(to)).includes(input);
  if ((img && input !== IMAGES_IN && !perImmagini) || (!img && input === IMAGES_IN)) {
    return setStatus(img ? t("An image goes to the images dot of a module or to an input that accepts it ({inputs}).", { inputs: ingressiImmagine() })
                         : t("The images dot accepts only an image (screenshot, frame, map)."), true);
  }
  if (input === IMAGES_IN && flowNode(to)?.type !== "module") return setStatus(t("Only modules have the images dot."), true);
  // a new column or a new input is a name of the user: it starts from the name of the output as it is shown
  const shown = outputName(flowNode(from), output);
  if (input === NEW_COLUMN) {  // wire on "new column": the column takes the name of the output (or block_output if it is already there)
    const n = flowNode(to);
    input = COLUMN_RE.test(shown) && shown !== OUTPUT_TIME && !n.columns.includes(shown)
      ? shown : uniqueColumn(n, `${nodeLabel(flowNode(from))}_${shown}`);
    n.columns.push(input);
  }
  if (input === NEW_INPUT) {  // wire on "new input" (Merge, Calculate): the input takes the name of the output
    const n = flowNode(to), fixed = TOOLS[n.type]?.fixedInputs || [];
    input = INPUT_NAME_RE.test(shown) && !n.inputs.includes(shown) && !fixed.includes(shown) && !fixed.map(portName).includes(shown)
      ? shown : uniqueInput(n, `${nodeLabel(flowNode(from))}_${shown}`);
    n.inputs.push(input);
  }
  const target = flowNode(to);
  TOOLS[target?.type]?.onConnect?.(target, input, from, output);  // e.g. Switch: the branches from the options of the source
  flowDraft.links = flowDraft.links.filter((l) => !(l.to === to && l.input === input));  // only one wire per input
  flowDraft.links.push({ from, output, to, input });
  flowSel = null;
  renderFlow();
}
// columns of the Save results block
function uniqueColumn(node, base) {
  const start = t("column##default name");
  const name = String(base || start).replace(/[^\p{L}\p{N}_]+/gu, "_").replace(/^(?=\p{N})/u, "_").slice(0, 60) || start;
  let col = name;
  for (let i = 2; node.columns.includes(col) || col === OUTPUT_TIME; i++) col = `${name}${i}`;
  return col;
}
function addColumn(node) {
  node.columns.push(uniqueColumn(node, t("column##default name")));
  renderFlow();
  const name = $("board").querySelector(`.fnode[data-id="${node.id}"] [data-focus="col.${node.columns.length - 1}"]`);
  name?.focus({ preventScroll: true });
  name?.select();
}
function renameColumn(node, i, name) {
  const old = node.columns[i];
  if (name === old) return;
  if (!COLUMN_RE.test(name) || name === OUTPUT_TIME || node.columns.includes(name)) {
    setStatus(name === OUTPUT_TIME ? t("{column} is the column with date and time: choose another name.", { column: OUTPUT_TIME })
                                   : t("Column name: letters, numbers and _, without spaces, different from the other columns."), true);
    return renderFlowSoon();
  }
  node.columns[i] = name;
  for (const l of flowDraft.links) if (l.to === node.id && l.input === old) l.input = name;
  if (old in node.values) { node.values[name] = node.values[old]; delete node.values[old]; }
  renderFlowSoon();
}
function removeColumn(node, i) {
  const col = node.columns.splice(i, 1)[0];
  flowDraft.links = flowDraft.links.filter((l) => !(l.to === node.id && l.input === col));
  delete node.values[col];
  flowSel = null;
  renderFlow();
}

// dragging the blocks and the wires
$("board").addEventListener("pointerdown", (e) => {
  if (e.button === 1) return startPan(e);  // middle button: it moves the canvas also over the blocks
  const out = e.target.closest('.port[data-side="out"]');
  const head = e.target.closest(".fnode-head");
  if (out) return startWire(e, out);
  if (head && !e.target.closest("button, input, select")) return startDrag(e, head.parentElement);
  if (!e.target.closest(".fnode")) {
    if (flowSel !== null) { flowSel = null; drawFlowWires(); }
    if (e.button === 0 && e.pointerType !== "touch") startPan(e);  // with a finger the canvas already scrolls by itself
  }
});
// a drag: move at every step, up on release or if the browser cancels it (pointercancel: the finger scrolls the page).
// Returns how to stop following it
function segui(chi, move, up) {
  chi.addEventListener("pointermove", move);
  for (const fine of ["pointerup", "pointercancel"]) chi.addEventListener(fine, up);
  return () => {
    chi.removeEventListener("pointermove", move);
    for (const fine of ["pointerup", "pointercancel"]) chi.removeEventListener(fine, up);
  };
}
function startPan(e) {
  // dragging the background moves the view on the canvas, like a map
  e.preventDefault();
  const wrap = $("board-wrap"), sx = e.clientX, sy = e.clientY, left = wrap.scrollLeft, top = wrap.scrollTop;
  wrap.classList.add("panning");
  const move = (ev) => {
    wrap.scrollLeft = left - (ev.clientX - sx);
    wrap.scrollTop = top - (ev.clientY - sy);
  };
  const up = () => {
    wrap.classList.remove("panning");
    smetti();
  };
  const smetti = segui(window, move, up);
}
function startDrag(e, box) {
  const node = flowNode(box.dataset.id), sx = e.clientX, sy = e.clientY, ox = node.x, oy = node.y;
  box.setPointerCapture(e.pointerId);
  box.classList.add("dragging");
  const move = (ev) => {
    node.x = Math.max(0, ox + ev.clientX - sx);
    node.y = Math.max(0, oy + ev.clientY - sy);
    box.style.left = `${node.x}px`;
    box.style.top = `${node.y}px`;
    moveFlowWires(node.id);
  };
  const up = () => {
    box.classList.remove("dragging");
    smetti();
    growBoard();
  };
  const smetti = segui(box, move, up);
}
function startWire(e, out) {
  e.preventDefault();
  const from = portCenter(out);
  let target = null;
  const move = (ev) => {
    const b = $("board").getBoundingClientRect();
    target?.classList.remove("target");
    target = document.elementFromPoint(ev.clientX, ev.clientY)?.closest('.port[data-side="in"]') || null;
    target?.classList.add("target");
    drawFlowWires({ from, to: [ev.clientX - b.left, ev.clientY - b.top] });
  };
  const up = (ev) => {
    smetti();
    target?.classList.remove("target");
    if (target && ev.type === "pointerup") connectPorts(out.dataset.node, out.dataset.name, target.dataset.node, target.dataset.name);
    else drawFlowWires();
  };
  const smetti = segui(window, move, up);
}
// a wire: a click or a tap selects it (its card has “Remove wire”), Del removes it
function togliFilo(i) {
  flowDraft.links.splice(i, 1);
  flowSel = null;
  renderFlow();
  $("board-wrap").focus({ preventScroll: true });
}
$("board-wires").addEventListener("pointerdown", (e) => {
  if (e.button || !e.target.matches("path.hit")) return;
  e.stopPropagation();
  e.preventDefault();  // the focus goes to the canvas, where Del arrives
  flowSel = Number(e.target.dataset.link);
  for (const f of fili) f.filo.classList.toggle("selected", f.i === flowSel);
  $("board-wrap").focus({ preventScroll: true });
});
$("board-wrap").addEventListener("keydown", (e) => {
  if ((e.key === "Delete" || e.key === "Backspace") && flowSel !== null && !e.target.closest("input, textarea, select")) {
    e.preventDefault();
    togliFilo(flowSel);
  }
});

