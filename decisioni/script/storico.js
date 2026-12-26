"use strict";
// History tab: the general table of the runs saved by the PC (storico.py, POST /lmsnet/history), starting from the latest.
// Every row has the chain of the steps: decision(d1-3b · ctx 3,828 tokens · 300 ms) → component merge → store.
// The rows of the same CSV (same group) are a single row that opens on the rows; the others open on the steps.
const HISTORY_KINDS = { flow: t("flow"), module: t("module"), api: "API" };
const HISTORY_STEPS = { module: "decision", decision: "decision", llm: "llm", http: "http", condition: "condition",
                        merge: "component merge", switch: "component switch", transform: "component transform",
                        calc: "component calc", parse: "component parse", output: "store" };
const HISTORY_EXPORT_MAX = 2000;
let historyEntries = [], historyMore = false, historyTotals = null, historySeq = 0, historyTimer = null;
const historyOpen = new Set(), historyModels = new Set();

const fmtInt = (n) => Math.round(n || 0).toLocaleString(LOCALE);
const fmtMs = (ms) => ms < 1000 ? `${Math.round(ms || 0)} ms`
  : `${(ms / 1000).toLocaleString(LOCALE, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`;
const tokenText = (tin, tout) => !tin && !tout ? "—" : fmtInt(tin) + (tout ? ` + ${fmtInt(tout)}` : "");
const areaName = (id) => areaById(id)?.name || id || "";

