// ---------- a run (Run or a CSV) works on the flow as it was at the start: opening another flow, another area or another
// CSV in the meantime does not change it. Its outcomes go on the canvas only while that flow is open; if you open it
// again while it works, the canvas picks them up again.
function nuovaCorsa(animata) {
  const flow = JSON.parse(JSON.stringify(draftForServer()));
  return { flow, nome: currentFlow, area: currentArea, immagini: flowFotoImmagini(), voce: flowVoceRichiesta(),
           bozza: flowDraft, inVista: true, esiti: {},  // esiti: for each block, the event of when it finished
           animata: animata && !matchMedia("(prefers-reduced-motion: reduce)").matches, coda: 0, resto: CODA_MS,
           stop: new AbortController(), durata: 0 };
}
const formaFlusso = (f) => JSON.stringify([f.nodes.map((n) => [n.id, n.type]), f.links]);
function corsaInVista(c) {
  if (c.bozza !== flowDraft) {  // the open flow has changed: is it the one of the run again?
    c.bozza = flowDraft;
    c.inVista = currentArea === c.area && currentFlow === c.nome && formaFlusso(flowDraft) === formaFlusso(c.flow);
  }
  return c.inVista;
}
// the line below Run: with another flow open it says which one it is about
function raccontaCorsa(c, testo) {
  $("flow-stats").textContent = (corsaInVista(c) ? "" : t("Flow {name}: ", { name: c.flow.name })) + testo;
}

// ---------- the animation follows the engine: while it works, every block is seen starting and arriving. If the engine is
// ahead (fast blocks, queued events) the pauses get shorter: catching up never takes more than CODA_MS in all, and with
// many blocks queued or nobody watching there are none
const CODA_MS = 800, CODA_MAX = 40;
async function pausaCorsa(c, ms) {
  const inizio = performance.now(), passati = () => performance.now() - inizio, indietro = () => c.coda > 0 || c.finita;
  if (!indietro()) { c.resto = CODA_MS; c.salta = false; }
  while (c.animata && !c.stop.signal.aborted && !document.hidden && !$("flows-view").hidden) {
    if (c.coda > CODA_MAX) c.salta = true;
    if (c.salta) break;
    const manca = (indietro() ? Math.min(ms, c.resto / (c.coda + 1)) : ms) - passati();
    if (manca <= 0) break;
    await Promise.race([sleep(manca), new Promise((sveglia) => { c.sveglia = sveglia; })]);  // a new event: compute it again
  }
  if (indietro()) c.resto = Math.max(0, c.resto - passati());
}

// ---------- stopping: the request is closed, the page is free at once and the PC, with nobody listening any more, stops
let corsaAttiva = null;  // the single run in progress
function mostraFerma(corsa) {
  corsaAttiva = corsa;
  $("flow-stop").hidden = $("flow-stop-top").hidden = !corsa;
}
function fermaCorsa(c) {
  c?.stop.abort();
  c?.sveglia?.();
}
// the blocks that were working: it is written on the canvas. Returns how many they were
function segnaInterrotti(c) {
  if (!corsaInVista(c)) return 0;
  const aperti = [...$("board").querySelectorAll(".fnode.running")];
  for (const box of aperti) {
    box.classList.remove("running", "active");
    nodeNote(box, t("Stopped before the end.##block"));
  }
  flowFlowing.clear();
  drawFlowWires();
  return aperti.length;
}
function raccontaFermata(c) {
  const finiti = Object.values(c.esiti).filter((e) => e.status === "done" && !e.values).length, interrotti = segnaInterrotti(c);  // values: the Input
  raccontaCorsa(c, t("Stopped after {s} s: ", { s: decimal(c.durata / 1000) }) + tn("{n} block run", "{n} blocks run", finiti) +
                   (interrotti ? tn(", {n} interrupted.", ", {n} interrupted.##several", interrotti) : "."));
}
function raccontaFine(c, final) {
  const quanti = (stato) => Object.values(final.nodes).filter((n) => n.status === stato).length;
  raccontaCorsa(c, tn("Done in {s} s: {n} block run, {skipped} skipped", "Done in {s} s: {n} blocks run, {skipped} skipped", quanti("done"),
                      { s: decimal(c.durata / 1000), skipped: quanti("skipped") }) +
                   (quanti("error") ? tn(", {n} with an error.", ", {n} with errors.", quanti("error")) : "."));
}
// another flow opened: the line below Run was about the one before
function raccontaAltro() {
  if (corsaAttiva) raccontaCorsa(corsaAttiva, t("running..."));
  else if (!fbatch.running) $("flow-stats").textContent = "";
}
$("flow-stop").addEventListener("click", () => fermaCorsa(corsaAttiva));
$("flow-stop-top").addEventListener("click", () => fermaCorsa(corsaAttiva));
