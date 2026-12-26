// ---------- wires between the nodes (curves like in n8n)
let wireFrame = 0, wiresLive = false;
const wireObserver = new ResizeObserver(() => scheduleWires());
function scheduleWires() {
  cancelAnimationFrame(wireFrame);
  wireFrame = requestAnimationFrame(drawWires);
}
function box(node, canvasRect) {
  const r = node.getBoundingClientRect();
  const left = r.left - canvasRect.left, top = r.top - canvasRect.top;
  return { left, top, right: left + r.width, bottom: top + r.height, cx: left + r.width / 2, port: top + 21 };
}
function wirePath(a, b) {
  if (b.left >= a.right - 4) {                       // from left to right: horizontal curve
    const dx = Math.max(28, (b.left - a.right) / 2);
    return [`M ${a.right} ${a.port} C ${a.right + dx} ${a.port}, ${b.left - dx} ${b.port}, ${b.left} ${b.port}`,
            [a.right, a.port], [b.left, b.port]];
  }
  if (Math.abs(a.left - b.left) < 24) {              // same column, one below the other: an elbow on the left margin
    const gx = a.left - 16;
    return [`M ${a.left} ${a.port} H ${gx} V ${b.port} H ${b.left}`, [a.left, a.port], [b.left, b.port]];
  }
  const dy = Math.max(24, (b.top - a.bottom) / 2);   // different columns, further down: vertical curve
  return [`M ${a.cx} ${a.bottom} C ${a.cx} ${a.bottom + dy}, ${b.cx} ${b.top - dy}, ${b.cx} ${b.top}`,
          [a.cx, a.bottom], [b.cx, b.top]];
}
function drawWires() {
  const canvas = $("canvas"), svg = $("wires");
  if ($("work").hidden || !canvas.offsetParent) return;
  const rect = canvas.getBoundingClientRect();
  // measures the inner area of the canvas (not scrollWidth: it would include the drawing itself and never shrink again)
  svg.setAttribute("width", canvas.clientWidth);
  svg.setAttribute("height", canvas.clientHeight);
  const nodes = { vars: $("node-vars"), images: $("node-images"), state: $("node-state"), model: $("node-model") };
  const pos = Object.fromEntries(Object.entries(nodes).map(([k, n]) => [k, box(n, rect)]));
  // variables and images go into the input, the input goes to the model, the model to every question
  const edges = [[pos.vars, pos.state, false, "vars-state"], [pos.images, pos.state, false, "images-state"],
                 [pos.state, pos.model, false, "state-model"]];
  [...$("questions").children].forEach((q, i) => {
    edges.push([pos.model, box(q, rect), wiresLive && !!q.querySelector(".node-result:not(:empty):not(.stale)"), `model-q${i}`]);
  });
  edges.push([pos.model, box($("add-question"), rect), false, "model-add"]);
  const ns = "http://www.w3.org/2000/svg";
  svg.textContent = "";
  edges.forEach(([a, b, live, key], i) => {
    const [d, start, end] = wirePath(a, b);
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", d);
    if (flowing.has(key)) path.setAttribute("class", "flow");
    else if (live) path.setAttribute("class", "live");
    if (i === edges.length - 1) path.setAttribute("stroke-dasharray", "4 5");
    svg.append(path);
    for (const [x, y] of [start, end]) {
      const dot = document.createElementNS(ns, "circle");
      dot.setAttribute("cx", x); dot.setAttribute("cy", y); dot.setAttribute("r", 4);
      if (live) dot.setAttribute("class", "live");
      svg.append(dot);
    }
  });
}
for (const n of ["canvas", "node-vars", "node-images", "node-state", "node-model", "add-question"]) wireObserver.observe($(n));
window.addEventListener("resize", scheduleWires);
window.addEventListener("scroll", scheduleWires, { passive: true });  // input and model are sticky: the wires follow them

