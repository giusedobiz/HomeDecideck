// ---------- the chart of Forecast on the block, after a run (like the map of Depth): the history that arrived on serie,
// then the forecast median with its band, on the same scale. The numbers stay in the outputs and in the title.
TOOLS.timestral.paint = function (box, ev) {
  box.querySelector(".grafico")?.remove();
  if (ev?.status !== "done") return;
  const lista = (s) => { try { return JSON.parse(s).map(Number); } catch { return []; } };
  const { previsione, basso, alto } = Object.fromEntries(["previsione", "basso", "alto"].map((k) => [k, lista(ev.outputs[k])]));
  if (previsione.length < 2 || basso.length !== previsione.length || alto.length !== previsione.length) return;
  // of the history the last steps are needed: three times the forecast ones. If it is a CSV or a JSON with something else in
  // it, it is skipped
  const testo = String(ev.variables?.serie ?? "").trim(), tutti = testo ? testo.replace(/^\[|\]$/g, "").split(/[\s,;]+/).map(Number) : [];
  const storia = tutti.every(Number.isFinite) ? tutti.slice(-Math.max(12, previsione.length * 3)) : [];
  if (!storia.length) storia.push(ev.outputs.ultimo);
  const W = 288, H = 108, n = storia.length + previsione.length - 1, valori = [...storia, ...basso, ...alto];
  const min = Math.min(...valori), max = Math.max(...valori), da = storia.length - 1;
  const x = (i) => 12 + (i / n) * (W - 58), y = (v) => H - 14 - ((v - min) / (max - min || 1)) * (H - 28);
  const punti = (vs, i0) => vs.map((v, i) => `${x(i0 + i).toFixed(1)},${y(v).toFixed(1)}`);
  const ultimo = storia[da], fine = previsione.at(-1), svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "grafico", role: "img" });
  const nome = t("from {last} to {final} in {n} steps, between {low} and {high}", { last: decimal(ultimo), final: decimal(fine), n: previsione.length, low: decimal(basso.at(-1)), high: decimal(alto.at(-1)) });
  svg.setAttribute("aria-label", nome);
  const titolo = svgEl("title", {}), etichetta = svgEl("text", { x: x(n) + 7, y: y(fine) + 4 });
  titolo.textContent = nome;
  etichetta.textContent = decimal(fine, Math.abs(fine) < 10 ? 2 : 0);
  svg.append(titolo,
             svgEl("polygon", { class: "banda", points: [...punti([ultimo, ...alto], da), ...punti([ultimo, ...basso], da).reverse()].join(" ") }),
             svgEl("line", { x1: x(da), x2: x(da), y1: 8, y2: H - 8 }),
             svgEl("polyline", { points: punti(storia, 0).join(" ") }),
             svgEl("polyline", { class: "prevista", points: punti([ultimo, ...previsione], da).join(" ") }),
             svgEl("circle", { cx: x(n), cy: y(fine), r: 4 }), etichetta);
  box.querySelector(".hcfg").after(svg);
};
