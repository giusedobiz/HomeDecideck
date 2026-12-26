// Page language. English is the source language; every other language is a catalogue built into the page from
// lingue/<code>/page*.json (build_page.py). The page uses the program's language (<html lang>, written by the program
// when it serves the page) unless another one was chosen here.
//   t("Model loaded.")   t("{n} of {total} rows", { n, total })   tn("{n} row", "{n} rows", n)   N_("…") marks a constant
//   t("Open##verb")      same English, another meaning: the part after ## is never shown
const LANGUAGES = { en: "English", it: "Italiano" };
const LANGUAGE_KEY = "lmsnet-language";
// @catalogue page
const language = (() => {
  let chosen = null;
  try { chosen = localStorage.getItem(LANGUAGE_KEY); } catch { /* file opened from disk with storage disabled */ }
  const code = chosen || document.documentElement.lang;
  return LANGUAGES[code] ? code : "en";
})();
const LOCALE = { en: "en-GB", it: "it-IT" }[language];  // numbers and dates
document.documentElement.lang = language;
const translation = (text) => CATALOGUES[language]?.[text] ?? text.split("##", 1)[0];
const fillText = (text, values) => values ? text.replace(/\{(\w+)\}/g, (all, k) => k in values ? String(values[k]) : all) : text;
function t(text, values) { return fillText(translation(text), values); }
function tn(one, many, n, values) { return fillText(translation(n === 1 ? one : many), { n, ...values }); }
const N_ = (text) => text;
// what to show for an input or output of a built-in block: the stored names are Italian (see lingua.port in Python)
const portName = (name) => language === "it" ? name : PORTS[name] ?? name;
// example data written in English -> the page's language (see lingua.deep): words from "// @words <name>" (build_page.py)
function deep(data, words = CATALOGUES[language] || {}) {
  if (typeof data === "string") return words[data] ?? data;
  if (Array.isArray(data)) return data.map((x) => deep(x, words));
  return data && typeof data === "object" ? Object.fromEntries(Object.entries(data).map(([k, v]) => [deep(k, words), deep(v, words)])) : data;
}

// The markup is written in English. Here, before anything else runs, it takes the page's language:
//   - parts written once per language (guide, API): <template data-part="guide" data-lang="it"> goes where data-part-here is;
//   - elements with data-t: their whole content, inline markup included, is one text;
//   - every other piece of text, title, placeholder, aria-label and alt.
const tidy = (s) => s.replace(/\s+/g, " ").trim();
function translateDom(root) {
  for (const here of root.querySelectorAll("[data-part-here]")) {
    const parts = [...root.querySelectorAll(`template[data-part="${here.dataset.partHere}"]`)];
    const part = parts.find((p) => p.dataset.lang === language) || parts.find((p) => p.dataset.lang === "en");
    if (part) here.replaceChildren(part.content.cloneNode(true));
    for (const p of parts) p.remove();
  }
  if (language === "en") return;
  const words = CATALOGUES[language] || {};
  for (const node of root.querySelectorAll("[data-t]")) {
    const found = words[tidy(node.innerHTML)];
    if (found != null) node.innerHTML = found;  // fixed text of the page, from the catalogue built into it
  }
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walk.nextNode(); node; node = walk.nextNode()) {
    const text = tidy(node.data), inside = node.parentElement;
    if (!text || words[text] == null || inside.closest("script, style, [data-t], [data-part-here], [translate=no]")) continue;
    node.data = node.data.replace(/\S[\s\S]*\S|\S/, () => words[text]);
  }
  for (const name of ["title", "placeholder", "aria-label", "alt"]) {
    for (const node of root.querySelectorAll(`[${name}]`)) {
      const found = words[tidy(node.getAttribute(name))];
      if (found != null) node.setAttribute(name, found);
    }
  }
  for (const box of root.querySelectorAll("template")) translateDom(box.content);
}
translateDom(document);
function chooseLanguage(code) {
  try { localStorage.setItem(LANGUAGE_KEY, code); } catch { /* the choice lasts until the page closes */ }
  location.reload();
}