function whenText(at) {
  // "2026-10-22 21:05:03": for today the time is enough, for the other days the date too
  const now = new Date(), two = (n) => String(n).padStart(2, "0");
  const today = `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
  return at.startsWith(today) ? at.slice(11) : `${at.slice(8, 10)}/${at.slice(5, 7)} ${at.slice(11, 16)}`;
}
function historyFilters() {
  return { area: $("history-area").value, kind: $("history-kind").value, model: $("history-model").value,
           errors: $("history-errors").checked, text: $("history-text").value.trim() };
}
const historyRequest = (limit, before) => e2eJson("POST", "/lmsnet/history", { filters: historyFilters(), limit, before });

async function loadHistory(more = false) {
  const seq = ++historySeq;  // filters changed while the response was arriving: only the last one counts
  try {
    const data = await historyRequest(200, more ? historyEntries.at(-1)?.id : undefined);
    if (seq !== historySeq) return;
    historyEntries = more ? historyEntries.concat(data.entries) : data.entries;
    historyMore = data.more;
    historyTotals = data.totals;
    renderHistory();
  } catch (e) {
    if (seq === historySeq) setStatus(e.message, true);
  }
}
function openHistory() {
  const select = $("history-area"), chosen = select.value;
  select.replaceChildren(new Option(t("All areas"), ""), ...areasList.map((a) => new Option(a.name, a.id)));
  select.value = areaById(chosen) ? chosen : "";
  loadHistory();
}
function refreshHistorySoon() {
  clearTimeout(historyTimer);
  historyTimer = setTimeout(() => loadHistory(), 250);
}

// a CSV is a single entry: the runs with the same group stay together, in the place of the latest one
function historyGroups() {
  const out = [], byGroup = new Map();
  for (const e of historyEntries) {
    if (!e.group) { out.push({ key: String(e.id), items: [e] }); continue; }
    let g = byGroup.get(e.group);
    if (!g) { g = { key: e.group, group: e.group, items: [] }; byGroup.set(e.group, g); out.push(g); }
    g.items.push(e);
  }
  return out;
}
const csvName = (group) => /^csv:(.*):\d+$/.exec(group)?.[1] ?? group;
const whatText = (e) => `${HISTORY_KINDS[e.kind] || e.kind} ${e.name}` + (e.label && e.label !== e.name ? ` · ${e.label}` : "") +
                        (e.source === "ottimizzazione" ? t(" · optimization") : "");  // it: stored value. Speed runs of the module

function historyCells(tr, cells) {
  for (const [text, className, title] of cells) {
    const td = el("td", className || "", text);
    if (title) td.title = title;
    tr.append(td);
  }
}
function groupRow(g) {
  const first = g.items[0], n = g.items.length;
  const errors = g.items.filter((e) => e.status !== "ok").length;
  // real duration of the CSV, not the sum: the rows go in parallel. id = end in microseconds, ms = duration
  const ends = g.items.map((e) => e.id / 1000), starts = g.items.map((e) => e.id / 1000 - (e.ms || 0));
  const wall = Math.max(...ends) - Math.min(...starts);
  const sum = (k) => g.items.reduce((s, e) => s + (e[k] || 0), 0);
  const areas = new Set(g.items.map((e) => e.area));
  const sample = g.items.find((e) => e.status === "ok") || first;
  return [[whenText(first.at), "", first.at], [areas.size > 1 ? t("several areas") : areaName(first.area), ""],
          [`${HISTORY_KINDS[first.kind] || first.kind} ${first.name} · CSV ${csvName(g.group)} · ${tn("{n} row", "{n} rows", n)}`, "what"],
          [sample.chain, "chain"], [fmtMs(wall), "num", t("sum of the rows {time}", { time: fmtMs(sum("ms")) })],
          [tokenText(sum("tokens_in"), sum("tokens_out")), "num"],
          [errors ? tn("{n} error", "{n} errors", errors) : "ok", errors ? "err" : "ok"]];
}
function entryRow(e) {
  return [[whenText(e.at), "", e.at], [areaName(e.area), ""], [whatText(e), "what"], [e.chain, "chain"],
          [fmtMs(e.ms), "num"], [tokenText(e.tokens_in, e.tokens_out), "num"],
          [e.status === "ok" ? "ok" : e.status === "interrotto" ? t("interrupted##run") : t("error"), e.status === "ok" ? "ok" : "err",  // it: stored value
           e.error || ""]];
}
function stepStatus(s) {
  const text = { done: "ok", skipped: t("skipped"), error: t("error") }[s.status] || s.status || "";
  return [text, s.branch != null && s.branch !== "" ? t("branch {name}", { name: offCanvasName(s, s.branch) }) : "", s.error || ""].filter(Boolean).join(" · ");
}
function smallTable(head, rows) {
  const table = el("table"), tr = el("tr");
  for (const h of head) tr.append(el("th", "", h));
  table.createTHead().append(tr);
  const body = table.createTBody();
  for (const r of rows) body.append(r);
  return table;
}
function entryDetail(e) {
  const box = el("div");
  const note = [`${e.at}`, e.error ? t("error: {reason}", { reason: e.error }) : ""].filter(Boolean).join(" · ");
  box.append(el("p", "fine h-note", note));
  const rows = (e.steps || []).map((s, i) => {
    const tr = el("tr");
    // a block without a step name: its type, in English the name of the block
    const kind = HISTORY_STEPS[s.type] || (language === "it" ? s.type : (NODE_KIND[s.type] || s.type)?.toLowerCase()) || "?";
    historyCells(tr, [[String(i + 1), "num"], [kind, ""], [s.title || "", ""],
                      [s.model || "", ""], [s.ms != null ? fmtMs(s.ms) : "", "num"],
                      [s.tokens_in ? fmtInt(s.tokens_in) : "", "num"], [s.tokens_out ? fmtInt(s.tokens_out) : "", "num"],
                      [s.chars_in ? fmtInt(s.chars_in) : "", "num"], [s.pieces > 1 ? String(s.pieces) : "", "num"],
                      [s.groups > 1 ? String(s.groups) : "", "num"],  // questions divided into parallel calls
                      [stepStatus(s), s.status === "error" ? "err" : ""]]);
    return tr;
  });
  box.append(smallTable(["#", t("step"), t("block"), t("model"), t("time"), t("context tokens"), t("output tokens"), t("characters"),
                         t("pieces"), t("groups"), t("outcome")], rows));
  return box;
}
function groupDetail(g) {
  const items = [...g.items].sort((a, b) => (a.row ?? 0) - (b.row ?? 0) || a.id - b.id);
  const rows = items.map((e) => {
    const tr = el("tr", "h-sub");
    historyCells(tr, [[e.row != null ? String(e.row) : "", "num"], [whenText(e.at), "", e.at], [e.chain, "chain"],
                      [fmtMs(e.ms), "num"], [tokenText(e.tokens_in, e.tokens_out), "num"],
                      [e.status === "ok" ? "ok" : e.error || t("error"), e.status === "ok" ? "ok" : "err"]]);
    return tr;
  });
  return smallTable([t("row"), t("when"), t("chain"), t("time"), t("tokens"), t("outcome")], rows);
}

function renderHistory() {
  for (const e of historyEntries) for (const s of e.steps || []) if (s.model) historyModels.add(s.model);
  const models = $("history-model"), chosen = models.value;
  models.replaceChildren(new Option(t("All models"), ""), ...[...historyModels].sort().map((m) => new Option(m, m)));
  models.value = chosen;
  const body = $("history-table").tBodies[0];
  body.replaceChildren();
  for (const g of historyGroups()) {
    const tr = el("tr", historyOpen.has(g.key) ? "h-row open" : "h-row");
    tr.tabIndex = 0;
    tr.setAttribute("aria-expanded", String(historyOpen.has(g.key)));
    historyCells(tr, g.group ? groupRow(g) : entryRow(g.items[0]));
    const toggle = () => {
      if (historyOpen.has(g.key)) historyOpen.delete(g.key); else historyOpen.add(g.key);
      renderHistory();
    };
    tr.addEventListener("click", toggle);
    tr.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); toggle(); } });
    body.append(tr);
    if (historyOpen.has(g.key)) {
      const detail = el("tr", "h-detail"), td = el("td");
      td.colSpan = 7;
      td.append(g.group ? groupDetail(g) : entryDetail(g.items[0]));
      detail.append(td);
      body.append(detail);
    }
  }
  const sum = historyTotals || { count: 0, errors: 0, ms: 0, tokens_in: 0, tokens_out: 0 };
  $("history-totals").textContent = sum.count
    ? tn("{n} run", "{n} runs", sum.count, { n: fmtInt(sum.count) }) + " · " + tn("{n} with an error", "{n} with errors", sum.errors, { n: fmtInt(sum.errors) }) +
      " · " + t("time {time}", { time: fmtMs(sum.ms) }) + " · " + t("context tokens {n}", { n: fmtInt(sum.tokens_in) }) +
      (sum.tokens_out ? " · " + t("output tokens {n}", { n: fmtInt(sum.tokens_out) }) : "")
    : "";
  $("history-empty").hidden = historyEntries.length > 0;
  $("history-more").hidden = !historyMore;
}

// download: all the runs that pass the filters (up to HISTORY_EXPORT_MAX), one row per run
async function historyExport() {
  const data = await historyRequest(HISTORY_EXPORT_MAX);
  if (data.more) setStatus(t("Downloaded the latest {n} runs.", { n: fmtInt(HISTORY_EXPORT_MAX) }));
  return data.entries;
}
async function downloadHistoryCsv() {
  try {
    const head = [t("when"), t("area"), t("kind"), t("name"), t("chain"), "csv", t("row"), t("time_ms"), t("context_tokens"), t("output_tokens"),
                  t("outcome"), t("error")];
    const status = (s) => (s === "interrotto" ? t("interrupted##run") : s);  // it: stored value
    const lines = (await historyExport()).map((e) => [e.at, e.area, e.kind, e.name, e.chain, e.group ? csvName(e.group) : "",
      e.row ?? "", Math.round(e.ms || 0), e.tokens_in || 0, e.tokens_out || 0, status(e.status), e.error || ""].map((c) => csvCell(c)).join(";"));
    download(t("history.csv"), "﻿" + [head.join(";"), ...lines].join("\r\n") + "\r\n", "text/csv;charset=utf-8");
  } catch (e) {
    setStatus(e.message, true);
  }
}
async function downloadHistoryJson() {
  try {
    download(t("history.json"), JSON.stringify(await historyExport(), null, 2), "application/json");
  } catch (e) {
    setStatus(e.message, true);
  }
}
async function clearHistory() {
  if (!confirm(t("Clear the history? The runs saved on the PC are deleted."))) return;
  try {
    await e2eJson("POST", "/lmsnet/history/clear", {});
    historyOpen.clear(); historyModels.clear();
    await loadHistory();
    setStatus(t("History cleared."));
  } catch (e) {
    setStatus(e.message, true);
  }
}

$("history-refresh").addEventListener("click", () => loadHistory());
$("history-more").addEventListener("click", () => loadHistory(true));
$("history-csv").addEventListener("click", downloadHistoryCsv);
$("history-json").addEventListener("click", downloadHistoryJson);
$("history-clear").addEventListener("click", clearHistory);
for (const id of ["history-area", "history-kind", "history-model", "history-errors"]) $(id).addEventListener("change", () => loadHistory());
$("history-text").addEventListener("input", refreshHistorySoon);
